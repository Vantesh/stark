{
  config,
  profiles,
  lib,
  pkgs,
  ...
}:
{
  imports = [
    profiles.desktop
    profiles.personal
    profiles.agents
    ./hardware.nix
    ./monitors.nix
    ./power.nix
  ];

  system.stateVersion = "27.05";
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

  services = {
    cloudflare-warp.enable = true;
    # Both displays are wired to Intel. Resolve the PCI path because wlroots splits on colons.
    greetd.settings.default_session.command =
      let
        greeter = config.services.displayManager.noctalia-greeter;
      in
      lib.mkIf greeter.enable (
        toString (
          pkgs.writeShellScript "jarvis-greeter" ''
            gpu=/dev/dri/by-path/pci-0000:00:02.0-card
            if [[ -c $gpu ]]; then
              export WLR_DRM_DEVICES="$(${pkgs.coreutils}/bin/readlink -f "$gpu")"
            fi
            exec ${lib.getExe' greeter.package "noctalia-greeter-session"} ${lib.escapeShellArgs greeter.extraArgs}
          ''
        )
      );

    smartd = {
      enable = true;
      notifications.systembus-notify.enable = true;
    };
  };

  programs.nix-ld.enable = true; # Prebuilt Python wheels can require the standard dynamic linker.
}
