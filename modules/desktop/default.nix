{
  config,
  identity,
  utils,
  lib,
  ...
}:
let
  inherit (identity) login;
  home = config.home-manager.users.${login};
in
{
  imports = [
    ./audio.nix
    ./fonts.nix
    ./greeter.nix
    ./noctalia
    ./umbriel
    ./appearance.nix
    ./keyrings.nix
    ./brave.nix
    ./localsend.nix
    ./luciole
    ./mpv
    ./qbittorrent.nix
    ./sonora.nix
    ./zed
  ];
  systemd.services = lib.mkIf (!config.home-manager.startAsUserService) {
    "home-manager-${utils.escapeSystemdPath login}".environment.GIO_USE_VFS = "local";
  };
  system.activationScripts.braveColor.text = lib.mkIf (!home.programs.brave.enable) ''
    rm -f /etc/brave/policies/managed/noctalia-color.json
  '';
  home-manager.users.${login} = {
    assertions = [
      {
        assertion = (home.xdg.terminal-exec.settings.default or [ ]) != [ ];
        message = "Desktop shortcuts require a terminal. Install a replacement and set xdg.terminal-exec.settings.default before removing Kitty.";
      }
    ];
    xdg.mimeApps.enable = true;
    xdg.terminal-exec.enable = true;
    imports = [
      ./cava.nix
      ./evince.nix
      ./imv.nix
      ./kitty.nix
    ];
  };
}
