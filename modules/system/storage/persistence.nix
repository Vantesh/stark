{
  identity,
  config,
  lib,
  options,
  utils,
  pkgs,
  ...
}:
let
  inherit (config) services;
  device = config.fileSystems."/nix".device;
  inherit (config.disko.devices.lvm_vg.pool.lvs.root.content) subvolumes;
  requiredMounts = lib.mapAttrs' (_: v: lib.nameValuePair v.mountpoint v.name) subvolumes;
  inherit (config.preservation.preserveAt."/persist") directories files;
  gatedUnits = [
    "initrd.target"
    "systemd-tmpfiles-setup-sysroot.service"
  ]
  ++ map (d: "${utils.escapeSystemdPath "/sysroot${d.directory}"}.mount") (
    lib.filter (d: d.inInitrd && d.how == "bindmount") directories
  );
  initrdPaths =
    map (f: f.file) (lib.filter (f: f.inInitrd) files)
    ++ map (d: d.directory) (lib.filter (d: d.inInitrd) directories);
  user = identity.login;
  accountMaps = map (name: "var/lib/nixos/${name}") [
    "uid-map"
    "gid-map"
    "auto-subuid-map"
  ];
  hashPattern = ''^\$y\$[./0-9A-Za-z]+\$[./0-9A-Za-z]{22}\$[./0-9A-Za-z]{43}$'';
  save = pkgs.writeShellScript "save-login" ''
    set -eu
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.util-linux
        pkgs.gawk
      ]
    }
    test "$PAM_USER" = ${lib.escapeShellArg user} || exit 0
    trap 'echo "The live password changed, but saving it failed. Check /persist and retry passwd before rebooting."' ERR
    test "$(findmnt -nr -M /persist -o FSROOT)" = ${lib.escapeShellArg "/${requiredMounts."/persist"}"}
    cd /persist/etc
    # pam_unix releases its lock before this hook runs.
    exec 9<.
    flock 9
    tmp=$(mktemp .login.XXXXXX)
    trap 'rm -f "$tmp"' EXIT
    chown root:root "$tmp"
    hash=$(awk -F: '$1 == ENVIRON["PAM_USER"] {print $2}' /etc/shadow)
    [[ $hash =~ ${hashPattern} ]]
    printf '%s\n' "$hash" > "$tmp"
    sync "$tmp"
    mv -T "$tmp" login
    sync .
  '';
in
{
  imports = [ ./home.nix ];
  config = {
    users.users.${user} = {
      # Automatic ranges follow the login name, but container files keep numeric owners.
      subUidRanges = [
        {
          startUid = 100000;
          count = 65536;
        }
      ];
      subGidRanges = [
        {
          startGid = 100000;
          count = 65536;
        }
      ];
      hashedPasswordFile = config.lib.stark.systemState.loginFile;
    };
    services.openssh.hostKeys = lib.mkDefault (
      map (key: key // { path = "/persist${key.path}"; }) options.services.openssh.hostKeys.default
    );
    # NixOS already mounts /nix and /var/log in the initrd.
    fileSystems = lib.mapAttrs (_: _: { neededForBoot = true; }) (
      removeAttrs requiredMounts [
        "/nix"
        "/var/log"
      ]
    );
    preservation = {
      enable = true;
      preserveAt."/persist" = {
        directories = [
          {
            directory = "/var/lib/nixos";
            inInitrd = true;
          }
          # Enrolled keys must survive restoration before signing is enabled.
          {
            directory = config.boot.lanzaboote.pkiBundle;
            mode = "0700";
          }
          {
            directory = "/var/lib/systemd/timers";
            inInitrd = true;
          }
        ]
        ++ lib.optional config.hardware.bluetooth.enable {
          directory = "/var/lib/bluetooth";
          mode = "0700";
        }
        ++ lib.optional services.fwupd.enable { directory = "/var/lib/fwupd"; }
        ++ lib.optional services.fprintd.enable {
          directory = "/var/lib/fprint";
          mode = "0700";
        }
        ++ lib.optional services.accounts-daemon.enable { directory = "/var/lib/AccountsService"; }
        ++ lib.optional services.timesyncd.enable {
          directory = "/var/lib/systemd/timesync";
          inInitrd = true;
        };
        files = [
          {
            file = "/etc/machine-id";
            inInitrd = true;
          }
          # systemd updates the seed in place, so a file bind mount is sufficient.
          {
            file = "/var/lib/systemd/random-seed";
            mode = "0600";
            inInitrd = true;
          }
        ];
      };
    };
    environment.etc."stark/system-state.json".text = builtins.toJSON config.lib.stark.systemState;
    lib.stark.systemState = {
      loginFile = "/persist/etc/login";
      inherit accountMaps;
      mounts = requiredMounts;
      directories = map (d: d.directory) directories;
      files = map (f: f.file) files;
      initrd = initrdPaths;
      sshHostKeys = lib.optionals config.services.openssh.enable (
        map (key: lib.removePrefix "/persist/" key.path) (
          lib.filter (key: lib.hasPrefix "/persist/" key.path) config.services.openssh.hostKeys
        )
      );
    };
    boot.initrd.systemd = {
      storePaths = [ "${pkgs.util-linux}/bin/findmnt" ];
      targets.initrd.unitConfig.RequiresMountsFor = map (path: "/sysroot${path}") initrdPaths;
      # Native ordering waits for resume, but does not propagate failure.
      services.systemd-hibernate-resume.requiredBy = [ "sysroot.mount" ];
      services.check-persistence = {
        unitConfig.DefaultDependencies = false;
        requiredBy = gatedUnits;
        before = gatedUnits;
        unitConfig.RequiresMountsFor = map (path: "/sysroot${path}") (builtins.attrNames requiredMounts);
        serviceConfig = {
          Type = "oneshot";
          StandardError = "journal+console";
        };
        script = ''
          set -eu
          cd /sysroot
          fail() {
            echo "Persistence check failed: $1" >&2
            exit 1
          }
          check_file() {
            test -f "persist/$1" && test -s "persist/$1" || fail "Missing persistent $1"
            test "$(realpath "persist/$1")" = "/sysroot/persist/$1" || fail "Unsafe path: $1"
          }
          check_mount() {
            local fs root source
            read -r fs root source < <(${pkgs.util-linux}/bin/findmnt -nrv -M "/sysroot$1" -o FSTYPE,FSROOT,SOURCE) &&
              [[ $fs == btrfs && $root == "/$2" && $source -ef ${device} ]] ||
              fail "Expected $2 at /sysroot$1"
          }
          ${lib.concatStringsSep "\n" (
            lib.mapAttrsToList (path: name: "check_mount ${path} ${name}") requiredMounts
          )}
          test "$(stat -c %u:%g:%a .snapshots)" = 0:0:700 || fail "Unsafe snapshot directory"
          for name in etc/machine-id etc/login ${lib.escapeShellArgs accountMaps}; do
            check_file "$name"
          done
          [[ $(cat persist/etc/machine-id) =~ ^[0-9a-f]{32}$ ]] || fail "Invalid machine-id"
          test "$(stat -c %u:%g:%a persist/etc/login)" = 0:0:600 || fail "Unsafe login permissions"
          IFS= read -r hash < persist/etc/login &&
            [[ $hash =~ ${hashPattern} && $(stat -c %s persist/etc/login) == $((''${#hash} + 1)) ]] ||
            fail "Invalid login hash"
        '';
      };
    };

    # passwd replaces shadow by rename, so a file bind mount would break it.
    security.pam.services.passwd.rules.password = {
      unix.control = lib.mkForce "requisite";
      persist = {
        order = config.security.pam.services.passwd.rules.password.unix.order + 1;
        control = "required";
        modulePath = "${pkgs.pam}/lib/security/pam_exec.so";
        args = [
          "seteuid"
          "stdout"
          (toString save)
        ];
      };
    };
    systemd = {
      # A failed bind mount must not silently send writes to disposable root.
      targets.local-fs.unitConfig.RequiresMountsFor = map (d: d.directory) directories;
      suppressedSystemUnits = [ "systemd-machine-id-commit.service" ];
    };
  };
}
