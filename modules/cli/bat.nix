{ pkgs, ... }: {
  # Only built-in assets: avoid Home Manager rebuilding the cache at every login.
  home.packages = [ pkgs.bat ];
  xdg.configFile."bat/config".text = ''
    --map-syntax='*.ino:C++'
    --map-syntax='.ignore:Git Ignore'
    --paging=never
    --style=plain
    --theme=ansi
    --wrap=never
  '';
}
