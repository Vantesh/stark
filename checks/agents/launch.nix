{
  lib,
  pkgs,
  home,
}:
let
  storage = import ../../modules/system/agents/storage.nix { config.apps.agents.probe = { }; };
  agent = storage.flake.modules.homeManager.agents {
    inherit lib pkgs;
    appEnabled = _: true;
    config = {
      inherit (home) xdg;
      programs.probe.package = pkgs.writeShellScriptBin "probe" ''
        set -eu
        [[ $# == 2 && $1 == "two words" && $2 == '*' ]]
        [[ $TMPDIR == "$AGENT_TMPDIR" && $TMPDIR == "$AGENT_CACHE_HOME"/scratch/session.* ]]
        [[ -d $TMPDIR && $(stat -c %u:%a "$TMPDIR") == "$UID:700" ]]
        exit 42
      '';
    };
  };
in
pkgs.runCommand "agent-launch" { } ''
  substitute ${builtins.head agent.home.sessionPath.content}/probe probe \
    --replace-fail /home/alice "$PWD/alice"
  chmod +x probe
  mkdir -p -m 700 alice/.local/{share/agents,share/agents/{workspaces,vms,assets,tools,scripts},state/agents}
  status=0
  ./probe "two words" '*' || status=$?
  test "$status" = 42
  touch "$out"
''
