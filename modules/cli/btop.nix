{ lib, osConfig, ... }: {
  imports = lib.optional osConfig.programs.umbriel.enable {
    desktop.bindings."Ctrl+Alt+Delete" = "xdg-terminal-exec --app-id=stark.FloatingTerm -- btop";
  };
  programs.btop = {
    enable = true;
    settings = {
      color_theme = "TTY";
      theme_background = false;
    };
  };
}
