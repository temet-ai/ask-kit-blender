export const meta = {
  purpose: "Judge a render against the drawing, photo or frame it was built from: a fresh Claude Opus sees only the two pictures and gives PASS, FAIL or CANNOT per feature and a verdict, or refuses a reference that is itself a render.",
  params: { reference: "the drawing, photo or frame", render: "the render", view: "or: a project view, rendered first", project: "a folder or blender.toml", part: "optional: the features to judge, what to leave out, a closing summary to add", wait: "seconds, default 55" },
  returns: "a Job with verdict, lines, notes (anything else the judge wrote), reference, render",
  example: 'await scripts.run("compare", { project: "bench/fixtures/cottage", view: "ground floor" })',
};
export default async function ({ blender }, { reference, render, view, project, part, wait } = {}) {
  let r = await blender.compare({ reference, render, view, project, part, wait: Number(wait) || undefined });
  return r;
}
