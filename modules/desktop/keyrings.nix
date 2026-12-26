{ identity, config, ... }: {
  services.oo7.enable = true;
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/keyrings";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/pki/nssdb";
      mode = "0700";
    }
  ];
}
