{
  config,
  home,
  pkgs,
  lib,
}:
let
  hook = home.programs.noctalia.settings.theme.templates.user.brave.post_hook;
  commands = lib.concatMap (rule: rule.commands) config.security.sudo-rs.extraRules;
  writer = builtins.head (
    lib.filter (cmd: builtins.elem (cmd.command or cmd) (lib.splitString " " hook)) commands
  );
in
pkgs.runCommand "brave-color" { } ''
  sed 's|/etc/brave|./brave|g' ${writer.command} > set-color
  bash set-color '#12abef'
  if bash set-color '#123456","OtherPolicy":"yes'; then exit 1; fi
  ${lib.getExe pkgs.jq} -e '. == {"BrowserThemeColor":"#12abef"}' brave/policies/managed/noctalia-color.json
  touch "$out"
''
