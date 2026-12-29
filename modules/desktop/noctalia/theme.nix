{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (config.xdg) cacheHome configHome dataHome;
  inherit (config.fonts.fontconfig.defaultFonts) sansSerif;
  templates = config.programs.noctalia.settings.theme.templates;
  # The packaged manifest is available at build time, not during evaluation.
  builtinOutputs = {
    gtk3 = "${configHome}/gtk-3.0/noctalia.css";
    gtk4 = "${configHome}/gtk-4.0/noctalia.css";
    kcolorscheme = "${dataHome}/color-schemes/noctalia.colors";
    helix = "${configHome}/helix/themes/noctalia.toml";
    luciole = "${configHome}/luciole/colors.toml";
    umbriel = "${configHome}/umbriel/noctalia.toml";
  };
  userOutput =
    template:
    assert
      lib.hasPrefix "$XDG_CONFIG_HOME/" template.output_path
      || throw "Expected a Noctalia user template under $XDG_CONFIG_HOME: ${template.output_path}";
    "${configHome}/${lib.removePrefix "$XDG_CONFIG_HOME/" template.output_path}";
  noctaliaOutputs =
    map userOutput (builtins.attrValues templates.user)
    ++ map (id: builtinOutputs.${id}) templates.builtin_ids
    ++ lib.optional (templates.user ? avatar) "${configHome}/noctalia/stark-avatar.toml";
  # Noctalia changes the color scheme, not the other KDE preferences.
  noctaliaShared = [ "${configHome}/kdeglobals" ];
  relativeTargets = map (lib.removePrefix "${config.home.homeDirectory}/") (
    noctaliaOutputs ++ noctaliaShared ++ [ "${cacheHome}/noctalia" ]
  );
in
{
  lib.stark = {
    templateFiles = noctaliaOutputs;
    sharedFiles = noctaliaShared;
  };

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
    shell.font_family = builtins.head sansSerif;
    theme = {
      source = "wallpaper";
      terminal_colors = "standard";

      templates.builtin_ids = [
        "gtk3"
        "gtk4"
        "kcolorscheme"
        "umbriel"
      ];
    };

    wallpaper = {
      transition = [ "wipe" ];
      transition_duration = 400;
      directory = toString (pkgs.callPackage ../../../assets { }).wallpapers;
      fill_mode = "fit";
      automation = {
        enabled = true;
        interval_seconds = 86400;
      };
    };
  };
}
