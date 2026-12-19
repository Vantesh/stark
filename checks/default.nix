{
  mkHost,
  lib,
  pkgs,
}:
let
  # Exercise a second user without Jarvis's personal profile or optional apps.
  host = mkHost "atlas" [
    ({ profiles, options, ... }: {
      imports = [
        profiles.desktop
        profiles.agents
      ];
      stark.user = "alice";
      system.stateVersion = lib.trivial.release;
      apps = lib.mapAttrs (_: _: false) options.apps;
      hardware.bluetooth.enable = false;
      networking.networkmanager.enable = false;
    })
  ];
  inherit (host) config;
  home = config.home-manager.users.alice;
  sandbox = builtins.replaceStrings [ "/home/alice" "/etc/brave" ] [ "./alice" "./brave" ];
in
{
  agent-instructions = import ./agents/instructions.nix {
    inherit
      mkHost
      lib
      pkgs
      sandbox
      ;
  };
  agent-launch = import ./agents/launch.nix { inherit lib pkgs home; };
  backups = import ./home/backups.nix { inherit pkgs home; };
  disabled-apps = import ./apps/disabled.nix {
    inherit
      config
      home
      pkgs
      sandbox
      ;
  };
  installer-sizing = import ./installer/sizing.nix { inherit host pkgs; };
  nix-maintenance = import ./system/maintenance.nix { inherit config lib pkgs; };
}
