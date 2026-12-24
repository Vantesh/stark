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
      files = ext: lib.fileset.fileFilter (file: file.hasExt ext);
      nixFiles = lib.fileset.difference (files "nix" root) ../.tack/default.nix;
      pythonFiles = lib.fileset.union (files "py" root) ../pyproject.toml;
      workflows = source (
        lib.fileset.unions [
          ../.github/workflows
          ../.github/actionlint.yaml
        ]
      );
      pythonSource = source (lib.fileset.union pythonFiles (files "json" ../installer));
      pythonTools = [
        (pkgs.python3.withPackages (ps: [ ps.pytest ]))
        pkgs.ruff
        pkgs.pyrefly
        pkgs.bash
        pkgs.gitMinimal
        pkgs.nix.out
      ];
      nixLinters = [
        pkgs.nixf
        pkgs.statix
        pkgs.deadnix
      ];
    in
    {
      devShells.default = pkgs.mkShell {
        packages =
          pythonTools
          ++ nixLinters
          ++ [
            pkgs.actionlint
            pkgs.gitleaks
            pkgs.lychee
            pkgs.nixfmt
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
          inherit (self'.packages) install stark;
        }
        // {
          inherit (self'.packages) install;
          formatting = self'.formatter.check (source (lib.fileset.union nixFiles pythonFiles));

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
            cd ${source nixFiles}
            statix check .
            deadnix --fail --hidden .
            ${lib.getExe pkgs.python3} - <<'PY'
            import json, subprocess
            from pathlib import Path

            failed = False
            for path in sorted(Path(".").rglob("*.nix")):
                output = subprocess.check_output(["nixf-tidy", "--variable-lookup"], input=path.read_bytes())
                for diagnostic in json.loads(output):
                    pos = diagnostic["range"]["lCur"]
                    message = diagnostic["message"].format(*diagnostic["args"])
                    print(f"{path}:{pos['line'] + 1}:{pos['column'] + 1}: {message} [{diagnostic['sname']}]")
                    failed = True
            raise SystemExit(failed)
            PY
            touch "$out"
          '';
          python = pkgs.runCommand "python-check" { nativeBuildInputs = pythonTools; } ''
            export HOME=$TMPDIR/home
            mkdir -p "$HOME"
            cd ${pythonSource}
            ruff check --no-cache .
            # TODO: Once Nixpkgs ships Pyrefly >= 1.5.2, set strict, the checks/** default
            # override and invalid-format-spec in pyproject.toml. Run Pyrefly once; keep linting in Ruff.
            pyrefly check --preset strict --project-excludes 'checks/**'
            pyrefly check checks
            python3 -B -m pytest -q -p no:cacheprovider checks
            touch "$out"
          '';
        };
    };
}
