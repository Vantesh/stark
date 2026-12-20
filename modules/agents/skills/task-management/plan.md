# Example plan

`.tmp/tasks/my-feature/task.json`:

```json
{
  "id": "my-feature",
  "name": "Deployment review",
  "status": "active",
  "objective": "Check which files will change",
  "context_files": [],
  "reference_files": [],
  "exit_criteria": ["Only the intended paths change"],
  "subtask_count": 1,
  "completed_count": 0,
  "created_at": "2026-11-30T12:00:00Z",
  "completed_at": null
}
```

`.tmp/tasks/my-feature/subtask_01.json`:

```json
{
  "id": "my-feature-01",
  "seq": "01",
  "title": "Preview deployment",
  "status": "pending",
  "depends_on": [],
  "parallel": false,
  "context_files": [],
  "reference_files": [],
  "acceptance_criteria": ["The diff contains no unexpected paths"],
  "deliverables": ["List of changed paths"],
  "started_at": null,
  "completed_at": null,
  "completion_summary": null
}
```

Use the actual creation time. For a dependent task, use `subtask_02.json`,
update `id` and `seq`, set `depends_on` to `["01"]`, and increment `subtask_count`.
