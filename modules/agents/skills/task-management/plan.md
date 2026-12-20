# Create a plan

Use a lowercase, hyphenated plan name and a verifiable outcome for each task.
Pass JSON on stdin:

```sh
~/.agents/skills/task-management/tasks create quickstart <<'JSON'
{
  "goal": "Fix the quickstart",
  "done_when": "A new reader can follow the guide from a clean checkout",
  "tasks": [
    {"id": 1, "title": "Fix the example", "done_when": "The command runs", "files": ["README.md"]},
    {"id": 2, "title": "Check links", "done_when": "Local links resolve", "depends_on": [1]}
  ]
}
JSON
```

Use stable positive IDs and put prerequisites first. Add `files` to the
plan or task when useful. Set `parallel: true` only for independent work.

To revise the scope, edit `.tmp/tasks/PLAN.json` and validate with `show PLAN`.
Preserve IDs, checkpoints and results. Use `update` for progress.
