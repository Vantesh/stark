{
  self,
  pins,
  system,
}:
let
  inherit (pins.nixpkgs) lib;
  spec = lib.importJSON ../installer/host.json;
  complete =
    name: kind:
    let
      files = builtins.readDir (./. + "/${name}");
    in
    kind == "directory"
    && builtins.match spec.hostname name != null
    && lib.all (f: files.${f} or null == "regular") spec.files
    && (files."persist.json" or "regular") == "regular";
  identity = import ../identity.nix;
  make =
    name: _:
    let
      host = ./. + "/${name}";
    in
    lib.nixosSystem {
      inherit system;
      specialArgs = { inherit identity pins; };
      modules = [
        host
        (import ../modules/system/storage/keep.nix host)
        (
          { specialArgs, ... }:
          let
            source =
              if specialArgs.install or false then
                "install:${self.narHash}"
              else
                self.rev or "${self.dirtyRev or "path"}:${self.narHash}";
          in
          {
            networking.hostName = name;
            system.systemBuilderCommands = ''
              echo ${lib.escapeShellArg source} > "$out/stark-source"
              ln -s ${self.outPath} "$out/src"
            '';
          }
        )
      ];
    };
in
lib.mapAttrs make (lib.filterAttrs complete (builtins.readDir ./.))
