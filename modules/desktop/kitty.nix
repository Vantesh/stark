{
  lib,
  pkgs,
  osConfig,
  ...
}:
{

  fonts.fontconfig.enable = lib.mkDefault true;
  programs.kitty = {
    extraConfig = "include themes/noctalia.conf";
    enable = true;
    # Let Kitty initialize shells directly. Home Manager's mode forces no-rc.
    shellIntegration.mode = null;
    font = {
      package = pkgs.nerd-fonts.jetbrains-mono;
      name = ''family="JetBrainsMono Nerd Font" features="+cv11 +cv02 +zero"'';
      size = 12;
    };
    settings = {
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

  xdg.terminal-exec.settings.default = [ "kitty.desktop" ];
  xdg.configFile."kitty/open-actions.conf".text = ''
    protocol ssh
    action launch --type=background xdg-terminal-exec -- ssh -- $URL
  '';

  # Noctalia #5566 fixes apply, but undo still edits the read-only kitty.conf.
  programs.noctalia.settings.theme.templates.user.kitty = {
    input_path = "${osConfig.programs.noctalia.package}/share/noctalia/assets/templates/kitty/kitty.conf";
    output_path = "$XDG_CONFIG_HOME/kitty/themes/noctalia.conf";
    post_hook = "pkill -USR1 -x kitty || true";
  };
}
