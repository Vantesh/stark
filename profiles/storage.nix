{ pins, ... }:
{
  perSystem =
    { pkgs, system, ... }:
    {
      packages.recovery = pkgs.buildEnv {
        name = "recovery";
        pathsToLink = [ "/bin" ];
        paths = [
          pkgs.python3
          pins.disko.packages.${system}.default
        ];
      };
    };

  flake.modules.nixos.storage =
    { config, lib, ... }:
    {
      imports = [
        pins.disko.nixosModules.disko
        ../modules/system/storage/disk.nix
        ../modules/system/storage/persistence.nix
        ../modules/system/storage/snapshots.nix
      ];

      boot.tmp = {
        useTmpfs = true;
        tmpfsSize = "4G";
      };
      boot.zswap.enable = lib.mkDefault true;
      systemd.sleep.settings.Sleep.AllowHibernation = lib.mkDefault false;

      services.btrfs.autoScrub = {
        enable = lib.mkDefault true;
        interval = lib.mkDefault "Sat *-*-08..14 12:00";
      };

      assertions = [
        {
          assertion = config.fileSystems ? "/boot";
          message = "storage: disko must provide the /boot file system.";
        }
        {
          assertion =
            config.boot.resumeDevice == "/dev/pool/swap"
            && config.swapDevices != [ ]
            && lib.all (
              swap: swap.device == config.boot.resumeDevice && !swap.randomEncryption.enable
            ) config.swapDevices;
          message = "Use only the encrypted pool's persistent resume volume for swap.";
        }
      ];
    };
}
