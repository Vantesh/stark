{ pins, ... }:
{
  flake.modules.nixos.system =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      imports = [ pins.lanzaboote.nixosModules.lanzaboote ];

      boot = {
        loader.systemd-boot = {
          enable = !config.boot.lanzaboote.enable;
          configurationLimit = lib.mkDefault 10;
        };
        loader.efi.canTouchEfiVariables = true;
        lanzaboote.pkiBundle = "/var/lib/sbctl";

        consoleLogLevel = 3;
        kernelParams = [
          "quiet"
          "systemd.show_status=auto"
          "rd.udev.log_level=3"
          "vt.cur_default=1"
        ];
      };
      environment.systemPackages = [ pkgs.sbctl ];
    };
}
