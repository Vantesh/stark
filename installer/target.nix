disk: rootMountPoint: ramGiB: host:
let
  inherit (host) lib;
  swapGiB =
    if host.config.systemd.sleep.settings.Sleep.AllowHibernation then ramGiB else lib.min 8 ramGiB;
  installation = host.extendModules {
    specialArgs.install = true;
    modules = [
      {
        disko = {
          rootMountPoint = lib.mkForce rootMountPoint;
          devices = {
            disk.main = {
              device = lib.mkForce disk;
              # Disko creates nested devices in subshells. Only LUKS needs stdout for prompts.
              preCreateHook = "exec 9>&1 >/dev/null";
              content.partitions.luks.content = {
                preCreateHook = "exec >&9";
                content.preCreateHook = "exec >/dev/null";
              };
            };
            lvm_vg.pool = {
              preCreateHook = "exec >/dev/null";
              lvs.swap.size = "${toString swapGiB}G";
            };
          };
        };
        # Enrolled keys can only be restored after the new pool exists.
        boot.lanzaboote.enable = lib.mkForce false;
      }
    ];
  };
  inherit (installation) config;
  inherit (config.stark) user;
  inherit (config.system.build) toplevel destroyFormatMount;
  inherit (config.disko) devices;
  partitions = devices.disk.main.content.partitions;
  luks = partitions.luks.content;
  sizeGiB =
    size:
    let
      match = builtins.match "([1-9][0-9]*)G" size;
    in
    if match == null then
      throw "Expected a positive whole GiB size: ${size}"
    else
      builtins.fromJSON (builtins.head match);
  # The installer's label conflict check must cover the devices Disko will format.
  usesLabel = p: p.device == "/dev/disk/by-partlabel/${p.label}" && p.content.device == p.device;
  inherit (devices.lvm_vg.pool) lvs;
  root = lvs.root.content;
  volumes = root.subvolumes;
  # Compare the merged installation options with the layout before host overrides.
  layout = (import ../modules/system/storage/disk.nix { inherit config; }).disko.devices;
  expected = layout.lvm_vg.pool.lvs.root.content.subvolumes;
  manifest = config.lib.stark.systemState;
  validVolume =
    name: v:
    v.name == name
    && v.swap == { }
    && v.extraArgs == [ ]
    && v.mountpoint == expected.${name}.mountpoint
    && v.mountOptions == expected.${name}.mountOptions;
in
assert
  host.options ? disko && host.config.preservation.enable
  || throw "The Stark installer requires profiles.storage in the host imports.";
# Disko erases every disk in its input.
assert builtins.attrNames devices.disk == [ "main" ] || throw "Expected only disk.main";
assert devices.disk.main.content.device == disk && config.disko.rootMountPoint == rootMountPoint;
assert usesLabel partitions.ESP && usesLabel partitions.luks;
assert
  luks.name == "cryptroot"
  && luks.content.device == "/dev/mapper/cryptroot"
  && luks.content.vg == "pool"
  &&
    lib.mapAttrs (_: lv: lv.content.device) lvs == {
      root = "/dev/pool/root";
      swap = "/dev/pool/swap";
    }
  || throw "Disko must format only the confirmed drive's encrypted pool.";
assert
  luks.askPassword && !(luks.settings ? keyFile) && luks.additionalKeyFiles == [ ]
  || throw "The Stark installer requires an interactive LUKS passphrase without key files.";
assert !config.boot.lanzaboote.enable;
assert devices.nodev."/".fsType == "tmpfs" && devices.nodev."/".mountpoint == "/";
assert
  root.mountpoint == null
  && root.swap == { }
  && config.environment.etc."stark/system-state.json".text == builtins.toJSON manifest
  && builtins.attrNames volumes == builtins.attrNames expected
  && manifest.mounts == lib.mapAttrs' (name: v: lib.nameValuePair v.mountpoint name) expected
  && lib.all lib.id (lib.mapAttrsToList validVolume volumes)
  || throw "Expected only Stark's Btrfs subvolumes with their declared mounts.";
{
  inherit user manifest;
  checkout = lib.removePrefix "/persist${
    config.users.users.${user}.home
  }/" config.home-manager.users.${user}.lib.stark.checkout;
  substituters = config.nix.settings.extra-substituters or [ ];
  keys = config.nix.settings.extra-trusted-public-keys or [ ];
  target = devices.disk.main.device;
  system = toplevel.outPath;
  derivation = toplevel.drvPath;
  script = lib.getExe destroyFormatMount;
  prepare = "${destroyFormatMount.drvPath}^out";
  sizesGiB = rec {
    esp = sizeGiB partitions.ESP.size;
    swap = sizeGiB lvs.swap.size;
    minimum = esp + swap + 47; # Btrfs and disk overhead.
  };
  labels = lib.mapAttrs (_: p: p.label) partitions;
}
