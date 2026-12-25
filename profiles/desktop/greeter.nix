{
  flake.modules.nixos.desktopPolicy = { config, lib, ... }: {
    preservation.preserveAt."/persist".directories =
      lib.optional config.services.displayManager.noctalia-greeter.enable
        {
          directory = "/var/lib/noctalia-greeter";
          inherit (config.systemd.tmpfiles.settings."10-noctalia-greeter"."/var/lib/noctalia-greeter".d)
            user
            group
            mode
            ;
        };
  };

  flake.modules.nixos.desktop =
    { config, lib, ... }:
    let
      cursor = config.home-manager.users.${config.stark.user}.home.pointerCursor;
    in
    lib.mkMerge [
      { services.displayManager.noctalia-greeter.enable = lib.mkDefault true; }
      (lib.mkIf config.services.displayManager.noctalia-greeter.enable {
        services.displayManager.noctalia-greeter = {
          cursorTheme = {
            inherit (cursor) package name;
          };
          settings = {
            appearance = {
              hide_logo = true;
              scheme_selector_position = "hidden";
            };
            cursor.size = cursor.size;
            keyboard = {
              inherit (config.services.xserver.xkb)
                layout
                variant
                model
                options
                ;
            };
            session.default = "hyprland-uwsm";
          };
        };

        # User services have no logind session, so upstream's active/local rule cannot match.
        security.polkit.extraConfig = ''
          polkit.addRule(function(action, subject) {
            if (action.id == "org.noctalia.greeter.sync-appearance" &&
                action.lookup("program") == "${config.services.displayManager.noctalia-greeter.package}/bin/noctalia-greeter-apply-appearance" &&
                action.lookup("user") == "root" &&
                subject.user == ${builtins.toJSON config.stark.user}) {
              return polkit.Result.YES;
            }
          });
        '';

        systemd.services.greetd.serviceConfig = {
          TTYPath = "/dev/tty1";
          TTYVTDisallocate = true;
          StandardOutput = "journal";
          StandardError = "journal";
        };
      })
    ];
}
