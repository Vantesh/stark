{
  config,
  lib,
  pins,
  pkgs,
  ...
}:
{
  services.watt.package = pkgs.callPackage "${pins.watt}/nix/package.nix" { };
  preservation.preserveAt."/persist".directories =
    lib.optional config.services.upower.enable { directory = "/var/lib/upower"; }
    ++ lib.optional config.services.power-profiles-daemon.enable {
      directory = "/var/lib/power-profiles-daemon";
    }
    ++ lib.optional config.programs.umbriel.enable {
      directory = "/var/lib/systemd/backlight";
      inInitrd = true;
    };
}
