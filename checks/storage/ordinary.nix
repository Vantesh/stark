{
  mkTestHost,
  lib,
  pkgs,
}:
let
  host = mkTestHost "ordinary" [
    ({ profiles, ... }: {
      imports = [ profiles.desktop ];
      users.users.alice.homeMode = "0750";
      services.openssh.enable = true;
      fileSystems = {
        "/" = {
          device = "/dev/vda2";
          fsType = "ext4";
        };
        "/boot" = {
          device = "/dev/vda1";
          fsType = "vfat";
        };
      };
    })
  ];
  inherit (host) config;
  home = config.home-manager.users.alice;
in
assert !(host.options ? disko);
assert !config.preservation.enable;
assert home.xdg.userDirs.download == "/home/alice/Downloads";
assert home.lib.stark.checkout == "/home/alice/Projects/stark";
assert home.home.sessionVariables.NH_OS_FLAKE == home.lib.stark.checkout;
assert builtins.elem "/home/alice/.config/git" home.persist.directories;
assert !(builtins.tryEval (import ../../installer/target.nix "/dev/vda" "/mnt" 8 host)).success;
assert config.fileSystems."/".device == "/dev/vda2";
assert
  !lib.any (path: config.fileSystems ? ${path}) [
    "/persist"
    "/home"
    "/var/cache"
    "/.snapshots"
  ];
assert !lib.any (mount: lib.hasPrefix "/home/" mount.where) config.systemd.mounts;
assert !(config.boot.initrd.systemd.services ? restore-identity);
assert !(config.systemd.services ? save-accounts || config.systemd.timers ? stark-snapshots);
assert !(config.environment.etc ? "stark/home-state.json");
assert config.services.openssh.hostKeys != [ ];
assert lib.all (key: lib.hasPrefix "/etc/ssh/" key.path) config.services.openssh.hostKeys;
builtins.seq config.system.build.toplevel.drvPath pkgs.emptyFile
