let
  inherit (import ./hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.desktop = { config, ... }: {
    xdg.terminal-exec.enable = true;
    assertions = [
      {
        assertion = (config.xdg.terminal-exec.settings.default or [ ]) != [ ];
        message = "Select a default terminal for the desktop with xdg.terminal-exec.settings.default.";
      }
    ];
    desktop.bindings."Super+Shift+Return" = {
      command = "xdg-terminal-exec --app-id=stark.FloatingTerm --title=FloatingTerm";
      description = "Open floating terminal";
    };
    wayland.windowManager.hyprland.settings.window_rule = [
      (centeredFloat "floating-terminals" {
        initial_class = "^stark\\.(FloatingTerm|SystemUpdate)$";
      } "0.8" "0.8")
    ];
  };
}
