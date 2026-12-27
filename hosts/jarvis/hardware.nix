{
  config,
  pins,
  pkgs,
  ...
}:
let
  nvidia = config.boot.kernelPackages.nvidiaPackages.legacy_580;
  drmPatch = pkgs.fetchurl {
    url = "https://raw.githubusercontent.com/CachyOS/kernel-patches/8042502219c5f3fd2a39165ce7db1d91397c1004/7.4/misc/nvidia-580xx/0003-Fix-build-on-Linux-7.4.patch";
    hash = "sha256-RL93tldbbkzYoXNuR32JcyLE0CxfqV/Jk33erymQVTI=";
  };
in
{
  imports = [
    pins.nixos-hardware.nixosModules.dell-precision-5530
    ./fingerprint.nix
  ];

  hardware = {
    # Remove once nixpkgs ships Linux 7.4 DRM support for Pascal.
    nvidia.package = nvidia // {
      mod = nvidia.mod.overrideAttrs (old: {
        patches = old.patches ++ [ drmPatch ];
      });
    };

    enableRedistributableFirmware = true;
    # DDC/CI brightness control.
    i2c.enable = true;
  };

  services.smartd = {
    enable = true;
    notifications.systembus-notify.enable = true;
  };
}
