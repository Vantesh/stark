{
  inputs,
  pins,
  homeManager,
  mkHost,
  lib,
  pkgs,
  stark,
}:
let
  mkTestHost =
    name: modules:
    mkHost name (
      [
        {
          stark.user = lib.mkDefault "alice";
          system.stateVersion = lib.trivial.release;
        }
      ]
      ++ modules
    );
  disableApps = { options, ... }: { apps = lib.mapAttrs (_: _: false) options.apps; };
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
    home-manager.users.alice.xdg.dataHome = "/home/alice/.data";
  };
  host = mkTestHost "atlas" [
    desktop
    disableApps
    {
      hardware.bluetooth.enable = false;
      networking.networkmanager.enable = false;
    }
  ];
  enabled = mkTestHost "atlas" [
    desktop
    { services.cloudflare-warp.enable = true; }
  ];
  withoutApp = app: (enabled.extendModules { modules = [ { apps.${app} = false; } ]; }).config;
  inherit (host) config;
  home = config.home-manager.users.alice;
  unregistered = builtins.attrNames (
    removeAttrs homeManager (
      [
        "home"
        "desktop"
        "shell"
        "agents"
      ]
      ++ builtins.attrNames config.apps
    )
  );
in
{
  agent-launch = import ./agents/launch.nix { inherit pkgs host; };
  agent-tasks = import ./agents/tasks.nix { inherit pkgs home; };
  backups = import ./home/backups.nix { inherit pkgs home; };
  home-state = import ./home/state.nix {
    host = enabled;
    inherit
      config
      mkTestHost
      lib
      pkgs
      ;
  };
  disabled-apps =
    assert
      unregistered == [ ] || throw "No profile switch for: ${lib.concatStringsSep ", " unregistered}";
    builtins.seq config.system.build.toplevel.drvPath pkgs.emptyFile;
  exports = import ./exports.nix { inherit inputs pins pkgs; };
  installer-sizing = import ./installer/sizing.nix { inherit host pkgs; };
  ordinary-home = import ./storage/ordinary.nix { inherit mkTestHost lib pkgs; };
  stark = import ./stark/package.nix { inherit pkgs stark; };
  hyprland-config = config.system.build.hyprlandCheck;
  hyprland-enabled = enabled.config.system.build.hyprlandCheck;
  nix-maintenance = import ./system/maintenance.nix { inherit config lib pkgs; };
  noctalia-config = config.system.build.noctaliaCheck;
  noctalia-enabled = enabled.config.system.build.noctaliaCheck;
  noctalia-unknown = import ./apps/noctalia.nix { inherit config pkgs; };
  agent-instructions = import ./agents/instructions.nix {
    inherit
      home
      mkTestHost
      pkgs
      ;
  };
}
// import ./apps/integrations.nix { inherit enabled withoutApp pkgs; }
// import ./apps/themes.nix {
  inherit (enabled) config;
  disabled = config;
  withoutBrave = withoutApp "brave";
  inherit pkgs lib;
}
// import ./apps/shell.nix {
  inherit
    mkTestHost
    disableApps
    lib
    pkgs
    ;
}
// import ./apps/desktop.nix {
  withoutLocalSend = withoutApp "localsend";
  inherit
    enabled
    config
    lib
    pkgs
    ;
}
