{
  flake.modules.homeManager.rbw =
    {
      config,
      lib,
      pkgs,
      osConfig,
      ...
    }:
    let
      pinentry = if osConfig.qt.enable then pkgs.pinentry-qt else pkgs.pinentry-curses;
    in
    {
      persist.directories = [
        "${config.xdg.configHome}/rbw"
        "${config.xdg.dataHome}/rbw"
      ];
      programs.rbw.enable = true;
      home = {
        packages = [ pinentry ];
        # Merge at activation: email and other runtime state stay out of the store.
        activation.configureRbw = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          run ${pkgs.python3}/bin/python3 -I ${./configure.py} ${lib.getExe pinentry}
        '';
        # Prefer a forwarded agent when one is available.
        sessionVariables.SSH_AUTH_SOCK = "\${SSH_AUTH_SOCK:-\${XDG_RUNTIME_DIR}/rbw/ssh-agent-socket}";
      };
      systemd.user.sessionVariables.SSH_AUTH_SOCK = config.home.sessionVariables.SSH_AUTH_SOCK;
    };

}
