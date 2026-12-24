{
  inputs,
  pins,
  pkgs,
}:
let
  inherit (inputs) self home-manager nixpkgs;
  inherit (pkgs) lib;
  stateVersion = lib.trivial.release;
  user = "alice-dev";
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
        users.users.${user}.isNormalUser = true;
        home-manager.useGlobalPkgs = true;
        system.stateVersion = lib.mkDefault stateVersion;
        boot.loader.grub.device = "/dev/vda";
        fileSystems."/" = {
          device = "/dev/vda1";
          fsType = "ext4";
        };
      }
    ];
  };
  account = base.extendModules { modules = [ { stark.user = user; } ]; };
  shell = account.extendModules { modules = [ self.nixosModules.shell ]; };
  desktop = account.extendModules {
    modules = [
      self.nixosModules.desktop
      { nixpkgs.config.allowUnfree = true; }
    ];
  };
  combined = desktop.extendModules {
    modules = [
      self.nixosModules.shell
      pins.preservation.nixosModules.default
      {
        system.stateVersion = "25.11";
        apps.fastfetch = false;
        apps.helix = false;
        home-manager.users.${user}.programs = {
          fastfetch.enable = true;
          helix.enable = true;
          opencode.enable = true;
        };
        preservation = {
          enable = true;
          preserveAt."/state".directories = [
            { directory = "/var/lib/probe"; }
            {
              directory = "/var/lib/early";
              inInitrd = true;
            }
          ];
        };
      }
    ];
  };
  external = combined.config;
  templates = external.home-manager.users.${user}.programs.noctalia.settings.theme.templates;
  sources = map (mount: mount.what);
  mounts = sources external.systemd.mounts;
  earlyMounts = sources external.boot.initrd.systemd.mounts;
  activation = desktop.config.systemd.services."home-manager-alice\\x2ddev";
  onLogin = desktop.extendModules { modules = [ { home-manager.startAsUserService = true; } ]; };
  hasCli =
    host: lib.any (pkg: pkg.name == "stark") host.config.home-manager.users.${user}.home.packages;
  optedIn = shell.extendModules { modules = [ { apps.stark = true; } ]; };
  consumer =
    graphical: host:
    let
      inherit (host) config;
      home = config.home-manager.users.${user};
      settings = config.nix.settings;
      baseSettings = base.config.nix.settings;
      logins = lib.filterAttrs (_: login: login.isNormalUser) config.users.users;
    in
    assert home.programs.fish.enable && home.programs.git.enable;
    assert !(home.programs.git.settings ? user);
    assert builtins.attrNames logins == [ user ];
    assert logins.${user}.shell == base.config.users.users.${user}.shell;
    assert logins.${user}.extraGroups == [ ];
    assert !hasCli host;
    assert settings.extra-substituters or [ ] == baseSettings.extra-substituters or [ ];
    assert settings.extra-trusted-public-keys or [ ] == baseSettings.extra-trusted-public-keys or [ ];
    assert config.security.sudo-rs.extraRules == base.config.security.sudo-rs.extraRules;
    assert config.programs.hyprland.enable == graphical;
    assert config.services.displayManager.noctalia-greeter.enable == graphical;
    assert !config.hardware.i2c.enable && !config.services.smartd.enable;
    assert !config.programs.nix-ld.enable && !config.services.cloudflare-warp.enable;
    assert builtins.attrNames config.fileSystems == [ "/" ];
    assert config.fileSystems."/".device == "/dev/vda1";
    assert !lib.any (mount: lib.hasPrefix "/home/" mount.where) config.systemd.mounts;
    assert !(config.boot.initrd.systemd.services ? check-persistence);
    builtins.seq config.system.build.toplevel.drvPath true;
in
assert lib.all (name: self.homeModules ? ${name}) programs;
assert consumer false shell;
assert consumer true desktop;
assert lib.hasInfix "hl.monitor("
  desktop.config.home-manager.users.${user}.xdg.configFile."hypr/hyprland.lua".text;
assert !(desktop.options ? preservation);
assert activation.serviceConfig ? ExecStart && activation.environment.GIO_USE_VFS == "local";
assert !(desktop.config.systemd.services ? home-manager-alice-dev);
assert
  !lib.any (lib.hasPrefix "home-manager-") (builtins.attrNames onLogin.config.systemd.services);
assert builtins.attrNames external.preservation.preserveAt == [ "/state" ];
assert builtins.elem "/state/var/lib/probe" mounts;
assert builtins.elem "/sysroot/state/var/lib/early" earlyMounts;
assert !lib.any (lib.hasPrefix "/persist/") mounts;
assert !lib.any (lib.hasPrefix "/sysroot/persist/") earlyMounts;
assert external.home-manager.users.${user}.home.stateVersion == "25.11";
assert !(templates.user ? fastfetch);
assert !(templates.user ? avatar);
assert !(external.home-manager.users.${user}.desktop.bindings ? "Super+F2");
assert !(builtins.elem "helix" templates.builtin_ids);
assert !(templates.user ? opencode);
assert consumer true combined;
assert hasCli optedIn;
pkgs.linkFarm "standalone-homes" (lib.mapAttrs standalone self.homeModules)
