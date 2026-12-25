{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/zoxide";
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
      television = config.programs.television.enable;
      inherit (config.programs.zoxide) package options;
      hook = pkgs.runCommand "zoxide.fish" { } ''
        ${lib.getExe package} init fish ${lib.escapeShellArgs options} > "$out"
      '';
    in
    lib.mkMerge [
      {

        programs.zoxide = {
          enable = true;
          enableFishIntegration = false;
          options = [
            "--cmd"
            "cd"
          ];
        };
        programs.fish.interactiveShellInit = "source ${hook}";
      }
      (lib.mkIf television {
        xdg.configFile."television/cable/zoxide.toml".source = ./zoxide.toml;
        # Override zi after Zoxide initializes.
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
