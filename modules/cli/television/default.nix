{
  config,
  lib,
  pkgs,
  ...
}:
let
  search = lib.getExe pkgs.nix-search-tv;
  nixChannel = name: { index, description }: {
    metadata = { inherit name description; };
    # Keep the single-quoted preview argument intact.
    source.command = "${search} print --indexes ${index} | grep -vE \"^Indexing packages|/ indexing failed:|'\"";
    preview.command = "${search} preview --indexes ${index} -- '{}'";
  };
in
{
  programs.television = {
    enable = true;
    # Cargo now puts Television's generated manual under the release profile.
    package = pkgs.television.overrideAttrs (old: {
      postInstall =
        let
          target = "target/${pkgs.stdenv.hostPlatform.rust.cargoShortTarget}";
        in
        builtins.replaceStrings [ "${target}/assets" ] [ "${target}/release/assets" ] old.postInstall;
    });
    # File previews also work without the standalone Bat configuration.
    extraPackages = [ pkgs.bat ];
    settings = lib.importTOML ./config.toml;
    channels = lib.mapAttrs nixChannel {
      nixpkgs-unstable = {
        index = "nixpkgs";
        description = "Search rolling Nixpkgs releases (not the repository pins)";
      };
      nixos-options = {
        index = "nixos";
        description = "Search NixOS unstable options";
      };
      home-manager-options = {
        index = "home-manager";
        description = "Search the upstream Home Manager manual";
      };
    };
  };
  xdg.configFile = {
    "fish/functions/__tv_entries.fish".source = ./__tv_entries.fish;
  }
  //
    lib.mapAttrs'
      (name: _: lib.nameValuePair "television/cable/${name}" { source = ./cable + "/${name}"; })
      (
        lib.filterAttrs (name: _: name != "nix-package-files.toml" || config.programs.nix-index.enable) (
          builtins.readDir ./cable
        )
      );
}
