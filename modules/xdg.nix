let
  # These programs build paths from HOME even when XDG variables are set.
  withDataHome =
    pkgs: package: command: directory:
    pkgs.symlinkJoin {
      inherit (package) name;
      paths = [ package ];
      nativeBuildInputs = [ pkgs.makeWrapper ];
      postBuild = ''
        wrapProgram "$out/bin/${command}" \
          --run 'export HOME="''${XDG_DATA_HOME:-$HOME/.local/share}/${directory}"' \
          --run '${pkgs.coreutils}/bin/mkdir -p -m 700 -- "$HOME" || exit 1'
      '';
    };
in
{
  flake.modules.homeManager.desktop = { pkgs, ... }: {
    _module.args.withDataHome = withDataHome pkgs;
    xdg.userDirs = {
      enable = true;
      createDirectories = true;
    };
  };

  flake.modules.homeManager.shell =
    {
      lib,
      osConfig,
      ...
    }:
    {
      xdg = {
        enable = true;
        localBinInPath = true;
      };
      home.preferXdgDirectories = true;
      programs.man.package = lib.mkIf osConfig.documentation.man.man-db.enable (lib.mkDefault null);
    };
}
