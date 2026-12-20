{
  inputs,
  mkHost,
  lib,
  pkgs,
  stark,
}:
let
  # Exercise a second user without Jarvis's personal profile.
  desktop = { profiles, ... }: {
    imports = [
      profiles.storage
      profiles.desktop
      profiles.agents
      (import ../profiles/apps.nix {
        base = { };
        probe = { config, ... }: {
          xdg.configFile."probe/settings".text = "managed";
          xdg.mimeApps.defaultApplications."application/x-stark-probe" = [ "probe.desktop" ];
          desktop.bindings."Super+F17" = {
            command = "true";
            description = "Probe";
          };
          persist.directories = [ "${config.xdg.dataHome}/probe" ];
          persist.files = [ "${config.xdg.stateHome}/probe-token" ];
        };
      } "base" [ "probe" ])
    ];
    stark.user = "alice";
    home-manager.users.alice.xdg.dataHome = "/home/alice/.data";
    system.stateVersion = lib.trivial.release;
  };
  host = mkHost "atlas" [
    desktop
    ({ options, ... }: {
      apps = lib.mapAttrs (_: _: false) options.apps;
      hardware.bluetooth.enable = false;
      networking.networkmanager.enable = false;
    })
  ];
  enabled = mkHost "atlas" [
    desktop
    {
      virtualisation.docker.rootless.enable = true;
      services.cloudflare-warp.enable = true;
    }
  ];
  inherit (host) config;
  home = config.home-manager.users.alice;
  without =
    app:
    (enabled.extendModules { modules = [ { apps.${app} = false; } ]; }).config.home-manager.users.alice;
in
{
  agent-launch = import ./agents/launch.nix { inherit pkgs host; };
  backups = import ./home/backups.nix { inherit pkgs home; };
  home-state = import ./home/state.nix {
    host = enabled;
    inherit
      config
      mkHost
      lib
      pkgs
      ;
  };
  disabled-apps = builtins.seq config.system.build.toplevel.drvPath pkgs.emptyFile;
  exports = import ./exports.nix { inherit inputs pkgs; };
  installer-sizing = import ./installer/sizing.nix { inherit host pkgs; };
  ordinary-home = import ./storage/ordinary.nix { inherit mkHost lib pkgs; };
  stark = import ./stark/package.nix { inherit pkgs stark; };
  hyprland-config = config.system.build.hyprlandCheck;
  hyprland-enabled = enabled.config.system.build.hyprlandCheck;
  nix-maintenance = import ./system/maintenance.nix { inherit config lib pkgs; };
  noctalia-config = config.system.build.noctaliaCheck;
  noctalia-enabled = enabled.config.system.build.noctaliaCheck;
  noctalia-unknown = import ./apps/noctalia.nix { inherit config pkgs; };
}
// lib.optionalAttrs (config.apps ? atuin && config.apps ? opencode) {
  atuin-mcp =
    let
      servers = user: user.programs.opencode.settings.mcp.servers;
      standalone = without "atuin";
    in
    assert
      (servers enabled.config.home-manager.users.alice).atuin.command == [
        "atuin"
        "mcp"
      ];
    assert standalone.programs.opencode.enable;
    assert !(servers standalone ? atuin);
    pkgs.emptyFile;
}
// lib.optionalAttrs (config.apps ? stark && config.apps ? television) {
  stark-television =
    let
      channel = user: user.xdg.configFile ? "television/cable/nixos-generations.toml";
      standalone = without "stark";
    in
    assert channel enabled.config.home-manager.users.alice;
    assert standalone.programs.television.enable && !(channel standalone);
    assert standalone.xdg.configFile ? "television/cable/files.toml";
    assert !(channel (without "television"));
    pkgs.emptyFile;
}
// lib.optionalAttrs (config.apps ? chatgpt) {
  agent-instructions = import ./agents/instructions.nix {
    inherit
      home
      mkHost
      lib
      pkgs
      ;
  };
}
// import ./apps/themes.nix {
  inherit (enabled) config;
  disabled = config;
  inherit pkgs lib;
}
// import ./apps/shell.nix { inherit mkHost lib pkgs; }
// import ./apps/desktop.nix {
  inherit
    enabled
    config
    lib
    pkgs
    ;
}
