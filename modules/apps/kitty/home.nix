{ lib, pkgs, ... }:
{
  fonts.fontconfig.enable = lib.mkDefault true;
  programs.kitty = {
    enable = true;
    # Let Kitty initialize shells directly. Home Manager's mode forces no-rc.
    shellIntegration.mode = null;
    font = {
      package = pkgs.nerd-fonts.jetbrains-mono;
      name = ''family="JetBrainsMono Nerd Font" features="+cv11 +cv02 +zero"'';
      size = 12;
    };
    settings = {
      hide_window_decorations = true;
      window_padding_width = "2 5";
      tab_bar_style = "powerline";
      cursor_shape = "beam";
      cursor_trail = 1;
      shell_integration = "no-cursor";
      mouse_hide_wait = -3;
      scrollback_lines = 10000;
      # Keep selected terminal text out of persistent less search history.
      scrollback_pager = "${pkgs.coreutils}/bin/env LESSHISTFILE=- ${pkgs.less}/bin/less -SR -+F --search-options=W +INPUT_LINE_NUMBER";
    };
    keybindings = {
      "ctrl+c" = "copy_or_interrupt";
      "ctrl+v" = "paste_from_clipboard";
      "ctrl+f" = "search_scrollback";
      "kitty_mod+f" = "search_scrollback";
      "kitty_mod+n" = "new_os_window_with_cwd";
      "kitty_mod+e" = "launch --type=background --cwd=current ${pkgs.xdg-utils}/bin/xdg-open .";
    };
  };
}
