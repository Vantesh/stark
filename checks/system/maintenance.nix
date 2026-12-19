{
  config,
  lib,
  pkgs,
}:
assert lib.elem "timers.target" config.systemd.timers.nix-gc.wantedBy;
assert lib.elem "timers.target" config.systemd.timers.nix-optimise.wantedBy;
pkgs.emptyFile
