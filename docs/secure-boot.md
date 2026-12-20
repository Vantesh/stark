# Secure Boot

Keep Secure Boot **off** through [first boot](installation.md#first-boot).
The initial boot entries are unsigned. If your host enables Lanzaboote,
prepare the signing keys **before the first rebuild**.

## Create or restore signing keys

**New keys:** Run `sudo sbctl create-keys` once, then [back them up](#back-up-signing-keys).

**Reinstall:** To reuse this machine’s keys, mount the encrypted backup at
`/mnt/backup`. Check that `/var/lib/sbctl` contains no keys before copying:

```sh
sudo cp -a /mnt/backup/sbctl/. /var/lib/sbctl/
```

### Back up signing keys

Mount a separate encrypted drive that preserves Unix permissions at
`/mnt/backup`. Verify that `/mnt/backup/sbctl` doesn’t already exist:

```sh
sudo cp -a /var/lib/sbctl /mnt/backup/
```

## Enable Secure Boot

### Sign the boot entries

In `hosts/HOSTNAME/default.nix`, enable [Lanzaboote](https://github.com/nix-community/lanzaboote/blob/master/docs/getting-started/enable-secure-boot.md):

```nix
boot.lanzaboote.enable = true;
```

Run [`stark switch`](maintenance.md#rebuild). **If the rebuild fails,
leave Secure Boot off and fix the error before continuing.**

### Enroll the keys

If the firmware already trusts the restored keys, [skip to the final check](#final-check).

**Never clear all keys or reset the revocation database (`dbx`).**

1. Enter Setup Mode in the firmware settings. If there’s no such option,
   remove only the Platform Key (PK).
2. Boot NixOS and run `sudo sbctl status`. **Stop unless Setup Mode is enabled.**
3. Enroll your keys alongside the Microsoft and built-in firmware keys.
   Some hardware and vendor updates depend on those keys.

   ```sh
   sudo sbctl enroll-keys --microsoft --firmware-builtin
   ```

### Final check

Once the firmware trusts your keys, enable Secure Boot without resetting them.
Reboot and confirm `sudo sbctl status` reports Secure Boot enabled.

## TPM unlock

To unlock the disk automatically, [verify Secure Boot](#final-check) first.
You need TPM 2.0 and `tpm2-device=auto` for `cryptroot` at boot, as on
[Jarvis](../hosts/jarvis/default.nix).

**Keep the LUKS passphrase slot.** Firmware or Secure Boot changes can
require manual unlock.

Run `lsblk -o NAME,PATH,FSTYPE`. Replace `LUKS_PARTITION` with the full
`PATH` of the `crypto_LUKS` partition directly above `cryptroot`:

```sh
sudo systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs=7 LUKS_PARTITION
```

If automatic unlock fails at boot, enter the passphrase. Check
`sudo sbctl status` and `sudo bootctl status` before enrolling again.
