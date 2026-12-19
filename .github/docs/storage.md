# Storage

## During installation

After formatting, `nixos-install` uses the selected drive for the Nix store
and temporary build files.

## What survives a reboot

Stark starts with a fresh root filesystem on each boot. The following
Btrfs subvolumes retain their contents.

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Directory</th>
      <th align="left" width="400">Btrfs subvolume</th>
      <th align="left" width="800">Contents</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>/home</code></td>
      <td><code>@home</code></td>
      <td>Personal files, projects and app data</td>
    </tr>
    <tr>
      <td><code>/nix</code></td>
      <td><code>@nix</code></td>
      <td>Nix store and saved system versions</td>
    </tr>
    <tr>
      <td><code>/persist</code></td>
      <td><code>@persist</code></td>
      <td>Accounts, machine ID, keys and selected service data</td>
    </tr>
    <tr>
      <td><code>/var/tmp</code></td>
      <td><code>@tmp</code></td>
      <td>Temporary files, subject to <a href="#choose-a-work-directory">cleanup</a></td>
    </tr>
  </tbody>
</table>

Check `/etc/stark/persistence.json` to see which service directories persist.

`/persist/.required` lists files needed at boot, including account files
and `etc/machine-id`. If any are missing, [inspect from a live USB](recovery.md#inspect-from-a-live-usb).

## Before rebooting

`stark storage` lists unexpected files on the root filesystem.
Use `stark storage --all` for the full list.

A reboot clears `/tmp`, `/run` and the system journal. Save any logs you
need before rebooting. For example, to save the kernel log, run

```sh
sudo journalctl -b -k > "$HOME/kernel-$(date +%s).log"
```

For a service, use `sudo journalctl -b -u UNIT` instead.

## Disk encryption

LUKS encrypts the LVM pool containing swap and the Btrfs volume
`/dev/pool/root`. The EFI partition at `/boot` is separate and unencrypted.
Both partition labels depend on the [hostname](hosts.md#hostnames-and-partition-labels).

## Swap and hibernation

Swap matches installed RAM rounded up to the next GiB, capped at 8 GiB.
To enable hibernation and remove the cap, set
`systemd.sleep.settings.Sleep.AllowHibernation = true;` in
`hosts/HOSTNAME/default.nix` **before installing**.

Rebuilds don’t resize swap. `/persist/installation.json` records the
original size. Check `lsblk /dev/pool/swap` after adding RAM or before
enabling hibernation on an existing installation.

## Choose a work directory

`/` and `/tmp` are separate in-memory filesystems limited to 2 GiB and
4 GiB respectively. For larger builds, set `TMPDIR` to a private directory
under `/var/tmp`. Cleanup removes idle files after 3 days in `/tmp` and
30 days in `/var/tmp`.

### Agent workspaces and caches

`agent-run` uses the following directories.

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Work</th>
      <th align="left" width="1200">Location</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>Workspaces and assets to keep</td>
      <td><code>~/.local/share/agents</code> (private)</td>
    </tr>
    <tr>
      <td>Temporary files</td>
      <td><code>$TMPDIR</code>, a session directory under <code>~/.cache/agents/scratch</code></td>
    </tr>
    <tr>
      <td>Reusable builds</td>
      <td><code>~/.cache/agents/builds</code></td>
    </tr>
    <tr>
      <td>Private state</td>
      <td><code>~/.local/state/agents</code></td>
    </tr>
  </tbody>
</table>

`systemd-tmpfiles` removes scratch files after 14 idle days and skips locked
sessions.

### Nix builds

Nix optimizes the store weekly and removes unused builds on Sundays.
To keep a build, give it a separate `--out-link` for the project.
