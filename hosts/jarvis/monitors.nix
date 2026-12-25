{
  config,
  lib,
  pkgs,
  ...
}:
let
  greeter = config.services.displayManager.noctalia-greeter;
in
{
  home-manager.users.${config.stark.user}.imports = [
    (import ../../profiles/desktop/hyprland/dualDisplay.nix {
      primary = {
        output = "DP-1";
        position = "auto-left";
        mode = "highres";
        scale = 1;
      };
      secondary = {
        output = "eDP-1";
        position = "auto-right";
        mode = "preferred";
        scale = 1;
      };
    })
  ];

  # Both displays are wired to Intel. Resolve the PCI path because wlroots splits on colons.
  services.greetd.settings.default_session.command = lib.mkIf greeter.enable (
    toString (
      pkgs.writeShellScript "jarvis-greeter" ''
        gpu=/dev/dri/by-path/pci-0000:00:02.0-card
        if [[ -c $gpu ]]; then
          export WLR_DRM_DEVICES="$(${pkgs.coreutils}/bin/readlink -f "$gpu")"
        fi
        exec ${lib.getExe' greeter.package "noctalia-greeter-session"} ${lib.escapeShellArgs greeter.extraArgs}
      ''
    )
  );
}
