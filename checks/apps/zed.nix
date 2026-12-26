{ pkgs, home }:
let
  activate = pkgs.writeShellScript "activate-zed" ''
    set -euo pipefail
    ${home.lib.bash.initHomeManagerLib}
    ${builtins.replaceStrings [ "${home.xdg.configHome}/zed/settings.json" ] [ "settings.json" ]
      home.home.activation.starkZedSettings.data
    }
  '';
in
pkgs.runCommand "zed-settings" { } ''
  echo '{ custom: true, }' > settings.json
  ${activate}
  ${pkgs.lib.getExe pkgs.jq} -e '.custom' settings.json
  ln settings.json original
  ${activate}
  test settings.json -ef original

  echo '{broken' > settings.json
  if ${activate}; then exit 1; fi
  grep -Fx '{broken' settings.json
  touch "$out"
''
