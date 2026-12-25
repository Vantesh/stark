{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/git";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} = { lib, config, ... }: {
    # Git replaces config by rename. Keep its writable file beside the managed defaults.
    xdg.configFile."git/config".target = "git/stark";
    home.activation.initGitConfig = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      gitConfig=${lib.escapeShellArg "${config.xdg.configHome}/git/config"}
      if [[ ! -e "$gitConfig" ]]; then
        run ${lib.getExe config.programs.git.package} config --file "$gitConfig" include.path stark
      fi
    '';

    programs.git = {
      enable = true;
      signing = lib.mkIf ((identity.sshPublicKey or null) != null) {
        format = "ssh";
        key = "key::${identity.sshPublicKey}";
        allowedSigners = "${identity.email} ${identity.sshPublicKey}";
        signByDefault = true;
      };
      settings = {
        user = { inherit (identity) name email; };
        "url \"git@github.com:${identity.githubLogin}/\"".insteadOf =
          "https://github.com/${identity.githubLogin}/";
        init.defaultBranch = "main";
        core.untrackedCache = true;
        transfer.fsckObjects = true;
        fetch.prune = true;
        push.autoSetupRemote = true;
        pull.rebase = true;
        rebase.autoSquash = true;
        rebase.missingCommitsCheck = "error";
        merge.conflictStyle = "zdiff3";
        rerere.enabled = true;

        commit.verbose = true;
        diff.algorithm = "histogram";
        diff.colorMoved = "plain";
        status.showStash = true;
        stash.showPatch = true;
        help.autocorrect = "prompt";
        column.ui = "auto";
        branch.sort = "-committerdate";
        tag.sort = "version:refname";
        log.abbrevCommit = true;
        log.graphColor = "blue,yellow,cyan,magenta,green,red";

        color.branch = {
          current = "magenta";
          local = "default";
          remote = "yellow";
          upstream = "green";
          plain = "blue";
        };
        color.decorate = {
          HEAD = "red";
          branch = "blue";
          tag = "yellow";
          remoteBranch = "magenta";
        };
      };

      ignores = lib.mkBefore [
        ".DS_Store"
        ".AppleDouble"
        ".LSOverride"
        "Thumbs.db"
        "ehthumbs.db"
        "Desktop.ini"
        "*.sw[k-p]"
        "*~"
        "*.sublime-workspace"
        ".scratch/"
      ];
    };
  };
}
