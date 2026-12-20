{
  flake.modules.homeManager.desktop = { config, ... }: {
    persist.directories = [ "${config.xdg.stateHome}/wireplumber" ];
  };

  flake.modules.nixos.desktop = { pkgs, ... }: {
    preservation.preserveAt."/persist".directories = [ { directory = "/var/lib/alsa"; } ];
    services = {
      pipewire = {
        enable = true;
        alsa.enable = true;
        pulse.enable = true;
      };
      speechd.package = pkgs.speechd.override {
        espeak = pkgs.espeak-ng.override { mbrolaSupport = false; };
      };
    };
  };
}
