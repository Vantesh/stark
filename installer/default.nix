{
  writeShellApplication,
  gitMinimal,
  python3,
  mkpasswd,
  revision,
}:
writeShellApplication {
  name = "stark-install";
  runtimeInputs = [
    gitMinimal
    (python3.withPackages (ps: [
      ps.textual
      ps.rich
    ]))
    mkpasswd
  ];
  text = ''
    if [[ ''${1-} == --local ]]; then
      cd -- "''${2:?Specify the path to a Stark checkout}"
      shift 2
      exec python3 -m installer "$@"
    fi
    revision="${revision}"
    if [[ -z "$revision" ]]; then
      echo 'For a working tree, run nix run . -- --local .' >&2
      exit 1
    fi
    for arg in "$@"; do
      if [[ $arg == --generate || $arg == --generate=* ]]; then
        echo 'Generate hosts in a checkout: nix run . -- --local . --generate NAME' >&2
        exit 1
      fi
    done
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    git -c advice.detachedHead=false clone --revision="$revision" https://github.com/Vantesh/stark.git "$work/stark"
    cd "$work/stark"
    git switch -c main
    python3 -m installer "$@"
  '';
}
