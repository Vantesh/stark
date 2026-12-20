{ pins, ... }:
{
  flake.modules.homeManager.shell =
    { config, pkgs, ... }:
    {
      persist.directories = [
        "${config.xdg.configHome}/mise"
        "${config.xdg.dataHome}/mise"
        "${config.xdg.stateHome}/mise"
      ];
      programs.mise = {
        enable = true;
        package = pkgs.runCommand "mise-${pins._meta.mise.version}" { meta.mainProgram = "mise"; } ''
          tar -xzf ${pins.mise} mise/bin/mise mise/man/man1/mise.1
          install -Dm755 mise/bin/mise "$out/bin/mise"
          install -Dm644 mise/man/man1/mise.1 "$out/share/man/man1/mise.1"
        '';
      };
    };
}
