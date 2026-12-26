{ identity, pins, ... }: {
  imports = [
    ./development.nix
    ./atuin.nix
    ./bash
    ./direnv.nix
    ./fish
    ./gh.nix
    ./git.nix
    ./helix
    ./less.nix
    ./mise.nix
    ./rbw.nix
    ./stark
    ./zoxide
  ];
  programs.command-not-found.enable = false;
  home-manager.users.${identity.login} = { pkgs, ... }: {
    home.packages = [
      pkgs.fd
      pkgs.ripgrep
    ];
    programs.nix-index-database.comma.enable = true;
    imports = [
      pins.nix-index-database.homeModules.default
      ./bat.nix
      ./btop.nix
      ./fastfetch
      ./lez
      ./nix-tools.nix
      ./starship
      ./television
    ];
  };
}
