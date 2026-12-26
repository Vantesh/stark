{
  identity,
  config,
  lib,
  ...
}:
let
  cursor = config.home-manager.users.${identity.login}.home.pointerCursor;
in
lib.mkMerge [
  { services.displayManager.noctalia-greeter.enable = lib.mkDefault true; }
  (lib.mkIf config.services.displayManager.noctalia-greeter.enable {
    preservation.preserveAt."/persist".directories = [
      {
        directory = "/var/lib/noctalia-greeter";
        inherit (config.systemd.tmpfiles.settings."10-noctalia-greeter"."/var/lib/noctalia-greeter".d)
          user
          group
          mode
          ;
      }
    ];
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
        session.default = "umbriel";
      };
    };

    # User services have no logind session, so upstream's active/local rule cannot match.
    security.polkit.extraConfig = ''
      polkit.addRule(function(action, subject) {
        if (action.id == "org.noctalia.greeter.sync-appearance" &&
            action.lookup("program") == "${config.services.displayManager.noctalia-greeter.package}/bin/noctalia-greeter-apply-appearance" &&
            action.lookup("user") == "root" &&
            subject.user == ${builtins.toJSON identity.login}) {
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
]
