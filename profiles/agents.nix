{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = {
    chatgpt = ../modules/agents/chatgpt.nix;
    opencode = ../modules/agents/opencode;
  };
in
{
  imports = builtins.attrValues apps ++ [
    ../modules/agents/skills
    ../modules/agents/workspace.nix
  ];

  flake.modules.nixos.agents = import ./apps.nix homeManager "agents" (builtins.attrNames apps);
}
