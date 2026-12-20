# Agent storage

- Use `$TMPDIR` for disposable files. If unset or different from `$AGENT_TMPDIR`,
  run `agent-run <command>`. Disk scratch ages out after 14 days of inactivity.
- Write persistent work only under `$AGENT_DATA_HOME` from `agent-run`. Check
  `workspaces/`, `vms/`, `assets/`, `tools/` and `scripts/` for reusable work first.
  Record origin and purpose. Never age out workspaces or assets.
- Reuse native tool caches (including the pnpm store) and compatible builds in
  `$AGENT_BUILD_HOME/<project>`. Avoid duplicate `node_modules` installs.
  Use Git worktrees or reflinks for isolated copies and qcow2 overlays for VMs.
- Keep rebuildable files in `$AGENT_CACHE_HOME` and private recovery metadata in
  `$AGENT_STATE_HOME`. Inspect unfamiliar scripts and keep credentials out of
  shared files and reports.
