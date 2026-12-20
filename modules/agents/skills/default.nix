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
      router = pkgs.writeShellScript "task-management" ''
        exec ${pkgs.util-linux}/bin/flock . ${pkgs.nodejs-slim_24}/bin/node ${./task-management/tracker.mts} "$@"
      '';
      skills = {
        grilling = ./grilling;
        task-management = pkgs.runCommand "task-management" { } ''
          mkdir "$out"
          cp ${./task-management}/*.md "$out/"
          ln -s ${router} "$out/router.sh"
        '';
      }
      // lib.optionalAttrs config.programs.opencode.enable external;
    in
    {
      home.file.".agents/skills".source = pkgs.linkFarm "agent-skills" skills;
    };
}
