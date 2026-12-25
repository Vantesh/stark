{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/mise";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/mise";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.stateHome}/mise";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      pins,
      pkgs,
      ...
    }:
    {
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
