"""Parts for a build script that makes a building from its drawing: walls with holes, floors, gable roofs, windows and doors that open, lamps, stairs,
furniture made of blocks, and a garden. A build script run by the blender kit's save.py can `import parts`.

    import parts; p = parts.Plan(origin=(0, 7.2))            # where the sheet's top left corner lies in the model, in metres
    p.wall("Wall_North", (0, 0, 10800, 250), 0, 2.6, holes=[(1200, 2700, .9, 2.1)])

Plan positions are the sheet's own millimetres, X to the right and Y down the sheet, so every number can be read against the drawing. Heights are metres.
Each thing is one object, named by what it is, in the collection that says what kind it is:

    Walls, Floors, Roofs, Openings, Fittings, Furniture, Lamps, Garden, Ground

A thing that opens has an `open` figure from 0 (shut) to 1 and turns on its hinge. A thing a person may pick up and move has `loose` set; save.py keeps
where it was moved to. A wall, box or span given the wrong way round, or with no size, is refused with InsideOut, naming the object.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, geometry

V = Vector


# ---------------------------------------------------------------- materials, by plain name
def _principled(name, colour, rough=.6, **more):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*colour, 1), rough
    for k, v in more.items():
        b.inputs[k].default_value = v
    return mat


def _grained(name, dark, light, scale, rough=.8, bump=.2, stretch=(1, 1, 1), detail=5):
    """Two colours mixed by noise in the model's own metres, so nothing needs unwrapping."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = _principled(name, dark, rough)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    b = nodes["Principled BSDF"]
    where, size, noise, mix, up = (nodes.new("ShaderNode" + n) for n in ("NewGeometry", "Mapping", "TexNoise", "ValToRGB", "Bump"))
    size.inputs["Scale"].default_value = stretch
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = scale, detail
    mix.color_ramp.elements[0].position, mix.color_ramp.elements[1].position = .35, .65
    mix.color_ramp.elements[0].color, mix.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    up.inputs["Strength"].default_value, up.inputs["Distance"].default_value = bump, .02
    links.new(where.outputs["Position"], size.inputs["Vector"])
    links.new(size.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], mix.inputs["Fac"])
    links.new(mix.outputs["Color"], b.inputs["Base Color"])
    links.new(noise.outputs["Fac"], up.inputs["Height"])
    links.new(up.outputs["Normal"], b.inputs["Normal"])
    return mat


def _slates(name="Mat_Slate", long=.42, course=.24):
    """Rows of slates on a roof whose ridge runs along x."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = _principled(name, (.12, .13, .15), .55)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    b = nodes["Principled BSDF"]
    where, apart, flat, rows, up = (nodes.new("ShaderNode" + n) for n in ("NewGeometry", "SeparateXYZ", "CombineXYZ", "TexBrick", "Bump"))
    for k, v in (("Color1", (.10, .11, .135, 1)), ("Color2", (.165, .175, .20, 1)), ("Mortar", (.04, .04, .05, 1)), ("Scale", 1.0), ("Mortar Size", .012), ("Brick Width", long), ("Row Height", course)):
        rows.inputs[k].default_value = v
    up.inputs["Strength"].default_value, up.inputs["Distance"].default_value = .5, .02
    links.new(where.outputs["Position"], apart.inputs[0])
    links.new(apart.outputs["X"], flat.inputs["X"])
    links.new(apart.outputs["Z"], flat.inputs["Y"])
    links.new(flat.outputs[0], rows.inputs["Vector"])
    links.new(rows.outputs["Color"], b.inputs["Base Color"])
    links.new(rows.outputs["Fac"], up.inputs["Height"])
    up.invert = True
    links.new(up.outputs["Normal"], b.inputs["Normal"])
    return mat


def _glass(name="Mat_Glass"):
    """Clear and cheap: light goes straight through, and a little of the sky shows in it."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out, through, shine, mix = (nodes.new("ShaderNode" + n) for n in ("OutputMaterial", "BsdfTransparent", "BsdfGlossy", "MixShader"))
    through.inputs["Color"].default_value, shine.inputs["Roughness"].default_value, mix.inputs[0].default_value = (.90, .95, .95, 1), .05, .12
    links.new(through.outputs[0], mix.inputs[1])
    links.new(shine.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


MATERIALS = {
    "plaster": lambda: _grained("Mat_Plaster", (.80, .77, .70), (.86, .84, .78), 3, .85, .05),
    "stone": lambda: _grained("Mat_Stone", (.30, .29, .27), (.46, .44, .40), 7, .9, .6),
    "boards": lambda: _grained("Mat_Boards", (.33, .20, .11), (.47, .31, .18), 5, .55, .08, (.25, 6, 1)),
    "oak": lambda: _grained("Mat_Oak", (.42, .27, .14), (.55, .38, .22), 6, .5, .05, (.4, 5, 5)),
    "dark_wood": lambda: _grained("Mat_DarkWood", (.10, .06, .04), (.18, .11, .07), 6, .5, .05, (.4, 5, 5)),
    "tiles": lambda: _grained("Mat_Tiles", (.50, .56, .55), (.60, .66, .64), 9, .3, .02),
    "slate": _slates,
    "white": lambda: _principled("Mat_White", (.86, .86, .84), .3),
    "black": lambda: _principled("Mat_Black", (.03, .03, .035), .4),
    "steel": lambda: _principled("Mat_Steel", (.55, .56, .58), .3, Metallic=1.0),
    "glass": _glass,
    "cloth_red": lambda: _grained("Mat_ClothRed", (.36, .06, .05), (.48, .10, .08), 60, .95, .2),
    "cloth_blue": lambda: _grained("Mat_ClothBlue", (.07, .14, .26), (.11, .20, .34), 60, .95, .2),
    "cloth_cream": lambda: _grained("Mat_ClothCream", (.68, .60, .46), (.78, .71, .58), 60, .95, .2),
    "grass": lambda: _grained("Mat_Grass", (.13, .24, .055), (.19, .32, .08), 9, .95, .9, detail=8),
    "soil": lambda: _grained("Mat_Soil", (.075, .050, .032), (.15, .10, .065), 9, .95, .8),
    "path": lambda: _grained("Mat_Path", (.44, .41, .35), (.60, .56, .48), 6, .9, .5),
    "leaf": lambda: _grained("Mat_Leaf", (.055, .15, .035), (.16, .30, .07), 8, .8, .4),
    "leaf_pale": lambda: _grained("Mat_LeafPale", (.20, .30, .16), (.38, .46, .28), 8, .8, .4),
    "flower": lambda: _principled("Mat_Flower", (.42, .18, .55), .7),
    "bark": lambda: _grained("Mat_Bark", (.12, .08, .05), (.22, .15, .10), 9, .95, .6),
}


def material(name):
    return MATERIALS[name]()


def glow(name, colour=(1, .76, .46), strength=6.0):
    """A lamp's shade. Each lamp has its own, so it can be switched by itself."""
    mat = _principled(name, (.9, .85, .75), .6)
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*colour, 1), strength
    return mat


# ---------------------------------------------------------------- meshes
def collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    return coll


def put(name, verts, faces, mat, coll, smooth=False, bevel=0.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for m in mat if isinstance(mat, (list, tuple)) else [mat]:
        me.materials.append(material(m) if isinstance(m, str) else m)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    collection(coll).objects.link(obj)
    if bevel:
        m = obj.modifiers.new("Soft edges", "BEVEL")
        m.width, m.segments, m.limit_method = bevel, 2, "ANGLE"
    return obj


class InsideOut(ValueError):
    """A wall, box or span given the wrong way round, or with no size."""


def _span(name, what, a, b):
    """Refuse a span that runs backwards or has no length: sorting it would quietly make a smaller, plausible thing out of a wrong number."""
    if not b > a:
        raise InsideOut(f"{name}: {what} runs from {a:g} to {b:g}; give it from the smaller to the larger, with some size between")


BOX = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def boxes(name, blocks, mat, coll, bevel=0.0):
    """One object of several blocks (x0, x1, y0, y1, z0, z1) in metres. `mat` is one material, or one for each block."""
    for i, (x0, x1, y0, y1, z0, z1) in enumerate(blocks):
        for what, a, b in (("x", x0, x1), ("y", y0, y1), ("z", z0, z1)):
            _span(name, f"block {i + 1} in {what}", a, b)
    verts, faces, which = [], [], []
    mats = mat if isinstance(mat, (list, tuple)) else [mat] * len(blocks)
    used = list(dict.fromkeys(mats))
    for (x0, x1, y0, y1, z0, z1), m in zip(blocks, mats):
        n = len(verts)
        verts += [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        faces += [tuple(n + i for i in f) for f in BOX]
        which += [used.index(m)] * 6
    obj = put(name, verts, faces, used, coll, bevel=bevel)
    obj.data.polygons.foreach_set("material_index", which)
    return obj


def prism(name, outline, holes, way, a, b, mat, coll):
    """An outline with holes in it, carried from a to b along x or y. Its points are (along, z)."""
    to = (lambda t, p: V((t, p[0], p[1]))) if way == "x" else (lambda t, p: V((p[0], t, p[1])))
    rings, verts, faces = [outline, *holes], [], []
    flat = [p for r in rings for p in r]
    n = len(flat)
    verts = [to(a, p) for p in flat] + [to(b, p) for p in flat]
    for tri in geometry.tessellate_polygon([[V((*p, 0)) for p in r] for r in rings]):
        faces += [tuple(tri), tuple(i + n for i in reversed(tri))]
    k = 0
    for r in rings:
        faces += [(k + i, k + (i + 1) % len(r), k + (i + 1) % len(r) + n, k + i + n) for i in range(len(r))]
        k += len(r)
    return put(name, verts, faces, mat, coll)


# ---------------------------------------------------------------- a building, read from one sheet
class Plan:
    """Builds from one sheet of a drawing. `origin` is the model's x and y, in metres, of the sheet's 0, 0."""

    def __init__(self, origin=(0.0, 0.0)):
        self.ox, self.oy = origin

    def x(self, X):
        return self.ox + X / 1000

    def y(self, Y):
        return self.oy - Y / 1000

    def box(self, X0, Y0, X1, Y1, name="a rectangle"):
        """A rectangle on the sheet, (X0, Y0, X1, Y1) with X0 < X1 and Y0 < Y1, as (x0, x1, y0, y1) in the model. Given the other way round it is refused, not sorted."""
        _span(name, "the rectangle in X (sheet mm)", X0, X1)
        _span(name, "the rectangle in Y (sheet mm)", Y0, Y1)
        return self.x(min(X0, X1)), self.x(max(X0, X1)), self.y(max(Y0, Y1)), self.y(min(Y0, Y1))

    def wall(self, name, rect, z0, z1, holes=(), mat="plaster"):
        """A straight wall: its rectangle on the sheet, its foot and its top. A hole is (from, to, sill, head): sheet millimetres along the wall, then metres above z0.
        It is one closed skin, with the edges of its holes closed, so it can be cut anywhere and still look solid."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        _span(name, "the wall's foot to top (m)", z0, z1)
        for i, (a, b, s, h) in enumerate(holes):
            _span(name, f"hole {i + 1} along the wall (sheet mm)", a, b)
            _span(name, f"hole {i + 1} from sill to head (m)", s, h)
        across = x1 - x0 >= y1 - y0                                  # the wall runs along x
        at = self.x if across else self.y
        gaps = [(*sorted((at(a), at(b))), z0 + s, z0 + h) for a, b, s, h in holes]
        lo, hi = (x0, x1) if across else (y0, y1)
        us = sorted({lo, hi, *(g[0] for g in gaps), *(g[1] for g in gaps)})
        zs = sorted({z0, z1, *(g[2] for g in gaps), *(g[3] for g in gaps)})

        def solid(i, k):
            if not (0 <= i < len(us) - 1 and 0 <= k < len(zs) - 1):
                return False
            u, z = (us[i] + us[i + 1]) / 2, (zs[k] + zs[k + 1]) / 2
            return not any(a < u < b and c < z < d for a, b, c, d in gaps)
        points, faces = {}, []

        def point(i, k, side):
            key = (i, k, side)
            if key not in points:
                t = ((y0, y1) if across else (x0, x1))[side]
                points[key] = len(points), ((us[i], t, zs[k]) if across else (t, us[i], zs[k]))
            return points[key][0]
        for i in range(len(us) - 1):
            for k in range(len(zs) - 1):
                if solid(i, k):
                    for s in (0, 1):
                        faces.append((point(i, k, s), point(i + 1, k, s), point(i + 1, k + 1, s), point(i, k + 1, s)))
                    for di, dk, a, b in ((-1, 0, (i, k), (i, k + 1)), (1, 0, (i + 1, k), (i + 1, k + 1)), (0, -1, (i, k), (i + 1, k)), (0, 1, (i, k + 1), (i + 1, k + 1))):
                        if not solid(i + di, k + dk):
                            faces.append((point(*a, 0), point(*b, 0), point(*b, 1), point(*a, 1)))
        return put(name, [p for _, p in sorted(points.values())], faces, mat, "Walls")

    def floor(self, name, rect, z, thick=.12, mat="boards", coll="Floors"):
        _span(name, "the floor's thickness (m)", 0, thick)
        return boxes(name, [(*self.box(*rect, name=name), z - thick, z)], mat, coll)

    def gable(self, name, rect, z, pitch, holes=(), mat="plaster"):
        """The triangle of wall under a roof whose ridge runs along x. `rect` is the wall on the sheet; a hole is (Y from, Y to, bottom, top), in metres above z."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        for i, (a, b, s, h) in enumerate(holes):
            _span(name, f"hole {i + 1} in Y (sheet mm)", a, b)
            _span(name, f"hole {i + 1} from bottom to top (m)", s, h)
        top = z + (y1 - y0) / 2 * math.tan(math.radians(pitch))
        cut = [[(self.y(b), z + s), (self.y(a), z + s), (self.y(a), z + h), (self.y(b), z + h)] for a, b, s, h in holes]
        return prism(name, [(y0, z), (y1, z), ((y0 + y1) / 2, top)], cut, "x", x0, x1, mat, "Walls")

    def roof(self, name, rect, z, pitch, over=.35, thick=.16, mat="slate"):
        """Two slopes with the ridge along x, from the outside of the walls in `rect`, standing on them at height z."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        t, mid, out = math.tan(math.radians(pitch)), (y0 + y1) / 2, []
        up = thick / math.cos(math.radians(pitch))
        for side, edge in (("Back", y0 - over), ("Front", y1 + over)):
            low = z - over * t
            ring = [(edge, low), (mid, z + (y1 - y0) / 2 * t), (mid, z + (y1 - y0) / 2 * t + up), (edge, low + up)]
            out.append(prism(f"{name}_{side}", ring, [], "x", x0 - over, x1 + over, mat, "Roofs"))
        return out

    def window(self, name, rect, z, sill, head, panes=2, mat="dark_wood"):
        """A frame with its glass in a hole of the wall. `rect` is the hole on the sheet."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        across, f, d = x1 - x0 >= y1 - y0, .06, .035
        lo, hi = (x0, x1) if across else (y0, y1)
        mid = (y0 + y1) / 2 if across else (x0 + x1) / 2
        _span(name, "the window from sill to head (m)", sill, head)
        z0, z1 = z + sill, z + head
        bars = [(lo, hi, z0, z0 + f), (lo, hi, z1 - f, z1), (lo, lo + f, z0, z1), (hi - f, hi, z0, z1)]
        bars += [(lo + (hi - lo) * i / panes - f / 2, lo + (hi - lo) * i / panes + f / 2, z0, z1) for i in range(1, panes)]
        turn = (lambda a, b, c, e, w: (a, b, mid - w, mid + w, c, e)) if across else (lambda a, b, c, e, w: (mid - w, mid + w, a, b, c, e))
        return boxes(name, [*(turn(*b, d) for b in bars), turn(lo + f, hi - f, z0 + f, z1 - f, .006)], [mat] * len(bars) + ["glass"], "Openings")

    def door(self, name, rect, z, high=2.05, hinge="left", swing=90, mat="oak", open_=0.0):
        """A leaf that turns on its hinge. `rect` is the opening on the sheet; `hinge` is its left or right end on the sheet (its top or bottom end for a wall that runs up the sheet)."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        across = x1 - x0 >= y1 - y0
        wide, t = (x1 - x0 if across else y1 - y0) - .01, .045
        first = hinge in ("left", "top")
        corner = V(((x0 if first else x1), (y0 + y1) / 2, z)) if across else V(((x0 + x1) / 2, (y1 if first else y0), z))
        way = 1 if first == across else -1                            # which way the leaf runs from its hinge
        leaf = (0, wide * way) if across else (-t / 2, t / 2)
        deep = (-t / 2, t / 2) if across else (0, wide * way)
        a, b = sorted(leaf), sorted(deep)
        knob = wide * way * .92
        k = (knob - .02, knob + .02, -.06, .06) if across else (-.06, .06, knob - .02, knob + .02)
        obj = boxes(name, [(*a, *b, .008, high - .006), (*k, .98, 1.02)], [mat, "black"], "Openings")
        obj.location = corner
        opens(obj, swing)
        obj["open"] = float(open_)
        return obj

    def stairs(self, name, rect, z0, z1, risers, up="left", mat="oak"):
        """A straight flight that climbs towards `up` on the sheet: left, right, top or bottom."""
        x0, x1, y0, y1 = self.box(*rect, name=name)
        rise, blocks = (z1 - z0) / risers, []
        for i in range(risers - 1):
            f0, f1, z = i / (risers - 1), (i + 1) / (risers - 1), z0 + rise * (i + 1)
            if up in ("left", "right"):
                s = [x1 + (x0 - x1) * f for f in (f0, f1)] if up == "left" else [x0 + (x1 - x0) * f for f in (f0, f1)]
                blocks.append((min(s), max(s), y0, y1, z - .05, z))
            else:
                s = [y0 + (y1 - y0) * f for f in (f0, f1)] if up == "top" else [y1 + (y0 - y1) * f for f in (f0, f1)]
                blocks.append((x0, x1, min(s), max(s), z - .05, z))
        return boxes(name, blocks, mat, "Fittings")

    # what stands in the rooms: a corner on the sheet, sizes in metres, the floor's height
    def thing(self, name, at, blocks, z=0.0, mat="oak", coll="Furniture", turn=0, bevel=.012):
        """An object of blocks (x0, x1, y0, y1, z0, z1) round its own foot, at a place on the sheet, turned by `turn` degrees. It can be picked up and moved."""
        obj = boxes(name, blocks, mat, coll, bevel)
        obj.location, obj.rotation_euler = (self.x(at[0]), self.y(at[1]), z), (0, 0, math.radians(turn))
        obj["loose"] = "floor"
        return obj

    def lamp(self, name, at, z, kind="pendant", watts=40, size=.16, drop=.55):
        """A lamp that glows and gives light: `name` is its shade, `name`_Light the light in it. Pendants hang `drop` below z, from a cord."""
        x, y = self.x(at[0]), self.y(at[1])
        foot = z - drop if kind == "pendant" else z
        mat = glow("Mat_Glow_" + name)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=size)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        shade = bpy.data.objects.new(name, me)
        shade.location = (x, y, foot)
        collection("Lamps").objects.link(shade)
        if kind == "pendant":
            boxes(name + "_Cord", [(x - .006, x + .006, y - .006, y + .006, foot + size * .9, z)], "black", "Lamps")
        light = bpy.data.lights.new(name + "_Light", "POINT")
        light.energy, light.color, light.shadow_soft_size = watts, (1, .78, .52), size
        lit = bpy.data.objects.new(name + "_Light", light)
        lit.location = (x, y, foot - size * 1.3)
        collection("Lamps").objects.link(lit)
        return shade


def opens(obj, degrees):
    """Give an object an `open` figure from 0 to 1 that turns it about its own origin."""
    obj["open"] = 0.0
    obj.id_properties_ui("open").update(min=0.0, max=1.0, description="0 is shut, 1 is open")
    drive = obj.driver_add("rotation_euler", 2).driver
    drive.type = "SCRIPTED"
    v = drive.variables.new()
    v.name, v.targets[0].id, v.targets[0].data_path = "o", obj, '["open"]'
    drive.expression = f"o * {math.radians(degrees):.6f}"


# ---------------------------------------------------------------- the garden, in the model's metres
def ground(name, ring, z, mat, deep=.5):
    """A lawn, bed or path: an outline in metres with sides, so the plot stands as a slab."""
    n = len(ring)
    tris = geometry.tessellate_polygon([[V((*p, 0)) for p in ring]])
    verts = [(*p, z) for p in ring] + [(*p, z - deep) for p in ring]
    faces = [tuple(t) for t in tris] + [tuple(i + n for i in t) for t in tris] + [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    obj = put(name, verts, faces, [mat, "soil"], "Ground")
    obj.data.polygons.foreach_set("material_index", [int(i >= len(tris)) for i in range(len(faces))])
    return obj


def oblong(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bush(name, x, y, z, wide, high, mat="leaf", seed=0):
    """A clump of leaves: many small leaf-shaped faces on a ball, each turned its own way."""
    rnd, verts, faces = random.Random(f"{name}{seed}"), [], []
    for _ in range(int(260 * max(wide, high) ** 1.5) + 60):
        a, u = rnd.uniform(0, math.tau), rnd.uniform(-.55, 1)
        r = rnd.uniform(.72, 1) * math.sqrt(max(0, 1 - u * u * .9))
        c = V((x + r * math.cos(a) * wide / 2, y + r * math.sin(a) * wide / 2, z + high * (.42 + .55 * u)))
        out = V((math.cos(a) * r, math.sin(a) * r, u + .3)).normalized()
        side = out.cross(V((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))).normalized()
        tip, s = out.cross(side), rnd.uniform(.05, .10)
        n = len(verts)
        verts += [c - tip * s, c + side * s * .6, c + tip * s * 1.2, c - side * s * .6]
        faces.append((n, n + 1, n + 2, n + 3))
    core = bmesh.new()                                               # dark inside, so one does not look through it
    bmesh.ops.create_icosphere(core, subdivisions=2, radius=1)
    n = len(verts)
    verts += [V((x + v.co.x * wide * .40, y + v.co.y * wide * .40, z + high * (.42 + .44 * v.co.z))) for v in core.verts]
    faces += [tuple(n + v.index for v in f.verts) for f in core.faces]
    core.free()
    return put(name, verts, faces, mat, "Garden")


def tree(name, x, y, z, high, wide):
    trunk = boxes(name + "_Trunk", [(x - .09, x + .09, y - .09, y + .09, z - .1, z + high * .55)], "bark", "Garden", .03)
    return trunk, bush(name, x, y, z + high * .38, wide, high * .66)


# ---------------------------------------------------------------- a fresh file
def fresh(scene="Model"):
    """Empty the file and name its scene."""
    for group in (bpy.data.objects, bpy.data.meshes, bpy.data.lights, bpy.data.materials, bpy.data.collections, bpy.data.cameras):
        for item in list(group):
            group.remove(item)
    s = bpy.context.scene
    s.name = scene
    s.unit_settings.system, s.unit_settings.length_unit = "METRIC", "METERS"
    if s.world is None:
        s.world = bpy.data.worlds.new("World")
    s.world.use_nodes = True
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.rotation_euler, sun.data.energy = (math.radians(40), 0, math.radians(150)), 3
    collection("Lamps").objects.link(sun)
    return s
