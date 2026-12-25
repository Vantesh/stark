{ pins, ... }:
let
  inherit (import ../../profiles/desktop/hyprland/floating.nix) centeredFloat;
in
{
  flake.modules = {
    nixos.desktopPolicy = { lib, ... }: {
      nix.settings = {
        # Both caches have priority 41; try Sonora first when enabled.
        extra-substituters = lib.mkAfter [ "https://noctalia.cachix.org" ];
        extra-trusted-public-keys = [
          "noctalia.cachix.org-1:pCOR47nnMEo5thcxNDtzWpOxNFQsBRglJzxWPp3dkU4="
        ];
      };
    };

    nixos.desktop =
      { pkgs, ... }:
      {
        # Upstream includes Glycin loaders and Bubblewrap for thumbnailers.
        # Luciole uses GVfs for trash and remote folders.
        services.gvfs.enable = true;
        xdg.portal = {
          extraPortals = [ pins.luciole.packages.${pkgs.stdenv.hostPlatform.system}.default ];
          config.hyprland."org.freedesktop.impl.portal.FileChooser" = [
            "luciole"
            "gtk"
          ];
        };
      };

    homeManager.desktop =
      {
        config,
        lib,
        ...
      }:
      {
        persist.directories = [
          "${config.xdg.stateHome}/luciole"
          "${config.xdg.dataHome}/gvfs-metadata"
        ];
        programs.noctalia.settings.theme.templates.builtin_ids = [ "luciole" ];
        desktop.bindings."Super+E" = {
          command = "luciole";
          description = "Open file manager";
        };
        wayland.windowManager.hyprland.settings.window_rule = [
          (centeredFloat "file-manager-main" { class = "^(dev\\.noctalia\\.luciole)$"; } "0.8" "0.8")
          (centeredFloat "file-manager-chooser" {
            class = "^(dev\\.noctalia\\.luciole-chooser)$";
          } "0.65" "0.65")
          (centeredFloat "file-manager-terminal" {
            class = "^(dev\\.noctalia\\.luciole\\.terminal)$";
          } "0.7" "0.7")
        ];
        xdg.mimeApps.defaultApplications = lib.genAttrs [
          "application/vnd.rar"
          "application/x-7z-compressed"
          "application/x-compressed-tar"
          "application/x-tar"
          "application/x-xz-compressed-tar"
          "application/x-zstd-compressed-tar"
          "application/zip"
          "inode/directory"
        ] (_: "dev.noctalia.luciole.desktop");
        xdg.configFile."luciole/config.toml".text = ''
          [browser]
          terminal_command = "xdg-terminal-exec --app-id=dev.noctalia.luciole.terminal"
          view_mode = "grid"
          show_hidden = true
          single_window = true
          show_permanent_deletion = true
          show_preview = false
          always_show_tab_bar = false
          compact_menus = false
          background_opacity = 0.85
          density = "comfortable"
          grid_icon_size = 64
          filename_truncation = "end"
          hidden_last = true
          sidebar_width = 250
          chooser_hidden_last = true
          chooser_show_hidden = true
        '';
      };
  };
}
