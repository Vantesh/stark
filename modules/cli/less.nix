{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/less";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    { config, ... }:
    let
      dir = "${config.xdg.stateHome}/less";
    in
    {
      home.sessionVariables.LESSHISTFILE = "${dir}/history";
      # less writes history only if its parent directory already exists.
      systemd.user.tmpfiles.rules = [ "d ${dir} 0700" ];
      programs.bash.initExtra = ''
        export LESS='-R --use-color -Dd+r$Du+b$'
      '';
    };
}
