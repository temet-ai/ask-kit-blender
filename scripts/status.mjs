export const meta = {
  purpose: "What is here: Blender and its version, the project file (blender.toml) for the folder, the kit's Python, Blender's API reference, blender-mcp, whether an open Blender's MCP add-on answers, running jobs.",
  params: { dir: "optional: the folder to look for a project in" },
  returns: "{blender, version, python, docs, mcp, addon, claude, project, kit, anything, state, running}",
  example: 'await scripts.run("status")',
};
export default async function ({ blender }, { dir } = {}) {
  const s = await blender.status();
  if (dir) s.project = blender.project(dir);
  if (s.project?.plan) s.project = { ...s.project, plan: { checks: (s.project.plan.check ?? []).map((c) => c.name), rooms: (s.project.plan.room ?? []).length } };
  return s;
}
