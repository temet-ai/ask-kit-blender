"""Builds Weatherwax Cottage from reading.md and saves it.

    blender -b --factory-startup --python-exit-code 1 -P tools/model/save.py -- example/home.toml

save.py runs build() and keeps whatever was moved by hand in the saved file. Every number below is in reading.md, in the sheets' millimetres.
"""
import random

import parts                                                          # tools/model, put on the path by tools/model/save.py

p = parts.Plan(origin=(0.0, 7.2))                                     # the sheet's corner; the model's 0, 0 is the cottage's back left corner
CEILING, LOFT = 2.60, 2.75
FRONT = (900, 2100)


def shell():
    w = .9, 2.1
    p.wall("Wall_Street", (0, 0, 10800, 250), -.3, LOFT, [(a, b, s + .3, h + .3) for a, b, s, h in ((1200, 2700, *w), (4600, 5600, 0, 2.05), (7600, 9100, *w))])
    p.wall("Wall_Back", (0, 6950, 10800, 7200), -.3, LOFT, [(a, b, s + .3, h + .3) for a, b, s, h in ((1000, 2200, 1.2, 2.1), (2700, 3600, 0, 2.05), (7400, 8100, 1.2, 2.1))])
    p.wall("Wall_Left", (0, 250, 250, 6950), -.3, LOFT, [(4700, 5900, 1.2, 2.4)])
    p.wall("Wall_Right", (10550, 250, 10800, 6950), -.3, LOFT, [(1400, 2900, 1.2, 2.4), (5200, 6000, .3, 2.35)])
    p.wall("Wall_Front_Room", (6200, 250, 6320, 6950), 0, CEILING, [(3200, 4000, 0, 2.05), (5000, 5800, 0, 2.05)])
    p.wall("Wall_Bedroom", (6320, 4200, 10550, 4320), 0, CEILING)
    p.wall("Wall_Larder", (9000, 4320, 9120, 6950), 0, CEILING)
    p.floor("Floor_Front_Room", (250, 250, 6200, 3900), 0, mat="boards")
    p.floor("Floor_Kitchen", (250, 3900, 6200, 6950), 0, mat="stone")
    p.floor("Floor_Bedroom", (6320, 250, 10550, 4200), 0, mat="boards")
    p.floor("Floor_Bathroom", (6320, 4320, 9000, 6950), 0, mat="tiles")
    p.floor("Floor_Larder", (9120, 4320, 10550, 6950), 0, mat="stone")
    p.floor("Floor_Bedroom_Doorway", (6200, 3200, 6320, 4000), 0, mat="boards")
    p.floor("Floor_Bathroom_Doorway", (6200, 5000, 6320, 5800), 0, mat="tiles")
    p.floor("Ceiling_Right", (3800, 250, 10550, 6950), LOFT, LOFT - CEILING, "plaster")
    p.floor("Loft_Floor", (250, 250, 3800, 6950), LOFT, LOFT - CEILING, "boards")
    p.wall("Loft_Low_Wall_Street", (250, 1350, 3800, 1450), LOFT, LOFT + 1.15)
    p.wall("Loft_Low_Wall_Back", (250, 5750, 3800, 5850), LOFT, LOFT + 1.15)
    p.gable("Gable_Left", (0, 0, 250, 7200), LOFT, 45, holes=[(3000, 4200, .5, 1.5)], mat="boards")
    p.gable("Gable_Right", (10550, 0, 10800, 7200), LOFT, 45, mat="boards")
    p.roof("Roof", (0, 0, 10800, 7200), LOFT, 45)
    rail = [(p.x(3760), p.x(3800), p.y(6080), p.y(1450), LOFT + .9, LOFT + .95)]
    rail += [(p.x(3765), p.x(3795), p.y(Y) - .015, p.y(Y) + .015, LOFT, LOFT + .9) for Y in range(1500, 6100, 150)]
    parts.boxes("Loft_Rail", rail, "dark_wood", "Fittings")
    parts.boxes("Chimney", [(p.x(6260) - .35, p.x(6260) + .35, p.y(1500) - .35, p.y(1500) + .35, LOFT, 6.9)], "stone", "Roofs")


def openings():
    for name, rect, s, h, n in (("Window_Front_Room", (1200, 60, 2700, 190), .9, 2.1, 3), ("Window_Bedroom_Street", (7600, 60, 9100, 190), .9, 2.1, 3), ("Window_Sink", (1000, 7010, 2200, 7140), 1.2, 2.1, 2),
                                ("Window_Bathroom", (7400, 7010, 8100, 7140), 1.2, 2.1, 1), ("Window_Kitchen", (60, 4700, 190, 5900), .9, 2.1, 2), ("Window_Bedroom_Side", (10610, 1400, 10740, 2900), .9, 2.1, 3)):
        p.window(name, rect, 0, s, h, n)
    p.window("Window_Loft", (60, 3000, 190, 4200), LOFT, .5, 1.5, 2)
    p.door("Front_Door", (4600, 0, 5600, 250), 0, hinge="left", swing=-85, mat="cloth_red", open_=0)
    p.door("Back_Door", (2700, 6950, 3600, 7200), 0, hinge="right", swing=85, mat="oak")
    p.door("Bedroom_Door", (6200, 3200, 6320, 4000), 0, hinge="bottom", swing=-80, open_=1)
    p.door("Bathroom_Door", (6200, 5000, 6320, 5800), 0, hinge="top", swing=80, open_=.9)
    p.door("Larder_Door", (10550, 5200, 10800, 6000), 0, hinge="top", swing=85)


def rooms():
    leg = lambda x, y, h, w=.05: (x - w / 2, x + w / 2, y - w / 2, y + w / 2, 0, h)

    def table(name, at, wide, deep, high, **k):
        a, b = wide / 2, deep / 2
        return p.thing(name, at, [(-a, a, -b, b, high - .04, high), *(leg(x, y, high - .04) for x in (-a + .06, a - .06) for y in (-b + .06, b - .06))], **k)

    def chair(name, at, turn, **k):
        return p.thing(name, at, [(-.21, .21, -.21, .21, .42, .46), *(leg(x, y, .42, .04) for x in (-.18, .18) for y in (-.18, .18)), (-.21, .21, .18, .21, .46, .92)], turn=turn, **k)
    # front room
    p.thing("Rug_Front_Room", (2300, 2150), [(-1.3, 1.3, -.95, .95, 0, .012)], mat="cloth_red", bevel=0)
    feet = lambda w, d, h=.10: [(x - .03, x + .03, y - .03, y + .03, 0, h) for x in (-w + .05, w - .05) for y in (-d + .05, d - .05)]
    p.thing("Sofa", (2300, 3450), [(-1, 1, -.42, .42, .10, .42), *feet(1, .42), (-1, 1, -.42, -.20, .42, .82), (-1, -.82, -.42, .42, .42, .60), (.82, 1, -.42, .42, .42, .60), (-.80, 0, -.18, .40, .42, .54), (0, .80, -.18, .40, .42, .54)], mat="cloth_blue", bevel=.04)
    p.thing("Armchair", (750, 1900), [(-.42, .42, -.40, .40, .10, .42), *feet(.42, .40), (-.42, .42, -.40, -.20, .42, .88), (-.42, -.28, -.40, .40, .42, .60), (.28, .42, -.40, .40, .42, .60)], mat="cloth_cream", turn=-80, bevel=.04)
    table("Low_Table", (2300, 2150), 1.1, .6, .40, mat="dark_wood")
    p.thing("Stove", (5900, 1500), [(-.24, .24, -.28, .28, .08, .72), (-.18, .18, -.22, .22, 0, .08), (-.07, .07, -.07, .07, .72, 2.6)], mat="black")
    p.thing("Bookcase", (3050, 420), [(-.05, 0, -.14, .14, 0, 1.9), (.85, .90, -.14, .14, 0, 1.9), *((0, .85, -.14, .14, z, z + .03) for z in (.02, .45, .88, 1.31, 1.84)),
                                     *((.04 + i * .08, .10 + i * .08, -.10, .06, z, z + .24 + (i * 7 % 4) * .03) for z in (.05, .48, .91, 1.34) for i in range(10 - int(z * 2)))], mat="oak", bevel=0)
    # kitchen
    top, unit = .90, .60
    p.thing("Kitchen_Units", (1600, 6640), [(-1.0, 1.0, -.29, .29, 0, top - .04), (-1.02, 1.02, -.31, .30, top - .04, top)], mat=["cloth_blue", "oak"], coll="Fittings", bevel=.008)
    p.thing("Sink", (1600, 6640), [(-.30, .30, -.21, .21, top, top + .025), (-.015, .015, -.25, -.22, top, top + .28), (-.015, .015, -.22, -.04, top + .26, top + .28)], mat="steel", coll="Fittings", bevel=.005)
    p.thing("Range", (560, 5300), [(-.30, .30, -.45, .45, 0, .90), (-.31, .31, -.46, .46, .90, .93)], mat=["black", "steel"], coll="Fittings")
    table("Kitchen_Table", (2600, 5000), 1.7, .85, .75)
    for i, (x, y, t) in enumerate(((2150, 4400, 0), (3000, 4400, 0), (2150, 5600, 180), (3000, 5600, 180))):
        chair(f"Kitchen_Chair_{i + 1}", (x, y), t)
    p.stairs("Loft_Stair", (3800, 6100, 5670, 6900), 0, LOFT, 12 + 1, up="left")
    # bedroom
    p.thing("Bed", (8900, 1400), [(-.75, .75, -1.0, 1.0, .12, .34), (-.73, .73, -.98, .98, .34, .56), (-.78, .78, 1.0, 1.06, 0, 1.05), (-.66, -.06, .55, .92, .56, .68), (.06, .66, .55, .92, .56, .68), (-.76, .76, -1.0, .45, .50, .62)],
            mat=["dark_wood", "white", "dark_wood", "white", "white", "cloth_red"], bevel=.03)
    table("Bedside_Table", (7750, 620), .42, .38, .52)
    p.thing("Wardrobe", (6620, 900), [(-.28, .28, -.55, .55, 0, 1.95), (.28, .30, -.53, -.01, .09, 1.92), (.28, .30, .01, .53, .09, 1.92)], mat="oak")
    p.thing("Rug_Bedroom", (8000, 3000), [(-.9, .9, -.55, .55, 0, .012)], mat="cloth_cream", bevel=0)
    # bathroom and larder
    p.thing("Bath", (7750, 4720), [(-.85, .85, -.37, .37, 0, .10), (-.85, .85, -.37, -.30, .10, .56), (-.85, .85, .30, .37, .10, .56), (-.85, -.78, -.30, .30, .10, .56), (.78, .85, -.30, .30, .10, .56)], mat="white", coll="Fittings", bevel=.02)
    p.thing("Basin", (7750, 6740), [(-.28, .28, -.20, .20, .78, .88), (-.10, .10, -.08, .16, 0, .78)], mat="white", coll="Fittings", bevel=.02)
    p.thing("Toilet", (8650, 6560), [(-.19, .19, -.30, .30, 0, .40), (-.20, .20, -.36, -.18, .40, .80)], mat="white", coll="Fittings", bevel=.03)
    p.thing("Larder_Shelves", (9330, 5600), [(-.18, .18, -1.2, 1.2, z, z + .03) for z in (.45, .90, 1.35, 1.80)] + [(-.18, .18, y, y + .03, 0, 1.9) for y in (-1.2, 0, 1.17)]
            + [(-.10, .04, -1.05 + i * .22, -.92 + i * .22, z + .03, z + .21) for z in (.45, .90, 1.35) for i in range(9) if i != 4], mat="oak", coll="Fittings", bevel=.004)
    # loft
    p.thing("Loft_Bed", (1450, 2200), [(-.95, .95, -.45, .45, .10, .30), *feet(.95, .45), (-.93, .93, -.43, .43, .30, .48), (-.90, -.50, -.30, .30, .48, .58), (-.45, .95, -.46, .46, .42, .52)], LOFT, ["oak"] * 5 + ["white", "white", "cloth_blue"], bevel=.03)
    table("Loft_Desk", (700, 4700), .60, 1.2, .74, z=LOFT)
    chair("Loft_Chair", (1300, 4700), 90, z=LOFT)
    p.thing("Broomstick", (2600, 5300), [(-.8, .6, -.015, .015, .02, .05), (.6, 1.05, -.07, .07, .0, .13)], LOFT, ["dark_wood", "cloth_cream"], turn=20)


def lamps():
    p.lamp("Lamp_Front_Room", (2300, 2150), CEILING)
    p.lamp("Lamp_Kitchen_1", (2100, 5000), CEILING, size=.11)
    p.lamp("Lamp_Kitchen_2", (3100, 5000), CEILING, size=.11)
    p.lamp("Lamp_Bedroom", (8400, 2400), CEILING)
    p.lamp("Lamp_Bathroom", (7700, 5700), CEILING - .10, "ceiling", size=.10)
    p.lamp("Lamp_Loft", (1700, 3600), LOFT + 1.45, "ceiling", size=.12)
    p.lamp("Lamp_Porch", (4350, -60), 2.0, "wall", 30, size=.07)


def garden():
    rnd, box = random.Random(7), parts.oblong
    lawn, bed = -.12, -.04
    parts.ground("Lawn_West", [(-3.6, 8.1), (4.6, 8.1), (4.6, 13.6), (-3.6, 13.6)], lawn, "grass")
    parts.ground("Lawn_East", [(5.6, 8.1), (14.4, 8.1), (14.4, 13.6), (5.6, 13.6)], lawn, "grass")
    parts.ground("Lawn_Back", [(-3.6, -3.0), (14.4, -3.0), (14.4, 0), (0, 0), (0, 7.2), (.25, 7.2), (.25, 8.1), (-3.6, 8.1)], lawn, "grass")
    parts.ground("Bed_Herbs", box(.25, 4.6, 7.2, 8.1), bed, "soil")
    parts.ground("Bed_Bees", box(5.6, 10.8, 7.2, 8.1), bed, "soil")
    parts.ground("Path_Gate", box(4.6, 5.6, 7.2, 13.6), lawn + .02, "path")
    parts.ground("Path_Side", [(10.8, 0), (14.4, 0), (14.4, 8.1), (10.8, 8.1)], lawn - .01, "path")
    parts.ground("Bed_Cabbages", box(11.6, 13.7, 4.3, 7.0), bed + .04, "soil", deep=.15)
    parts.ground("Bed_Beans", box(11.6, 13.7, .8, 3.5), bed + .04, "soil", deep=.15)
    for i in range(8):
        parts.bush(f"Herb_{i + 1}", .6 + i * .52, 7.65 + rnd.uniform(-.12, .12), bed, rnd.uniform(.40, .55), rnd.uniform(.35, .55), rnd.choice(("leaf", "leaf_pale")), i)
    for i in range(9):
        parts.bush(f"Lavender_{i + 1}", 5.95 + i * .56, 7.65 + rnd.uniform(-.10, .10), bed, .46, rnd.uniform(.45, .60), ("flower", "leaf_pale")[i % 2], i)
    for i in range(12):
        parts.bush(f"Cabbage_{i + 1}", 11.95 + i % 3 * .70, 4.65 + i // 3 * .67, bed + .02, .44, .30, "leaf_pale", i)
    for i in range(3):
        for k in range(4):
            parts.bush(f"Beans_{i + 1}_{k + 1}", 12.0 + i * .66, 1.15 + k * .68, bed + .04, .40, 1.15, "leaf", i * 4 + k)
    for i in range(31):                                               # tall at the back and the left, so it hides nothing from the dashboard's side
        parts.bush(f"Hedge_Back_{i + 1}", -3.3 + i * .58, -2.65, lawn, .80, 1.35, "leaf", i)
    for i in range(26):
        parts.bush(f"Hedge_Left_{i + 1}", -3.25, -2.1 + i * .60, lawn, .80, 1.35, "leaf", i + 50)
    fence = [(x, x + .07, 13.50, 13.53, lawn, .68) for x in [-3.5 + i * .16 for i in range(112)] if not 4.5 < x < 5.55]
    fence += [(a, b, 13.47, 13.50, z, z + .05) for a, b in ((-3.5, 4.55), (5.62, 14.35)) for z in (.12, .46)]
    parts.boxes("Fence_Street", fence, "white", "Garden")
    gate = p.door("Gate", (4600, -6320, 5600, -6280), lawn + .02, high=.85, hinge="left", swing=80, mat="white")
    gate["loose"] = 0
    parts.tree("Apple_Tree", 11.8, 11.4, lawn, 3.1, 2.5)
    parts.tree("Pear_Tree", -1.5, 4.0, lawn, 2.9, 2.0)
    for i, (x, y) in enumerate(((7.0, 12.6), (7.9, 12.8))):
        parts.boxes(f"Beehive_{i + 1}", [(x - .24, x + .24, y - .24, y + .24, lawn + .12, .42), (x - .28, x + .28, y - .28, y + .28, .42, .50), (x - .2, x + .2, y - .2, y + .2, lawn, lawn + .12)], ["white", "slate", "oak"], "Garden", .01)


def build():
    parts.fresh("House")
    for step in (shell, openings, rooms, lamps, garden):
        step()
