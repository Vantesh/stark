{
  flake.modules.homeManager.shell = {
    programs.bat = {
      enable = true;
      config = {
        map-syntax = [
          "*.ino:C++"
          ".ignore:Git Ignore"
        ];
        paging = "never";
        style = "plain";
        theme = "ansi";
        wrap = "never";
      };
    };
  };
}
