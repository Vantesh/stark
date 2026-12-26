{ host, pkgs }:
let
  sizesGiB = ram: machine: (import ../../installer/target.nix "/dev/vda" "/mnt" ram machine).sizesGiB;
  withHibernation =
    enable:
    host.extendModules {
      modules = [ { systemd.sleep.settings.Sleep.AllowHibernation = pkgs.lib.mkForce enable; } ];
    };
  normal = withHibernation false;
  hibernating = withHibernation true;
  incomplete = host.extendModules {
    modules = [
      {
        environment.etc."stark/system-state.json".text = pkgs.lib.mkForce ''{"mounts":{"/nix":"@nix"}}'';
      }
    ];
  };
  rejected =
    devices:
    let
      machine = host.extendModules { modules = [ { disko.devices = devices; } ]; };
    in
    !(builtins.tryEval (sizesGiB 32 machine)).success;
in
assert !(builtins.tryEval (sizesGiB 32 incomplete)).success;
assert rejected {
  disk.data = {
    device = "/dev/vdb";
    type = "disk";
    content.type = "gpt";
  };
};
assert rejected { lvm_vg.pool.lvs.root.content.device = "/dev/vdb"; };
assert rejected { disk.main.preCreateHook = pkgs.lib.mkForce "true"; };
assert
  sizesGiB 4 normal == {
    esp = 5;
    swap = 4;
    minimum = 56;
  };
assert
  sizesGiB 32 normal == {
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
