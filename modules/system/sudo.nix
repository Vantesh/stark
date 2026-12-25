{
  identity,
  config,
  lib,
  ...
}:
let
  user = identity.login;
  sudo = config.security.sudo-rs;
  pam = config.security.pam.services;
  usesUnixAuth = name: pam.${name}.enable or false && pam.${name}.unixAuth;
  allCommands = cmd: (cmd.command or cmd) == "ALL";
in
{
  users.users.${user}.extraGroups = [ "wheel" ];
  security.sudo-rs = {
    enable = true;
    execWheelOnly = true;
    extraConfig = "Defaults passwd_timeout=0, passwd_tries=5, timestamp_timeout=10";
  };

  assertions = [
    {
      assertion =
        builtins.elem "wheel" config.users.users.${user}.extraGroups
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
}
