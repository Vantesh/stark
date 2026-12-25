{
  config,
  lib,
  pins,
  identity,
  ...
}:
let
  inherit (identity) login;
  home = config.home-manager.users.${login};
  relative = lib.removePrefix "${home.home.homeDirectory}/";
in
{
  imports = [
    pins.home-manager.nixosModules.home-manager
  ];
  home-manager = {
    sharedModules = [
      ({ lib, ... }: {
        home.activation.versionedBackups = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
          if [[ -z ''${HOME_MANAGER_BACKUP_COMMAND:-} && -z ''${HOME_MANAGER_BACKUP_EXT:-} ]]; then
            # HM logs a failed command and continues linking. Exit the link shell itself.
            starkBackup() {
              local n=1
              while [[ -e $1.backup.$n || -L $1.backup.$n ]]; do
                ((n += 1))
              done
              mv -vT --update=none-fail -- "$1" "$1.backup.$n" || exit 1
            }
            export -f starkBackup
            export HOME_MANAGER_BACKUP_COMMAND=starkBackup

            # HM's collision check ignores dangling links and accepts equal-content links.
            find -H "$newGenPath/home-files" \( -type f -o -type l \) -printf '%P\0' |
              while IFS= read -r -d "" relative; do
                target="$HOME/$relative"
                if [[ -L "$target" ]]; then printf '%s\0' "$target"; fi
              done |
              find -files0-from - -maxdepth 0 ! -lname '${builtins.storeDir}/*-home-manager-files/*' -print0 |
              while IFS= read -r -d "" target; do
                echo "Move unmanaged symlink '$target' aside before activation." >&2
                exit 1
              done
          fi
        '';
      })
    ];
    useGlobalPkgs = true;
    useUserPackages = true;
    extraSpecialArgs = { inherit pins; };
    users.${login} = { config, osConfig, ... }: {
      xdg = {
        enable = true;
        localBinInPath = true;
      };
      home.preferXdgDirectories = true;
      programs.man.package = lib.mkIf osConfig.documentation.man.man-db.enable (lib.mkDefault null);
      home.stateVersion = lib.mkDefault osConfig.system.stateVersion;
      lib.stark.checkout = "${config.xdg.userDirs.projects}/stark";
    };
  };
  lib.stark.xdg = {
    configHome = relative home.xdg.configHome;
    dataHome = relative home.xdg.dataHome;
    stateHome = relative home.xdg.stateHome;
  };
}
