let
  pins = import ../../.tack { };
  pkgs = pins.nixpkgs.legacyPackages.x86_64-linux;
  inherit (pkgs) lib;
  uid = 1001;
  common = {
    imports = [
      (import ../../profiles/system/sudo.nix).flake.modules.nixos.system
      { options.stark.user = lib.mkOption { default = "alice"; }; }
    ];
    virtualisation = {
      diskImage = null;
      emptyDiskImages = [ 2048 ];
      memorySize = 1500;
    };
    # Disable test-instrumentation's passwordless root, including on the seed VM.
    users.users.root.hashedPasswordFile = null;
    users.users.alice = {
      isNormalUser = true;
      inherit uid;
    };
    boot.supportedFilesystems = [ "btrfs" ];
    environment.systemPackages = with pkgs; [
      cryptsetup
      lvm2
      btrfs-progs
      python3
      pamtester
    ];
  };
  device = "/dev/pool/root";
  swap = "/dev/pool/swap";
  direnv = lib.getExe pkgs.direnv;
  git = lib.getExe pkgs.git;
  layout = import ../../modules/system/storage/disk.nix {
    inherit lib;
    specialArgs = { };
    config.stark.diskId = "0123456789abcdef";
  };
  inherit (layout.config.disko.devices.lvm_vg.pool.lvs.root.content) subvolumes;
  volumes = lib.mapAttrs' (name: v: lib.nameValuePair v.mountpoint name) subvolumes;
  fs = path: name: {
    inherit device;
    fsType = "btrfs";
    neededForBoot = true;
    options = [
      "nodiscard"
      "subvol=${name}"
    ]
    ++ lib.optional (path == "/persist") "x-gvfs-trash";
  };
  client = {
    imports = [
      common
      pins.disko.nixosModules.disko
      ../../modules/system/storage/disk.nix
      pins.preservation.nixosModules.default
      { options.boot.lanzaboote.pkiBundle = lib.mkOption { default = "/var/lib/sbctl"; }; }
      ../../profiles/system/storage/persistence.nix
      pins.home-manager.nixosModules.home-manager
      ../../modules/system/storage/snapshots.nix
      (import ../../profiles/system/logging.nix).flake.modules.nixos.system
    ];
    config = {
      # The rescue VM creates the pool directly on an encrypted virtual disk.
      system.switch.enable = lib.mkForce true;
      disko.enableConfig = false;
      stark.diskId = "0123456789abcdef";
      services.gvfs.enable = true;
      # Missing bind sources must be private and writable before user activation.
      systemd.services.home-manager-alice.preStart = ''
        test "$(stat -c %u:%a /home/alice/Documents)" = ${toString uid}:700
        test "$(stat -c %u:%a /home/alice/.cache)" = ${toString uid}:700
      '';
      # Only take snapshots after the test has written its fixtures.
      systemd.timers.stark-snapshots.wantedBy = lib.mkForce [ ];
      home-manager = {
        useGlobalPkgs = true;
        useUserPackages = true;
        users.alice = {
          imports = [
            (import ../../profiles/system/homeState.nix).flake.modules.homeManager.home
            (import ../../profiles/desktop/default.nix).flake.modules.homeManager.desktop
            (import ../../modules/apps/bash.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/less.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/direnv.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/git).flake.modules.homeManager.home
            (import ../../modules/apps/fish { inherit pins; }).flake.modules.homeManager.shell
            (import ../../modules/agents/opencode { inherit pins; }).flake.modules.homeManager.opencode
          ];
          xdg.enable = true;
          home = {
            stateVersion = lib.trivial.release;
            file.".config/demo/generated".text = "managed";
            file.".cache/demo/index".text = "generated";
          };
          persist.directories = [
            "/home/alice/.local/share/demo"
            "/home/alice/.local/state/stark"
          ];
        };
      };
      preservation.preserveAt."/persist".directories = [
        { directory = "/var/lib/test-service"; }
      ];
      swapDevices = [ { device = swap; } ];
      boot = {
        resumeDevice = swap;
        initrd = {
          services.lvm.enable = true;
          systemd.contents."/etc/testkey".text = "fixture";
          luks.devices.cryptroot = {
            device = "/dev/vda";
            keyFile = "/etc/testkey";
          };
        };
      };
      virtualisation = {
        useDefaultFilesystems = false;
        sharedDirectories = lib.mkForce {
          nix-store = {
            source = builtins.storeDir;
            target = "/nix/.ro-store";
          };
        };
        fileSystems = lib.mapAttrs fs volumes // {
          "/" = {
            fsType = "tmpfs";
            options = [
              "mode=755"
              "nosuid"
              "nodev"
            ];
          };
        };
      };
    };
  };
in
pkgs.testers.runNixOSTest {
  name = "persistence-tmpfs";
  nodes = {
    rescue = {
      imports = [ common ];
    };
    inherit client;
    unsafe = {
      imports = [ client ];
      boot.initrd.systemd.services.check-persistence.preStart = "chmod 0644 /sysroot/persist/etc/login";
    };
    failedresume = {
      imports = [ client ];
      boot.initrd.systemd.services.systemd-hibernate-resume.serviceConfig.ExecStart = [
        ""
        "${pkgs.coreutils}/bin/false"
      ];
    };
    wrong = {
      imports = [ client ];
      virtualisation.fileSystems."/var/cache" =
        lib.mkForce
          client.config.virtualisation.fileSystems."/var/tmp";
    };
    missing = {
      imports = [ client ];
      virtualisation.fileSystems = lib.mkForce (
        removeAttrs client.config.virtualisation.fileSystems [ "/var/cache" ]
      );
    };
    rebuilt = {
      imports = [
        client
        (import ../../flake/keep.nix ./keep)
      ];
      users.users.alice.homeMode = "0700";
    };
  };
  testScript =
    { nodes, ... }:
    let
      stark = import ../../modules/apps/stark/package.nix {
        inherit pkgs;
        inherit (nodes.client.home-manager.users.alice.lib.stark) checkout;
      };
      policy =
        pkgs.writeText "rebuilt-policy.json"
          nodes.rebuilt.environment.etc."stark/home-state.json".text;
    in
    ''
      import shutil

      rescue.wait_for_unit("multi-user.target")
      rescue.succeed("""
        set -eu
        printf fixture | cryptsetup luksFormat --pbkdf pbkdf2 --pbkdf-force-iterations 1000 --batch-mode --key-file=- /dev/vda
        printf fixture | cryptsetup open --key-file=- /dev/vda cryptroot
        vgcreate pool /dev/mapper/cryptroot
        lvcreate -L 128M -n swap pool
        lvcreate -l 100%FREE -n root pool
        mkswap ${swap}
        mkfs.btrfs ${device}
        mkdir /pool
        mount ${device} /pool
        for name in ${lib.escapeShellArgs (lib.attrNames subvolumes)}; do
          btrfs subvolume create "/pool/$name"
          chmod 0755 "/pool/$name"
        done
        persist=/pool/${volumes."/persist"}
        chmod 0700 "$persist" /pool/${volumes."/.snapshots"}
        chmod 1777 /pool/${volumes."/var/tmp"}
        mkdir -p "$persist"/{etc,var/lib/sbctl/keys/db}
        echo alice:First-fixture42 | chpasswd
        cp -p /etc/machine-id "$persist/etc/"
        (umask 077; grep '^alice:' /etc/shadow | cut -d: -f2 > "$persist/etc/login")
        mkdir "$persist/var/lib/nixos"
        cp -p /var/lib/nixos/{uid-map,gid-map,auto-subuid-map} "$persist/var/lib/nixos/"
        echo synthetic > "$persist/var/lib/sbctl/keys/db/db.key"
        touch /pool/${volumes."/var/tmp"}/seed /pool/${volumes."/var/log"}/seed
        touch /pool/${volumes."/var/cache"}/seed /pool/${volumes."/nix"}/marker
        install -d -o alice -g users -m 700 "$persist/home/alice"
        cd "$persist/home/alice"
        runuser -u alice -- unshare --map-auto --map-root-user sh -ec '
          umask 077
          mkdir Projects
          echo layer > Projects/container-layer
          chown 42:42 Projects/container-layer
        '
        cd /
        umount /pool
        vgchange -an pool
        cryptsetup close cryptroot
      """)
      machine_id = rescue.succeed("cat /etc/machine-id")
      ranges = "grep '^alice:' /etc/subuid /etc/subgid"
      original_ranges = rescue.succeed(ranges)
      def check_accounts(current: QemuMachine, password: str) -> None:
          current.succeed(
              "grep -q '^root:!:' /etc/shadow",
              f"echo {password} | pamtester login alice authenticate acct_mgmt",
              f"echo {password} | runuser -u alice -- sudo -k -S test -r /etc/shadow",
          )

      def boot_from(previous: QemuMachine, current: QemuMachine, marker: str) -> None:
          previous.shutdown()
          if previous is rescue:
              for broken in (wrong, missing, unsafe, failedresume):
                  shutil.copyfile(rescue.state_dir / "empty0.qcow2", broken.state_dir / "empty0.qcow2")
          (previous.state_dir / "empty0.qcow2").rename(current.state_dir / "empty0.qcow2")
          current.start()
          current.wait_for_console_text("Switching root", timeout=60)
          current.wait_for_unit("multi-user.target", timeout=70)
          current.wait_for_unit("home-manager-alice.service")
          current.succeed("""
            set -eu
            cd /home/alice
            . .config/user-dirs.dirs
            test "$XDG_PROJECTS_DIR" = /persist/home/alice/Projects
            test "$XDG_DOWNLOAD_DIR" = /persist/home/alice/Downloads
            test "$(stat -c %U:%a /persist/home/alice)" = alice:700
            test "$(stat -c %U:%a /persist/.Trash-${toString uid})" = alice:700
            for dir in Desktop Documents Downloads Music Pictures Public Templates Videos Projects .ssh; do
              test "$(findmnt -nr -M "$dir" -o FSROOT)" = "/@persist/home/alice/$dir"
              test "$(stat -c %U:%a "$dir")" = alice:700
            done
            runuser -u alice -- test ! -r /persist
            runuser -u alice -- test ! -x /persist/etc
            runuser -u alice -- test ! -x /persist/var
            for path in . .config .local .local/share .local/state; do
              test "$(stat -c %U:%a "$path")" = alice:700
              test ! -e "$path/temporary"
              runuser -u alice -- touch "$path/temporary"
            done
            grep -Fx managed .config/demo/generated
            grep -Fx generated .cache/demo/index
            test ! -e .config/demo/settings
            runuser -u alice -- touch .config/demo/settings
            runuser -u alice -- ${stark}/bin/stark inspect home > /tmp/preview
            grep -Fx 'disposable\t.config/demo/settings' /tmp/preview
            grep -Fx 'durable\t.local/share/demo' /tmp/preview
            grep -Fx 'durable\tProjects' /tmp/preview
            grep -Fx 'disposable\ttemporary' /tmp/preview
            mkdir -p /persist/home/alice/.config/disabled
            ${stark}/bin/stark inspect stale > /tmp/stale
            grep -Fx home/alice/.config/disabled /tmp/stale
            mount --bind /tmp /persist/home/alice/.config/disabled
            if ${stark}/bin/stark inspect stale; then exit 1; fi
            umount /persist/home/alice/.config/disabled
          """)
          assert current.succeed(ranges) == original_ranges
          current.succeed(f"""
            set -eu
            runuser -u alice -- unshare --map-auto --map-root-user sh -ec '
              test "$(stat -c %u:%g /persist/home/alice/Projects/container-layer)" = 42:42
              grep -qx layer /persist/home/alice/Projects/container-layer
            '
            runuser -u alice -- test -x /home/alice/.config/opencode/skills/task-management/tasks
            test -f /var/tmp/{marker}
            test -f /var/log/{marker}
            test "$(stat -c %u:%g:%a /var/cache)" = 0:0:755
            test "$(stat -c %U:%a /var/cache/home/alice)" = alice:700
            test -f /var/cache/seed
            test /home/alice/.cache -ef /var/cache/home/alice/.cache
            runuser -u nobody -- test ! -x /var/cache/home/alice/.cache
            test "$(stat -c %u:%g:%a /.snapshots)" = 0:0:700
            runuser -u alice -- test ! -r /.snapshots
            test -f /nix/marker
            test "$(readlink -f ${swap})" = "$(readlink -f $(swapon --noheadings --show=NAME))"
            test ! -e /etc/{marker}
            test ! -e /tmp/{marker}
          """)

      boot_from(rescue, client, "seed")
      check_accounts(client, "First-fixture42")
      # A tiny flake supplies the proposed policy; rebuilt mounts it on the next boot.
      client.succeed("""
        cd /home/alice
        runuser -u alice -- sh -ec '
          mkdir .config/keep-test
          echo sample > .config/keep-test/value
          echo file > .config/keep-file
          chmod 0500 .config/keep-test
          chmod 0400 .config/keep-file
          . .config/user-dirs.dirs
          mkdir -p "$XDG_PROJECTS_DIR/stark/hosts/client"
          cd "$XDG_PROJECTS_DIR/stark"
          ${git} init -q
          cp ${policy} policy.json
          cp ${./keep/persist.json} expected.json
          echo "{\\"directories\\":{},\\"files\\":{}}" > hosts/client/persist.json
          cat > flake.nix <<EOF
          {
            outputs = { self }: {
              nixosConfigurations.client.config.environment.etc."stark/home-state.json".text =
                assert builtins.fromJSON (builtins.readFile ./hosts/client/persist.json) == builtins.fromJSON (builtins.readFile ./expected.json);
                builtins.readFile ./policy.json;
            };
          }
      EOF
          ${git} add .
          cd /
          export NH_OS_FLAKE=/wrong
          export NIX_CONFIG="experimental-features = nix-command flakes"
          echo y | ${stark}/bin/stark keep .config/keep-test .config/keep-file
        '
      """)
      resume_keep = "echo y | runuser -u alice -- ${stark}/bin/stark keep --resume"
      client.fail(resume_keep)
      client.shutdown()
      client.start()
      client.wait_for_unit("multi-user.target")
      client.wait_for_unit("home-manager-alice.service")
      check_accounts(client, "First-fixture42")
      client.fail(resume_keep)
      client.succeed("grep -Fx sample /home/alice/.local/state/stark/keep/pending/.config/keep-test/value")
      personal = "Desktop Documents Downloads Music Pictures Public Templates Videos Projects .ssh .local/share/demo"
      client.succeed(f"""
        cd /home/alice
        runuser -u alice -- sh -ec '
          umask 077
          ${git} config --global user.name Alice
          ${git} config --global user.email alice@example.org
          echo loose > note
          mkdir .local/bin "New folder"
          . .config/user-dirs.dirs
          echo discarded > "$XDG_DOWNLOAD_DIR/discard"
          mv --no-copy "$XDG_DOWNLOAD_DIR/discard" "$XDG_PROJECTS_DIR/discard"
          ${pkgs.glib.bin}/bin/gio trash "$XDG_PROJECTS_DIR/discard"
          for app in bash less; do
            history=.local/state/$app/history
            echo old > "$history"
            echo command > "$history.new"
            mv "$history.new" "$history"
          done
          cd "$XDG_PROJECTS_DIR"
          mkdir trusted denied
          echo "export TRUSTED=yes" > trusted/.envrc
          cp trusted/.envrc denied/
          ${direnv} allow trusted
          ${direnv} allow denied
          # A denial must still win when the previously approved content returns.
          echo changed > denied/.envrc
          ${direnv} deny denied
          cp trusted/.envrc denied/
          cd "$HOME"
          echo value > .config/fish/new
          mv .config/fish/new .config/fish/fish_variables
          echo history > .local/share/fish/fish_history
          for dir do
            mkdir -p "$dir"
            echo durable > "$dir/keep"
          done
        ' sh {personal}
      """)
      original_system = client.succeed("readlink -f /run/booted-system")
      client.succeed("runuser -u alice -- touch /home/alice/.local/share/opencode/session-marker /home/alice/.local/state/opencode/history-marker")
      client.succeed("printf 'First-fixture42\\nSecond-fixture73\\nSecond-fixture73\\n' | runuser -u alice -- passwd")
      client.succeed("grep '^alice:' /etc/shadow | cut -d: -f2 | cmp - /persist/etc/login")
      client.succeed("/run/current-system/bin/switch-to-configuration test >&2")
      check_accounts(client, "Second-fixture73")
      client.succeed("echo registration > /var/lib/test-service/state")
      client.succeed("""
        set -eu
        cd /.snapshots
        runuser -u alice -- sh -c 'umask 077; echo original > /persist/home/alice/Projects/project'
        btrfs subvolume snapshot -r /persist manual/persist.20000101T0000
        btrfs subvolume snapshot -r /persist auto/persist.20000101T0000
        systemctl start stark-snapshots.service
        test -f manual/persist.20000101T0000/home/alice/Projects/project
        test ! -e auto/persist.20000101T0000
        btrfs property get -ts auto/persist.* ro | grep -Fx ro=true
        test "$(ls auto | wc -l)" = 1
        test ! -e auto/persist.*/home/alice/.cache
        grep -Fx discarded auto/persist.*/.Trash-${toString uid}/files/discard
        grep -Fx durable auto/persist.*/home/alice/.local/share/demo/keep
        grep -Fx command auto/persist.*/home/alice/.local/state/bash/history
        test ! -e auto/persist.*/home/alice/note
        echo newer > /persist/home/alice/Projects/project
        rm /var/lib/test-service/state
        mkdir /tmp/recovered
        cp -a auto/persist.*/home/alice/Projects/project auto/persist.*/var/lib/test-service/state /tmp/recovered/
        grep -Fx original /tmp/recovered/project
        test "$(stat -c %U:%a /tmp/recovered/project)" = alice:600
        grep -Fx registration /tmp/recovered/state
        grep -Fx newer /persist/home/alice/Projects/project
        test ! -e /var/lib/test-service/state
        cp -a /tmp/recovered/state /var/lib/test-service/
      """)
      for previous, current, marker in ((client, rebuilt, "first"), (rebuilt, client, "second")):
          previous.succeed(f"touch /etc/{marker} /var/log/{marker}")
          previous.succeed(f"runuser -u alice -- touch /tmp/{marker} /var/tmp/{marker} /home/alice/.cache/{marker}")
          boot_id = previous.succeed("cat /proc/sys/kernel/random/boot_id").strip().replace("-", "")
          previous.succeed(f"runuser -u alice -- systemd-cat echo stark-journal-{marker}", "journalctl --sync")
          boot_from(previous, current, marker)
          check_accounts(current, "Second-fixture73")
          current.succeed(f"""
            set -eu
            cd /home/alice
            test -f .cache/{marker}
            for path in note .local/bin "New folder"; do test ! -e "$path"; done
            grep -Fx discarded /persist/.Trash-${toString uid}/files/discard
            systemctl start user@${toString uid}.service
            runuser -u alice -- env XDG_RUNTIME_DIR=/run/user/${toString uid} sh -ec '
              gio=${pkgs.glib.bin}/bin/gio
              item=$("$gio" list trash:/// | grep discard)
              "$gio" trash --restore "trash:///$item"
              . .config/user-dirs.dirs
              grep -Fx discarded "$XDG_PROJECTS_DIR/discard"
              "$gio" trash "$XDG_PROJECTS_DIR/discard"
            '
            grep -Fx command .local/state/bash/history
            grep -Fx command .local/state/less/history
            runuser -u alice -- sh -ec '
              test "$(${git} config --file .config/git/config user.name)" = Alice
              test "$(${git} config user.email)" = alice@example.org
              test "$(${git} config pull.rebase)" = true
              cd /persist/home/alice/Projects
              cmp trusted/.envrc denied/.envrc
              test "$(${direnv} exec trusted printenv TRUSTED)" = yes
              ${direnv} exec denied sh -c "! printenv TRUSTED"
            '
            grep -Fx value .config/fish/fish_variables
            grep -Fx history .local/share/fish/fish_history
            for dir in {personal}; do
              grep -Fx durable "$dir/keep"
            done
            test "$(stat -c %U:%a .ssh/keep)" = alice:600
          """)
          # The user may have no entries from the current boot yet.
          for reader in ("journalctl -b -1", f"runuser -u alice -- journalctl --user -b {boot_id}"):
              current.succeed(f"{reader} -o cat --no-pager | grep -Fx stark-journal-{marker}")
          if current is rebuilt:
              current.succeed("echo conflict > /home/alice/.config/keep-file")
              current.fail(resume_keep)
              current.succeed("grep -Fx conflict /home/alice/.config/keep-file && test ! -e /home/alice/.config/keep-test/value")
              current.succeed("truncate -s 0 /home/alice/.config/keep-file")
              current.succeed("""
                runuser -u alice -- sh -ec '
                  exec 3</persist/home/alice/.config/keep-file
                  echo y | ${stark}/bin/stark keep --resume 2>&1 | grep -F "Close the app"
                '
              """)
              current.succeed(resume_keep)
              current.succeed("grep -Fx sample /home/alice/.config/keep-test/value")
              current.shutdown()
              current.start()
              current.wait_for_unit("multi-user.target")
              current.wait_for_unit("home-manager-alice.service")
              check_accounts(current, "Second-fixture73")
              current.succeed("grep -Fx file /home/alice/.config/keep-file")
              current.succeed("grep -Fx file /home/alice/.local/state/stark/keep/restored-*/.config/keep-file")
              current.succeed('test "$(stat -c %a /home/alice/.config/keep-file)" = 400')
              current.succeed('test "$(stat -c %a /home/alice/.config/keep-test)" = 500')
              current.succeed("grep -Fx sample /home/alice/.config/keep-test/value")
              assert current.succeed("readlink -f /run/booted-system") != original_system
          else:
              assert current.succeed("readlink -f /run/booted-system") == original_system
          assert current.succeed("cat /etc/machine-id") == machine_id
          current.succeed("grep -qx registration /var/lib/test-service/state")
          current.fail("echo First-fixture42 | pamtester login alice authenticate")
          current.fail("echo First-fixture42 | runuser -u alice -- sudo -k -S id -u")
          current.succeed("grep synthetic /var/lib/sbctl/keys/db/db.key")
          current.succeed("test -f /home/alice/.local/share/opencode/session-marker && test -f /home/alice/.local/state/opencode/history-marker")
      client.succeed("mount --bind /persist/etc /persist/etc; mount -o remount,bind,ro /persist/etc")
      error = client.fail("printf 'Second-fixture73\\nThird-fixture63\\nThird-fixture63\\n' | runuser -u alice -- passwd 2>&1")
      assert "The live password changed, but saving it failed" in error, error
      client.succeed("umount /persist/etc", "echo Third-fixture63 | pamtester login alice authenticate")
      client.shutdown()
      client.start()
      client.wait_for_unit("multi-user.target")
      check_accounts(client, "Second-fixture73")
      client.succeed("""
        set -eu
        seed=var/lib/systemd/random-seed
        test "$(stat -c %u:%g:%a /$seed)" = 0:0:600
        before=$(sha256sum < /$seed)
        systemctl stop systemd-random-seed.service
        test -s /$seed
        test "$(sha256sum < /$seed)" != "$before"
        cmp /$seed /persist/$seed
        rm /persist/etc/login
      """)
      client.shutdown()
      for broken, reason in (
          (client, "Missing persistent etc/login"),
          (unsafe, "Unsafe login permissions"),
          (wrong, "Expected @cache at /sysroot/var/cache"),
          (missing, "Expected @cache at /sysroot/var/cache"),
          (failedresume, "Dependency failed for /sysroot[.]"),
      ):
          broken.start()
          # The mount failure can trigger emergency mode before the diagnostic arrives.
          broken.wait_for_console_text(f"(?s)^(?=.*{reason})(?=.*Reached target Emergency Mode)", timeout=60)
          broken.crash()
    '';
}
