{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = [
    "brave"
    "btop"
    "cava"
    "evince"
    "imv"
    "localsend"
    "mpv"
    "qbittorrent"
    "sonora"
    "zed"
  ];
in
{
  imports = [
    ../profiles/desktop/terminal.nix
    ../profiles/desktop/appearance.nix
    ../profiles/desktop/audio.nix
    ../profiles/desktop
    ../profiles/desktop/fonts.nix
    ../profiles/desktop/greeter.nix
    ../profiles/desktop/hyprland/animations.nix
    ../profiles/desktop/hyprland/bindings.nix
    ../profiles/desktop/hyprland/rules.nix
    ../profiles/desktop/hyprland/session.nix
    ../profiles/desktop/hyprland/settings.nix
    ../profiles/desktop/noctalia/bar.nix
    ../profiles/desktop/noctalia/lockscreen.nix
    ../profiles/desktop/noctalia/panels.nix
    ../profiles/desktop/noctalia/plugins.nix
    ../profiles/desktop/noctalia/shell.nix
    ../profiles/desktop/noctalia/theme.nix
    ../profiles/desktop/qtengine.nix
  ];

  flake.modules.nixos.desktop = import ./apps.nix homeManager [ homeManager.desktop ] apps;
}
