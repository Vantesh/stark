{
  config,
  host,
  mkHost,
  lib,
  pkgs,
}:
let
  policy = cfg: builtins.fromJSON cfg.environment.etc."stark/home-state.json".text;
  inspection = cfg: builtins.fromJSON cfg.environment.etc."stark/home-preview.json".text;
  disabled = (policy config).users.alice;
  minimal = mkHost "minimal" [
    ({ profiles, ... }: {
      imports = [ profiles.storage ];
      stark.user = "bob";
      system.stateVersion = lib.trivial.release;
    })
  ];
  shell = minimal.extendModules {
    modules = [ ({ profiles, ... }: { imports = [ profiles.shell ]; }) ];
  };
  user = host.config.preservation.preserveAt."/persist".users.alice;
  owns = mode: entry: entry.user == "alice" && entry.group == "users" && entry.mode == mode;
  rejects =
    path:
    let
      invalid = host.extendModules {
        modules = [ { home-manager.users.alice.persist.files = [ path ]; } ];
      };
    in
    !(builtins.tryEval (policy invalid.config)).success;
  acceptsRoot =
    name:
    let
      candidate = shell.extendModules {
        modules = [ { home-manager.users.bob.xdg.dataHome = "/home/bob/${name}"; } ];
      };
    in
    (builtins.tryEval (inspection candidate.config)).success;
in
assert (policy minimal.config).users == { };
assert (inspection minimal.config) == { };
assert acceptsRoot ".cache2";
assert
  !lib.any acceptsRoot [
    ".config"
    ".local"
    ".cache/data"
    "Projects"
    "Projects/stark"
    "Projects/stark/data"
  ];
assert builtins.elem ".config/probe/settings" (inspection host.config).generated;
assert !(builtins.elem ".config/probe/settings" (inspection config).generated);
assert
  (inspection host.config).roots == [
    ".config"
    ".data"
    ".local/state"
  ];
assert (policy shell.config).users.bob.home == "/home/bob";
assert lib.any (d: d.directory == "/home/alice/.data/probe" && owns "0700" d) user.directories;
assert lib.any (f: f.file == "/home/alice/.local/state/probe-token" && owns "0600" f) user.files;
assert !lib.any (d: d.directory == ".data/probe") disabled.directories;
assert !lib.any (f: f.file == ".local/state/probe-token") disabled.files;
assert lib.all rejects [
  "/home/alice/Downloads"
  "/home/alice/.data/probe"
  "/home/alice/.config/../.ssh"
  "/home/alice/.data/probe/history.db"
  "/home/alice/.local/state/probe-token"
];
builtins.seq host.config.system.build.toplevel.drvPath (
  builtins.seq shell.config.system.build.toplevel.drvPath (
    pkgs.runCommand "home-state" { } "touch $out"
  )
)
