# Installing Stark

> [!WARNING]
> **Back up your data.** Installation erases the selected drive, including
> any TPM unlock token. This layout requires a fresh install. Do not switch
> an existing system to it. Copy your home and persistent data off the drive first.

Stark requires an x86-64 machine with UEFI, an internet connection and
52 GiB of disk space plus [swap](storage.md#swap-and-hibernation).

## Install from USB

Disable Secure Boot and boot the [NixOS USB drive](https://nixos.org/download/)
in UEFI mode. Connect to the internet and run `sudo vgs`.

If you’re reinstalling, leave the drive locked.
Stop if `sudo vgs` fails or lists `pool`.
Disconnect unrelated drives using `pool` or `cryptroot`.

If needed, run `nix-shell -p python3 git` to get Python and Git.

```sh
git clone https://github.com/Vantesh/stark.git
cd stark
./install --help
```

### Pick a host

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Installation</th>
      <th align="left" width="1200">Command</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>New desktop</td>
      <td><code>./install --generate HOSTNAME</code>, review the host, then run <code>./install --host HOSTNAME</code></td>
    </tr>
    <tr>
      <td><a href="hosts.md#saved-hosts">Saved host</a></td>
      <td><code>./install --host HOSTNAME</code></td>
    </tr>
    <tr>
      <td>Headless system or SSH on first boot</td>
      <td><a href="hosts.md#custom-host">Create a host</a>, then use the saved host command.</td>
    </tr>
  </tbody>
</table>

### Check the drive

The installer lists drives by `/dev/disk/by-id`. It skips drives in use
and those with visible LVM or ZFS members.

Check the **model, serial number and size**. At the confirmation prompt,
type `ERASE` to continue or press **Enter** to cancel.

Keep the LUKS passphrase. You’ll need it to unlock the drive.
After the build, set passwords for `root` and your account, then reboot.

Use `--verbose` for details. If installation fails, press `l` to view the log.

## First boot

Boot from the installed drive with Secure Boot **off**.

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

For [recovery](recovery.md#identify-the-drive), save the drive model and
serial number **off this machine**, along with the UUID of the `crypto_LUKS`
partition immediately above `cryptroot`.

The installed checkout is in `~/Projects/stark`. For a new host,
[commit the generated files](hosts.md#saving-a-new-host).

If you use Secure Boot, [create or restore the signing keys](secureboot.md#create-or-restore-signing-keys)
**before the first rebuild**.
