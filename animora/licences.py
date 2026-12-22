"""Licence inventory, per-film attribution and the commercial export gate."""
from __future__ import annotations
import json
from pathlib import Path
from .config import ROOT
from .schemas import Character, Project


def manifest() -> dict:
    return json.loads((ROOT / "licences" / "manifest.json").read_text(encoding="utf-8"))


def film_report(p: Project, chars: dict[str, Character]) -> dict:
    """Which components this film really uses, who to credit, and what blocks a commercial export."""
    lines = [b for s in p.scenes for b in s.beats if b.kind == "line"]
    tags = {"all", p.mode} | ({"voice:recording"} if any(b.recording for b in lines) else set()) | ({"voice:kannada" if p.output.language == "kn" else "voice:kokoro"} if any(not b.recording for b in lines) else set())
    used = [c for c in manifest()["components"] if tags & set(c["used_by"])]
    blockers = [f"{c['name']}: commercial use is not confirmed ({c['licence']})" for c in used if c["commercial"] != "yes" or not c["verified"]]
    for cid in p.characters:
        c = chars.get(cid)
        if c and not c.rights_confirmed:
            blockers.append(f"{c.name}: confirm that you own this character design or may use it commercially")
        own = c and (c.model if p.mode != "2d" else c.art)
        if own and not (own.licence.strip() and own.author.strip()):
            blockers.append(f"{c.name}: write down the author and the licence of the {'3D model' if p.mode != '2d' else 'layered artwork'} you added")
    if any(b.recording for b in lines) and not all(chars[b.character].rights_confirmed for b in lines if b.recording and b.character in chars):
        blockers.append("Uploaded voice recordings: confirm the rights on each speaking character")
    if any(not b.recording and b.character in chars and chars[b.character].voice.engine == "server" for b in lines):
        blockers.append("Voices from your own speech server: check the licence of that model, or use a built-in voice")
    return {"film": p.title, "mode": p.mode, "components": used, "blockers": blockers, "commercial_ready": not blockers,
            "characters": [{"name": chars[c].name, "source": credit(chars[c], p.mode), "rights_confirmed": chars[c].rights_confirmed} for c in p.characters if c in chars],
            "audio": "Music, effects and ambience are synthesised by Animora Studio. No samples or third-party recordings are used."}


def credit(c: Character, mode: str) -> str:
    own = c.model if mode != "2d" else c.art
    return f"{'3D model' if mode != '2d' else 'Artwork'} by {own.author or 'author not given'}, licence: {own.licence or 'not given'}" if own else c.source


def attribution_text(r: dict) -> str:
    out = [f"{r['film']}: sources and credits", "", "CHARACTERS"] + [f"- {c['name']}: {c['source']}" for c in r["characters"]] + ["", "SOUND", f"- {r['audio']}", "", "SOFTWARE AND MODELS USED"]
    for c in r["components"]:
        out.append(f"- {c['name']} | {c['licence']} | {c['source']}")
        if c.get("attribution"):
            out.append(f"  Credit: {c['attribution']}")
    out += ["", "COMMERCIAL USE", "- Nothing in this inventory blocks commercial use." if r["commercial_ready"] else "- BLOCKED until these are resolved:"] + [f"  * {b}" for b in r["blockers"]]
    return "\n".join(out) + "\n"


def notices() -> str:
    m = manifest()
    out = ["# Third-party notices", "", f"Checked {m['checked']}. {m['note']}", ""]
    for c in m["components"]:
        if c["kind"] == "original":
            continue
        out += [f"## {c['name']}", f"- Licence: {c['licence']}", f"- Source: {c['source']}" + (f" ({c['version']})" if c.get("version") else ""), f"- Role: {c['kind']}{'' if c['used_by'] else ', not used by the application'}", f"- Commercial use: {c['commercial']}{'' if c['verified'] else ' (not verified)'}"]
        out += [f"- Credit: {c['attribution']}"] if c.get("attribution") else []
        out += [f"- Note: {c['obligation']}"] if c.get("obligation") else []
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "THIRD_PARTY_NOTICES.md").write_text(notices(), encoding="utf-8")
