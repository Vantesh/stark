{
  flake.modules.homeManager.desktop = {
    programs.noctalia.settings = {
      plugins = {
        enabled = [
          "noctalia/screen_recorder"
          "noctalia/notes"
        ];
        source = [
          {
            name = "official";
            location = "https://github.com/noctalia-dev/official-plugins";
          }
          {
            name = "community";
            location = "https://github.com/noctalia-dev/community-plugins";
          }
        ];
      };
    };
  };
}
