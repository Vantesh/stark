{ pkgs }:
let
  tools = with pkgs; [
    git
    nix
    nh
    dix
    systemd
  ];
in
pkgs.runCommand "stark" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
  makeWrapper ${pkgs.python3}/bin/python3 "$out/bin/stark" \
    --add-flags "-I ${./stark.py}" \
    --prefix PATH : ${pkgs.lib.makeBinPath tools}
  install -Dm644 ${./stark.fish} "$out/share/fish/vendor_completions.d/stark.fish"
''
