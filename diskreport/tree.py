"""Walking a folder tree without running out of stack, looping, or lying about sizes.

A folder's size is not a number the filesystem keeps: it is the sum of every file under
it, which means visiting all of them. That is what makes this a recursion problem, and
also what makes a naive recursion dangerous: a tree deep enough exhausts the interpreter
stack, and a tree with a link back to an ancestor never ends at all.

So the walk here keeps its own stack instead of using the call stack, remembers every
directory it has entered by its inode so a loop stops on the second visit, and counts a
hard link once rather than once per name. What it could not read is reported rather than
silently missing from the total.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


class SpaceError(ValueError):
    """A request that cannot be answered, said in one sentence."""


@dataclass
class Node:
    """One folder, its files, and what was found under it."""

    path: str
    depth: int = 0
    files: int = 0
    own_bytes: int = 0                  # files sitting directly in this folder
    total_bytes: int = 0                # this folder and everything under it
    children: list["Node"] = field(default_factory=list)
    stopped: str = ""                   # why the walk did not go deeper, if it did not

    @property
    def name(self) -> str:
        return os.path.basename(self.path) or self.path

    def child(self, name: str) -> "Node | None":
        for node in self.children:
            if node.name == name:
                return node
        return None


@dataclass
class Walk:
    """The tree that came out of a walk, and everything that got in the way."""

    root: Node
    errors: list[tuple[str, str]] = field(default_factory=list)
    mounts_skipped: list[tuple[str, str]] = field(default_factory=list)
    repeats: list[tuple[str, str]] = field(default_factory=list)
    links_skipped: int = 0
    hardlinks_saved: int = 0
    dirs: int = 0
    files: int = 0
    deepest: int = 0

    @property
    def total_bytes(self) -> int:
        return self.root.total_bytes


def _entry_error(problem: OSError) -> str:
    return problem.strerror or str(problem)


def walk(root: str, max_depth: int = 64, follow_links: bool = False,
         one_filesystem: bool = True) -> Walk:
    """Every folder under root, with sizes, using a stack instead of recursion.

    max_depth is a hard stop, not a hint: past it a folder is recorded with the reason
    instead of being entered. Directories are remembered by (device, inode), so a link
    back to a parent ends the walk instead of repeating it forever.
    """
    if not os.path.isdir(root):
        raise SpaceError(f"{root} is not a folder")
    if max_depth < 0:
        raise SpaceError("the depth limit cannot be negative")

    root_node = Node(path=os.path.abspath(root))
    result = Walk(root=root_node)
    root_device = os.stat(root_node.path).st_dev

    # (node, path, depth) — the explicit stack that replaces the call stack.
    stack: list[tuple[Node, str, int]] = [(root_node, root_node.path, 0)]
    seen_dirs: set[tuple[int, int]] = {(os.stat(root_node.path).st_dev,
                                       os.stat(root_node.path).st_ino)}
    seen_files: set[tuple[int, int]] = set()
    order: list[Node] = []

    while stack:
        node, path, depth = stack.pop()
        result.dirs += 1
        result.deepest = max(result.deepest, depth)
        try:
            with os.scandir(path) as listing:
                entries = list(listing)
        except OSError as problem:
            result.errors.append((path, _entry_error(problem)))
            node.stopped = "could not be read"
            order.append(node)
            continue

        for entry in sorted(entries, key=lambda item: item.name):
            try:
                link = entry.is_symlink()
                if link and not follow_links:
                    result.links_skipped += 1
                    continue
                if entry.is_dir(follow_symlinks=follow_links):
                    if depth + 1 > max_depth:
                        node.stopped = "depth limit"
                        continue
                    try:
                        info = entry.stat(follow_symlinks=follow_links)
                    except OSError as problem:
                        result.errors.append((entry.path, _entry_error(problem)))
                        continue
                    if one_filesystem and info.st_dev != root_device:
                        # Not a failure: a mount is somebody else's disk, and counting
                        # it would report space this folder does not hold.
                        result.mounts_skipped.append((entry.path, "another filesystem, not entered"))
                        continue
                    marker = (info.st_dev, info.st_ino)
                    if marker in seen_dirs:
                        # A link back to a folder already opened, or a second name for
                        # it. Nothing is missing, so this is a note, not a failure: it is
                        # what stops a loop when links are followed.
                        result.repeats.append((entry.path, "already visited, so not entered again"))
                        continue
                    seen_dirs.add(marker)
                    child = Node(path=entry.path, depth=depth + 1)
                    node.children.append(child)
                    stack.append((child, entry.path, depth + 1))
                else:
                    # A link to a file is the link itself unless the caller asked to
                    # count what is behind it, which is what follow_links means.
                    info = entry.stat(follow_symlinks=follow_links)
                    result.files += 1
                    marker = (info.st_dev, info.st_ino)
                    if info.st_nlink > 1:
                        if marker in seen_files:
                            result.hardlinks_saved += 1
                            continue
                        seen_files.add(marker)
                    node.files += 1
                    node.own_bytes += info.st_size
            except OSError as problem:
                result.errors.append((entry.path, _entry_error(problem)))

        if node.stopped == "depth limit" and node.children:
            node.stopped = ""      # other folders here were entered, so this is not stopped
        order.append(node)

    # Totals bottom-up from the order the nodes were finished in, so no recursion.
    for node in reversed(order):
        node.total_bytes = node.own_bytes + sum(child.total_bytes for child in node.children)
    return result


def top_folders(result: Walk, count: int = 10, min_bytes: int = 0) -> list[Node]:
    """The biggest folders, deepest first, without counting a folder twice."""
    folders: list[Node] = []
    stack = [result.root]
    while stack:
        node = stack.pop()
        for child in node.children:
            if child.total_bytes >= min_bytes:
                folders.append(child)
            stack.append(child)
    folders.sort(key=lambda node: (-node.total_bytes, node.path))
    return folders[:count]


def find(result: Walk, path: str) -> Node:
    """The node for a path inside the tree that was walked."""
    wanted = os.path.abspath(path).rstrip(os.sep) or os.sep
    root = result.root.path.rstrip(os.sep) or os.sep
    if wanted == root:
        return result.root
    prefix = root if root.endswith(os.sep) else root + os.sep
    if not wanted.startswith(prefix):
        raise SpaceError(f"{path} is not inside {root}")
    node = result.root
    for part in wanted[len(prefix):].split(os.sep):
        found = node.child(part)
        if found is None:
            raise SpaceError(f"{path} was not part of the walk")
        node = found
    return node
