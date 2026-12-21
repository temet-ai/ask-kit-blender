// Runs one job of the blender kit to its end, apart from the investigator that started it, so a build or a render can take longer than one
// REPL cell. `node tools/job.mjs JOBDIR`: JOBDIR/job.json says what to run ({command, args, cwd, env}); its output goes to JOBDIR/log, and
// JOBDIR/exit.json is written when it ends ({code, signal, seconds}).
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const dir = process.argv[2];
const job = JSON.parse(fs.readFileSync(path.join(dir, "job.json"), "utf8"));
const log = fs.openSync(path.join(dir, "log"), "a");
const started = Date.now();
const child = spawn(job.command, job.args, { cwd: job.cwd, env: { ...process.env, ...job.env }, stdio: ["ignore", log, log] });
fs.writeFileSync(path.join(dir, "pid"), String(child.pid));
const end = (code, signal, error) => {
  fs.writeFileSync(path.join(dir, "exit.json"), JSON.stringify({ code, signal, error, seconds: Math.round((Date.now() - started) / 100) / 10 }));
  process.exit(0);
};
child.on("error", (e) => end(null, null, String(e.message || e)));
child.on("exit", (code, signal) => end(code, signal));
for (const s of ["SIGTERM", "SIGINT", "SIGHUP"]) process.on(s, () => child.kill(s));
