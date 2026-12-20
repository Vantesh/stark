{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
in
{
  imports = [
    ../modules/desktop/terminal.nix
    ../modules/apps/brave.nix
    ../modules/apps/btop.nix
    ../modules/apps/cava.nix
    ../modules/apps/evince.nix
    ../modules/apps/imv.nix
    ../modules/apps/kitty
    ../modules/apps/localsend.nix
    ../modules/apps/luciole.nix
    ../modules/apps/mpv
    ../modules/apps/qbittorrent.nix
    ../modules/apps/sonora.nix
    ../modules/apps/zed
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
    ../modules/desktop/qtengine
  ];

  flake.modules.nixos.localDesktop = { profiles, ... }: {
    imports = [ profiles.shell ];
  };

  flake.modules.nixos.desktop = import ./apps.nix homeManager.desktop {
    inherit (homeManager)
      brave
      btop
      cava
      evince
      imv
      localsend
      mpv
      qbittorrent
      sonora
      zed
      ;
  };
}
