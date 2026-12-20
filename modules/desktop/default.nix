{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      osConfig,
      ...
    }:
    let
      trash = "${config.home.homeDirectory}/.local/Trash";
    in
    {
      persist.directories = [
        "${config.xdg.dataHome}/keyrings"
        "${config.xdg.dataHome}/pki/nssdb"
      ];

      # GIO renames files into Trash, which cannot live on the XDG tmpfs.
      home.activation.createTrash = lib.mkIf osConfig.preservation.enable (
        lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          run install -d -m 0700 ${lib.escapeShellArg trash}
        ''
      );
      xdg.dataFile."Trash" = lib.mkIf osConfig.preservation.enable {
        source = config.lib.file.mkOutOfStoreSymlink trash;
      };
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
