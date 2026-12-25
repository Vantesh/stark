PS1='\[\e[32m\]\u\[\e[37m\]@\[\e[36m\]\h\[\e[37m\] in \[\e[35m\]\w\n\[\e[32m\]\$ \[\e[0m\]'
PROMPT_DIRTRIM=2
PROMPT_COMMAND='history -a'
HISTTIMEFORMAT='%F %T '

bind Space:magic-space
bind "set completion-ignore-case on"
bind "set completion-map-case on"
bind "set show-all-if-ambiguous on"
bind "set mark-symlinked-directories on"
bind '"\e[A": history-search-backward'
bind '"\e[B": history-search-forward'

unalias ls cat 2>/dev/null || true
ls() {
  if [[ -t 1 ]] && type -P lez >/dev/null; then
    command lez --group-directories-first --short-nix "$@"
  else
    command ls "$@"
  fi
}
cat() {
  if [[ -t 1 && $# == 1 && $1 != -* && -f $1 ]] && type -P bat >/dev/null; then
    command bat -- "$1"
  else
    command cat "$@"
  fi
}

set -o noclobber
