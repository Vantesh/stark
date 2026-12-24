{
  description = "Stark NixOS configurations for x86-64 desktops and headless hosts";

  outputs =
    args@{
      self,
      ...
    }:
    let
      pins = import ./.tack { overrides = args.tackOverrides or { }; };
    in
    pins.flake-parts.lib.mkFlake
      {
        specialArgs = { inherit pins; };
        inputs = {
          inherit self;
          inherit (pins) home-manager nixpkgs;
        };
      }
      {
        imports = [
          pins.flake-parts.flakeModules.modules
          pins.flake-parts.flakeModules.touchup
          ./flake/hosts.nix
          ./flake/exports.nix
          ./flake/dev.nix
          ./profiles
        ];
        # Tack pins aren't in self.inputs, where flake-parts normally finds Nixpkgs.
        perSystem =
          {
            system,
            pkgs,
            self',
            ...
          }:
          {
            _module.args.pkgs = pins.nixpkgs.legacyPackages.${system};
            packages.stark = import ./modules/apps/stark/package.nix { inherit pkgs; };
            packages.install = pkgs.callPackage ./installer { revision = self.rev or ""; };
            apps.default.program = pkgs.lib.getExe self'.packages.install;
          };
        touchup.attr.modules.enable = false;
      };
}
