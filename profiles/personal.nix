let
  user = "victor";
  email = "121645908+Vantesh@users.noreply.github.com";
  publicKey = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHDzzsEy9XCNSRxGhofXbNsaEbVm2zWUcFHboZ6/bJmi";
in
{
  flake.modules.nixos.personal = { config, lib, ... }: {
    stark.personal = true;
    stark.user = lib.mkDefault user;
    time.timeZone = lib.mkDefault "Africa/Nairobi";

    home-manager.users.${config.stark.user} = {
      imports = [ ../modules/apps/git/home.nix ];
      programs.git = {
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
  };
}
