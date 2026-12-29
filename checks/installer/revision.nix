{ pkgs, install }:
let
  launcher = revision: "${install.override { inherit revision; }}/bin/stark-install";
  pinned = launcher "refs/tags/pinned";
in
pkgs.runCommand "installer-revision" { nativeBuildInputs = [ pkgs.gitMinimal ]; } ''
  export HOME=$TMPDIR GIT_ALLOW_PROTOCOL=file PYTHONDONTWRITEBYTECODE=1
  git init -qb main origin
  git -C origin config user.name Test
  git -C origin config user.email test@example.org
  git config --global url."file://$PWD/origin".insteadOf https://github.com/Vantesh/stark.git
  cat > origin/installer.py <<'PY'
  import subprocess, sys
  assert sys.argv[1:] == ["--help"]
  subprocess.run(["git", "rev-parse", "HEAD"], check=True)
  subprocess.run(["git", "status", "-sb"], check=True)
  sys.exit(42)
  PY
  git -C origin add installer.py
  git -C origin commit -qm pinned
  git -C origin tag pinned
  git -C origin commit --allow-empty -qm newer

  mkdir work
  export TMPDIR=$PWD/work
  status=0
  ${pinned} --help > actual || status=$?
  test "$status" = 42
  git -C origin rev-parse pinned > expected
  echo '## main' >> expected
  diff -u expected actual
  test -z "$(ls -A work)"

  if ${pinned} --plain --generate=atlas 2>error; then exit 1; fi
  grep -F 'Generate hosts in a checkout' error
  if ${launcher ""} --help 2>error; then exit 1; fi
  grep -F 'For a working tree' error
  touch "$out"
''
