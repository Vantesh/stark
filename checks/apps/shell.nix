{
  mkTestHost,
  disableApps,
  lib,
  pkgs,
}:
let
  host = mkTestHost "shell" [ ({ profiles, ... }: { imports = [ profiles.shell ]; }) ];
  home = host.config.home-manager.users.alice;
  bare = host.extendModules { modules = [ disableApps ]; };
  config = home.xdg.configFile;
  setup = user: ''
    export HOME="$PWD" XDG_RUNTIME_DIR="$PWD" TERM=xterm-256color
    localize() { sed "s|/home/alice|$HOME|g" "$1"; }
    localize ${user.home.sessionVariablesPackage}/etc/profile.d/hm-session-vars.sh > session
    localize ${user.home.file.".bashrc".source} > .bashrc
  '';
  setupAtuin = ''
    ${setup home}
    source session
    mkdir -p "$XDG_CONFIG_HOME/atuin"
    localize ${config."atuin/config.toml".source} > "$XDG_CONFIG_HOME/atuin/config.toml"
  '';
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

  rbw-agent =
    assert lib.all (dir: builtins.elem "${dir}/rbw" home.persist.directories) [
      home.xdg.configHome
      home.xdg.dataHome
    ];
    pkgs.runCommand "rbw-agent" { } ''
      ${setup home}
      (SSH_AUTH_SOCK=/forwarded; source session; test "$SSH_AUTH_SOCK" = /forwarded)
      source session
      test "$SSH_AUTH_SOCK" = "$XDG_RUNTIME_DIR/rbw/ssh-agent-socket"
      touch "$out"
    '';

  atuin-state =
    assert builtins.elem "/home/alice/.local/share/atuin" home.persist.directories;
    pkgs.runCommand "atuin-state" { nativeBuildInputs = [ home.programs.atuin.package ]; } ''
      ${setupAtuin}
      export ATUIN_DAEMON__ENABLED=false ATUIN_AUTO_SYNC=false
      export ATUIN_SESSION="$(atuin uuid)"
      test "$(atuin config get enter_accept --resolved)" = true
      test "$(atuin config get key_path --resolved)" = "$HOME/.local/share/atuin/key"
      test "$(atuin config get logs.dir --resolved)" = "$HOME/.local/state/atuin"
      atuin history start -- 'cd repo && nix build' > accepted
      test -s accepted
      test "$(stat -c %a .local/share/atuin/history.db)" = 600
      atuin history start -- 'rbw get probe' > rejected
      atuin history start -- "fish -c 'rbw get probe'" >> rejected
      test ! -s rejected
      atuin config get security.sensitive_files --resolved | tr '[], ' '\n' > protected
      for pattern in 'auth.json' 'npm/npmrc' 'rbw/*.json' 'atuin/meta.db*' '$ATUIN_HOME/*'; do
        grep -Fx "$pattern" protected
      done
      touch "$out"
    '';

  atuin-television =
    pkgs.runCommand "atuin-television"
      {
        nativeBuildInputs = [
          pkgs.fish
          home.programs.atuin.package
        ];
      }
      ''
        ${setupAtuin}
        ${pkgs.bashInteractive}/bin/bash -ic 'bind -X; bind -s; bind -p' > bash-keys
        grep -Fx '"\e[A": history-search-backward' bash-keys
        grep -Fx '"\e[B": history-search-forward' bash-keys
        grep -F '"\C-t" "tv_smart_autocomplete"' bash-keys
        # Ctrl-R expands to a Readline macro. Its first sequence must invoke search.
        awk -F'"' '
          $2 == "\\C-r" { macro = $4 }
          $4 == "__atuin_widget_run 0" { search = $2 }
          END { exit !(search && index(macro, search) == 1) }
        ' bash-keys || { echo "Ctrl-R does not invoke Atuin search"; cat bash-keys; exit 1; }

        fish --no-config -ic '
          set fish_complete_path $XDG_CONFIG_HOME/fish/completions $XDG_DATA_HOME/fish/generated_completions
          source ${config."fish/config.fish".source}
          bind up
          bind down
          bind ctrl-r
          bind ctrl-t
        ' > fish-keys
        grep -Fx 'bind --preset up up-or-search' fish-keys
        grep -Fx 'bind --preset down down-or-search' fish-keys
        grep -Fx 'bind ctrl-r _atuin_search' fish-keys
        grep -Fx 'bind ctrl-t tv_smart_autocomplete' fish-keys
        touch "$out"
      '';
}
