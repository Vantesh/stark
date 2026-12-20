{ pkgs, host }:
let
  disabled = host.config.home-manager.users.alice;
  probe = pkgs.writeShellScript "check-session" ''
    set -eu
    [[ $# == 2 && $1 == "two words" && $2 == '*' ]]
    [[ $AGENT_DATA_HOME == "$data" && $AGENT_STATE_HOME == "$state" ]]
    [[ $AGENT_CACHE_HOME == "$cache" && $AGENT_BUILD_HOME == "$cache/builds" ]]
    [[ $TMPDIR == "$AGENT_TMPDIR" && $TMPDIR == "$AGENT_CACHE_HOME"/scratch/session.* ]]
    [[ -d $TMPDIR && $(stat -c %u:%a "$TMPDIR") == "$UID:700" ]]
    if ${pkgs.util-linux}/bin/flock -n "$TMPDIR" true; then exit 1; fi
    exit 42
  '';
  testHost = host.extendModules {
    modules = [
      {
        home-manager.users.alice = {
          agents.launchers.probe = "${probe}";
          xdg.cacheHome = "/home/alice/.test-cache";
          xdg.stateHome = "/home/alice/.test-state";
        };
      }
    ];
  };
  home = testHost.config.home-manager.users.alice;
  runner = pkgs.lib.findSingle (
    pkg: pkg.name == "agent-run"
  ) (throw "Missing agent-run") (throw "Duplicate agent-run") home.home.packages;
  rules = pkgs.writeText "user-tmpfiles.conf" (
    pkgs.lib.concatStringsSep "\n" home.systemd.user.tmpfiles.rules
  );
in
assert disabled.agents.launchers == { };
pkgs.runCommand "agent-launch" { } ''
  test -f ${disabled.home.file.".agents/skills".source}/grilling/SKILL.md
  export HOME="$PWD${home.home.homeDirectory}"
  export data="$PWD${home.xdg.dataHome}/agents"
  export cache="$PWD${home.xdg.cacheHome}/agents"
  export state="$PWD${home.xdg.stateHome}/agents"
  export PATH="${pkgs.lib.concatStringsSep ":" home.home.sessionPath}:${runner}/bin:$PATH"
  for cmd in probe agent-run; do
    substitute "$(command -v "$cmd")" "$cmd" --replace-fail ${home.home.homeDirectory} "$HOME"
    chmod +x "$cmd"
  done
  # Start with an empty cache so the launcher must recreate scratch space.
  ${pkgs.systemd}/bin/systemd-tmpfiles --root="$PWD" \
    --exclude-prefix=${home.xdg.cacheHome} --create - < ${rules}
  check_launch() {
    local status=0
    "$@" "two words" '*' || status=$?
    test "$status" = 42
  }
  check_launch ./probe
  check_launch ./agent-run ${probe}
  sessions=("$cache"/scratch/session.*)
  test "''${#sessions[@]}" = 2
  chmod 755 "$state"
  if ./agent-run true 2>error; then exit 1; fi
  grep -q 'missing or unsafe directory' error
  touch "$out"
''
