{
  outputs =
    args@{ self, ... }:
    let
      pins = import ./.tack { overrides = args.tackOverrides or { }; };
      system = "x86_64-linux";
      inherit (pins.nixpkgs) lib;
      pkgs = pins.nixpkgs.legacyPackages.${system};
      hosts =
        if (builtins.readDir ./.).hosts == "symlink" then
          throw "Cannot load hosts: hosts is a symlink."
        else
          import ./hosts {
            inherit
              pins
              self
              system
              ;
          };
      packages = {
        stark = import ./modules/cli/stark/package.nix { inherit pkgs; };
        install = pkgs.callPackage ./installer { revision = self.rev or ""; };
        lez = import ./modules/cli/lez/package.nix { inherit pins pkgs; };
        inherit (pkgs) sonora;
      };
      dev = import ./checks/tooling.nix {
        inherit
          lib
          pkgs
          packages
          ;
        inherit pins hosts;
      };
    in
    {
      nixosConfigurations = hosts;
      packages.${system} = packages;
      apps.${system}.default = {
        type = "app";
        program = lib.getExe packages.install;
        meta.description = "Install Stark or generate a host configuration";
      };
      checks.${system} = dev.checks;
      formatter.${system} = dev.formatter;
      devShells.${system} = dev.devShells;
    };
}
