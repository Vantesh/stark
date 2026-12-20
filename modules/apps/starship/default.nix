{
  flake.modules.homeManager = {
    shell =
      { lib, pkgs, ... }:
      let
        # Avoid starting Starship twice for every interactive shell.
        prompt = pkgs.runCommand "starship.fish" { } ''
          export HOME=$TMPDIR
          ${lib.getExe pkgs.starship} init fish --print-full-init > "$out"
        '';
      in
      {
        home.packages = [ pkgs.starship ];
        programs.fish.interactiveShellInit = lib.mkAfter ''
          function starship_transient_prompt_func
              starship module character
          end
          source ${prompt}
          enable_transience
        '';
      };

    desktop.xdg.configFile."starship.toml".source = ./starship.toml;
  };
}
