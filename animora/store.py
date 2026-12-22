"""SQLite storage. Every table is created by a numbered migration that can also be undone."""
from __future__ import annotations
import json, shutil, sqlite3, time
from contextlib import contextmanager
from pathlib import Path
from .config import ROOT, settings
from .schemas import Character, Project, Series, new_id

MIGRATIONS = [
    ("""CREATE TABLE projects (id TEXT PRIMARY KEY, title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 120), mode TEXT NOT NULL CHECK (mode IN ('2d','3d','cinematic')), data TEXT NOT NULL,
          revision INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, updated_at REAL NOT NULL, deleted_at REAL);
        CREATE INDEX projects_updated ON projects (updated_at DESC);
        CREATE TABLE characters (id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL, locked INTEGER NOT NULL DEFAULT 0 CHECK (locked IN (0,1)), created_at REAL NOT NULL, updated_at REAL NOT NULL, deleted_at REAL);
        CREATE INDEX characters_name ON characters (name);
        CREATE TABLE jobs (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, kind TEXT NOT NULL CHECK (kind IN ('film','preview','still','take')),
          status TEXT NOT NULL CHECK (status IN ('queued','running','done','failed','cancelled','interrupted')), stage TEXT NOT NULL DEFAULT '', fraction REAL NOT NULL DEFAULT 0, eta REAL,
          options TEXT NOT NULL DEFAULT '{}', snapshot TEXT NOT NULL, log TEXT NOT NULL DEFAULT '[]', result TEXT, error TEXT, cancel INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, pid INTEGER,
          created_at REAL NOT NULL, started_at REAL, finished_at REAL);
        CREATE INDEX jobs_status ON jobs (status, created_at);
        CREATE INDEX jobs_project ON jobs (project_id, created_at DESC);
        CREATE TABLE renders (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE, kind TEXT NOT NULL,
          folder TEXT NOT NULL, status TEXT NOT NULL, summary TEXT NOT NULL, created_at REAL NOT NULL);
        CREATE INDEX renders_project ON renders (project_id, created_at DESC);
        CREATE INDEX renders_job ON renders (job_id);""",
     "DROP TABLE renders; DROP TABLE jobs; DROP TABLE characters; DROP TABLE projects;"),
    ("CREATE TABLE suggestions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, data TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','accepted','rejected')), created_at REAL NOT NULL); CREATE INDEX suggestions_project ON suggestions (project_id, status);",
     "DROP TABLE suggestions;"),
    ("CREATE TABLE series (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, data TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1, updated_at REAL NOT NULL);", "DROP TABLE series;"),
]


class NotFound(LookupError):
    pass


class Conflict(RuntimeError):
    pass


def path() -> Path:
    return settings.data / "animora.sqlite3"


@contextmanager
def db():
    con = sqlite3.connect(path(), timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def migrate(to: int = len(MIGRATIONS)) -> int:
    con = sqlite3.connect(path(), timeout=10, isolation_level=None)
    try:
        at = con.execute("PRAGMA user_version").fetchone()[0]
        while at != to:
            sql, nxt = (MIGRATIONS[at][0], at + 1) if at < to else (MIGRATIONS[at - 1][1], at - 1)
            con.executescript(f"BEGIN; {sql} PRAGMA user_version={nxt}; COMMIT;")
            at = nxt
        return at
    finally:
        con.close()


def folder(project_id: str) -> Path:
    p = settings.data / "projects" / project_id
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---- projects ----
def list_projects(limit: int = 30, before: float | None = None) -> list[dict]:
    with db() as c:
        rows = c.execute("""SELECT p.id, p.title, p.mode, p.revision, p.updated_at, json_array_length(p.data,'$.scenes') scenes,
              (SELECT r.id FROM renders r WHERE r.project_id=p.id AND r.kind='film' ORDER BY r.created_at DESC LIMIT 1) film,
              (SELECT r.id FROM renders r WHERE r.project_id=p.id AND r.kind IN ('film','preview') ORDER BY r.created_at DESC LIMIT 1) latest,
              (SELECT j.status FROM jobs j WHERE j.project_id=p.id ORDER BY j.created_at DESC LIMIT 1) job
              FROM projects p WHERE p.deleted_at IS NULL AND p.updated_at < ? ORDER BY p.updated_at DESC LIMIT ?""", (before or 9e15, limit)).fetchall()
    return [dict(r) for r in rows]


def get_project(pid: str) -> tuple[Project, int]:
    with db() as c:
        r = c.execute("SELECT data, revision FROM projects WHERE id=? AND deleted_at IS NULL", (pid,)).fetchone()
    if not r:
        raise NotFound("We couldn't find that project.")
    return Project.model_validate_json(r["data"]), r["revision"]


def save_project(p: Project, revision: int | None = None) -> int:
    """revision: the version the change was based on. A stale one is refused, so two open windows never overwrite each other."""
    now = time.time()
    with db() as c:
        r = c.execute("SELECT revision, deleted_at FROM projects WHERE id=?", (p.id,)).fetchone()
        if r is None:
            c.execute("INSERT INTO projects (id,title,mode,data,created_at,updated_at) VALUES (?,?,?,?,?,?)", (p.id, p.title, p.mode, p.model_dump_json(), now, now))
            return 1
        if r["deleted_at"] is not None:
            raise NotFound("That project was deleted.")
        if revision is not None and revision != r["revision"]:
            raise Conflict("This project was changed in another window. Reload it to continue.")
        c.execute("UPDATE projects SET title=?, mode=?, data=?, revision=revision+1, updated_at=? WHERE id=?", (p.title, p.mode, p.model_dump_json(), now, p.id))
        return r["revision"] + 1


def delete_project(pid: str) -> None:
    """Hidden, not erased: files stay in the data folder until the user empties it."""
    with db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')", (pid,)).fetchone():
            raise Conflict("This project is rendering. Cancel the job first.")
        if not c.execute("UPDATE projects SET deleted_at=? WHERE id=? AND deleted_at IS NULL", (time.time(), pid)).rowcount:
            raise NotFound("We couldn't find that project.")


# ---- characters ----
def list_characters() -> list[Character]:
    with db() as c:
        return [Character.model_validate_json(r["data"]) for r in c.execute("SELECT data FROM characters WHERE deleted_at IS NULL ORDER BY name COLLATE NOCASE LIMIT 500")]


def get_character(cid: str) -> Character:
    with db() as c:
        r = c.execute("SELECT data FROM characters WHERE id=? AND deleted_at IS NULL", (cid,)).fetchone()
    if not r:
        raise NotFound("We couldn't find that character.")
    return Character.model_validate_json(r["data"])


def cast(p: Project) -> dict[str, Character]:
    if not p.characters:
        return {}
    with db() as c:
        rows = c.execute(f"SELECT id, data FROM characters WHERE deleted_at IS NULL AND id IN ({','.join('?' * len(p.characters))})", p.characters).fetchall()
    got = {r["id"]: Character.model_validate_json(r["data"]) for r in rows}
    return {k: got[k] for k in p.characters if k in got}


def save_character(ch: Character, unlock: bool = False) -> None:
    """An approved character refuses every change until the user unlocks it on purpose."""
    now = time.time()
    with db() as c:
        r = c.execute("SELECT locked, deleted_at FROM characters WHERE id=?", (ch.id,)).fetchone()
        if r and r["locked"] and not unlock:
            raise Conflict(f"{ch.name} is approved and locked. Unlock the character before changing it.")
        c.execute("""INSERT INTO characters (id,name,data,locked,created_at,updated_at) VALUES (?,?,?,?,?,?)
                     ON CONFLICT(id) DO UPDATE SET name=excluded.name, data=excluded.data, locked=excluded.locked, updated_at=excluded.updated_at, deleted_at=NULL""", (ch.id, ch.name, ch.model_dump_json(), int(ch.locked), now, now))


def delete_character(cid: str) -> None:
    ch = get_character(cid)
    if ch.locked:
        raise Conflict(f"{ch.name} is approved and locked. Unlock the character before deleting it.")
    with db() as c:
        used = c.execute("SELECT p.title FROM projects p, json_each(p.data,'$.characters') j WHERE p.deleted_at IS NULL AND j.value=? LIMIT 3", (cid,)).fetchall()
        if used:
            raise Conflict(f"{ch.name} is used in: {', '.join(r['title'] for r in used)}.")
        c.execute("UPDATE characters SET deleted_at=? WHERE id=?", (time.time(), cid))


# ---- series ----
def list_series() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id, name, updated_at, json_array_length(data,'$.memory') episodes FROM series ORDER BY name LIMIT 200")]


def series_named(name: str) -> tuple[Series, int]:
    """The series of this name; made on first use."""
    with db() as c:
        r = c.execute("SELECT data, revision FROM series WHERE name=?", (name,)).fetchone()
        if r:
            return Series.model_validate_json(r["data"]), r["revision"]
        s = Series(name=name)
        c.execute("INSERT INTO series (id,name,data,updated_at) VALUES (?,?,?,?)", (s.id, s.name, s.model_dump_json(), time.time()))
        return s, 1


def get_series(sid: str) -> tuple[Series, int]:
    with db() as c:
        r = c.execute("SELECT data, revision FROM series WHERE id=?", (sid,)).fetchone()
    if not r:
        raise NotFound("We couldn't find that series.")
    return Series.model_validate_json(r["data"]), r["revision"]


def save_series(s: Series, revision: int) -> int:
    with db() as c:
        r = c.execute("SELECT revision, name FROM series WHERE id=?", (s.id,)).fetchone()
        if not r:
            raise NotFound("We couldn't find that series.")
        if r["revision"] != revision:
            raise Conflict("This series was changed in another window. Reload it to continue.")
        if r["name"] != s.name:
            raise Conflict("A series keeps its name, because its episodes refer to it.")
        c.execute("UPDATE series SET data=?, revision=revision+1, updated_at=? WHERE id=?", (s.model_dump_json(), time.time(), s.id))
        return revision + 1


def remember_episode(p: Project, chars: dict | None = None):
    """Keeps what happened in an episode. Returns None for films outside a series."""
    from .story import series
    if p.format != "episode" or not p.series.strip() or not p.scenes:
        return None
    s, rev = series_named(p.series)
    m = series.remember(p, chars or cast(p))
    save_series(series.keep(s, m), rev)
    return m


# ---- suggestions ----
def replace_suggestions(pid: str, items: list[dict]) -> None:
    with db() as c:
        c.execute("DELETE FROM suggestions WHERE project_id=? AND status='open'", (pid,))
        c.executemany("INSERT INTO suggestions (id,project_id,data,created_at) VALUES (?,?,?,?)", [(s["id"], pid, json.dumps(s, ensure_ascii=False), time.time()) for s in items])


def open_suggestions(pid: str) -> list[dict]:
    with db() as c:
        return [json.loads(r["data"]) for r in c.execute("SELECT data FROM suggestions WHERE project_id=? AND status='open' ORDER BY rowid LIMIT 100", (pid,))]


def close_suggestion(pid: str, sid: str, status: str) -> None:
    with db() as c:
        if not c.execute("UPDATE suggestions SET status=? WHERE id=? AND project_id=? AND status='open'", (status, sid, pid)).rowcount:
            raise NotFound("That suggestion is no longer open.")


def seed() -> None:
    """First start: puts the demo characters and the three demo projects in the library."""
    from . import demo
    with db() as c:
        if c.execute("SELECT 1 FROM projects LIMIT 1").fetchone() or c.execute("SELECT 1 FROM characters LIMIT 1").fetchone():
            return
    for ch in (demo.ZUZU, demo.GRUMBO):
        save_character(ch)
    for m, label in (("cinematic", "Cinematic"), ("3d", "3D Cartoon"), ("2d", "2D Cartoon")):
        p = demo.project(m)
        p.title = f"The Last Mango ({label})"
        save_project(p)
        sample(p, m)
    for name in ("cinematic_film", "cartoon3d", "anime", "six"):              # the example films made from the plain texts in demo/stories
        f = ROOT / "demo" / name / "project.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            for ch in d["cast"]:
                save_character(Character.model_validate(ch))
            save_project(p := Project.model_validate(d["project"]))
            sample(p, name)


def sample(p, mode: str) -> None:
    """Adds the finished example film that ships in demo/, with the report of the computer that made it."""
    src = ROOT / "demo" / mode
    if not (src / "film.mp4").exists() or not (src / "report.json").exists():
        return
    rep, now, jid = json.loads((src / "report.json").read_text(encoding="utf-8")), time.time(), new_id("job")
    shutil.copytree(src, folder(p.id) / "renders" / "sample", dirs_exist_ok=True)
    snapshot = json.dumps({"project": p.model_dump(), "characters": [x.model_dump() for x in cast(p).values()]}, ensure_ascii=False)      # before the write below: a second connection would wait for it forever
    with db() as c:
        c.execute("INSERT INTO jobs (id,project_id,kind,status,stage,fraction,options,snapshot,log,created_at) VALUES (?,?,'film','done','Finished',1,'{}',?,?,?)", (jid, p.id, snapshot, json.dumps([f"This example came with the app. It was rendered on: {rep['performance']['device']}"]), now))
        c.execute("INSERT INTO renders (id,project_id,job_id,kind,folder,status,summary,created_at) VALUES (?,?,?,'film','sample',?,?,?)", (new_id("film"), p.id, jid, rep["status"], json.dumps(summary(rep)), now))


def summary(rep: dict) -> dict:
    return {k: rep[k] for k in ("duration_s", "native_resolution", "fps", "language", "mode", "correction_count", "bytes")} | {"warnings": len(rep["technical"]["warnings"]), "errors": len(rep["technical"]["errors"]), "seconds": rep["performance"]["total_s"]}


__all__ = ["new_id"]
