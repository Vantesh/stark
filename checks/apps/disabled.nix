{
  config,
  pkgs,
  sandbox,
}:
# Evaluate the full host, but only run the cleanup scripts in the sandbox.
builtins.seq config.system.build.toplevel.drvPath (
  pkgs.runCommand "disable-apps" { } ''
    mkdir -p brave/policies/managed
    touch brave/policies/managed/{noctalia-color,local}.json
    ${sandbox config.system.activationScripts.braveColor.text}
    test ! -e brave/policies/managed/noctalia-color.json
    test -e brave/policies/managed/local.json
    touch "$out"
  ''
)
