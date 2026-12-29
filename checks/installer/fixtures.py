import json


def disk_usage(disk_fs=None, part_fs=None, mount=None, child="part", start=2048):
    return json.dumps(
        {
            "blockdevices": [
                {
                    "path": "/dev/mock",
                    "type": "disk",
                    "fstype": disk_fs,
                    "mountpoints": [],
                    "size": 84 << 30,
                },
                {
                    "path": "/dev/mock1",
                    "type": child,
                    "fstype": part_fs,
                    "mountpoints": [mount],
                    "start": start if child == "part" else None,
                    "size": 32 << 30,
                },
            ]
        }
    )
