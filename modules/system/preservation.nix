{ pins, ... }:
{
  flake.modules.nixos.system =
    { config, lib, ... }:
    let
      inherit (config) services;
    in
    {
      # Services can declare state on every host. Only profiles.storage enables mounts.
      imports = [ pins.preservation.nixosModules.default ];
      preservation.preserveAt."/persist".directories =
        lib.optional services.fwupd.enable { directory = "/var/lib/fwupd"; }
        ++ lib.optional services.fprintd.enable {
          directory = "/var/lib/fprint";
          mode = "0700";
        }
        ++ lib.optional services.accounts-daemon.enable { directory = "/var/lib/AccountsService"; }
        ++ lib.optional services.timesyncd.enable {
          directory = "/var/lib/systemd/timesync";
          inInitrd = true;
        };
    };
}
