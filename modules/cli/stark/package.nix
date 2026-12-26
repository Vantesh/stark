{
  pkgs,
  checkout ? null,
}:
let
  python = pkgs.python3.withPackages (ps: [
    ps.textual
    ps.rich
  ]);
  tools = with pkgs; [
    coreutils
    dix
    git
    nh
    nix
  ];
  inherit (pkgs) lib;
  source = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.fileFilter (f: f.hasExt "py") ./.;
  };
in
pkgs.runCommand "stark" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
  mkdir -p "$out/lib/stark"
  ln -s ${source} "$out/lib/stark/cli"
  printf 'from cli.stark import main\nmain()\n' > "$out/lib/stark/__main__.py"
  makeWrapper ${python}/bin/python3 "$out/bin/stark" \
    ${lib.optionalString (checkout != null) "--set NH_OS_FLAKE ${lib.escapeShellArg checkout}"} \
    --add-flags "-I $out/lib/stark" \
    --prefix PATH : ${lib.makeBinPath tools}
  install -Dm644 ${./stark.fish} "$out/share/fish/vendor_completions.d/stark.fish"
''
