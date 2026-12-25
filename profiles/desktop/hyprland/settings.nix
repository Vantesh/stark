{
  flake.modules.homeManager.desktop = {
    wayland.windowManager.hyprland.settings.config = {
      misc = {
        disable_hyprland_logo = true;
        disable_splash_rendering = true;
        mouse_move_enables_dpms = true;
        key_press_enables_dpms = true;
        focus_on_activate = true;
        allow_session_lock_restore = true;
        anr_missed_pings = 10;
        middle_click_paste = false;
        animate_manual_resizes = true;
      };

      ecosystem = {
        no_donation_nag = true;
        no_update_news = true;
      };

      binds = {
        scroll_event_delay = 0;
        workspace_back_and_forth = true;
      };

      xwayland.force_zero_scaling = true;

      decoration = {
        rounding = 12;
        active_opacity = 0.9;
        inactive_opacity = 0.9;
        dim_inactive = true;
        dim_strength = 0.035;
        dim_special = 0.07;

        blur = {
          passes = 4;
          popups = true;
          popups_ignorealpha = 0.6;
          noise = 0.05;
          input_methods = true;
        };
      };

      input = {
        # Empty inherits XKB_DEFAULT_LAYOUT (libxkbcommon), falling back to "us".
        kb_layout = "";
        numlock_by_default = true;
        sensitivity = 0.4;
        touchpad.natural_scroll = true;
      };

      cursor = {
        inactive_timeout = 20;
        zoom_disable_aa = true;
        no_hardware_cursors = true;
        hide_on_key_press = true;
      };

      general = {
        gaps_in = 3;
        gaps_out = 3;
        border_size = 2;
        allow_tearing = true;
        no_focus_fallback = true;
        resize_on_border = true;
        snap.enabled = true;
      };

      dwindle.preserve_split = true;
      master.new_status = "master";
    };
  };
}
