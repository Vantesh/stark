{
  flake.modules.homeManager.shell =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      television = config.programs.television.enable;
    in
    lib.mkMerge [
      {
        persist.directories = [ "${config.xdg.dataHome}/zoxide" ];
        # Zoxide's interactive picker uses fzf unless Television overrides it.
        home.packages = lib.optional (!television) pkgs.fzf;

        programs.zoxide = {
          enable = true;
          options = [
            "--cmd"
            "cd"
          ];
        };
      }
      (lib.mkIf television {
        xdg.configFile."television/cable/zoxide.toml".source = ./zoxide.toml;
        # Override zi after Home Manager initializes Zoxide.
        programs.fish.interactiveShellInit = lib.mkAfter ''
          function __zoxide_zi --description "Jump to a directory using Television"
              set -l query (string join " " -- $argv)
              set -l result (command tv zoxide --input "$query" --keybindings 'enter = "confirm_selection"')
              or return $status
              test (count $result) -eq 1; and test -n "$result"
              or return 1
              __zoxide_cd -- "$result"
          end
        '';
        programs.bash.initExtra = lib.mkOrder 2100 ''
          __zoxide_zi() {
            local result
            result=$(command tv zoxide --input "$*" --keybindings 'enter = "confirm_selection"') || return "$?"
            [[ -n "$result" && "$result" != *$'\n'* ]] || return 1
            __zoxide_cd "$result"
          }
        '';
      })
    ];
}
