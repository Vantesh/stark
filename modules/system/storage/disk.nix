{
  config,
  lib,
  specialArgs,
  ...
}:
let
  label = config.stark.diskId;
  mountOptions = [
    "compress=zstd"
    "noatime"
    "nodiscard"
  ];
  layout = {
    nodev."/" = {
      fsType = "tmpfs";
      mountOptions = [
        "mode=755"
        "nosuid"
        "nodev"
      ];
    };

    disk.main = {
      device = "/dev/null";
      content = {
        type = "gpt";
        partitions = {
          ESP = {
            label = "${label}-ESP";
            size = "5G";
            type = "EF00";
            content = {
              type = "filesystem";
              format = "vfat";
              mountpoint = "/boot";
              mountOptions = [ "umask=0077" ];
            };
          };
          luks = {
            label = "${label}-luks";
            size = "100%";
            content = {
              type = "luks";
              name = "cryptroot";
              extraFormatArgs = [
                "--type"
                "luks2"
              ];
              # Pass discards through so trimming can reclaim free blocks.
              settings.allowDiscards = true;
              content = {
                type = "lvm_pv";
                vg = "pool";
              };
            };
          };
        };
      };
    };

    lvm_vg.pool = {
      type = "lvm_vg";
      lvs = {
        swap = {
          # Only fresh installs need a size. Rebuilds use the existing volume.
          content = {
            type = "swap";
            resumeDevice = true;
          };
        };
        root = {
          size = "100%";
          content = {
            type = "btrfs";
            subvolumes = {
              "@nix" = {
                mountpoint = "/nix";
                inherit mountOptions;
              };
              "@persist" = {
                mountpoint = "/persist";
                mountOptions = mountOptions ++ [ "x-gvfs-trash" ];
              };
              "@cache" = {
                mountpoint = "/var/cache";
                inherit mountOptions;
              };
              "@log" = {
                mountpoint = "/var/log";
                inherit mountOptions;
              };
              "@tmp" = {
                mountpoint = "/var/tmp";
                inherit mountOptions;
              };
              "@snapshots" = {
                mountpoint = "/.snapshots";
                inherit mountOptions;
              };
            };
          };
        };
      };
    };
  };
in
{
  options.stark.diskId = lib.mkOption {
    # Leave five of GPT's 36 characters for "-luks".
    type = lib.types.strMatching "[a-z0-9][a-z0-9-]{0,30}";
    description = "Permanent identifier for this disk's GPT partition labels.";
  };
  config.disko.devices = lib.recursiveUpdate layout (specialArgs.installDevices or { });
}
