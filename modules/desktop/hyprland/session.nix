{
  flake.modules.nixos.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      home = config.home-manager.users.${config.stark.user};
      lua = lib.filterAttrs (
        name: _: lib.hasPrefix "hypr/" name && lib.hasSuffix ".lua" name
      ) home.xdg.configFile;
      files = pkgs.linkFarm "hyprland-lua" (lib.mapAttrs (_: file: file.source) lua);
    in
    {
      programs.hyprland = {
        enable = true;
        withUWSM = true;
      };

      system.build.hyprlandCheck = pkgs.runCommand "hyprland-config" { } ''
        export HOME="$PWD" XDG_RUNTIME_DIR="$PWD" XDG_CONFIG_HOME=${files}
        ${lib.getExe' config.programs.hyprland.package "Hyprland"} --verify-config -c "$XDG_CONFIG_HOME/hypr/hyprland.lua"
        touch "$out"
      '';
      system.checks = [ config.system.build.hyprlandCheck ];

      environment.sessionVariables.UWSM_SILENT_START = "1";

      # GTK sends empty blur regions that turn off Hyprland's blur.
      environment.sessionVariables.GDK_WAYLAND_DISABLE = "ext_background_effect_manager_v1";

      xdg.portal.config.hyprland = {
        default = [
          "hyprland"
          "gtk"
        ];
        "org.freedesktop.impl.portal.Secret" = "oo7-portal";
      };
    };

  flake.modules.homeManager.desktop =
    {
      pkgs,
      lib,
      ...
    }:
    {
      home.packages = [ pkgs.libnotify ];
      home.pointerCursor.hyprcursor.enable = true;
      # uuctl's menu autodetection skips Noctalia and falls back to X11 dmenu.
      xdg.dataFile."applications/uuctl.desktop" = {
        source = pkgs.runCommand "uuctl.desktop" { } ''
          sed 's/^Exec=uuctl$/Exec=uuctl noctalia dmenu -p/' \
            ${pkgs.uwsm}/share/applications/uuctl.desktop > "$out"
        '';
      };
      # Let the session handle the power key before logind does.
      systemd.user.services.hyprland-power-key-inhibitor = {
        Unit = {
          Description = "Hyprland power-key inhibitor for Noctalia";
          BindsTo = [ "wayland-wm@hyprland.desktop.service" ];
          PartOf = [ "wayland-session@hyprland.desktop.target" ];
          After = [ "wayland-wm@hyprland.desktop.service" ];
        };
        Service = {
          Type = "exec";
          ExecStart = "${pkgs.systemd}/bin/systemd-inhibit --who=Hyprland --why='Noctalia power-menu keybind' --what=handle-power-key --mode=block ${pkgs.coreutils}/bin/sleep infinity";
        };
        Install.WantedBy = [ "wayland-session@hyprland.desktop.target" ];
      };
      wayland.windowManager.hyprland = {
        enable = true;
        configType = "lua";
        # The system already provides the compositor and portal.
        package = null;
        portalPackage = null;
        extraLuaFiles.runtime = ./runtime.lua;
        settings.monitor = lib.mkBefore [
          {
            output = "";
            mode = "preferred";
            position = "auto";
            scale = 1;
          }
        ];
        settings.runtime._var = lib.generators.mkLuaInline ''require("runtime")'';
        extraConfig = lib.mkBefore ''
          runtime.watch_layout()
            function apply_noctalia_theme()
              local path = package.searchpath("noctalia", package.path)
              -- Read fresh colors without registering a require() reload watch.
              if path then dofile(path).apply_theme() end
            end
            apply_noctalia_theme()
        '';
        # UWSM owns the graphical session on NixOS.
        systemd.enable = false;
      };
    };
}
