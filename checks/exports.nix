{ inputs, pkgs }:
let
  inherit (inputs) self home-manager nixpkgs;
  inherit (pkgs) lib;
  stateVersion = lib.trivial.release;
  # Only these exports promise to enable a matching Home Manager program.
  programs = [
    "fish"
    "git"
    "kitty"
  ];
  standalone =
    name: module:
    let
      home = home-manager.lib.homeManagerConfiguration {
        inherit pkgs;
        modules = [
          module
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
    assert
      lib.filter (app: home.config.programs.${app}.enable) programs
      == lib.optional (builtins.elem name programs) name;
    assert !(home.config.programs.git.settings ? user);
    home.activationPackage;

  base = nixpkgs.lib.nixosSystem {
    system = pkgs.stdenv.hostPlatform.system;
    modules = [
      home-manager.nixosModules.home-manager
      {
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
  account = base.extendModules { modules = [ { stark.user = "alice"; } ]; };
  shell = account.extendModules { modules = [ self.nixosModules.shell ]; };
  desktop = account.extendModules {
    modules = [
      self.nixosModules.desktop
      { nixpkgs.config.allowUnfree = true; }
    ];
  };
  combined = desktop.extendModules { modules = [ self.nixosModules.shell ]; };
  hasCli =
    host:
    builtins.elem self.packages.${pkgs.stdenv.hostPlatform.system}.stark
      host.config.home-manager.users.alice.home.packages;
  optedIn = shell.extendModules { modules = [ { apps.stark = true; } ]; };
  consumer =
    graphical: host:
    let
      inherit (host) config;
      home = config.home-manager.users.alice;
      logins = lib.filterAttrs (_: user: user.isNormalUser) config.users.users;
    in
    assert home.programs.fish.enable && home.programs.git.enable;
    assert !(home.programs.git.settings ? user);
    assert builtins.attrNames logins == [ "alice" ];
    assert logins.alice.extraGroups == [ ];
    assert !hasCli host;
    assert
      config.nix.settings.extra-substituters or [ ] == base.config.nix.settings.extra-substituters or [ ];
    assert
      config.nix.settings.extra-trusted-public-keys or [ ]
      == base.config.nix.settings.extra-trusted-public-keys or [ ];
    assert config.security.sudo-rs.extraRules == base.config.security.sudo-rs.extraRules;
    assert config.programs.hyprland.enable == graphical;
    assert config.services.displayManager.noctalia-greeter.enable == graphical;
    assert !config.hardware.i2c.enable && !config.services.smartd.enable;
    assert builtins.attrNames config.fileSystems == [ "/" ];
    assert config.fileSystems."/".device == "/dev/vda1";
    assert !lib.any (mount: lib.hasPrefix "/home/" mount.where) config.systemd.mounts;
    assert !(config.boot.initrd.systemd.services ? restore-identity);
    builtins.seq config.system.build.toplevel.drvPath true;
in
assert lib.all (name: self.homeModules ? ${name}) programs;
assert consumer false shell;
assert consumer true desktop;
assert consumer true combined;
assert shell.options.apps ? stark -> hasCli optedIn;
pkgs.linkFarm "standalone-homes" (lib.mapAttrs standalone self.homeModules)
