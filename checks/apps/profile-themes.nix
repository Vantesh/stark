{
  config,
  disabled,
  withoutBrave,
  pkgs,
  lib,
}:
let
  home = config.home-manager.users.alice;
  templates = home.programs.noctalia.settings.theme.templates;
  inactive = disabled.home-manager.users.alice;
  inactiveTemplates = inactive.programs.noctalia.settings.theme.templates.user;
  noctalia = config.programs.noctalia.package;
  catalog = selected: (pkgs.formats.toml { }).generate "theme.toml" { templates = selected; };
  cleanup =
    builtins.replaceStrings [ "/etc/brave" ] [ "./brave" ]
      withoutBrave.system.activationScripts.braveColor.text;
  passwordless = command: builtins.elem "NOPASSWD" (command.options or [ ]);
  passwordlessRules =
    cfg: lib.filter (rule: lib.any passwordless rule.commands) cfg.security.sudo-rs.extraRules;
  rules = passwordlessRules config;
  rule = builtins.head rules;
  writer = builtins.head rule.commands;
in
{
  desktop-theme =
    let
      interface = home.dconf.settings."org/gnome/desktop/interface";
      desktop = catalog {
        inherit (templates.user) hyprtoolkit zed opencode;
        avatar = removeAttrs templates.user.avatar [ "post_hook" ];
      };
    in
    assert !(interface ? gtk-theme || interface ? color-scheme);
    assert !(inactiveTemplates ? zed || inactiveTemplates ? opencode);
    assert
      !(builtins.elem "${inactive.xdg.configHome}/helix/themes/noctalia.toml" inactive.lib.stark.noctaliaOutputs);
    pkgs.runCommand "desktop-theme" { } ''
      export XDG_CONFIG_HOME=${lib.escapeShellArg home.xdg.configHome}
      export XDG_DATA_HOME=${lib.escapeShellArg home.xdg.dataHome}
      ${pkgs.python3}/bin/python - <<'PY'
      import os, tomllib
      with open("${noctalia}/share/noctalia/assets/templates/builtin.toml", "rb") as file:
          catalog = tomllib.load(file)["templates"]
      outputs = ${builtins.toJSON (lib.mapAttrsToList (_: t: t.output_path) templates.user)}
      outputs.extend(catalog[name]["output_path"] for name in ${builtins.toJSON templates.builtin_ids})
      expected = set(map(os.path.expandvars, outputs))
      tracked = set(${builtins.toJSON home.lib.stark.noctaliaOutputs})
      assert expected == tracked, expected ^ tracked
      PY
      export HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" XDG_DATA_HOME="$PWD/data"
      ${lib.getExe noctalia} theme ${noctalia}/share/noctalia/assets/noctalia-wallpaper.png \
        --both -o palette.json -c ${desktop}
      grep '^accent = rgba(' config/hypr/hyprtoolkit.conf
      grep -Eq 'stop-color="#[0-9a-fA-F]{6}"' config/noctalia/avatar.svg
      ${pkgs.librsvg}/bin/rsvg-convert config/noctalia/avatar.svg -o avatar.png
      ${lib.getExe pkgs.jq} -e 'any(.themes[]; .name == "Noctalia Dark")' config/zed/themes/noctalia.json
      ${lib.getExe pkgs.jq} -e '.defs.primary' config/opencode/themes/matugen.json
      mkdir -p config/gtk-{3,4}.0
      touch config/gtk-{3,4}.0/noctalia.css
      ln -s ${home.xdg.configFile."gtk-3.0/gtk.css".source} config/gtk-3.0/gtk.css
      ln -s ${home.xdg.configFile."gtk-4.0/gtk.css".source} config/gtk-4.0/gtk.css
      bash ${noctalia}/share/noctalia/assets/templates/gtk/apply.sh dark
      test -L config/gtk-3.0/gtk.css
      test -L config/gtk-4.0/gtk.css
      touch "$out"
    '';

  cava-theme =
    # The built-in Cava hook tries to rewrite Home Manager's read-only config.
    assert !(builtins.elem "cava" templates.builtin_ids);
    assert templates.user.cava.output_path == "$XDG_CONFIG_HOME/cava/themes/noctalia";
    pkgs.emptyFile;

  brave-theme =
    assert !(builtins.elem "chromium-based" (templates.community_ids or [ ]));
    assert builtins.length rules == 1 && builtins.length rule.commands == 1;
    assert rule.users == [ "alice" ] && rule.groups == [ ] && rule.runAs == "root";
    assert
      lib.sort builtins.lessThan writer.options == [
        "NOPASSWD"
        "NOSETENV"
      ];
    assert passwordlessRules withoutBrave == [ ];
    assert
      !(withoutBrave.home-manager.users.alice.programs.noctalia.settings.theme.templates.user ? brave);
    pkgs.runCommand "brave-theme" { } ''
      export HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" PATH="$PWD/bin:$PATH"
      mkdir bin
      printf '#!${pkgs.runtimeShell}\ntest -f running\n' > bin/pgrep
      printf '#!${pkgs.runtimeShell}\necho "$*" > refresh\n' > bin/brave
      chmod +x bin/*
      sed 's|/etc/brave|./brave|g' ${writer.command} > set-color
      substitute ${catalog { inherit (templates.user) brave; }} theme.toml \
        --replace-fail '/run/wrappers/bin/sudo -n ${writer.command}' "bash $PWD/set-color"
      echo '{"dark":{"surface":"#12abef"},"light":{"surface":"#abcdef"}}' > palette.json
      ${lib.getExe noctalia} theme --theme-json palette.json -c theme.toml
      grep -Fx '#12abef' "$XDG_CONFIG_HOME/noctalia/brave-color"
      if bash set-color '#123456","OtherPolicy":"yes'; then exit 1; fi
      ${lib.getExe pkgs.jq} -e '. == {"BrowserThemeColor":"#12abef"}' brave/policies/managed/noctalia-color.json
      test ! -e refresh
      touch running
      sed -i s/12abef/123456/ palette.json
      ${lib.getExe noctalia} theme --theme-json palette.json -c theme.toml
      grep -Fx -- '--refresh-platform-policy --no-startup-window' refresh
      touch brave/policies/managed/local.json
      ${cleanup}
      test ! -e brave/policies/managed/noctalia-color.json
      test -e brave/policies/managed/local.json
      touch "$out"
    '';
}
