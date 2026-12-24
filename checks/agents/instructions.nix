{
  mkTestHost,
  withoutApp,
  pkgs,
}:
let
  host = mkTestHost "atlas" [ ({ profiles, ... }: { imports = [ profiles.agents ]; }) ];
  enabled = host.config.home-manager.users.alice;
  withoutOpencode = withoutApp "opencode";
  disabled = withoutOpencode.home-manager.users.alice;
in
assert host.config.programs.nix-ld.enable;
assert withoutOpencode.programs.nix-ld.enable;
assert !disabled.programs.opencode.enable;
assert disabled.programs.opencode.skills == { };
assert !(disabled.xdg.configFile ? "opencode/AGENTS.md");
assert !(disabled.home.sessionVariables ? PONYTAIL_DEFAULT_MODE);
assert !(builtins.elem "${disabled.xdg.dataHome}/opencode" disabled.persist.directories);
assert builtins.elem "${enabled.xdg.dataHome}/opencode" enabled.persist.directories;
pkgs.runCommand "agent-instructions" { } ''
  test -s ${enabled.xdg.configFile."opencode/AGENTS.md".source}
  export HOME="$PWD/home"
  mkdir -p "$HOME/.config/fish"
  ln -s ${enabled.xdg.configFile."fish/config.fish".source} "$HOME/.config/fish/config.fish"
  ${pkgs.fish}/bin/fish --login -c '
    test "$PONYTAIL_DEFAULT_MODE" = lite
  '
  touch "$out"
''
