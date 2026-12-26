{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/zed";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/zed";
      mode = "0700";
    }
  ];
  programs.nix-ld.enable = true;
  home-manager.users.${identity.login} =
    {
      pins,
      config,
      lib,
      pkgs,
      ...
    }:
    let
      editor = "zeditor";
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif monospace;
      path = "${config.xdg.configHome}/zed/settings.json";
      settings = lib.recursiveUpdate (lib.importJSON ./settings.json) {
        auto_install_extensions.nix = true;
        ui_font_family = builtins.head sansSerif;
        buffer_font_family = builtins.head monospace;
        markdown_preview.code_font_family = builtins.head monospace;
      };
      staticSettings = (pkgs.formats.json { }).generate "zed-user-settings" settings;
      json5 = pkgs.python3Packages.toPythonApplication pkgs.python3Packages.json5;
    in
    {
      imports = [ ../../cli/nix-tools.nix ];
      # Skip two Python JSON5 parses and a rewrite when the managed keys already match.
      home.activation.starkZedSettings = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
        if [[ ! -f ${lib.escapeShellArg path} ]] || ! ${lib.getExe pkgs.jq} -es --slurpfile defaults ${staticSettings} \
          'length == 1 and (.[0] * $defaults[0] == .[0])' ${lib.escapeShellArg path} >/dev/null 2>&1; then
          ${lib.hm.generators.mkImpureConfigMerger {
            inherit pkgs path staticSettings;
            format = "json";
            empty = "{}";
            jqOperation = "$dynamic * $static";
            reader = "${lib.getExe json5} --as-json";
          }}
        fi
      '';
      programs = {
        zed-editor.enable = true;
        fish.shellAliases.code = editor;
        television.settings.shell_integration.channel_triggers.git-repos =
          lib.mkIf config.programs.television.enable
            [ "code" ];
        kitty.keybindings."kitty_mod+j" = "launch --type=background --cwd=current ${editor} .";
        noctalia.settings.theme.templates.user.zed = {
          input_path = "${pins.noctaliaTemplates}/zed/zed.json";
          output_path = "$XDG_CONFIG_HOME/zed/themes/noctalia.json";
        };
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
      desktop.bindings."Super+C" = editor;
    };
}
