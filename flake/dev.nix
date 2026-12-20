{
  config,
  inputs,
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
          ../.github/actions
          ../.github/actionlint.yaml
        ]
      );
      pythonSource = source (
        lib.fileset.unions [
          (files "py")
          ../install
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
            (pkgs.writeShellScriptBin "tack" ''
              if [[ ''${1-} == update && -z ''${GITHUB_TOKEN:-}''${GH_TOKEN:-} &&
                    ''${TACK_NO_TOKEN:-} != 1 && ''${TACK_NIX_CONF_TOKENS:-} != 1 ]]; then
                if token=$(${lib.getExe pkgs.gh} auth token --hostname github.com 2>/dev/null); then
                  export GH_TOKEN="$token"
                fi
              fi
              exec ${lib.getExe pkgs.tack} "$@"
            '')
          ];
      };
      formatter = pkgs.nixfmt-tree.override {
        runtimeInputs = [ pkgs.ruff ];
        settings.formatter = {
          nixfmt.excludes = [ ".tack/default.nix" ];
          ruff = {
            command = "ruff";
            options = [ "format" ];
            includes = [
              "*.py"
              "install"
            ];
          };
        };
      };

      checks =
        import ../checks {
          inherit (config.flake.modules) homeManager;
          inherit
            inputs
            mkHost
            lib
            pkgs
            ;
          inherit (self'.packages) stark;
        }
        // {
          actionlint = pkgs.runCommand "actionlint" { } ''
            # Repository discovery enables validation of local action inputs.
            mkdir .git
            cp -r ${workflows}/.github .
            ${lib.getExe pkgs.actionlint}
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
                # Give the extensionless installer a Python filename for static analysis.
                cp install "$TMPDIR/install.py"
                mapfile -d "" -t files < <(find . -name '*.py' -print0)
                files+=("$TMPDIR/install.py")
                ruff check --no-cache --config pyproject.toml "''${files[@]}"
                ruff format --check --no-cache --config pyproject.toml "''${files[@]}"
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
