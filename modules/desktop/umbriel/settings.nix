{
  desktop.umbriel = {
    workspaces.back_and_forth = true;
    overview.zoom = 0.75;
    layout = {
      mode = "scrolling";
      gap = 4;
      extent_presets = [
        0.333
        0.5
        0.667
        1.0
      ];
      scrolling = {
        center_underfull_strip = false;
        center_on_overview_select = true;
        default_extent_fraction = 0.5;
      };
    };

    input = {
      tiled_edge_resize = true;
      middle_click_paste = false;
      cursor = {
        follows_focus = true;
        hide_when_typing = true;
      };
      focus = {
        follows_mouse = "sloppy";
        follows_mouse_max_scroll = 0.0;
      };
      touchpad.natural_scroll = true;
    };

    appearance = {
      border_width = 2;
      drag_opacity = 1.0;
      blur = {
        passes = 4;
        radius = 8;
      };
    };

    animation = {
      windows_in = {
        scale = 0.96;
        duration_ms = 160;
        curve = "easeout";
      };
      windows_out = {
        scale = 0.97;
        duration_ms = 120;
        curve = "easeout";
      };
      windows_minimize.scale = 0.85;
      scratchpad = {
        dim = 0.0;
        enabled = false;
      };
      workspaces.curve = "spring:1,1100";
      overview.curve = "spring:1,1100";
    };
  };
}
