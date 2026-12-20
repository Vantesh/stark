{ pins, ... }:
let
  emojiFamily = "Apple Color Emoji";
  appleEmoji =
    pkgs:
    pkgs.stdenvNoCC.mkDerivation {
      pname = "apple-color-emoji";
      version = pins._meta.appleEmoji.tag;
      src = pins.appleEmoji;
      dontUnpack = true;
      installPhase = ''
        runHook preInstall
        install -Dm644 "$src" "$out/share/fonts/truetype/AppleColorEmoji.ttf"
        runHook postInstall
      '';
      meta.license = pkgs.lib.licenses.unfree;
    };
in
{
  flake.modules.nixos.desktop =
    { pkgs, ... }:
    {
      # Select system fallbacks explicitly so Noto Color Emoji isn't installed.
      fonts = {
        enableDefaultPackages = false;
        packages = with pkgs; [
          dejavu_fonts
          liberation_ttf
          unifont
          noto-fonts-cjk-sans
          noto-fonts-cjk-serif
          (appleEmoji pkgs)
        ];
        fontconfig.defaultFonts.emoji = [ emojiFamily ];
      };
    };

  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif;
    in
    {
      fonts.fontconfig.enable = true;
      home.packages = [
        pkgs.inter
        pkgs.nerd-fonts.jetbrains-mono
      ];
      fonts.fontconfig.defaultFonts = {
        sansSerif = [ "Inter" ];
        monospace = [ "JetBrainsMono Nerd Font" ];
        emoji = [ emojiFamily ];
      };

      gtk.font = lib.mkIf (sansSerif != [ ]) {
        name = builtins.head sansSerif;
        size = 11;
      };
    };
}
