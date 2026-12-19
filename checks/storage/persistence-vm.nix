let
  pins = import ../../.tack { };
  pkgs = pins.nixpkgs.legacyPackages.x86_64-linux;
  inherit (pkgs) lib;
  persistence = import ../../modules/system/storage/_persistence.nix pins;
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
  agents = "/home/alice/.local/share/agents";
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
      persistence
    ];
    config = {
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
    rebuilt = {
      imports = [ client ];
      environment.etc."rebuilt".text = "rebuilt";
    };
  };
  testScript = ''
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
      for n in @home @nix @persist @tmp; do btrfs subvolume create "/pool/$n"; done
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
      runuser -u alice -- mkdir -p /target${agents}
      runuser -u alice -- touch /target${agents}/keep
      for key in db KEK PK; do
        mkdir var/lib/sbctl/keys/$key
        for ext in key pem; do echo synthetic > var/lib/sbctl/keys/$key/$key.$ext; done
      done
      mkdir -m 1777 tmp var/tmp
      touch etc/seed tmp/seed var/tmp/seed nix/marker
      python3 ${../../installer}/seed.py alice /target "$(cat /etc/stark/persistence.json)"
      cmp etc/shadow /pool/@persist/etc/shadow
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
        (previous.state_dir / "empty0.qcow2").rename(current.state_dir / "empty0.qcow2")
        current.start()
        current.wait_for_console_text("Switching root", timeout=60)
        current.wait_for_unit("multi-user.target", timeout=70)
        assert current.succeed(ranges) == original_ranges
        current.succeed(f"""
          set -eu
          runuser -u alice -- unshare --map-auto --map-root-user sh -ec '
            test "$(stat -c %u:%g /home/alice/container-layer)" = 42:42
            grep -qx layer /home/alice/container-layer
          '
          test "$(findmnt -nr -T ${agents}/keep -o TARGET)" = /home
          test -f ${agents}/keep
          test "$(stat -c %u:%g:%a /var/tmp)" = 0:0:1777
          test -f /var/tmp/{marker}
          test -f /nix/marker
          test "$(readlink -f ${swap})" = "$(readlink -f $(swapon --noheadings --show=NAME))"
          test ! -e /etc/{marker}
          test ! -e /tmp/{marker}
        """)

    boot_from(rescue, client, "seed")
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
    client.succeed("runuser -u alice -- touch ${agents}/job")
    client.succeed("printf 'First-fixture42\\nSecond-fixture73\\nSecond-fixture73\\n' | runuser -u alice -- passwd")
    client.succeed("cmp /etc/shadow /persist/etc/shadow")
    client.succeed("echo registration > /var/lib/test-service/state")
    for previous, current, marker in ((client, rebuilt, "first"), (rebuilt, client, "second")):
        previous.succeed(f"touch /etc/{marker} /tmp/{marker} /var/tmp/{marker}")
        boot_from(previous, current, marker)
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
        current.succeed("test -f ${agents}/job")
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
    client.start()
    client.wait_for_console_text("Missing persistent etc/shadow", timeout=60)
    client.crash()
  '';
}
