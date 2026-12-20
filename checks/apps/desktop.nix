{
  enabled,
  config,
  lib,
  pkgs,
}:
let
  home = enabled.config.home-manager.users.alice;
  disabled = config.home-manager.users.alice;
  defaults = home.xdg.mimeApps.defaultApplications;
  collision = enabled.extendModules {
    modules = [
      {
        home-manager.users.alice.desktop.bindings."SUPER+f17" = {
          command = "false";
          description = "Conflicts with the probe";
        };
      }
    ];
  };
  ports =
    cfg: with cfg.networking.firewall; [
      allowedTCPPorts
      allowedUDPPorts
    ];
  inherit (enabled.config) apps;
in
{
  desktop =
    assert lib.all (apps: builtins.length apps == 1) (builtins.attrValues defaults);
    assert defaults ? "application/x-stark-probe";
    assert !(disabled.xdg.mimeApps.defaultApplications ? "application/x-stark-probe");
    assert home.desktop.bindings ? "Super+F17";
    assert !(disabled.desktop.bindings ? "Super+F17");
    assert builtins.elem home.xdg.terminal-exec.package home.home.packages;
    assert lib.any (
      a: !a.assertion && lib.hasPrefix "Duplicate Hyprland shortcuts:" a.message
    ) collision.config.home-manager.users.alice.assertions;
    pkgs.emptyFile;
}
// lib.optionalAttrs (apps ? localsend) {
  localsend-firewall =
    assert lib.all (builtins.elem 53317) (ports enabled.config);
    assert !lib.any (builtins.elem 53317) (ports config);
    pkgs.emptyFile;
}
// lib.optionalAttrs (apps ? btop) {
  btop-launcher =
    let
      commands = map (b: b.command) (builtins.attrValues home.desktop.bindings);
      launcher = lib.findFirst (lib.hasSuffix " btop") (throw "No btop shortcut") commands;
    in
    assert builtins.elem home.programs.btop.package home.home.packages;
    pkgs.runCommand "desktop-launcher"
      {
        nativeBuildInputs = [
          home.xdg.terminal-exec.package
          home.programs.kitty.package
          home.programs.btop.package
        ];
      }
      ''
        export HOME="$PWD" XDG_CONFIG_HOME="$PWD" XDG_DATA_DIRS=${home.programs.kitty.package}/share
        cp ${home.xdg.configFile."xdg-terminals.list".source} xdg-terminals.list
        xdg-terminal-exec() { command xdg-terminal-exec --print-cmd "$@"; }
        btop --version
        test "$(${launcher})" = \
          $'kitty\n--class\nstark.FloatingTerm\n--\nbtop'
        touch "$out"
      '';
}
