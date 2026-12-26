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
    files:
    let
      machine = kept.extendModules {
        modules = [
          {
            preservation.preserveAt."/persist".users.alice.files = files;
            home-manager.users.alice.home.file.".config/keep-test/generated".text = "ok";
            home-manager.users.alice.home.file.".config/generated/settings".text = "ok";
          }
        ];
      };
    in
    (builtins.tryEval machine.config.environment.etc."stark/home-state.json".text).success;
in
assert accepts [ { file = ".config/generated/settings.local"; } ];
assert lib.all (file: !accepts [ { inherit file; } ]) [
  "Downloads"
  ".config/../.ssh"
  ".config/keep-test/history.db"
  ".config/keep-file"
  ".config/generated/settings"
  ".config/generated/settings/child"
  ".config/generated"
];
pkgs.emptyFile
