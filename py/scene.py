"""What a .blend file holds, and what was done to it by hand since its build.

    blender -b MODEL.blend --factory-startup --python-exit-code 1 -P py/scene.py -- ARGS.json
    ARGS.json: {"names": "regex, optional", "collection": "name, optional", "limit": 200, "result": "path/result.json"}

Lists the collections with their objects, each object's type, place, size and the custom properties the kit reads (`loose`, `open`,
`check_skip`), the cameras, and missing pictures. With the `Built` text that save.py writes, it also says which loose objects were moved
since the build, which objects were added and which loose ones deleted: what the next save keeps.
"""
import json
import os
import re
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

a = kit.args()
pick = re.compile(a["names"], re.I) if a.get("names") else None
only = a.get("collection")
limit = int(a.get("limit") or 200)
scene = bpy.context.scene


def size(o):
    if o.type != "MESH":
        return None
    c = [o.matrix_world @ Vector(b) for b in o.bound_box]
    return [round(max(p[k] for p in c) - min(p[k] for p in c), 3) for k in range(3)]


def props(o):
    out = {}
    for k in ("loose", "open", "check_skip"):
        if k in o.keys():
            v = o[k]
            out[k] = v if isinstance(v, (int, float, str)) else str(v)
    return out


def place(o):
    return [round(v, 5) for v in (*o.location, *o.rotation_euler, *o.scale)]


objects = []
for o in scene.objects:
    colls = kit.collections_of(o)
    if pick and not pick.search(o.name):
        continue
    if only and only not in colls:
        continue
    row = {"name": o.name, "type": o.type, "collections": colls, "location": kit.where(o.location)}
    s = size(o)
    if s:
        row["size"] = s
    if any(abs(r) > 1e-6 for r in o.rotation_euler):
        row["rotation_deg"] = [round(r * 57.29578, 1) for r in o.rotation_euler]
    row.update(props(o))
    if o.hide_render or o.hide_get():
        row["hidden"] = True
    objects.append(row)

colls = {}
for c in bpy.data.collections:
    colls[c.name] = len(c.objects)
loose_in_root = [o.name for o in scene.collection.objects]

hand = None
text = bpy.data.texts.get("Built")
if text:
    built = json.loads(text.as_string())
    names = {o.name for o in scene.objects}
    was = set(built["names"])
    moved = [n for n, p in built["places"].items() if n in names and max(abs(x - y) for x, y in zip(place(scene.objects[n]), p)) > 5e-4]
    hand = {"built_at": built.get("at"), "script": built.get("script"), "moved": moved,
            "added": sorted(n for n in names if n not in was),
            "deleted": sorted(n for n in built["places"] if n not in names),
            "deleted_not_loose": sorted(n for n in was if n not in names and n not in built["places"])}

missing = [i.filepath for i in bpy.data.images if i.source == "FILE" and not os.path.exists(bpy.path.abspath(i.filepath))]
result = {
    "ok": True,
    "file": bpy.data.filepath,
    "scene": scene.name,
    "objects_total": len(scene.objects),
    "objects_listed": len(objects),
    "collections": colls,
    "in_scene_root": loose_in_root[:50],
    "cameras": [o.name for o in scene.objects if o.type == "CAMERA"],
    "active_camera": scene.camera.name if scene.camera else None,
    "made_by_build": bool(text),
    "hand_edits_since_build": hand,
    "missing_images": missing,
    "objects": objects[:limit],
}
if len(objects) > limit:
    result["cut"] = f"{len(objects) - limit} more objects not listed: narrow with names or collection"
kit.done(a, result)
print("SCENE", bpy.data.filepath, len(scene.objects), "objects", flush=True)
