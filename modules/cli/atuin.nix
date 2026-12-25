{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/atuin";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      config,
      lib,
      ...
    }:
    let
      # History drops matching commands; thread and output redaction masks only the match.
      credentials = [
        ''(?i)\b[\w-]*(token|secret|password|passwd|passphrase|credential|auth|api[-_]?key|private[-_]?key|access[-_]?key|bw_session|cookie)["']?\s*[:=]\s*[^\r\n]+''
        ''(?i)\b(authorization|x-api-key|cookie)\s*:\s*[^\r\n]+|\b(bearer|basic)\s+\S+''
        ''(?i)--(?:[\w-]+[-_])?(password|passwd|passphrase|token|key|secret|credential|auth|cookie)(?:=|\s+)[^\r\n]+''
        ''(?i)\bset\s+(?:-\S+\s+)*\w*(key|token|secret|password|passwd|passphrase|credential|auth|bw_session)\w*\s+[^\r\n]+''
        ''://[^/\s@]+@''
        ''\bcurl\b[^\r\n]*\s(?:-[a-zA-Z]*[ub]|--user(?:\s|=))[^\r\n]+''
        ''\b((docker|podman)\s+login|mysql|mariadb)\b[^\r\n]*\s-p[^\r\n]+''
        ''\bredis-cli\b[^\r\n]*\s-a[^\r\n]+''
      ];
    in
    {
      programs.atuin = {
        enable = true;
        settings = {
          bind_up_arrow = false;
          enter_accept = true;
          search_mode = "daemon-fuzzy";
          style = "auto";
          inline_height = 25;
          show_help = false;
          keys.scroll_exits = false;
          search.filters = [
            "global"
            "workspace"
            "directory"
            "session"
            "host"
          ];

          security = {
            redact_patterns = credentials;
            # Atuin matches command text before shell variables expand.
            sensitive_files = [
              "auth.json"
              "npm/npmrc"
              "$NPM_CONFIG_USERCONFIG"
              "rbw/*.json"
              "atuin/meta.db*"
              "atuin/session"
              "atuin/key"
              "$ATUIN_HOME/*"
              "$ATUIN_DATA_DIR/*"
            ];
          };
          history_filter = credentials ++ [
            ''(?i)\b\w*(key|token|secret|password|passwd|passphrase|credential|auth|bw_session)\w*\s*=''
            # Literal passwords can also be piped to commands that read stdin.
            ''(^|[\s/;|&()"'])(echo|printf)\s''
            ''(^|[\s/;|&()"'])(rbw|sshpass|ssh-add|ssh-keygen|op\s+read|atuin\s+(account\s+)?(key|login|register))($|[\s;|&()<>"'])''

            # Keep useful pipelines and compound commands such as cd repo && nix build.
            ''^(sudo\s+)?((/usr)?/bin/)?(l|ll|la|ls|lsblk|tree|fastfetch)(\s+[^;&|<>()\n]*)?;?\s*$''
            ''^(cd|history)(\s+[^;&|<>()\n]*)?;?\s*$''
            ''^history\s*\|\s*(head|tail)\s*$''
            ''^(which|whereis|type|command -v|man|sleep|date)\s+[^;&|<>()\n]*$''
            ''^(pwd|help|clear|env|date|true|false|uptime|whoami|hostname|btop|htop|top|opencode|mise|stark|tv(\s+\w[\w-]*)?)\s*;?\s*$''
            ''^(git\s+(status(\s+-[sb]+)?|diff|log)|atuin\s+(sync|status|stats))\s*;?\s*$''
            ''^(printenv|set|alias|umask)(\s|$)''
            ''^(unalias|source|\.) ''
            ''^(jobs|fg|bg|disown|shutdown)(\s|$)''
            "^(logout|exit|reboot|poweroff|halt)$"
            ''^(code|hx|vim|vi|nano|emacs)(\s+[^;&|<>()\n]*)?$''
          ];

          stats = {
            common_subcommands = [
              "cargo"
              "git"
              "gh"
              "go"
              "ip"
              "kubectl"
              "mise"
              "nh"
              "nix"
              "npm"
              "pnpm"
              "port"
              "systemctl"
              "tmux"
              "uv"
            ];
            ignored_commands = [ "atuin" ];
          };
          daemon = {
            enabled = true;
            autostart = true;
            sync_frequency = 900;
          };
          threads.enabled = true;
          # Leave Ctrl-T to Television; thread search remains available via atuin resume.
          bind_ai_resume = lib.mkIf config.programs.television.enable false;
          mcp.feedback = false;
          logs = {
            dir = "${config.xdg.stateHome}/atuin";
            level = "warn";
            retention = "2d";
          };
        };
      };

      home.sessionVariables = rec {
        ATUIN_HOME = "${config.xdg.dataHome}/atuin";
        ATUIN_CONFIG_DIR = "${config.xdg.configHome}/atuin";
        ATUIN_DATA_DIR = ATUIN_HOME;
      };
    };
}
