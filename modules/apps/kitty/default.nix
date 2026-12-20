{
  flake.modules.homeManager.desktop = { osConfig, ... }: {
    imports = [ ./home.nix ];
    xdg.terminal-exec.settings.default = [ "kitty.desktop" ];
    xdg.configFile."kitty/open-actions.conf".text = ''
      protocol ssh
      action launch --type=background xdg-terminal-exec -- ssh -- $URL
    '';

    # TODO: Switch to the built-in Kitty template once nixpkgs includes noctalia-dev/noctalia#5566.
    programs.kitty.extraConfig = "include themes/noctalia.conf";
    programs.noctalia.settings.theme.templates.user.kitty = {
      input_path = "${osConfig.programs.noctalia.package}/share/noctalia/assets/templates/kitty/kitty.conf";
      output_path = "$XDG_CONFIG_HOME/kitty/themes/noctalia.conf";
      post_hook = "pkill -USR1 -x kitty || true";
    };
  };
}
