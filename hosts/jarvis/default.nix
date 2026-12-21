{ profiles, pkgs, ... }:
{
  imports = [
    ./hardware.nix
    ./monitors.nix
    ./power.nix
    profiles.storage
    profiles.desktop
    profiles.personal
    profiles.secrets
    profiles.agents
  ];

  system.stateVersion = "27.05";
  time.timeZone = "Africa/Nairobi";
  virtualisation.docker.rootless.enable = true;

  nix = {
    daemonCPUSchedPolicy = "batch";
    settings = {
      max-jobs = 2;
      cores = 4;
    };
  };

  boot = {
    kernelPackages = pkgs.linuxPackages_latest;
    zswap.maxPoolPercent = 20;

    loader.timeout = 1;
    lanzaboote.enable = true;

    initrd.luks.devices.cryptroot.crypttabExtraOpts = [ "tpm2-device=auto" ];
  };

  systemd.services.nix-daemon.serviceConfig.CPUWeight = 50;

  services.cloudflare-warp.enable = true;
  programs.nix-ld.enable = true; # Prebuilt Python wheels can require the standard dynamic linker.
}
