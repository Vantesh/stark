{
  config,
  inputs,
  pins,
  mkHost,
  lib,
  ...
}:
{
  perSystem =
    { pkgs, self', ... }:
    let
      root = ../.;
      # Keep unrelated edits out of the lint and test cache keys.
      source = fileset: lib.fileset.toSource { inherit root fileset; };
      files = ext: lib.fileset.fileFilter (file: file.hasExt ext) root;
      nixSource = source (lib.fileset.difference (files "nix") ../.tack/default.nix);
      workflows = source (
        lib.fileset.unions [
          ../.github/workflows
          ../.github/actionlint.yaml
        ]
      );
      pythonSource = source (
        lib.fileset.unions [
          (files "py")
          ../installer/host.json
          ../installer/state.json
          ../pyproject.toml
        ]
      );
      pythonTools = [
        (pkgs.python3.withPackages (ps: [ ps.pytest ]))
        pkgs.ruff
        pkgs.pyrefly
      ];
      nixLinters = [
        pkgs.nixfmt
        pkgs.statix
        pkgs.deadnix
      ];
    in
    {
      devShells.default = pkgs.mkShell {
        # Type-check the kitten against the packaged terminal's Python interface.
        PYTHONPATH = "${pkgs.kitty.src}";
        packages =
          pythonTools
          ++ nixLinters
          ++ [
            pkgs.actionlint
            pkgs.gitleaks
            pkgs.lychee
            pkgs.tack
          ];
      };
      formatter = pkgs.nixfmt-tree.override {
        runtimeInputs = [ pkgs.ruff ];
        settings.formatter = {
          nixfmt.excludes = [ ".tack/default.nix" ];
          ruff = {
            command = "ruff";
            options = [ "format" ];
            includes = [ "*.py" ];
          };
        };
      };

      checks =
        import ../checks {
          inherit (config.flake.modules) homeManager;
          inherit
            inputs
            pins
            mkHost
            lib
            pkgs
            ;
          inherit (self'.packages) stark;
        }
        // {
          inherit (self'.packages) install;
          installer-revision =
            let
              launcher = revision: "${self'.packages.install.override { inherit revision; }}/bin/stark-install";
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

              if ${pinned} --generate=atlas 2>error; then exit 1; fi
              grep -F 'Generate hosts in a checkout' error
              if ${launcher ""} --help 2>error; then exit 1; fi
              grep -F 'For a working tree' error
              touch "$out"
            '';

          # TODO: Once pinned Nixpkgs ships Arbitre (NixOS/nixpkgs#604031), replace
          # Actionlint here and in the dev shell. Check workflows and Dependabot
          # offline with ShellCheck and remove the ubuntu-26.04 label workaround.
          actionlint = pkgs.runCommand "actionlint" { } ''
            cd ${workflows}
            ${lib.getExe pkgs.actionlint} -config-file .github/actionlint.yaml .github/workflows/*.y*ml
            touch "$out"
          '';
          links = pkgs.runCommand "markdown-links" { nativeBuildInputs = [ pkgs.cacert ]; } ''
            set -o pipefail
            cd ${root}
            find . -name '*.md' -type f |
              ${lib.getExe pkgs.lychee} --offline --include-fragments=anchor-only --no-progress --files-from -
            touch "$out"
          '';
          gitleaks = pkgs.runCommand "gitleaks" { } ''
            ${lib.getExe pkgs.gitleaks} dir --redact --no-banner ${root}
            touch "$out"
          '';
          nix-lint = pkgs.runCommand "nix-lint" { nativeBuildInputs = nixLinters; } ''
            cd ${nixSource}
            find . -name '*.nix' -print0 | xargs -0 nixfmt --check
            statix check .
            deadnix --fail --hidden .
            touch "$out"
          '';
          python =
            pkgs.runCommand "python-check"
              {
                nativeBuildInputs = pythonTools ++ [
                  pkgs.bash
                  pkgs.gitMinimal
                  pkgs.nix.out
                ];
              }
              ''
                export HOME=$TMPDIR/home
                mkdir -p "$HOME"
                cd ${pythonSource}
                ruff check --no-cache .
                ruff format --check --no-cache .
                # TODO: Once Nixpkgs ships Pyrefly >= 1.5.2, set strict, the checks/** default
                # override and invalid-format-spec in pyproject.toml. Run Pyrefly once; keep linting in Ruff.
                pyrefly check --preset strict --project-excludes 'checks/**' --search-path ${pkgs.kitty.src}
                pyrefly check checks
                python3 -B -m pytest -q -p no:cacheprovider checks
                touch "$out"
              '';
        };
    };
}
