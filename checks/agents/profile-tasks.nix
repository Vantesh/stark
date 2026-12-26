{ pkgs, home }:
let
  skills = home.xdg.configFile;
  tracker = skills."opencode/skills/task-management".source;
in
pkgs.runCommand "agent-tasks" { } ''
  set -o pipefail
  test -s ${skills."opencode/skills/grilling".source}/SKILL.md
  test -s ${tracker}/SKILL.md
  test -s ${tracker}/plan.md
  tasks=${tracker}/tasks
  "$tasks" create demo <<'JSON'
  {"goal":"Deploy","done_when":"Login works","tasks":[
    {"id":7,"title":"Check docs","done_when":"Links work"},
    {"id":1,"title":"Build","done_when":"Build passes"},
    {"id":2,"title":"Boot","done_when":"Boot passes","depends_on":[1]},
    {"id":3,"title":"Log in","done_when":"Login passes","depends_on":[2]}
  ]}
  JSON
  if "$tasks" update demo 2 done "Too early"; then exit 1; fi
  test "$("$tasks" list demo)" = $'demo  ·  0/4 done\n#7 Check docs\n#1 Build'
  "$tasks" update demo 1 checkpoint "Run build on target" >reply
  test ! -s reply
  test "$("$tasks" list demo)" = $'demo  ·  0/4 done\n#1 Build\n#7 Check docs'
  "$tasks" show demo 7 | grep -F 'Verify: Links work'
  "$tasks" update demo 7 done "Links checked"
  "$tasks" update demo 1 block "Offline"
  "$tasks" list demo | grep -Fx 'No runnable tasks.'
  if "$tasks" update demo 1 done "Still offline"; then exit 1; fi
  "$tasks" update demo 1 unblock
  "$tasks" | grep -F 'Run build on target'
  "$tasks" update demo 1 done "Built"
  test "$("$tasks" list demo)" = $'demo  ·  2/4 done\n#2 Boot'
  "$tasks" update demo 2 done "Booted"
  "$tasks" update demo 3 done "Logged in"
  "$tasks" close demo "Verified"
  "$tasks" | grep -F 'No open plans'
  "$tasks" update demo 1 reopen "Build changed"
  "$tasks" | grep -F '1/4 done'
  "$tasks" show demo 3 | grep -Fx 'Checkpoint: Recheck after #1: Build changed. Previous result: Logged in'
  if "$tasks" close demo "Stale"; then exit 1; fi
  ln -s demo.json .tmp/tasks/alias.json
  if "$tasks" show alias; then exit 1; fi
  touch "$out"
''
