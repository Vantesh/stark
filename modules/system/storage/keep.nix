host:
{
  identity,
  config,
  lib,
  ...
}:
let
  manifest = host + "/persist.json";
  paths = lib.importJSON manifest;
  entries =
    kind:
    lib.mapAttrsToList (
      path: mode:
      assert builtins.match "0[0-7]{3}" mode != null || throw "Invalid mode for ${path}";
      assert
        lib.any (root: lib.hasPrefix "${root}/" path) (lib.attrValues config.lib.stark.xdg)
        && builtins.match "[a-zA-Z0-9_.+/-]+" path != null
        && lib.all (
          part:
          !builtins.elem part [
            ""
            "."
            ".."
          ]
        ) (lib.splitString "/" path)
        || throw "Invalid Keep path: ${path}";
      {
        ${kind} = path;
        inherit mode;
      }
    );
in
lib.mkIf (builtins.pathExists manifest) {
  lib.stark.keepPaths = builtins.attrNames (paths.directories // paths.files);
  preservation.preserveAt."/persist".users.${identity.login} =
    assert
      builtins.attrNames paths == [
        "directories"
        "files"
      ]
      || throw "Expected directories and files in ${toString manifest}";
    {
      directories = entries "directory" paths.directories;
      files = entries "file" paths.files;
    };
}
