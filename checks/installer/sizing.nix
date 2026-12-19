{ host, pkgs }:
let
  sizesGiB = machine: (import ../../installer/target.nix "/dev/vda" "/mnt" 32 machine).sizesGiB;
  hibernating = host.extendModules {
    modules = [ { systemd.sleep.settings.Sleep.AllowHibernation = true; } ];
  };
in
assert
  sizesGiB host == {
    esp = 5;
    swap = 8;
    minimum = 60;
  };
assert
  sizesGiB hibernating == {
    esp = 5;
    swap = 32;
    minimum = 84;
  };
pkgs.emptyFile
