let
  pins = import ../../.tack { };
  pkgs = pins.nixpkgs.legacyPackages.x86_64-linux;
  inherit (pkgs) lib;
  stark = import ../../modules/apps/stark/package.nix { inherit pkgs; };
  common = {
    virtualisation = {
      diskImage = null;
      emptyDiskImages = [ 2048 ];
      memorySize = 1500;
    };
    users.users.alice = {
      isNormalUser = true;
      uid = 1000;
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
  fs = name: {
    inherit device;
    fsType = "btrfs";
    neededForBoot = true;
    options = [
      "nodiscard"
      "subvol=@${name}"
    ];
  };
  client = {
    imports = [
      common
      pins.preservation.nixosModules.default
      ../../modules/system/storage/persistence.nix
      pins.home-manager.nixosModules.home-manager
      ../../modules/system/storage/snapshots.nix
      (import ../../modules/system/logging.nix).flake.modules.nixos.system
    ];
    options.stark.user = lib.mkOption { default = "alice"; };
    config = {
      # Only take snapshots after the test has written its fixtures.
      systemd.timers.stark-snapshots.wantedBy = lib.mkForce [ ];
      home-manager = {
        useGlobalPkgs = true;
        useUserPackages = true;
        users.alice = {
          imports = [
            (import ../../modules/system/homeState.nix).flake.modules.homeManager.home
            (import ../../modules/desktop/default.nix).flake.modules.homeManager.desktop
            (import ../../modules/apps/bash.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/less.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/direnv.nix).flake.modules.homeManager.shell
            (import ../../modules/apps/git).flake.modules.homeManager.home
            (import ../../modules/apps/fish { inherit pins; }).flake.modules.homeManager.shell
            (import ../../modules/agents/opencode { inherit pins; }).flake.modules.homeManager.opencode
          ];
          xdg.enable = true;
          home.stateVersion = lib.trivial.release;
          home.file.".config/demo/generated".text = "managed";
          persist.directories = [ "/home/alice/.local/share/demo" ];
        };
      };
      preservation.preserveAt."/persist".directories = [
        { directory = "/var/lib/test-service"; }
      ];
      swapDevices = [ { device = swap; } ];
      boot = {
        resumeDevice = swap;
        tmp = {
          useTmpfs = true;
          tmpfsSize = "4G";
        };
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
        fileSystems = {
          "/" = {
            device = "tmpfs";
            fsType = "tmpfs";
            options = [
              "mode=755"
              "size=2G"
            ];
          };
          "/home" = fs "home";
          "/nix" = fs "nix";
          "/persist" = fs "persist";
          "/var/tmp" = fs "tmp";
          "/var/log" = fs "log";
          "/var/cache" = fs "cache";
          "/.snapshots" = fs "snapshots";
        };
      };
    };
  };
in
pkgs.testers.runNixOSTest {
  name = "persistence-tmpfs";
  nodes = {
    rescue = { nodes, ... }: {
      environment.etc."stark/persistence.json".text =
        nodes.client.environment.etc."stark/persistence.json".text;
      imports = [ common ];
    };
    inherit client;
    wrong = {
      imports = [ client ];
      virtualisation.fileSystems."/var/cache" = lib.mkForce (fs "tmp");
    };
    missing = {
      imports = [ client ];
      virtualisation.fileSystems = lib.mkForce (
        removeAttrs client.config.virtualisation.fileSystems [ "/var/cache" ]
      );
    };
    rebuilt = {
      imports = [ client ];
      environment.etc."rebuilt".text = "rebuilt";
    };
  };
  testScript = ''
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
      for n in @home @nix @persist @tmp @log @cache @snapshots; do btrfs subvolume create "/pool/$n"; done
      mount --mkdir -t tmpfs -o size=2G,mode=755 tmpfs /target
      cd /target
      mkdir -p etc home nix var/lib/{systemd,sbctl/keys}
      mount -o subvol=@home ${device} home
      mount -o subvol=@nix ${device} nix
      printf '%s\n' alice:First-fixture42 root:First-fixture42 | chpasswd
      cp -p /etc/{machine-id,passwd,group,shadow,subuid,subgid} etc/
      cp -a /var/lib/nixos var/lib/
      cp -a /home/alice home/
      runuser -u alice -- unshare --map-auto --map-root-user sh -ec '
        umask 077
        echo layer > home/alice/container-layer
        chown 42:42 home/alice/container-layer
      '
      for key in db KEK PK; do
        mkdir var/lib/sbctl/keys/$key
        for ext in key pem; do echo synthetic > var/lib/sbctl/keys/$key/$key.$ext; done
      done
      mkdir -m 1777 tmp var/tmp
      mkdir -p var/log var/cache
      touch var/cache/seed
      runuser -u alice -- mkdir -p home/alice/.cache
      runuser -u alice -- touch home/alice/.cache/seed
      touch etc/seed tmp/seed var/tmp/seed var/log/seed nix/marker
      python3 ${../../installer}/seed.py alice /target "$(cat /etc/stark/persistence.json)"
      cmp etc/shadow /pool/@persist/etc/shadow
      test ! -e home/alice/.cache/seed
      grep -Fx etc/shadow /pool/@persist/.required
      test ! -e /pool/@persist/var/lib/systemd/random-seed
      cd /
      umount -R /target
      umount /pool
      vgchange -an pool
      cryptsetup close cryptroot
    """)
    mid = rescue.succeed("cat /etc/machine-id")
    ranges = "grep '^alice:' /etc/subuid /etc/subgid"
    original_ranges = rescue.succeed(ranges)
    def boot_from(previous: QemuMachine, current: QemuMachine, marker: str) -> None:
        previous.shutdown()
        if previous is rescue:
            # Give each bad mount an otherwise bootable disk.
            for broken in (wrong, missing):
                shutil.copyfile(rescue.state_dir / "empty0.qcow2", broken.state_dir / "empty0.qcow2")
        (previous.state_dir / "empty0.qcow2").rename(current.state_dir / "empty0.qcow2")
        current.start()
        current.wait_for_console_text("Switching root", timeout=60)
        current.wait_for_unit("multi-user.target", timeout=70)
        current.wait_for_unit("home-manager-alice.service")
        current.succeed("""
          set -eu
          cd /home/alice
          for path in .config .local/share .local/state; do
            test "$(findmnt -nr -M "$path" -o FSTYPE)" = tmpfs
            test "$(stat -c %U:%a "$path")" = alice:700
            test ! -e "$path/temporary"
            runuser -u alice -- touch "$path/temporary"
          done
          grep -Fx managed .config/demo/generated
          test ! -e .config/demo/settings
          runuser -u alice -- touch .config/demo/settings
          runuser -u alice -- ${stark}/bin/stark inspect home > /tmp/preview
          grep -Fx 'disposable\t.config/demo/settings' /tmp/preview
          grep -Fx 'durable\t.local/share/demo' /tmp/preview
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
            test "$(stat -c %u:%g /home/alice/container-layer)" = 42:42
            grep -qx layer /home/alice/container-layer
          '
            runuser -u alice -- test -x /home/alice/.config/opencode/skills/task-management/tasks
          test "$(stat -c %u:%g:%a /var/tmp)" = 0:0:1777
          test -f /var/tmp/{marker}
          test -f /var/log/{marker}
          test "$(stat -c %u:%g:%a /var/cache)" = 0:0:755
          test "$(stat -c %U:%a /var/cache/users/alice)" = alice:700
          test -f /var/cache/seed
          test /home/alice/.cache/{marker} -ef /var/cache/users/alice/{marker}
          runuser -u nobody -- test ! -r /var/cache/users/alice/{marker}
          test "$(stat -c %u:%g:%a /.snapshots)" = 0:0:700
          runuser -u alice -- test ! -r /.snapshots
          test -f /nix/marker
          test "$(readlink -f ${swap})" = "$(readlink -f $(swapon --noheadings --show=NAME))"
          test ! -e /etc/{marker}
          test ! -e /tmp/{marker}
        """)

    boot_from(rescue, client, "seed")
    personal = "Desktop Documents Downloads Music Pictures Public Templates Videos Projects .ssh .local/bin .local/share/demo 'New folder'"
    client.succeed(f"""
      cd /home/alice
      runuser -u alice -- sh -ec '
        umask 077
        ${git} config --global user.name Alice
        ${git} config --global user.email alice@example.org
        ${git} init project-repo
        ${git} -C project-repo commit --allow-empty -m initial
        echo loose > note
        echo discarded > discard
        ${pkgs.glib.bin}/bin/gio trash discard
        test -L .local/share/Trash
        test "$(stat -Lc %U:%a .local/share/Trash)" = alice:700
        for app in bash less; do
          history=.local/state/$app/history
          echo old > "$history"
          echo command > "$history.new"
          mv "$history.new" "$history"
        done
        mkdir trusted denied
        echo "export TRUSTED=yes" > trusted/.envrc
        cp trusted/.envrc denied/
        ${direnv} allow trusted
        ${direnv} allow denied
        # A denial must still win when the previously approved content returns.
        echo changed > denied/.envrc
        ${direnv} deny denied
        cp trusted/.envrc denied/
        echo value > .config/fish/new
        mv .config/fish/new .config/fish/fish_variables
        echo history > .local/share/fish/fish_history
        for dir do
          mkdir -p "$dir"
          echo durable > "$dir/keep"
        done
      ' sh {personal}
    """)
    original = client.succeed("readlink -f /run/booted-system")
    key = "var/lib/systemd/credential.secret"
    client.succeed(f"""
      set -eu
      rm -f /{key}
      systemd-creds setup
      sha256sum < /{key} > /home/alice/secret.sha256
    """)
    client.wait_until_succeeds(f"cmp /{key} /persist/{key} && grep -Fx {key} /persist/.required", timeout=30)
    client.succeed(f"rm /{key}", "echo 'watcher:x:12345:' >> /etc/group")
    client.wait_until_succeeds("grep -Fx 'watcher:x:12345:' /persist/etc/group", timeout=30)
    client.succeed(f"sha256sum -c /home/alice/secret.sha256 < /persist/{key}")
    client.succeed("echo First-fixture42 | pamtester login alice authenticate")
      client.succeed("runuser -u alice -- touch /home/alice/.local/share/opencode/session-marker /home/alice/.local/state/opencode/history-marker")
    # passwd must save synchronously, even without the account watcher.
    client.succeed("systemctl stop save-accounts.path save-accounts.service")
    client.succeed("printf 'First-fixture42\\nSecond-fixture73\\nSecond-fixture73\\n' | runuser -u alice -- passwd")
    client.succeed("cmp /etc/shadow /persist/etc/shadow")
    client.succeed("echo registration > /var/lib/test-service/state")
    client.succeed("""
      set -eu
      systemctl cat stark-snapshots.timer | grep -Fx OnCalendar=hourly
      cd /.snapshots
      runuser -u alice -- sh -c 'umask 077; echo original > /home/alice/project'
      btrfs subvolume snapshot -r /home manual/home.20000101T0000
      for name in home persist; do
        btrfs subvolume snapshot -r /$name auto/$name.20000101T0000
      done
      systemctl start stark-snapshots.service
      test -f manual/home.20000101T0000/alice/project
      for name in home persist; do
        test ! -e auto/$name.20000101T0000
        btrfs property get -ts auto/$name.* ro | grep -Fx ro=true
      done
      test "$(ls auto | wc -l)" = 2
      test ! -e auto/home.*/alice/.cache/seed
      grep -Fx discarded auto/home.*/alice/.local/Trash/files/discard
      grep -Fx durable auto/persist.*/home/alice/.local/share/demo/keep
      grep -Fx command auto/persist.*/home/alice/.local/state/bash/history
      for path in .config .local/share .local/state; do
        test -z "$(ls -A auto/home.*/alice/$path)"
      done
      echo newer > /home/alice/project
      rm /var/lib/test-service/state
      mkdir /tmp/recovered
      cp -a auto/home.*/alice/project auto/persist.*/var/lib/test-service/state /tmp/recovered/
      grep -Fx original /tmp/recovered/project
      test "$(stat -c %U:%a /tmp/recovered/project)" = alice:600
      grep -Fx registration /tmp/recovered/state
      grep -Fx newer /home/alice/project
      test ! -e /var/lib/test-service/state
      cp -a /tmp/recovered/state /var/lib/test-service/
    """)
    for previous, current, marker in ((client, rebuilt, "first"), (rebuilt, client, "second")):
        previous.succeed(f"touch /etc/{marker} /tmp/{marker} /var/tmp/{marker} /var/log/{marker}")
        previous.succeed(f"runuser -u alice -- touch /home/alice/.cache/{marker}")
        boot_id = previous.succeed("cat /proc/sys/kernel/random/boot_id").strip().replace("-", "")
        previous.succeed(f"runuser -u alice -- systemd-cat echo stark-journal-{marker}", "journalctl --sync")
        boot_from(previous, current, marker)
        current.succeed(f"""
          set -eu
          cd /home/alice
          grep -Fx loose note
          grep -Fx discarded .local/share/Trash/files/discard
          grep -Fx command .local/state/bash/history
          grep -Fx command .local/state/less/history
          runuser -u alice -- sh -ec '
            test "$(${git} config --file .config/git/config user.name)" = Alice
            test "$(${git} config user.email)" = alice@example.org
            test "$(${git} config pull.rebase)" = true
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
        current.succeed("systemctl is-active systemd-journal-flush.service")
        # The user may have no entries from the current boot yet.
        for reader in ("journalctl -b -1", f"runuser -u alice -- journalctl --user -b {boot_id}"):
            current.succeed(f"{reader} -o cat --no-pager | grep -Fx stark-journal-{marker}")
        if current is rebuilt:
            assert current.succeed("readlink -f /run/booted-system") != original
            current.succeed("test -e /etc/rebuilt")
        else:
            assert current.succeed("readlink -f /run/booted-system") == original
            current.succeed("test ! -e /etc/rebuilt")
        assert current.succeed("cat /etc/machine-id") == mid
        current.succeed("grep -qx registration /var/lib/test-service/state")
        current.succeed("echo Second-fixture73 | pamtester login alice authenticate")
        current.fail("echo First-fixture42 | pamtester login alice authenticate")
        current.succeed(f"sha256sum -c /home/alice/secret.sha256 < /{key}")
        current.succeed("grep synthetic /var/lib/sbctl/keys/db/db.key")
          current.succeed("test -f /home/alice/.local/share/opencode/session-marker && test -f /home/alice/.local/state/opencode/history-marker")
    client.succeed("""
      set -eu
      systemctl stop save-accounts.path save-accounts.service
      seed=var/lib/systemd/random-seed
      grep -Fx "$seed" /persist/.required
      test "$(stat -c %u:%g:%a /$seed)" = 0:0:600
      before=$(sha256sum < /$seed)
      systemctl stop systemd-random-seed.service
      test -s /$seed
      test "$(sha256sum < /$seed)" != "$before"
      cmp /$seed /persist/$seed
      rm /persist/etc/shadow
    """)
    client.shutdown()
    for broken in (client, wrong, missing):
        reason = "Missing persistent etc/shadow" if broken is client else "Expected @cache at /sysroot/var/cache"
        broken.start()
        # The mount failure can trigger emergency mode before the diagnostic arrives.
        broken.wait_for_console_text(f"(?s)^(?=.*{reason})(?=.*Reached target Emergency Mode)", timeout=60)
        broken.crash()
  '';
}
