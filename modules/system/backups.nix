{
  flake.modules.nixos.system.home-manager.sharedModules = [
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
              [[ -L "$target" ]] || continue
              if [[ $(readlink -- "$target") != ${builtins.storeDir}/*-home-manager-files/* ]]; then
                echo "Move unmanaged symlink '$target' aside before activation." >&2
                exit 1
              fi
            done
        fi
      '';
    })
  ];
}
