{
  flake.modules.nixos.system = {
    services.journald.settings.Journal = {
      Storage = "persistent";
      SystemMaxUse = "4G";
      RuntimeMaxUse = "256M";
      MaxRetentionSec = "14day";
    };
  };
}
