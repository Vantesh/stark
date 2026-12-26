{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/mpv/watch_later";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      pins,
      config,
      lib,
      ...
    }:
    {
      programs.mpv = {
        enable = true;
        config.screenshot-directory = "${config.xdg.userDirs.pictures}/mpv-screenshots";
        includes = [ "${./mpv.conf}" ];
      };
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "audio/aac"
        "audio/flac"
        "audio/mp4"
        "audio/mpeg"
        "audio/ogg"
        "audio/opus"
        "audio/vnd.wave"
        "video/matroska"
        "video/mp4"
        "video/quicktime"
        "video/webm"
      ] (_: "mpv.desktop");

      xdg.configFile = {
        "mpv/input.conf".source = ./input.conf;
        "mpv/script-opts/modernz.conf".text = ''
          keeponpause=bottombar
          scalewindowed=0.85
          scalefullscreen=0.85
          osc_height=30
        '';
        "mpv/scripts/modernz.lua".source = "${pins.modern-glass}/modernz.lua";
        "mpv/scripts/thumbz.lua".source = "${pins.modern-glass}/thumbz.lua";
      };
    };
}
