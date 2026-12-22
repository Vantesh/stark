{ pins, ... }:
{
  flake.modules.nixos.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      imports = [ (pins.nixpkgs.outPath + "/nixos/modules/testing/test-instrumentation.nix") ];
      # Disable the test harness's passwordless root.
      users.users.root.hashedPasswordFile = null;
      assertions = [
        {
          assertion = builtins.elem "virtio_blk" config.boot.initrd.availableKernelModules;
          message = "The generated host must load the VM disk driver from hardware.nix.";
        }
      ];
      boot = {
        # Resume from the configured swap device across separate QEMU processes.
        kernelParams = [ "efi=noruntime" ];
        consoleLogLevel = lib.mkForce 7;
        loader.timeout = 0;
        initrd = {
          systemd.contents."/etc/testkey".text = "fixture";
          luks.devices.cryptroot.keyFile = "/etc/testkey";
        };
      };
      systemd.sleep.settings.Sleep.AllowHibernation = true;
      powerManagement.powerDownCommands = "systemctl --no-block stop backdoor.service";
      powerManagement.resumeCommands = "systemctl --no-block restart backdoor.service";
      programs.fish.enable = true;
      home-manager.users.alice = {
        persist.files = [ "/home/alice/.local/state/bash/history" ];
        # The seed command must treat this as a directory, not an option.
        xdg.dataHome = "/home/alice/--help";
      };
      nix.settings.extra-substituters = lib.mkForce [ ];
      environment.systemPackages = with pkgs; [
        git
        jq
        pamtester
      ];
    };
}
