"""The command line: what it prints and the exit code a script reads."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from diskreport import cli


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name
        os.makedirs(os.path.join(self.root, "videos"))
        os.makedirs(os.path.join(self.root, "docs"))
        with open(os.path.join(self.root, "videos", "clip.mp4"), "wb") as handle:
            handle.write(b"v" * 4000)
        with open(os.path.join(self.root, "docs", "note.txt"), "wb") as handle:
            handle.write(b"n" * 400)

    def tearDown(self):
        for folder, _, _ in os.walk(self.root):
            try:
                os.chmod(folder, 0o700)
            except OSError:
                pass
        self.folder.cleanup()

    def test_scan_prints_the_tree_and_the_biggest_folder(self):
        code, out, _ = run("scan", "--in", self.root)
        self.assertEqual(code, 0)
        self.assertIn("Total", out)
        self.assertIn("videos", out)
        self.assertIn("Biggest folders", out)

    def test_scan_json_carries_the_numbers_a_script_needs(self):
        code, out, _ = run("scan", "--in", self.root, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["bytes"], 4400)
        self.assertEqual(payload["files"], 2)
        self.assertEqual(payload["biggest"][0]["path"].endswith("videos"), True)

    def test_a_folder_that_could_not_be_read_exits_one(self):
        hidden = os.path.join(self.root, "closed")
        os.makedirs(hidden)
        with open(os.path.join(hidden, "secret.bin"), "wb") as handle:
            handle.write(b"s" * 900)
        os.chmod(hidden, 0o000)
        code, out, _ = run("scan", "--in", self.root)
        self.assertEqual(code, 1)
        self.assertIn("Skipped", out)
        self.assertIn("Permission denied", out)

    def test_a_size_filter_is_read_the_way_a_person_writes_it(self):
        code, out, _ = run("scan", "--in", self.root, "--min-size", "2k", "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([item["path"].split(os.sep)[-1] for item in payload["biggest"]], ["videos"])

    def test_a_size_that_makes_no_sense_is_refused(self):
        code, _, err = run("scan", "--in", self.root, "--min-size", "banana")
        self.assertEqual(code, 2)
        self.assertIn("is not a size", err)

    def test_why_prints_where_a_folder_size_comes_from(self):
        code, out, _ = run("why", "--in", self.root, "--path", os.path.join(self.root, "videos"))
        self.assertEqual(code, 0)
        self.assertIn("3.9 KB", out)

    def test_why_json_is_a_tree_of_numbers(self):
        code, out, _ = run("why", "--in", self.root, "--path", self.root, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["bytes"], 4400)
        self.assertEqual(len(payload["children"]), 2)

    def test_a_path_outside_the_walk_exits_two(self):
        code, _, err = run("why", "--in", self.root, "--path", "/etc")
        self.assertEqual(code, 2)
        self.assertIn("is not inside", err)

    def test_why_reports_what_it_could_not_read_and_exits_one(self):
        hidden = os.path.join(self.root, "closed")
        os.makedirs(hidden)
        with open(os.path.join(hidden, "secret.bin"), "wb") as handle:
            handle.write(b"s" * 900)
        os.chmod(hidden, 0o000)
        code, out, _ = run("why", "--in", self.root, "--path", self.root)
        self.assertEqual(code, 1)
        self.assertIn("Permission denied", out)

    def test_depth_zero_prints_only_the_root_of_the_tree(self):
        code, out, _ = run("scan", "--in", self.root, "--depth", "0")
        self.assertEqual(code, 0)
        tree_part = out.split("Biggest folders:")[0]
        self.assertNotIn("videos", tree_part)
        self.assertIn("Total", tree_part)

    def test_a_negative_depth_or_top_is_refused(self):
        for flag in ("--depth", "--top"):
            code, _, err = run("scan", "--in", self.root, flag, "-1")
            self.assertEqual(code, 2)
            self.assertIn("cannot be negative", err)

    def test_scan_json_gives_a_flat_list_of_folders(self):
        code, out, _ = run("scan", "--in", self.root, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(len(payload["nodes"]), 3)          # the root and its two folders
        self.assertTrue(all("depth" in row and "bytes" in row for row in payload["nodes"]))
        self.assertEqual(min(row["depth"] for row in payload["nodes"]), 0)

    def test_a_filter_that_hides_everything_says_so_rather_than_calling_the_folder_empty(self):
        code, out, _ = run("scan", "--in", self.root, "--min-size", "10M")
        self.assertEqual(code, 0)
        self.assertIn("No folder is bigger", out)

    def test_a_folder_that_does_not_exist_exits_two(self):
        code, _, err = run("scan", "--in", os.path.join(self.root, "nope"))
        self.assertEqual(code, 2)
        self.assertIn("is not a folder", err)

    def test_arabic_output_is_a_real_language(self):
        code, out, _ = run("scan", "--in", self.root, "--lang", "ar")
        self.assertEqual(code, 0)
        self.assertIn("المجموع", out)

    def test_help_names_every_command_and_the_exit_codes(self):
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        for word in ("scan", "why", "exit"):
            self.assertIn(word, out)

    def test_an_unknown_command_exits_two(self):
        code, _, err = run("delete-everything")
        self.assertEqual(code, 2)
        self.assertIn("unknown command", err)


if __name__ == "__main__":
    unittest.main()
