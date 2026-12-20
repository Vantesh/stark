{
  mkHost,
  lib,
  pkgs,
}:
let
  # Exercise a second user without Jarvis's personal profile.
  desktop = { profiles, ... }: {
    imports = [
      profiles.desktop
      profiles.agents
    ];
    stark.user = "alice";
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
  sandbox = builtins.replaceStrings [ "/home/alice" "/etc/brave" ] [ "./alice" "./brave" ];
  without =
    app:
    (enabled.extendModules { modules = [ { apps.${app} = false; } ]; }).config.home-manager.users.alice;
in
{
  agent-launch = import ./agents/launch.nix { inherit pkgs host; };
  backups = import ./home/backups.nix { inherit pkgs home; };
  disabled-apps = import ./apps/disabled.nix { inherit config pkgs sandbox; };
  installer-sizing = import ./installer/sizing.nix { inherit host pkgs; };
  noctalia-config = config.system.build.noctaliaCheck;
  noctalia-enabled = enabled.config.system.build.noctaliaCheck;
  noctalia-unknown = import ./apps/noctalia.nix { inherit config pkgs; };
  nix-maintenance = import ./system/maintenance.nix { inherit config lib pkgs; };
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
// import ./apps/shell.nix { inherit mkHost lib pkgs; }
