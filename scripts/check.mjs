export const meta = {
  purpose: "Check a model against itself: doors and drawers that hit things when they open, loose things floating or sunk, holes and cliffs in the ground, shapes inside out. Then, when the project has a [plan], every wall face against the drawing.",
  params: { file: "the .blend (default the project's)", project: "a folder or blender.toml", plan: "false to leave the plan check out", wait: "seconds to wait for each, default 45" },
  returns: "{model: Job with result.found lines, plan?: Job with result.checks [{name, faces, agree, off, missing}] and rooms}",
  example: 'await scripts.run("check", { project: "bench/fixtures/broken-cottage" })',
};
export default async function ({ blender }, { file, project, plan, wait } = {}) {
  const w = Number(wait) || undefined;
  const model = await blender.check({ file, project, wait: w });
  const p = blender.project(project ?? (file ? file.replace(/[^/]*$/, "") : undefined));
  const out = { model };
  if (String(plan) !== "false" && p?.plan) out.plan = await blender.planCheck({ file, project, wait: w });
  return out;
}
