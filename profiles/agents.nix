{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = { inherit (homeManager) chatgpt opencode; };
in
{
  imports = [
    ../modules/agents/chatgpt.nix
    ../modules/agents/opencode
    ../modules/agents/skills
    ../modules/agents/workspace.nix
  ];

  flake.modules.nixos.agents = import ./apps.nix homeManager.agents apps;
}
