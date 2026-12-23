{ lib, ... }:
{
  flake.modules = {
    nixos.system = { config, ... }: {
      preservation.preserveAt."/persist".directories =
        lib.optional config.services.cloudflare-warp.enable
          {
            directory = config.services.cloudflare-warp.rootDir;
          };
    };
    nixos.desktopPolicy =
      { config, ... }:
      lib.mkIf (config.services.cloudflare-warp.enable && config.stark.personal) {
        systemd.services.cloudflare-warp = {
          aliases = [ "warp-svc.service" ];
          wantedBy = lib.mkForce [ ];
        };

        # systemd reports the canonical unit even when the plugin uses the alias.
        security.polkit.extraConfig = ''
          polkit.addRule(function(action, subject) {
            if (action.id == "org.freedesktop.systemd1.manage-units" &&
                action.lookup("unit") == "cloudflare-warp.service" &&
                (action.lookup("verb") == "start" || action.lookup("verb") == "stop") &&
                subject.user == ${builtins.toJSON config.stark.user}) {
              return polkit.Result.YES;
            }
          });
        '';
      };
    homeManager.desktop =
      {
        config,
        osConfig,
        ...
      }:
      {
        persist.directories = lib.optional osConfig.services.cloudflare-warp.enable "${config.xdg.dataHome}/warp";
        programs.noctalia.settings = lib.mkIf osConfig.services.cloudflare-warp.enable {
          plugins.enabled = [ "levi/warp" ];
          widget.warp.type = "levi/warp:warp";
          plugin_settings."levi/warp" = {
            panel_layer = "overlay";
            panel_placement = "floating";
            manage_daemon = osConfig.stark.personal;
          };
        };
      };
  };
}
