{ host, pkgs }:
let
  sizesGiB = ram: machine: (import ../../installer/target.nix "/dev/vda" "/mnt" ram machine).sizesGiB;
  hibernating = host.extendModules {
    modules = [ { systemd.sleep.settings.Sleep.AllowHibernation = true; } ];
  };
in
assert
  sizesGiB 4 host == {
    esp = 5;
    swap = 4;
    minimum = 56;
  };
assert
  sizesGiB 32 host == {
    esp = 5;
    swap = 8;
    minimum = 60;
  };
assert
  sizesGiB 32 hibernating == {
    esp = 5;
    swap = 32;
    minimum = 84;
  };
pkgs.emptyFile
