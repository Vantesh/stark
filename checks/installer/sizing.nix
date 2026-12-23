{ host, pkgs }:
let
  sizesGiB = ram: machine: (import ../../installer/target.nix "/dev/vda" "/mnt" ram machine).sizesGiB;
  hibernating = host.extendModules {
    modules = [ { systemd.sleep.settings.Sleep.AllowHibernation = true; } ];
  };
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
  otherVolume = {
    size = "1G";
    content = {
      type = "filesystem";
      format = "ext4";
      device = "/dev/vdb";
    };
  };
in
assert !(builtins.tryEval (sizesGiB 32 incomplete)).success;
assert rejected {
  disk.data = {
    device = "/dev/vdb";
    type = "disk";
    content.type = "gpt";
  };
};
assert rejected { disk.main.content.partitions.data = otherVolume; };
assert rejected {
  lvm_vg.data = {
    type = "lvm_vg";
    lvs.data = otherVolume;
  };
};
assert rejected { lvm_vg.pool.lvs.data = otherVolume; };
assert rejected { disk.main.content.device = "/dev/vdb"; };
assert rejected { disk.main.content.partitions.ESP.content.device = "/dev/vdb"; };
assert rejected { disk.main.content.partitions.luks.content.content.device = "/dev/vdb"; };
assert rejected { lvm_vg.pool.lvs.root.content.device = "/dev/vdb"; };
assert rejected { lvm_vg.pool.lvs.root.content.extraArgs = [ "/dev/vdb" ]; };
# Disko creates volumes by name even when their content devices are overridden.
assert rejected {
  lvm_vg.pool = {
    name = "other";
    lvs.root.content.device = "/dev/pool/root";
    lvs.swap.content.device = "/dev/pool/swap";
  };
};
assert rejected {
  lvm_vg.pool.lvs.root = {
    name = "other";
    content.device = "/dev/pool/root";
  };
};
assert rejected { lvm_vg.pool.lvs.root.content.subvolumes."@nix".name = "@other"; };
assert rejected { lvm_vg.pool.lvs.root.content.mountpoint = "/persist"; };
assert rejected { lvm_vg.pool.lvs.root.content.subvolumes."@nix".mountOptions = [ "ro" ]; };
assert rejected {
  disk.main.content.partitions.ESP.label = pkgs.lib.mkForce "1234567890123456789012345678901234567";
};
assert rejected { disk.main.content.partitions.ESP.end = "+1G"; };
assert rejected { disk.main.content.partitions.luks.end = "+1G"; };
assert rejected { lvm_vg.pool.lvs.root.size = pkgs.lib.mkForce "1G"; };
assert rejected { disk.main.content.partitions.luks.content.passwordFile = "/key"; };
assert rejected { disk.main.content.partitions.luks.content.settings.keyFileSize = 1; };
assert rejected { disk.main.content.partitions.luks.content.settings.keyFileOffset = 1; };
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
