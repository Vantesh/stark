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
      nix.settings.extra-substituters = lib.mkForce [ ];
      environment.systemPackages = with pkgs; [
        git
        jq
        pamtester
      ];
    };
}
