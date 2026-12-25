{ lib, ... }:
let
  bezier = name: start: end: {
    _args = [
      name
      {
        type = "bezier";
        points = [
          start
          end
        ];
      }
    ];
  };
  animation =
    leaf: speed: curve: style:
    {
      inherit leaf speed;
      enabled = true;
      ${if curve == "settle" then "spring" else "bezier"} = curve;
    }
    // lib.optionalAttrs (style != null) { inherit style; };
in
{
  flake.modules.homeManager.desktop = {
    wayland.windowManager.hyprland.settings = {
      curve = [
        (bezier "easeOutQuint" [ 0.23 1 ] [ 0.32 1 ])
        (bezier "glide" [ 0.22 0.65 ] [ 0.3 1 ])
        (bezier "exit" [ 0.35 0.1 ] [ 0.65 0.65 ])
        (bezier "soft" [ 0.25 0.1 ] [ 0.25 1 ])
        {
          _args = [
            "settle"
            {
              type = "spring";
              mass = 1;
              stiffness = 500;
              damping = 40;
            }
          ];
        }
      ];
      animation = [
        (animation "global" 2.5 "glide" null)
        (animation "border" 1.6 "soft" null)
        (animation "windows" 2.2 "glide" null)
        (animation "windowsIn" 2.5 "settle" "popin 94%")
        (animation "windowsOut" 1.5 "exit" "popin 96%")
        (animation "windowsMove" 2 "glide" null)
        (animation "fade" 0.8 "glide" null)
        (animation "fadeOut" 1.5 "exit" null)
        (animation "layersIn" 1.9 "glide" "popin 98%")
        (animation "layersOut" 1.3 "exit" "popin 98%")
        (animation "fadeLayersOut" 1.3 "exit" null)
        (animation "workspaces" 2.8 "easeOutQuint" "slide")
        (animation "specialWorkspace" 2.2 "glide" "slidevert")
        (animation "zoomFactor" 1.8 "glide" null)
      ];
    };
  };
}
