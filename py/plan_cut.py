"""Cuts a model's walls at given heights, for the plan check; and finds walls that stand inside a room.

    blender -b MODEL.blend --factory-startup --python-exit-code 1 -P py/plan_cut.py -- ARGS.json
    ARGS.json: {"walls": ["Walls"], "checks": [{"name": "ground floor", "heights": [1.5]}],
                "rooms": [{"name": "Kitchen", "boxes": [[x0, x1, y0, y1]], "z": [0, 2.2]}], "result": "path/cuts.json"}

The result has, for each check, every wall face cut at each height as a piece of line (name, z, x0, y0, x1, y1) in metres; and for each room,
the walls found inside it. Faces that lie flat (floors, tops) are left out. Nothing is saved.
"""
import os
import sys

import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

CUBE = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]

a = kit.args()
coll = set(a.get("walls") or ["Walls"])
graph = bpy.context.evaluated_depsgraph_get()
walls = []
for o in bpy.context.scene.objects:
    if o.type == "MESH" and {c.name for c in o.users_collection} & coll:
        ev = o.evaluated_get(graph)
        me = ev.to_mesh()
        walls.append((o.name, [o.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons]))
        ev.to_mesh_clear()
if not walls:
    have = sorted(c.name for c in bpy.data.collections)
    kit.fail(a, f"no meshes in the collections {sorted(coll)}; this file has: {', '.join(have) or 'no collections'}")

cuts = {}
for check in a.get("checks", []):
    rows = []
    for z in check["heights"]:
        z += 1e-4                                                       # never just on an edge
        for name, vs, polys in walls:
            for p in polys:
                if abs(geometry.normal([vs[i] for i in p]).z) > .1:
                    continue
                hit = [vs[i].lerp(vs[j], (z - vs[i].z) / (vs[j].z - vs[i].z)) for i, j in zip(p, p[1:] + p[:1]) if (vs[i].z - z) * (vs[j].z - z) < 0]
                if len(hit) == 2:
                    rows.append((name, z, hit[0].x, hit[0].y, hit[1].x, hit[1].y))
    cuts[check["name"]] = rows

rooms = {}
for r in a.get("rooms", []):
    z0, z1 = r.get("z", [0, 2.2])
    for x0, x1, y0, y1 in r["boxes"]:
        box = [Vector((x, y, z)) for x in (x0 + .02, x1 - .02) for y in (y0 + .02, y1 - .02) for z in (z0 + .05, z1 - .05)]
        tree = BVHTree.FromPolygons(box, CUBE)
        for name, vs, polys in walls:
            inside = any(all(box[0][k] < v[k] < box[7][k] for k in range(3)) for v in vs)
            if inside or BVHTree.FromPolygons(vs, polys).overlap(tree):
                rooms.setdefault(r["name"], []).append(name)

kit.done(a, {"ok": True, "cuts": cuts, "rooms": rooms, "walls": len(walls)})
print("CUT", len(walls), "walls", flush=True)
