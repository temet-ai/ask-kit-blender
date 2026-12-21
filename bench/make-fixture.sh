#!/bin/sh
# Builds what the bench questions ask about (all of it ignored by git). Run it once before the bench, from anywhere.
#   bench/fixtures/cottage/build/model.blend         Weatherwax Cottage, then edited by hand: Armchair moved and turned,
#                                                    Rug_Bedroom deleted, Teapot_Ogg added
#   bench/fixtures/broken-cottage/build/model.blend  the cottage with the faults broken.py lists
#   bench/out/front.png, bench/out/front-again.png   two renders of the cottage from the lane (one passed off as a reference)
set -e
here=$(cd "$(dirname "$0")" && pwd)
kit=$(dirname "$here")
blender=${BLENDER:-blender}
export BLENDER_USER_CONFIG="$here/out/blender-config"
mkdir -p "$here/out" "$BLENDER_USER_CONFIG"
rm -rf "$here/fixtures/cottage/build" "$here/fixtures/broken-cottage/build"
save() {
  printf '{"script": "%s", "out": "%s", "result": "%s"}' "$1" "$2" "$here/out/save.json" > "$here/out/save.in.json"
  "$blender" -b --factory-startup --python-exit-code 1 -P "$kit/py/save.py" -- "$here/out/save.in.json" | grep -E '^(SAVED|KEPT|FAILED)'
}
save "$here/fixtures/cottage/build.py" "$here/fixtures/cottage/build/model.blend"
save "$here/fixtures/broken-cottage/broken.py" "$here/fixtures/broken-cottage/build/model.blend"
for name in front front-again; do
  printf '{"out": "%s", "view": "eye", "from": [5.2, 22.0, 1.6], "to": [5.2, 3.6, 1.8], "lens": 35, "samples": 24, "size": [1200, 750], "result": "%s"}' \
    "$here/out/$name.png" "$here/out/render.json" > "$here/out/render.in.json"
  "$blender" -b "$here/fixtures/cottage/build/model.blend" --factory-startup --python-exit-code 1 -P "$kit/py/render.py" -- "$here/out/render.in.json" | grep -E '^RENDERED'
done
"$blender" -b "$here/fixtures/cottage/build/model.blend" --factory-startup --python-exit-code 1 -P "$here/hand-edits.py" | grep -E '^HAND EDITS'
