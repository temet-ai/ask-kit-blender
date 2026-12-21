Write or change a build script: the Python that makes a whole Blender model, saved by blender.save with hand edits kept; the project file, the parts library, and the rules the checks depend on.

# Build scripts

## The project

A project is a folder with a `blender.toml`:

```toml
script = "build.py"            # makes the model
file = "build/model.blend"     # where blender.save writes it

[check]                        # blender.check: what the ground is, and what may stand where there is none
ground = ["Ground"]
standing = ["Walls", "Floors"]

[plan]                         # blender.planCheck: where to cut the model and which drawing to hold it against
walls = ["Walls"]
wall_pen = 0.8                 # optional: the narrowest pen walls are drawn with, so a wall left out is found
[[plan.check]]
name = "ground floor"
heights = [1.5]                # metres to cut at
area = [-0.5, 11.3, -0.5, 7.7] # x0, x1, y0, y1 in metres: the faces judged
pdf = "plans.pdf"
page = 1
clip = [113.28, 56.64, 850.08, 623.04]   # the panel on the page, in PDF points (72 a inch)
scale = 50                     # 1:50
corner = [-1.5019, 8.7009]     # where the clip's top left corner lies in the model, in metres
[[plan.room]]                  # optional: a wall found inside a room is named
name = "Kitchen"
boxes = [[0.25, 6.2, 0.25, 3.3]]
z = [0, 2.2]

[[view]]                       # blender.render and blender.compare by name
name = "ground floor"
view = "top"
cut = 1.5
engine = "workbench"
frame = ["Walls"]
hide = ["Furniture", "Lamps", "Garden"]
reference = "ground-floor.png" # the picture this view is judged against
```

The kit's bench has a whole one: `bench/fixtures/cottage/` in the kit's folder (`(await blender.status()).kit`), with `build.py`.

## The script

`build()` makes the whole model in an empty file; `blender.save` runs it. Its own folder is on the path, so a big model can be split
into one file per part (one per wing, the garden, doors and windows, furniture, lamps) imported by `build.py`. The kit's `parts`
library is on the path too:

```python
import parts

p = parts.Plan(origin=(0.0, 7.2))     # the model's x and y of the sheet point the drawing's millimetres count from

def build():
    parts.fresh("Cottage")
    p.wall("Wall_Street", (0, 0, 10800, 250), z0=-.3, z1=2.75, holes=[(1200, 2700, 1.2, 2.4)])   # a hole: along the wall in mm; sill, head in m above z0
    p.window("Window_Front_Room", (1200, 60, 2700, 190), z=0, sill=.9, head=2.1, panes=3)
    p.door("Front_Door", (4600, 0, 5600, 250), z=0, hinge="left", swing=-85)
    p.thing("Kitchen_Table", (2600, 5000), [(-.85, .85, -.42, .42, .71, .75)], mat="oak")
```

`parts` has walls with holes, floors, gables, roofs, windows, doors that open, stairs, furniture made of blocks, lamps that glow, lawns,
beds, bushes and trees, and materials by plain name (plaster, stone, boards, oak, slate, glass, grass and more). Positions are the
sheet's own millimetres through `parts.Plan`, so every number can be found on the drawing; heights are metres. Read its source with
`blender.doc("py/parts.py")`. Any bpy code works as well: `parts` is a help, not a rule.

## What the checks and the save depend on

- One object per thing, named for what it is (`Kitchen_Table`, `Wall_Larder`), in the collection that says its kind (Walls, Floors,
  Roofs, Openings, Fittings, Furniture, Lamps, Garden, Ground). Never codes like `T-01`: the checks, the pictures and people find
  things by name and collection.
- A thing a person may pick up and move has the custom property `loose` set and stands on its own foot: `blender.save` keeps where
  it was moved to, and `blender.check` looks under it.
- A thing that opens has its origin on its hinge and an `open` figure from 0 (shut) to 1 that turns it (`parts.opens(obj, degrees)`
  adds the driver). `blender.check` swings it and names what it hits.
- Something meant to be so carries `check_skip`: `hangs` (a lamp on a cord), `into` (a cushion pressed into a sofa), `swing` (it may
  be in a door's way), `ground` (leave this ground out), `inside` (leave it out of the inside-out check). Never an exception by name.
- The ground is a slab with sides, not a sheet, so holes and cliffs can be found.
- A box, wall or span given the wrong way round is refused by `parts` with InsideOut, naming the object. Sorting it would quietly
  make a smaller box that looks right: on one model such a wall hid a 4.1 m drop in the ground.

## Working

- The script is the model. A change made anywhere else (live in Blender, by hand in a .blend) goes into the script the same day, or
  the next rebuild loses it. What a person moves, adds or deletes by hand in the saved file is kept by `blender.save`; anything else
  that writes the file loses it.
- Build only what a drawing, a photo, a video or the person shows. Where something must be there and nothing shows it, build it,
  call it a guess in a comment, and say so. Invented parts (a pergola, windows where there were none, a kerb, a fence) had to be found
  and taken out later.
- Build in this order, saving and checking after each: the outside walls and floors, the inner walls, the openings, the roofs, the
  stairs, the fittings and furniture, the lamps, the garden. Run the plan check as soon as the walls stand.
- A fact true of the whole model (every window double glazed) goes into the part that makes it, once.
- When a block of the model moves, check every object against a build made before the move, not a few: after one wing moved 1.83 m,
  spot checks passed while a wall had turned inside out, a planter floated, a door was left without its wall, and the ground had a
  4 m cliff. `blender.check` and `blender.planCheck` cover the whole model.
- A material that looks wrong: find which object and material fill the pixels in question first, and compare the texture's feature
  size with a pixel: a gravel of 26 mm stones seen at 60 mm a pixel averages to grey whatever the node tree. The Mix node has one
  A and one B socket for each data type, all named A and B. A string key matches the name, never the identifier (`inputs['A_Color']`
  is a KeyError), and which A it returns has changed between Blender versions: one build got the number socket, and the colour kept its
  default without an error. Write the index `blender.api(["ShaderNodeMix"])` gives (`inputs[6]`), or
  `next(s for s in node.inputs if s.identifier == "A_Color")`.
- Edit a script with `blender.edit`: the old text must occur exactly once, so an edit never lands on the wrong loop.

## Done when

`blender.save` ends with `SAVED`; `blender.check` finds nothing; `blender.planCheck` has nothing off and nothing missing; a thing moved
by hand is where it was left after a rebuild; every guess is named as one.
