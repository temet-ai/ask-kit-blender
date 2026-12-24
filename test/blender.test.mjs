// Offline checks of the blender kit's module: no Blender job runs. `node test/blender.test.mjs`
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { make } from "../blender.mjs";

const kit = path.dirname(path.dirname(new URL(import.meta.url).pathname));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "ask-kit-blender-test-"));
process.env.ASK_KIT_STATE = tmp;
const b = make({ kitDir: kit, cwd: kit, settings: { BLENDER: "/nonexistent/blender" }, act: true });
const quiet = make({ kitDir: kit, cwd: kit, settings: { BLENDER: "/nonexistent/blender" }, act: false });

// edit: the old text must occur exactly once
const f = path.join(tmp, "build.py");
fs.writeFileSync(f, "a = 1\nb = 2\nb = 2\n");
assert.throws(() => b.edit({ file: f, old: "b = 2", new: "b = 3" }), /occurs 2 times/);
assert.throws(() => b.edit({ file: f, old: "c = 9", new: "c = 3" }), /occurs 0 times/);
assert.deepEqual(b.edit({ file: f, old: "a = 1", new: "a = 5" }), { file: f, line: 1, replaced: 1, with: 1 });
assert.equal(fs.readFileSync(f, "utf8"), "a = 5\nb = 2\nb = 2\n");

// the project file: found from a folder below it, paths from its own folder
const p = b.project(path.join(kit, "bench", "fixtures", "cottage"));
assert.equal(p.script, path.join(kit, "bench", "fixtures", "cottage", "build.py"));
assert.equal(p.views["ground floor"].reference, path.join(kit, "bench", "fixtures", "cottage", "ground-floor.png"));
assert.equal(p.plan.check.length, 2);
assert.equal(b.project(tmp), null);

// docs: the kit's skills and the vendored references are searched; doc reads a page by its id
const hits = b.docs("ShaderNodeMix data_type", { in: "skills" });
assert.ok(hits.some((h) => /ShaderNodeMix/.test(h.text)), JSON.stringify(hits));
assert.match(b.doc("blender-shader-nodes/references/python_api", { lines: 3 }), /lines 1-3 of \d+/);
assert.match(b.doc("py/parts.py", { lines: 2 }), /Parts for a build script/);
assert.throws(() => b.doc("no/such/page"), /no page/);

// held back when the ask may not act
await assert.rejects(quiet.live("execute_blender_code", { code: "pass" }), /not in this ask/);
await assert.rejects(quiet.run({ code: "bpy.ops.wm.save_mainfile()", file: null }), /not in this ask/);
await assert.rejects(b.compare({ reference: path.join(tmp, "none.png"), render: path.join(tmp, "none2.png") }), /no picture at/);
await assert.rejects(b.save({ script: path.join(tmp, "missing.py"), out: path.join(tmp, "m.blend") }), /no build script/);

// a reference that carries Blender's render stamp is refused before any model is asked
const render = path.join(kit, "bench", "out", "front.png");
if (fs.existsSync(render)) {
  const r = await b.compare({ reference: path.join(kit, "bench", "out", "front-again.png"), render });
  assert.match(r.verdict, /^REFUSED the reference is a render: .*RenderTime/);
}

// a missing picture: the error lists the pictures the folder does hold
const shots = path.join(tmp, "shots");
fs.mkdirSync(shots);
for (const n of ["model_7.png", "video_7.jpg", "notes.txt"]) fs.writeFileSync(path.join(shots, n), "x");
await assert.rejects(b.compare({ reference: path.join(shots, "video_7.png"), render: path.join(shots, "model_7.png") }), /no picture at .*video_7\.png: that folder holds model_7\.png, video_7\.jpg$/);
await assert.rejects(b.compare({ reference: path.join(tmp, "gone", "a.png"), render: path.join(shots, "model_7.png") }), /there is no folder/);

// a judge's answer, from a stand-in for the claude CLI: the verdict lines, the closing summary in notes, and no second copy in log
if (process.platform !== "win32") {
  const bin = path.join(tmp, "bin");
  fs.mkdirSync(bin);
  const says = (text) => fs.writeFileSync(path.join(bin, "claude"), `#!/bin/sh\ncat <<'END'\n${text}\nEND\n`, { mode: 0o755 });
  const PATH = process.env.PATH;
  process.env.PATH = `${bin}${path.delimiter}${PATH}`;
  const pair = { reference: path.join(shots, "video_7.jpg"), render: path.join(shots, "model_7.png"), part: "gate, wall" };
  says("PASS  gate: same place\nFAIL  wall: 10% of the height too low\nVERDICT FAIL 1\n\nLargest difference: the wall.");
  const j = await b.compare(pair);
  assert.equal(j.verdict, "VERDICT FAIL 1");
  assert.deepEqual(j.lines, ["PASS  gate: same place", "FAIL  wall: 10% of the height too low", "VERDICT FAIL 1"]);
  assert.deepEqual(j.notes, ["Largest difference: the wall."]);
  assert.equal(j.log, undefined);
  const asked = JSON.parse(fs.readFileSync(path.join(tmp, "blender", "jobs", j.job, "job.json"), "utf8")).args[1];
  assert.match(asked, /by how much/);
  assert.match(asked, /The part to judge: gate, wall/);
  says("I could not read the pictures.");
  const bad = await b.compare(pair);
  assert.equal(bad.verdict, null);
  assert.match(bad.said, /could not read/);
  assert.match(bad.log, /could not read/);
  process.env.PATH = PATH;
}

// every script carries meta and a default function
for (const s of fs.readdirSync(path.join(kit, "scripts"))) {
  const m = await import(path.join(kit, "scripts", s));
  assert.ok(m.meta?.purpose && m.meta?.example && typeof m.default === "function", s);
}

fs.rmSync(tmp, { recursive: true, force: true });
console.log("blender kit: offline checks pass");
