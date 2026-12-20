{
  mkTestHost,
  home,
  pkgs,
}:
let
  host = mkTestHost "atlas" [ ({ profiles, ... }: { imports = [ profiles.agents ]; }) ];
  enabled = host.config.home-manager.users.alice;
in
assert !(home.xdg.configFile ? "codex/AGENTS.md");
pkgs.runCommand "agent-instructions" { } ''
  cmp ${../../modules/agents/storage.md} ${enabled.xdg.configFile."codex/AGENTS.md".source}
  touch "$out"
''
