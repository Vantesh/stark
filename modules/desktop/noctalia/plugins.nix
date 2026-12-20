{
  flake.modules.homeManager.desktop =
    {
      osConfig,
      lib,
      ...
    }:
    let
      inherit (osConfig.stark) personal;
    in
    {
      programs.noctalia.settings = {
        plugins = {
          enabled = [
            "noctalia/screen_recorder"
            "noctalia/notes"
          ]
          ++ lib.optional personal "vantesh/hyprbinds";
          source = [
            {
              name = "official";
              kind = "git";
              location = "https://github.com/noctalia-dev/official-plugins";
            }
            {
              name = "community";
              kind = "git";
              location = "https://github.com/noctalia-dev/community-plugins";
            }
          ]
          ++ lib.optional personal {
            name = "Personal";
            kind = "git";
            # Lowercase avoids the personal Git rewrite to SSH.
            location = "https://github.com/vantesh/noctalia-plugins";
          };
        };
      };
    };
}
