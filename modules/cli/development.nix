{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/go";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.configHome}/npm";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/go";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    { config, ... }:
    {
      home = {
        sessionVariables = {
          GOPATH = "${config.xdg.dataHome}/go";
          GOMODCACHE = "${config.xdg.cacheHome}/go/mod";
          NPM_CONFIG_CACHE = "${config.xdg.cacheHome}/npm";
          NPM_CONFIG_USERCONFIG = "${config.xdg.configHome}/npm/npmrc";
        };
        sessionPath = [ "${config.home.sessionVariables.GOPATH}/bin" ];
      };
    };
}
