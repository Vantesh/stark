{
  pkgs ? (import ../.tack { }).nixpkgs.legacyPackages.x86_64-linux,
}:
pkgs.writeShellScriptBin "tack" ''
  if [[ ''${1-} == update && -z ''${GITHUB_TOKEN:-}''${GH_TOKEN:-} &&
        ''${TACK_NO_TOKEN:-} != 1 && ''${TACK_NIX_CONF_TOKENS:-} != 1 ]]; then
    if token=$(${pkgs.lib.getExe pkgs.gh} auth token --hostname github.com 2>/dev/null); then
      export GH_TOKEN="$token"
    fi
  fi
  exec ${pkgs.lib.getExe pkgs.tack} "$@"
''
