{
  flake.modules = {
    homeManager.desktop = { config, ... }: {
      persist.directories = [ "${config.xdg.stateHome}/wireplumber" ];
    };

    nixos.desktopPolicy = {
      preservation.preserveAt."/persist".directories = [ { directory = "/var/lib/alsa"; } ];
    };

    nixos.desktop = { pkgs, ... }: {
      services.speechd.package = pkgs.speechd.override {
        espeak = pkgs.espeak-ng.override { mbrolaSupport = false; };
      };
    };
  };
}
