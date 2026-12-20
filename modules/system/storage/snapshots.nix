{ pkgs, ... }:
{
  systemd.tmpfiles.rules = [
    "d /.snapshots/auto 0700 root root -"
    "d /.snapshots/manual 0700 root root -"
  ];

  # btrbk counts the current hour, day and week as zero, inclusively.
  environment.etc."btrbk/btrbk.conf".text = ''
    snapshot_dir /.snapshots/auto
    snapshot_preserve_min latest
    snapshot_preserve 2h 6d 1w
    subvolume /home
    subvolume /persist
  '';

  systemd.services.stark-snapshots = {
    description = "Snapshot home and persistent state";
    startAt = "hourly";
    unitConfig.RequiresMountsFor = "/home /persist /.snapshots";
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.btrbk}/bin/btrbk run";
    };
  };
}
