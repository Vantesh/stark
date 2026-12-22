{
  config,
  inputs,
  lib,
  pins,
  ...
}:
let
  system = "x86_64-linux";
  inherit (inputs) self;
  inherit (config.flake.modules) nixos;
  # A profile imported directly and through another profile is one module.
  profiles =
    lib.mapAttrs
      (name: profile: {
        key = "stark:${name}";
        imports = [ profile ];
      })
      {
        inherit (nixos)
          shell
          agents
          personal
          secrets
          storage
          ;
        desktop.imports = [
          profiles.shell
          nixos.desktop
          nixos.desktopPolicy
        ];
      };
  hostsDir = ../hosts;
  hosts =
    if (builtins.readDir ../.).hosts or null == "symlink" then
      throw "Cannot load hosts: hosts is a symlink."
    else if builtins.pathExists hostsDir then
      builtins.readDir hostsDir
    else
      { };
  hostSpec = lib.importJSON ../installer/host.json;
  isHost =
    name: type:
    let
      files = builtins.readDir (hostsDir + "/${name}");
    in
    type == "directory"
    && builtins.match hostSpec.hostname name != null
    && (
      lib.all (file: files.${file} or null == "regular") hostSpec.files
      || lib.warn "Skipping incomplete host hosts/${name}." false
    );
  source =
    args:
    if args.install or false then
      "install:${self.narHash}"
    else
      self.rev or "${self.dirtyRev or "path"}:${self.narHash}";
  mkHost =
    name: modules:
    inputs.nixpkgs.lib.nixosSystem {
      inherit system;
      specialArgs = { inherit pins profiles; };
      modules = [
        nixos.user
        nixos.system
        ({ specialArgs, ... }: {
          networking.hostName = name;
          # Keep revision changes local to the generation, out of the system package set.
          system.systemBuilderCommands = ''
            echo ${lib.escapeShellArg (source specialArgs)} > "$out/stark-source"
            ln -s ${self.outPath} "$out/src"
          '';
        })
      ]
      ++ modules;
    };
in
{
  systems = [ system ];
  _module.args.mkHost = mkHost;
  flake.nixosConfigurations = lib.mapAttrs (
    name: _:
    let
      host = hostsDir + "/${name}";
    in
    mkHost name [
      host
      (import ./keep.nix host)
    ]
  ) (lib.filterAttrs isHost hosts);
}
