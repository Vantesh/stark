{ lib, ... }: {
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
}
