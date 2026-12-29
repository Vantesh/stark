{ config, pins, ... }:
{
  imports = [
    pins.nixos-hardware.nixosModules.dell-precision-5530
    ./fingerprint.nix
  ];

  hardware = {
    nvidia.package = config.boot.kernelPackages.nvidiaPackages.legacy_580;
    enableRedistributableFirmware = true;
    # DDC/CI brightness control.
    i2c.enable = true;
  };

  services.smartd = {
    enable = true;
    notifications.systembus-notify.enable = true;
  };
}
