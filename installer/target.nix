disk: rootMountPoint: ramGiB: host:
let
  inherit (host) lib;
  swapGiB =
    if host.config.systemd.sleep.settings.Sleep.AllowHibernation then ramGiB else lib.min 8 ramGiB;
  # Disko reopens devices by partition label, mapper name and LV name.
  checkDevice = path: types: label: ''
    chain=$(lsblk -Jsl -o TYPE,MAJ:MIN,DISK-SEQ,PARTLABEL ${lib.escapeShellArg path})
    ${lib.getExe host.pkgs.jq} -e --arg expected "$STARK_DISK" '
      .blockdevices |
      (map(.type) | join(" ")) == "${types}" and
      (.[-1] | "\(.["maj:min"]):\(.["disk-seq"])") == $expected
      ${lib.optionalString (label != null) "and .[-2].partlabel == ${builtins.toJSON label}"}
    ' <<< "$chain" >/dev/null || {
      echo ${lib.escapeShellArg "Unexpected drive ancestry for ${path}"} >&2
      exit 1
    }
  '';
  checkDisk = checkDevice disk "disk" null;
  checkPartition = p: checkDevice p.device "part disk" p.label;
  checkMapper = checkDevice "/dev/mapper/cryptroot" "crypt part disk" partitions.luks.label;
  checkLV = name: checkDevice "/dev/pool/${name}" "lvm crypt part disk" partitions.luks.label;
  installation = host.extendModules {
    specialArgs.install = true;
    modules = [
      {
        disko = {
          rootMountPoint = lib.mkForce rootMountPoint;
          devices = {
            disk.main = {
              device = lib.mkForce disk;
              preCreateHook = checkDisk + "exec >/dev/null";
              content.partitions.ESP.content.preCreateHook = checkPartition ESP;
              content.partitions.luks.content = {
                preCreateHook = checkPartition partitions.luks + ''
                  test ! -e /dev/mapper/cryptroot
                  exec <&8 8<&-
                '';
                content.preCreateHook = checkMapper;
              };
            };
            lvm_vg.pool = {
              preCreateHook = checkMapper + ''
                groups=$(vgs --noheadings -o vg_name)
                if grep -Eq '^[[:space:]]*pool[[:space:]]*$' <<< "$groups"; then
                  echo "Volume group pool already exists" >&2
                  exit 1
                fi
                exec >/dev/null
              '';
              lvs = {
                swap.size = "${toString swapGiB}G";
                swap.content.preCreateHook = checkLV "swap";
                root.content.preCreateHook = checkLV "root";
              };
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
  # Disko wipes before preCreateHook. Reserve stdin for the LUKS hook alone.
  guarded = host.pkgs.writeShellScript "stark-disko" ''
    set -eu
    unset IN_DISKO_TEST
    ${checkDisk}
    exec ${lib.getExe destroyFormatMount} "$@" 8<&0 </dev/null
  '';
  inherit (config.disko) devices;
  inherit (main.content) partitions;
  inherit (devices.disk) main;
  inherit (partitions) ESP;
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
  validPartition =
    name: p:
    p.name == name
    && builtins.stringLength p.label <= 36
    && builtins.match "[a-zA-Z0-9-]+" p.label != null
    && p.device == "/dev/disk/by-partlabel/${p.label}"
    && p.content.device == p.device;
  inherit (devices.lvm_vg) pool;
  inherit (pool) lvs;
  validLV =
    name: lv:
    lv.name == name
    && lv.content.device == "/dev/pool/${name}"
    && lv.extraArgs == [ ]
    && lv.content.extraArgs == [ ];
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
# Disko creates every configured device, including groups unrelated to disk.main.
assert
  builtins.attrNames devices.disk == [ "main" ]
  && builtins.attrNames devices.lvm_vg == [ "pool" ]
  && builtins.attrNames devices.nodev == [ "/" ]
  && devices.mdadm == { }
  && devices.zpool == { }
  && devices.bcachefs_filesystems == { }
  || throw "Expected only disk.main, lvm_vg.pool and the tmpfs root.";
assert
  main.destroy
  && main.device == disk
  && main.content.type == "gpt"
  && main.content.device == disk
  && config.disko.rootMountPoint == rootMountPoint
  || throw "Disko must partition only the confirmed drive.";
assert
  builtins.attrNames partitions == [
    "ESP"
    "luks"
  ]
  && lib.all lib.id (lib.mapAttrsToList validPartition partitions)
  && ESP.label != partitions.luks.label
  && ESP.end == "+${ESP.size}"
  && partitions.luks.end == "-0"
  && ESP.content.type == "filesystem"
  && ESP.content.format == "vfat"
  && ESP.content.mountpoint == "/boot"
  && ESP.content.mountOptions == layout.disk.main.content.partitions.ESP.content.mountOptions
  && ESP.content.extraArgs == [ ]
  || throw "Expected only the Stark ESP and encrypted partition.";
assert
  luks.type == "luks"
  && luks.name == "cryptroot"
  &&
    luks.extraFormatArgs == [
      "--type"
      "luks2"
    ]
  && luks.extraOpenArgs == [ ]
  && luks.content.type == "lvm_pv"
  && luks.content.device == "/dev/mapper/cryptroot"
  && luks.content.vg == "pool"
  && pool.name == "pool"
  &&
    builtins.attrNames lvs == [
      "root"
      "swap"
    ]
  && root.type == "btrfs"
  && lvs.root.size == layout.lvm_vg.pool.lvs.root.size
  && lvs.swap.content.type == "swap"
  && lib.all lib.id (lib.mapAttrsToList validLV lvs)
  || throw "Disko must format only the confirmed drive's encrypted pool.";
assert
  luks.askPassword
  && !(luks.settings ? keyFile)
  && !(luks.settings ? keyFileSize)
  && !(luks.settings ? keyFileOffset)
  && luks.additionalKeyFiles == [ ]
  || throw "The Stark installer requires an interactive LUKS passphrase without key files.";
assert !config.boot.lanzaboote.enable;
assert
  devices.nodev."/".fsType == "tmpfs"
  && devices.nodev."/".device == "tmpfs"
  && devices.nodev."/".mountpoint == "/"
  && devices.nodev."/".mountOptions == layout.nodev."/".mountOptions;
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
  target = main.device;
  system = toplevel.outPath;
  derivation = toplevel.drvPath;
  script = toString guarded;
  prepare = "${guarded.drvPath}^out";
  sizesGiB = rec {
    esp = sizeGiB ESP.size;
    swap = sizeGiB lvs.swap.size;
    minimum = esp + swap + 47; # Btrfs and disk overhead.
  };
  labels = lib.mapAttrs (_: p: p.label) partitions;
}
