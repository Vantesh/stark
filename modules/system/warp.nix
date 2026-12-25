{
  identity,
  config,
  lib,
  ...
}:
{
  services.cloudflare-warp.enable = true;
  preservation.preserveAt."/persist".directories = [
    { directory = config.services.cloudflare-warp.rootDir; }
  ];
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/warp";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login}.programs.noctalia.settings =
    lib.mkIf config.programs.noctalia.enable
      {
        plugins.enabled = [ "levi/warp" ];
        widget.warp.type = "levi/warp:warp";
        plugin_settings."levi/warp" = {
          panel_placement = "floating";
          manage_daemon = true;
        };
      };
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
          subject.user == ${builtins.toJSON identity.login}) {
        return polkit.Result.YES;
      }
    });
  '';
}
