{ lib, ... }:
let
  bitwarden = "brave-nngceckbapebfimnlniiiahkandclblb-";
  centeredFloat = appId: width: height: {
    match.app_id = "^${appId}$";
    default_floating = true;
    default_maximize = false;
    default_floating_size = { inherit width height; };
    default_position = {
      anchor = "center";
      x = 0;
      y = 0;
    };
  };
  floatingApps = lib.concatStringsSep "|" [
    "dev\\.noctalia\\.luciole(-chooser|\\.terminal)?"
    "dev\\.noctalia\\.Noctalia"
    "stark\\.(FloatingTerm|SystemUpdate)"
    "org\\.qbittorrent\\.qBittorrent"
    "imv"
    "mpv"
  ];
  authPrompts = lib.concatStringsSep "|" [
    "(org\\.gnupg\\.)?pinentry.*"
    "(org\\.kde\\.)?polkit-.*"
  ];
in
{
  desktop.umbriel.window_rule = [
    {
      opacity = 0.94;
      blur = true;
      blur_optimized = true;
      blur_popups = true;
    }
    {
      match.app_id = "^(brave-browser|mpv)$";
      opacity = 1.0;
      blur = false;
    }
    {
      match.is_alone = true;
      default_maximize = true;
    }
    {
      match.title = "^Picture[- ]in[- ]Picture$";
      default_floating = true;
      default_maximize = false;
      default_position = {
        anchor = "bottom_right";
        x = 20;
        y = 20;
      };
    }
    (centeredFloat "(${floatingApps})" 0.75 0.8)
    (centeredFloat "${bitwarden}Default" 0.3 0.6)
    {
      match.app_id = "^(${authPrompts})$";
      default_pinned = true;
      default_focused = true;
      block_capture = true;
    }
    {
      match.app_id = "^(${bitwarden}.+|gcr-prompter)$";
      block_capture = true;
    }
    {
      match.app_id = "^dev\\.noctalia\\.Noctalia$";
      blur_optimized = false;
    }
  ];
  desktop.umbriel.layer_rule = [
    {
      match.namespace = "^noctalia-(bar-.+|desktop-widget-.+|notification|dock|panel|attached-panel|osd|window-switcher)$";
      blur = true;
      blur_ignore_alpha = 0.6;
      blur_popups = true;
    }
    {
      match.namespace = "^noctalia-(notification|dock|panel|attached-panel|osd|window-switcher)$";
      blur_optimized = false;
    }
  ];
}
