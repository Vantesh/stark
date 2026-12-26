{
  identity,
  config,
  lib,
  pkgs,
  ...
}:
let
  home = config.home-manager.users.${identity.login};
  settings = home.xdg.configFile."noctalia/config.toml".source;
  validate = pkgs.writeShellScript "validate-noctalia" ''
    set -eo pipefail
    ${lib.getExe config.programs.noctalia.package} config validate "$1" 2>&1 | tee validation.log
    # Noctalia 5.8 exits successfully even when it ignores a typo.
    if grep -Eq ': unknown (section|setting)' validation.log; then
      exit 1
    fi
  '';
in
{
  programs.noctalia = {
    enable = true;
    systemd = {
      enable = true;
      target = "umbriel-session.target";
    };
    recommendedServices.enable = true;
  };

  # Home Manager skips its check when it doesn't install the package.
  system.build.noctaliaCheck =
    pkgs.runCommand "noctalia-config" { passthru = { inherit validate; }; }
      ''
        ${validate} ${settings}
        touch "$out"
      '';
  system.checks = [ config.system.build.noctaliaCheck ];

  # Noctalia's clear command preserves pinned entries.
  systemd.user.services.noctalia.serviceConfig.ExecStop =
    "-${config.programs.noctalia.package}/bin/noctalia msg clipboard-clear";

  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/noctalia";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      config,
      lib,
      osConfig,
      pkgs,
      ...
    }:
    {
      imports = [
        ./bar.nix
        ./lockscreen.nix
        ./panels.nix
        ./theme.nix
      ];
      home.packages = [
        # The recorder builds paths from HOME even when XDG variables are set.
        (pkgs.runCommand "gpu-screen-recorder" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
          makeWrapper ${lib.getExe pkgs.gpu-screen-recorder} "$out/bin/gpu-screen-recorder" \
            --set HOME ${lib.escapeShellArg "${config.xdg.dataHome}/gpu-screen-recorder"} \
            --run '${pkgs.coreutils}/bin/mkdir -p -m 700 -- "$HOME" || exit 1'
        '')
        pkgs.wl-clipboard
      ]
      ++ lib.optional osConfig.hardware.i2c.enable pkgs.ddcutil;

      programs.noctalia = {
        enable = true;
        # NixOS owns the executable and user service.
        package = null;
        settings = {
          plugins.enabled = [
            "noctalia/screen_recorder"
            "noctalia/notes"
          ];
          plugin_settings."noctalia/notes".panel_position = "auto";
          widget.network = lib.mkIf osConfig.networking.networkmanager.enable { show_label = false; };
          bluetooth = lib.mkIf osConfig.hardware.bluetooth.enable { connect_when_enabled = true; };
          widget.bluetooth = lib.mkIf osConfig.hardware.bluetooth.enable {
            hide_when_adapter_off = true;
            hide_when_no_connected_device = true;
          };
          brightness = lib.mkIf osConfig.hardware.i2c.enable { enable_ddcutil = true; };
          calendar.enabled = true;
          location.auto_locate = true;
          shell = {
            launch_apps_as_systemd_services = true;
            password_style = "random";
            polkit_agent = true;
            clipboard_history_max_entries = 300;
            screen_time_enabled = true;
            screenshot.directory = "${config.xdg.userDirs.pictures}/Screenshots";
            window_switcher.mru = true;
            umbriel_overview_type_to_launch_enabled = true;
            umbriel_overview_close_on_launch_enabled = true;
            greeter_sync.auto_sync = osConfig.services.displayManager.noctalia-greeter.enable;
          };
        };
      };
    };
}
