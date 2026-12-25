{
  flake.modules.nixos.desktopPolicy =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      policy = "/etc/brave/policies/managed/noctalia-color.json";
      # Only root writes managed policies. Noctalia supplies one color, never JSON.
      setColor = pkgs.writeShellScript "brave-color" ''
        set -eu
        export LC_ALL=C PATH=${pkgs.coreutils}/bin
        [[ $# == 1 && $1 =~ ^#[0-9a-fA-F]{6}$ ]] || exit 1
        install -d -m 0755 ${dirOf policy}
        tmp=$(mktemp ${policy}.XXXXXX)
        printf '{"BrowserThemeColor":"%s"}\n' "$1" > "$tmp"
        chmod 0644 "$tmp"
        mv -fT "$tmp" ${policy}
      '';
    in
    {
      system.activationScripts.braveColor.text = ''
        if ! ${lib.boolToString config.apps.brave} || [[ ! -O ${policy} ]]; then
          rm -f ${policy}
        fi
      '';
      security.sudo-rs.extraRules = lib.optional config.apps.brave {
        users = [ config.stark.user ];
        runAs = "root";
        commands = [
          {
            command = toString setColor;
            options = [
              "NOPASSWD"
              "NOSETENV"
            ];
          }
        ];
      };
      home-manager.users.${config.stark.user}.programs.noctalia.settings.theme.templates.user.brave =
        lib.mkIf config.apps.brave
          {
            input_path = "${pkgs.writeText "brave-color" "{{ colors.surface.default.hex }}\n"}";
            # Reset with /etc so Noctalia runs the hook even if the palette hasn't changed.
            output_path = "$XDG_CONFIG_HOME/noctalia/brave-color";
            post_hook = ''
              /run/wrappers/bin/sudo -n ${setColor} '{{ colors.surface.default.hex }}' || exit 1
              if pgrep -u "$(id -u)" -x brave >/dev/null; then
                timeout -k 1 5 brave --refresh-platform-policy --no-startup-window
              fi
            '';
          };
    };

  flake.modules.homeManager.brave =
    {
      config,
      lib,
      ...
    }:
    let
      inherit (import ../../profiles/desktop/hyprland/floating.nix) centeredFloat;
      exact = values: "^(${lib.concatMapStringsSep "|" lib.escapeRegex values})$";
      class = exact [
        "brave"
        "Brave"
        "brave-browser"
        "Brave-browser"
      ];
      bitwardenClass = "^brave-nngceckbapebfimnlniiiahkandclblb-";
    in
    {
      persist.directories = [ "${config.xdg.configHome}/BraveSoftware/Brave-Browser" ];
      desktop.bindings."Super+B" = {
        command = "brave";
        description = "Open web browser";
      };
      wayland.windowManager.hyprland.settings.window_rule = [
        {
          name = "brave-opaque";
          match = { inherit class; };
          opaque = true;
        }
        {
          name = "idle-inhibit-browser";
          match = { inherit class; };
          idle_inhibit = "fullscreen";
        }
        (centeredFloat "bitwarden-popup" { class = "${bitwardenClass}Default$"; } "0.3" "0.6")
        {
          name = "bitwarden-privacy";
          match.class = "${bitwardenClass}.+$";
          no_screen_share = true;
        }
        (centeredFloat "brave-sign-in" {
          inherit class;
          initial_title = exact [
            "Sign in - Google Accounts - Brave"
            "PayPal - Brave"
          ];
        } "0.3" "0.7")
        (centeredFloat "brave-task-manager" { initial_title = "^Task Manager - Brave$"; } "0.7" "0.7")
      ];
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "application/xhtml+xml"
        "text/html"
        "x-scheme-handler/http"
        "x-scheme-handler/https"
      ] (_: "brave-browser.desktop");
      programs.brave = {
        enable = true;
        commandLineArgs = [
          "--ozone-platform=wayland"
          "--password-store=gnome-libsecret"
        ];
      };
    };
}
