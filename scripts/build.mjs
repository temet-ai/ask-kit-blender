export const meta = {
  purpose: "Build a model from its build script and save it, keeping what a person moved, added or deleted by hand in the saved file (ACT). With no params it uses the project's blender.toml.",
  params: { script: "the build script (default the project's)", out: "the .blend to write (default the project's file)", project: "a folder or blender.toml", wait: "seconds to wait, default 45; up to 600 when run with no model" },
  returns: "a Job: result {saved, objects, loose, moved, added, deleted, before, missing_images}",
  example: 'await scripts.run("build", { project: "bench/fixtures/cottage" })',
};
export default async function ({ blender }, { script, out, project, wait } = {}) {
  return blender.save({ script, out, project, wait: Number(wait) || undefined });
}
