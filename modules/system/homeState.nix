{
  flake.modules.homeManager.home =
    {
      config,
      lib,
      ...
    }:
    {
      config.lib.stark.checkout = "${config.xdg.userDirs.projects}/stark";
      options.persist =
        lib.genAttrs [ "directories" "files" ] (
          _:
          lib.mkOption {
            type = lib.types.listOf lib.types.str;
            default = [ ];
          }
        )
        // {
          modes = lib.mkOption {
            type = lib.types.attrsOf (lib.types.strMatching "0[0-7]{3}");
            default = { };
          };
        };
      config.persist.directories = [
        "${config.xdg.stateHome}/nix"
        "${config.xdg.stateHome}/home-manager/gcroots"
      ];
    };
}
