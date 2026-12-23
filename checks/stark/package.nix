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
  TERM=xterm-256color ${pkgs.python3.withPackages (ps: [ ps.pexpect ])}/bin/python3 - <<'PY'
  import pexpect, signal

  cli = pexpect.spawn("${stark}/bin/stark", dimensions=(24, 80), timeout=10)
  cli.expect_exact("Quit")
  cli.setwinsize(12, 48)
  cli.kill(signal.SIGWINCH)
  cli.expect_exact("Resize to")
  cli.setwinsize(24, 80)
  cli.kill(signal.SIGWINCH)
  cli.expect_exact("Persistence")
  cli.send("q")
  cli.expect(pexpect.EOF)
  cli.close()
  assert cli.exitstatus == 0
  PY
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
