{
  flake.modules.homeManager.shell = { pkgs, ... }: {
    home.packages = [
      pkgs.fd
      pkgs.nixfmt
      pkgs.ripgrep
    ];
  };
}
