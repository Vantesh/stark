# Daily use

## `stark`

Run `stark` as your user. `?` lists shortcuts, `/` searches and `q` quits.

- **Files (`1`):** `Tab` cycles filters. A dash means read-only.
  Check [pending backups](storage.md#stark-keep) before rebooting.
- **History (`2`):** Press `c` to compare the selected generation with others
  as you move. `Esc` returns to adjacent comparisons.

Folder listings appear automatically. Double-click or press `→` to read a
file or expand a preview. `Esc` hides the contents. `/` marks a folder,
`@` a symbolic link and `≥` a partial size.

## Desktop

`Super+F2` lists active shortcuts. Press `Super+O` and type to find an app.
Umbriel opens windows in columns on the focused workspace.

### Apps

| Action | Shortcut |
| --- | --- |
| Terminal / launcher | Super+Return / Super+Space |
| Toggle scratchpad terminal | Super+Shift+Return |
| Control center / settings | Super+Shift+Space / Super+Comma |
| Choose wallpaper | Super+W |
| Open clipboard history / notes | Super+V / Super+N |
| Lock / open the session menu | Super+L / Super+Esc |

### Windows and workspaces

| Action | Shortcut |
| --- | --- |
| Switch windows / overview | Alt+Tab / Super+O |
| Focus left / right, crossing displays at the edge | Super+Left / Right |
| Previous / next workspace | Super+Up / Down or Super+Scroll |
| Switch workspace (0 selects 10); press again to go back | Super+1–9 or 0 |
| Move window to numbered workspace | Super+Shift+1–9 or 0 |
| Move window to previous / next workspace | Super+Ctrl+Up / Down |
| Move window to display on the left / right | Super+Ctrl+Left / Right |
| Switch display / move window to display | Super+Tab / Super+Shift+Tab |
| Cycle workspace layout | Super+Ctrl+Tab |
| Float and center the focused window, or tile it again | Super+T |
| Switch focus between floating and tiled windows | Super+Shift+T |
| Pin or unpin the focused window | Super+P |
| Move the focused window | Super+Shift+Arrow |
| Move / resize | Super+left drag / Super+right drag |
| Resize width / height | Super+Alt+Left or Right / Up or Down |
| Cycle column width forward / backward | Super+R / Super+Shift+R |
| Zoom out / in / reset | Super+Minus / Super+Equal / Super+Backspace |
| Maximize / go fullscreen | Super+F / Super+Shift+F |
| Close the focused window | Super+Q |

### Capture

| Action | Shortcut |
| --- | --- |
| Capture a region | Super+S |
| Capture a window | Super+Alt+S |
| Capture focused display / all displays | Super+Ctrl+S / Super+Ctrl+Shift+S |
| Freeze and annotate | Super+Shift+S |
| Draw over the live screen | Super+Ctrl+A |
| Start or stop recording | Super+G |

Edit `modules/desktop/umbriel/bindings.nix` for window actions,
or `desktop.bindings` in app modules for application shortcuts.

## Shell

- **Fish:** Press `Esc` twice to prepend `sudo`.
- **Atuin:** Searches history and records agent threads. Keep credentials out of commands.
- **OpenCode:** Import `../../modules/cli/opencode`. Plans live in each worktree’s `.tmp/tasks/`.

| Command | Scope |
| --- | --- |
| `tv files` | Files under the current directory |
| `tv nixos-config` | System options, definitions and values for this host |
| `tv home-manager-config` | The same view for the user configuration |
| `tv nixpkgs-unstable` | Rolling package index, independent of Stark’s pins |
| `tv nixos-generations` | Compare each generation with its predecessor |

Configuration searches include undeployed edits. Check `/run/booted-system/src`
for the source used at startup.

## Local previews

- **Helix:** From the checkout, run `hx -c modules/cli/helix/config.toml modules/cli/helix/config.toml`.
  Save and run `:config-reload`. The preview omits the desktop’s `glass` theme.
- **Starship:** In Fish, run `set -gx STARSHIP_CONFIG "$PWD/modules/cli/starship/starship.toml"`.
  Press Enter after saving to redraw the prompt. Run `set -e STARSHIP_CONFIG`
  to restore the deployed prompt.
