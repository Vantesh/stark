{
  identity,
  config,
  lib,
  pkgs,
  ...
}:
let
  home = config.home-manager.users.${identity.login};
  settings = home.xdg.configFile."umbriel/config.toml".source;
in
{
  programs.umbriel.enable = true;
  xdg.portal.config.umbriel = {
    default = [
      "umbriel"
      "gtk"
    ];
    "org.freedesktop.impl.portal.Secret" = "oo7-portal";
  };

  system.build.umbrielCheck = pkgs.runCommand "umbriel-config" { } ''
    export HOME="$PWD"
    ${lib.getExe' config.programs.umbriel.package "umbriel"} config validate -c ${settings}
    touch "$out"
  '';
  system.checks = [ config.system.build.umbrielCheck ];

  home-manager.users.${identity.login} =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      toml = pkgs.formats.toml { };
    in
    {
      imports = [
        ./bindings.nix
        ./settings.nix
        ./windows.nix
      ];
      options.desktop.umbriel = lib.mkOption { inherit (toml) type; };
      config = {
        desktop.umbriel.include.optional.files = [ "noctalia.toml" ];
        home.packages = [
          pkgs.libnotify
          pkgs.jq
        ];
        xdg.configFile."umbriel/config.toml".source = toml.generate "umbriel.toml" config.desktop.umbriel;
      };
    };
}
