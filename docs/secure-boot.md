# Secure Boot and TPM2 unlock

**Leave Secure Boot off** until you’ve signed the boot entries and the
firmware trusts your keys. Keep the LUKS passphrase handy.
On Jarvis, [restore the age key](secrets.md#restore-the-private-age-key) first.

## 1. Prepare the signing keys

If `/var/lib/sbctl` already contains your signing keys, don’t replace them.

- **New keys:** Run `sudo sbctl create-keys` once.
- **Saved keys:** Mount the encrypted backup at `/mnt/backup` and restore:

  ```sh
  sudo cp -a /mnt/backup/sbctl/. /var/lib/sbctl/
  ```

### Back up signing keys

To save a copy, mount a separate encrypted drive that preserves Unix
permissions at `/mnt/backup`. Verify that `/mnt/backup/sbctl` doesn’t already exist:

```sh
sudo cp -a /var/lib/sbctl /mnt/backup/
```

## 2. Sign the boot entries

Jarvis already configures Lanzaboote and TPM2. On another host, set these
in `hosts/HOSTNAME/default.nix` before rebuilding. Omit the second line
if you only want Secure Boot.

```nix
boot.lanzaboote.enable = true;
boot.initrd.luks.devices.cryptroot.crypttabExtraOpts = [ "tpm2-device=auto" ];
```

With the keys in place, sign and verify the boot entries:

```sh
stark switch && sudo sbctl verify
```

Check that `systemd-bootx64.efi`, `BOOTX64.EFI` and the generation you’ll
boot under `/boot/EFI/Linux/` are signed. Lanzaboote verifies the separate
`/boot/EFI/nixos/kernel-*.efi` by hash, so `is not signed` for that file
is expected.

## 3. Enroll the keys in firmware

If the firmware already trusts your restored keys, continue to step 4.
Otherwise, run `sudo sbctl status`.

- `Setup Mode: ✗ Enabled` — Enrollment is available.
- `Setup Mode: ✓ Disabled` — Reboot into firmware settings and enter
  Setup Mode. If there’s no such option, remove only the Platform
  Key (PK). **Never clear all keys or reset the revocation database (`dbx`).**
  Boot NixOS again and confirm `sudo sbctl status` shows Setup Mode enabled.

Enroll your keys alongside the Microsoft and built-in keys that some hardware
and firmware updates require:

```sh
sudo sbctl enroll-keys --microsoft --firmware-builtin
```

### If enrollment reports `File is immutable`

Run `nix shell nixpkgs#e2fsprogs`. **Only** run the commands matching
the exact paths reported by `sbctl`:

```sh
sudo "$(which chattr)" -i /sys/firmware/efi/efivars/KEK-8be4df61-93ca-11d2-aa0d-00e098032b8c
sudo "$(which chattr)" -i /sys/firmware/efi/efivars/db-d719b2cb-3d3a-4596-a3bc-dad00e67656f
```

Type `exit`, then retry the enrollment command.

## 4. Confirm Secure Boot

Reboot and check `sudo sbctl status`: Setup Mode should be disabled and
Secure Boot enabled. If Secure Boot is off, enable it in firmware without
resetting the keys, then boot NixOS and check again.

## TPM unlock

For automatic unlock, enable Secure Boot and configure `tpm2-device=auto`
as in step 2. **Keep the LUKS passphrase slot** for manual unlock.

Run `lsblk -o NAME,PATH,FSTYPE`. Replace `LUKS_PARTITION` with the `PATH`
of `cryptroot`’s `crypto_LUKS` parent, **not** `/dev/mapper/cryptroot`.
PCR 7 ties automatic unlock to the current Secure Boot policy.

```sh
sudo systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs=7 LUKS_PARTITION
```

Reboot to test. The drive should unlock without a passphrase. If prompted,
unlock manually and check `sudo sbctl status` and `sudo bootctl status`.
Firmware or Secure Boot key changes can alter PCR 7. Confirm the change
was intentional and Secure Boot is enabled before enrolling again.
