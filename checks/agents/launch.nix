{ pkgs, host }:
let
  disabled = host.config.home-manager.users.alice;
  probe = pkgs.writeShellScript "check-session" ''
    set -eu
    [[ $# == 2 && $1 == "two words" && $2 == '*' ]]
    [[ $TMPDIR == "$AGENT_TMPDIR" && $TMPDIR == "$AGENT_CACHE_HOME"/scratch/session.* ]]
    [[ -d $TMPDIR && $(stat -c %u:%a "$TMPDIR") == "$UID:700" ]]
    if ${pkgs.util-linux}/bin/flock -n "$TMPDIR" true; then exit 1; fi
    exit 42
  '';
  testHost = host.extendModules {
    modules = [ { home-manager.users.alice.agents.launchers.probe = "${probe}"; } ];
  };
  home = testHost.config.home-manager.users.alice;
  runner = pkgs.lib.findSingle (
    pkg: pkg.name == "agent-run"
  ) (throw "Missing agent-run") (throw "Duplicate agent-run") home.home.packages;
  data = pkgs.lib.removePrefix "/home/alice/" home.xdg.dataHome;
in
assert disabled.agents.launchers == { };
pkgs.runCommand "agent-launch" { } ''
  test -f ${disabled.home.file.".agents/skills".source}/grilling/SKILL.md
  test -x ${disabled.home.file.".agents/skills".source}/task-management/router.sh
  export PATH="${pkgs.lib.concatStringsSep ":" home.home.sessionPath}:$PATH"
  substitute "$(command -v probe)" probe \
    --replace-fail /home/alice "$PWD/alice"
  substitute ${runner}/bin/agent-run agent-run \
    --replace-fail /home/alice "$PWD/alice"
  chmod +x probe agent-run
  mkdir -p -m 700 alice/${data}/agents alice/${data}/agents/{workspaces,vms,assets,tools,scripts} alice/.local/state/agents
  status=0
  ./probe "two words" '*' || status=$?
  test "$status" = 42
  ./agent-run true
  sessions=(alice/.cache/agents/scratch/session.*)
  test "''${#sessions[@]}" = 2
  chmod 755 alice/.local/state/agents
  if ./agent-run true 2>error; then exit 1; fi
  grep -q 'missing or unsafe directory' error
  touch "$out"
''
