{ pkgs, home }:
let
  inherit (home.home) activation;
  files = pkgs.runCommand "home-manager-files" { } ''
    mkdir "$out"
    echo managed > "$out/config"
  '';
  activate = pkgs.writeShellScript "activate" ''
    set -euo pipefail
    ${home.lib.bash.initHomeManagerLib}
    ${activation.versionedBackups.data}
    ${activation.checkLinkTargets.data}
    ${activation.linkGeneration.data}
  '';
in
pkgs.runCommand "backups" { nativeBuildInputs = [ pkgs.gettext ]; } ''
  export HOME="$PWD/home" newGenPath="$PWD"
  mkdir "$HOME"
  ln -s ${files} home-files
  echo original > "$HOME/config"
  echo older > "$HOME/config.backup.1"
  ${activate}
  ${activate}
  test "$(cat "$HOME/config")" = managed
  test "$(cat "$HOME/config.backup.1")" = older
  test "$(cat "$HOME/config.backup.2")" = original
  test ! -e "$HOME/config.backup.3"

  ln -sfn missing "$HOME/config"
  if ${activate} >log 2>&1; then
    echo "Activation replaced an unmanaged symlink" >&2
    exit 1
  fi
  grep -F "unmanaged symlink '$HOME/config'" log
  test "$(readlink "$HOME/config")" = missing
  touch "$out"
''
