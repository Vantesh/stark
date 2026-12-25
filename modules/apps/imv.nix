let
  inherit (import ../../profiles/desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.imv = { lib, ... }: {
    programs.imv.enable = true;
    xdg.mimeApps.defaultApplications = lib.genAttrs [
      "image/avif"
      "image/gif"
      "image/heif"
      "image/jpeg"
      "image/png"
      "image/svg+xml"
      "image/webp"
    ] (_: "imv.desktop");
    wayland.windowManager.hyprland.settings.window_rule = [
      ((centeredFloat "image-viewer" { class = "^imv$"; } "0.6" "0.6") // { opaque = true; })
    ];
  };
}
