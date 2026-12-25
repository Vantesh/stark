{ pins, ... }:
let
  inherit (import ../../../profiles/desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.mpv =
    {
      config,
      lib,
      ...
    }:
    {
      persist.directories = [ "${config.xdg.stateHome}/mpv/watch_later" ];
      programs.mpv = {
        enable = true;
        config.screenshot-directory = "${config.xdg.userDirs.pictures}/mpv-screenshots";
        includes = [ "${./mpv.conf}" ];
      };
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "audio/aac"
        "audio/flac"
        "audio/mp4"
        "audio/mpeg"
        "audio/ogg"
        "audio/opus"
        "audio/vnd.wave"
        "video/matroska"
        "video/mp4"
        "video/quicktime"
        "video/webm"
      ] (_: "mpv.desktop");
      wayland.windowManager.hyprland.settings.window_rule = [
        (
          (centeredFloat "mpv" { class = "^mpv$"; } "0.7" "0.7")
          // {
            opaque = true;
            idle_inhibit = "focus";
          }
        )
      ];

      xdg.configFile = {
        "mpv/input.conf".source = ./input.conf;
        "mpv/script-opts/modernz.conf".text = ''
          keeponpause=bottombar
          scalewindowed=0.85
          scalefullscreen=0.85
          osc_height=30
        '';
        "mpv/scripts/modernz.lua".source = "${pins.modern-glass}/modernz.lua";
        "mpv/scripts/thumbz.lua".source = "${pins.modern-glass}/thumbz.lua";
      };
    };
}
