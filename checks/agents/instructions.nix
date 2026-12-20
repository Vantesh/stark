{
  mkHost,
  home,
  lib,
  pkgs,
}:
let
  host = mkHost "atlas" [
    ({ profiles, ... }: {
      imports = [ profiles.agents ];
      stark.user = "alice";
      system.stateVersion = lib.trivial.release;
    })
  ];
  enabled = host.config.home-manager.users.alice;
in
assert !(home.xdg.configFile ? "codex/AGENTS.md");
pkgs.runCommand "agent-instructions" { } ''
  cmp ${../../modules/agents/storage.md} ${enabled.xdg.configFile."codex/AGENTS.md".source}
  touch "$out"
''
