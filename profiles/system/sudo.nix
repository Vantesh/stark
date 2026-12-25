{
  flake.modules.nixos.system =
    {
      config,
      lib,
      utils,
      ...
    }:
    let
      inherit (config.stark) user;
      inherit (config.users) users;
      login = users.${user};
      normalUsers = lib.filterAttrs (_: account: account.enable && account.isNormalUser) users;
      loginShells = map utils.toShellPath config.environment.shells;
      sudo = config.security.sudo-rs;
      pam = config.security.pam.services;
      usesUnixAuth = name: pam.${name}.enable or false && pam.${name}.unixAuth;
      allCommands = cmd: (cmd.command or cmd) == "ALL";
      noOtherPasswords =
        u: u.password == null && u.initialPassword == null && u.initialHashedPassword == null;
    in
    {
      users.users.root.hashedPassword = "!";
      users.users.${user}.extraGroups = [ "wheel" ];
      security.sudo-rs = {
        enable = true;
        execWheelOnly = true;
        extraConfig = "Defaults passwd_timeout=0, passwd_tries=5, timestamp_timeout=10";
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
            builtins.elem "wheel" login.extraGroups
            && sudo.enable
            && sudo.wheelNeedsPassword
            && lib.any (
              r:
              r.runAs == "ALL:ALL"
              && r.host == "ALL"
              && builtins.elem "wheel" r.groups
              && lib.any allCommands r.commands
            ) sudo.extraRules
            && lib.all usesUnixAuth [
              "login"
              "sudo"
              "sudo-i"
            ];
          message = "Keep ${user} in wheel with password-authenticated sudo enabled.";
        }
        {
          assertion =
            !(lib.hasInfix "NOPASSWD" sudo.extraConfig)
            && lib.all (cmd: !allCommands cmd || !(builtins.elem "NOPASSWD" (cmd.options or [ ]))) (
              lib.concatMap (r: r.commands) sudo.extraRules
            );
          message = "Passwordless sudo rules must name a specific command in extraRules.";
        }
      ];
    };
}
