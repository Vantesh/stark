{
  identity,
  config,
  lib,
  ...
}:
let
  user = identity.login;
  home = config.home-manager.users.${user};
  saved = config.preservation.preserveAt."/persist".users.${user};
  binds = lib.filter (item: item.how == "bindmount");
  directories = map (d: d.directory) (binds saved.directories);
  files = map (f: f.file) (binds saved.files);
  inherit (home.xdg)
    configHome
    dataHome
    stateHome
    cacheHome
    ;
  paths = directories ++ files;
  roots = [
    configHome
    dataHome
    stateHome
  ];
  login = config.users.users.${user};
  loginHome = login.home;
  uid = toString login.uid;
  cache = relative cacheHome;
  prefix = "${loginHome}/";
  personal = [
    "desktop"
    "documents"
    "download"
    "music"
    "pictures"
    "projects"
    "publicShare"
    "templates"
    "videos"
  ];
  # Some programs write to fixed paths under HOME instead of consulting XDG.
  bindings = map (key: baseNameOf home.xdg.userDirs.${key}) personal ++ [ ".ssh" ];
  mountedDirs =
    assert lib.length paths == lib.length (lib.unique paths) || throw "Duplicate home state path";
    map (
      path: if builtins.elem (relative path) bindings then relative path else checkedAppPath path
    ) directories;
  generated = map (f: f.target) (lib.filter (f: f.enable) (lib.attrValues home.home.file));
  mountedFiles = map (
    path:
    let
      name = checkedAppPath path;
    in
    if
      lib.any (
        target: target == name || lib.hasPrefix "${target}/" name || lib.hasPrefix "${name}/" target
      ) generated
    then
      throw "Preservation and Home Manager both own ${path}"
    else
      name
  ) files;
  safe = part: part != "." && part != ".." && builtins.match "[a-zA-Z0-9_.+-]+" part != null;
  relative =
    path:
    let
      name = lib.removePrefix prefix path;
    in
    if !lib.hasPrefix prefix path || !lib.all safe (lib.splitString "/" name) then
      throw "Unsafe home state path: ${path}"
    else
      name;
  checkedAppPath =
    path:
    let
      below = parent: lib.hasPrefix "${parent}/" path;
    in
    if !lib.any below roots || lib.any below paths then
      throw "Invalid or overlapping home state path: ${path}"
    else
      relative path;
in
{
  assertions = [
    {
      assertion = builtins.match "/home/[a-z_][a-z0-9_-]{0,30}" loginHome != null;
      message = "Stark storage requires a single directory under /home.";
    }
    {
      assertion = lib.all (mode: mode == "700" || mode == "0700") [
        config.users.users.${user}.homeMode
        config.systemd.tmpfiles.settings.preservation."/persist${loginHome}".d.mode
      ];
      message = "Stark requires 0700 on both ${loginHome} and /persist${loginHome}.";
    }
  ];
  home-manager.users.${user} = { options, ... }: {
    # Keep Home Manager's names on one mount for renames and per-volume Trash.
    xdg.userDirs = lib.genAttrs personal (key: "/persist${options.xdg.userDirs.${key}.default}") // {
      enable = true;
      setSessionVariables = true;
      # Preservation mounts these before Home Manager activation.
      createDirectories = false;
    };
  };
  preservation.preserveAt = {
    "/persist".users.${user} = {
      commonMountOptions = [ "x-gvfs-hide" ];
      directories =
        map
          (directory: {
            inherit directory;
            mode = "0700";
          })
          (
            bindings
            ++ [
              "${relative stateHome}/nix"
              "${relative stateHome}/home-manager/gcroots"
            ]
          );
    };
    "/var/cache".users.${user} = {
      commonMountOptions = [ "x-gvfs-hide" ];
      directories = [
        {
          directory = cache;
          mode = "0700";
        }
      ];
    };
  };
  systemd = {
    targets.local-fs.unitConfig.RequiresMountsFor = [
      cacheHome
    ]
    ++ map (name: prefix + name) mountedDirs;
    targets.sysinit.unitConfig.RequiresMountsFor = files;
    tmpfiles.rules = [ "d /persist/.Trash-${uid} 0700 ${user} ${login.group} -" ];
    # Preservation otherwise changes intermediate directories to 0755.
    tmpfiles.settings.preservation = lib.genAttrs ([ (dirOf dataHome) ] ++ roots) (_: {
      d = {
        inherit user;
        mode = lib.mkForce "0700";
      };
    });
  };
  boot.initrd.systemd.services.check-persistence.script = lib.mkAfter ''
    home=${lib.escapeShellArg (lib.removePrefix "/" loginHome)}
    data="persist/$home"
    cacheHome="var/cache/$home"
    test -d "$data" || fail "Missing $data"
    for path in "$data" "$cacheHome" "$cacheHome/${cache}"; do
      test "$(realpath -m "$path")" = "/sysroot/$path" || fail "Unsafe $path"
      [[ ! -e $path ]] && continue
      test -d "$path" && test "$(stat -c %u:%a "$path")" = "${uid}:700" || fail "Unsafe $path"
    done
    # Allow traversal to private homes and Trash, not to system state.
    chmod 0700 persist/etc persist/var
    chmod 0711 persist persist/home
    # systemd creates missing bind sources. Reject symlinks before mounting them.
    for path in ${lib.escapeShellArgs (lib.sort builtins.lessThan (mountedDirs ++ mountedFiles))}; do
      while [[ $path == */* ]]; do
        [[ ! -L $data/$path ]] || fail "Unsafe bind source: $data/$path"
        path=''${path%/*}
      done
      [[ ! -L $data/$path && ( ! -e $data/$path || -d $data/$path ) ]] || fail "Unsafe $data/$path"
    done
  '';
  environment.etc."stark/home-state.json".text = builtins.toJSON {
    home = loginHome;
    directories = mountedDirs;
    files = mountedFiles;
    inherit cache generated;
    roots = map relative roots;
    shared = map relative (home.lib.stark.noctaliaShared or [ ]);
    templates = map relative (home.lib.stark.noctaliaOutputs or [ ]);
  };
}
