{ pins, pkgs }:
pkgs.runCommand "lez" { } ''
  tar -xzf ${pins.lez-x86_64} lez
  install -Dm755 lez "$out/bin/lez"
  mkdir -p "$out/share/fish/vendor_completions.d"
  "$out/bin/lez" --completions fish > "$out/share/fish/vendor_completions.d/lez.fish"
''
