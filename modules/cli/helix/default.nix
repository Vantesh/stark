{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/helix";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      osConfig,
      config,
      lib,
      pkgs,
      ...
    }:
    let
      editor = "hx";
    in
    {
      imports = [
        ../nix-tools.nix
      ]
      ++ lib.optional osConfig.programs.umbriel.enable {
        xdg.mimeApps.defaultApplications = lib.genAttrs [
          "application/json"
          "application/toml"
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

        programs = {
          kitty.keybindings."kitty_mod+alt+h" =
            "launch --type=overlay --cwd=current --stdin-source=@screen_scrollback ${editor}";
          noctalia.settings.theme.templates.builtin_ids = [ "helix" ];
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
        settings = lib.importTOML ./config.toml;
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
}
