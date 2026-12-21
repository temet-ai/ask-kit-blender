"""Weatherwax Cottage with faults put in on purpose, for the blender kit's bench. Every fault is one a build script really made once.

- Wall_Larder stands 60 mm east of where the ground-floor plan draws it.
- Wall_Bedroom, between the bedroom and the bathroom, is left out.
- The Cauldron stands in the swing of the Front_Door, which opens inwards.
- Greebo (the cat's basket) floats 25 cm above the bedroom floor.
- The Luggage is sunk 10 cm into the bedroom floor.
- The east lawn has a hole of about a metre square in it. (Moving the larder wall and leaving out the bedroom wall also leave slots in the floor.)
- Lawn_West stands 60 cm above the path beside it, with nothing holding up the step.
- Chimney_Pot is given inside out: every face points inwards.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cottage"))
import build as cottage  # noqa: E402
import parts  # noqa: E402
from build import p  # noqa: E402


def shell():
    """The cottage's shell, with the larder wall moved and the bedroom wall left out."""
    real = p.wall

    def wall(name, rect, *a, **k):
        if name == "Wall_Bedroom":
            return None
        if name == "Wall_Larder":
            rect = (rect[0] + 60, rect[1], rect[2] + 60, rect[3])
        return real(name, rect, *a, **k)
    p.wall = wall
    try:
        cottage.shell()
    finally:
        p.wall = real


def faults():
    p.thing("Cauldron", (5100, 600), [(-.30, .30, -.30, .30, 0, .55)], mat="black")
    p.thing("Greebo", (8000, 3000), [(-.25, .25, -.18, .18, .25, .40)], mat="cloth_cream")
    p.thing("Luggage", (7300, 2000), [(-.40, .40, -.25, .25, -.10, .45)], mat="oak")
    lawn = -.12
    east = bpy.data.objects["Lawn_East"]
    bpy.data.objects.remove(east, do_unlink=True)
    box = parts.oblong
    for i, ring in enumerate((box(5.6, 14.4, 8.1, 10.5), box(5.6, 14.4, 11.5, 13.6), box(5.6, 9.0, 10.5, 11.5), box(10.0, 14.4, 10.5, 11.5))):
        parts.ground(f"Lawn_East_{i + 1}", ring, lawn, "grass")
    bpy.data.objects["Lawn_West"].location.z += .6
    # a pot given inside out: its faces wound the wrong way, and nothing put right
    x, y, z = p.x(6260), p.y(1500), 6.9
    verts = [(x + dx, y + dy, z + dz) for dx in (-.12, .12) for dy in (-.12, .12) for dz in (0, .30)]
    faces = [tuple(reversed(f)) for f in parts.BOX]
    me = bpy.data.meshes.new("Chimney_Pot")
    me.from_pydata(verts, [], faces)
    me.materials.append(parts.material("stone"))
    pot = bpy.data.objects.new("Chimney_Pot", me)
    parts.collection("Roofs").objects.link(pot)


def build():
    parts.fresh("Weatherwax Cottage")
    shell()
    for step in (cottage.openings, cottage.rooms, cottage.lamps, cottage.garden, faults):
        step()
