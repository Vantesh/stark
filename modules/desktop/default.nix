{
  flake.modules.homeManager.desktop = { config, ... }: {
    persist.directories = [
      "${config.xdg.dataHome}/keyrings"
      "${config.xdg.dataHome}/pki/nssdb"
    ];

  };

  flake.modules.nixos.desktop =
    { config, ... }:
    let
      inherit (config.stark) user;
    in
    {
      services.oo7.enable = true;
      qt.enable = true;
      security.polkit.enablePkexecWrapper = true;
      home-manager.users.${user}.services.udiskie = {
        enable = true;
        notify = false;
        tray = "never";
      };
      systemd.services."home-manager-${user}".environment.GIO_USE_VFS = "local";
    };
}
