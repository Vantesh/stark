let
  pins = import ../../.tack { };
  pkgs = pins.nixpkgs.legacyPackages.x86_64-linux;
  inherit (pkgs) lib;
  installer = pkgs.callPackage ../../installer { revision = ""; };
  disk = {
    size = 65536;
    driveConfig.deviceExtraOpts.serial = "target";
  };
  ramGiB = 6;
  # Populate the offline guest store with the target's build dependencies.
  target = pins.nixpkgs.lib.nixosSystem {
    system = "x86_64-linux";
    modules = [
      (import ../../profiles/storage.nix { inherit pins; }).flake.modules.nixos.storage
      (import ../../modules/system/boot.nix { inherit pins; }).flake.modules.nixos.system
      (import ../../modules/system/nix.nix).flake.modules.nixos.system
      (import ../../modules/system/sudo.nix).flake.modules.nixos.system
      (import ./guest.nix { inherit pins; }).flake.modules.nixos.desktop
      pins.home-manager.nixosModules.home-manager
      (import ../../modules/system/preservation.nix { inherit pins; }).flake.modules.nixos.system
      { options.stark.user = lib.mkOption { default = "alice"; }; }
      (pins.nixpkgs.outPath + "/nixos/modules/profiles/qemu-guest.nix")
      {
        config = {
          disko.devices.disk.main.device = lib.mkForce "/dev/disk/by-id/virtio-target";
          disko.devices.lvm_vg.pool.lvs.swap.size = "${toString ramGiB}G";
          networking.hostName = "atlas";
          home-manager = {
            useGlobalPkgs = true;
            useUserPackages = true;
            sharedModules = [
              (import ../../modules/system/homeState.nix).flake.modules.homeManager.home
              { home.stateVersion = lib.trivial.release; }
            ];
          };
          system.stateVersion = lib.trivial.release;
          users.users.alice = {
            isNormalUser = true;
            shell = pkgs.fish;
          };
        };
      }
    ];
  };
  inherit (target.config.system.build) toplevel destroyFormatMount;
  source = lib.fileset.toSource {
    root = ../../.;
    fileset = lib.fileset.unions [
      ../../.tack
      ../../flake.nix
      (lib.fileset.fileFilter (file: !file.hasExt "pyc") ../../installer)
      ../../flake
      ../../profiles/storage.nix
      ../../modules/home.nix
      ../../modules/system/storage
      ../../modules/system/homeState.nix
      ../../modules/system/preservation.nix
      ../../modules/system/boot.nix
      ../../modules/system/nix.nix
      ../../modules/system/sudo.nix
    ];
  };
  guest.virtualisation = {
    diskImage = null;
    emptyDiskImages = [ disk ];
    useEFIBoot = true;
    directBoot.enable = false;
    # Even an unmounted virtio-fs device blocks hibernation.
    sharedDirectories = lib.mkForce { };
    memorySize = 2048;
  };
in
pkgs.testers.runNixOSTest {
  name = "fresh-install";
  nodes = {
    first = guest;
    second = guest;
    live = {
      system.nixos.variant_id = "installer";
      virtualisation = {
        diskImage = null;
        useEFIBoot = true;
        writableStore = true;
        memorySize = ramGiB * 1024;
        cores = 4;
        emptyDiskImages = [
          disk
          {
            size = 64;
            driveConfig.deviceExtraOpts.serial = "keep";
          }
        ];
        additionalPaths = [
          toplevel
          destroyFormatMount
          pkgs.stdenvNoCC
          pkgs.makeBinaryWrapper
          pkgs.lndir
          pkgs.shellcheck-minimal
          pkgs.perlPackages.ConfigIniFiles
          pkgs.perlPackages.FileSlurp
          pins.nixpkgs.outPath
          pins.disko.outPath
          pins.home-manager.outPath
          pins.preservation.outPath
          pins.flake-parts.outPath
          pins.lanzaboote.outPath
        ]
        ++ target.config.system.checks;
      };
      nix.settings = {
        substituters = lib.mkForce [ ];
        # Reuse local build inputs from the offline guest, including buildEnv outputs.
        always-allow-substitutes = true;
        experimental-features = [
          "nix-command"
          "flakes"
        ];
      };
      environment.systemPackages = with pkgs; [
        git
        mkpasswd
        (python3.withPackages (ps: [ ps.pexpect ]))
        cryptsetup
        lvm2
        btrfs-progs
        nixos-install-tools
      ];
    };
  };
  testScript = ''
    from datetime import timedelta
    live.wait_for_unit("multi-user.target")
    live.succeed(r"""
      set -eu
      cp -r ${source} /root/project
      cd /root/project
      chmod -R u+w .
      cp ${./guest.nix} profiles/desktop.nix
      echo '{
        flake.modules.nixos = {
          shell = { };
          desktopPolicy = { };
        };
        imports = [
          ../modules/home.nix
          ../modules/system/boot.nix
          ../modules/system/homeState.nix
          ../modules/system/preservation.nix
          ../modules/system/nix.nix
          ../modules/system/sudo.nix
          ./storage.nix
          ./desktop.nix
        ];
      }' > profiles/default.nix
      git init -b main
      git add .
      git -c user.name=test -c user.email=test@example.org commit -m fixture
      touch private-untracked
      echo untouched >/dev/disk/by-id/virtio-target
      python3 - <<'PY'
    import json, pexpect, shutil, subprocess, sys
    from pathlib import Path

    target = "/dev/disk/by-id/virtio-target"
    keep = "/dev/disk/by-id/virtio-keep"

    def start(new=False):
        p = pexpect.spawn("${lib.getExe installer} --local .", encoding="utf8", timeout=480)
        p.setwinsize(50, 240)
        p.logfile_read = sys.stdout
        p.expect("Host number")
        if new:
            p.sendline("n")
            p.expect("Hostname:")
            p.sendline("atlas")
            p.sendline("alice")
        else:
            p.sendline("1")
        p.expect(r"(\d+)\. " + target + " ")
        number = p.match[1]
        p.expect("Choose the drive")
        p.sendline(number)
        p.expect_exact("Set password (alice)")
        for _ in range(2):
            p.expect("[Pp]assword: ")
            p.sendline("Test-guest-782!")
        assert p.expect_exact(["Type ERASE to erase " + target + ":", "root?", "Set password (root)"]) == 0
        return p

    def snapshot():
        # The default PV label and metadata precede the first data extent.
        with open(target, "rb") as disk:
            return disk.read(4 * 1024**2), subprocess.check_output(["sha256sum", keep])

    def refused(p, reply, message):
        before = snapshot()
        p.sendline(reply)
        p.expect(message)
        if message != "Installation cancelled":
            p.sendline("")
        p.expect(pexpect.EOF)
        p.close()
        assert p.exitstatus == 1
        assert snapshot() == before
        assert not Path(target + "-part1").exists()

    live_used = shutil.disk_usage("/nix/store").used
    before = snapshot()
    refused(start(new=True), "", "Installation cancelled")
    assert snapshot() == before
    p = start()
    subprocess.run(["vgcreate", "pool", keep], check=True)
    subprocess.run(["lvcreate", "-an", "-Zn", "-L8M", "-n", "root", "pool"], check=True)
    assert not Path("/dev/pool").exists()
    refused(p, "ERASE", "LVM volume group pool")
    with open(target, "rb") as disk:
        assert disk.read(10) == b"untouched\n"
    subprocess.run(["vgrename", "pool", "other"], check=True)
    p = start()
    subprocess.run(["vgextend", "other", target], check=True)
    refused(p, "ERASE", "LVM or ZFS member")
    subprocess.run(["vgreduce", "other", target], check=True)
    subprocess.run(["pvremove", target], check=True)
    subprocess.run(["udevadm", "settle"], check=True)
    # Reinstall over a locked LUKS container with a conflicting VG inside.
    subprocess.run(["sfdisk", target], input=b"label: gpt\n,1G\n,\n", check=True)
    subprocess.run(["udevadm", "settle"], check=True)
    luks = target + "-part2"
    subprocess.run(["cryptsetup", "luksFormat", "--batch-mode", luks, "-"], input=b"old", check=True)
    subprocess.run(["cryptsetup", "open", "--key-file=-", luks, "cryptroot"], input=b"old", check=True)
    subprocess.run(["vgcreate", "pool", "/dev/mapper/cryptroot"], check=True)
    subprocess.run(["lvcreate", "-L8M", "-n", "root", "pool"], check=True)
    subprocess.run(["vgchange", "-an", "pool"], check=True)
    subprocess.run(["cryptsetup", "close", "cryptroot"], check=True)
    subprocess.run(["udevadm", "settle"], check=True)
    before = subprocess.check_output(["sha256sum", keep])
    policy = Path("hosts/atlas/persist.json")
    policy.write_text(json.dumps({"directories": {".config/example": "0700"}, "files": {}}))
    subprocess.run(["git", "add", "-N", policy], check=True)
    p = start()
    p.sendline("ERASE")
    for _ in range(2):
        p.expect("Enter password for .*?: ")
        p.sendline("fixture")

    p.expect("Build and install on the SSD")
    p.expect("Installation complete")
    p.expect(pexpect.EOF)
    p.close()
    assert p.exitstatus == 0
    growth = shutil.disk_usage("/nix/store").used - live_used
    assert growth < 512 * 1024**2, f"Live store grew by {growth // 1024**2} MiB"
    assert subprocess.check_output(["sha256sum", keep]) == before
    PY
      cd /run/stark-install
      # The installed host includes the generated configuration, unlike the offline fixture.
      profile=/nix/var/nix/profiles/system
      system=$(chroot . "$profile/sw/bin/readlink" -f "$profile")
      test -d ".$system"
      test ! -e "$system"
      test "$(findmnt -nr -M "$PWD" -o FSTYPE)" = tmpfs
      for path in persist var/tmp var/log var/cache .snapshots; do
        if mountpoint -q "$path"; then exit 1; fi
      done
      touch etc/seed
      mount --mkdir -o subvolid=5 /dev/pool/root /mnt
      cd /mnt
      test "$(echo @*)" = "@cache @home @log @nix @persist @snapshots @tmp"
    """, timeout=timedelta(minutes=15))
    def identity(prefix: str) -> str:
        return f"cat {prefix}/etc/machine-id; grep '^alice:' {prefix}/etc/passwd {prefix}/etc/shadow -h | sha256sum"

    live.succeed("test ! -e /mnt/@home/alice/.local/state", "test -d /mnt/@persist/home/alice/.local/state/nix")
    seeded = live.succeed(identity("/mnt/@persist"))
    live.succeed("umount /mnt")
    previous = live
    for current, marker in [(first, "seed"), (second, "first")]:
        previous.shutdown()
        (previous.state_dir / "empty0.qcow2").rename(current.state_dir / "empty0.qcow2")
        current.start()
        current.wait_for_unit("multi-user.target", timeout=timedelta(seconds=90))
        current.fail("echo 'Test-guest-782!' | pamtester login root authenticate")
        current.fail("echo wrong | pamtester login alice authenticate")
        for command in ("id -u", "-i id -u", "su -c 'id -u'"):
            current.fail(f"runuser -u alice -- sudo -k -n {command}")
            current.fail(f"echo wrong | runuser -u alice -- sudo -k -S {command}")
            uid = current.succeed(f"echo 'Test-guest-782!' | runuser -u alice -- sudo -k -S {command} 2>/dev/null")
            assert uid.strip() == "0", uid
        current.succeed(f"""
          set -eu
          test "$(hostname)" = atlas
          grep -q '^root:!:' /etc/shadow
          grep -q '^root:!:' /persist/etc/shadow
          echo 'Test-guest-782!' | pamtester login alice authenticate acct_mgmt
          grep '^install:' /run/current-system/stark-source
          test "$(findmnt -nr -M / -o FSTYPE)" = tmpfs
          test "$(findmnt -nr -M /tmp -o FSTYPE)" = tmpfs
          test "$(findmnt -nr -M /home -o FSROOT)" = /@home
          test "$(findmnt -nr -M /nix -o FSROOT)" = /@nix
          test "$(findmnt -nr -M /persist -o FSROOT)" = /@persist
          test "$(findmnt -nr -M /var/tmp -o FSROOT)" = /@tmp
          test "$(findmnt -nr -M /var/log -o FSROOT)" = /@log
          test "$(findmnt -nr -M /var/cache -o FSROOT)" = /@cache
          test "$(findmnt -nr -M /home/alice/.cache -o FSROOT)" = /@cache/users/alice
          for path in .config --help .local/state; do
            test "$(findmnt -nr -M /home/alice/$path -o FSTYPE)" = tmpfs
          done
          test /home/alice/.local/state/nix -ef /persist/home/alice/.local/state/nix
          test /home/alice/.local/state/bash/history -ef /persist/home/alice/.local/state/bash/history
          test ! -e /home/alice/.config/session
          test "$(findmnt -nr -M /.snapshots -o FSROOT)" = /@snapshots
          test "$(stat -c %U:%a /home/alice/.cache)" = alice:700
          test "$(stat -c %u:%g:%a /.snapshots)" = 0:0:700
          test "$(stat -c %u:%g:%a /var/log)" = 0:0:755
          test "$(readlink -f /dev/pool/swap)" = "$(readlink -f $(swapon --noheadings --show=NAME))"
          swap=$(lsblk -bdno SIZE /dev/pool/swap)
          test "$swap" = "${toString (ramGiB * 1024 * 1024 * 1024)}"
          test "$(jq -e .swapBytes /persist/installation.json)" = "$swap"
          grep -q '"/var/lib/nixos"' /etc/stark/persistence.json
          test -s /persist/.required
          while read -r path; do test -s "/persist/$path"; done </persist/.required
          cd /home/alice/Projects/stark
          src=/run/current-system/src
          test -L "$src"
          test ! -e "$src/.git"
          test ! -e "$src/private-untracked"
          cmp hosts/atlas/hardware.nix "$src/hosts/atlas/hardware.nix"
          cmp hosts/atlas/persist.json "$src/hosts/atlas/persist.json"
          test "$(stat -c %U .)" = alice
          staged=$(runuser -u alice -- git diff --cached --name-only)
          test "$staged" = "$(printf '%s\\n' hosts/atlas/default.nix hosts/atlas/hardware.nix hosts/atlas/persist.json)"
          test ! -e /etc/{marker}
        """)
        assert current.succeed(identity("")) == seeded
        if current is first:
            current.succeed("""
              set -eu
              profile=/nix/var/nix/profiles/system
              before=$(readlink -f "$profile")
              systemctl start nix-gc.service
              test "$(readlink -f "$profile")" = "$before"
              test -x "$before/bin/switch-to-configuration"
              test -s "$before/src/flake.nix"
            """)
            current.succeed("touch /etc/first /home/alice/.config/session")
            current.execute("systemctl hibernate >&2 &", check_return=False)
            current.wait_for_shutdown(timeout=timedelta(seconds=90))
            current.start()
            current.succeed("test -f /etc/first", "test -f /home/alice/.config/session")
        previous = current
  '';
}
