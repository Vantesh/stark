{ fetchzip }:
{
  wallpapers = fetchzip {
    name = "stark-wallpapers-v1";
    url = "https://github.com/vantesh/stark/releases/download/assets-v1/wallpapers.tar.gz";
    hash = "sha256-y1UbxEQF+FAskTI8CIcQum3unakJnhlykr3W5IJVbvI=";
  };
}
