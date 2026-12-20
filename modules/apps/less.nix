{
  flake.modules.homeManager.shell =
    { config, ... }:
    let
      dir = "${config.xdg.stateHome}/less";
    in
    {
      home.sessionVariables.LESSHISTFILE = "${dir}/history";
      # less writes history only if its parent directory already exists.
      systemd.user.tmpfiles.rules = [ "d ${dir} 0700" ];
      persist.directories = [ dir ];
      programs.bash.initExtra = ''
        export LESS='-R --use-color -Dd+r$Du+b$'
      '';
    };
}
