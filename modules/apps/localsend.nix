let
  inherit (import ../desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.localsend =
    { config, pkgs, ... }:
    {
      home.packages = [ pkgs.localsend ];
      persist.directories = [ "${config.xdg.dataHome}/org.localsend.localsend_app" ];
      wayland.windowManager.hyprland.settings.window_rule = [
        (centeredFloat "localsend" { class = "^(localsend|org\\.localsend\\.localsend_app)$"; } "0.7" "0.7")
      ];
    };
}
