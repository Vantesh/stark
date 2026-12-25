{ lib, ... }:
{
  flake.modules = {
    nixos.system =
      { config, ... }:
      let
        inherit (config.networking) networkmanager wireless;
        private = directory: {
          inherit directory;
          mode = "0700";
        };
      in
      {
        networking.networkmanager.enable = lib.mkDefault true;
        users.users.${config.stark.user}.extraGroups = lib.optional networkmanager.enable "networkmanager";

        preservation.preserveAt."/persist".directories =
          lib.optionals networkmanager.enable [
            (private "/etc/NetworkManager/system-connections")
            (private "/var/lib/NetworkManager")
          ]
          ++ lib.optional wireless.iwd.enable (private "/var/lib/iwd");
      };

    nixos.desktopPolicy = {
      preservation.preserveAt."/persist".directories = [
        {
          directory = "/var/lib/systemd/rfkill";
          inInitrd = true;
        }
      ];
    };

    homeManager.desktop = { osConfig, ... }: {
      programs.noctalia.settings = lib.mkIf osConfig.networking.networkmanager.enable {
        widget.network.show_label = false;
      };
    };
  };
}
