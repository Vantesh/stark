{ config, pkgs }:
pkgs.runCommand "noctalia-unknown" { } ''
  for section in shell stark_unknown; do
    printf '[%s]\nstark_typo = true\n' "$section" > invalid.toml
    if ${config.system.build.noctaliaCheck.validate} invalid.toml; then
      echo "Accepted $section.stark_typo" >&2
      exit 1
    fi
  done
  touch "$out"
''
