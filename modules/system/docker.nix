{
  flake.modules.nixos.system = { config, lib, ... }: {
    config = lib.mkIf config.virtualisation.docker.rootless.enable {
      home-manager.users.${config.stark.user} = { config, ... }: {
        persist.directories = [
          "${config.xdg.configHome}/docker"
          "${config.xdg.dataHome}/docker"
        ];
        home.sessionVariables.DOCKER_CONFIG = "${config.xdg.configHome}/docker";
      };
      virtualisation.docker.rootless = {
        setSocketVariable = true;
        daemon.settings.hosts = [ "fd://" ];
      };

      systemd.user = {
        services.docker = {
          wantedBy = lib.mkForce [ ];
          requires = [ "docker.socket" ];
          after = [ "docker.socket" ];
        };
        sockets.docker = {
          wantedBy = [ "sockets.target" ];
          unitConfig.ConditionUser = "!root";
          socketConfig = {
            ListenStream = "%t/docker.sock";
            SocketMode = "0600";
          };
        };
      };
    };
  };
}
