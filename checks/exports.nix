{ inputs, pkgs }:
let
  inherit (inputs) self home-manager nixpkgs;
  inherit (pkgs) lib;
  stateVersion = lib.trivial.release;
  apps = [
    "fish"
    "git"
    "kitty"
  ];
  standalone =
    name:
    let
      home = home-manager.lib.homeManagerConfiguration {
        inherit pkgs;
        modules = [
          self.homeModules.${name}
          {
            home = {
              inherit stateVersion;
              username = "alice";
              homeDirectory = "/home/alice";
            };
          }
        ];
      };
    in
    assert lib.filter (app: home.config.programs.${app}.enable) apps == [ name ];
    assert !(home.config.programs.git.settings ? user);
    home.activationPackage;

  base = nixpkgs.lib.nixosSystem {
    system = pkgs.stdenv.hostPlatform.system;
    modules = [
      home-manager.nixosModules.home-manager
      {
        stark.user = "alice";
        users.users.alice.isNormalUser = true;
        home-manager.useGlobalPkgs = true;
        system = { inherit stateVersion; };
        boot.loader.grub.device = "/dev/vda";
        fileSystems."/" = {
          device = "/dev/vda1";
          fsType = "ext4";
        };
      }
    ];
  };
  shell = base.extendModules { modules = [ self.nixosModules.shell ]; };
  desktop = base.extendModules {
    modules = [
      self.nixosModules.desktop
      { nixpkgs.config.allowUnfree = true; }
    ];
  };
  combined = desktop.extendModules { modules = [ self.nixosModules.shell ]; };
  consumer =
    graphical:
    { config, ... }:
    let
      home = config.home-manager.users.alice;
      logins = lib.filterAttrs (_: user: user.isNormalUser) config.users.users;
    in
    assert home.programs.fish.enable && home.programs.git.enable;
    assert !(home.programs.git.settings ? user);
    assert builtins.attrNames logins == [ "alice" ];
    assert logins.alice.extraGroups == [ ];
    assert !config.apps.stark;
    assert config.programs.hyprland.enable == graphical;
    assert config.services.displayManager.noctalia-greeter.enable == graphical;
    assert !config.hardware.i2c.enable && !config.services.smartd.enable;
    assert builtins.attrNames config.fileSystems == [ "/" ];
    assert config.fileSystems."/".device == "/dev/vda1";
    assert !lib.any (mount: lib.hasPrefix "/home/" mount.where) config.systemd.mounts;
    assert !(config.boot.initrd.systemd.services ? restore-identity);
    builtins.seq config.system.build.toplevel.drvPath true;
in
assert consumer false shell;
assert consumer true desktop;
assert consumer true combined;
pkgs.linkFarm "standalone-homes" (lib.genAttrs apps standalone)
