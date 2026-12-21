{
  flake.modules.homeManager.desktop = { config, ... }: {
    persist.directories = [
      "${config.xdg.dataHome}/keyrings"
      "${config.xdg.dataHome}/pki/nssdb"
    ];
  };

  flake.modules.nixos.desktop =
    {
      config,
      lib,
      utils,
      ...
    }:
    let
      inherit (config.home-manager.users.${config.stark.user}.home) username;
      unit = "home-manager-${utils.escapeSystemdPath username}";
    in
    {
      services.oo7.enable = true;
      qt.enable = true;
      systemd.services = lib.mkIf (!config.home-manager.startAsUserService) {
        ${unit}.environment.GIO_USE_VFS = "local";
      };
    };
}
