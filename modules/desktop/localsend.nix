{ identity, config, ... }: {
  programs.localsend = {
    enable = true;
    openFirewall = true;
  };
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/org.localsend.localsend_app";
      mode = "0700";
    }
  ];
}
