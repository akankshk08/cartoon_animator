"""Builds a small rigged person inside Blender, named like a Mixamo character, and saves it as GLB, FBX or BLEND. Run in the Blender process."""
import sys
import bpy
from mathutils import Vector

BONES = {"Hips": ((0, 0, 1.0), (0, 0, 1.12), None), "Spine": ((0, 0, 1.12), (0, 0, 1.26), "Hips"), "Spine2": ((0, 0, 1.26), (0, 0, 1.46), "Spine"), "Neck": ((0, 0, 1.46), (0, 0, 1.54), "Spine2"), "Head": ((0, 0, 1.54), (0, 0, 1.80), "Neck")}
for s, x in (("Left", 1), ("Right", -1)):
    BONES |= {f"{s}Shoulder": ((.03 * x, 0, 1.42), (.16 * x, 0, 1.42), "Spine2"), f"{s}Arm": ((.16 * x, 0, 1.42), (.42 * x, 0, 1.42), f"{s}Shoulder"), f"{s}ForeArm": ((.42 * x, 0, 1.42), (.68 * x, 0, 1.42), f"{s}Arm"), f"{s}Hand": ((.68 * x, 0, 1.42), (.80 * x, 0, 1.42), f"{s}ForeArm"),
              f"{s}UpLeg": ((.10 * x, 0, .98), (.10 * x, -.01, .54), "Hips"), f"{s}Leg": ((.10 * x, -.01, .54), (.10 * x, 0, .10), f"{s}UpLeg"), f"{s}Foot": ((.10 * x, 0, .10), (.10 * x, -.14, .03), f"{s}Leg")}
FAT = {"Hips": .15, "Spine": .14, "Spine2": .16, "Neck": .055, "Head": .13, "Shoulder": .06, "Arm": .055, "ForeArm": .045, "Hand": .045, "UpLeg": .085, "Leg": .06, "Foot": .055}


def colour(name, c):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (*c, 1)
    return m


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = bpy.context.scene.collection
    arm = bpy.data.objects.new("Armature", bpy.data.armatures.new("Armature"))
    col.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, (a, b, p) in BONES.items():
        e = arm.data.edit_bones.new("mixamorig:" + n)
        e.head, e.tail = a, b
        if p:
            e.parent = arm.data.edit_bones["mixamorig:" + p]
    bpy.ops.object.mode_set(mode="OBJECT")
    skin, shirt, jeans, dark = colour("skin", (.75, .45, .30)), colour("shirt", (.75, .12, .10)), colour("jeans", (.08, .13, .35)), colour("dark", (.03, .02, .03))
    v, f, w, mats = [], [], [], []
    for n, (a, b, _) in BONES.items():
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10)
        o = bpy.context.object
        A, B = Vector(a), Vector(b)
        d, r = B - A, next(FAT[k] for k in sorted(FAT, key=len, reverse=True) if n.endswith(k))
        q = d.to_track_quat("Z", "Y")
        base = len(v)
        for p in o.data.vertices:
            v.append((A + B) / 2 + q @ Vector((p.co.x * r, p.co.y * r, p.co.z * (d.length / 2 + r * .6))))
            w.append(n)
        for p in o.data.polygons:
            f.append([base + k for k in p.vertices])
            mats.append(0 if n in ("Head", "Neck") or "Hand" in n or "ForeArm" in n else 2 if "Leg" in n else 3 if "Foot" in n else 1)
        bpy.data.objects.remove(o)
    for x in (-.05, .05):                                             # eyes, and a chin that opens: one shape key, like a face made for games
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6)
        o = bpy.context.object
        base = len(v)
        v += [Vector((x, -.125, 1.70)) + p.co * .022 for p in o.data.vertices]
        w += ["Head"] * len(o.data.vertices)
        f += [[base + k for k in p.vertices] for p in o.data.polygons]
        mats += [3] * len(o.data.polygons)
        bpy.data.objects.remove(o)
    me = bpy.data.meshes.new("Body")
    me.from_pydata(v, [], f)
    for m in (skin, shirt, jeans, dark):
        me.materials.append(m)
    me.polygons.foreach_set("material_index", mats)
    me.polygons.foreach_set("use_smooth", [True] * len(f))
    o = bpy.data.objects.new("Body", me)
    col.objects.link(o)
    for n in BONES:
        o.vertex_groups.new(name="mixamorig:" + n).add([k for k, q in enumerate(w) if q == n], 1, "REPLACE")
    o.shape_key_add(name="Basis")
    k = o.shape_key_add(name="jawOpen")
    for q, p in enumerate(me.vertices):
        if w[q] == "Head" and p.co.z < 1.62 and p.co.y < 0:
            k.data[q].co.z -= .05
    o.parent = arm
    o.modifiers.new("Armature", "ARMATURE").object = arm


if __name__ == "__main__":
    build()
    for out in sys.argv[1:]:
        if out.endswith(".glb"):
            bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)
        elif out.endswith(".fbx"):
            bpy.ops.export_scene.fbx(filepath=out, add_leaf_bones=False)
        else:
            bpy.ops.wm.save_as_mainfile(filepath=out)
