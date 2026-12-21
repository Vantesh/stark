{ pins, ... }:
{
  flake.modules.homeManager.opencode =
    {
      config,
      lib,
      ...
    }:
    {
      agents.launchers = lib.optionalAttrs (config.programs.opencode.package != null) {
        opencode = lib.getExe config.programs.opencode.package;
      };
      persist.directories = [
        "${config.xdg.configHome}/opencode"
        "${config.xdg.dataHome}/opencode"
        "${config.xdg.dataHome}/opentunnel"
        "${config.xdg.stateHome}/opencode"
      ];
      home.sessionVariables.PONYTAIL_DEFAULT_MODE = "lite";
      programs.opencode = {
        enable = true;
        context = ../storage.md;
        agents.test-reviewer = ./test-reviewer.md;
        cli = lib.importJSON ./cli.json;
        settings = {
          plugins = [
            "@tarquinen/opencode-dcp@${pins._meta.dcp.version}"
            "@dietrichgebert/ponytail@${pins._meta.ponytail.version}"
          ];
          mcp.servers = {
            atuin = lib.mkIf config.programs.atuin.enable {
              type = "local";
              cwd = "~";
              command = [
                "atuin"
                "mcp"
              ];
            };
            context7 = {
              type = "remote";
              url = "https://mcp.context7.com/mcp/oauth";
            };
          };
        };
      };
    };

  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      ...
    }:
    lib.mkIf config.programs.opencode.enable {
      programs.opencode.cli.theme = {
        name = "matugen";
        mode = "system";
      };
      programs.noctalia.settings.theme.templates.user.opencode = {
        input_path = "${pins.noctaliaTemplates}/opencode/opencode.json";
        output_path = "$XDG_CONFIG_HOME/opencode/themes/matugen.json";
      };
    };
}
