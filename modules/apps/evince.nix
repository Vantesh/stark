let
  inherit (import ../../profiles/desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.evince = { pkgs, ... }: {
    home.packages = [ pkgs.evince ];
    xdg.mimeApps.defaultApplications."application/pdf" = "org.gnome.Evince.desktop";
    wayland.windowManager.hyprland.settings.window_rule = [
      (centeredFloat "evince" { class = "^org\\.gnome\\.Evince$"; } "0.7" "0.7")
    ];
  };
}
