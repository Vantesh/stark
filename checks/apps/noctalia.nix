{ config, pkgs }:
let
  inherit (config.system.build.noctaliaCheck) validate;
in
pkgs.runCommand "noctalia-unknown" { } ''
  printf '[shell]\npolkit_agent = true\n' > valid.toml
  ${validate} valid.toml
  reject() {
    printf '[%s]\n%s = true\n' "$1" "$2" > invalid.toml
    if ${validate} invalid.toml > diagnostic 2>&1; then
      echo "Accepted $1.$2" >&2
      exit 1
    fi
    grep -F "$3" diagnostic
  }
  reject shell stark_typo 'shell.stark_typo: unknown setting'
  reject stark_unknown polkit_agent 'stark_unknown: unknown section'
  touch "$out"
''
