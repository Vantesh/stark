{ pkgs, home }:
let
  tasks = "${home.home.file.".agents/skills".source}/task-management/tasks";
in
pkgs.runCommand "agent-tasks" { } ''
  set -o pipefail
  tasks=${tasks}
  test -s "$(dirname "$tasks")/plan.md"
  "$tasks" create demo <<'JSON'
  {"goal":"Deploy","done_when":"Login works","tasks":[
    {"id":1,"title":"Build","done_when":"Build passes"},
    {"id":2,"title":"Boot","done_when":"Boot passes","depends_on":[1]},
    {"id":3,"title":"Log in","done_when":"Login passes","depends_on":[2]}
  ]}
  JSON
  if "$tasks" update demo 2 done "Too early"; then exit 1; fi
  test "$("$tasks" list demo)" = $'demo  ·  0/3 done\n#1 Build'
  "$tasks" update demo 1 checkpoint "Run build on target" >reply
  test ! -s reply
  "$tasks" update demo 1 block "Offline"
  "$tasks" list demo | grep -Fx 'No runnable tasks.'
  if "$tasks" update demo 1 done "Still offline"; then exit 1; fi
  "$tasks" update demo 1 unblock
  "$tasks" | grep -F 'Run build on target'
  "$tasks" update demo 1 done "Built"
  test "$("$tasks" list demo)" = $'demo  ·  1/3 done\n#2 Boot'
  "$tasks" update demo 2 done "Booted"
  "$tasks" update demo 3 done "Logged in"
  "$tasks" close demo "Verified"
  "$tasks" | grep -F 'No open plans'
  "$tasks" update demo 1 reopen "Build changed"
  "$tasks" | grep -F '0/3 done'
  if "$tasks" close demo "Stale"; then exit 1; fi
  "$tasks" create choices <<'JSON'
  {"goal":"Review","done_when":"Both checked","tasks":[
    {"id":1,"title":"Check docs","done_when":"Links work"},
    {"id":7,"title":"Check code","done_when":"Tests pass"}
  ]}
  JSON
  "$tasks" update choices 7 checkpoint "Run tests"
  test "$("$tasks" list choices)" = $'choices  ·  0/2 done\n#7 Check code\n#1 Check docs'
  "$tasks" show choices 7 | grep -F 'Verify: Tests pass'
  ln -s demo.json .tmp/tasks/alias.json
  if "$tasks" show alias; then exit 1; fi
  touch "$out"
''
