{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/direnv/allow";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/direnv/deny";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      hook = pkgs.runCommand "direnv.fish" { } ''
        ${lib.getExe config.programs.direnv.package} hook fish > "$out"
      '';
    in
    {
      programs = {
        direnv = {
          enable = true;
          enableGitIntegration = true;
          enableFishIntegration = false;
          silent = true;
        };
        fish.interactiveShellInit = lib.mkAfter ''
          if not functions -q __direnv_export_eval
            source ${hook}
          end
        '';
        git.ignores = [ ".envrc.local" ];
      };
    };
}
