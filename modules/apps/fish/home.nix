{ lib, pkgs, ... }:
{
  programs.fish = {
    enable = true;
    shellAliases.cp = "cp -i";

    plugins = [
      {
        name = "autopair";
        src = pkgs.fishPlugins.autopair.src;
      }
      {
        name = "done";
        src = pkgs.fishPlugins.done.src;
      }
    ];

    interactiveShellInit = lib.mkAfter ''
      bind escape,escape 'fish_commandline_prepend sudo'
      set -g fish_greeting
      set -g __done_notification_urgency_level low
      set -g __done_min_cmd_duration 30000

      function clear --description 'Clear the screen and the command line'
          command clear
          commandline -f clear-screen
      end

      function prompt_newline --on-event fish_postexec
          printf "\n"
      end

      set -gx LESS_TERMCAP_mb \e'[1;34m'
      set -gx LESS_TERMCAP_md $LESS_TERMCAP_mb
      set -gx LESS_TERMCAP_so \e'[1;33m'
      set -gx LESS_TERMCAP_se \e'[0;10m'
      set -gx LESS_TERMCAP_us \e'[4;35m'
      set -gx LESS_TERMCAP_ue $LESS_TERMCAP_se
      set -gx LESS_TERMCAP_me $LESS_TERMCAP_se
      set -gx GROFF_NO_SGR 1
    '';
  };

  home.packages = [ pkgs.ouch ];

  xdg.configFile."fish/functions/extract.fish".source = ./functions/extract.fish;
}
