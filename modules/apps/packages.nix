{
  flake.modules.homeManager.shell = { pkgs, ... }: {
    home.packages = [ pkgs.nixfmt ];
    programs.fd.enable = true;
    programs.ripgrep.enable = true;
  };
}
