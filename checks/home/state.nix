{
  minimal,
  pkgs,
  lib,
}:
let
  kept = minimal.extendModules {
    modules = [ (import ../../modules/system/storage/keep.nix ../storage/keep) ];
  };
  accepts =
    state:
    let
      machine = kept.extendModules {
        modules = [
          {
            preservation.preserveAt."/persist".users.alice = state;
            home-manager.users.alice.home.file.".config/generated/settings".text = "ok";
          }
        ];
      };
    in
    (builtins.tryEval machine.config.environment.etc."stark/home-state.json".text).success;
  conflict = kept.extendModules {
    modules = [ { home-manager.users.alice.home.file.".config/keep-test/generated".text = "ok"; } ];
  };
in
assert !(builtins.tryEval conflict.config.environment.etc."stark/home-state.json".text).success;
assert accepts { files = [ { file = ".config/generated/settings.local"; } ]; };
assert accepts { directories = [ { directory = ".config/generated"; } ]; };
assert
  !(accepts {
    directories = [
      {
        directory = ".config/linked";
        how = "symlink";
      }
    ];
  });
assert lib.all (directory: !accepts { directories = [ { inherit directory; } ]; }) [
  ".config/generated/settings"
  ".config/generated/settings/child"
];
assert lib.all (file: !accepts { files = [ { inherit file; } ]; }) [
  "Downloads"
  ".config/../.ssh"
  ".config/keep-test/history.db"
  ".config/keep-file"
  ".config/generated/settings"
  ".config/generated/settings/child"
  ".config/generated"
];
pkgs.emptyFile
