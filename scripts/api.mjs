export const meta = {
  purpose: "Exact Blender Python names in the Blender installed here: a type's properties and functions, an operator's arguments, a node's sockets (by index and identifier, for each data type). Misspelled names get the nearest that exist.",
  params: { names: "comma-separated: ShaderNodeMix, bpy.ops.mesh.primitive_cube_add, Object", wait: "seconds" },
  returns: "a Job: result {blender, found, not_found [{name, nearest}]}",
  example: 'await scripts.run("api", { names: "ShaderNodeMix,bpy.ops.object.modifier_add" })',
};
export default async function ({ blender }, { names, wait } = {}) {
  return blender.api(String(names ?? "").split(/\s*,\s*/).filter(Boolean), { wait: Number(wait) || undefined });
}
