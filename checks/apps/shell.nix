{
  mkHost,
  lib,
  pkgs,
}:
let
  host = mkHost "shell" [
    ({ profiles, ... }: {
      imports = [ profiles.shell ];
      stark.user = "alice";
      system.stateVersion = lib.trivial.release;
    })
  ];
  home = host.config.home-manager.users.alice;
  bare = host.extendModules {
    modules = [ ({ options, ... }: { apps = lib.mapAttrs (_: _: false) options.apps; }) ];
  };
  config = home.xdg.configFile;
  setup = user: ''
    export HOME="$PWD" XDG_RUNTIME_DIR="$PWD" TERM=xterm-256color
    localize() { sed "s|/home/alice|$HOME|g" "$1"; }
    localize ${user.home.sessionVariablesPackage}/etc/profile.d/hm-session-vars.sh > session
    localize ${user.home.file.".bashrc".source} > .bashrc
  '';
  inherit (host.config) apps;
in
{
  shell = pkgs.runCommand "shell-history" { } ''
    ${setup bare.config.home-manager.users.alice}
    source session
    test "$LESSHISTFILE" = "$HOME/.local/state/less/history"
    ${pkgs.bashInteractive}/bin/bash -ic 'history -s shell-probe; history -w'
    grep -Fx shell-probe .local/state/bash/history
    touch "$out"
  '';
}
// lib.optionalAttrs (apps ? rbw) {
  rbw-agent = pkgs.runCommand "rbw-agent" { } ''
    ${setup home}
    (SSH_AUTH_SOCK=/forwarded; source session; test "$SSH_AUTH_SOCK" = /forwarded)
    source session
    test "$SSH_AUTH_SOCK" = "$XDG_RUNTIME_DIR/rbw/ssh-agent-socket"
    touch "$out"
  '';
}
// lib.optionalAttrs (apps ? atuin && apps ? television) {
  atuin-television =
    pkgs.runCommand "atuin-television"
      {
        nativeBuildInputs = [
          pkgs.fish
          home.programs.atuin.package
        ];
      }
      ''
        ${setup home}
        source session
        mkdir -p "$ATUIN_CONFIG_DIR"
        localize ${config."atuin/config.toml".source} > "$ATUIN_CONFIG_DIR/config.toml"
        ${pkgs.bashInteractive}/bin/bash -ic 'bind -X; bind -s' > bash-keys
        grep -F '"\C-t" "tv_smart_autocomplete"' bash-keys
        # Ctrl-R expands to a Readline macro. Its first sequence must invoke search.
        awk -F'"' '
          $2 == "\\C-r" { macro = $4 }
          $4 == "__atuin_widget_run 0" { search = $2 }
          END { exit !(search && index(macro, search) == 1) }
        ' bash-keys || { echo "Ctrl-R does not invoke Atuin search"; cat bash-keys; exit 1; }

        fish --no-config -ic '
          set fish_complete_path $HOME/.config/fish/completions $HOME/.local/share/fish/generated_completions
          source ${config."fish/config.fish".source}
          bind ctrl-r
          bind ctrl-t
        ' > fish-keys
        grep -Fx 'bind ctrl-r _atuin_search' fish-keys
        grep -Fx 'bind ctrl-t tv_smart_autocomplete' fish-keys
        touch "$out"
      '';
}
