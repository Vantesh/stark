{ pkgs, ... }: {
  programs.noctalia.settings.theme.templates.user.avatar = {
    input_path = "${../../../assets/workbench.svg}";
    output_path = "$XDG_CONFIG_HOME/noctalia/avatar.svg";
    # Noctalia caches the AccountsService icon by path, even when its contents change.
    post_hook = "${pkgs.writeShellScript "noctalia-avatar" ''
      set -eu
      export PATH=${pkgs.coreutils}/bin
      cd "''${XDG_CONFIG_HOME:-$HOME/.config}/noctalia"
      state="''${XDG_STATE_HOME:-$HOME/.local/state}/noctalia/stark-avatar"
      mkdir -p "$state"
      exec 9>"$state/lock"
      ${pkgs.util-linux}/bin/flock 9
      png=$(mktemp "$state/XXXXXX.png")
      trap 'rm -f "$png" "''${tmp:-}"' EXIT
      ${pkgs.librsvg}/bin/rsvg-convert avatar.svg -o "$png"
      # Publish by rename on the config filesystem, separate from persistent state.
      tmp=$(mktemp .avatar.XXXXXX)
      printf '[shell]\navatar_path = "%s"\n' "$png" > "$tmp"
      mv -T "$tmp" stark-avatar.toml
      trap - EXIT
      for old in "$state"/*.png; do
        if [[ "$old" != "$png" ]]; then rm -f "$old"; fi
      done
      ${pkgs.systemd}/bin/busctl --allow-interactive-authorization=no call org.freedesktop.Accounts \
        "/org/freedesktop/Accounts/User$UID" org.freedesktop.Accounts.User SetIconFile s "$png"
    ''}";
  };
}
