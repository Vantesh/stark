let
  user = "victor";
  email = "121645908+Vantesh@users.noreply.github.com";
  publicKey = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHDzzsEy9XCNSRxGhofXbNsaEbVm2zWUcFHboZ6/bJmi";
in
{
  flake.modules.nixos.personal = { config, lib, ... }: {
    stark.personal = true;
    stark.user = lib.mkDefault user;

    home-manager.users.${config.stark.user}.programs.git = {
      settings = {
        user = {
          name = "Vantesh";
          inherit email;
        };
        "url \"git@github.com:Vantesh/\"" = {
          insteadOf = "https://github.com/Vantesh/";
        };
      };
      signing = {
        key = "key::${publicKey}";
        signByDefault = true;
        format = "ssh";
        allowedSigners = "${email} ${publicKey}";
      };
    };
  };

  flake.modules.nixos.desktopPolicy =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    lib.mkIf config.stark.personal {
      services.cloudflare-warp.enable = lib.mkDefault true;
      home-manager.users.${config.stark.user} = { config, ... }: {
        desktop.bindings."Super+F2" = {
          command = "noctalia msg panel-toggle vantesh/hyprbinds:cheatsheet";
          description = "Open keybinds help";
        };
        programs.noctalia.settings = {
          plugins.enabled = [ "vantesh/hyprbinds" ];
          plugins.source = [
            {
              name = "Personal";
              # Lowercase avoids the personal Git rewrite to SSH.
              location = "https://github.com/vantesh/noctalia-plugins";
            }
          ];
          theme.templates.user.avatar = {
            input_path = "${../assets/workbench.svg}";
            output_path = "$XDG_CONFIG_HOME/noctalia/avatar.svg";
            # AccountsService copies the image, so refresh its PNG with each palette.
            post_hook = "${pkgs.writeShellScript "noctalia-avatar" ''
              set -eu
              png=$(${pkgs.coreutils}/bin/mktemp "$XDG_RUNTIME_DIR/avatar-XXXXXX.png")
              trap '${pkgs.coreutils}/bin/rm -f "$png"' EXIT
              ${pkgs.librsvg}/bin/rsvg-convert ${lib.escapeShellArg "${config.xdg.configHome}/noctalia/avatar.svg"} -o "$png"
              ${pkgs.systemd}/bin/busctl --allow-interactive-authorization=no call org.freedesktop.Accounts \
                "/org/freedesktop/Accounts/User$UID" org.freedesktop.Accounts.User SetIconFile s "$png"
            ''}";
          };
        };
      };
    };
}
