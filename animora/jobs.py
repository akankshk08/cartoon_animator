"""Render queue: one job at a time, each in its own process, resumable after a crash, a restart or a cancel."""
from __future__ import annotations
import json, logging, os, subprocess, sys, threading, time
import psutil
from . import store
from .config import ROOT
from .schemas import Project, new_id

log = logging.getLogger("animora.jobs")
FIELDS = "id, project_id, kind, status, stage, fraction, eta, options, log, result, error, attempts, created_at, started_at, finished_at"


def _out(r) -> dict:
    d = dict(r)
    for k in ("options", "log", "result"):
        if d.get(k) is not None:
            d[k] = json.loads(d[k])
    return d


def add(p: Project, kind: str, options: dict) -> dict:
    """The film is made from this exact version of the project and its characters, even if both change while it renders."""
    cast = store.cast(p)
    snap = json.dumps({"project": p.model_dump(), "characters": [c.model_dump() for c in cast.values()]}, ensure_ascii=False)
    jid = new_id("job")
    with store.db() as c:
        if c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= 20:
            raise store.Conflict("The queue is full. Wait for a job to finish or cancel one.")
        if kind != "still" and c.execute("SELECT 1 FROM jobs WHERE project_id=? AND kind=? AND status IN ('queued','running')", (p.id, kind)).fetchone():
            raise store.Conflict("This film is already in the queue.")
        c.execute("INSERT INTO jobs (id,project_id,kind,status,stage,options,snapshot,created_at) VALUES (?,?,?,?,?,?,?,?)", (jid, p.id, kind, "queued", "Waiting", json.dumps(options), snap, time.time()))
    return get(jid)


def get(jid: str) -> dict:
    with store.db() as c:
        r = c.execute(f"SELECT {FIELDS} FROM jobs WHERE id=?", (jid,)).fetchone()
    if not r:
        raise store.NotFound("We couldn't find that job.")
    return _out(r)


def recent(limit: int = 30, project_id: str | None = None) -> list[dict]:
    with store.db() as c:
        rows = c.execute(f"SELECT {FIELDS}, (SELECT title FROM projects p WHERE p.id=jobs.project_id) title FROM jobs WHERE (? IS NULL OR project_id=?) ORDER BY created_at DESC LIMIT ?", (project_id, project_id, limit)).fetchall()
    return [_out(r) for r in rows]


def cancel(jid: str) -> dict:
    with store.db() as c:
        c.execute("UPDATE jobs SET status='cancelled', stage='Cancelled', finished_at=? WHERE id=? AND status IN ('queued','interrupted')", (time.time(), jid))
        c.execute("UPDATE jobs SET cancel=1, stage='Stopping' WHERE id=? AND status='running'", (jid,))
    return get(jid)


def pause(jid: str) -> dict:
    """Stops after the frame that is being drawn. Everything finished stays, and Resume goes on from there."""
    with store.db() as c:
        c.execute("UPDATE jobs SET status='interrupted', stage='Paused' WHERE id=? AND status='queued'", (jid,))
        c.execute("UPDATE jobs SET cancel=2, stage='Pausing' WHERE id=? AND status='running' AND cancel=0", (jid,))
    return get(jid)


def resume(jid: str) -> dict:
    with store.db() as c:
        if not c.execute("UPDATE jobs SET status='queued', stage='Waiting', cancel=0, error=NULL, finished_at=NULL, attempts=0 WHERE id=? AND status IN ('failed','cancelled','interrupted')", (jid,)).rowcount:
            raise store.Conflict("Only a stopped job can be resumed.")
    return get(jid)


def renders(pid: str, limit: int = 20) -> list[dict]:
    with store.db() as c:
        rows = c.execute("SELECT id, job_id, kind, status, summary, folder, created_at FROM renders WHERE project_id=? ORDER BY created_at DESC LIMIT ?", (pid, limit)).fetchall()
    home = store.folder(pid) / "renders"
    return [{**{k: r[k] for k in r.keys() if k != "folder"}, "summary": json.loads(r["summary"]), "stems": (home / r["folder"] / "stems").is_dir()} for r in rows]


def render_folder(rid: str):
    with store.db() as c:
        r = c.execute("SELECT project_id, folder FROM renders WHERE id=?", (rid,)).fetchone()
    if not r:
        raise store.NotFound("We couldn't find that film.")
    return store.folder(r["project_id"]) / "renders" / r["folder"]


class Queue(threading.Thread):
    """Lives in the server. Starts one runner process at a time, so engines never compete for memory."""
    def __init__(self):
        super().__init__(daemon=True, name="render-queue")
        self.halt, self.proc = threading.Event(), None

    def recover(self) -> None:
        """Jobs that were running when the app stopped go back in line; finished frames are reused."""
        with store.db() as c:
            for r in c.execute("SELECT id, pid, attempts FROM jobs WHERE status='running'").fetchall():
                try:
                    p = psutil.Process(r["pid"] or -1)
                    if r["id"] in p.cmdline():
                        for q in [*p.children(recursive=True), p]:
                            q.kill()
                except (psutil.Error, ValueError):
                    pass
                again = r["attempts"] < 3
                c.execute("UPDATE jobs SET status=?, stage=?, pid=NULL WHERE id=?", ("queued" if again else "interrupted", "Waiting to continue" if again else "Stopped after several restarts", r["id"]))

    def run(self) -> None:
        self.recover()
        while not self.halt.wait(.7):
            try:
                with store.db() as c:
                    r = c.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
                    if r:
                        c.execute("UPDATE jobs SET status='running', stage='Starting', cancel=0, started_at=?, attempts=attempts+1 WHERE id=?", (time.time(), r["id"]))
                if r:
                    self.execute(r["id"])
            except Exception:
                log.exception("queue error")
                self.halt.wait(3)

    def execute(self, jid: str) -> None:
        self.proc = subprocess.Popen([sys.executable, "-m", "animora.runner", jid], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL)
        with store.db() as c:
            c.execute("UPDATE jobs SET pid=? WHERE id=?", (self.proc.pid, jid))
        code = self.proc.wait()
        self.proc = None
        if self.halt.is_set():
            return                                             # stays 'running': recover() continues it on the next start
        with store.db() as c:                                  # the runner reports its own result; this catches hard crashes
            c.execute("UPDATE jobs SET status='failed', stage='Stopped', error=?, finished_at=? WHERE id=? AND status='running'",
                      (f"The renderer stopped unexpectedly (code {code}), often because the computer ran out of memory. Close other apps and press Resume: finished frames are kept.", time.time(), jid))

    def stop(self) -> None:
        self.halt.set()
        if self.proc:
            try:
                p = psutil.Process(self.proc.pid)
                for q in [*p.children(recursive=True), p]:
                    q.terminate()
            except psutil.Error:
                pass
