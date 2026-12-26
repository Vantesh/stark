{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (config.programs.noctalia.settings) widget;
  opacity = 0.8;
  border = "outline_variant";
in
{
  programs.noctalia.settings = {
    bar.default = {
      margin_edge = 5;
      margin_ends = 6;
      font_weight = 400;
      padding = 6;
      concave_edge_corners = false;
      background_opacity = opacity;
      capsule = true;
      capsule_opacity = opacity;
      capsule_thickness = 0.8;
      capsule_border = border;

      start = [
        "control-center"
        "workspaces"
        "active_window"
      ];
      center = [
        "media"
        "group:time"
        "privacy"
      ];
      end = [
        "sysmon"
        "tray"
      ]
      ++ lib.optional (widget ? updates) "updates"
      ++ [
        "group:controls"
        "battery"
        "notifications"
      ];

      capsule_group = [
        {
          id = "controls";
          inherit border opacity;
          accordion_direction = "start";
          members =
            lib.optional (widget ? network) "network"
            ++ lib.optional (widget ? bluetooth) "bluetooth"
            ++ lib.optional (widget ? warp) "warp"
            ++ [
              "brightness"
              "volume"
            ];
        }
        {
          id = "time";
          inherit border opacity;
          members = [
            "weather"
            "clock"
            "date"
          ];
        }
      ];
    };

    widget = {
      control-center = {
        custom_image = "${pkgs.nixos-icons}/share/icons/hicolor/scalable/apps/nix-snowflake-white.svg";
        custom_image_colorize = true;
        color = "primary";
      };
      active_window = {
        max_length = 220;
        title_scroll = "on_hover";
      };
      workspaces = {
        font_scale = 1.25;
        font_weight = 600;
        pill_scale = 1.2;
        inactive_pill_size = 1.3;
        focused_output_only = true;
        hide_when_empty = true;
        occupied_color = "secondary_container";
      };
      weather.show_condition = false;
      media = {
        hide_when_no_media = true;
        hide_when_idle = true;
        title_scroll = "on_hover";
        artist_first = true;
        art_size = 20;
        max_length = 160;
      };
      privacy.hide_inactive = true;
      notifications.hide_when_no_unread = true;
    };
  };
}
