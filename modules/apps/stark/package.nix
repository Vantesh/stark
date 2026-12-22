{
  pkgs,
  checkout ? null,
}:
let
  tools = with pkgs; [
    coreutils
    dix
    git
    nh
    nix
    systemd
  ];
  cliSrc = pkgs.linkFarm "stark-cli" [
    {
      name = "__main__.py";
      path = pkgs.writeText "stark-main.py" ''
        from cli.stark import main
        main()
      '';
    }
    {
      name = "cli";
      path = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.fileFilter (f: f.hasExt "py") ./.;
      };
    }
  ];
  inherit (pkgs) lib;
in
pkgs.runCommand "stark" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
  makeWrapper ${pkgs.python3}/bin/python3 "$out/bin/stark" \
    ${lib.optionalString (checkout != null) "--set NH_OS_FLAKE ${lib.escapeShellArg checkout}"} \
    --add-flags "-I ${cliSrc}" \
    --prefix PATH : ${pkgs.lib.makeBinPath tools}
  install -Dm644 ${./stark.fish} "$out/share/fish/vendor_completions.d/stark.fish"
''
