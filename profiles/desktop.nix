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
    ../modules/desktop/terminal.nix
    ../modules/desktop/appearance.nix
    ../modules/desktop/audio.nix
    ../modules/desktop
    ../modules/desktop/fonts.nix
    ../modules/desktop/greeter.nix
    ../modules/desktop/hyprland/animations.nix
    ../modules/desktop/hyprland/bindings.nix
    ../modules/desktop/hyprland/rules.nix
    ../modules/desktop/hyprland/session.nix
    ../modules/desktop/hyprland/settings.nix
    ../modules/desktop/noctalia/bar.nix
    ../modules/desktop/noctalia/lockscreen.nix
    ../modules/desktop/noctalia/panels.nix
    ../modules/desktop/noctalia/plugins.nix
    ../modules/desktop/noctalia/shell.nix
    ../modules/desktop/noctalia/theme.nix
    ../modules/desktop/qtengine.nix
  ];

  flake.modules.nixos.desktop = import ./apps.nix homeManager [ homeManager.desktop ] apps;
}
