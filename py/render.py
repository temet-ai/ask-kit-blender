"""Renders one view of a model to a PNG, and gives the graphics card up when something else needs it.

    blender -b MODEL.blend --factory-startup --python-exit-code 1 -P py/render.py -- ARGS.json

ARGS.json:
    out       the PNG to write
    view      "top" (straight down, orthographic, framing the model), "camera" (the file's camera, or the one named in `camera`),
              or "eye" (a perspective camera standing at `from` and looking at `to`, with a `lens` in mm, default 35)
    cut       for "top": the height in metres the plan is cut at. Whatever lies wholly above it (roofs, ceilings) is left out, and what
              crosses it is cut there and capped with a dark lid, so walls show as solid lines the way a drawing shows them
    frame     names of objects or collections the "top" view frames, default every visible mesh
    hide      names of objects or collections left out of the render
    engine    "cycles" (default), "eevee" or "workbench"
    samples   for cycles, default 32
    size      [width, height] in pixels; for "top" the longer side, default 1600, and the other follows the model
    result    the JSON file to write what was done to

Only one render runs on the machine at a time: a render waits for the lock file of the one before it. On the graphics card it then waits while
less than NEED MiB is free, and draws on the processor when less than KEEP MiB is free or after waiting WAIT seconds. Nothing is saved.
"""
import fcntl
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

NEED, KEEP, WAIT, POLL = 3000, 1200, 300, 10                           # MiB free to draw on the card, MiB below which it gives up the card, seconds


def free_mib():
    """Free MiB on the first graphics card, with what this Blender holds counted as free; None when nvidia-smi cannot say."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        free = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.split()[0])
        apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None
    own = [line.split(",") for line in apps.splitlines()]
    return free + sum(int(f[1]) for f in own if len(f) > 1 and f[0].strip() == str(os.getpid()) and f[1].strip().isdigit())


def gpu_device():
    """Turn on the first kind of graphics card Cycles can use here; the kind, or None."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:                                              # this Blender was built without it
            continue
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return None


def room_on_card(say):
    """Wait for room on the graphics card; True to draw on it, False to draw on the processor."""
    waited, free = 0, free_mib()
    while free is not None and KEEP <= free < NEED and waited < WAIT:
        if not waited:
            say(f"waiting for the graphics card: {free} MiB free, {NEED} needed")
        time.sleep(POLL)
        waited += POLL
        free = free_mib()
    if free is None:
        return True
    if free < NEED:
        say(f"drawing on the processor: only {free} MiB free on the graphics card " + (f"(below {KEEP})" if free < KEEP else f"after waiting {waited} s"))
        return False
    return True


def named(names):
    """Objects named, and the objects of collections named."""
    out, unknown = [], []
    for n in names or []:
        if n in bpy.data.objects:
            out.append(bpy.data.objects[n])
        elif n in bpy.data.collections:
            out += list(bpy.data.collections[n].all_objects)
        else:
            unknown.append(n)
    return out, unknown


def extent(objs):
    ps = [o.matrix_world @ Vector(b) for o in objs for b in o.bound_box]
    return [min(p[k] for p in ps) for k in range(3)], [max(p[k] for p in ps) for k in range(3)]


def lid():
    """The dark face a cut leaves, as a drawing fills a cut wall."""
    mat = bpy.data.materials.get("Kit_Cut") or bpy.data.materials.new("Kit_Cut")
    mat.diffuse_color = (.06, .06, .07, 1)
    if mat.node_tree is None:
        mat.use_nodes = True
    b = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b:
        b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (.06, .06, .07, 1), 1.0
    return mat


def cut_at(o, z, graph, cap):
    """Cut a mesh at height z: keep what is below, and close the cut with the cap material. Its modifiers are applied first."""
    m = o.matrix_world
    ev = o.evaluated_get(graph)
    bm = bmesh.new()
    bm.from_mesh(ev.to_mesh())
    ev.to_mesh_clear()
    co = m.inverted() @ Vector((0, 0, z))
    no = (m.to_3x3().transposed() @ Vector((0, 0, 1))).normalized()
    r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=co, plane_no=no, clear_outer=True, clear_inner=False)
    rim = [e for e in r["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    me = bpy.data.meshes.new(o.data.name + "_cut")
    for mat in o.data.materials:
        me.materials.append(mat)
    me.materials.append(cap)
    if rim:
        made = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=rim, normal=no)
        for f in made["geom"]:
            if isinstance(f, bmesh.types.BMFace):
                f.material_index, f.smooth = len(me.materials) - 1, False
    bm.to_mesh(me)
    bm.free()
    o.modifiers.clear()
    o.data = me


def flat_colours():
    """Workbench draws a material in its viewport colour: give each the colour its shader starts from."""
    for mat in bpy.data.materials:
        if mat.node_tree is None:
            continue
        b = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if b is not None and all(abs(c - d) < 1e-3 for c, d in zip(mat.diffuse_color, (.8, .8, .8, 1.0))):
            mat.diffuse_color = tuple(b.inputs["Base Color"].default_value)


def main():
    a = kit.args()
    notes = []
    say = lambda t: (notes.append(t), print(t, flush=True))
    scene = bpy.context.scene
    out = os.path.abspath(a["out"])
    view = a.get("view") or ("camera" if scene.camera or a.get("camera") else "top")
    hidden, unknown = named(a.get("hide"))
    for o in hidden:
        o.hide_render = True
    meshes = [o for o in scene.objects if o.type == "MESH" and o.visible_get() and not o.hide_render]
    if not meshes:
        kit.fail(a, "nothing to render: no visible meshes")
    if view == "top":
        cut = a.get("cut")
        if cut is not None:
            above = [o for o in meshes if extent([o])[0][2] > cut]
            for o in above:
                o.hide_render = True
            meshes = [o for o in meshes if o not in above]
            if above:
                say(f"left out above the cut at {cut} m: {len(above)} objects")
            graph, cap, crossing = bpy.context.evaluated_depsgraph_get(), lid(), []
            for o in meshes:
                lo_z, hi_z = extent([o])[0][2], extent([o])[1][2]
                if lo_z < cut < hi_z:
                    crossing.append(o)
            for o in crossing:
                cut_at(o, cut, graph, cap)
            if crossing:
                say(f"cut at {cut} m and capped: {len(crossing)} objects")
        framed, unk = named(a.get("frame"))
        unknown += unk
        lo, hi = extent([o for o in (framed or meshes) if o.type == "MESH"] or meshes)
        wide, deep = (hi[0] - lo[0]) * 1.04, (hi[1] - lo[1]) * 1.04
        longest = int((a.get("size") or [1600])[0])
        w, h = (longest, max(16, round(longest * deep / wide))) if wide >= deep else (max(16, round(longest * wide / deep)), longest)
        cam = bpy.data.cameras.new("Kit_Top")
        cam.type, cam.ortho_scale, cam.sensor_fit = "ORTHO", max(wide, deep), "AUTO"
        top = (cut if cut is not None else hi[2]) + 1                   # above the cut: nothing is left up there to hide the lids
        cam.clip_start, cam.clip_end = .001, top - lo[2] + 10
        obj = bpy.data.objects.new("Kit_Top", cam)
        obj.location = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, top)
        scene.collection.objects.link(obj)
        scene.camera = obj
    elif view == "eye":
        if not a.get("from") or not a.get("to"):
            kit.fail(a, 'view "eye" needs `from` and `to`, each [x, y, z] in metres')
        cam = bpy.data.cameras.new("Kit_Eye")
        cam.lens = float(a.get("lens") or 35)
        obj = bpy.data.objects.new("Kit_Eye", cam)
        obj.location = a["from"]
        obj.rotation_euler = (Vector(a["to"]) - Vector(a["from"])).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(obj)
        scene.camera = obj
        w, h = (a.get("size") or [1600, 1000])[:2]
    else:
        if a.get("camera"):
            if a["camera"] not in bpy.data.objects or bpy.data.objects[a["camera"]].type != "CAMERA":
                kit.fail(a, f"no camera called {a['camera']}; cameras here: {', '.join(o.name for o in scene.objects if o.type == 'CAMERA') or 'none'}")
            scene.camera = bpy.data.objects[a["camera"]]
        if not scene.camera:
            kit.fail(a, 'this file has no camera: use view "top" or "eye"')
        w, h = (a.get("size") or [scene.render.resolution_x, scene.render.resolution_y])[:2]
    bpy.context.view_layer.update()                                    # a new camera stands in the middle of the world until this

    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = int(w), int(h), 100
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
    r.film_transparent = False
    r.filepath = out
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    world = scene.world
    if world.node_tree is None or not any(n.type == "BACKGROUND" and n.inputs["Strength"].default_value > 0 for n in world.node_tree.nodes):
        if world.node_tree is None:
            world.use_nodes = True
        bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None) or world.node_tree.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (.8, .85, .9, 1), 1.0
        outn = next((n for n in world.node_tree.nodes if n.type == "OUTPUT_WORLD"), None) or world.node_tree.nodes.new("ShaderNodeOutputWorld")
        world.node_tree.links.new(bg.outputs[0], outn.inputs["Surface"])
        say("the world gave no light: a plain sky was added for this render")

    engine = (a.get("engine") or "cycles").lower()
    device = "CPU"
    lock_path = os.path.join(tempfile.gettempdir(), f"ask-kit-blender-render-{os.getuid()}.lock")
    lock = open(lock_path, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        say("waiting for another render on this machine to finish")
        fcntl.flock(lock, fcntl.LOCK_EX)
    started = time.time()
    if engine == "cycles":
        r.engine = "CYCLES"
        c = scene.cycles
        kind = gpu_device()
        if kind and room_on_card(say):
            device = "GPU"
        c.device, c.samples = device, int(a.get("samples") or 32)
        c.use_adaptive_sampling, c.adaptive_threshold, c.use_denoising = True, .02, True
        c.denoising_use_gpu = device == "GPU"                         # on the processor the clean-up took four times as long as the drawing
        c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transparent_max_bounces = 8, 4, 3, 16
    elif engine == "eevee":
        r.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in r.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
        device = "GPU"
    elif engine == "workbench":
        r.engine = "BLENDER_WORKBENCH"
        flat_colours()
        scene.display.shading.light, scene.display.shading.color_type = "FLAT" if view == "top" else "STUDIO", "MATERIAL"
        scene.display.shading.show_cavity = True
        device = "GPU"
    else:
        kit.fail(a, f'engine is cycles, eevee or workbench, not {engine}')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    fcntl.flock(lock, fcntl.LOCK_UN)
    seconds = round(time.time() - started, 1)
    result = {"ok": os.path.exists(out), "out": out, "view": view, "camera": scene.camera.name, "engine": r.engine, "device": device,
              "size": [r.resolution_x, r.resolution_y], "seconds": seconds, "bytes": os.path.getsize(out) if os.path.exists(out) else 0, "notes": notes}
    if unknown:
        result["unknown_names"] = unknown
    kit.done(a, result)
    print("RENDERED", out, f"{r.resolution_x}x{r.resolution_y}", device, f"{seconds} s", flush=True)


main()
