import assert from "node:assert/strict";
import * as fs from "node:fs";

const root = ".tmp/tasks";
const [command = "help", feature, seq, ...rest] = process.argv.slice(2);
const queries = ["status", "next", "parallel", "blocked", "validate"];
const usage = `router.sh <command> [feature] [seq] [text]
  status | next | parallel | blocked | validate  [feature]
  focus                                        feature
  deps | start | unblock                       feature seq
  block | complete                             feature seq "reason or summary"
  close                                        feature "verification summary"`;

function exists(path: string, kind: "file" | "directory") {
  const stat = fs.lstatSync(path, { throwIfNoEntry: false });
  if (!stat) return false;
  assert(kind === "file" ? stat.isFile() : stat.isDirectory(),
    `${path}: expected a regular ${kind}, not a symlink or special file`);
  return true;
}

function text(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(text);
}

function read(path: string): Record<string, unknown> {
  assert(exists(path, "file"), `Missing ${path}`);
  let data;
  try {
    data = JSON.parse(fs.readFileSync(path, "utf8"));
  } catch (error) {
    throw new Error(`${path}: ${error}`);
  }
  assert(data && typeof data === "object" && !Array.isArray(data), `${path}: expected an object`);
  assert(strings(data.context_files), `${path}: invalid context_files`);
  assert(data.reference_files === undefined || strings(data.reference_files), `${path}: invalid reference_files`);
  assert(data.completed_at === null || text(data.completed_at), `${path}: invalid completed_at`);
  return data;
}

function save(path: string, data: object) {
  const temp = `${path}.${process.pid}.tmp`;
  const fd = fs.openSync(temp, "wx", fs.statSync(path).mode & 0o777);
  try {
    try {
      fs.writeFileSync(fd, JSON.stringify(data, null, 2) + "\n");
    } finally {
      fs.closeSync(fd);
    }
    fs.renameSync(temp, path);
  } finally {
    fs.rmSync(temp, { force: true });
  }
}

function summary(parts: string[]) {
  const value = parts.join(" ").trim();
  assert(value && value.length <= 200, "Provide a reason or summary of 1–200 characters");
  return value;
}

function run(slug: string) {
  assert(slug && slug !== "." && slug !== ".." && !/[/\\]/.test(slug), "Expected a single feature name");
  const dir = `${root}/${slug}`;
  assert(exists(dir, "directory"), `Missing ${dir}`);
  const path = `${dir}/task.json`;
  const plan = read(path);
  assert(plan.id === slug, "task.json: id must match the feature name");
  assert(text(plan.name) && text(plan.objective) && text(plan.created_at), "task.json: expected name, objective and created_at");
  assert(text(plan.status) && ["active", "blocked", "completed"].includes(plan.status), "task.json: invalid status");
  assert(strings(plan.exit_criteria) && plan.exit_criteria.length, "task.json: missing exit criteria");

  const files = fs.readdirSync(dir).filter(name => /^subtask_.*\.json$/.test(name)).sort();
  const tasks = files.map(file => {
    const path = `${dir}/${file}`;
    const data = read(path);
    const { id, seq, title, status, depends_on, parallel, acceptance_criteria, deliverables } = data;
    assert(text(seq) && /^\d{2}$/.test(seq) && file === `subtask_${seq}.json`, `${file}: invalid sequence or filename`);
    assert(text(id) && id.startsWith(`${slug}-`) && text(title), `${file}: invalid id or title`);
    assert(text(status) && ["pending", "in_progress", "blocked", "completed"].includes(status), `${file}: invalid status`);
    assert(strings(depends_on) && typeof parallel === "boolean", `${file}: invalid depends_on or parallel`);
    assert(strings(acceptance_criteria) && acceptance_criteria.length, `${file}: missing acceptance criteria`);
    assert(strings(deliverables) && deliverables.length, `${file}: missing deliverables`);
    assert(data.started_at === null || text(data.started_at), `${file}: invalid started_at`);
    assert(data.completion_summary === null || text(data.completion_summary), `${file}: invalid completion_summary`);
    if (status === "blocked") assert(text(data.blocked_reason), `${file}: missing blocked_reason`);
    if (status === "completed") assert(data.completed_at && data.completion_summary, `${file}: missing completion record`);
    return { path, data, id, seq, title, status, depends_on, parallel, acceptance_criteria, deliverables };
  });

  type Task = typeof tasks[number];
  const bySeq = new Map(tasks.map(t => [t.seq, t]));
  function lookup(key: string) {
    const task = bySeq.get(key);
    assert(task, `Unknown subtask ${key}`);
    return task;
  }
  const checked = new Set<string>();
  function visit(task: Task, trail: string[]) {
    if (checked.has(task.seq)) return;
    const chain = [...trail, task.seq];
    assert(!trail.includes(task.seq), `Dependency cycle: ${chain.join(" -> ")}`);
    for (const dep of task.depends_on) visit(lookup(dep), chain);
    checked.add(task.seq);
  }
  for (const task of tasks) visit(task, []);

  const count = (status: string) => tasks.filter(t => t.status === status).length;
  const done = count("completed");
  const finished = done === tasks.length && done > 0;
  assert(plan.subtask_count === tasks.length, `task.json: expected subtask_count ${tasks.length}`);
  assert(Number.isInteger(plan.completed_count), "task.json: invalid completed_count");
  // Retrying complete repairs a count left stale between the two atomic writes.
  if (command !== "complete") assert(plan.completed_count === done, `task.json: expected completed_count ${done}`);
  assert(plan.status !== "completed" || finished, "Completed feature has unfinished tasks");
  const waiting = (t: Task) => t.depends_on.filter(dep => lookup(dep).status !== "completed");
  const active = plan.status === "active";
  const ready = (t: Task) => active && t.status === "pending" && !waiting(t).length;
  const label = (t: Task) => `${t.id} [${t.status}] ${t.title}`;

  if (queries.includes(command) || command === "focus" || command === "deps") {
    console.log(`[${slug}] ${plan.name} (${plan.status}, ${done}/${tasks.length} done)`);
  }
  switch (command) {
    case "validate":
      return console.log("Valid");
    case "status":
      if (!feature) return;
      console.log(`${count("pending")} pending, ${count("in_progress")} in progress, ${count("blocked")} blocked`);
      for (const task of tasks) console.log(label(task));
      if (active && finished) console.log("Verify exit criteria before closing.");
      return;
    case "focus": {
      if (!active) return;
      if (finished) return console.log("Verify exit criteria before closing.");
      const task = tasks.find(t => t.status === "in_progress") ?? tasks.find(ready);
      if (!task) return console.log("No ready tasks; check blocked.");
      console.log(label(task));
      console.log("Deliver:", task.deliverables.join("; "));
      console.log("Verify:", task.acceptance_criteria.join("; "));
      for (const key of ["context_files", "reference_files"]) {
        const files = new Set<string>();
        for (const list of [plan[key], task.data[key]]) {
          if (strings(list)) for (const file of list) files.add(file);
        }
        if (files.size) console.log(`${key}:`, ...files);
      }
      return;
    }
    case "next":
    case "parallel": {
      const available = tasks.filter(t => ready(t) && (command === "next" || t.parallel));
      if (!available.length) console.log("No ready tasks");
      for (const t of available) {
        console.log(label(t), t.parallel ? "(parallel)" : "(sequential)");
      }
      return;
    }
    case "blocked":
      for (const task of tasks) {
        if (task.status === "blocked") console.log(label(task), task.data.blocked_reason);
        const deps = waiting(task);
        if (task.status === "pending" && deps.length) console.log(label(task), "waiting:", deps.join(", "));
      }
      return;
    case "deps": {
      const shown = new Set<string>();
      function show(task: Task, indent: string) {
        console.log(indent + label(task));
        if (shown.has(task.seq)) return;
        shown.add(task.seq);
        for (const dep of task.depends_on) show(lookup(dep), indent + "  ");
      }
      return show(lookup(seq), "");
    }
    case "close":
      if (plan.status === "completed") return console.log("Already closed");
      assert(active && finished, "Only an active feature with all subtasks completed can close");
      plan.exit_summary = summary([seq, ...rest]);
      plan.completed_at = new Date().toISOString();
      plan.status = "completed";
      save(path, plan);
      return console.log("Closed:", plan.exit_summary);
  }

  const task = lookup(seq);
  const { data, status } = task;
  if (command === "complete" && status === "completed") {
    if (plan.completed_count !== done) save(path, { ...plan, completed_count: done });
    return console.log("Already completed:", data.completion_summary);
  }
  assert(active && status !== "completed", "Expected an unfinished task in an active feature");
  switch (command) {
    case "block":
      data.blocked_reason = summary(rest);
      data.status = "blocked";
      break;
    case "unblock":
      assert(status === "blocked", "Task is not explicitly blocked");
      delete data.blocked_reason;
      data.status = "pending";
      break;
    case "start":
    case "complete":
      assert(ready(task) || (status === "in_progress" && !waiting(task).length), "Task is blocked or waiting on prerequisites");
      if (command === "start") {
        data.status = "in_progress";
        data.started_at ??= new Date().toISOString();
      } else {
        data.status = "completed";
        data.completed_at = new Date().toISOString();
        data.completion_summary = summary(rest);
      }
      break;
    default:
      throw new Error(usage);
  }
  save(task.path, data);
  if (command === "complete") save(path, { ...plan, completed_count: done + 1 });
  console.log(`${task.id}: ${data.status}`);
}

function main() {
  if (["help", "-h", "--help"].includes(command)) return console.log(usage);
  if (queries.includes(command)) assert(seq === undefined, usage);
  else if (command === "focus") assert(feature && seq === undefined, usage);
  else {
    assert(feature && seq && ["deps", "start", "block", "unblock", "complete", "close"].includes(command), usage);
    if (["deps", "start", "unblock"].includes(command)) assert(!rest.length, usage);
  }
  const present = exists(".tmp", "directory") && exists(root, "directory");
  if (feature !== undefined) return run(feature);
  const dirs = present ? fs.readdirSync(root, { withFileTypes: true }) : [];
  const features = dirs.filter(d => d.isDirectory());
  if (!features.length) console.log("No trackers found.");
  for (const dir of features) {
    try {
      run(dir.name);
    } catch (error) {
      console.error(`[${dir.name}] ${error instanceof Error ? error.message : error}`);
      process.exitCode = 1;
    }
  }
}

try {
  main();
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
}
