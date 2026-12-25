{ lib, ... }:
{
  flake.modules = {
    nixos.system = { config, ... }: {
      preservation.preserveAt."/persist".directories = lib.optional config.hardware.bluetooth.enable {
        directory = "/var/lib/bluetooth";
        mode = "0700";
      };
    };
    homeManager.desktop = { osConfig, ... }: {
      programs.noctalia.settings = lib.mkIf osConfig.hardware.bluetooth.enable {
        bluetooth.connect_when_enabled = true;
        widget.bluetooth = {
          hide_when_adapter_off = true;
          hide_when_no_connected_device = true;
        };
      };
    };
  };
}
