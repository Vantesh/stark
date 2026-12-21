{ config, ... }:
{
  imports = [ ../modules/agents/opencode ];

  flake.modules.nixos.agents = import ./apps.nix config.flake.modules.homeManager [ ] [ "opencode" ];
}
