"""Builds a model from its build script and saves it, keeping what a person did to the saved file by hand.

    blender -b --factory-startup --python-exit-code 1 -P py/save.py -- ARGS.json
    ARGS.json: {"script": "path/build.py", "out": "path/model.blend", "result": "path/result.json"}

The build script has a function build() that makes the whole model in an empty file. The script's own folder and this folder are on the path, so it
can import its own modules and `parts`.

From the file saved before, this carries over every object marked `loose` that was moved, turned or scaled, every object that was added, and leaves
out every loose object that was deleted. The text block `Built` in the saved file says what the script made and where each loose object stood, which
is how it can tell. A dated copy of the old file is kept beside it in before/. Nothing else writes the model file.
"""
import importlib.util
import json
import os
import shutil
import sys
import time
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit  # noqa: E402

a = kit.args()
script, target = os.path.abspath(a["script"]), os.path.abspath(a["out"])
if not os.path.exists(script):
    kit.fail(a, f"no build script at {script}")
sys.path.insert(0, os.path.dirname(script))


def place(obj):
    return [round(v, 5) for v in (*obj.location, *obj.rotation_euler, *obj.scale)]


def loose(obj):
    return bool(obj.get("loose"))


bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)       # an empty file: no default cube, camera or light
try:
    spec = importlib.util.spec_from_file_location("model_build", script)
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    if not hasattr(build, "build"):
        kit.fail(a, f"{script} has no build() function")
    build.build()
except SystemExit:
    raise
except Exception as e:                                                  # parts.InsideOut names the object given the wrong way round
    kit.fail(a, f"the build script stopped: {type(e).__name__}: {e}", traceback=traceback.format_exc()[-4000:])

bpy.context.view_layer.update()
scene = bpy.context.scene
built = {"script": script, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "names": [o.name for o in scene.objects],
         "places": {o.name: place(o) for o in scene.objects if loose(o)}}
coming = set(built["names"])

moved, added, gone, copy, unbuilt = [], [], [], None, False
if os.path.exists(target):
    copy = os.path.join(os.path.dirname(target), "before", f"{os.path.splitext(os.path.basename(target))[0]}_{time.strftime('%Y-%m-%d_%H%M%S')}.blend")
    os.makedirs(os.path.dirname(copy), exist_ok=True)
    shutil.copy2(target, copy)                                          # read from the copy: Blender will not write over a file it has read from
    with bpy.data.libraries.load(copy) as (there, here):
        here.texts = [n for n in there.texts if n == "Built"]
        names = list(there.objects)
    old = json.loads(here.texts[0].as_string()) if here.texts else None
    if here.texts:
        bpy.data.texts.remove(here.texts[0])
    unbuilt = old is None
    if old:
        was = set(old["names"])
        new = [n for n in names if n not in was and n not in coming]
        stood = [n for n in old["places"] if n in names and n in built["places"]]
        with bpy.data.libraries.load(copy) as (there, here):
            here.objects = new + stood
        for name, obj in zip(new + stood, here.objects):
            if name in new:
                mine = bpy.data.collections.get("Added by hand") or bpy.data.collections.new("Added by hand")
                if mine.name not in scene.collection.children:
                    scene.collection.children.link(mine)
                mine.objects.link(obj)
                added.append(name)
                continue
            now = place(obj)
            if max(abs(p - q) for p, q in zip(now, old["places"][name])) > 5e-4:
                fresh = scene.objects[name]
                fresh.location, fresh.rotation_euler, fresh.scale = now[:3], now[3:6], now[6:9]
                moved.append(name)
            bpy.data.objects.remove(obj, do_unlink=True)
        for name in old["places"]:
            if name not in names and name in scene.objects:
                bpy.data.objects.remove(scene.objects[name], do_unlink=True)
                gone.append(name)
    print(f"KEPT moved {moved} | added {added} | deleted {gone}", flush=True)

text = bpy.data.texts.new("Built")
text.write(json.dumps(built))
text.use_fake_user = True
bpy.data.orphans_purge(do_recursive=True)
os.makedirs(os.path.dirname(target), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=target, compress=True, relative_remap=True)
missing = [i.filepath for i in bpy.data.images if i.source == "FILE" and not os.path.exists(bpy.path.abspath(i.filepath))]
result = {"ok": not missing, "saved": target, "objects": len(scene.objects), "loose": len(built["places"]), "moved": moved, "added": added,
          "deleted": gone, "before": copy, "missing_images": missing}
if unbuilt:
    result["note"] = "the file there before was not made by a build (no Built text): nothing was carried over from it; its copy is in before/"
kit.done(a, result)
if missing:
    print("pictures that do not load: " + ", ".join(missing), flush=True)
    sys.exit(1)
print("SAVED", target, len(scene.objects), "objects", flush=True)
