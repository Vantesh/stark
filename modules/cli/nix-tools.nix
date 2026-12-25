{
  config,
  lib,
  pkgs,
  ...
}:
{
  home.packages = [
    pkgs.nixfmt
  ]
  ++ lib.optional (config.programs.helix.enable || config.programs.zed-editor.enable) pkgs.nixd;
}
