# Secrets

With [`profiles.secrets`](../modules/system/secrets.nix), the login user
can read the decrypted GitHub token. Never commit the token or private age key.

## Restore the private age key

Before the first rebuild, restore the key matching `secrets/recipients/<hostname>.pub`.
**Don’t overwrite a nonempty key.** If `/var/lib/nix-secrets/key.txt` is empty,
mount your encrypted backup at `/mnt/backup` and run:

```sh
sudo install -o root -g root -m 0600 /mnt/backup/key.txt /var/lib/nix-secrets/key.txt
```

Keep a separate encrypted backup. Reinstalling erases the on-disk key.
