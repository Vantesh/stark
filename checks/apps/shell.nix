{ pkgs, home }:
pkgs.runCommand "atuin-history" { nativeBuildInputs = [ home.programs.atuin.package ]; } ''
  export HOME="$PWD" ATUIN_CONFIG_DIR="$PWD"
  export ATUIN_DAEMON__ENABLED=false ATUIN_AUTO_SYNC=false
  cp ${home.xdg.configFile."atuin/config.toml".source} config.toml
  export ATUIN_SESSION="$(atuin uuid)"
  atuin history start -- 'cd repo && nix build' > accepted
  test -s accepted
  atuin history start -- 'rbw get probe' > rejected
  atuin history start -- "fish -c 'rbw get probe'" >> rejected
  atuin history start -- 'curl -H "Authorization: Bearer fixture" https://example.org' >> rejected
  test ! -s rejected
  touch "$out"
''
