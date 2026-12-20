# Login and Git identity

> *“I am Iron Man.”*<br>
> — Tony Stark, *Iron Man* (2008)

For a single host, set `stark.user` in `default.nix` and omit `profiles.personal`.

Set your name and email with `git config --global user.name` and
`git config --global user.email`. The writable Git config includes Stark’s defaults.

To share an identity across hosts, set your login, time zone, Git name and
email, GitHub username and **public** SSH signing key in
[`personal.nix`](../../profiles/personal.nix). Import `profiles.personal`
on each host and remove the separate `stark.user` setting.

## SSH with rbw

Save the key as an **SSH Key** in Bitwarden. Use your Bitwarden email for `EMAIL`.

1. `rbw config set email EMAIL`
2. **Bitwarden.com only:** Run `rbw register` once with a [personal API key](https://bitwarden.com/help/personal-api-key/).
3. `rbw sync`
4. `rbw unlock`
5. `ssh-add -l`

Check the fingerprint against Bitwarden. With `profiles.personal`, the
public key must also match `publicKey` in `personal.nix`.
