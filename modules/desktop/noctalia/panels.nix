{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      osConfig,
      ...
    }:
    {
      programs.noctalia.settings = {
        shell = {
          settings_window_translucent = true;
          animation.speed = 1.25;
          panel = {
            transparency_mode = "soft";
            floating_offset = 10;
            control_center_placement = "floating";
            wallpaper_placement = "floating";
            session_placement = "floating";
            open_near_click_control_center = true;
            open_near_click_launcher = true;
            open_near_click_session = true;
          };
          launcher = {
            categories = false;
            layout = "simple";
            providers.session.global = true;
          };
          session = {
            grid = true;
            actions = [
              {
                action = "lock";
                shortcut = "1";
              }
              {
                action = "logout";
                shortcut = "2";
              }
              {
                action = "lock_and_suspend";
                shortcut = "3";
              }
              {
                action = "reboot";
                shortcut = "4";
                countdown_seconds = 3.0;
              }
              {
                action = "shutdown";
                shortcut = "5";
                countdown_seconds = 3.0;
                variant = "destructive";
              }
            ]
            ++ lib.optional (osConfig.systemd.sleep.settings.Sleep.AllowHibernation or false) {
              action = "command";
              shortcut = "6";
              countdown_seconds = 3.0;
              command = "systemctl hibernate";
              glyph = "hibernate";
              label = "Hibernate";
            };
          };
        };

        control_center = {
          width = 800;
          shortcuts =
            let
              inherit (config.programs.noctalia.settings) widget;
            in
            lib.optional (widget ? network) { type = "wifi"; }
            ++ lib.optional (widget ? bluetooth) { type = "bluetooth"; }
            ++ [
              { type = "caffeine"; }
              { type = "nightlight"; }
              { type = "notification"; }
              { type = "dark_mode"; }
            ];
        };

        dock = {
          background_opacity = 0.85;
          cross_axis_padding = 10;
          enabled = false;
          icon_size = 35;
          layer = "overlay";
          main_axis_padding = 10;
          margin_edge = 7;
          reserve_space = false;
          show_dots = true;
          smart_auto_hide = true;
        };

        notification = {
          background_opacity = 0.85;
          follow_focused_output = true;
          history_retention_hours = 72;
        };

        osd = {
          position = "bottom_center";
          background_opacity = 0.85;
          follow_focused_output = true;
          kinds.media = false;
        };
      };
    };
}
