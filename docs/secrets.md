# Secrets

At activation, the [secrets profile](../modules/system/secrets.nix) uses the
host’s private age key to decrypt the configured files from `secrets/`.
Applications read the decrypted files from `/run/nix-secrets/` in memory.

## Restore the private age key

Before the first `stark switch`, restore the host’s private age key to
`/var/lib/nix-secrets/key.txt`. With `profiles.storage`, Stark keeps this
root-only file on `/persist`.
