{
  flake.modules.homeManager.desktop =
    {
      lib,
      config,
      ...
    }:
    let
      inherit (lib.generators) mkLuaInline toLua;
      bindWith = flags: key: action: description: {
        _args = [
          key
          (mkLuaInline action)
          (flags // { inherit description; })
        ];
      };
      bind = bindWith { };
      repeatKey = bindWith { repeating = true; };
      drag = bindWith { mouse = true; };
      dispatch = name: args: "hl.dsp.${name}(${toLua { } args})";
      launch = command: dispatch "exec_cmd" "uwsm-app -- ${command}";
      appBindings = lib.mapAttrsToList (
        chord: binding:
        let
          key = lib.toUpper (lib.replaceStrings [ "+" ] [ " + " ] chord);
        in
        bind key (launch binding.command) binding.description
      ) config.desktop.bindings;
      layout = name: message: ''runtime.layout_msg("${name}", "${message}")'';
      scroll = layout "scrolling";
      fullscreen =
        mode:
        dispatch "window.fullscreen" {
          inherit mode;
          action = "toggle";
        };
      desktop = ''require("show_desktop").toggle'';
      gesture =
        fingers: direction: mods: action:
        { inherit fingers direction action; } // lib.optionalAttrs (mods != null) { inherit mods; };

      arrow =
        direction: x: y:
        let
          key = lib.toUpper direction;
          target.direction = builtins.substring 0 1 direction;
          resize = {
            inherit x y;
            relative = true;
          };
        in
        [
          (bind "SUPER + ${key}" (dispatch "focus" target) "Move focus ${direction}")
          (bind "SUPER + SHIFT + ${key}" (dispatch "window.move" target) "Move window ${direction}")
          (repeatKey "SUPER + ALT + ${key}" (dispatch "window.resize" resize) "Resize window ${direction}")
        ];

      workspaces = lib.concatMap (
        id:
        let
          workspace = toString id;
          key = if id == 10 then "0" else workspace;
        in
        [
          (bind "SUPER + ${key}" (dispatch "focus" { inherit workspace; }) "Switch to workspace ${workspace}")
          (bind "SUPER + SHIFT + ${key}" (dispatch "window.move" {
            inherit workspace;
          }) "Move window to workspace ${workspace}")
          (bind "SUPER + ALT + ${key}" (dispatch "window.move" {
            inherit workspace;
            follow = false;
          }) "Move to workspace ${workspace} (silent)")
        ]
      ) (lib.range 1 10);

      noctalia =
        flags: key: command:
        bindWith flags key (launch "noctalia msg ${command}");
      shell = noctalia { };
      hardware = noctalia {
        locked = true;
        repeating = true;
      };
      media = noctalia { locked = true; };
      shellBindings = [
        (shell "SUPER + SPACE" "panel-toggle launcher" "Open app launcher")
        (shell "ALT + SPACE" "panel-toggle launcher" "Open app launcher")
        (shell "SUPER + SHIFT + SPACE" "panel-toggle control-center" "Open control center")
        (shell "SUPER + N" "panel-toggle noctalia/notes:panel" "Open notes")
        (shell "SUPER + comma" "panel-toggle launcher /emo " "Open emoji picker")
        (shell "SUPER + V" "panel-toggle clipboard" "Open clipboard manager")
        (shell "SUPER + W" "panel-toggle wallpaper" "Open wallpaper picker")
        (shell "SUPER + TAB" "window-switcher hold" "Open window switcher")
        (shell "SUPER + SHIFT + DELETE" "session logout" "Logout")
        (shell "XF86PowerOff" "panel-toggle session" "Open power menu")
        (shell "SUPER + Escape" "panel-toggle session" "Open session menu")
        (shell "SUPER + SHIFT + I" "caffeine-toggle" "Toggle idle inhibitor")
        (shell "SUPER + SHIFT + N" "nightlight-force-toggle" "Toggle forced night light")
        (shell "SUPER + slash" "settings-open" "Open Noctalia settings")

        (shell "Print" "screenshot-region" "Screenshot region")
        (shell "SUPER + S" "screenshot-region" "Screenshot region")
        (shell "SUPER + Print" "screenshot-fullscreen" "Screenshot focused monitor")
        (shell "CTRL + Print" "screenshot-fullscreen pick" "Pick monitor to screenshot")
        (shell "SHIFT + Print" "screenshot-fullscreen all" "Screenshot all monitors")
        (shell "ALT + Print" "screenshot-annotate" "Freeze screen and annotate screenshot")
        (shell "SUPER + SHIFT + S" "screenshot-annotate" "Freeze screen and annotate screenshot")
        (shell "SUPER + G" "plugin noctalia/screen_recorder:service all toggle" "Toggle screen recorder")

        (hardware "XF86MonBrightnessUp" "brightness-up current 5" "Increase brightness")
        (hardware "XF86MonBrightnessDown" "brightness-down current 5" "Decrease brightness")
        (hardware "XF86AudioRaiseVolume" "volume-up 5" "Increase volume")
        (hardware "XF86AudioLowerVolume" "volume-down 5" "Decrease volume")
        (hardware "XF86AudioMute" "volume-mute" "Toggle audio mute")
        (hardware "XF86AudioMicMute" "mic-mute" "Toggle microphone mute")
        (media "XF86AudioNext" "media next" "Next media track")
        (media "XF86AudioPause" "media toggle" "Pause/play media")
        (media "XF86AudioPlay" "media toggle" "Play media")
        (media "XF86AudioPrev" "media previous" "Previous media track")
        (media "XF86AudioStop" "media stop" "Stop media")
      ]
      ++
        lib.optional (builtins.elem "vantesh/hyprbinds" config.programs.noctalia.settings.plugins.enabled)
          (shell "SUPER + F2" "panel-toggle vantesh/hyprbinds:cheatsheet" "Open keybinds help");
      byKey = builtins.groupBy (
        binding: lib.toUpper (builtins.head binding._args)
      ) config.wayland.windowManager.hyprland.settings.bind;
      duplicates = builtins.attrNames (lib.filterAttrs (_: entries: builtins.length entries > 1) byKey);
    in
    {
      options.desktop.bindings = lib.mkOption {
        description = "Application launch shortcuts keyed by chord, e.g. Super+Shift+Return.";
        default = { };
        type = lib.types.attrsOf (
          lib.types.uniq (
            lib.types.submodule {
              options = {
                command = lib.mkOption { type = lib.types.nonEmptyStr; };
                description = lib.mkOption { type = lib.types.nonEmptyStr; };
              };
            }
          )
        );
      };

      config = {
        assertions = [
          {
            assertion = duplicates == [ ];
            message = "Duplicate Hyprland shortcuts: ${lib.concatStringsSep ", " duplicates}";
          }
        ];
        wayland.windowManager.hyprland.extraLuaFiles.show_desktop = {
          content = ./show_desktop.lua;
          autoLoad = false;
        };
        wayland.windowManager.hyprland.settings = {
          gameMode._var = {
            general = {
              gaps_in = 0;
              gaps_out = 0;
              border_size = 1;
            };
            animations.enabled = false;
            decoration = {
              rounding = 0;
              active_opacity = 1;
              inactive_opacity = 1;
              shadow.enabled = false;
              blur.enabled = false;
            };
          };
          bind = [
            (bind "SUPER + RETURN" (launch "xdg-terminal-exec") "Open terminal")
            (bind "SUPER + L" (launch "loginctl lock-session $XDG_SESSION_ID") "Lock screen")

            (bind "SUPER + CTRL + ALT + LEFT" (dispatch "window.move" {
              monitor = "-1";
            }) "Move window to previous monitor")
            (bind "SUPER + CTRL + ALT + RIGHT" (dispatch "window.move" {
              monitor = "+1";
            }) "Move window to next monitor")
            (bind "SUPER + CTRL + LEFT" (dispatch "window.move" {
              workspace = "r-1";
            }) "Move window to previous workspace")
            (bind "SUPER + CTRL + RIGHT" (dispatch "window.move" {
              workspace = "r+1";
            }) "Move window to next workspace")
            (bind "SUPER + mouse_down" (dispatch "focus" { workspace = "e-1"; }) "Previous workspace (scroll)")
            (bind "SUPER + mouse_up" (dispatch "focus" { workspace = "e+1"; }) "Next workspace (scroll)")

            (bind "SUPER + F" (fullscreen "maximized") "Toggle fake fullscreen")
            (bind "SUPER + SHIFT + F" (fullscreen "fullscreen") "Toggle real fullscreen")
            (bind "SUPER + A" "runtime.toggle_float" "Float active window")
            (bind "SUPER + SHIFT + C" "hl.dsp.window.center()" "Center window")
            (bind "SUPER + Y" "hl.dsp.window.pin()" "Pin floating window")
            (bind "SUPER + D" desktop "Show desktop")
            (bind "SUPER + Q" "hl.dsp.window.close()" "Close active window")
            (bind "SUPER + SHIFT + Q" "hl.dsp.window.kill()" "Force-close active window")
            (drag "SUPER + mouse:272" "hl.dsp.window.drag()" "Hold to move window")
            (drag "SUPER + mouse:273" "hl.dsp.window.resize()" "Hold to resize window")

            (bind "SUPER + J" (layout "dwindle" "togglesplit") "Toggle split direction (dwindle)")
            (bind "SUPER + SHIFT + J" (layout "dwindle" "swapsplit") "Swap split (dwindle)")
            (bind "SUPER + ALT + bracketleft" (scroll "colresize -conf") "Narrow column (scrolling)")
            (bind "SUPER + ALT + bracketright" (scroll "colresize +conf") "Widen column (scrolling)")
            (bind "SUPER + SHIFT + bracketleft" (scroll "move -col") "Scroll columns left (scrolling)")
            (bind "SUPER + SHIFT + bracketright" (scroll "move +col") "Scroll columns right (scrolling)")
            (bind "SUPER + SHIFT + mouse_down" (scroll "move +col") "Scroll columns right (scrolling)")
            (bind "SUPER + SHIFT + mouse_up" (scroll "move -col") "Scroll columns left (scrolling)")
            (bind "SUPER + SHIFT + G" "hl.dsp.group.toggle()" "Toggle window group")
            (bind "SUPER + bracketleft" "hl.dsp.group.prev()" "Previous tab in group")
            (bind "SUPER + bracketright" "hl.dsp.group.next()" "Next tab in group")

            (bind "SUPER + SHIFT + R" "hl.dsp.reload_config()" "Reload Hyprland config")
            (bind "SUPER + F1" "runtime.game_mode(gameMode)" "Toggle game mode")
            (repeatKey "SUPER + equal" "runtime.zoom(1.1)" "Zoom in")
            (repeatKey "SUPER + minus" "runtime.zoom(1 / 1.1)" "Zoom out")
            (repeatKey "SUPER + BackSpace" "runtime.zoom()" "Reset zoom")
          ]
          ++ arrow "left" (-30) 0
          ++ arrow "right" 30 0
          ++ arrow "up" 0 (-30)
          ++ arrow "down" 0 30
          ++ workspaces
          ++ shellBindings
          ++ appBindings;

          gesture = [
            (gesture 4 "down" null (mkLuaInline desktop))
            (gesture 3 "pinch" "CTRL" (mkLuaInline "runtime.toggle_float"))
            (gesture 3 "swipe" "ALT" "resize")
            (gesture 3 "swipe" "CTRL" "move")
            (gesture 4 "up" null (
              mkLuaInline ''function() hl.exec_cmd("uwsm-app -- noctalia msg window-switcher") end''
            ))
          ];
        };
      };
    };
}
