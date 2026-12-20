"""Search the original window without granting remote control."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kitty.boss import Boss


def main(args: list[str]):
    try:
        return input("Find (empty clears highlights): ")
    except (EOFError, KeyboardInterrupt):
        return None


def handle_result(args: list[str], query: str | None, target_window_id: int, boss: "Boss"):
    window = boss.window_id_map.get(target_window_id)
    if window is None or query is None:
        return
    if not query:
        window.remove_marker()
        return
    window.set_marker(("itext", "1", query))
    window.scroll_to_mark(prev=True)
