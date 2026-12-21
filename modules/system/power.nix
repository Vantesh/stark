{
  flake.modules.nixos.system = { config, lib, ... }: {
    preservation.preserveAt."/persist".directories =
      lib.optional config.services.upower.enable { directory = "/var/lib/upower"; }
      ++ lib.optional config.services.power-profiles-daemon.enable {
        directory = "/var/lib/power-profiles-daemon";
      };
  };

  flake.modules.nixos.desktopPolicy = {
    preservation.preserveAt."/persist".directories = [
      {
        directory = "/var/lib/systemd/backlight";
        inInitrd = true;
      }
    ];
  };
}
