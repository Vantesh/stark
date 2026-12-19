{
  config,
  home,
  pkgs,
  sandbox,
}:
# Evaluate the full host, but only run the cleanup scripts in the sandbox.
builtins.seq config.system.build.toplevel.drvPath (
  pkgs.runCommand "disable-apps" { } ''
    mkdir -p alice/.config/opencode brave/policies/managed
    ln -s ./alice/.config/stark/cli.json alice/.config/opencode/cli.json
    echo local > alice/.config/opencode/opencode.json
    touch brave/policies/managed/{noctalia-color,local}.json
    run() { "$@"; }
    ${sandbox home.home.activation.opencodeDefaults.data}
    ${sandbox config.system.activationScripts.braveColor.text}
    test ! -L alice/.config/opencode/cli.json
    grep -Fx local alice/.config/opencode/opencode.json
    test ! -e brave/policies/managed/noctalia-color.json
    test -e brave/policies/managed/local.json
    touch "$out"
  ''
)
