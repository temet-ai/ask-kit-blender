// The blender kit's global. Every Blender job runs apart from the REPL: a call waits up to `wait` seconds (default 45, so it fits a cell)
// and returns a Job. A Job that is not done says so in `running`: call blender.wait(job.job) for the rest. Paths count from the folder the
// agent works in. Where a call leaves out `file` or `script`, the project file (blender.toml, in that folder or above it) gives them.

interface Job {
  job: string;               // its id, for wait()
  kind: "save" | "scene" | "check" | "plan" | "run" | "api" | "render" | "compare";
  about: string;
  done: boolean;
  ok?: boolean;              // done, exit 0, and the script found nothing wrong (a check with findings is ok: false)
  exit?: number;
  seconds: number;
  running?: string;          // not done yet: what to call next
  result?: any;              // what the script found: see each call
  log?: string;              // the last lines Blender printed, its own noise left out; none on a compare that gave a verdict
  error?: string;
}

interface Project {
  path: string;              // the blender.toml
  folder: string;
  script: string | null;     // the build script: a build() that makes the whole model in an empty file
  file: string | null;       // the model (.blend)
  check: { ground?: string[]; standing?: string[] };
  plan: object | null;       // [plan]: walls, wall_pen, check[] {name, heights, area, pdf, page, clip, scale, corner}, room[]
  views: Record<string, View & { name: string; reference?: string }>;   // [[view]] by name; reference: the picture it is judged against
}

interface View {
  view?: "top" | "camera" | "eye";   // top: straight down, framing the model; camera: the file's camera (or `camera`); eye: from/to
  cut?: number;              // top: the height the plan is cut at (what crosses it is cut and capped dark; what lies above is left out)
  camera?: string;
  from?: [number, number, number]; to?: [number, number, number]; lens?: number;   // eye: where it stands, what it looks at, mm
  frame?: string[];          // top: objects or collections to frame
  hide?: string[];           // objects or collections left out
  engine?: "cycles" | "eevee" | "workbench";   // default cycles; workbench is flat and fast, for plans
  samples?: number;          // cycles, default 32
  size?: [number, number];   // pixels; top: the longer side
}

declare const blender: {
  /** Where things are: Blender and its version, the kit's Python, Blender's API reference, blender-mcp, whether an open Blender's MCP
   *  add-on answers, the claude CLI (for compare), the project found here, the kit's folder, blender-anything's scripts, running jobs. */
  status(): Promise<object>;
  /** The project file for a folder (default the agent's), or null. */
  project(dir?: string): Project | null;

  /** ACT. Build the model from its build script and save it, keeping every `loose` object a person moved, every object they added and
   *  leaving out every loose object they deleted (from the `Built` text the last save left in the file). A dated copy of the old file goes
   *  to before/. Refuses when an open Blender has that file with unsaved changes: those are the person's, so ask them; `evenIfOpen` once
   *  they say. result: {saved, objects, loose, moved[], added[], deleted[], before, missing_images[], note?}; error names an InsideOut
   *  part or the line that failed. */
  save(o?: { script?: string; out?: string; project?: string; evenIfOpen?: boolean; wait?: number }): Promise<Job>;
  /** ACT. Replace text in a file (a build script): `old` must occur exactly once. */
  edit(o: { file: string; old: string; new: string }): { file: string; line: number; replaced: number; with: number };

  /** What a .blend holds: collections, objects (type, collections, location, size, rotation, loose/open/check_skip), cameras, missing
   *  pictures, and hand_edits_since_build {moved, added, deleted}: what the next save keeps. `names` is a regex. */
  scene(o?: { file?: string; names?: string; collection?: string; limit?: number; wait?: number }): Promise<Job>;
  /** The model against itself. result.found: lines "HITS <door>, open at 1/4, 1/2, goes into <thing>", "STILL <door>" (its open figure
   *  turns nothing), "HANGS <thing>: nothing under its foot within 3 cm", "INTO <a> goes into <b>", "HOLE no ground from x.. y..",
   *  "CLIFF the ground drops 0.60 m", "INSIDE <shape>: its faces point inwards", "FLAT <shape>". ok when nothing is found. */
  check(o?: { file?: string; ground?: string[]; standing?: string[]; wait?: number }): Promise<Job>;
  /** Every wall face against the lines of the drawing (a PDF), at the plan's cut heights. result: {checks: [{name, faces, agree,
   *  off: [{wall, axis, at, from, to, plan_mm}], missing: [...], picture}], rooms: {room: [walls inside it]}, pictures}. Needs `config`
   *  (TOML or JSON with the keys of [plan]) or a blender.toml with [plan]. */
  planCheck(o?: { file?: string; config?: string; wait?: number }): Promise<Job>;
  /** Run bpy code headless on a file (or with `file: null` on an empty one); leave what you want back in `result`. Nothing is saved
   *  unless the code saves (held back in a read-only ask). result: {result, printed} or {error, traceback}. */
  run(o: { code: string; file?: string | null; wait?: number }): Promise<Job>;
  /** Exact names in the Blender installed here: types ("Object"), operators ("bpy.ops.mesh.primitive_cube_add"), nodes
   *  ("ShaderNodeMix": sockets with index, identifier and type, and which are in use for each data_type). In code, reach a socket by
   *  its index (node.inputs[6]): a string key matches the name, never the identifier. Misspelled names get the nearest that exist. result: {blender, found: [...], not_found: [{name, nearest}]}. */
  api(names: string | string[], o?: { wait?: number }): Promise<Job>;
  /** Search Blender's Python API reference and manual (shipped with blender-mcp) and the skills' references. Hits: {id, kind, line, text}. */
  docs(query: string, o?: { in?: "all" | "api" | "manual" | "skills"; limit?: number }): { id: string; kind: string; line: number; text: string }[];
  /** Read a page by its id from docs(): "api/bpy.types.ShaderNodeMix", "manual/render/cycles/...", "blender-shader-nodes/references/python_api". */
  doc(id: string, o?: { from?: number; lines?: number }): string;

  /** ACT. Render one view of a model to a PNG (default in the kit's state folder). `view` may name a project view. Waits its turn: one
   *  render on the machine at a time, and on the graphics card only when there is room (else the processor). result: {out, view, camera,
   *  engine, device, size, seconds, bytes, notes}; a project view also returns `reference`. Look at the PNG with view(path). */
  render(o?: View & { file?: string; view?: string; out?: string; wait?: number }): Promise<Job>;
  /** Judge a render against the drawing, photo or frame it was built from: a fresh Claude Opus is given only the two pictures and returns
   *  one line per feature (PASS, FAIL, CANNOT) and `verdict` ("VERDICT PASS", "VERDICT FAIL 3", or "REFUSED the reference is a render").
   *  FAIL lines say by how much. `part` is all the judge hears of the question: the features, what to leave out (light, sky), and a
   *  closing summary if the caller wants one, which comes back in `notes`. A picture that is not there throws with the pictures its
   *  folder does hold. With `view` (a project view) and no `render`, the view is rendered first. Each call is a new, independent judge. */
  compare(o: { reference?: string; render?: string; view?: string; part?: string; wait?: number }): Promise<Job & { verdict?: string; lines?: string[]; notes?: string[]; reference: string; render: string }>;

  /** Wait for a job up to `seconds` (default 45), then return it. */
  wait(job: string, seconds?: number): Promise<Job>;
  /** The last 20 jobs. */
  jobs(): { job: string; kind: string; about: string; done: boolean; ok?: boolean; seconds: number }[];

  /** Blender windows open on this machine, whether the MCP add-on answers on port 9876, and if it does, the open file and whether it
   *  has unsaved changes ({windows: [{pid, args}], addon: {port, listening}, file?, unsaved?, version?}). */
  open(): Promise<object>;
  /** Call a tool of the official Blender MCP server in the open Blender. Reading: get_blendfile_summary_path_info (its path and whether
   *  it is saved), get_objects_summary, get_object_detail_summary {name}, get_blendfile_summary_datablocks, _missing_files,
   *  get_screenshot_of_window_as_image {size_limit_in_bytes}, get_screenshot_of_area_as_image {area_ui_type}, jump_to_view3d_object_by_name
   *  {name}, render_thumbnail_to_path / render_viewport_to_path {output_path}, search_api_docs / search_manual_docs {query},
   *  get_python_api_docs {identifier}. Changing: execute_blender_code {code} (ACT; assign a dict to `result` to get it back; each call
   *  runs in a fresh namespace). liveTools() lists them all. Images come back as files in `images`. One investigation works in an open
   *  Blender at a time. */
  live(tool: string, args?: object): Promise<{ tool: string; result?: any; text?: string; images?: string[]; error?: boolean }>;
  liveTools(): Promise<{ name: string; about: string; args: string[] }[]>;
};
