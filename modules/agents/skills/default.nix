{ pins, ... }:
{
  flake.modules.homeManager.agents =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      select = root: names: lib.genAttrs names (name: "${root}/${name}");
      external =
        select "${pins.matt-skills}/skills/engineering" [
          "codebase-design"
          "domain-modeling"
          "improve-codebase-architecture"
        ]
        // {
          context7-mcp = "${pins.context7}/packages/opencode/skills/context7-mcp";
        };
      tasks = pkgs.writeScript "tasks" ''
        #!${pkgs.python3}/bin/python3 -I
        ${builtins.readFile ./task-management/tracker.py}
      '';
      skills = {
        grilling = ./grilling;
        task-management = pkgs.linkFarm "task-management" {
          "SKILL.md" = ./task-management/SKILL.md;
          "plan.md" = ./task-management/plan.md;
          inherit tasks;
        };
      }
      // lib.optionalAttrs config.programs.opencode.enable external;
    in
    {
      home.file.".agents/skills".source = pkgs.linkFarm "agent-skills" skills;
    };
}
