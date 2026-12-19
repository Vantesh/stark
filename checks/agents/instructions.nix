{
  mkHost,
  lib,
  pkgs,
  sandbox,
}:
let
  activate =
    profilesModule:
    let
      machine = mkHost "atlas" [
        {
          stark.user = "alice";
          system.stateVersion = lib.trivial.release;
        }
        profilesModule
      ];
    in
    sandbox machine.config.home-manager.users.alice.home.activation.agentInstructions.data;
  agents = chatgpt: { profiles, ... }: {
    imports = [ profiles.agents ];
    apps.chatgpt = chatgpt;
  };
in
pkgs.runCommand "agent-instructions" { } ''
  run() { "$@"; }
  cd "$TMPDIR"
  policy=.config/stark/agent-storage.md
  mkdir -p alice/.config/{stark,codex,opencode}
  echo policy > "alice/$policy"
  echo local > original
  cp original alice/.config/codex/AGENTS.md
  ${activate (agents true)}
  grep -Fx policy alice/.config/codex/AGENTS.md
  test -L alice/.config/opencode/AGENTS.md
  test -L alice/.agents/AGENTS.md

  ${activate (agents false)}
  cmp original alice/.config/codex/AGENTS.md
  test -L alice/.config/opencode/AGENTS.md

  oldGenPath=$PWD/previous
  mkdir -p "$oldGenPath/home-files/.config/stark"
  mv "alice/$policy" "$oldGenPath/home-files/$policy"
  ${activate ({ profiles, ... }: { imports = [ profiles.shell ]; })}
  test ! -L alice/.config/opencode/AGENTS.md
  test ! -L alice/.agents/AGENTS.md
  cmp original alice/.config/codex/AGENTS.md
  touch "$out"
''
