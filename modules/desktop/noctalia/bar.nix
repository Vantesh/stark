{
  flake.modules.homeManager.desktop =
    { config, lib, ... }:
    let
      inherit (config.programs.noctalia.settings) widget;
    in
    {
      programs.noctalia.settings = {
        bar.default = {
          margin_edge = 5;
          margin_opposite_edge = 3;
          margin_ends = 6;
          thickness = 34;
          font_weight = 400;
          padding = 6;
          radius = 12;
          concave_edge_corners = false;
          background_opacity = 0.85;
          capsule = true;
          capsule_opacity = 0.85;
          capsule_thickness = 0.8;
          capsule_border = "outline_variant";

          start = [
            "launcher"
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
            "control-center"
          ];

          capsule_group = [
            {
              id = "controls";
              border = "outline_variant";
              opacity = 0.85;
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
              border = "outline_variant";
              opacity = 0.85;
              members = [
                "weather"
                "clock"
                "date"
              ];
            }
          ];
        };

        widget = {
          active_window.title_scroll = "on_hover";
          media = {
            hide_when_no_media = true;
            hide_when_idle = true;
            rotate_album_art = true;
            title_scroll = "on_hover";
            artist_first = true;
            art_size = 20;
          };
          notifications.hide_when_no_unread = true;
          privacy.hide_inactive = true;
          workspaces = {
            font_scale = 1.25;
            font_weight = 600;
            active_pill_size = 2.5;
            inactive_pill_size = 1.5;
            focused_output_only = true;
            hide_when_empty = true;
            occupied_color = "outline_variant";
          };
          weather.show_condition = false;
        };
      };
    };
}
