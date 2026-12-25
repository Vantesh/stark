{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/bash";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      config,
      lib,
      ...
    }:
    {
      home.shellAliases.diff = "diff --color=auto";
      programs.bash = {
        enable = true;
        package = lib.mkDefault null;
        shellOptions = [
          "histappend"
          "globstar"
          "nocaseglob"
          "autocd"
          "cdspell"
          "dirspell"
        ];
        historyControl = [
          "erasedups"
          "ignoreboth"
        ];
        historyFile = "${config.xdg.stateHome}/bash/history";
        historyIgnore = [
          "exit"
          "ls"
          "bg"
          "fg"
          "history"
          "clear"
        ];

        shellAliases = {
          rm = "rm -i";
          mv = "mv -i";
          cp = "cp -i";
          ln = "ln -i";
        };

        initExtra = lib.mkBefore (builtins.readFile ./interactive.bash);
      };
    };
}
