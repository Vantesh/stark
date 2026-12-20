{
  enabled,
  lib,
  pkgs,
}:
let
  inherit (enabled.config) apps;
  home = enabled.config.home-manager.users.alice;
  without =
    app:
    (enabled.extendModules { modules = [ { apps.${app} = false; } ]; }).config.home-manager.users.alice;
in
lib.optionalAttrs (apps ? atuin && apps ? opencode) {
  atuin-mcp =
    let
      servers = user: user.programs.opencode.settings.mcp.servers;
      standalone = without "atuin";
    in
    assert
      (servers home).atuin.command == [
        "atuin"
        "mcp"
      ];
    assert standalone.programs.opencode.enable;
    assert !(servers standalone ? atuin);
    pkgs.emptyFile;
}
// lib.optionalAttrs (apps ? stark && apps ? television) {
  stark-television =
    let
      channel = user: user.xdg.configFile ? "television/cable/nixos-generations.toml";
      standalone = without "stark";
    in
    assert channel home;
    assert standalone.programs.television.enable && !(channel standalone);
    assert standalone.xdg.configFile ? "television/cable/files.toml";
    assert !(channel (without "television"));
    pkgs.emptyFile;
}
