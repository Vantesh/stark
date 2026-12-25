{ pkgs, pins, ... }:
{
  home.packages = [ (import ./package.nix { inherit pins pkgs; }) ];
  xdg.configFile = {
    "lez/config.toml".text = ''
      [icons]
      icons = "auto"

      [theme]
      name = "rounded"
      color_scale = "size"
    '';
    "lez/themes/rounded.yml".source = ./rounded.yml;
  };
}
