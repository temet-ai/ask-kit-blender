"""Checks a model against itself: what opens hits nothing, loose things stand, the ground has no holes or cliffs, and no shape is inside out.

    blender -b MODEL.blend --factory-startup --python-exit-code 1 -P py/model_check.py -- ARGS.json
    ARGS.json: {"ground": ["Ground"], "standing": ["Walls", "Floors"], "result": "path/result.json"}

It prints one line for each of these, and ends with an error when there is any:

- openings: every object with an `open` figure is put at 0, 1/4, 1/2, 3/4 and 1 while everything else is shut, and each object it runs into
  by more than 4 mm is named with the figures it hits at. Near its hinge, what it hangs in (the wall, its frame: whatever is within 3 cm of the
  hinge at half its height) does not count; further out it does, so a door that swings back into its own wall is found;
- loose things: every object with `loose` set that has nothing under its foot within 3 cm, or goes into a wall, a floor or another object
  by more than 3 cm;
- ground: rays straight down every 25 cm over the ground collections. A hole is a place with no ground and nothing standing on it (the `standing`
  collections) and ground on all four sides of it; a cliff is a step of more than 30 cm between neighbours with nothing standing in the step,
  such as a retaining wall;
- inside out: every closed mesh whose faces point inwards (its volume comes out below zero), and every closed mesh with no volume.

Something that is meant to be so carries `check_skip`, one or more of these words: `hangs` (it may hang: a lamp on a cord, a picture),
`into` (it may press into what it touches: a cushion, a pot on a wire shelf), `swing` (it may be in the way of a door, or this door may hit
things), `ground` (leave this piece of ground out), `inside` (leave it out of the inside-out check). Never by name. Nothing is saved.
"""
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

ARGS = kit.args()
GROUND = ARGS.get("ground") or ["Ground"]
STANDING = ARGS.get("standing") or ["Walls", "Floors"]

SWING, HINGE, NEAR = .004, .03, .30                                   # metres: what a swing may touch by, how near the hinge its wall is, how far from the hinge that wall stops being excused
POSES = (0.0, .25, .5, .75, 1.0)
GAP, INTO = .03, .03                                                  # a loose thing stands when something is this near under its foot, and may go this far into things
GRID, CLIFF = .25, .30                                                # the ground's rays, and the step that is a cliff
CUBE = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
DOWN = Vector((0, 0, -1))


def skips(o):
    return set(str(o.get("check_skip", "")).replace(",", " ").split())


def where(v):
    return f"({v.x:.2f}, {v.y:.2f}, {v.z:.2f})"


def fig(t):
    return {0.0: "0", .25: "1/4", .5: "1/2", .75: "3/4", 1.0: "1"}.get(t, f"{t:g}")


def islands(o):
    """The object's separate pieces as boxes (lo, hi) in its own axes."""
    me = o.data
    up = list(range(len(me.vertices)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for e in me.edges:
        a, b = root(e.vertices[0]), root(e.vertices[1])
        up[a] = b
    groups = {}
    for v in me.vertices:
        groups.setdefault(root(v.index), []).append(v.co)
    return [([min(c[k] for c in g) for k in range(3)], [max(c[k] for c in g) for k in range(3)]) for g in groups.values()]


def shrunk(boxes, by):
    """Each box pulled in by `by` on every side, but never to nothing."""
    out = []
    for lo, hi in boxes:
        d = [min(by, (hi[k] - lo[k]) / 2 - .0004) for k in range(3)]
        out.append(([lo[k] + max(d[k], 0) for k in range(3)], [hi[k] - max(d[k], 0) for k in range(3)]))
    return out


def box_tree(boxes, m):
    verts, polys = [], []
    for lo, hi in boxes:
        n = len(verts)
        verts += [m @ Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        polys += [tuple(n + i for i in f) for f in CUBE]
    if not verts:
        return None, None, None
    return BVHTree.FromPolygons(verts, polys), [min(v[k] for v in verts) for k in range(3)], [max(v[k] for v in verts) for k in range(3)]


def centres(boxes, m):
    return [m @ Vector([(lo[k] + hi[k]) / 2 for k in range(3)]) for lo, hi in boxes]


def within(tree, points):
    """Whether any of the points lies inside a closed surface: behind the nearest face."""
    for p in points:
        at, normal, _i, _d = tree.find_nearest(p)
        if at is not None and (at - p).dot(normal) > 1e-6:
            return True
    return False


def apart(a, b):
    return any(a[1][k] < b[0][k] or a[0][k] > b[1][k] for k in range(3))


class Scene:
    """Every mesh in the world's metres, made once and kept."""

    def __init__(self):
        self.graph = bpy.context.evaluated_depsgraph_get()
        self.meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()]
        self._trees, self._closed = {}, {}

    def surface(self, o):
        if o.name not in self._trees:
            ev = o.evaluated_get(self.graph)
            me = ev.to_mesh()
            m = o.matrix_world
            vs = [m @ v.co for v in me.vertices]
            ps = [tuple(p.vertices) for p in me.polygons]
            edges = {}
            for p in me.polygons:
                for k in p.edge_keys:
                    edges[k] = edges.get(k, 0) + 1
            ev.to_mesh_clear()
            self._closed[o.name] = bool(edges) and all(n == 2 for n in edges.values())
            self._trees[o.name] = (BVHTree.FromPolygons(vs, ps), [min(v[k] for v in vs) for k in range(3)], [max(v[k] for v in vs) for k in range(3)]) if vs else (None, None, None)
        return self._trees[o.name]

    def closed(self, o):
        """A surface with an inside, so a piece can be found lying wholly in it."""
        self.surface(o)
        return self._closed[o.name]

    def merged(self, objects):
        verts, polys = [], []
        for o in objects:
            ev = o.evaluated_get(self.graph)
            me = ev.to_mesh()
            n = len(verts)
            verts += [o.matrix_world @ v.co for v in me.vertices]
            polys += [tuple(n + i for i in p.vertices) for p in me.polygons]
            ev.to_mesh_clear()
        return BVHTree.FromPolygons(verts, polys) if verts else None


def settle():
    bpy.context.view_layer.update()


def openings(sc, report):
    movers = [o for o in sc.meshes if "open" in o.keys()]
    report.append(f"== openings: {len(movers)} things that open, each swung through {', '.join(fig(t) for t in POSES)} with everything else shut")
    for o in movers:
        if "swing" in skips(o):
            continue
        hinge = o.matrix_world.translation.copy()
        pieces = islands(o)
        top = max(hi[2] for _, hi in pieces)
        mid = o.matrix_world @ Vector((0, 0, top / 2))
        home_of = {b.name for b in sc.meshes if b != o and sc.surface(b)[0] and (sc.surface(b)[0].find_nearest(mid, HINGE)[0] is not None)}
        near, far = [], []                                                    # the pieces close to the hinge, and those further out
        for lo, hi in shrunk(pieces, SWING):
            xs = sorted({lo[0], hi[0], *(c for c in (-NEAR, NEAR) if lo[0] < c < hi[0])})
            ys = sorted({lo[1], hi[1], *(c for c in (-NEAR, NEAR) if lo[1] < c < hi[1])})
            for x0, x1 in zip(xs, xs[1:]):
                for y0, y1 in zip(ys, ys[1:]):
                    cell = ([x0, y0, lo[2]], [x1, y1, hi[2]])
                    (near if -NEAR <= x0 and x1 <= NEAR and -NEAR <= y0 and y1 <= NEAR else far).append(cell)
        shut = o.matrix_world.copy()
        hits, moved = {}, False
        for t in POSES:
            o["open"] = t
            o.update_tag()
            settle()
            m = o.matrix_world.copy()
            moved |= any(abs(a - b) > 1e-4 for r1, r2 in zip(m, shut) for a, b in zip(r1, r2))
            for part, excused in ((far, set()), (near, home_of)):
                tree, lo, hi = box_tree(part, m)
                if tree is None:
                    continue
                for b in sc.meshes:
                    if b == o or b.name in excused or "swing" in skips(b):
                        continue
                    bt, blo, bhi = sc.surface(b)
                    if bt is None or apart((lo, hi), (blo, bhi)):
                        continue
                    if tree.overlap(bt) or sc.closed(b) and within(bt, centres(part, m)):
                        hits.setdefault(b.name, []).append(t)
        o["open"] = 0.0
        o.update_tag()
        settle()
        if not moved:
            report.append(f"   STILL    {o.name}: its `open` figure does not turn it (no driver on it?)")
        for name, ts in sorted(hits.items()):
            report.append(f"   HITS     {o.name}, open at {', '.join(fig(t) for t in sorted(set(ts)))}, goes into {name} (hinge at {where(hinge)})")
    return movers


def loose_things(sc, report):
    things = [o for o in sc.meshes if o.get("loose")]
    report.append(f"== loose things: {len(things)} that can be picked up")
    scene = bpy.context.scene
    for o in things:
        if "hangs" in skips(o):
            continue
        c = [o.matrix_world @ Vector(b) for b in o.bound_box]
        lo, hi = [min(q[k] for q in c) for k in range(3)], [max(q[k] for q in c) for k in range(3)]
        best = None
        for fx in (.02, .1, .25, .5, .75, .9, .98):
            for fy in (.02, .1, .25, .5, .75, .9, .98):
                p = Vector((lo[0] + (hi[0] - lo[0]) * fx, lo[1] + (hi[1] - lo[1]) * fy, lo[2] + .004))
                for _ in range(8):
                    hit, at, normal, _i, what, _m = scene.ray_cast(sc.graph, p, DOWN, distance=3)
                    if hit and what.original == o:
                        p = at + DOWN * .0005
                        continue
                    break
                if not hit:
                    continue
                gap = 0.0 if normal.z < 0 else lo[2] - at.z                  # from inside something: it is in it, not above it
                if best is None or abs(gap) < abs(best):
                    best = gap
        if best is None or best > GAP:
            report.append(f"   HANGS    {o.name}: nothing under its foot within {GAP * 100:.0f} cm" + (f", the nearest is {best:.2f} m below" if best is not None else ", nothing below at all"))
    own = {o.name: islands(o) for o in things}
    seen = set()
    for a in things:
        if "into" in skips(a):
            continue
        full = box_tree(shrunk(own[a.name], INTO), a.matrix_world)
        half = box_tree(shrunk(own[a.name], INTO / 2), a.matrix_world)
        for b in sc.meshes:
            if b == a or "into" in skips(b):
                continue
            if b.name in own:
                pair = tuple(sorted((a.name, b.name)))
                if pair in seen:
                    continue
                seen.add(pair)
                mine, theirs, inside = half, box_tree(shrunk(own[b.name], INTO / 2), b.matrix_world), True
            else:
                mine, theirs, inside = full, sc.surface(b), sc.closed(b)
            if mine[0] is None or theirs[0] is None or apart(mine[1:], theirs[1:]):
                continue
            if mine[0].overlap(theirs[0]) or inside and within(theirs[0], centres(own[a.name], a.matrix_world)):
                report.append(f"   INTO     {a.name} goes into {b.name} by more than {INTO * 100:.0f} cm")
    return things


def ground(sc, report):
    pieces = {o.name: o for name in GROUND for c in [bpy.data.collections.get(name)] if c for o in c.all_objects if o.type == "MESH" and "ground" not in skips(o)}
    pieces = list(pieces.values())
    if not pieces:
        report.append(f"== ground: no objects in {', '.join(GROUND)}, nothing to look at")
        return
    land = sc.merged(pieces)
    standing = sc.merged([o for o in sc.meshes if {c.name for c in o.users_collection} & set(STANDING)])
    names = {o.name for o in pieces}
    others = sc.merged([o for o in sc.meshes if o.name not in names and not o.get("loose")])
    c = [o.matrix_world @ Vector(b) for o in pieces for b in o.bound_box]
    lo, hi = [min(q[k] for q in c) for k in range(3)], [max(q[k] for q in c) for k in range(3)]
    nx, ny = max(1, round((hi[0] - lo[0]) / GRID)), max(1, round((hi[1] - lo[1]) / GRID))
    sx, sy = (hi[0] - lo[0]) / nx, (hi[1] - lo[1]) / ny
    above, z = {}, hi[2] + 1

    def at(i, j):
        return lo[0] + (i + .5) * sx, lo[1] + (j + .5) * sy
    for i in range(nx):
        for j in range(ny):
            hit = land.ray_cast(Vector((*at(i, j), z)), DOWN, z - lo[2] + 1)
            above[i, j] = hit[0].z if hit[0] else None
    report.append(f"== ground: {len(pieces)} pieces, {nx * ny} rays {GRID * 100:.0f} cm apart")
    holes = set()
    for (i, j), h in above.items():
        if h is not None:
            continue
        if standing and standing.ray_cast(Vector((*at(i, j), z)), DOWN, z - lo[2] + 1)[0]:
            continue                                                         # under something that stands there
        sides = ([above[k, j] for k in range(i)], [above[k, j] for k in range(i + 1, nx)], [above[i, k] for k in range(j)], [above[i, k] for k in range(j + 1, ny)])
        if all(any(v is not None for v in s) for s in sides):
            holes.add((i, j))
    for group in clumps(holes):
        xs, ys = [at(i, j)[0] for i, j in group], [at(i, j)[1] for i, j in group]
        report.append(f"   HOLE     no ground from x {min(xs) - sx / 2:.2f} to {max(xs) + sx / 2:.2f}, y {min(ys) - sy / 2:.2f} to {max(ys) + sy / 2:.2f}, and nothing built there")
    steps = {}
    for (i, j), h in above.items():
        for k, l in ((i + 1, j), (i, j + 1)):
            g = above.get((k, l))
            if h is None or g is None or abs(h - g) <= CLIFF:
                continue
            a, b = Vector((*at(i, j), 0)), Vector((*at(k, l), 0))
            low = min(h, g)
            wall = False
            for dz in (.05, abs(h - g) / 2):
                for p, q in ((a, b), (b, a)):
                    p, q = p + Vector((0, 0, low + dz)), q + Vector((0, 0, low + dz))
                    wall |= bool(others and others.ray_cast(p, q - p, (q - p).length)[0])
            if not wall:
                for cell in ((i, j), (k, l)):
                    steps[cell] = max(steps.get(cell, 0), abs(h - g))
    for group in clumps(set(steps)):
        xs, ys = [at(i, j)[0] for i, j in group], [at(i, j)[1] for i, j in group]
        report.append(f"   CLIFF    the ground drops {max(steps[c] for c in group):.2f} m with no wall in the step, from x {min(xs):.2f} to {max(xs):.2f}, y {min(ys):.2f} to {max(ys):.2f}")


def clumps(cells):
    """Cells that touch, in groups."""
    left, out = set(cells), []
    while left:
        todo, group = [left.pop()], []
        while todo:
            i, j = todo.pop()
            group.append((i, j))
            for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if n in left:
                    left.remove(n)
                    todo.append(n)
        out.append(group)
    return sorted(out)


def inside_out(sc, report):
    """A closed mesh whose faces point inwards has a volume below zero; one with no volume at all is flat or folded on itself."""
    shapes = [o for o in sc.meshes if "inside" not in skips(o)]
    seen, lines = 0, []
    for o in shapes:
        ev = o.evaluated_get(sc.graph)
        me = ev.to_mesh()
        m = o.matrix_world
        vs = [m @ v.co for v in me.vertices]
        edges = {}
        for p in me.polygons:
            for k in p.edge_keys:
                edges[k] = edges.get(k, 0) + 1
        closed = bool(edges) and all(n == 2 for n in edges.values())
        volume = 0.0
        if closed:
            for p in me.polygons:
                ids = list(p.vertices)
                for i in range(1, len(ids) - 1):
                    volume += vs[ids[0]].dot(vs[ids[i]].cross(vs[ids[i + 1]])) / 6
        ev.to_mesh_clear()
        if not closed:
            continue
        seen += 1
        if volume < -1e-6:
            lines.append(f"   INSIDE   {o.name}: its faces point inwards (volume {volume:.3f} m3)")
        elif abs(volume) <= 1e-6:
            lines.append(f"   FLAT     {o.name}: a closed shape with no volume")
    report.append(f"== inside out: {seen} closed shapes looked at")
    report.extend(lines)


def main():
    movers = [o for o in bpy.context.scene.objects if "open" in o.keys()]
    was = {o.name: o["open"] for o in movers}
    for o in movers:
        o["open"] = 0.0
        o.update_tag()
    settle()
    sc = Scene()
    report = [f"{bpy.data.filepath}"]
    openings(sc, report)
    loose_things(sc, report)
    ground(sc, report)
    inside_out(sc, report)
    for o in movers:
        o["open"] = was[o.name]
    found = [r.strip() for r in report if r.startswith("   ")]
    for r in report:
        print(r)
    print(f"{len(found) or 'nothing'} to look at", flush=True)
    kit.done(ARGS, {"ok": not found, "file": bpy.data.filepath, "found": found, "report": report})
    if found:
        sys.exit(1)


main()
