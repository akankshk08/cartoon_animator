"""Runs one queued job in its own process, so all its memory is returned when it ends."""
from __future__ import annotations
import json, sys, time, traceback
from datetime import datetime
from . import production, quality, store
from .engines.comfy import ComfyError
from .engines.edit import EditError
from .engines.shots import Cancelled
from .schemas import Character, Project, new_id

WEIGHT = {"Recording voices": (0, .03), "Animating the characters": (.03, .02), "Rendering": (.05, .87), "Mixing sound": (.92, .03), "Editing": (.95, .03), "Final inspection": (.98, .02)}


class DbControl(production.Control):
    def __init__(self, jid: str):
        super().__init__()
        self.jid, self.total, self.done, self.t0 = jid, 1, {}, time.time()
        self.name, self.last, self.checked, self.stop, self.r0 = "Starting", 0.0, 0.0, False, None

    def write(self, frac: float, eta=None, force=False) -> None:
        if force or time.time() - self.last > .5:
            self.last = time.time()
            with store.db() as c:
                c.execute("UPDATE jobs SET stage=CASE cancel WHEN 1 THEN 'Stopping' WHEN 2 THEN 'Pausing' ELSE ? END, fraction=?, eta=?, log=? WHERE id=?", (self.name, round(min(1, frac), 4), eta, json.dumps(self.lines[-80:], ensure_ascii=False), self.jid))

    def log(self, text):
        self.lines.append(f"{datetime.now():%H:%M:%S}  {text}")

    def stage(self, name, fraction):
        if name != self.name:
            self.log(name)
        self.name = name
        a, w = WEIGHT.get(name, (0, 0))
        self.write(a + w * fraction, force=True)

    def frames(self, item, fraction):
        if self.r0 is None and fraction < 1:
            self.r0 = (time.time(), sum(self.done.values()))
        self.done[item["key"]] = fraction * (item["b"] - item["a"])
        n = sum(self.done.values())
        left = None
        if self.r0 and n - self.r0[1] > 4:
            left = (time.time() - self.r0[0]) / (n - self.r0[1]) * (self.total - n)
        self.name = f"Rendering {item['shot'].id.split('_')[-1]} ({int(n)} of {self.total} frames)"
        self.write(.05 + .87 * n / max(1, self.total), left)

    def cancelled(self):
        if not self.stop and time.time() - self.checked > .5:
            self.checked = time.time()
            with store.db() as c:
                r = c.execute("SELECT cancel FROM jobs WHERE id=?", (self.jid,)).fetchone()
            self.stop = bool(r and r["cancel"])
        return self.stop


def main(jid: str) -> int:
    with store.db() as c:
        r = c.execute("SELECT project_id, kind, options, snapshot FROM jobs WHERE id=?", (jid,)).fetchone()
    snap, opts = json.loads(r["snapshot"]), json.loads(r["options"])
    p = Project.model_validate(snap["project"])
    chars = {c["id"]: Character.model_validate(c) for c in snap["characters"]}
    ctl, folder = DbControl(jid), store.folder(r["project_id"])
    if r["kind"] == "preview":
        p.output.quality = "preview"
        p.output.commercial = False                      # a preview is for the user's own eyes
    if r["kind"] in ("still", "take"):
        p.output = quality.for_still(p.output, p.mode)
    if opts.get("scene"):
        p.scenes = [s for s in p.scenes if s.id == opts["scene"]] or p.scenes
    name = f"{datetime.now():%Y%m%d-%H%M%S}-{jid[-4:]}"
    out = folder / "renders" / name

    def finish(status, stage, result=None, error=None):
        with store.db() as c:
            c.execute("UPDATE jobs SET status=?, stage=?, fraction=CASE WHEN ?='done' THEN 1 ELSE fraction END, eta=NULL, result=?, error=?, log=?, finished_at=?, pid=NULL WHERE id=?",
                      (status, stage, status, json.dumps(result, ensure_ascii=False) if result else None, error, json.dumps(ctl.lines[-200:], ensure_ascii=False), time.time(), jid))
    try:
        if r["kind"] == "still":
            path = production.still(p, chars, folder, opts["shot"], ctl)
            finish("done", "Finished", {"still": path.name})
            return 0
        if r["kind"] == "take":
            from .engines import comfy
            first = production.still(p, chars, folder, opts["shot"], ctl)
            path = comfy.take(first, opts["prompt"], opts["seconds"], folder / "takes" / f"{jid}.mp4", ctl)
            finish("done", "Finished", {"take": path.name, "shot": opts["shot"]})
            return 0
        rep = production.produce(p, chars, folder, out, ctl, set(opts.get("force", [])))
        with store.db() as c:
            rid = new_id("film")
            c.execute("INSERT INTO renders (id,project_id,job_id,kind,folder,status,summary,created_at) VALUES (?,?,?,?,?,?,?,?)", (rid, r["project_id"], jid, r["kind"], name, rep["status"], json.dumps(store.summary(rep)), time.time()))
        if r["kind"] == "film" and not opts.get("scene") and store.remember_episode(p, chars):
            ctl.log(f"Kept in the memory of the series {p.series}")
        ctl.log("Finished" if rep["status"] == "passed" else "Finished, but some checks still fail. See the quality report.")
        finish("done", "Finished" if rep["status"] == "passed" else "Finished, needs review", {"render": rid, "status": rep["status"]})
        return 0
    except (Cancelled, InterruptedError):
        with store.db() as c:
            paused = c.execute("SELECT cancel FROM jobs WHERE id=?", (jid,)).fetchone()["cancel"] == 2
        finish(*(("interrupted", "Paused") if paused else ("cancelled", "Cancelled")))
    except (production.ProductionError, EditError, ComfyError) as e:
        finish("failed", "Stopped", error=str(e))
    except Exception as e:
        traceback.print_exc()
        finish("failed", "Stopped", error=f"{type(e).__name__}: {str(e)[:400]}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
