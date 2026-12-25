{ pins, lib, ... }:
let
  networking = (import ../../profiles/system/networking.nix { inherit lib; }).flake.modules.nixos;
in
{
  flake.modules.nixos.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      imports = [
        (pins.nixpkgs.outPath + "/nixos/modules/testing/test-instrumentation.nix")
        networking.system
        networking.desktopPolicy
        (import ../../profiles/system/power.nix { inherit pins; }).flake.modules.nixos.desktopPolicy
        (import ../../profiles/system/secrets.nix { inherit pins; }).flake.modules.nixos.secrets
      ];
      # The offline guest must reuse the prebuilt initrd, including its partition labels.
      stark.diskId = lib.mkForce "0123456789abcdef";
      # Disable the test harness's passwordless root.
      users.users.root.hashedPasswordFile = null;
      assertions = [
        {
          assertion = builtins.elem "virtio_blk" config.boot.initrd.availableKernelModules;
          message = "The generated host must load the VM disk driver from hardware.nix.";
        }
      ];
      boot = {
        kernelParams = [
          # Resume from the configured swap device across separate QEMU processes.
          "efi=noruntime"
          # A new QEMU process resets the KVM scheduler clock, stalling CPU accounting.
          "no-kvmclock"
        ];
        consoleLogLevel = lib.mkForce 7;
        loader.timeout = 0;
        initrd = {
          systemd.contents."/etc/testkey".text = "fixture";
          luks.devices.cryptroot.keyFile = "/etc/testkey";
        };
      };
      systemd.sleep.settings.Sleep.AllowHibernation = true;
      powerManagement.powerDownCommands = "systemctl --no-block stop backdoor.service";
      # The test driver's shell can disconnect across QEMU processes.
      powerManagement.resumeCommands = ''
        if test -f /etc/first && test -f /home/alice/.config/session; then
          echo "<5>Resumed with both tmpfs markers" >/dev/kmsg
        else
          echo "<3>Missing tmpfs markers after resume" >/dev/kmsg
        fi
        systemctl --no-block poweroff
      '';
      programs.fish.enable = true;
      systemd.tmpfiles.rules = [ "f /home/alice/.config/temporary 0600 alice users -" ];
      home-manager.users.alice.xdg.configFile."generated".text = "fixture";
      home-manager.users.alice.persist.files = [ "/home/alice/.local/state/bash/history" ];
      nix.settings.extra-substituters = lib.mkForce [ ];
      environment.systemPackages = with pkgs; [
        git
        jq
        pamtester
      ];
    };
}
