{
  enabled,
  withoutApp,
  pkgs,
}:
let
  home = enabled.config.home-manager.users.alice;
  without = app: (withoutApp app).home-manager.users.alice;
in
{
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
    assert (servers standalone).context7.type == "remote";
    assert !(servers standalone ? atuin);
    pkgs.emptyFile;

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
