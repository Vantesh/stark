{
  identity,
  config,
  lib,
  ...
}:
let
  inherit (config.networking) networkmanager wireless;
  private = directory: {
    inherit directory;
    mode = "0700";
  };
in
{
  networking.networkmanager.enable = lib.mkDefault true;
  users.users.${identity.login}.extraGroups = lib.optional networkmanager.enable "networkmanager";

  preservation.preserveAt."/persist".directories =
    lib.optionals networkmanager.enable [
      (private "/etc/NetworkManager/system-connections")
      (private "/var/lib/NetworkManager")
    ]
    ++ lib.optional wireless.iwd.enable (private "/var/lib/iwd")
    ++ lib.optional config.programs.umbriel.enable {
      directory = "/var/lib/systemd/rfkill";
      inInitrd = true;
    };
}
