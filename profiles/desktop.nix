{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = {
    brave = ../modules/apps/brave.nix;
    btop = ../modules/apps/btop.nix;
    cava = ../modules/apps/cava.nix;
    evince = ../modules/apps/evince.nix;
    imv = ../modules/apps/imv.nix;
    localsend = ../modules/apps/localsend.nix;
    mpv = ../modules/apps/mpv;
    qbittorrent = ../modules/apps/qbittorrent.nix;
    sonora = ../modules/apps/sonora.nix;
    zed = ../modules/apps/zed;
  };
in
{
  imports = builtins.attrValues apps ++ [
    ../modules/desktop/terminal.nix
    ../modules/apps/kitty
    ../modules/apps/luciole.nix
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

  flake.modules.nixos.desktop = import ./apps.nix homeManager [ homeManager.desktop ] (
    builtins.attrNames apps
  );
}
