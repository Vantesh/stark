{
  programs.kitty = {
    enable = true;
    # Let Kitty initialize shells directly. Home Manager's mode forces no-rc.
    shellIntegration.mode = null;
    settings = {
      font_family = ''family="JetBrainsMono Nerd Font" features="+cv11 +cv02 +zero"'';
      font_size = 12;
      hide_window_decorations = true;
      window_padding_width = "2 5";
      tab_bar_style = "powerline";
      cursor_shape = "beam";
      cursor_trail = 1;
      shell_integration = "no-cursor";
      mouse_hide_wait = -3;
      scrollback_lines = 10000;
    };
    keybindings = {
      "ctrl+c" = "copy_or_interrupt";
      "ctrl+v" = "paste_from_clipboard";
      "kitty_mod+n" = "new_os_window_with_cwd";
      "kitty_mod+e" = "launch --type=background --cwd=current xdg-open .";
      "ctrl+f" = "kitten search.py";
      "kitty_mod+f" = "kitten search.py";
      f3 = "scroll_to_mark next";
      "shift+f3" = "scroll_to_mark prev";
      "kitty_mod+escape" = "remove_marker";
    };
  };
  xdg.configFile."kitty/search.py".source = ./search.py;
}
