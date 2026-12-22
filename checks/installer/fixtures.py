import json


def disk_usage(disk_fs=None, part_fs=None, mount=None, child="part"):
    return json.dumps(
        {
            "blockdevices": [
                {"path": "/dev/mock", "type": "disk", "fstype": disk_fs, "mountpoints": [None]},
                {"path": "/dev/mock1", "type": child, "fstype": part_fs, "mountpoints": [mount]},
            ]
        }
    )
