Check a model before anyone sees it: against its drawing, against itself, and by an independent look at a render beside its reference; then turn what is off into a list.

# Checking a model

Run the checks in this order; each finds what the one before cannot. Keep them in proportion: one round after a change, not a sweep of
every view.

## 1. Against the drawing: `blender.planCheck()`

Needs the project's `[plan]` (`skills.read("build-scripts")` shows it). Every wall face is cut at the plan's heights and held against the
PDF's own lines, never a picture of them.

| In the result | Means | Do |
|---|---|---|
| `off`: a wall, an axis and `plan_mm` | a wall face with no plan line within 10 mm; the nearest is that far | read the drawing again for that wall; if the reading holds, fix the build script |
| `off` with `plan_mm` null | the plan draws nothing within 15 cm | the wall is not on this drawing: read the sheet again |
| `missing` | a wall the plan draws and the model has not (needs `wall_pen`) | find it on the sheet; build it, or say why it is not a wall |
| `rooms`: a room and walls | something in the wall collections stands inside a room | a rail or a counter may be meant; otherwise a wall is in the wrong place |

Each check draws a picture (the plan grey, faces green where they agree, red where not): its path is in `pictures`. Two `off` faces
of one wall, +60 and -60 mm, mean that wall stands 60 mm off. Never move a wall to make the check pass without reading the sheet again.

## 2. The model against itself: `blender.check()`

| Line | Means |
|---|---|
| `HITS Door, open at 1/4, 1/2, goes into Thing` | swung through 0 to 1, the door runs into the thing by more than 4 mm |
| `STILL Door` | its `open` figure turns nothing: no driver on it |
| `HANGS Thing: nothing under its foot within 3 cm` | a loose thing floats |
| `INTO A goes into B by more than 3 cm` | sunk into a floor, a wall or another thing |
| `HOLE no ground from x .. to .., y .. to ..` | no ground and nothing built there, with ground all round: a gap left in the ground or a floor |
| `CLIFF the ground drops 0.60 m` | a step with nothing holding it up |
| `INSIDE Shape` / `FLAT Shape` | a closed shape whose faces point inwards / with no volume |

Fix each in the build script. A thing meant to hang or to press into something gets `check_skip` there. Read every line and act on it,
or say why not: on one model nobody read this check's output after it ran.

## 3. By looking: `blender.compare()`

Render the changed part from the same place as the drawing, photo or frame it was built from, and have it judged by a fresh model that
sees only the two pictures (role:picture-comparer). On one model such a judge, given only frames and a render, found a path too long,
planter boxes too tall and bushes with the wrong leaves, in a part already placed from the video. Fix what fails, render again, and
compare again: a judge that has seen your fix is no longer independent.

## 4. Against footage

The footage kit checks a model and the drawing's readings against phone video or photos: `await ask.kit("footage", "<question>")`
where it is installed. The `blender-anything` skill also solves the cameras of a phone video at true scale, to rebuild a scene from it. Look and count first: most of what was wrong with one model (31 differences in one walk-round) was found by watching the clip
and counting steps, panes and posts, before any camera was placed.

## The list

One line per difference: what, the sheet or the time in the clip, and the picture. When the drawing and the video disagree, the person
decides which was built; the build script changes after their answer. Keep the list in the model's folder with what was done about each,
including a group "taken out as invented: never build again", so no later session builds it again.
