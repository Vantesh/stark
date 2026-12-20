{
  flake.modules.homeManager.shell =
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
      xdg.configFile."starship.toml".source = ./starship.toml;
      programs.fish.interactiveShellInit = lib.mkAfter ''
        function prompt_newline --on-event fish_postexec
            printf "\n"
        end

        function starship_transient_prompt_func
            starship module character $argv
        end
        source ${prompt}
        enable_transience
      '';
    };
}
