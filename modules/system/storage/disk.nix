{ config, ... }:
let
  inherit (config.networking) hostName;
  # Keep GPT names within 36 characters without losing distinctions after the prefix.
  hostHash = builtins.substring 0 16 (builtins.hashString "sha256" hostName);
  hostLabel = "${builtins.substring 0 12 hostName}-${hostHash}";
  mountOptions = import ./mounts.nix;
in
{
  # Fresh installs supply the target; /dev/null cannot stand in for a disk.
  disko.devices = {
    nodev."/" = {
      fsType = "tmpfs";
      mountOptions = [
        "size=2G"
        "mode=755"
      ];
    };

    disk.main = {
      type = "disk";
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
              "@home" = {
                mountpoint = "/home";
                inherit mountOptions;
              };
              "@nix" = {
                mountpoint = "/nix";
                inherit mountOptions;
              };
              # Seed from the installed tmpfs before mounting these at boot.
              "@persist" = { };
              "@tmp" = { };
              "@log" = { };
              "@cache" = { };
              "@snapshots" = { };
            };
          };
        };
      };
    };
  };
}
