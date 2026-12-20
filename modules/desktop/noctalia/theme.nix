{
  flake.modules.homeManager.desktop =
    {
      config,
      osConfig,
      lib,
      ...
    }:
    let
      noctalia = osConfig.programs.noctalia.package;
      # Paths Noctalia writes at runtime. Home Manager must never own them.
      inherit (config.xdg) cacheHome configHome dataHome;
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif;
      localTemplates = config.programs.noctalia.settings.theme.templates.user;
      localOutput =
        template:
        builtins.replaceStrings
          [ "$XDG_CONFIG_HOME/" "$XDG_DATA_HOME/" "$XDG_CACHE_HOME/" "~/" ]
          [ "${configHome}/" "${dataHome}/" "${cacheHome}/" "${config.home.homeDirectory}/" ]
          template.output_path;
      generatedFiles = map localOutput (builtins.attrValues localTemplates) ++ [
        "${configHome}/gtk-3.0/noctalia.css"
        "${configHome}/gtk-4.0/noctalia.css"
        "${configHome}/hypr/hyprtoolkit.conf"
        "${dataHome}/color-schemes/noctalia.colors"
      ];
      relativeTargets = map (lib.removePrefix "${config.home.homeDirectory}/") config.noctaliaOutputs;
    in
    {
      options.noctaliaOutputs = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        internal = true;
      };
      config = {
        noctaliaOutputs = generatedFiles ++ [ "${cacheHome}/noctalia" ];

        home.extraBuilderCommands = ''
          for target in ${lib.escapeShellArgs relativeTargets}; do
            file="$out/home-files/$target"
            while [[ "$file" != "$out/home-files" ]]; do
              if [[ -L "$file" || -f "$file" || ( "$file" == "$out/home-files/$target" && -d "$file" ) ]]; then
                echo "Home Manager conflicts with Noctalia output: $target" >&2
                exit 1
              fi
              file="''${file%/*}"
            done
          done
        '';

        programs.noctalia.settings = {
          shell.font_family = lib.mkIf (sansSerif != [ ]) (builtins.head sansSerif);
          theme = {
            source = "wallpaper";
            terminal_colors = "standard";

            templates = {
              builtin_ids = [
                "gtk3"
                "gtk4"
                "kcolorscheme"
              ];
              community_ids = lib.mkBefore [ "hyprtoolkit" ];
              user = {
                hyprland-lua = {
                  # Home Manager owns the loader; refresh only the colors.
                  input_path = "${noctalia}/share/noctalia/assets/templates/hyprland/hyprland.lua";
                  output_path = "$XDG_CONFIG_HOME/hypr/noctalia.lua";
                  post_hook = "hyprctl eval 'apply_noctalia_theme()'";
                };
              };
            };
          };

          wallpaper = {
            transition = [ "wipe" ];
            directory = "${config.xdg.userDirs.pictures}/Wallpapers";
            fill_mode = "fit";
            automation = {
              enabled = true;
              interval_seconds = 86400;
            };
          };
        };
      };
    };
}
