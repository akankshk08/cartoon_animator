"""Mesh and material helpers for Blender."""
from __future__ import annotations
import math
import bpy
import numpy as np


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)] if isinstance(h, str) else list(h)
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)


def material(name, colour, rough=.55, sheen=0.0, sub=0.0, metal=0.0, emit=0.0, coat=0.0, noise=0.0, noise_scale=8.0, bump=0.0, colour2=None):
    m = bpy.data.materials.new(name)
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")

    def put(key, v):
        if key in b.inputs:
            b.inputs[key].default_value = v
    c = (*lin(colour), 1)
    put("Base Color", c)
    put("Roughness", rough)
    put("Metallic", metal)
    put("Sheen Weight", sheen)
    put("Sheen Roughness", .45)
    put("Subsurface Weight", sub)
    put("Subsurface Radius", (.08, .04, .03))
    put("Subsurface Scale", .5)
    put("Coat Weight", coat)
    if emit:
        put("Emission Color", c)
        put("Emission Strength", emit)
    if noise or bump:
        co = nt.nodes.new("ShaderNodeTexCoord")
        tx = nt.nodes.new("ShaderNodeTexNoise")
        tx.inputs["Scale"].default_value = noise_scale
        tx.inputs["Detail"].default_value = 4
        nt.links.new(co.outputs["Object"], tx.inputs["Vector"])
        fac = tx.outputs[0]
        if noise:
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            c2 = lin(colour2) if colour2 else tuple(v * (1 - noise) for v in c[:3])
            ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*c2, 1), c
            ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .36, .64
            nt.links.new(fac, ramp.inputs[0])
            nt.links.new(ramp.outputs[0], b.inputs["Base Color"])
        if bump:
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Strength"].default_value = bump
            bp.inputs["Distance"].default_value = .02
            nt.links.new(fac, bp.inputs["Height"])
            nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m


def grid_faces(rows: int, cols: int, close=True):
    f = []
    for r in range(rows - 1):
        for c in range(cols if close else cols - 1):
            d = (c + 1) % cols
            f.append((r * cols + c, r * cols + d, (r + 1) * cols + d, (r + 1) * cols + c))
    return f


def ends(rows: int, cols: int) -> list[tuple]:
    """Closes both ends of a tube. Without this a dark speck shows where the last ring is not quite a point."""
    return [tuple(range(cols))[::-1], tuple((rows - 1) * cols + c for c in range(cols))]


def new_mesh(name, verts, faces, mats, scene, smooth=True, subdiv=0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    for m in mats if isinstance(mats, (list, tuple)) else [mats]:
        me.materials.append(m)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    if subdiv:
        s = o.modifiers.new("s", "SUBSURF")
        s.levels = s.render_levels = subdiv
    return o


def set_verts(o, v):
    o.data.vertices.foreach_set("co", np.asarray(v, dtype=np.float32).ravel())
    o.data.update()


def sphere(name, mat, scene, rows=20, cols=28):
    """Unit sphere, pole up."""
    th = np.linspace(0, math.pi, rows)
    ph = np.linspace(0, 2 * math.pi, cols, endpoint=False)
    v = np.array([(math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)) for a in th for b in ph])
    return new_mesh(name, v, grid_faces(rows, cols), mat, scene)


def tube(path, radii, n=14, up=(0.13, .31, .94)):
    """Vertices of a round tube along a path, capped by shrinking its ends. Returns (rows * n, 3)."""
    p, r = np.asarray(path, float), np.asarray(radii, float)
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    a = np.cross(t, np.asarray(up, float))
    a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
    b = np.cross(t, a)
    q = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return (p[:, None] + r[:, None, None] * (np.cos(q)[None, :, None] * a[:, None] + np.sin(q)[None, :, None] * b[:, None])).reshape(-1, 3)


def bezier(p0, p1, p2, n=10):
    t = np.linspace(0, 1, n)[:, None]
    mid = p1 * 1.5 - (p0 + p2) * .25
    return (1 - t) ** 2 * p0 + 2 * t * (1 - t) * mid + t * t * p2


def capped(n):
    """Radius profile with rounded ends for n rings."""
    r = np.ones(n)
    r[0] = r[-1] = .02
    r[1] = r[-2] = .82
    return r


def basis(yaw, pitch, roll):
    """Columns: forward, left, up."""
    f = np.array([math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), -math.sin(pitch)])
    l0 = np.array([-math.sin(yaw), math.cos(yaw), 0])
    u0 = np.cross(f, l0)
    c, s = math.cos(roll), math.sin(roll)
    return np.c_[f, l0 * c + u0 * s, u0 * c - l0 * s]


def place(o, m3, loc, scale=(1, 1, 1)):
    from mathutils import Matrix
    m = Matrix(np.asarray(m3 * np.asarray(scale, float)).tolist()).to_4x4()
    m.translation = [float(v) for v in loc]
    o.matrix_world = m
