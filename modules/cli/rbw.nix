{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/rbw";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/rbw";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      config,
      pkgs,
      osConfig,
      ...
    }:
    {
      programs.rbw.enable = true;
      home = {
        packages = [ (if osConfig.qt.enable then pkgs.pinentry-qt else pkgs.pinentry-curses) ];
        # Prefer a forwarded agent when one is available.
        sessionVariables.SSH_AUTH_SOCK = "\${SSH_AUTH_SOCK:-\${XDG_RUNTIME_DIR}/rbw/ssh-agent-socket}";
      };
      systemd.user.sessionVariables.SSH_AUTH_SOCK = config.home.sessionVariables.SSH_AUTH_SOCK;
    };
}
