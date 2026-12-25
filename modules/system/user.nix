{
  identity,
  config,
  lib,
  utils,
  pkgs,
  ...
}:
let
  user = identity.login;
  inherit (config.users) users;
  login = users.${user};
  normalUsers = lib.filterAttrs (_: account: account.enable && account.isNormalUser) users;
  loginShells = map utils.toShellPath config.environment.shells;
  noOtherPasswords =
    u: u.password == null && u.initialPassword == null && u.initialHashedPassword == null;
in
{
  users.users.root.hashedPassword = "!";
  users.users.${user} = {
    inherit (identity) uid;
    isNormalUser = true;
    # NixOS already sets mkDefault for normal users; leave host overrides possible.
    shell = lib.mkOverride 900 pkgs.fish;
  };
  programs.fish = {
    enable = lib.mkDefault true;
    useBabelfish = true;
    shellAliases = {
      ls = null;
      ll = null;
    };
  };
  assertions = [
    {
      assertion =
        config.users.mutableUsers && config.security.shadow.enable && !config.services.userborn.enable;
      message = "Stark needs mutable NixOS users with Shadow enabled and Userborn disabled.";
    }
    {
      assertion = lib.all (key: users.${key}.name == key) (builtins.attrNames users);
      message = "Each users.users name must match its attribute key.";
    }
    {
      assertion =
        users.root.enable
        && users.root.hashedPassword == "!"
        && users.root.hashedPasswordFile == null
        && noOtherPasswords users.root;
      message = "Keep root enabled with only users.users.root.hashedPassword = \"!\".";
    }
    {
      assertion =
        user != "root"
        && builtins.attrNames normalUsers == [ user ]
        && login.createHome
        && login.expires == null
        && login.shell != null
        && builtins.elem (utils.toShellPath login.shell) loginShells
        && login.hashedPasswordFile == (config.lib.stark.systemState.loginFile or null)
        && login.hashedPassword == null
        && noOtherPasswords login;
      message = "Stark requires ${user} as its only normal user, with a home, a login shell and no expiry. Set the password in the installer.";
    }
    {
      assertion =
        config.security.pam.services.login.enable or false && config.security.pam.services.login.unixAuth;
      message = "Keep Unix password authentication enabled for login.";
    }
  ];
}
