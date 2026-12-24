{ lib, ... }:
let
  apps = ../modules/apps;
  appModules = lib.pipe (builtins.readDir apps) [
    (lib.filterAttrs (
      name: type:
      (type == "regular" && lib.hasSuffix ".nix" name)
      || (
        type == "directory" && (builtins.readDir (apps + "/${name}"))."default.nix" or null == "regular"
      )
    ))
    (lib.mapAttrsToList (name: _: apps + "/${name}"))
  ];
in
{
  imports = appModules ++ [
    ./shell.nix
    ./desktop.nix
    ./agents.nix
    ./personal.nix
    ./system.nix
    ./storage.nix
  ];
}
