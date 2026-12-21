"""The exact Python names of the Blender that runs this: a type's properties and functions, an operator's arguments, a node's sockets.

    blender -b --factory-startup --python-exit-code 1 -P py/api.py -- ARGS.json
    ARGS.json: {"names": ["ShaderNodeMix", "bpy.ops.mesh.primitive_cube_add", "Object"], "result": "path/result.json"}

A node is made in a scratch node tree, so its sockets come with their index, name, identifier, type and whether they are in use. A node with
a `data_type` lists the sockets in use for each data type: Mix set to colour uses inputs 6 and 7 (identifiers A_Color and B_Color, both
named A and B). A string key matches a socket's name, never its identifier (`inputs["A_Color"]` is a KeyError), and among sockets of one
name which one it returns has changed between versions: write `inputs[6]`, or look the identifier up. A name not found gets the nearest
names that exist.
"""
import difflib
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

a = kit.args()
TREES = (("ShaderNode", "ShaderNodeTree"), ("GeometryNode", "GeometryNodeTree"), ("FunctionNode", "GeometryNodeTree"),
         ("CompositorNode", "CompositorNodeTree"), ("TextureNode", "TextureNodeTree"))


def prop(p):
    row = {"name": p.identifier, "type": p.type.lower()}
    if p.type == "POINTER" and p.fixed_type:
        row["of"] = p.fixed_type.identifier
    if p.type == "COLLECTION" and p.fixed_type:
        row["of"] = p.fixed_type.identifier
    if p.type == "ENUM":
        row["items"] = [e.identifier for e in p.enum_items][:40]
        row["default"] = p.default_flag if p.is_enum_flag else p.default
    elif p.type in ("INT", "FLOAT", "BOOLEAN", "STRING"):
        try:
            row["default"] = list(p.default_array) if getattr(p, "is_array", False) and p.array_length else p.default
        except AttributeError:
            pass
        if p.type in ("INT", "FLOAT") and p.hard_min > -1e30:
            row["range"] = [p.hard_min, p.hard_max]
    if getattr(p, "is_array", False) and p.array_length:
        row["length"] = p.array_length
    if p.is_readonly:
        row["readonly"] = True
    if p.description:
        row["about"] = p.description[:160]
    return row


def sockets(node):
    def side(socks):
        return [{"index": i, "name": s.name, "identifier": s.identifier, "type": s.type.lower(), **({} if s.enabled else {"unused": True})}
                for i, s in enumerate(socks)]
    return {"inputs": side(node.inputs), "outputs": side(node.outputs)}


def node(name):
    kind = next((t for prefix, t in TREES if name.startswith(prefix)), None)
    if not kind:
        return None
    tree = bpy.data.node_groups.new("kit_api_scratch", kind)
    try:
        try:
            n = tree.nodes.new(name)
        except RuntimeError:                                          # no such node type
            return None
        own = [p for p in n.bl_rna.properties if p.identifier not in {q.identifier for q in bpy.types.Node.bl_rna.properties}]
        out = {"name": name, "kind": "node", "tree": kind, "label": n.bl_label, "properties": [prop(p) for p in own], **sockets(n)}
        names = [s.name for s in n.inputs] + [s.name for s in n.outputs]
        if len(names) != len(set(names)):
            out["sockets_note"] = ('several sockets share a name: node.inputs["A"] matches the name, not the identifier, and which of them it gives '
                                   'depends on the Blender version. Write node.inputs[<index>], or '
                                   'next(s for s in node.inputs if s.identifier == "A_Color").')
        if "data_type" in n.bl_rna.properties and n.bl_rna.properties["data_type"].type == "ENUM":
            per = {}
            for item in n.bl_rna.properties["data_type"].enum_items:
                try:
                    n.data_type = item.identifier
                except (TypeError, AttributeError):
                    continue
                per[item.identifier] = {"inputs": [f"{i}:{s.identifier}" for i, s in enumerate(n.inputs) if s.enabled],
                                        "outputs": [f"{i}:{s.identifier}" for i, s in enumerate(n.outputs) if s.enabled]}
            out["sockets_by_data_type"] = per
        return out
    finally:
        bpy.data.node_groups.remove(tree)


def operator(name):
    parts = name.split(".")
    if len(parts) != 2:
        return None
    group = getattr(bpy.ops, parts[0], None)
    op = getattr(group, parts[1], None) if group else None
    if op is None:
        return None
    try:
        rna = op.get_rna_type()
    except (KeyError, AttributeError):
        return None
    return {"name": "bpy.ops." + name, "kind": "operator", "about": rna.description, "arguments": [prop(p) for p in rna.properties if p.identifier != "rna_type"]}


def struct(name):
    t = getattr(bpy.types, name, None)
    if t is None or not hasattr(t, "bl_rna"):
        return None
    rna = t.bl_rna
    base = rna.base.identifier if rna.base else None
    inherited = {p.identifier for p in rna.base.properties} if rna.base else set()
    return {"name": "bpy.types." + name, "kind": "type", "base": base, "about": rna.description,
            "properties": [prop(p) for p in rna.properties if p.identifier not in inherited and p.identifier != "rna_type"],
            "functions": [{"name": f.identifier, "args": [q.identifier for q in f.parameters if not q.is_output], "about": f.description[:160]}
                          for f in rna.functions if not (rna.base and f.identifier in rna.base.functions)]}


def everything():
    names = list(dir(bpy.types))
    for g in dir(bpy.ops):
        try:
            names += [f"{g}.{o}" for o in dir(getattr(bpy.ops, g))]
        except Exception:
            pass
    return names


found, missing, known = [], [], None
for raw in a.get("names", []):
    name = raw.strip()
    short = name.removeprefix("bpy.types.").removeprefix("bpy.ops.")
    got = (operator(short) if name.startswith("bpy.ops.") or ("." in short and not short[0].isupper()) else None) or node(short) or struct(short)
    if got:
        found.append(got)
    else:
        known = known or everything()
        missing.append({"name": name, "nearest": difflib.get_close_matches(short, known, n=6, cutoff=.5)})
kit.done(a, {"ok": not missing, "blender": bpy.app.version_string, "found": found, "not_found": missing})
print("API", bpy.app.version_string, len(found), "found", len(missing), "not found", flush=True)
