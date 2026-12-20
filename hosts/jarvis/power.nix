{
  config,
  lib,
  pins,
  pkgs,
  ...
}:
{
  systemd.sleep.settings.Sleep = {
    AllowHibernation = true;
    HibernateDelaySec = "1h";
  };

  services = {
    power-profiles-daemon.enable = false;
    tlp.enable = false;
    thermald.enable = false;
    watt = {
      enable = true;
      package = pkgs.callPackage "${pins.watt}/nix/package.nix" { };
      settings = lib.importTOML "${pins.watt}/crates/config/src/config.toml";
    };
  };

  systemd.services.watt.environment.WATT_CONFIG = config.environment.etc."watt.toml".source;
}
