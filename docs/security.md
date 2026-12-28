# Security

Keep these on a separate encrypted drive, outside the checkout:

| Credential | Purpose |
| --- | --- |
| `/var/lib/nix-secrets/key.txt` | Decrypt this host’s secrets |
| `/var/lib/sbctl/` | Sign boot entries |
| LUKS passphrase | Unlock the disk manually, including after TPM2 changes |

## Secrets

**Commit only encrypted files and public recipients.** `modules/system/secrets.nix`
uses `github/token` to authenticate Nix requests to GitHub.

### Host key

These commands assume `modules/system/storage` and an encrypted drive
mounted at `/mnt/backup` that preserves Unix permissions. From the checkout,
run `nix shell nixpkgs#age -c bash`. Replace `friday` with your hostname.
**Stop on any error.**

**Reinstall:** Restore the original key before the first rebuild. Skip key generation.

**New host:** Generate a key only if neither key nor recipient exists:

```sh
mkdir -m 700 /mnt/backup/friday
age-keygen -o /mnt/backup/friday/key.txt
age-keygen -y -o secrets/recipients/friday.pub /mnt/backup/friday/key.txt
git add secrets/recipients/friday.pub
```

**All hosts:** The backup must match the public recipient. Continue only
if this succeeds with no differences:

```sh
sudo cat /mnt/backup/friday/key.txt | age-keygen -y | diff - secrets/recipients/friday.pub
```

Check `sudo stat /persist/var/lib/nix-secrets/key.txt`. Proceed only for a
missing file on a new host or the installer’s empty regular file.
**Never overwrite a key or follow a symlink.** Early boot mounts the directory
at `/var/lib/nix-secrets`.

```sh
keys=/persist/var/lib/nix-secrets
sudo install -d -m 0700 "$keys"
sudo install -m 0600 /mnt/backup/friday/key.txt "$keys/key.txt"
```

### GitHub token

In the same Bash shell, paste the token at the hidden prompt:

```sh
read -rs -p 'GitHub token: ' token
```

For a shared token, add `-R secrets/recipients/NAME.pub` for each extra host:

```sh
file=secrets/github/token.enc
age -a -R secrets/recipients/friday.pub -o "$file.new" \
  <<< "access-tokens = github.com=${token:?Missing token}"
unset token
```

Verify the new file without printing its contents:

```sh
sudo cat /persist/var/lib/nix-secrets/key.txt | age -d -i - "$file.new" >/dev/null
```

Only replace the old file if decryption succeeds:

```sh
mv "$file.new" "$file"
git add "$file"
```

Add `../../modules/system/secrets.nix` to `imports`, run `stark boot` and reboot.
Check `stat -L /run/nix-secrets/secrets/github/token` for your login and mode `0400`.

### App secrets

For a backup app that runs as `tony`, add this to `hosts/friday/default.nix`:

```nix
security.nix-secrets.secrets."backup/token" = {
  owner = "tony";
  mode = "0400";
};
```

Encrypt the token from the backup drive:

```sh
mkdir -p secrets/backup
file=secrets/backup/token.enc
age -a -R secrets/recipients/friday.pub -o "$file.new" /mnt/backup/token
```

Verify and stage the file as above. Pass
`config.security.nix-secrets.secrets."backup/token".path` to the app.
Reading the token into Nix exposes it in the store.

### Rotation

- **Leaked credential:** Revoke immediately. Old copies may remain in Git and snapshots.
- **Routine rotation:** Encrypt the replacement, run `stark switch`, restart affected services and test. Revoke the old token.
- **Retire a host:** Remove its secret declarations, consumers and secrets import. Rotate shared credentials for the remaining hosts before removing its `.pub` file.
- **Remove a secret:** Remove its consumers and declaration. Once unused, run `git rm secrets/backup/token.enc`, rebuild affected hosts and revoke the credential.

### Key backups

Back up the encrypted files in the checkout. Copy the key into a fresh
directory and test it against a secret the host uses:

```sh
sudo mkdir -m 700 /mnt/backup/friday &&
  sudo cp -a /var/lib/nix-secrets/key.txt /mnt/backup/friday/ &&
  sudo cat /mnt/backup/friday/key.txt | age -d -i - secrets/github/token.enc >/dev/null
```

Keep old keys while backups depend on them. If the last key is lost,
issue new credentials and encrypt them for a new recipient.

## Secure Boot

**Leave Secure Boot off until signatures are verified and keys enrolled.**
Save temporary files and have the LUKS passphrase ready.

### Signing keys

Check `sudo ls -la /var/lib/sbctl`. **Never replace existing keys.**
Mount an encrypted backup drive that preserves Unix permissions at `/mnt/backup`.

- **Restore:** If `/var/lib/sbctl` is empty, run `sudo cp -a /mnt/backup/sbctl/. /var/lib/sbctl/`.
- **New keys:** If you have no saved keys, run `sudo sbctl create-keys` once.
  Back up with `sudo cp -a /var/lib/sbctl /mnt/backup/` only if `/mnt/backup/sbctl` is absent.

### Boot entries

In the host’s `default.nix`, include the second line only for TPM2 unlock:

```nix
boot.lanzaboote.enable = true;
boot.initrd.luks.devices.cryptroot.crypttabExtraOpts = [ "tpm2-device=auto" ];
```

Activate and check signatures:

```sh
stark switch && sudo sbctl verify
```

Look for valid signatures on `systemd-bootx64.efi`, `BOOTX64.EFI` and your chosen
generation under `/boot/EFI/Linux/`. Expect `is not signed` for
`/boot/EFI/nixos/kernel-*.efi`. Lanzaboote checks that kernel by hash.

### Enrollment

If your firmware already trusts the restored keys, skip to [verification](#verification).
Otherwise, run `sudo sbctl status`.

- `Setup Mode: ✗ Enabled` — Ready to enroll.
- `Setup Mode: ✓ Disabled` — Reboot into firmware settings and enter
  Setup Mode. If there’s no such option, remove only the Platform
  Key (PK). **Never clear all keys or reset the revocation database (`dbx`).**
  Boot NixOS again and confirm `sudo sbctl status` shows Setup Mode enabled.

Include Microsoft and built-in keys for hardware and firmware updates:

```sh
sudo sbctl enroll-keys --microsoft --firmware-builtin
```

If enrollment reports `File is immutable`, run `nix shell nixpkgs#e2fsprogs -c bash`.
**Run only commands matching the exact paths `sbctl` reported:**

```sh
sudo "$(command -v chattr)" -i /sys/firmware/efi/efivars/KEK-8be4df61-93ca-11d2-aa0d-00e098032b8c
sudo "$(command -v chattr)" -i /sys/firmware/efi/efivars/db-d719b2cb-3d3a-4596-a3bc-dad00e67656f
```

Type `exit` and retry enrollment.

### Verification

Reboot and run `sudo sbctl status`. Setup Mode should be disabled and
Secure Boot enabled. If Secure Boot is off, enable it in firmware without
resetting your keys, then boot NixOS and check again.

## TPM2 unlock

Enable Secure Boot and add `tpm2-device=auto` under [boot entries](#boot-entries). Rebuild if needed.
**Keep the LUKS passphrase slot** for manual unlock.

Run `lsblk -o NAME,PATH,FSTYPE`. Replace `LUKS_PARTITION` with the `PATH`
of `cryptroot`’s `crypto_LUKS` parent, **not** `/dev/mapper/cryptroot`.
PCR 7 ties unlock to the Secure Boot policy, so routine kernel updates
can boot unattended.

```sh
sudo systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs=7 LUKS_PARTITION
```

Reboot to test automatic unlock. If prompted for a passphrase, unlock manually and check
`sudo sbctl status` and `sudo bootctl status`. Firmware or key changes
can alter PCR 7. Reenroll only after confirming the change was intentional
and Secure Boot is enabled.

## Manual unlock

Confirm you know the LUKS passphrase.
Remove `tpm2-device=auto`, run `stark boot` and test a full reboot.
Only after unlocking manually, use
`sudo systemd-cryptenroll --wipe-slot=tpm2 LUKS_PARTITION` if you want
to remove **all TPM2 slots** on that partition.

## Unsigned boot

Secure Boot can stay enabled without TPM2 unlock. To return to unsigned
systemd-boot, disable Secure Boot in firmware **before** removing
`boot.lanzaboote.enable`. Run `stark boot`, check `sudo bootctl list`
and test the next boot. Keep the signing keys and their backup.
