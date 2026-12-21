{ pins, ... }:
{
  flake.modules.nixos.secrets =
    {
      config,
      lib,
      specialArgs,
      ...
    }:
    let
      inherit (config.stark) user;
      inherit (config.security.nix-secrets) secrets;
      recipient = ../../secrets/recipients/${config.networking.hostName}.pub;
      key = "/var/lib/nix-secrets/key.txt";
    in
    {
      imports = [ "${pins.nix-secrets}/nix/nixos" ];

      systemd.tmpfiles.rules = [ "f ${key} 0600 root root -" ];

      preservation.preserveAt."/persist".directories = [
        {
          directory = "/var/lib/nix-secrets";
          mode = "0700";
          # Activation reads the key before regular system mounts are ready.
          inInitrd = true;
        }
      ];

      security.nix-secrets = {
        enable = !(specialArgs.install or false);
        storage = ../../secrets;
        identityPaths = [ key ];
        defaultRecipients = [ (lib.removeSuffix "\n" (builtins.readFile recipient)) ];
        secrets."github/token" = {
          owner = user;
          mode = "0400";
        };
      };

      home-manager.users.${user} = {
        home.sessionVariables.TACK_NIX_CONF_TOKENS = "1";
        xdg.configFile."nix/nix.conf".text = "!include ${secrets."github/token".path}\n";
      };
    };
}
