{
  flake.modules.homeManager.desktop = { lib, osConfig, ... }: {
    programs.noctalia.settings = {
      lockscreen = {
        blur_intensity = 0.75;
        tint_intensity = 0.60;
        transition = [ "disc" ];
      };
      idle =
        let
          hibernate = osConfig.systemd.sleep.settings.Sleep.AllowHibernation or false;
        in
        {
          pre_action_fade_seconds = 5;
          behavior_order = [
            "screen-off"
            "lock"
          ]
          ++ lib.optional hibernate "suspend-then-hibernate";
          behavior = {
            screen-off = {
              action = "screen_off";
              locked_timeout = 30.0;
              timeout = 1800.0;
            };
            lock = {
              action = "lock";
              timeout = 1800.0;
            };
          }
          // lib.optionalAttrs hibernate {
            suspend-then-hibernate = {
              action = "command";
              command = "systemctl suspend-then-hibernate";
              timeout = 2700.0;
            };
          };
        };
    };
  };
}
