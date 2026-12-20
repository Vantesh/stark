{
  inputs,
  mkHost,
  lib,
  pins,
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
        (pkgs.stdenvNoCC.mkDerivation {
          pname = "pyscn";
          version = pins._meta.pyscn.version;
          src = pins.pyscn;
          nativeBuildInputs = [
            pkgs.unzip
            pkgs.autoPatchelfHook
          ];
          unpackPhase = "unzip $src pyscn/bin/pyscn-linux-amd64";
          installPhase = "install -Dm755 pyscn/bin/pyscn-linux-amd64 $out/bin/pyscn";
        })
      ];
      nixLinters = [
        pkgs.nixfmt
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
            pkgs.gitleaks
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
      formatter = pkgs.nixfmt-tree;

      checks =
        import ../checks {
          inherit
            inputs
            mkHost
            lib
            pkgs
            ;
          inherit (self'.packages) stark;
        }
        // {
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
                pyrefly check --config pyproject.toml "''${files[@]}"
                pyscn check "''${files[@]}"
                python3 -B -m pytest -q -p no:cacheprovider checks
                touch "$out"
              '';
        };
    };
}
