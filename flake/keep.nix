host:
{ config, lib, ... }:
let
  manifest = host + "/persist.json";
  paths = lib.importJSON manifest;
  inherit (config.stark) user;
  home = config.users.users.${user}.home;
  absolute = entries: map (path: "${home}/${path}") (builtins.attrNames entries);
in
lib.mkIf (builtins.pathExists manifest && (paths.directories != { } || paths.files != { })) {
  home-manager.users.${user}.persist = {
    directories = absolute paths.directories;
    files = absolute paths.files;
    modes = paths.directories // paths.files;
  };
}
