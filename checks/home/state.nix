{
  config,
  host,
  minimal,
  lib,
  pkgs,
}:
let
  policy = cfg: builtins.fromJSON cfg.environment.etc."stark/home-state.json".text;
  disabled = policy config;
  minimalPolicy = policy minimal.config;
  shell = minimal.extendModules {
    modules = [
      ({ profiles, ... }: {
        imports = [ profiles.shell ];
        stark.user = "bob";
        networking.hostName = lib.mkForce "renamed";
      })
    ];
  };
  session = shell.config.home-manager.users.bob.home.sessionVariables;
  kept = minimal.extendModules {
    modules = [ (import ../../flake/keep.nix ../storage/keep) ];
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
in
assert builtins.elem ".ssh" minimalPolicy.directories;
assert builtins.elem ".config/keep-file" (policy kept.config).files;
assert lib.any (
  f: f.file == "/home/alice/.config/keep-file" && owns "0400" f
) kept.config.preservation.preserveAt."/persist".users.alice.files;
assert minimalPolicy.cache == ".cache";
assert (import ../../installer/target.nix "/dev/vda" "/mnt" 8 minimal).checkout == "Projects/stark";
assert builtins.elem "Projects" minimalPolicy.directories;
assert builtins.elem ".config/probe/settings" (policy host.config).generated;
assert !(builtins.elem ".config/probe/settings" disabled.generated);
assert builtins.elem ".config/kdeglobals" disabled.shared;
assert !(builtins.elem ".config/kdeglobals" disabled.templates);
assert !(builtins.elem ".config/kdeglobals" disabled.files);
assert
  (policy host.config).roots == [
    ".config"
    ".local/share"
    ".local/state"
  ];
assert (policy shell.config).home == "/home/bob";
assert shell.config.fileSystems."/boot".device == minimal.config.fileSystems."/boot".device;
assert
  shell.config.boot.initrd.luks.devices.cryptroot.device
  == minimal.config.boot.initrd.luks.devices.cryptroot.device;
assert session.XDG_PROJECTS_DIR == "/persist/home/bob/Projects";
assert session.NH_OS_FLAKE == "/persist/home/bob/Projects/stark";
assert lib.any (
  d: d.directory == "/home/alice/.local/share/probe" && owns "0700" d
) user.directories;
assert lib.any (f: f.file == "/home/alice/.local/state/probe-token" && owns "0600" f) user.files;
assert !(builtins.elem ".local/share/probe" disabled.directories);
assert !(builtins.elem ".local/state/probe-token" disabled.files);
assert lib.all rejects [
  "/home/alice/Downloads"
  "/home/alice/.config/../.ssh"
  "/home/alice/.local/share/probe/history.db"
  "/home/alice/.local/state/probe-token"
];
builtins.seq host.config.system.build.toplevel.drvPath (
  builtins.seq shell.config.system.build.toplevel.drvPath pkgs.emptyFile
)
