{ lib, ... }:
let
  inherit (import ./floating.nix) size centeredFloat;
  rule =
    name: match: effects:
    { inherit name match; } // effects;

  authClasses = [
    "(org\\.gnupg\\.)?pinentry.*"
    "polkit-gnome-authentication-agent-1"
    "(org\\.kde\\.)?polkit-kde-authentication-agent-1"
    "(org\\.hyprland\\.)?hyprpolkitagent"
    "gcr-prompter"
  ];
  layerRules = [
    {
      name = "noctalia";
      match.namespace = "^noctalia-(bar-.+|notification|dock|panel|attached-panel|osd|window-switcher)$";
      no_anim = true;
      ignore_alpha = 0.5;
      blur = true;
      blur_popups = true;
    }
  ];

  windowRules = [
    (rule "laptop-scrolling-width" { workspace = "10"; } { scrolling_width = 1.0; })
    (rule "suppress-maximize" { class = ".*"; } { suppress_event = "maximize"; })
    (rule "no-shadow-tiled" { float = false; } { no_shadow = true; })
    (rule "center-wayland-floats" {
      float = true;
      xwayland = false;
    } { center = true; })
    (rule "single-tiled-border" {
      float = false;
      workspace = "s[false]w[tv1]";
    } { border_size = 2; })
    (rule "xwayland-popups"
      {
        xwayland = true;
        title = "^(win[0-9]+)$";
      }
      {
        no_dim = true;
        no_shadow = true;
        rounding = 10;
      }
    )

    (rule "immediate-wine-exe" { title = ".*\\.exe"; } { immediate = true; })
    (rule "immediate-minecraft" { title = ".*minecraft.*"; } { immediate = true; })
    (rule "immediate-steam-app" { class = "^(steam_app_.*)$"; } { immediate = true; })
    (rule "youtube-opacity" { title = ".*(YouTube).*"; } { opacity = "1.0 override"; })

    (centeredFloat "nvidia-settings" { class = "^nvidia-settings$"; } "0.7" "0.7")
    (centeredFloat "float-small" { class = "^(udiskie)$"; } "0.3" "0.4")
    (centeredFloat "confirmation-dialogs" {
      title = "^(.*File Already Exists.*|.*Confirm to replace files.*|.*Confirm to delete files.*|Rename.*|Delete.*|Move to Trash.*|.*Confirmation.*|.*Warning.*|.*Error.*)$";
    } "0.2" "0.15")
    (centeredFloat "font-picker" { title = "^Pick a Font$"; } "0.4" "0.4")
    (centeredFloat "noctalia-settings" { class = "^dev\\.noctalia\\.Noctalia$"; } "0.5625" "0.85")

    (rule "authentication-prompts" { class = "^(${lib.concatStringsSep "|" authClasses})$"; } {
      float = true;
      center = true;
      pin = true;
      stay_focused = true;
      no_screen_share = true;
    })
    (rule "polkit-authenticate"
      {
        class = "^polkit-.*$";
        title = "^([Aa]uthenticate)$";
      }
      {
        stay_focused = true;
        no_screen_share = true;
      }
    )
    (rule "fix-xwayland-drags" {
      class = "^$";
      title = "^$";
      xwayland = true;
      float = true;
      fullscreen = false;
      pin = false;
    } { no_focus = true; })
    (rule "share-picker" { class = "^hyprland-share-picker$"; } {
      float = true;
      center = true;
      pin = true;
      size = size "0.4" "0.5";
    })
    (rule "picture-in-picture"
      {
        title = "^([Pp]icture[-\\s]?[Ii]n[-\\s]?[Pp]icture)(.*)$";
      }
      {
        float = true;
        keep_aspect_ratio = true;
        move = [
          "monitor_w*0.73"
          "monitor_h*0.72"
        ];
        size = size "0.25" "0.25";
        pin = true;
      }
    )
  ];
in
{
  flake.modules.homeManager.desktop = {
    wayland.windowManager.hyprland.settings = {
      layer_rule = layerRules;
      window_rule = lib.mkMerge [
        (lib.mkBefore windowRules)
        # Override app-specific focus and opacity only while Show Desktop hides a window.
        (lib.mkAfter [
          (rule "show-desktop-hidden" { tag = "show-desktop-hidden"; } {
            opacity = "0.0 override 0.0 override 0.0 override";
            no_focus = true;
            stay_focused = false;
            no_shadow = true;
            no_blur = true;
          })
        ])
      ];
    };
  };
}
