{
  config,
  lib,
  specialArgs,
  ...
}:
let
  inherit (config.networking) hostName;
  # Reserve five of GPT's 36 characters for "-luks".
  hostLabel =
    if builtins.stringLength hostName <= 31 then
      hostName
    else
      builtins.substring 0 31 (builtins.hashString "sha256" hostName);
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
            label = "${hostLabel}-ESP";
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
            label = "${hostLabel}-luks";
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
  disko.devices = lib.recursiveUpdate layout (specialArgs.installDevices or { });
}
