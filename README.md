# ask-kit-blender

An [ask-kit](https://github.com/temet-ai/ask-kit) kit that lets your coding agent's `ask` tool work with Blender models made by a
build script. It builds and saves a model headless while keeping what a person did to the saved file by hand in Blender: where they
moved an object marked `loose`, which loose objects they deleted, and every object they added (anything else comes back as the script
makes it). It checks the model against its drawing and against itself; renders a view and has it judged against a reference picture; looks up Blender's exact
Python names; and works in an open Blender through the official Blender MCP server.

It came out of [floorplan](https://github.com/temet-ai/floorplan), which builds a house in Blender from its architect's drawings. Nothing
in it is about houses: any model a script makes works, and the parts library for walls, doors and furniture is there to use or ignore.

Questions from its bench:

- In bench/fixtures/cottage, what was done to the model by hand since it was last built from its script?
- Check the model in bench/fixtures/broken-cottage: does any door hit something when it opens, does anything float or sink, is there a
  hole in the ground, and is any shape inside out?
- Do the walls of that model match its ground-floor plan drawing? Which wall is off, and by how much?
- In Blender's Mix shader node set to colour, which input sockets take the two colours?
- Render the ground floor as a plan and judge it against the drawing. Which walls differ?

## Install

You need [ask-kit](https://github.com/temet-ai/ask-kit#set-it-up) 0.2.0 or newer, Blender 5.1 or newer, Node.js, and Python 3.11 or newer for the
kit's own environment.

Paste this into your agent:

```
Read ~/.config/ask-kit/AGENTS.md, then add this kit: github.com/temet-ai/ask-kit-blender
```

Or run it yourself:

```sh
ask-kit kit install temet-ai/ask-kit-blender        # shows what it reads, changes and runs
ask-kit kit install temet-ai/ask-kit-blender --yes  # installs it and runs build.sh
```

`build.sh` makes the kit's Python environment in its folder, `.venv`, with pymupdf and Pillow for the plan check, and numpy and scipy
for the scripts of blender-anything (a vendored skill that rebuilds a scene in Blender from a phone video). It uses `uv` when it is there, else `python3 -m venv`.

Two more programs are optional:

- The official [Blender MCP server](https://www.blender.org/lab/mcp-server/) (`uv tool install "git+https://projects.blender.org/lab/blender_mcp"`)
  and its add-on in Blender, for live work in an open Blender. The package also carries Blender's Python API reference and manual,
  which the kit searches. Without it, everything headless still works.
- The `claude` CLI, for `compare`: it runs a fresh Claude Opus that is given only the two pictures.

Restart your agents so `ask` lists `blender`.

## A project

A model is a folder with a build script and a `blender.toml`:

```toml
script = "build.py"            # has build(), which makes the whole model in an empty file
file = "build/model.blend"     # where the kit saves it

[[view]]
name = "ground floor"
view = "top"                   # straight down; cut = the plan's cut height
cut = 1.5
engine = "workbench"
hide = ["Furniture", "Lamps", "Garden"]
reference = "ground-floor.png" # the drawing this view is judged against
```

With it, "rebuild and check my model" needs no paths. `[check]` and `[plan]` tables set up the model check and the plan check;
`skills/build-scripts.md` has every key, and `bench/fixtures/cottage/blender.toml` is a whole one.

## What it carries

| | |
|---|---|
| `blender` global | `save` (build and save, keeping hand edits to loose objects and added objects), `scene` (what a .blend holds and what was changed by hand), `check`, `planCheck`, `run` (bpy code headless), `api` (exact names from the installed Blender), `docs` and `doc` (Blender's API reference and manual), `render`, `compare`, `edit` (a build script), `open`, `live` and `liveTools` (the MCP server's tools in an open Blender), `wait` and `jobs` |
| Scripts | `status`, `build`, `check` (the model check, then the plan check), `scene`, `render`, `compare`, `api`: each also runs without a language model, `ask-kit run blender check project=path` |
| Roles | `picture-comparer` for whether a render matches its drawing, photo or frame; `blender-live` for work in an open Blender |
| Skills | `build-scripts`, `checking`, `live-setup`, and nine Blender skills: Python scripting, modeling and modifiers, shader nodes, geometry nodes, scene and rendering, compositing, animation and rigging, physics, and blender-anything (a scene rebuilt from a phone video at true scale) |
| Python | `py/` runs inside Blender (save, scene, the model check, the plan cut, render, run, api, and the `parts` library); `tools/plan_check.py` runs in the kit's environment |

The Blender skills are copied unchanged from [ra100/blender-claude-plugin](https://github.com/ra100/blender-claude-plugin) and
[TiElixir/blender-anything](https://github.com/TiElixir/blender-anything) under their MIT licences; `vendor/README.md` gives the commits.

### The checks

- **Model check:** everything with an `open` figure is swung from shut to open and each thing it runs into is named; every object marked
  `loose` that floats more than 3 cm or sinks more than 3 cm into something is named; rays every 25 cm over the ground find holes and
  steps over 30 cm with nothing holding them up; every closed shape whose faces point inwards is named.
- **Plan check:** the model's walls are cut at the plan's heights and every face is held against the lines of the PDF itself. It names
  each face more than 10 mm from a plan line and how far off it is, and draws a picture of each cut. With `wall_pen` set in `[plan]` it
  also names each wall the plan draws that the model lacks, and for the rooms listed under `[[plan.room]]`, each wall standing inside one.
- **Compare:** gives PASS, FAIL or CANNOT per feature, then a verdict. A reference whose PNG carries Blender's render stamp is refused
  before any model is asked; one without the stamp that looks like a render is refused by the judge.

### Renders and the graphics card

One render runs on the machine at a time: a render waits for a lock file until the one before it ends. On an NVIDIA card it then waits
while less than 3,000 MiB is free, and renders on the processor when less than 1,200 MiB is free or after five minutes. A `top` view
with a `cut` cuts every mesh at that height and caps it dark, so walls show as solid lines the way a drawing shows them.

## What it can change

`save` writes the model file (a dated copy of the old one goes to `before/` beside it), `render` writes a PNG and uses the graphics
card, `edit` changes a build script, and `live("execute_blender_code")` runs code in the person's open Blender. These are its `acts`:
an `ask` with act: false gets none of them, and `run` then refuses code that saves or writes files.

The kit also holds to these rules, each learned on floorplan:

- `save` refuses when an open Blender has the model with unsaved changes. Those changes are the person's; they decide.
- Only one investigation works in an open Blender at a time.
- Every Blender the kit starts has its own `BLENDER_USER_CONFIG` folder, so its files never appear in the person's recent files.
- A change made only in an open Blender is lost at the next rebuild, so the kit reports live changes in the form the build script takes.

## How well it works

`bench/questions.json` holds seven questions and one script run about floorplan's example cottage and a copy with faults put in on
purpose. Run `bench/make-fixture.sh` first; then `ask-kit kit test blender` runs it.

First run, 21 Dec 2026, with Gemini 4 Hydrogen (low effort, through the agy CLI; the `agy-hydrogen-low` backend) as the investigator and Blender 5.3: 7 of 8 passed, median 18 s a question. The one that failed
asked whether a render matched a "reference" that was itself a render: the investigator judged the two files without calling `compare`.
Since then `compare` checks the reference for Blender's render stamp, and the instructions send every render-against-reference question
to `compare`. The bench has not been run again since that change.
