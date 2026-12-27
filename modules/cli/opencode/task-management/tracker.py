"""Manage worktree-local plans from the project root."""

import fcntl
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import NotRequired, TypedDict

ROOT = Path(".tmp/tasks")
USAGE = """tasks [list [PLAN] | show PLAN [ID]]
tasks create PLAN < plan.json
tasks update PLAN ID checkpoint|block|unblock|done|reopen [NOTE]
tasks close PLAN EVIDENCE"""


class Outcome(TypedDict):
    done_when: str
    files: NotRequired[list[str]]
    result: NotRequired[str]
    completed_at: NotRequired[str]


class Task(Outcome):
    id: int
    title: str
    depends_on: NotRequired[list[int]]
    parallel: NotRequired[bool]
    checkpoint: NotRequired[str]
    blocked: NotRequired[str]


class Plan(Outcome):
    goal: str
    tasks: list[Task]
    created_at: NotRequired[str]


def require(ok: object, reason: str):
    if not ok:
        raise ValueError(reason)


def text(value: object) -> bool:
    return (
        isinstance(value, str) and bool(value.strip()) and not re.search(r"[\x00-\x1f\x7f]", value)
    )


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def validate_item(item: Outcome, fields: set[str]):
    require(isinstance(item, dict) and text(item.get("done_when")), "Expected a one-line done_when")
    unknown = item.keys() - fields
    if unknown:
        raise ValueError(f"Unknown fields: {', '.join(sorted(unknown))}")
    files = item.get("files", [])
    require(isinstance(files, list) and all(map(text, files)), "Invalid files")
    if "result" in item or "completed_at" in item:
        require(
            text(item.get("result")) and text(item.get("completed_at")), "Missing evidence or date"
        )


def validate(plan: Plan):
    validate_item(plan, set(Plan.__annotations__))
    require(
        text(plan.get("goal")) and isinstance(plan.get("tasks"), list) and plan["tasks"],
        "Expected a goal and tasks",
    )
    require("created_at" not in plan or text(plan["created_at"]), "Invalid creation date")
    seen: dict[int, Task] = {}
    for task in plan["tasks"]:
        validate_item(task, set(Task.__annotations__))
        n = task.get("id")
        require(
            type(n) is int and n > 0 and n not in seen and text(task.get("title")),
            "Expected unique positive IDs and titles",
        )
        require(isinstance(task.get("parallel", False), bool), f"#{n}: invalid parallel flag")
        for key in ("blocked", "checkpoint"):
            if key in task:
                require(text(task[key]) and "result" not in task, f"#{n}: invalid progress note")
        # Requiring earlier prerequisites prevents cycles and orders re-verification.
        deps = task.get("depends_on", [])
        require(isinstance(deps, list), f"#{n}: invalid dependencies")
        for dep in deps:
            require(type(dep) is int and dep in seen, f"#{n}: put prerequisite #{dep} first")
            require(
                "result" not in task or "result" in seen[dep],
                f"#{n}: unfinished prerequisite #{dep}",
            )
        seen[n] = task
    require("result" not in plan or not unfinished(plan), "Closed plan has unfinished tasks")


def path_for(name: str) -> Path:
    require(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name), "Use a lowercase kebab-case plan name")
    return ROOT / f"{name}.json"


def load(name: str) -> Plan:
    path = path_for(name)
    require(path.is_file(follow_symlinks=False), f"Expected a regular file: {path}")
    plan = json.loads(path.read_text(encoding="utf-8"))
    validate(plan)
    return plan


def save(name: str, plan: Plan):
    validate(plan)
    with tempfile.NamedTemporaryFile("w", dir=ROOT, encoding="utf-8", delete_on_close=False) as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.close()
        os.replace(f.name, path_for(name))


def unfinished(plan: Plan) -> dict[int, Task]:
    return {t["id"]: t for t in plan["tasks"] if "result" not in t}


def waiting(task: Task, pending: dict[int, Task]) -> list[int]:
    return [n for n in task.get("depends_on", []) if n in pending]


def runnable(pending: dict[int, Task]) -> list[Task]:
    ready = [t for t in pending.values() if "blocked" not in t and not waiting(t, pending)]
    return sorted(ready, key=lambda t: "checkpoint" not in t)


def progress(name: str, plan: Plan, pending: dict[int, Task]) -> str:
    total = len(plan["tasks"])
    return f"{name}  ·  {total - len(pending)}/{total} done"


def label(task: Task) -> str:
    return f"#{task['id']} {task['title']}" + (" (parallel)" if task.get("parallel") else "")


def details(plan: Plan, focus: Task | None):
    if focus and "checkpoint" in focus:
        print("Checkpoint:", focus["checkpoint"])
    if focus and "result" in focus:
        print("Done:", focus["result"])
    print("Verify:", (focus or plan)["done_when"])
    files = plan.get("files", []) + (focus.get("files", []) if focus else [])
    if files:
        print("Files:", *dict.fromkeys(files))
    if "result" in plan:
        print("Closed:", plan["result"])


def show(name: str, plan: Plan, selected: Task | None = None, *, brief: bool = False):
    pending = unfinished(plan)
    ready = runnable(pending)
    focus = selected
    if selected:
        state = label(selected)
    elif ready:
        focus = ready[0]
        action = "Resume" if "checkpoint" in focus else "Next"
        state = f"{action} → {label(focus)}"
    elif pending:
        focus = next(iter(pending.values()))
        state = f"Blocked → {focus['blocked']}"
    else:
        state = "Closed" if "result" in plan else "Verify"
    print(f"{progress(name, plan, pending)}  ·  {state}")
    if brief:
        return
    print("Goal:", plan["goal"])
    if focus and not selected and not ready:
        print(label(focus))
    details(plan, focus)
    tasks = [selected] if selected else pending.values()
    for task in tasks:
        if task is focus and not selected:
            continue
        if "blocked" in task:
            print(f"! Blocked  {label(task)} — {task['blocked']}")
        elif deps := waiting(task, pending):
            print(f"  Waiting  {label(task)} ← #{', #'.join(map(str, deps))}")
        elif not selected:
            status = "Active" if "checkpoint" in task else "Ready"
            print(f"  {status}    {label(task)}")


def finish(item: Outcome, evidence: str):
    require(text(evidence), "Provide verification evidence")
    item["result"] = evidence
    item["completed_at"] = timestamp()


def update(plan: Plan, task: Task, action: str, *notes: str):
    if action == "unblock":
        require(not notes, USAGE)
        require("blocked" in task, "Task isn't blocked")
        del task["blocked"]
        return
    require(len(notes) == 1 and text(notes[0]), USAGE)
    note = notes[0]
    if action == "reopen":
        require("result" in task, "Task is not complete")
        plan.pop("result", None)
        plan.pop("completed_at", None)
        affected_ids = {task["id"]}
        reason = f"Recheck after #{task['id']}: {note}"
        for candidate in plan["tasks"]:
            if candidate is not task and affected_ids.isdisjoint(candidate.get("depends_on", [])):
                continue
            affected_ids.add(candidate["id"])
            if "result" in candidate:
                candidate["checkpoint"] = f"{reason}. Previous result: {candidate.pop('result')}"
                del candidate["completed_at"]
        return
    require("result" not in task, "Reopen completed work first")
    if action == "block":
        task["blocked"] = note
        return
    require(
        "blocked" not in task and not waiting(task, unfinished(plan)),
        "Resolve blockers and prerequisites first",
    )
    if action == "checkpoint":
        task["checkpoint"] = note
    else:
        require(action == "done", USAGE)
        task.pop("checkpoint", None)
        finish(task, note)


def find(plan: Plan, number: str) -> Task:
    for task in plan["tasks"]:
        if str(task["id"]) == number:
            return task
    raise ValueError(f"Unknown task: {number}")


def main(args: list[str]):
    for directory in (ROOT.parent, ROOT):
        if directory.exists(follow_symlinks=False):
            require(directory.is_dir(follow_symlinks=False), f"Expected a directory: {directory}")
        elif args[:1] == ["create"]:
            directory.mkdir(mode=0o700)
    if args in ([], ["list"], ["show"]):
        plans = {p.stem: load(p.stem) for p in sorted(ROOT.glob("*.json"))}
        active = {k: p for k, p in plans.items() if "result" not in p}
        if not active:
            print("No open plans.")
        for name, plan in active.items():
            show(name, plan, brief=args == ["list"] or len(active) > 1)
        return
    match args:
        case ["list", name]:
            plan = load(name)
            pending = unfinished(plan)
            print(progress(name, plan, pending))
            ready = runnable(pending)
            if not ready:
                print("No runnable tasks.")
            for task in ready:
                print(f"#{task['id']} {task['title']}")
            return
        case ["create", name]:
            path = path_for(name)
            require(not path.exists(follow_symlinks=False), f"Already exists: {path}")
            plan = json.load(sys.stdin)
            require(isinstance(plan, dict), "Expected a plan")
            plan["created_at"] = timestamp()
        case ["show", name, *ids] if len(ids) <= 1:
            plan = load(name)
            show(name, plan, find(plan, ids[0]) if ids else None)
            return
        case ["update", name, number, action, *notes]:
            plan = load(name)
            update(plan, find(plan, number), action, *notes)
        case ["close", name, evidence]:
            plan = load(name)
            require(
                "result" not in plan and not unfinished(plan),
                "Verify all tasks before closing an open plan",
            )
            finish(plan, evidence)
        case _:
            raise ValueError(USAGE)
    save(name, plan)
    if args[0] != "update":
        show(name, plan, brief=True)


if __name__ == "__main__":
    try:
        fd = os.open(".", os.O_DIRECTORY)
        fcntl.flock(fd, fcntl.LOCK_EX)
        main(sys.argv[1:])
    except (OSError, ValueError) as error:
        sys.exit(str(error))
