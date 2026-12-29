{
  pins,
  hosts,
  lib,
  pkgs,
  install,
  stark,
}:
let
  mkTestHost =
    name: modules:
    lib.nixosSystem {
      inherit (pkgs.stdenv.hostPlatform) system;
      specialArgs = {
        inherit pins;
        identity = {
          login = "alice";
          uid = 1000;
          name = "Alice Test";
          email = "alice@example.org";
          githubLogin = "alice-test";
        };
      };
      modules = [
        ../modules/system
        ../modules/cli
        {
          networking.hostName = name;
          system.stateVersion = lib.trivial.release;
          stark.diskId = "0123456789abcdef";
        }
      ]
      ++ modules;
    };
  minimal = mkTestHost "minimal" [ ];
  desktop = mkTestHost "atlas" [ ../modules/desktop ];
  inherit (desktop) config;
  home = config.home-manager.users.alice;
  tracker = ../modules/cli/opencode/task-management/tracker.py;
in
{
  hosts =
    assert lib.all (host: builtins.seq host.config.system.build.toplevel.drvPath true) (
      [
        minimal
        desktop
      ]
      ++ builtins.attrValues hosts
    );
    pkgs.emptyFile;
  home-links = import ./home/links.nix { inherit pkgs home; };
  home-state = import ./home/state.nix { inherit minimal pkgs lib; };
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
    assert
      !(installable {
        disabledModules = [ ../modules/system/user.nix ];
        users.users.alice = {
          isNormalUser = true;
          uid = 1000;
          shell = pkgs.fish;
        };
        users.users.root.hashedPassword = "!";
        programs.fish.enable = true;
        security.pam.services.login.unixAuth = false;
      });
    assert
      !(installable {
        disabledModules = [ ../modules/system/sudo.nix ];
        users.users.alice.extraGroups = [ "wheel" ];
        security.sudo-rs = {
          enable = true;
          extraRules = lib.mkForce [ ];
        };
      });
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
    assert !(installable { security.pam.services.login.unixAuth = false; });
    assert !(installable { security.pam.services.sudo.unixAuth = false; });
    assert !(installable { security.pam.services.sudo.enable = false; });
    assert !(installable { users.mutableUsers = false; });
    assert !(installable { services.userborn.enable = true; });
    assert !(installable { security.shadow.enable = false; });
    pkgs.emptyFile;
  installer-revision = import ./installer/revision.nix { inherit pkgs install; };
  installer-sizing = import ./installer/sizing.nix {
    inherit pkgs;
    host = minimal;
  };
  stark = import ./stark/package.nix { inherit pkgs stark; };
}
// lib.optionalAttrs (config.system.build ? umbrielCheck) {
  umbriel-config = config.system.build.umbrielCheck;
}
// lib.optionalAttrs (config.system.build ? noctaliaCheck) {
  noctalia-config = config.system.build.noctaliaCheck;
  noctalia-unknown = import ./apps/noctalia.nix { inherit config pkgs; };
}
// lib.optionalAttrs (builtins.pathExists tracker) {
  agent-tasks = import ./agents/tasks.nix { inherit pkgs tracker; };
}
// lib.optionalAttrs (home.home.activation ? starkZedSettings) {
  zed-settings = import ./apps/zed.nix { inherit pkgs home; };
}
// lib.optionalAttrs (home.programs ? noctalia.settings.theme.templates.user.brave.post_hook) {
  brave-theme = import ./apps/themes.nix {
    inherit
      config
      home
      pkgs
      lib
      ;
  };
}
// lib.optionalAttrs home.programs.atuin.enable {
  atuin-history = import ./apps/shell.nix { inherit pkgs home; };
}
