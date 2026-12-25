{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/opencode";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/opencode";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/opentunnel";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.stateHome}/opencode";
      mode = "0700";
    }
  ];
  programs.nix-ld.enable = true;
  home-manager.users.${identity.login} =
    {
      osConfig,
      pins,
      config,
      lib,
      pkgs,
      ...
    }:
    let
      engineering = "${pins.matt-skills}/skills/engineering";
      tracker = ./task-management;
    in
    {
      # Load the plugin setting even without the shell module.
      programs.fish.enable = lib.mkDefault true;
      home.sessionVariables.PONYTAIL_DEFAULT_MODE = "lite";
      programs.opencode = {
        enable = true;
        context = ''
          Use separate worktrees for concurrent edits. Keep credentials out of shared
          files and reports.
        '';
        skills = {
          codebase-design = "${engineering}/codebase-design";
          domain-modeling = "${engineering}/domain-modeling";
          improve-codebase-architecture = "${engineering}/improve-codebase-architecture";
          grilling = ./grilling;
          task-management = pkgs.linkFarm "task-management" {
            "SKILL.md" = tracker + "/SKILL.md";
            "plan.md" = tracker + "/plan.md";
            tasks = pkgs.writeScript "tasks" ''
              #!${pkgs.python3}/bin/python3 -I
              ${builtins.readFile (tracker + "/tracker.py")}
            '';
          };
        };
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

      imports = lib.optional (osConfig.programs.umbriel.enable or false) {
        programs.opencode.cli.theme = {
          name = "matugen";
          mode = "system";
        };
        programs.noctalia.settings.theme.templates.user.opencode = {
          input_path = "${pins.noctaliaTemplates}/opencode/opencode.json";
          output_path = "$XDG_CONFIG_HOME/opencode/themes/matugen.json";
        };
      };
    };
}
