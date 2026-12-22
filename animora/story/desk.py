"""Writing takes a local model minutes, so drafts are written in the background, one at a time, and can be watched or dropped."""
from __future__ import annotations
import logging, threading, time
from ..schemas import new_id
from .models import WriterError

log = logging.getLogger("animora.desk")
_drafts: dict[str, dict] = {}
_turn, _lock = threading.Lock(), threading.Lock()


class Dropped(Exception):
    pass


def start(project: str, work) -> dict:
    """work(tell) returns the finished result; tell(text, fraction) reports progress and stops a dropped draft."""
    with _lock:
        if any(d["project"] == project and d["status"] == "writing" for d in _drafts.values()):
            raise WriterError("A draft for this film is already being written.")
        for k in sorted(_drafts, key=lambda k: _drafts[k]["at"])[:-20]:
            if _drafts[k]["status"] != "writing":
                del _drafts[k]
        d = {"id": new_id("draft"), "project": project, "status": "writing", "stage": "Waiting for the model", "fraction": 0.0, "result": None, "error": None, "at": time.time()}
        _drafts[d["id"]] = d

    def tell(text: str, fraction: float) -> None:
        if d["status"] != "writing":
            raise Dropped()
        d["stage"], d["fraction"] = text, round(fraction, 3)

    def run():
        try:
            with _turn:
                out = work(tell)
                if d["status"] == "writing":
                    d.update(status="done", result=out, fraction=1.0, stage="Finished")
        except Dropped:
            pass
        except WriterError as e:
            d.update(status="failed", error=str(e))
        except Exception:
            log.exception("draft failed")
            d.update(status="failed", error="The draft could not be written. Try again, or choose another writer.")
    threading.Thread(target=run, daemon=True, name="story-desk").start()
    return public(d)


def public(d: dict) -> dict:
    return {k: d[k] for k in ("id", "status", "stage", "fraction", "result", "error")}


def look(project: str, did: str) -> dict | None:
    d = _drafts.get(did)
    return public(d) if d and d["project"] == project else None


def drop(project: str, did: str) -> None:
    d = _drafts.get(did)
    if d and d["project"] == project and d["status"] == "writing":
        d["status"] = "dropped"
