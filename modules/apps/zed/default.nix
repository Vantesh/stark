let
  inherit (import ../../desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules.homeManager.zed =
    {
      config,
      lib,
      osConfig,
      ...
    }:
    let
      editor = "zeditor";
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif monospace;
    in
    {
      imports = [ ../nixd.nix ];
      persist.directories = [
        "${config.xdg.configHome}/zed"
        "${config.xdg.dataHome}/zed"
      ];
      programs = {
        zed-editor = {
          enable = true;
          extensions = [ "nix" ];
          userSettings = lib.recursiveUpdate (lib.importJSON ./settings.json) {
            ui_font_family = lib.mkIf (sansSerif != [ ]) (builtins.head sansSerif);
            buffer_font_family = lib.mkIf (monospace != [ ]) (builtins.head monospace);
            markdown_preview.code_font_family = lib.mkIf (monospace != [ ]) (builtins.head monospace);
            lsp.lua-language-server.settings.Lua.workspace.library = [
              "${osConfig.programs.hyprland.package}/share/hypr/stubs"
            ];
          };
        };
        fish.shellAliases.code = editor;
        television.settings.shell_integration.channel_triggers.git-repos =
          lib.mkIf config.programs.television.enable
            [ "code" ];
        kitty.keybindings."kitty_mod+j" = "launch --type=background --cwd=current ${editor} .";
        noctalia.settings.theme.templates.community_ids = lib.mkAfter [ "zed" ];
      };
      home.sessionVariables.VISUAL = "${editor} --wait";
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "application/typescript"
        "text/css"
        "text/csv"
        "text/javascript"
        "text/rust"
        "text/tab-separated-values"
        "text/x-c++hdr"
        "text/x-c++src"
        "text/x-chdr"
        "text/x-csrc"
        "text/x-go"
        "text/x-gradle"
        "text/x-java"
        "x-scheme-handler/zed"
      ] (_: "dev.zed.Zed.desktop");
      desktop.bindings."Super+C" = {
        command = editor;
        description = "Open code editor";
      };
      wayland.windowManager.hyprland.settings.window_rule = [
        (centeredFloat "zed-settings" {
          class = "^(dev\\.zed\\.Zed)$";
          title = "^(Zed — Settings)";
        } "0.7" "0.7")
      ];
      noctaliaOutputs = [ "${config.xdg.configHome}/zed/themes/noctalia.json" ];
    };
}
