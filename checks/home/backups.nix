{ pkgs, home }:
let
  activation = (home.lib.dag.topoSort home.home.activation).result;
  linkSteps = [
    "versionedBackups"
    "checkLinkTargets"
    "linkGeneration"
  ];
  steps = builtins.filter (step: builtins.elem step.name linkSteps) activation;
  files = pkgs.runCommand "home-manager-files" { } ''
    mkdir "$out"
    echo managed > "$out/config"
  '';
  activate = pkgs.writeShellScript "activate" ''
    set -euo pipefail
    ${home.lib.bash.initHomeManagerLib}
    ${pkgs.lib.concatMapStringsSep "\n" (step: step.data) steps}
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
