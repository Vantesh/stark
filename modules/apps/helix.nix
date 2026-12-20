let
  editor = "hx";
in
{
  flake.modules.homeManager.helix =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      imports = [ ./nixd.nix ];
      persist.directories = [ "${config.xdg.configHome}/helix" ];
      home.sessionVariables = {
        EDITOR = editor;
        SUDO_EDITOR = editor;
      };

      programs.television.settings.shell_integration.channel_triggers.git-repos =
        lib.mkIf config.programs.television.enable
          [ editor ];
      programs.helix = {
        enable = true;
        extraPackages = with pkgs; [
          stylua
          lua-language-server
          vscode-langservers-extracted
        ];
        settings = {
          editor = {
            bufferline = "multiple";
            color-modes = true;
            completion-replace = true;
            completion-timeout = 100;
            completion-trigger-len = 1;
            file-picker.hidden = false;
            popup-border = "all";
            cursor-shape.insert = "bar";
            indent-guides.render = true;
            inline-diagnostics.cursor-line = "warning";
            statusline = {
              left = [
                "mode"
                "separator"
                "file-base-name"
                "file-modification-indicator"
                "read-only-indicator"
                "spacer"
                "version-control"
                "spacer"
                "diagnostics"
                "spinner"
              ];
              right = [ ];
              separator = "";
              mode = {
                normal = "  NORMAL";
                insert = "  INSERT";
                select = "󰒉  SELECT";
              };
            };
          };
          keys.normal = {
            C-n = "file_explorer";
            tab = "goto_next_buffer";
            S-tab = "goto_previous_buffer";
            space.x = ":buffer-close";
            "+" = {
              g = ":sh git status --short --branch";
              d = ":sh git diff --stat HEAD";
              w = ":toggle soft-wrap.enable";
              i = ":toggle lsp.display-inlay-hints";
            };
          };
        };
        languages.language = [
          {
            name = "nix";
            language-servers = [ "nixd" ];
            formatter.command = "nixfmt";
            auto-format = true;
          }
          {
            name = "lua";
            formatter = {
              command = "stylua";
              args = [ "-" ];
            };
            auto-format = true;
          }
        ];
      };
    };

  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      ...
    }:
    lib.mkIf config.programs.helix.enable {
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "application/json"
        "application/toml"
        "application/x-sh"
        "application/xml"
        "application/yaml"
        "text/plain"
        "text/x-awk"
        "text/x-gawk"
        "text/x-log"
        "text/x-nawk"
        "text/x-nix"
        "text/x-python"
        "text/x-sed"
        "text/x-shellscript"
      ] (_: "Helix.desktop");
      noctaliaOutputs = [ "${config.xdg.configHome}/helix/themes/noctalia.toml" ];

      programs = {
        kitty.keybindings."kitty_mod+alt+h" =
          "launch --type=overlay --cwd=current --stdin-source=@screen_scrollback ${editor}";
        noctalia.settings.theme.templates.builtin_ids = lib.mkBefore [ "helix" ];
        helix = {
          settings.theme = "glass";
          themes.glass =
            let
              # Helix uses one separator color for every mode.
              badge = {
                fg = "onPrimary";
                bg = "primary";
                modifiers = [ "bold" ];
              };
            in
            {
              inherits = "noctalia";
              "ui.background" = "primary";
              "ui.help" = "primary";
              "ui.menu" = "primary";
              "ui.popup" = "primary";
              "ui.statusline" = "onSurface";
              "ui.statusline.inactive" = "onSurfaceVariant";
              "ui.statusline.normal" = badge;
              "ui.statusline.insert" = badge;
              "ui.statusline.select" = badge;
              "ui.statusline.separator" = "primary";
            };
        };
      };
    };
}
