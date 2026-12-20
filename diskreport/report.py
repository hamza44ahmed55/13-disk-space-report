"""The lines a person reads: where the space went, and what adds up to it."""

from __future__ import annotations

from diskreport.tree import Node, Walk

LABELS = {
    "ar": {
        "total": "المجموع", "apparent": "حجم الملفات زي ما هي مكتوبة، مش المساحة المحجوزة على القرص", "folders": "فولدرات", "files": "ملفات", "biggest": "أكبر الفولدرات",
        "here": "في الفولدر ده على طول", "inside": "جوه الفولدرات اللي تحته",
        "skipped": "حاجات اتخطيناها", "mounts": "أقراص تانية وقفنا عندها", "path": "المسار", "reason": "السبب",
        "links": "لينكات ماتمشيتش وراها", "hardlinks": "ملفات متكررة بنفس المكان اتحسبت مرة",
        "depth": "أعمق مستوى", "nothing": "الفولدر فاضي.", "of": "من",
        "depth_stop": "وقفنا عند حد العمق", "unreadable": "مقدرناش نقراه",
        "none_big": "مفيش فولدر أكبر من الحد اللي طلبته.", "repeats": "فولدرات شوفناها قبل كده",
        "why": "ليه الحجم ده", "in_files": "ملفات", "share": "نسبته",
    },
    "en": {
        "total": "Total", "apparent": "the size the files report, not the blocks reserved on disk", "folders": "folders", "files": "files", "biggest": "Biggest folders",
        "here": "in this folder directly", "inside": "in the folders under it",
        "skipped": "Skipped", "mounts": "Other filesystems not entered", "path": "Path", "reason": "Reason",
        "links": "links not followed", "hardlinks": "hard links counted once",
        "depth": "deepest level", "nothing": "This folder is empty.", "of": "of",
        "depth_stop": "stopped at the depth limit", "unreadable": "could not be read",
        "none_big": "No folder is bigger than the size you asked for.", "repeats": "Folders seen before",
        "why": "Where this size comes from", "in_files": "files", "share": "share",
    },
}


def label(lang: str, key: str) -> str:
    return LABELS.get(lang, LABELS["en"]).get(key, key)


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def bar(part: int, whole: int, width: int = 12) -> str:
    if whole <= 0:
        return ""
    filled = max(1, round(width * part / whole)) if part else 0
    return "#" * filled + "." * (width - filled)


def tree_text(result: Walk, depth: int = 2, min_bytes: int = 0, lang: str = "en") -> str:
    """The tree, with each folder's share of the whole next to it."""
    total = result.total_bytes
    lines = [f"{label(lang, 'total')}: {human(total)} ({label(lang, 'apparent')})   "
             f"{result.dirs} {label(lang, 'folders')}   {result.files} {label(lang, 'files')}   "
             f"{label(lang, 'depth')}: {result.deepest}"]
    lines.append(f"{result.root.path}  {human(total)}  {bar(total, total)}")
    if not result.root.children and not result.root.files:
        lines.append(label(lang, "nothing"))

    def walk_out(node: Node, level: int) -> None:
        # Small explicit stack again: the report should not be the thing that recurses
        # too deep when the tree is the reason this tool exists.
        stack = [(child, level) for child in sorted(node.children, key=lambda n: -n.total_bytes)][::-1]
        while stack:
            current, current_level = stack.pop()
            if current.total_bytes < min_bytes:
                continue
            indent = "  " * current_level
            note = ""
            if current.stopped == "depth limit":
                note = f"   ({label(lang, 'depth_stop')})"
            elif current.stopped == "could not be read":
                note = f"   ({label(lang, 'unreadable')})"
            lines.append(f"{indent}{current.name}/  {human(current.total_bytes)}  "
                         f"{bar(current.total_bytes, total)}{note}")
            if current_level < depth:
                for child in sorted(current.children, key=lambda n: -n.total_bytes)[::-1]:
                    stack.append((child, current_level + 1))

    if depth > 0:
        walk_out(result.root, 1)
    if result.links_skipped:
        lines.append(f"{label(lang, 'links')}: {result.links_skipped}")
    if result.hardlinks_saved:
        lines.append(f"{label(lang, 'hardlinks')}: {result.hardlinks_saved}")
    return "\n".join(lines)


def top_text(result: Walk, folders: list[Node], lang: str = "en") -> str:
    if not folders:
        return label(lang, "none_big")
    lines = [f"{label(lang, 'biggest')}:"]
    for number, node in enumerate(folders, start=1):
        share = f"{100 * node.total_bytes / result.total_bytes:.0f}%" if result.total_bytes else "0%"
        lines.append(f"{number}. {node.path}  {human(node.total_bytes)}  "
                     f"{bar(node.total_bytes, result.total_bytes)} {share}")
    return "\n".join(lines)


def why_text(node: Node, lang: str = "en") -> str:
    lines = [f"{node.path}  {human(node.total_bytes)}"]
    lines.append(f"{label(lang, 'here')}: {human(node.own_bytes)} "
                 f"({node.files} {label(lang, 'in_files')})")
    if node.children:
        lines.append(f"{label(lang, 'inside')}:")
        for child in sorted(node.children, key=lambda item: -item.total_bytes):
            share = f"{100 * child.total_bytes / node.total_bytes:.0f}%" if node.total_bytes else "0%"
            lines.append(f"  {child.name}/  {human(child.total_bytes)}  "
                         f"{bar(child.total_bytes, node.total_bytes)} {share}")
    return "\n".join(lines)


def errors_text(result: Walk, lang: str = "en") -> str:
    lines = []
    if result.repeats:
        lines.append(f"{label(lang, 'repeats')}: {len(result.repeats)}")
        for path, reason in result.repeats[:5]:
            lines.append(f"  {path}  ({reason})")
    if result.mounts_skipped:
        lines.append(f"{label(lang, 'mounts')}: {len(result.mounts_skipped)}")
        for path, reason in result.mounts_skipped[:5]:
            lines.append(f"  {path}  ({reason})")
    if not result.errors:
        return "\n".join(lines)
    lines.append(f"{label(lang, 'skipped')}: {len(result.errors)}")
    for path, reason in result.errors[:10]:
        lines.append(f"  {path}  ({reason})")
    if len(result.errors) > 10:
        lines.append(f"  ... and {len(result.errors) - 10} more")
    return "\n".join(lines)
