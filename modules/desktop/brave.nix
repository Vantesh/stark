{
  identity,
  config,
  lib,
  pkgs,
  ...
}:
{
  config =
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
        if [[ ! -O ${policy} ]]; then
          rm -f ${policy}
        fi
      '';
      security.sudo-rs.extraRules = [
        {
          users = [ identity.login ];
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
        }
      ];
      preservation.preserveAt."/persist".users.${identity.login}.directories = [
        {
          directory = "${config.lib.stark.xdg.configHome}/BraveSoftware/Brave-Browser";
          mode = "0700";
        }
      ];
      home-manager.users.${identity.login} = {
        programs.noctalia.settings.theme.templates.user.brave = {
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

        desktop.bindings."Super+B" = "brave";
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
    };
}
