{
  flake.modules.homeManager.home = { config, lib, ... }: {
    config.lib.stark.checkout = "${config.xdg.userDirs.projects}/stark";
    options.persist = lib.genAttrs [ "directories" "files" ] (
      _:
      lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [ ];
      }
    );
    config.persist.directories = [
      "${config.xdg.stateHome}/nix"
      "${config.xdg.stateHome}/home-manager/gcroots"
    ];
  };
}
