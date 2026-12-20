{
  lib,
  config,
  options,
  osConfig,
  ...
}:
let
  host = "${config.home.sessionVariables.NH_OS_FLAKE}#nixosConfigurations.${osConfig.networking.hostName}";
  optionChannel = name: label: path: prefixLength: {
    metadata = {
      inherit name;
      description = "Inspect ${label} options in the local checkout";
    };
    source.command = ''
      nix eval --raw ${lib.escapeShellArg host} --apply 'h:
        let lib = h.pkgs.lib; in
        lib.concatMapStringsSep "\n" (o: lib.showOption (lib.drop ${toString prefixLength} o.loc))
          (lib.collect lib.isOption h.${path})
      ' | grep -E '^[a-zA-Z0-9_."-]+$'
    '';
    preview.command = ''
      nix eval --raw ${lib.escapeShellArg "${host}.${path}"}.'{}' --apply 'o:
        let
          show = v:
            if builtins.isFunction v then "<function>"
              else if builtins.isAttrs v then
                if v.type or null == "derivation" then v.name
                else "<attributes: " + builtins.concatStringsSep ", " (builtins.attrNames v) + ">"
            else if builtins.isPath v then toString v
            else v;
          value = if builtins.isList o.value then map show o.value else show o.value;
        in "Defined in:\n" + builtins.concatStringsSep "\n" o.files
          + "\n\nValue:\n" + (if o.isDefined then builtins.toJSON value else "<unset>")
      '
    '';
  };
in
lib.mkIf config.programs.television.enable {
  # The NixOS flake exposes the evaluated Home Manager config, not its options.
  lib.stark = { inherit options; };
  programs.television.channels = {
    nixos-config = optionChannel "nixos-config" "NixOS" "options" 0;
    home-manager-config =
      optionChannel "home-manager-config" "Home Manager"
        "config.home-manager.users.${config.home.username}.lib.stark.options"
        3;
    nixos-generations = {
      metadata = {
        name = "nixos-generations";
        description = "Compare each generation with the previous available one";
        requirements = [ "stark" ];
      };
      source = {
        command = "stark list | tac";
        display = ''{split:\t:0}  {split:\t:1}'';
        output = ''{split:\t:0}'';
        no_sort = true;
      };
      preview.command = ''stark diff {split:\t:0}'';
    };
  };
}
