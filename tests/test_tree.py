"""The walk, the totals and the report, on trees the test builds itself."""

import json
import os
import tempfile
import unittest

from diskreport import report, tree


class FolderTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name

    def tearDown(self):
        for folder, _, _ in os.walk(self.root):
            try:
                os.chmod(folder, 0o700)
            except OSError:
                pass
        self.folder.cleanup()

    def write(self, name, size):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path) or self.root, exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(b"x" * size)
        return path

    def folder_at(self, name):
        path = os.path.join(self.root, name)
        os.makedirs(path, exist_ok=True)
        return path


class WalkTests(FolderTest):
    def test_a_folders_size_is_its_files_plus_everything_under_it(self):
        self.write("a.txt", 100)
        self.write("sub/b.txt", 200)
        self.write("sub/deeper/c.txt", 300)
        result = tree.walk(self.root)
        self.assertEqual(result.total_bytes, 600)
        self.assertEqual(result.files, 3)
        sub = tree.find(result, os.path.join(self.root, "sub"))
        self.assertEqual(sub.total_bytes, 500)
        self.assertEqual(sub.own_bytes, 200)

    def test_an_empty_folder_is_zero_and_says_so(self):
        result = tree.walk(self.root)
        self.assertEqual(result.total_bytes, 0)
        self.assertEqual(result.root.children, [])
        self.assertIn("empty", report.tree_text(result).lower())

    def test_the_walk_stops_at_the_depth_limit_and_says_where(self):
        self.write("a/b/c/d/e/f.txt", 10)
        result = tree.walk(self.root, max_depth=2)
        self.assertEqual(result.deepest, 2)
        stopped = [node for node in result.root.children[0].children]
        self.assertEqual(stopped[0].stopped, "depth limit")

    def test_a_link_back_to_a_parent_does_not_walk_forever(self):
        self.write("sub/file.txt", 10)
        os.symlink(self.root, os.path.join(self.root, "sub", "loop"))
        result = tree.walk(self.root)
        self.assertEqual(result.total_bytes, 10)
        self.assertGreaterEqual(result.links_skipped, 1)

    def test_a_link_to_a_file_is_not_counted_unless_asked(self):
        target = self.write("real.bin", 500)
        os.symlink(target, os.path.join(self.root, "alias.bin"))
        plain = tree.walk(self.root)
        self.assertEqual(plain.total_bytes, 500)
        self.assertEqual(plain.links_skipped, 1)
        followed = tree.walk(self.root, follow_links=True)
        self.assertEqual(followed.total_bytes, 1000)

    def test_a_link_to_a_folder_is_never_entered_twice(self):
        self.write("sub/file.txt", 400)
        os.symlink(os.path.join(self.root, "sub"), os.path.join(self.root, "sub-link"))
        result = tree.walk(self.root, follow_links=True)
        self.assertEqual(result.total_bytes, 400)
        self.assertEqual([child.name for child in result.root.children], ["sub"])
        self.assertEqual([reason for _, reason in result.repeats],
                         ["already visited, so not entered again"])

    def test_following_a_link_back_to_the_parent_is_stopped_by_the_inode_guard(self):
        # The guard is the thing that ends this, not the "links are not files" rule:
        # with links followed, the walk reaches the parent again and must refuse it.
        self.write("sub/file.txt", 400)
        os.symlink(self.root, os.path.join(self.root, "sub", "back-to-root"))
        result = tree.walk(self.root, follow_links=True)
        self.assertEqual(result.total_bytes, 400)
        self.assertEqual(result.errors, [])            # nothing failed
        self.assertEqual(len(result.repeats), 1)
        self.assertIn("already visited", result.repeats[0][1])

    def test_a_folder_reached_through_a_link_is_entered_once_and_counted_once(self):
        self.write("a/file.txt", 300)
        self.write("b/other.txt", 100)
        os.symlink(os.path.join(self.root, "a"), os.path.join(self.root, "b", "a-link"))
        result = tree.walk(self.root, follow_links=True)
        self.assertEqual(result.total_bytes, 400)

    def test_a_hard_link_is_counted_once(self):
        first = self.write("one.bin", 700)
        os.link(first, os.path.join(self.root, "two.bin"))
        result = tree.walk(self.root)
        self.assertEqual(result.total_bytes, 700)
        self.assertEqual(result.hardlinks_saved, 1)

    def test_a_folder_that_cannot_be_read_is_reported_not_skipped_silently(self):
        self.write("open.txt", 100)
        hidden = self.folder_at("closed")
        self.write("closed/secret.bin", 900)
        os.chmod(hidden, 0o000)
        result = tree.walk(self.root)
        self.assertEqual(result.total_bytes, 100)
        self.assertEqual([reason for _, reason in result.errors], ["Permission denied"])

    def test_a_folder_that_does_not_exist_is_refused(self):
        with self.assertRaises(tree.SpaceError):
            tree.walk(os.path.join(self.root, "nope"))

    def test_a_negative_depth_limit_is_refused(self):
        with self.assertRaises(tree.SpaceError):
            tree.walk(self.root, max_depth=-1)

    def test_a_tree_two_hundred_levels_deep_does_not_blow_the_stack(self):
        path = self.root
        for level in range(200):
            path = os.path.join(path, "d")
            os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "leaf.bin"), "wb") as handle:
            handle.write(b"z" * 40)
        result = tree.walk(self.root, max_depth=300)
        self.assertEqual(result.total_bytes, 40)
        self.assertEqual(result.deepest, 200)


class ReportTests(FolderTest):
    def setUp(self):
        super().setUp()
        self.write("videos/clip.mp4", 3000)
        self.write("docs/notes.txt", 300)
        self.write("top.txt", 30)
        self.result = tree.walk(self.root)

    def test_the_biggest_folders_come_back_in_order(self):
        biggest = tree.top_folders(self.result, 2)
        self.assertEqual([node.name for node in biggest], ["videos", "docs"])

    def test_a_size_filter_leaves_out_the_small_ones(self):
        biggest = tree.top_folders(self.result, 10, min_bytes=1000)
        self.assertEqual([node.name for node in biggest], ["videos"])

    def test_why_splits_a_folder_into_files_here_and_folders_under_it(self):
        node = tree.find(self.result, os.path.join(self.root, "docs"))
        text = report.why_text(node)
        self.assertIn("docs", text)
        self.assertIn("300 B", text)

    def test_the_tree_text_carries_the_total_and_the_bars(self):
        text = report.tree_text(self.result, depth=1)
        self.assertIn("Total", text)
        self.assertIn("#", text)
        self.assertIn("videos/", text)

    def test_a_path_typed_with_a_trailing_slash_is_the_same_folder(self):
        node = tree.find(self.result, os.path.join(self.root, "videos") + os.sep)
        self.assertEqual(node.name, "videos")

    def test_another_filesystem_is_a_note_not_a_failure(self):
        # A mount point is somebody else's disk: it is reported separately, so a scan
        # of a real disk does not exit 1 for every /proc and /sys it meets.
        import unittest.mock as mock

        class FakeEntry:
            def __init__(self, path, name, device):
                self.path = os.path.join(path, name)
                self.name = name
                self._device = device

            def is_symlink(self):
                return False

            def is_dir(self, follow_symlinks=True):
                return self.name == "mnt"

            def stat(self, follow_symlinks=True):
                class Info:
                    st_dev = self._device
                    st_ino = 999
                    st_size = 0
                    st_nlink = 1
                return Info()

        class FakeListing:
            def __init__(self, entries):
                self._entries = entries

            def __enter__(self):
                return iter(self._entries)

            def __exit__(self, *args):
                return False

        real_scandir = os.scandir

        def fake_scandir(path):
            listing = real_scandir(path)
            entries = list(listing)
            listing.close()
            if os.path.abspath(path) == os.path.abspath(self.root):
                entries = entries + [FakeEntry(self.root, "mnt", os.stat(self.root).st_dev + 1)]
            return FakeListing(entries)

        with mock.patch("diskreport.tree.os.scandir", side_effect=fake_scandir):
            result = tree.walk(self.root)
        self.assertEqual(result.errors, [])
        self.assertEqual([path for path, _ in result.mounts_skipped],
                         [os.path.join(self.root, "mnt")])

    def test_a_path_outside_the_walk_is_refused(self):
        with self.assertRaises(tree.SpaceError):
            tree.find(self.result, "/etc")

    def test_a_path_that_was_not_walked_is_refused(self):
        with self.assertRaises(tree.SpaceError):
            tree.find(self.result, os.path.join(self.root, "missing"))


if __name__ == "__main__":
    unittest.main()
