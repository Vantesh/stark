{
  flake.modules.homeManager.rbw =
    {
      config,
      pkgs,
      osConfig,
      ...
    }:
    {
      persist.directories = [
        "${config.xdg.configHome}/rbw"
        "${config.xdg.dataHome}/rbw"
      ];
      programs.rbw.enable = true;
      home = {
        packages = [ (if osConfig.qt.enable then pkgs.pinentry-qt else pkgs.pinentry-curses) ];
        # Prefer a forwarded agent when one is available.
        sessionVariables.SSH_AUTH_SOCK = "\${SSH_AUTH_SOCK:-\${XDG_RUNTIME_DIR}/rbw/ssh-agent-socket}";
      };
      systemd.user.sessionVariables.SSH_AUTH_SOCK = config.home.sessionVariables.SSH_AUTH_SOCK;
    };

}
