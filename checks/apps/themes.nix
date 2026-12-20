{
  config,
  disabled,
  pkgs,
  lib,
}:
let
  templates = config.home-manager.users.alice.programs.noctalia.settings.theme.templates;
  sandbox = builtins.replaceStrings [ "/home/alice" "/etc/brave" ] [ "./alice" "./brave" ];
  writerFor =
    cfg:
    lib.findFirst (c: lib.hasSuffix "-brave-color" c.command) null (
      lib.concatMap (r: r.commands) (
        builtins.filter (r: builtins.elem "alice" r.users) cfg.security.sudo-rs.extraRules
      )
    );
  writer = writerFor config;
  catalog = (pkgs.formats.toml { }).generate "brave-theme.toml" {
    templates.brave = templates.user.brave;
  };
in
lib.optionalAttrs (config.apps ? cava) {
  cava-theme =
    # The built-in Cava hook tries to rewrite Home Manager's read-only config.
    assert !(builtins.elem "cava" templates.builtin_ids);
    assert templates.user.cava.output_path == "$XDG_CONFIG_HOME/cava/themes/noctalia";
    pkgs.emptyFile;
}
// lib.optionalAttrs (config.apps ? brave) {
  brave-theme =
    assert !(builtins.elem "chromium-based" templates.community_ids);
    assert writerFor disabled == null;
    assert !(disabled.home-manager.users.alice.programs.noctalia.settings.theme.templates.user ? brave);
    pkgs.runCommand "brave-theme" { } ''
      export HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" PATH="$PWD:$PATH"
      # No running browser in the sandbox.
      ln -s ${pkgs.coreutils}/bin/false pgrep
      sed 's|/etc/brave|./brave|g' ${writer.command} > set-color
      substitute ${catalog} theme.toml \
        --replace-fail '/run/wrappers/bin/sudo -n ${writer.command}' "bash $PWD/set-color"
      echo '{"dark":{"surface":"#12abef"},"light":{"surface":"#abcdef"}}' > palette.json
      ${lib.getExe config.programs.noctalia.package} theme --theme-json palette.json -c theme.toml
      grep -Fx '#12abef' "$XDG_CONFIG_HOME/noctalia/brave-color"
      if bash set-color '#123456","OtherPolicy":"yes'; then exit 1; fi
      grep -Fx '{"BrowserThemeColor":"#12abef"}' brave/policies/managed/noctalia-color.json
      touch brave/policies/managed/local.json
      run() { "$@"; }
      ${sandbox disabled.system.activationScripts.braveColor.text}
      test ! -e brave/policies/managed/noctalia-color.json
      test -e brave/policies/managed/local.json
      touch "$out"
    '';
}
