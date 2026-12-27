{
  pkgs,
  identity,
  ...
}:
{
  imports = [
    ./hardware.nix
    ./monitors.nix
    ./power.nix
    ../../modules/system
    ../../modules/cli
    ../../modules/desktop
    ../../modules/system/warp.nix
    ../../modules/cli/opencode
    ../../modules/system/secrets.nix
  ];

  home-manager.users.${identity.login} = {
    imports = [ ../../modules/desktop/noctalia/avatar.nix ];
  };
  # Match the labels on the installed disk.
  stark.diskId = "jarvis";
  system.stateVersion = "27.05";
  time.timeZone = "Africa/Nairobi";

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

}
