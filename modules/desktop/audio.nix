{
  identity,
  config,
  pkgs,
  ...
}:
{
  services.speechd.package = pkgs.speechd.override {
    espeak = pkgs.espeak-ng.override { mbrolaSupport = false; };
  };

  preservation.preserveAt."/persist".directories = [ { directory = "/var/lib/alsa"; } ];
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/wireplumber";
      mode = "0700";
    }
  ];
}
