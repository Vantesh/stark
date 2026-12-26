{
  inputs,
  pins,
  homeManager,
  mkHost,
  lib,
  pkgs,
  install,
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
  storage = { profiles, ... }: {
    imports = [ profiles.storage ];
    stark.diskId = "0123456789abcdef";
  };
  minimal = mkTestHost "minimal" [ storage ];
  desktop = { profiles, ... }: {
    imports = [
      storage
      profiles.desktop
      profiles.agents
      (import ../profiles/apps.nix {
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
      } [ ] [ "probe" ])
    ];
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
    ({ profiles, ... }: {
      imports = [ profiles.personal ];
      stark.user = "alice";
    })
  ];
  withoutApp = app: (enabled.extendModules { modules = [ { apps.${app} = false; } ]; }).config;
  inherit (host) config;
  home = config.home-manager.users.alice;
  profileModules = [
    "home"
    "desktop"
    "shell"
  ];
  unregistered = builtins.attrNames (
    removeAttrs homeManager (profileModules ++ builtins.attrNames config.apps)
  );
in
{
  agent-tasks = import ./agents/profile-tasks.nix {
    inherit pkgs;
    home = enabled.config.home-manager.users.alice;
  };
  backups = import ./home/backups.nix { inherit pkgs home; };
  home-state = import ./home/profile-state.nix {
    host = enabled;
    inherit
      config
      minimal
      lib
      pkgs
      ;
  };
  disabled-apps =
    assert
      unregistered == [ ] || throw "No profile switch for: ${lib.concatStringsSep ", " unregistered}";
    builtins.seq config.system.build.toplevel.drvPath pkgs.emptyFile;
  exports = import ./exports.nix { inherit inputs pins pkgs; };
  installer-accounts =
    let
      installable =
        module:
        let
          machine = minimal.extendModules { modules = [ module ]; };
          plan = import ../installer/target.nix "/dev/vda" "/mnt" 8 machine;
        in
        (builtins.tryEval (builtins.toJSON plan)).success;
    in
    assert installable { };
    assert !(installable { users.users.root.hashedPasswordFile = "/run/secret"; });
    assert !(installable { users.users.alice.hashedPassword = "!"; });
    assert !(installable { users.users.bob.isNormalUser = true; });
    assert !(installable { users.users.alice.name = "other"; });
    assert !(installable { users.users.alice.homeMode = "0750"; });
    assert
      !(installable {
        systemd.tmpfiles.settings.preservation."/persist/home/alice".d.mode = lib.mkForce "0750";
      });
    assert !(installable { users.users.alice.extraGroups = lib.mkForce [ ]; });
    assert !(installable { security.sudo-rs.wheelNeedsPassword = false; });
    assert !(installable { security.sudo-rs.defaultOptions = [ "NOPASSWD" ]; });
    assert
      !(installable {
        security.sudo-rs.extraRules = lib.mkForce [
          {
            groups = [ "wheel" ];
            runAs = "nobody";
            commands = [ "ALL" ];
          }
        ];
      });
    assert !(installable { security.pam.services.sudo.unixAuth = false; });
    assert !(installable { security.pam.services.sudo.enable = false; });
    assert !(installable { users.mutableUsers = false; });
    assert !(installable { services.userborn.enable = true; });
    assert !(installable { security.shadow.enable = false; });
    pkgs.emptyFile;
  installer-revision = import ./installer/revision.nix { inherit pkgs install; };
  installer-sizing = import ./installer/profile-sizing.nix { inherit host pkgs; };
  ordinary-home = import ./storage/ordinary.nix { inherit mkTestHost lib pkgs; };
  stark = import ./stark/package.nix { inherit pkgs stark; };
  hyprland-config = config.system.build.hyprlandCheck;
  hyprland-enabled = enabled.config.system.build.hyprlandCheck;
  noctalia-config = config.system.build.noctaliaCheck;
  noctalia-enabled = enabled.config.system.build.noctaliaCheck;
  noctalia-unknown = import ./apps/noctalia.nix { inherit config pkgs; };
  agent-instructions = import ./agents/instructions.nix {
    inherit
      withoutApp
      mkTestHost
      pkgs
      ;
  };
}
// import ./apps/integrations.nix { inherit enabled withoutApp pkgs; }
// import ./apps/profile-themes.nix {
  inherit (enabled) config;
  disabled = config;
  withoutBrave = withoutApp "brave";
  inherit pkgs lib;
}
// import ./apps/profile-shell.nix {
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
