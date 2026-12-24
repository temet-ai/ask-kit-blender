// The blender kit's client: Blender run headless from a build script, the model checks, renders, a picture comparer, Blender's own API
// reference, and an open Blender through the official Blender MCP server. Each Blender job runs apart from the REPL (tools/job.mjs), so a
// call returns within a cell's time and `wait` picks the job up again.
import { execFileSync, spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

const WAIT = 45; // seconds a call waits for its job before handing back its id: a cell may run 60
const ADDON_PORT = 9876; // where the official MCP add-on listens in an open Blender
const NOISE = [/^Blender \d/, /^Read blend:/, /^Blender quit/, /^\s*$/, /^Fra:\d+ /, /^\d\d:\d\d\.\d+\s+\w+\s+\|/, /^Saved: '/, /^Time: /, /^Info: Saved as/, /^Warning: .*Unable to open/];
const IMAGE = /\.(png|jpe?g|webp|gif)$/i;

const notInThisAsk = (what) =>
  `not in this ask: ${what} changes things, and the caller passed act: false, so nothing was done. Answer what you can, and say that this needs \`ask\` without act: false.`;

function which(cmd) {
  const r = spawnSync(process.platform === "win32" ? "where" : "which", [cmd], { encoding: "utf8" });
  return r.status === 0 ? r.stdout.split(/\r?\n/)[0].trim() : null;
}

function alive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

// What a folder holds in place of a picture that is not there: a read-only ask has no other way to list it.
function picturesIn(dir) {
  let names;
  try {
    names = fs.readdirSync(dir).filter((n) => IMAGE.test(n)).sort();
  } catch {
    return `there is no folder ${dir}`;
  }
  if (!names.length) return "that folder holds no pictures";
  return `that folder holds ${names.slice(0, 40).join(", ")}${names.length > 40 ? ` and ${names.length - 40} more` : ""}`;
}

// The text Blender writes into every PNG it renders (File, Camera, RenderTime, ...), or null: a reference with it is a render.
function renderStamp(file) {
  let b;
  try {
    b = fs.readFileSync(file);
  } catch {
    return null;
  }
  if (b.length < 8 || b.readUInt32BE(0) !== 0x89504e47) return null;
  const found = {};
  for (let i = 8; i + 8 <= b.length; ) {
    const n = b.readUInt32BE(i);
    const type = b.toString("latin1", i + 4, i + 8);
    if (type === "tEXt") {
      const d = b.subarray(i + 8, i + 8 + n);
      const z = d.indexOf(0);
      if (z > 0) found[d.toString("latin1", 0, z)] = d.toString("latin1", z + 1).slice(0, 200);
    }
    if (type === "IEND") break;
    i += 12 + n;
  }
  return found.RenderTime || (found.Camera && /\.blend\b/.test(found.File ?? "")) ? found : null;
}

function portOpen(port, host = "127.0.0.1", ms = 600) {
  return new Promise((done) => {
    const s = net.connect({ port, host });
    const end = (v) => {
      s.destroy();
      done(v);
    };
    s.setTimeout(ms, () => end(false));
    s.on("connect", () => end(true));
    s.on("error", () => end(false));
  });
}

// ---- a small client for the official Blender MCP server (stdio, one JSON message a line) ----
class Mcp {
  constructor(command) {
    this.command = command;
    this.pending = new Map();
    this.n = 0;
    this.err = "";
  }
  async start() {
    this.p = spawn(this.command, ["--transport", "stdio"], { stdio: ["pipe", "pipe", "pipe"] });
    let buf = "";
    this.p.stdout.on("data", (d) => {
      buf += d;
      let i;
      while ((i = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, i).trim();
        buf = buf.slice(i + 1);
        if (!line) continue;
        let m;
        try {
          m = JSON.parse(line);
        } catch {
          continue;
        }
        const w = m.id != null && this.pending.get(m.id);
        if (!w) continue;
        clearTimeout(w.t);
        this.pending.delete(m.id);
        m.error ? w.no(new Error(m.error.message || JSON.stringify(m.error))) : w.ok(m.result);
      }
    });
    this.p.stderr.on("data", (d) => (this.err = (this.err + d).slice(-4000)));
    this.p.on("error", (e) => this.fail(e.message));
    this.p.on("exit", (code) => this.fail(`blender-mcp stopped (exit ${code}) ${this.err.slice(-600)}`));
    await this.request("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "ask-kit-blender", version: "0.1.0" } }, 20000);
    this.p.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
    return this;
  }
  fail(why) {
    this.dead = true;
    for (const w of this.pending.values()) {
      clearTimeout(w.t);
      w.no(new Error(why));
    }
    this.pending.clear();
  }
  request(method, params, ms = 50000) {
    if (this.dead) return Promise.reject(new Error("blender-mcp is not running"));
    const id = ++this.n;
    return new Promise((ok, no) => {
      const t = setTimeout(() => {
        this.pending.delete(id);
        no(new Error(`blender-mcp did not answer ${method} within ${ms / 1000} s`));
      }, ms);
      this.pending.set(id, { ok, no, t });
      this.p.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }
  close() {
    try {
      this.p?.kill();
    } catch {}
  }
}

export function make({ settings = {}, kitDir, cwd: hostCwd, act = true }) {
  const cwd = settings.CALLER_DIR || hostCwd || process.cwd(); // the asking agent's folder: relative paths and blender.toml are found from it
  const KIT = kitDir ?? path.dirname(new URL(import.meta.url).pathname);
  const BLENDER = settings.BLENDER || which("blender") || "blender";
  const STATE = process.env.ASK_KIT_STATE ? path.join(process.env.ASK_KIT_STATE, "blender") : path.join(os.homedir(), ".local", "state", "ask-kit", "blender");
  const JOBS = path.join(STATE, "jobs");
  const USER_CONFIG = path.join(STATE, "blender-config"); // a kit Blender never touches the person's recent files or preferences
  const PY = [path.join(KIT, ".venv", "bin", "python"), path.join(KIT, ".venv", "Scripts", "python.exe")].find((p) => fs.existsSync(p)) ?? null;
  const DOCS = settings.BLENDER_DOCS && fs.existsSync(settings.BLENDER_DOCS) ? settings.BLENDER_DOCS : null;
  const MCP = settings.BLENDER_MCP || which("blender-mcp");
  fs.mkdirSync(JOBS, { recursive: true });
  fs.mkdirSync(USER_CONFIG, { recursive: true });

  const at = (p, base = cwd) => (p == null || p === "" ? p : path.resolve(base, String(p).replace(/^~(?=$|\/)/, os.homedir())));
  const python = () => PY ?? which("python3") ?? "python3";
  let version = null;

  // ---- the project file ----
  function findProject(dir) {
    let d = at(dir ?? cwd);
    if (fs.existsSync(d) && fs.statSync(d).isFile()) return d;
    for (;;) {
      const f = path.join(d, "blender.toml");
      if (fs.existsSync(f)) return f;
      const up = path.dirname(d);
      if (up === d) return null;
      d = up;
    }
  }
  function project(dir) {
    const file = findProject(dir);
    if (!file) return null;
    const r = spawnSync(python(), ["-c", "import json,sys,tomllib;print(json.dumps(tomllib.load(open(sys.argv[1],'rb'))))", file], { encoding: "utf8" });
    if (r.status !== 0) throw new Error(`${file} does not read as TOML: ${(r.stderr || "").trim().split("\n").pop()}`);
    const t = JSON.parse(r.stdout);
    const folder = path.dirname(file);
    const views = {};
    for (const v of [].concat(t.view ?? [])) if (v.name) views[v.name] = { ...v, reference: at(v.reference, folder) };
    return { path: file, folder, script: at(t.script, folder) ?? null, file: at(t.file, folder) ?? null, check: t.check ?? {}, plan: t.plan ?? null, views };
  }
  const projectOf = (o = {}) => {
    try {
      return project(o.project ?? (o.file ? path.dirname(at(o.file)) : o.script ? path.dirname(at(o.script)) : undefined));
    } catch (e) {
      if (o.project) throw e;
      return null;
    }
  };
  function modelFile(o, p) {
    const f = at(o.file) ?? p?.file;
    if (!f) throw new Error("which model? Give `file` (a .blend), or work in a folder with a blender.toml that names one");
    if (!fs.existsSync(f)) throw new Error(`no model at ${f}` + (p?.script ? `: build it first with blender.save()` : ""));
    return f;
  }

  // ---- jobs ----
  function start(kind, command, args, { env = {}, result, label = "", jobCwd } = {}) {
    const id = `${new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14)}-${kind}-${Math.random().toString(36).slice(2, 6)}`;
    const dir = path.join(JOBS, id);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, "job.json"), JSON.stringify({ kind, label, command, args, cwd: jobCwd ?? cwd, env: { BLENDER_USER_CONFIG: USER_CONFIG, ...env }, result, started: Date.now() }, null, 1));
    const child = spawn(process.execPath, [path.join(KIT, "tools", "job.mjs"), dir], { detached: true, stdio: "ignore" });
    child.unref();
    return id;
  }
  function blenderJob(kind, script, args, { file, label } = {}) {
    const dir = path.join(JOBS, "args");
    fs.mkdirSync(dir, { recursive: true });
    const result = path.join(dir, `${kind}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}.json`);
    const argFile = result.replace(/\.json$/, ".in.json");
    fs.writeFileSync(argFile, JSON.stringify({ ...args, result }, null, 1));
    const cmd = [...(file ? ["-b", file] : ["-b"]), "--factory-startup", "--python-exit-code", "1", "-P", path.join(KIT, "py", script), "--", argFile];
    return start(kind, BLENDER, cmd, { result, label: label ?? file ?? "" });
  }
  function summary(id) {
    const dir = path.join(JOBS, String(id));
    if (!fs.existsSync(path.join(dir, "job.json"))) throw new Error(`no job ${id}; blender.jobs() lists them`);
    const job = JSON.parse(fs.readFileSync(path.join(dir, "job.json"), "utf8"));
    const exit = fs.existsSync(path.join(dir, "exit.json")) ? JSON.parse(fs.readFileSync(path.join(dir, "exit.json"), "utf8")) : null;
    const raw = fs.existsSync(path.join(dir, "log")) ? fs.readFileSync(path.join(dir, "log"), "utf8") : "";
    let result = null;
    if (job.result && fs.existsSync(job.result)) {
      try {
        result = JSON.parse(fs.readFileSync(job.result, "utf8"));
      } catch {}
    }
    const lines = raw.split(/\r?\n/).filter((l) => !NOISE.some((r) => r.test(l)));
    const out = { job: id, kind: job.kind, about: job.label, done: !!exit, seconds: exit?.seconds ?? Math.round((Date.now() - job.started) / 1000) };
    if (exit) {
      out.exit = exit.code;
      if (exit.error) out.error = exit.error;
      out.ok = exit.code === 0 && result?.ok !== false;
    } else out.running = `still running: call blender.wait("${id}") for the rest`;
    if (job.kind === "compare") Object.assign(out, verdict(raw));
    else if (result) out.result = result;
    // a judge's log is its verdict lines over again, so it is left out once they are read
    if (job.kind !== "compare") out.log = lines.slice(-40).join("\n");
    else if (!out.lines.length) out.log = lines.slice(-4).join("\n");
    return out;
  }
  async function wait(id, seconds = WAIT) {
    const end = Date.now() + Math.min(Math.max(0, Number(seconds) || 0), 600) * 1000;
    const done = () => fs.existsSync(path.join(JOBS, String(id), "exit.json"));
    while (!done() && Date.now() < end) await new Promise((r) => setTimeout(r, 250));
    return summary(id);
  }
  const run = (id, o) => wait(id, o?.wait ?? WAIT);

  // ---- open Blenders and the MCP server ----
  let mcp = null;
  async function server() {
    if (mcp && !mcp.dead) return mcp;
    if (!MCP) throw new Error("the official Blender MCP server (blender-mcp) is not installed here: skills.read(\"live-setup\") says how to set it up");
    mcp = await new Mcp(MCP).start();
    process.once("exit", () => mcp?.close());
    return mcp;
  }
  const LIVE_LOCK = path.join(STATE, "live.json");
  function holdLive() {
    // One investigation works in an open Blender at a time: two at once crossed each other's changes.
    try {
      const h = JSON.parse(fs.readFileSync(LIVE_LOCK, "utf8"));
      if (h.pid !== process.pid && alive(h.pid) && Date.now() - h.at < 30 * 60 * 1000)
        throw new Error(`another investigation (pid ${h.pid}, since ${new Date(h.since).toLocaleTimeString()}) is working in the open Blender: one at a time. Say so and stop, or ask again later.`);
    } catch (e) {
      if (!/^Unexpected|ENOENT|JSON/.test(e.message) && e.code !== "ENOENT") throw e;
    }
    let since = Date.now();
    try {
      const h = JSON.parse(fs.readFileSync(LIVE_LOCK, "utf8"));
      if (h.pid === process.pid) since = h.since;
    } catch {}
    fs.writeFileSync(LIVE_LOCK, JSON.stringify({ pid: process.pid, since, at: Date.now() }));
  }
  function liveResult(tool, r) {
    const out = { tool };
    const texts = [];
    for (const c of r?.content ?? []) {
      if (c.type === "text") texts.push(c.text);
      else if (c.type === "image") {
        const dir = path.join(STATE, "live");
        fs.mkdirSync(dir, { recursive: true });
        const file = path.join(dir, `${Date.now()}-${tool}.${(c.mimeType || "image/png").split("/")[1]}`);
        fs.writeFileSync(file, Buffer.from(c.data, "base64"));
        (out.images ??= []).push(file);
      }
    }
    if (r?.structuredContent) out.result = r.structuredContent;
    else if (texts.length) {
      try {
        out.result = JSON.parse(texts.join("\n"));
      } catch {
        out.text = texts.join("\n").slice(0, 20000);
      }
    }
    if (r?.isError) out.error = true;
    return out;
  }
  async function live(tool, args = {}) {
    if (!tool) throw new Error('name a tool: blender.liveTools() lists them, such as blender.live("get_objects_summary")');
    if (/^execute_blender_code$/.test(tool) && !act) throw new Error(notInThisAsk("running code in the open Blender"));
    if (!(await portOpen(ADDON_PORT))) throw new Error(`no open Blender answers on port ${ADDON_PORT}: open Blender with the MCP add-on running (skills.read("live-setup")), or work headless on the file`);
    holdLive();
    const s = await server();
    return liveResult(tool, await s.request("tools/call", { name: tool, arguments: args }));
  }
  async function openBlenders() {
    const out = { windows: [], addon: { port: ADDON_PORT, listening: await portOpen(ADDON_PORT) }, mcp: MCP ?? null };
    if (process.platform !== "win32") {
      const r = spawnSync("ps", ["-eo", "pid=,args="], { encoding: "utf8" });
      for (const line of (r.stdout || "").split("\n")) {
        const m = /^\s*(\d+)\s+(.*)$/.exec(line);
        if (!m) continue;
        const [, pid, args] = m;
        if (!/(^|\/)blender(\.exe)?(\s|$)/i.test(args) || /\s(-b|--background)(\s|$)/.test(args) || /blender-mcp|tools\/job\.mjs/.test(args)) continue;
        out.windows.push({ pid: Number(pid), args: args.slice(0, 300) });
      }
    }
    if (out.addon.listening && MCP) {
      try {
        const s = await server();
        const r = liveResult("execute_blender_code", await s.request("tools/call", { name: "execute_blender_code", arguments: { code: "import bpy\nresult = {'file': bpy.data.filepath, 'unsaved': bpy.data.is_dirty, 'version': bpy.app.version_string}" } }));
        Object.assign(out, r.result?.result ?? r.result ?? {});
      } catch (e) {
        out.addon.error = e.message;
      }
    }
    return out;
  }

  // ---- the reference: Blender's API pages and manual (shipped with blender-mcp), and the skills' references ----
  let corpus = null;
  function walk(dir, ext, into, base = dir) {
    if (!dir || !fs.existsSync(dir)) return into;
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const f = path.join(dir, e.name);
      if (e.isDirectory()) walk(f, ext, into, base);
      else if (ext.test(e.name)) into.push(f);
    }
    return into;
  }
  function docId(f) {
    if (DOCS && f.startsWith(DOCS)) return path.relative(DOCS, f).replace(/\.rst$/, "");
    const v = path.relative(path.join(KIT, "vendor"), f);
    if (!v.startsWith("..")) return v.replace(/^[^/]+\/skills\//, "").replace(/^[^/]+\/docs\//, "");
    return path.relative(KIT, f);
  }
  function load() {
    if (corpus) return corpus;
    const files = [
      ...walk(path.join(KIT, "skills"), /\.md$/, []).map((f) => ["skills", f]),
      ...walk(path.join(KIT, "vendor"), /\.md$/, []).filter((f) => !/SKILL\.md$|README\.md$/.test(f)).map((f) => ["skills", f]),
      ...walk(DOCS && path.join(DOCS, "api"), /\.rst$/, []).map((f) => ["api", f]),
      ...walk(DOCS && path.join(DOCS, "manual"), /\.rst$/, []).map((f) => ["manual", f]),
    ];
    corpus = files.map(([kind, f]) => ({ kind, file: f, id: docId(f), text: fs.readFileSync(f, "utf8") }));
    return corpus;
  }
  function docs(query, o = {}) {
    const words = String(query ?? "").toLowerCase().split(/[^\w.]+/).filter((w) => w.length > 1);
    if (!words.length) throw new Error('docs takes words to look for: blender.docs("mix node data_type")');
    const where = o.in ?? "all";
    const pool = load().filter((d) => where === "all" || d.kind === where);
    const hits = [];
    for (const d of pool) {
      const low = d.text.toLowerCase();
      let score = 0;
      let all = true;
      for (const w of words) {
        let n = 0;
        for (let i = low.indexOf(w); i >= 0 && n < 20; i = low.indexOf(w, i + w.length)) n++;
        if (!n) all = false;
        score += Math.log1p(n) + (d.id.toLowerCase().includes(w) ? 4 : 0);
      }
      if (score > 0) hits.push({ d, score: score * (all ? 2 : 1) });
    }
    hits.sort((a, b) => b.score - a.score);
    return hits.slice(0, Math.min(Number(o.limit) || 8, 30)).map(({ d }) => {
      const lines = d.text.split("\n");
      let best = 0;
      let bestN = -1;
      lines.forEach((l, i) => {
        const n = words.filter((w) => l.toLowerCase().includes(w)).length;
        if (n > bestN) [best, bestN] = [i, n];
      });
      return { id: d.id, kind: d.kind, line: best + 1, text: lines[best].trim().slice(0, 220) };
    });
  }
  function doc(id, o = {}) {
    const s = String(id ?? "").replace(/^bpy\.types\./, "api/bpy.types.").replace(/\.(rst|md)$/, "");
    const cands = [
      DOCS && path.join(DOCS, s + ".rst"),
      DOCS && path.join(DOCS, "api", s + ".rst"),
      path.join(KIT, "skills", s + ".md"),
      ...["blender-claude-plugin", "blender-anything"].flatMap((v) => [path.join(KIT, "vendor", v, "skills", s + ".md"), path.join(KIT, "vendor", v, "docs", s + ".md")]),
      path.join(KIT, s),
      path.join(KIT, s + ".md"),
    ].filter(Boolean);
    const f = cands.find((c) => fs.existsSync(c) && fs.statSync(c).isFile());
    if (!f) throw new Error(`no page ${id}: blender.docs("<words>") finds pages and gives their ids` + (DOCS ? "" : " (Blender's API reference is not here: it comes with blender-mcp)"));
    const lines = fs.readFileSync(f, "utf8").split("\n");
    const from = Math.max(1, Number(o.from) || 1);
    const n = Math.min(Number(o.lines) || 200, 600);
    return `${docId(f)}: lines ${from}-${Math.min(lines.length, from + n - 1)} of ${lines.length}\n` + lines.slice(from - 1, from - 1 + n).join("\n");
  }

  // ---- the picture comparer ----
  const COMPARER = (reference, render, part) => `You judge whether a model matches the real thing it was built from. You did not build the model and know nothing about it beyond the pictures. Judge only what you see; there are no numbers to ask for.

Read both pictures with the Read tool:
- REFERENCE: ${reference}  (should be a drawing, or a photo or video frame of the real thing)
- RENDER: ${render}  (a render of the model from the same place)
${part ? `The part to judge: ${part}\n` : ""}
0. Check the reference is real: a drawing sheet, or a photo or frame of the real thing. If it looks like a render of a 3D model (clean CG surfaces, perfect edges, no grain, flat procedural textures), write the line \`REFUSED the reference is a render: <what shows it>\` and stop: passing a render against a render shows only that the model agrees with itself.
1. Look at both pictures whole before any part. A render compared with a plan must show the plan's cut: if ceilings or roofs hide the rooms, say so in one line instead of judging.
2. List the features both show: walls and their corners; openings, with how many panes and which way a door opens; steps and their count; roofs and their slope; posts and rails; beds, paths and plants; lamps and fittings; for an object, its parts.
3. For each feature compare: present in both; count; position against its neighbours; proportion (how tall against how wide, against the thing beside it); shape; which way round. A drawing shows lines and labels only: judge it on layout, counts and proportion, not colour.
4. Note what is in the reference and missing from the render, and what is in the render and in neither the reference nor any sign of it.

Report one line per feature, and nothing before the first line:
PASS  <feature>: <what agrees>
FAIL  <feature>: <what differs, against what in the reference, and by how much: a share of the picture's width or height, a count, or a ratio to the thing beside it; for a colour or a kind, say from what to what>
CANNOT  <feature>: <why it cannot be judged: out of frame, hidden, too small>
Then a last line: VERDICT PASS when every judged feature passes, otherwise VERDICT FAIL <number of failing features>. Never pass a feature because it is probably fine.`;
  function verdict(raw) {
    const lines = raw.split(/\r?\n/).map((l) => l.trim()).filter((l) => /^(PASS|FAIL|CANNOT|REFUSED|VERDICT)\b/.test(l));
    const v = lines.find((l) => /^(VERDICT|REFUSED)/.test(l)) ?? null;
    if (!lines.length) return { verdict: v, lines, said: raw.trim().slice(-3000) };
    // what the judge wrote besides the verdict lines, such as a closing summary the caller asked for in `part`
    const notes = raw.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !lines.includes(l));
    return { verdict: v, lines, ...(notes.length ? { notes } : {}) };
  }

  const api = {
    // where things are
    async status() {
      if (!version) {
        try {
          version = execFileSync(BLENDER, ["--version"], { encoding: "utf8", timeout: 20000, env: { ...process.env, BLENDER_USER_CONFIG: USER_CONFIG } }).split("\n")[0].trim();
        } catch (e) {
          version = `does not run: ${e.message.split("\n")[0]}`;
        }
      }
      let proj = null;
      try {
        proj = project();
      } catch (e) {
        proj = { error: e.message };
      }
      return {
        blender: BLENDER,
        version,
        python: PY ?? `missing: run ${path.join(KIT, "build.sh")} (the plan check and blender-anything's scripts need it)`,
        docs: DOCS ?? "missing: Blender's API reference and manual come with blender-mcp (skills.read(\"live-setup\"))",
        mcp: MCP ?? "not installed",
        addon: { port: ADDON_PORT, listening: await portOpen(ADDON_PORT) },
        claude: which("claude") ?? "not found: blender.compare needs the claude CLI",
        project: proj,
        kit: KIT,
        anything: path.join(KIT, "vendor", "blender-anything", "skills", "blender-anything", "scripts"),
        state: STATE,
        running: api.jobs().filter((j) => !j.done).map((j) => j.job),
      };
    },
    project: (dir) => project(dir),

    // build and save
    async save(o = {}) {
      const p = projectOf(o);
      const script = at(o.script) ?? p?.script;
      const out = at(o.out) ?? at(o.file) ?? p?.file;
      if (!script || !out) throw new Error("save needs the build script and the model file: give `script` and `out`, or work in a folder with a blender.toml that names both");
      if (!fs.existsSync(script)) throw new Error(`no build script at ${script}`);
      const open = await openBlenders();
      const same = (f) => f && path.resolve(f) === path.resolve(out);
      const started = open.windows.filter((w) => w.args.includes(out) || w.args.includes(path.basename(out)));
      if (!o.evenIfOpen) {
        if (same(open.file) && open.unsaved)
          throw new Error(`the open Blender has ${out} with unsaved changes. Those are the person's: ask them to save or close it first (save keeps what they saved by hand), or call again with evenIfOpen: true once they say so. Never save their window for them.`);
        if (started.length && !same(open.file) && open.file === undefined)
          throw new Error(`a Blender window was opened on ${path.basename(out)} (pid ${started.map((w) => w.pid).join(", ")}) and cannot be asked whether it has unsaved changes. Ask the person, then call again with evenIfOpen: true.`);
      }
      const id = blenderJob("save", "save.py", { script, out }, { label: `${path.basename(script)} -> ${out}` });
      const s = await run(id, o);
      if (same(open.file) || started.length) s.open = "a Blender window has this file open: it still shows the model from before; File > Revert there shows the new one";
      return s;
    },
    edit(o = {}) {
      const file = at(o.file);
      if (!file || o.old == null || o.new == null) throw new Error("edit takes {file, old, new}: old must occur exactly once in the file");
      const text = fs.readFileSync(file, "utf8");
      const n = text.split(o.old).length - 1;
      if (n !== 1) throw new Error(`the text to replace occurs ${n} times in ${file}, not once: give more of the lines around it`);
      const i = text.indexOf(o.old);
      fs.writeFileSync(file, text.slice(0, i) + o.new + text.slice(i + o.old.length));
      return { file, line: text.slice(0, i).split("\n").length, replaced: o.old.split("\n").length, with: String(o.new).split("\n").length };
    },

    // look at a model
    async scene(o = {}) {
      const p = projectOf(o);
      const file = modelFile(o, p);
      return run(blenderJob("scene", "scene.py", { names: o.names, collection: o.collection, limit: o.limit }, { file }), o);
    },
    async check(o = {}) {
      const p = projectOf(o);
      const file = modelFile(o, p);
      const c = p?.check ?? {};
      return run(blenderJob("check", "model_check.py", { ground: o.ground ?? c.ground, standing: o.standing ?? c.standing }, { file }), o);
    },
    async planCheck(o = {}) {
      const p = projectOf(o);
      const file = modelFile(o, p);
      const config = at(o.config) ?? p?.path;
      if (!config) throw new Error("planCheck needs the plan's settings: `config` (a TOML or JSON file) or a blender.toml with a [plan] table");
      if (!PY) throw new Error(`the plan check needs the kit's Python: run ${path.join(KIT, "build.sh")} once`);
      const dir = path.join(JOBS, "args");
      fs.mkdirSync(dir, { recursive: true });
      const stamp = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      const result = path.join(dir, `plan-${stamp}.json`);
      const args = path.join(dir, `plan-${stamp}.in.json`);
      fs.writeFileSync(args, JSON.stringify({ config, file, blender: BLENDER, out_dir: path.join(STATE, "plan-check", stamp), result }));
      return run(start("plan", PY, [path.join(KIT, "tools", "plan_check.py"), args], { result, label: file }), o);
    },
    async run(o = {}) {
      const code = o.code;
      if (!code) throw new Error("run takes {file, code}: bpy code; leave what you want back in `result`");
      if (!act && /save_(as_)?mainfile|\.save_as\(|wm\.save|\.save\(\)|os\.remove|shutil\.|open\([^)]*['"]w/.test(code)) throw new Error(notInThisAsk("code that saves or writes files"));
      const p = projectOf(o);
      const file = o.file === null ? null : o.file || p?.file ? modelFile(o, p) : null;
      return run(blenderJob("run", "run.py", { code }, { file }), o);
    },
    async api(names, o = {}) {
      const list = [].concat(names ?? []).map(String).filter(Boolean);
      if (!list.length) throw new Error('api takes names: blender.api(["ShaderNodeMix", "bpy.ops.mesh.primitive_cube_add", "Object"])');
      return run(blenderJob("api", "api.py", { names: list }, { label: list.join(", ") }), o);
    },
    docs,
    doc,

    // pictures
    async render(o = {}) {
      const p = projectOf(o);
      const file = modelFile(o, p);
      const named = typeof o.view === "string" && p?.views?.[o.view] ? p.views[o.view] : null;
      const v = { ...(named ?? {}), ...o, view: named ? named.view : o.view };
      if (typeof v.view === "string" && !["top", "camera", "eye"].includes(v.view))
        throw new Error(`no view called ${v.view}: give "top", "camera" or "eye"` + (p ? `, or one of the project's views: ${Object.keys(p.views).join(", ") || "none"}` : ""));
      const d = new Date();
      const two = (n) => String(n).padStart(2, "0");
      const stamp = `${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
      const out = at(o.out) ?? path.join(STATE, "renders", `${path.basename(file, ".blend")}-${(named?.name ?? v.view ?? "view").replace(/\W+/g, "-")}-${stamp}.png`);
      const args = { out, view: v.view, camera: v.camera, from: v.from, to: v.to, lens: v.lens, cut: v.cut, frame: v.frame, hide: v.hide, engine: v.engine, samples: v.samples, size: v.size };
      const s = await run(blenderJob("render", "render.py", args, { file, label: `${path.basename(file)} ${named?.name ?? v.view ?? ""}` }), o);
      if (named?.reference) s.reference = named.reference;
      return s;
    },
    async compare(o = {}) {
      const p = projectOf(o);
      const named = o.view && p?.views?.[o.view];
      let reference = at(o.reference) ?? named?.reference;
      let render = at(o.render);
      if (!reference) throw new Error("compare needs the reference picture (a drawing, photo or video frame): `reference`, or a project view that names one");
      if (!render) {
        if (!named) throw new Error("compare needs `render` (a PNG of the model), or `view`, the name of a project view to render first");
        const r = await api.render({ ...o, view: o.view, wait: o.wait ?? WAIT });
        if (!r.done || !r.ok) return { ...r, note: "the render is not done: wait for it, then call compare({reference, render: <its out>})" };
        render = r.result.out;
      }
      for (const f of [reference, render]) {
        if (!fs.existsSync(f)) throw new Error(`no picture at ${f}: ${picturesIn(path.dirname(f))}`);
        if (!IMAGE.test(f)) throw new Error(`${f} is not a PNG, JPEG, WebP or GIF picture`);
      }
      const stamp = renderStamp(reference);
      if (stamp)
        return {
          kind: "compare", done: true, ok: false, reference, render,
          verdict: `REFUSED the reference is a render: its file carries Blender's render stamp (${["File", "Camera", "RenderTime"].filter((k) => stamp[k]).map((k) => `${k} ${stamp[k]}`).join(", ")})`,
          lines: [], note: "a render passed against a render shows only that the model agrees with itself: the reference must be a drawing, a photo or a video frame",
        };
      const claude = which("claude");
      if (!claude) throw new Error("compare runs a fresh Claude Opus through the claude CLI, which is not here: look at both pictures yourself with view() and follow role:picture-comparer");
      const args = ["-p", COMPARER(reference, render, o.part), "--model", "opus", "--effort", "low", "--tools", "Read", "--allowedTools", "Read",
        "--add-dir", path.dirname(reference), "--add-dir", path.dirname(render), "--no-session-persistence", "--strict-mcp-config", "--output-format", "text"];
      const s = await wait(start("compare", claude, args, { label: `${path.basename(reference)} vs ${path.basename(render)}`, jobCwd: STATE }), o.wait ?? 55);
      return { ...s, reference, render };
    },

    // jobs
    wait,
    jobs() {
      return fs.readdirSync(JOBS).filter((d) => d !== "args" && fs.existsSync(path.join(JOBS, d, "job.json"))).sort().slice(-20).map((d) => {
        const s = summary(d);
        return { job: d, kind: s.kind, about: s.about, done: s.done, ok: s.ok, seconds: s.seconds };
      });
    },

    // an open Blender
    open: openBlenders,
    live,
    async liveTools() {
      const s = await server();
      const r = await s.request("tools/list", {});
      return r.tools.map((t) => ({ name: t.name, about: (t.description || "").trim().split("\n")[0].slice(0, 200), args: Object.keys(t.inputSchema?.properties ?? {}) }));
    },
  };
  return api;
}
