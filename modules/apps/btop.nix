{
  flake.modules.homeManager.btop = {
    desktop.bindings."Ctrl+Alt+Delete" = {
      command = "xdg-terminal-exec --app-id=stark.FloatingTerm -- btop";
      description = "Open resource monitor";
    };
    programs.btop = {
      enable = true;
      settings.color_theme = "TTY";
    };
  };
}
