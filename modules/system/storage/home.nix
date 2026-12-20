{ config, lib, ... }:
let
  inherit (config.stark) user;
  home = config.home-manager.users.${user};
  inherit (home.persist) directories files;
  inherit (home.xdg) configHome dataHome stateHome;
  paths = directories ++ files;
  enabled = config.home-manager.users ? ${user};
  xdgRoots = [
    configHome
    dataHome
    stateHome
  ];
  prefix = "${home.home.homeDirectory}/";
  # Temporary mounts must not hide the cache bind mount or the installed checkout.
  disjoint = xdgRoots ++ [
    "${prefix}.cache"
    "${prefix}${(lib.importJSON ../../../installer/host.json).checkout}"
  ];
  overlaps = root: lib.count (other: lib.hasPrefix "${root}/" "${other}/") disjoint > 1;
  roots =
    assert !lib.any overlaps disjoint || throw "Overlapping home paths: ${toString disjoint}";
    xdgRoots;
  safe = part: part != "." && part != ".." && builtins.match "[a-zA-Z0-9_.+-]+" part != null;
  relative =
    path:
    if
      !lib.hasPrefix prefix path || !lib.all safe (lib.splitString "/" (lib.removePrefix prefix path))
    then
      throw "Unsafe home state path: ${path}"
    else
      lib.removePrefix prefix path;
  check =
    path:
    if
      !(lib.any (root: lib.hasPrefix "${root}/" path) roots)
      || lib.any (other: lib.hasPrefix "${other}/" path) paths
    then
      throw "Invalid or overlapping home state path: ${path}"
    else
      relative path;
  policy = lib.optionalAttrs enabled {
    ${user} =
      assert lib.length paths == lib.length (lib.unique paths) || throw "Duplicate home state path";
      {
        home = home.home.homeDirectory;
        directories = map (path: {
          directory = check path;
          mode = "0700";
        }) directories;
        files = map (path: {
          file = check path;
          mode = "0600";
        }) files;
      };
  };
in
{
  preservation.preserveAt."/persist".users = policy;
  systemd = lib.mkIf enabled {
    targets.local-fs.unitConfig.RequiresMountsFor = directories;
    targets.sysinit.unitConfig.RequiresMountsFor = files;
    # Preservation otherwise changes intermediate directories to 0755.
    tmpfiles.settings.preservation = lib.genAttrs roots (_: {
      d = {
        inherit user;
        mode = lib.mkForce "0700";
      };
    });
  };
  # Set up empty roots before Preservation mounts their durable children.
  boot.initrd.systemd.services.restore-identity.script = lib.mkIf enabled (
    lib.mkAfter ''
      uid=$(stat -c %u "$home")
      gid=$(stat -c %g "$home")
      shopt -s nullglob dotglob
      for path in ${lib.escapeShellArgs (map relative roots)}; do
        dir=$home
        IFS=/ read -ra parts <<< "$path"
        for part in "''${parts[@]}"; do
          dir="$dir/$part"
          if [[ -L $dir || ( -e $dir && ! -d $dir ) ]]; then
            fail "Unsafe XDG path: $dir"
          fi
          if [[ ! -d $dir ]]; then
            mkdir -m 0700 "$dir"
            chown "$uid:$gid" "$dir"
          fi
        done
        entries=("$dir"/*)
        (( ''${#entries[@]} == 0 )) || fail "Nonempty XDG root: $dir"
        mount -t tmpfs -o "uid=$uid,gid=$gid,mode=0700,nosuid,nodev" tmpfs "$dir"
      done
    ''
  );
  environment.etc."stark/home-preview.json".text = builtins.toJSON (
    lib.optionalAttrs enabled {
      roots = map relative roots;
      generated = map (f: f.target) (lib.filter (f: f.enable) (lib.attrValues home.home.file));
    }
  );
  environment.etc."stark/home-state.json".text = builtins.toJSON { users = policy; };
}
