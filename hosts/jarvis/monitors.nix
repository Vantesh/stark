{
  identity,
  config,
  lib,
  pkgs,
  ...
}:
let
  greeter = config.services.displayManager.noctalia-greeter;
  primaryWidth = 1920;
in
{
  home-manager.users.${identity.login}.desktop.umbriel.output = {
    DP-1 = {
      workspaces = map toString (lib.range 1 9);
      mode = "${toString primaryWidth}x1080@100";
      position = [
        0
        0
      ];
      focus_at_startup = true;
    };
    eDP-1 = {
      workspaces = [ "10" ];
      position = [
        primaryWidth
        0
      ];
    };
  };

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
