"""Runs a piece of bpy code on a model, headless, and returns what it prints and the value it leaves in `result`.

    blender -b MODEL.blend --factory-startup --python-exit-code 1 -P py/run.py -- ARGS.json
    ARGS.json: {"code": "result = [o.name for o in bpy.data.objects if o.get('loose')]", "result": "path/result.json"}

The code runs with bpy, mathutils (and Vector) and the kit's helpers (`parts`) already imported. Nothing is saved unless the code saves.
"""
import contextlib
import io
import os
import sys
import traceback

import bpy
import mathutils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

a = kit.args()
space = {"bpy": bpy, "mathutils": mathutils, "Vector": Vector, "result": None}
printed = io.StringIO()
try:
    with contextlib.redirect_stdout(printed):
        exec(compile(a["code"], "<code>", "exec"), space)
    value = space.get("result")
    kit.done(a, {"ok": True, "result": value, "printed": printed.getvalue()[-8000:], "file": bpy.data.filepath})
except Exception as e:
    kit.done(a, {"ok": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:], "printed": printed.getvalue()[-4000:]})
    sys.exit(1)
