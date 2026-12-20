{
  flake.modules.homeManager.agents =
    {
      config,
      pkgs,
      lib,
      ...
    }:
    let
      data = "${config.xdg.dataHome}/agents";
      cache = "${config.xdg.cacheHome}/agents";
      state = "${config.xdg.stateHome}/agents";
      scratch = "${cache}/scratch";
      directories = [
        data
        "${data}/workspaces"
        "${data}/vms"
        "${data}/assets"
        "${data}/tools"
        "${data}/scripts"
        state
        cache
        "${cache}/builds"
      ];
      commands = config.agents.launchers;
      managedCommand = name: exe: "${lib.escapeShellArg name}) cmd=${lib.escapeShellArg exe} ;;";
      runner = pkgs.writeShellScriptBin "agent-run" ''
        set -eu
        cmd=''${0##*/}
        if [[ $cmd == agent-run ]]; then
          cmd=''${1:?usage: agent-run <command> [args...]}
          shift
        fi
        [[ ''${cmd##*/} =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.+-]*$ ]] || exit 2
        case $cmd in
          ${lib.concatStringsSep "\n" (lib.mapAttrsToList managedCommand commands)}
          */*) ;;
          *)
            path=$(type -P -- "$cmd") || {
              echo "agent-run: $cmd not installed" >&2
              exit 127
            }
            cmd=$path ;;
        esac

        export AGENT_CACHE_HOME=${lib.escapeShellArg cache}
        if [[ $(${pkgs.coreutils}/bin/realpath -m "$AGENT_CACHE_HOME") != "$AGENT_CACHE_HOME" ]]; then
          echo "agent-run: unsafe cache path: $AGENT_CACHE_HOME" >&2
          exit 1
        fi
        # Check parents before creating any missing cache children.
        for dir in ${lib.escapeShellArgs (directories ++ [ scratch ])}; do
          if [[ ! -L $dir && ! -e $dir && ( $dir == "$AGENT_CACHE_HOME" || $dir == "$AGENT_CACHE_HOME/"* ) ]]; then
            (umask 077; ${pkgs.coreutils}/bin/mkdir -p -m 700 -- "$dir")
          fi
          if [[ -L $dir || ! -d $dir || $(${pkgs.coreutils}/bin/stat -c %u:%a "$dir") != "$UID:700" ]]; then
            echo "agent-run: missing or unsafe directory: $dir" >&2
            exit 1
          fi
        done

        export AGENT_DATA_HOME=${lib.escapeShellArg data}
        export AGENT_STATE_HOME=${lib.escapeShellArg state}
        export AGENT_BUILD_HOME="$AGENT_CACHE_HOME/builds"
        TMPDIR=$(${pkgs.coreutils}/bin/mktemp -d "$AGENT_CACHE_HOME/scratch/session.XXXXXXXX")
        export TMPDIR AGENT_TMPDIR="$TMPDIR"
        # tmpfiles skips the locked directory and its entire subtree.
        exec ${pkgs.util-linux}/bin/flock "$TMPDIR" "$cmd" "$@"
      '';
      launchers = pkgs.linkFarm "agent-launchers" (
        lib.mapAttrs (_: _: "${runner}/bin/agent-run") commands
      );
    in
    {
      options.agents.launchers = lib.mkOption {
        type = lib.types.attrsOf lib.types.str;
        default = { };
        internal = true;
      };
      config = {
        persist.directories = [
          data
          state
        ];
        systemd.user.tmpfiles.rules = map (dir: "d ${dir} 0700") directories ++ [
          "d ${scratch} 0700 - - 14d"
        ];
        home = {
          sessionVariables = {
            AGENT_CACHE_HOME = cache;
            AGENT_STATE_HOME = state;
          };
          sessionPath = lib.mkIf (commands != { }) (lib.mkBefore [ "${launchers}" ]);
          packages = [
            runner
            pkgs.bubblewrap
          ];
        };
      };
    };
}
