{
  programs.nh.enable = true;
  systemd.services.nix-gc.serviceConfig = {
    Nice = 15;
    IOSchedulingClass = "idle";
  };
  nix = {
    gc = {
      automatic = true;
      dates = "Sun 22:00";
      randomizedDelaySec = "1h";
    };
    optimise = {
      automatic = true;
      dates = "Sat 22:00";
    };

    settings = {
      use-xdg-base-directories = true;
      experimental-features = [
        "nix-command"
        "flakes"
      ];

      min-free = 5 * 1024 * 1024 * 1024;
      max-free = 15 * 1024 * 1024 * 1024;
    };

    channel.enable = false;
  };

  nixpkgs.config.allowUnfree = true;
}
