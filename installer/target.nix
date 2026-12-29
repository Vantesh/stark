disk: rootMountPoint: ramGiB: host:
let
  inherit (host) lib;
  hibernate = host.config.systemd.sleep.settings.Sleep.AllowHibernation;
  swapGiB = if hibernate then ramGiB else lib.min 8 ramGiB;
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
  # Disko mounts with an unqualified vgchange -ay. Limit its scan to our PV.
  lvmConfig = host.pkgs.writeTextDir "lvm.conf" ''
    devices {
      use_devicesfile = 0
      global_filter = [ "a|^/dev/mapper/cryptroot$|", "r|.*|" ]
    }
  '';
  installation = host.extendModules {
    specialArgs.install = true;
    specialArgs.installDevices = {
      disk.main = {
        device = disk;
        preCreateHook = checkDisk;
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
        preMountHook = "export LVM_SYSTEM_DIR=${lvmConfig}";
        preCreateHook = checkMapper + ''
          groups=$(vgs --noheadings -o vg_name)
          if grep -Eq '^[[:space:]]*pool[[:space:]]*$' <<< "$groups"; then
            echo "Volume group pool already exists" >&2
            exit 1
          fi
        '';
        lvs = {
          swap.size = "${toString swapGiB}G";
          swap.content.preCreateHook = checkLV "swap";
          root.content.preCreateHook = checkLV "root";
        };
      };
    };
    modules = [
      {
        disko.rootMountPoint = rootMountPoint;
        boot.lanzaboote.enable = lib.mkForce false;
      }
    ];
  };
  inherit (installation) config;
  user = host._module.specialArgs.identity.login;
  inherit (config.system.build) toplevel destroyFormatMount;
  # Disko wipes before preCreateHook. Reserve stdin for the LUKS hook alone.
  guarded = host.pkgs.writeShellScript "stark-disko" ''
    set -eu
    unset IN_DISKO_TEST
    # Disko attempts swapoff on every zvol before wiping the selected disk.
    for zvol in /sys/block/zd[0-9]*; do
      test -e "$zvol" || continue
      echo "Disconnect ZFS volumes before installing." >&2
      exit 1
    done
    ${checkDisk}
    exec ${lib.getExe destroyFormatMount} "$@" 8<&0 </dev/null
  '';
  inherit (config.disko) devices;
  inherit (main.content) partitions;
  inherit (devices.disk) main;
  inherit (partitions) ESP;
  sizeGiB =
    size:
    let
      match = builtins.match "([1-9][0-9]*)G" size;
    in
    if match == null then
      throw "Expected a positive whole GiB size: ${size}"
    else
      builtins.fromJSON (builtins.head match);
  manifest = config.lib.stark.systemState;
in
assert
  host.options ? disko && host.config.preservation.enable
  || throw "The Stark installer requires modules/system/storage in the host imports.";
assert
  installation.options.disko.devices.files == [ (toString ../modules/system/storage/disk.nix) ]
  || throw "Only the Stark layout can own Disko devices";
assert
  lib.all (module: builtins.elem (toString module) installation.options.assertions.files) [
    ../modules/system/user.nix
    ../modules/system/sudo.nix
  ]
  || throw "Keep modules/system/user.nix and sudo.nix enabled to verify login and administrator access.";
assert main.device == disk && config.disko.rootMountPoint == rootMountPoint;
assert config.environment.etc."stark/system-state.json".text == builtins.toJSON manifest;
{
  inherit user manifest hibernate;
  desktop = host.config.programs.umbriel.enable;
  homeName = baseNameOf config.users.users.${user}.home;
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
    swap = swapGiB;
    minimum = esp + swap + 47; # Installation headroom for the target store and builds.
  };
  labels = lib.mapAttrs (_: p: p.label) partitions;
}
