{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/gh";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} = { pkgs, ... }: {
    home.packages = [ pkgs.gh ];
  };
}
