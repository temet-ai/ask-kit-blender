export const meta = {
  purpose: "Render one view of a model to a PNG (ACT): a project view by name, \"top\" with a cut height for a plan, the file's camera, or an eye position. One render at a time on the machine; the graphics card only when it has room.",
  params: { view: "a project view's name, or top, camera, eye", file: "the .blend", project: "a folder or blender.toml", cut: "top: the plan's cut height in m", engine: "cycles, eevee or workbench", out: "the PNG", wait: "seconds" },
  returns: "a Job: result {out, view, camera, engine, device, size, seconds, bytes, notes}; reference when the view names one",
  example: 'await scripts.run("render", { project: "bench/fixtures/cottage", view: "ground floor" })',
};
export default async function ({ blender }, { view, file, project, cut, engine, out, wait } = {}) {
  return blender.render({ view, file, project, cut: cut == null ? undefined : Number(cut), engine, out, wait: Number(wait) || undefined });
}
