{ pins, ... }:
{
  flake.modules.nixos.shell.programs.command-not-found.enable = false;

  flake.modules.homeManager.shell = {
    imports = [ pins.nix-index-database.homeModules.default ];
    programs.nix-index-database.comma.enable = true;
  };
}
