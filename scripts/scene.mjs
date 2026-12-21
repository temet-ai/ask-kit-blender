export const meta = {
  purpose: "What a .blend holds (collections, objects, cameras, missing pictures) and what was moved, added or deleted in it by hand since its build.",
  params: { file: "the .blend (default the project's)", project: "a folder or blender.toml", names: "a regex for object names", collection: "one collection", limit: "objects listed, default 200", wait: "seconds" },
  returns: "a Job: result {file, objects_total, collections, cameras, made_by_build, hand_edits_since_build {moved, added, deleted}, objects}",
  example: 'await scripts.run("scene", { project: "bench/fixtures/cottage", names: "Door" })',
};
export default async function ({ blender }, { file, project, names, collection, limit, wait } = {}) {
  return blender.scene({ file, project, names, collection, limit: Number(limit) || undefined, wait: Number(wait) || undefined });
}
