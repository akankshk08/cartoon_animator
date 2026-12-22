"""A 3D model the user supplies (GLB, FBX or BLEND): inspected, matched to the studio's joints and moved by the same performance as every other character.
Only runs inside the Blender process. `python -m animora.engines.import3d file out.json` inspects a file without rendering anything."""
from __future__ import annotations
import json, math, re, sys
from pathlib import Path
import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bpy
from mathutils import Matrix
from animora.engines.face import FI
from animora.engines.mesh3d import basis
from animora.engines.skeleton import J, Dims, ik, unit

MAX_FACES = 600_000
# studio joint -> words that name it in common rigs (Mixamo, Rigify, Unreal, VRM, Unity, hand-made ones)
SIDE = r"(?:left|l)"
WORDS = {"hips": r"hips?|pelvis|root_?hips|spine$", "chest": r"chest|upper_?chest|spine_?0?[23]|spine_?03", "neck": r"neck(?:_?0?1)?", "head": r"head", "jaw": r"jaw|chin",
         "sho": r"upper_?arm|arm$|front_?thigh|front_?upper_?leg|shoulder_?front", "elb": r"fore_?arm|lower_?arm|front_?shin|front_?lower_?leg", "hand": r"hand|wrist|front_?(?:foot|paw)",
         "hip": r"thigh|up_?leg|upper_?leg", "knee": r"shin|calf|lower_?leg|leg$", "foot": r"foot|ankle|(?:hind|back)_?paw"}
LIMBS = [(s + a, s + b, s + c) for s in ("l_", "r_") for a, b, c in (("sho", "elb", "hand"), ("hip", "knee", "foot"))]
KEYS = {"open": r"jaw_?open|mouth_?open|vrc\.v_aa|viseme_aa|^aa$|^a$|mth_a$|v_aa|mouth_a", "round": r"mouth_?(?:pucker|funnel)|viseme_(?:ou|u|o)$|vrc\.v_(?:ou|oh)|^(?:ou|oh|u|o)$|mth_[uo]$",
        "blink": r"eye_?blink|^blink|blink$|eye_?close|eyes_?closed", "smile": r"mouth_?smile|^smile|mth_(?:joy|smile)", "frown": r"mouth_?frown|^sad", "brow_up": r"brow_?(?:inner|outer)?_?up", "brow_down": r"brow_?down"}


def tidy(name: str) -> str:
    n = re.sub(r"^.*[:|]", "", name)                              # "mixamorig:LeftArm" -> "LeftArm"
    n = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", n).lower()
    return re.sub(r"[\s.\-]+", "_", re.sub(r"^(?:def|org|bip0?1|bone|j_bip_[clr]|j)_", "", re.sub(r"[\s.\-]+", "_", n)))


def side_of(name: str) -> tuple[str, str]:
    """Left or right, and the name without it."""
    n = tidy(name)
    raw = re.sub(r"[\s.\-]+", "_", name).lower()
    for s, w in (("l_", "left|l"), ("r_", "right|r")):
        if re.search(rf"(?:^|_)(?:{w})(?:_|\d|$)", n) or (s == "l_" and "j_bip_l_" in raw) or (s == "r_" and "j_bip_r_" in raw):
            return s, re.sub(rf"(?:^|_)(?:{w})(?=_|\d|$)", "_", n).strip("_")
    return "", n


def guess(names: list[str]) -> dict[str, str]:
    """Studio joint -> bone. The first match along the skeleton wins, so twist and helper bones further down are left alone."""
    got: dict[str, str] = {}
    for name in names:
        s, n = side_of(name)
        if re.search(r"twist|pole|target|ctrl|helper|roll|end$|toe|finger|thumb|(?:^|_)(?:ik|eyes?|ears?|hair)(?:_|\d|$)", n):
            continue
        for joint, w in WORDS.items():
            key = (s + joint) if joint in ("sho", "elb", "hand", "hip", "knee", "foot") else joint
            if (s or key == joint) and key not in got and not (s and key == joint) and re.fullmatch(rf"(?:.*_)?(?:{w})(?:_?0?\d+)?", n):
                got[key] = name
                break
    return got


def load(path: str) -> tuple[list, object | None]:
    """Objects of the file and its main skeleton. Scripts inside a file never run."""
    bpy.context.preferences.filepaths.use_scripts_auto_execute = False
    before, ext = set(bpy.data.objects), Path(path).suffix.lower()
    if ext == ".glb":
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.wm.fbx_import(filepath=path)
    elif ext == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None:
                bpy.context.scene.collection.objects.link(o)
    else:
        raise ValueError("Use a GLB, FBX or BLEND file.")
    new = [o for o in bpy.data.objects if o not in before]
    for o in [o for o in new if o.type not in ("MESH", "ARMATURE", "EMPTY")]:            # its lights and cameras are not part of a character
        new.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
    for im in bpy.data.images:                                        # only pictures inside the file are used; paths to other places are never followed
        if im.source in ("FILE", "SEQUENCE", "MOVIE", "TILED") and not im.packed_file:
            im["lost"], im.filepath_raw, im.source = True, "", "GENERATED"
    for o in new:
        if o.type == "EMPTY":
            o.empty_display_size = 0
        for d in (o, o.data, getattr(o.data, "shape_keys", None)):    # no drivers and no recorded movement: the studio's performance moves it
            if d and d.animation_data:
                d.animation_data_clear()
        if o.type == "ARMATURE":
            for b in o.pose.bones:
                for c in list(b.constraints):
                    b.constraints.remove(c)
                b.matrix_basis = Matrix.Identity(4)
        if o.type == "MESH" and any(o.name.lower().startswith(q) for q in ("icosphere", "cube_ctrl", "wgt")):
            o.hide_render = True                                      # bone display shapes
    bpy.context.view_layer.update()
    skeletons = sorted((o for o in new if o.type == "ARMATURE"), key=lambda o: -len(o.data.bones))
    return new, skeletons[0] if skeletons else None


def box(objs) -> tuple[np.ndarray, np.ndarray]:
    dg = bpy.context.evaluated_depsgraph_get()
    P = []
    for o in objs:
        if o.type == "MESH" and not o.hide_render:
            e = o.evaluated_get(dg)
            me = e.to_mesh()
            v = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", v)
            M = np.array(o.matrix_world)
            if len(v):
                P.append(v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
            e.to_mesh_clear()
    if not P:
        raise ValueError("There is no visible mesh in this file.")
    P = np.concatenate(P)
    return P.min(axis=0), P.max(axis=0)


def shape_keys(objs) -> dict[str, list]:
    out: dict[str, list] = {}
    for o in objs:
        if o.type == "MESH" and o.data.shape_keys:
            for k in o.data.shape_keys.key_blocks[1:]:
                for name, w in KEYS.items():
                    if re.search(w, k.name.lower()):
                        out.setdefault(name, []).append(k)
    return out


def inspect(path: str) -> dict:
    objs, arm = load(path)
    lo, hi = box(objs)
    faces = sum(len(o.data.polygons) for o in objs if o.type == "MESH")
    if faces > MAX_FACES:
        raise ValueError(f"The model has {faces:,} faces. Reduce it to {MAX_FACES:,} or fewer so that it fits in memory.")
    names = [b.name for b in arm.data.bones] if arm else []
    bones, keys = guess(names), shape_keys(objs)
    need = ["hips", "head", *[q for limb in LIMBS for q in limb]]
    out = {"height": round(float(hi[2] - lo[2]), 3), "faces": faces, "rigged": bool(arm), "bone_names": names[:400], "bones": bones, "missing": [q for q in need if q not in bones] if arm else [], "keys": {k: [q.name for q in v][:6] for k, v in keys.items()},
           "mouth": "shapes" if "open" in keys else "jaw" if "jaw" in bones else "none", "blinks": "blink" in keys, "lost_textures": sum(1 for i in bpy.data.images if i.get("lost"))}
    if arm and {"l_hip", "l_foot", "head"} <= set(bones):
        at = lambda q: np.array((arm.matrix_world @ arm.data.bones[bones[q]].matrix_local).translation)
        H = max(1e-6, float(hi[2] - lo[2]))
        out["legs"] = round(float(np.clip((at("l_hip")[2] - at("l_foot")[2]) / H, 0, .6)), 3)
        out["ankle"] = round(float(np.clip((at("l_foot")[2] - lo[2]) / H, 0, .2)), 3)
        out["head"] = round(float(np.clip((hi[2] - at("head")[2]) / H * .5, .06, .34)), 3)
    return out


def swing(a, b) -> np.ndarray:
    """The smallest rotation that takes direction a to direction b."""
    a, b = unit(np.asarray(a, float)), unit(np.asarray(b, float))
    v, c = np.cross(a, b), float(a @ b)
    if c < -.9999:
        p = unit(np.cross(a, (0, 0, 1.)), (0, 1, 0))
        return 2 * np.outer(p, p) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


class Imported3D:
    """Same contract as Actor3D: built once, posed for every frame."""

    def __init__(self, ch, scene, path: str):
        self.d, m = Dims(ch), ch.model
        self.objs, self.arm = load(path)
        lo, hi = box(self.objs)
        s = ch.appearance.height / max(1e-6, float(hi[2] - lo[2])) * m.scale
        turn = math.radians(90 + m.turn)                           # glTF and FBX characters face -y; ours face +x
        mid = (lo + hi) / 2
        c, q = math.cos(turn), math.sin(turn)
        self.fix = np.eye(4)
        self.fix[:3, :3] = np.array([[c, -q, 0], [q, c, 0], [0, 0, 1]]) * s
        self.fix[:3, 3] = -self.fix[:3, :3] @ np.array([mid[0], mid[1], lo[2]])
        self.root = bpy.data.objects.new("imported", None)
        scene.collection.objects.link(self.root)
        for o in self.objs:
            if o.parent is None:
                o.parent = self.root
        self.keys = shape_keys(self.objs)
        self.bones = {k: v for k, v in (m.bones or {}).items() if self.arm and v in self.arm.data.bones}
        if self.arm:
            self._rest()
        self.root.matrix_world = Matrix(self.fix.tolist())

    def _rest(self):
        W = self.fix @ np.array(self.arm.matrix_world)
        self.W, self.Wi = W, np.linalg.inv(W)
        self.order = [b.name for b in self.arm.data.bones]                   # parents come first
        self.local = {b.name: np.array(b.matrix_local) for b in self.arm.data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in self.arm.data.bones}
        self.rel = {n: (np.linalg.inv(self.local[p]) if p else np.eye(4)) @ self.local[n] for n, p in self.parent.items()}
        self.at = {q: (W @ self.local[n])[:3, 3] for q, n in self.bones.items()}
        self.joint = {n: q for q, n in self.bones.items()}
        for n in self.order:
            self.arm.pose.bones[n].rotation_mode = "QUATERNION"

    def pose(self, act, i: int):
        j, yaw = act.joints[i], float(act.yaw[i])
        Y = basis(yaw, 0, 0)
        self._face(act.face[i])
        hips = j[J["hips"]]
        if not self.arm or "hips" not in self.at:                  # no skeleton: it moves as one solid figure
            up = unit(j[J["neck"]] - hips) if self.d.family == "biped" else np.array([0, 0, 1.])
            tilt = swing((0, 0, 1), up) @ Y
            sq = float(act.squash[i])
            ground = np.array([*np.mean([j[J["l_foot"], :2], j[J["r_foot"], :2]], axis=0), max(0, min(j[J["l_foot"], 2], j[J["r_foot"], 2]) - self.d.foot)])
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = tilt @ np.diag([1 / math.sqrt(sq), 1 / math.sqrt(sq), sq]), ground
            self.root.matrix_world = Matrix((M @ self.fix).tolist())
            return
        self._skeleton(act, i, j, Y, hips)

    def _skeleton(self, act, i, j, Y, hips):
        turn: dict[str, np.ndarray] = {}
        seg = lambda a, b: self.at[b] - self.at[a]
        quad = self.d.family == "quad"
        core = "chest" if "chest" in self.at else "neck" if "neck" in self.at else "head"
        turn["hips"] = swing(Y @ seg("hips", core), j[J["neck" if core != "chest" else "chest"]] - hips) @ Y if core in self.at else Y
        if "chest" in self.at and "neck" in self.at:
            turn["chest"] = swing(Y @ seg("chest", "neck"), j[J["neck"]] - j[J["chest"]]) @ Y
        head = basis(*(float(v) for v in act.head[i]))
        turn["head"] = head
        if "neck" in self.at and "head" in self.at:
            turn["neck"] = swing(Y @ seg("neck", "head"), j[J["head"]] - j[J["neck"]] if quad else (j[J["head"]] - j[J["neck"]]) * .5 + head @ seg("neck", "head") * .5) @ Y
        if "jaw" in self.at:
            o = min(1.0, float(act.face[i, FI["m_open"]]))
            turn["jaw"] = head @ basis(0, .42 * o, 0)
        arm_space: dict[str, np.ndarray] = {}
        spot: dict[str, np.ndarray] = {}
        for n in self.order:
            p = self.parent[n]
            base = (arm_space[p] if p else np.eye(4)) @ self.rel[n]
            q, M = self.joint.get(n), base
            if q:
                here = (self.W @ base)[:3, 3]
                if q == "hips":
                    here = hips.copy()
                if q[2:] in ("sho", "hip") and q[:2] in ("l_", "r_"):
                    self._limb(q, here, j, Y, turn, act, i)
                spot[q] = here
                if q in turn:
                    World = np.eye(4)
                    World[:3, :3], World[:3, 3] = turn[q] @ (self.W @ self.local[n])[:3, :3], here
                    M = self.Wi @ World
            arm_space[n] = M
            self.arm.pose.bones[n].matrix_basis = Matrix((np.linalg.inv(base) @ M).tolist())

    def _limb(self, q, here, j, Y, turn, act, i):
        """Two-bone reach with the model's own bone lengths, so planted feet and holding hands stay where the performance put them."""
        s, kind = q[:2], q[2:]
        mid, end = (s + "elb", s + "hand") if kind == "sho" else (s + "knee", s + "foot")
        if mid not in self.at or end not in self.at:
            return
        l1, l2 = np.linalg.norm(self.at[mid] - self.at[q]), np.linalg.norm(self.at[end] - self.at[mid])
        goal = j[J[end]].copy()
        a0, b0, c0 = j[J[q]], j[J[mid]], j[J[end]]
        pole = b0 - (a0 + c0) / 2
        if np.linalg.norm(pole) < 1e-3:
            pole = Y[:, 0] * (1 if kind == "hip" else -1)
        if kind == "hip" or self.d.family == "quad":
            goal[2] += (self.at[end][2] - self.d.foot)                         # the model's own ankle height
        elbow, tip = ik(here, goal, l1, l2, pole, 1.0)
        turn[q] = swing(Y @ (self.at[mid] - self.at[q]), elbow - here) @ Y
        turn[mid] = swing(Y @ (self.at[end] - self.at[mid]), tip - elbow) @ Y
        if kind == "hip" or self.d.family == "quad":
            k = (0 if s == "l_" else 1) + (2 if kind == "sho" else 0)
            pitch = float(act.foot_pitch[i, k]) if act.foot_pitch.shape[1] > k else 0.0
            turn[end] = Y @ basis(0, -pitch, 0)

    def _face(self, f):
        v = {"open": f[FI["m_open"]] * (1 - .5 * f[FI["m_round"]]), "round": f[FI["m_round"]], "blink": 1 - f[FI["lid"]] / .85, "smile": f[FI["smile"]], "frown": -f[FI["smile"]], "brow_up": f[FI["brow_h"]], "brow_down": f[FI["brow_tilt"]]}
        for name, ks in self.keys.items():
            for k in ks:
                k.value = float(np.clip(v[name], 0, 1))


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        res = inspect(sys.argv[-2])
    except (ValueError, RuntimeError) as e:
        res = {"error": str(e).splitlines()[0][:300] if str(e) else "This file cannot be read."}
    Path(sys.argv[-1]).write_text(json.dumps(res), encoding="utf-8")
