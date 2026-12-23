{ pkgs, stark }:
let
  installed = import ../../modules/apps/stark/package.nix {
    inherit pkgs;
    checkout = pkgs.writeTextDir ".tack/pins.toml" "[inputs.core.installed]";
  };
in
pkgs.runCommand "stark-cli" { } ''
  export HOME=$TMPDIR
  ${pkgs.gitMinimal}/bin/git init -q checkout
  export NH_OS_FLAKE=checkout
  PATH= ${stark}/bin/stark keep --help | grep -F -- '--resume'
  PATH= ${stark}/bin/stark inspect home --help | grep -F 'clears,persistent'
  if PATH= ${stark}/bin/stark inspect 2>error; then exit 1; fi
  grep -F 'profiles.storage' error
  if PATH= ${stark}/bin/stark update 2>error; then exit 1; fi
  grep -F 'checkout/.tack/pins.toml' error

  mkdir checkout/.tack
  echo '[inputs.core.nixpkgs]' > checkout/.tack/pins.toml
  env -u NH_OS_FLAKE ${installed}/bin/stark list pins | grep -Fx installed
  ${installed}/bin/stark list pins | grep -Fx installed
  PATH=${stark}/bin ${pkgs.fish}/bin/fish --no-config -c '
    source ${stark}/share/fish/vendor_completions.d/stark.fish
    complete -C "stark update nixp"
  ' | grep -Fx nixpkgs
  touch "$out"
''
