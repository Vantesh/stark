{ mimeDefaults, ... }:
{
  flake.modules.homeManager.helix =
    { config, pkgs, ... }:
    {
      imports = [ ./_nixd.nix ];
      persist.directories = [ "${config.xdg.configHome}/helix" ];
      home.sessionVariables = {
        EDITOR = "hx";
        SUDO_EDITOR = "hx";
      };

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
      appEnabled,
      lib,
      osConfig,
      ...
    }:
    lib.mkIf (appEnabled "helix") {
      xdg.mimeApps.defaultApplications = mimeDefaults "terminalEditor" "Helix.desktop";
      xdg.configFile."kitty/kitty.conf".text = lib.mkBefore ''
        map kitty_mod+alt+h launch --type=overlay --cwd=current --stdin-source=@screen_scrollback hx
      '';

      programs.noctalia.settings.theme.templates.user.helix = {
        input_path = "${osConfig.programs.noctalia.package}/share/noctalia/assets/templates/helix/helix.toml";
        output_path = "$XDG_CONFIG_HOME/helix/themes/noctalia.toml";
        # Noctalia's built-in hook misses the Nix-wrapped process.
        post_hook = ''pkill -USR1 -u "$USER" -x '(hx|\.hx-wrapped)' || true'';
      };

      programs.helix = {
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
}
