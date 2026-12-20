{
  flake.modules.homeManager.chatgpt =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      agents.launchers.chatgpt = lib.getExe pkgs.chatgpt;
      home.packages = [ pkgs.chatgpt ];
      persist.directories = [
        config.home.sessionVariables.CODEX_HOME
        "${config.xdg.configHome}/Codex"
      ];
      home.sessionVariables.CODEX_HOME = "${config.xdg.configHome}/codex";
      xdg.configFile."codex/AGENTS.md".source = ./storage.md;
    };
}
