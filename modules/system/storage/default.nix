{
  pins,
  config,
  lib,
  ...
}:
{
  imports = [
    pins.preservation.nixosModules.default
    pins.disko.nixosModules.disko
    ./disk.nix
    ./persistence.nix
    ./snapshots.nix
  ];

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
}
