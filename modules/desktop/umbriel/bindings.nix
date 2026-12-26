{
  config,
  lib,
  ...
}:
let
  once = action: {
    inherit action;
    repeat = false;
  };
  shell = command: once "spawn noctalia msg ${command}";
  hardware =
    command: repeat:
    shell command
    // {
      allow_when_locked = true;
      inherit repeat;
    };
  resizeStep = "0.05";
  workspaceKeys = lib.mergeAttrsList (
    map (
      id:
      let
        workspace = toString id;
        key = if id == 10 then "0" else workspace;
      in
      {
        "Super+${key}" = once "workspace-switch ${workspace} --create";
        "Super+Shift+${key}" = once "window-move-to-workspace ${workspace} --create";
      }
    ) (lib.range 1 10)
  );
  groups = {
    Workspaces = workspaceKeys // {
      "Super+Up" = "workspace-previous";
      "Super+Down" = "workspace-next";
      "Super+WheelUp" = "workspace-previous";
      "Super+WheelDown" = "workspace-next";
      "Super+Ctrl+Up" = "window-move-to-workspace-previous";
      "Super+Ctrl+Down" = "window-move-to-workspace-next";
      "Super+Tab" = once "output-focus-next";
      "Super+Shift+Tab" = once "window-move-to-output-next";
      "Super+Ctrl+Tab" = once "workspace-set-layout toggle";
    };
    Applications = lib.mapAttrs (_: command: once "spawn ${command}") config.desktop.bindings;
    Desktop = {
      "Super+F2" = once "cheatsheet-toggle";
      "Super+Return" = once "spawn xdg-terminal-exec";
      "Super+Shift+Return" = once "scratchpad-toggle terminal";
      "Super+Space" = shell "panel-toggle launcher";
      "Super+Shift+Space" = shell "panel-toggle control-center";
      "Super+Comma" = shell "settings-toggle";
      "Super+Escape" = shell "panel-toggle session";
      "Super+L" = shell "session lock";
      "Super+V" = shell "panel-toggle clipboard";
      "Super+W" = shell "panel-toggle wallpaper";
      "Super+N" = shell "panel-toggle noctalia/notes:panel";
    };
    Navigation = {
      "Super+O" = once "overview-toggle";
      "Alt+Tab" = shell "window-switcher hold";
      "Alt+Shift+Tab" = shell "window-switcher hold reverse";
      "Super+Left" = "window-focus-or-output-left";
      "Super+Right" = "window-focus-or-output-right";
      "Super+Shift+T" = once "window-focus-switch-floating";
    };
    Windows = {
      "Super+Q" = once "window-close";
      "Super+P" = once "window-toggle-pinned";
      "Super+T" = once "spawn umbriel msg window-toggle-floating && umbriel msg window-center";
      "Super+F" = once "window-toggle-maximize";
      "Super+Shift+F" = once "window-toggle-fullscreen";
      "Super+Shift+Left" = "window-move-left";
      "Super+Shift+Right" = "window-move-right";
      "Super+Ctrl+Left" = once "window-move-to-output-left";
      "Super+Ctrl+Right" = once "window-move-to-output-right";
      "Super+Shift+Up" = "window-move-up";
      "Super+Shift+Down" = "window-move-down";
    };
    "Size and zoom" = {
      "Super+R" = once "window-cycle-primary-extent";
      "Super+Shift+R" = once "window-cycle-primary-extent-back";
      "Super+Alt+Left" = "window-modify-primary-extent -${resizeStep}";
      "Super+Alt+Right" = "window-modify-primary-extent +${resizeStep}";
      "Super+Alt+Up" = "window-modify-secondary-extent -${resizeStep}";
      "Super+Alt+Down" = "window-modify-secondary-extent +${resizeStep}";

      "Super+Minus" = "zoom-out";
      "Super+Equal" = "zoom-in";
      "Super+BackSpace" = once "zoom-reset";
    };
    Capture = {
      "Super+S" = shell "screenshot-region";
      "Super+Alt+S" = shell "screenshot-window";
      "Super+Ctrl+S" = shell "screenshot-fullscreen";
      "Super+Ctrl+Shift+S" = shell "screenshot-fullscreen all";
      "Super+Shift+S" = shell "screenshot-annotate";
      "Super+Ctrl+A" = shell "annotate";
      "Super+G" = shell "plugin noctalia/screen_recorder:service all toggle";
    };
    Hardware = {
      XF86AudioRaiseVolume = hardware "volume-up" true;
      XF86AudioLowerVolume = hardware "volume-down" true;
      XF86AudioMute = hardware "volume-mute" false;
      XF86AudioMicMute = hardware "mic-mute" false;
      XF86AudioPlay = hardware "media toggle" false;
      XF86AudioNext = hardware "media next" false;
      XF86AudioPrev = hardware "media previous" false;
      XF86MonBrightnessUp = hardware "brightness-up" true;
      XF86MonBrightnessDown = hardware "brightness-down" true;
    };
  };
  keys = lib.mergeAttrsList (builtins.attrValues groups);
  chords = builtins.groupBy lib.toUpper (
    lib.concatMap builtins.attrNames (builtins.attrValues groups)
  );
  duplicates = builtins.attrNames (lib.filterAttrs (_: entries: builtins.length entries > 1) chords);
in
{
  options.desktop.bindings = lib.mkOption {
    description = "Application launch shortcuts keyed by chord, e.g. Super+B.";
    default = { };
    type = lib.types.attrsOf (lib.types.uniq lib.types.nonEmptyStr);
  };

  config = {
    desktop.umbriel.scratchpad = [
      {
        name = "terminal";
        spawn_when_empty = "xdg-terminal-exec --app-id=stark.FloatingTerm";
        capture_launches = false;
        hide_when_empty = true;
      }
    ];

    assertions = [
      {
        assertion = duplicates == [ ];
        message = "Duplicate Umbriel shortcuts: ${lib.concatStringsSep ", " duplicates}";
      }
    ];
    desktop.umbriel = {
      general.show_cheatsheet = false;
      keybinds = keys;
    };
  };
}
