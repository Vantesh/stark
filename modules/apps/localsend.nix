let
  inherit (import ../../profiles/desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.nixos.desktop = { config, ... }: {
    programs.localsend.enable = config.apps.localsend;
  };

  flake.modules.homeManager.localsend =
    { config, ... }:
    {
      persist.directories = [ "${config.xdg.dataHome}/org.localsend.localsend_app" ];
      wayland.windowManager.hyprland.settings.window_rule = [
        (centeredFloat "localsend" { class = "^(localsend|org\\.localsend\\.localsend_app)$"; } "0.7" "0.7")
      ];
    };
}
