let
  size = width: height: [
    "monitor_w*${width}"
    "monitor_h*${height}"
  ];
in
{
  inherit size;
  centeredFloat = name: match: width: height: {
    inherit name match;
    float = true;
    center = true;
    size = size width height;
  };
}
