{
  systemd.sleep.settings.Sleep = {
    AllowHibernation = true;
    HibernateDelaySec = "1h";
  };

  services = {
    power-profiles-daemon.enable = false;
    tlp.enable = false;
    thermald.enable = false;
    watt.enable = true;
  };
}
