# القرص اتملى · Where the disk went

The phone says the storage is full and nothing says which folder ate it. Every app
claims a few megabytes, the settings screen shows one number for everything, and the
folder you suspect turns out to be empty. Finding out means adding up every file under
every folder, and that is the whole problem: a folder has no size of its own, it has
only the sum of what is under it, so the answer is at the bottom of the tree.

**The idea:** walking a folder tree is recursion on the children, and recursion needs
something to stop it. This keeps its own stack instead of the call stack, stops at a
depth limit, remembers every folder it has opened by inode so a link back to a parent
cannot loop forever, and names the folders it could not read instead of leaving them
out of the total in silence. That is the same shape any `du` or disk-usage screen uses,
and it is the difference between a tool you can run on a real disk and one that hangs
on the first symlink.

Live page: https://hamza44ahmed55.github.io/13-disk-space-report/

## What it does

```bash
python3 space.py scan --in ~/Downloads
```

```
Total: 543.2 KB   7 folders   6 files   deepest level: 3
/tmp/demo13  543.2 KB  ############
  videos/  439.5 KB  ##########..
  photos/  78.1 KB  ##..........
    2024/  78.1 KB  ##..........
  docs/  24.4 KB  #...........
    a/  24.4 KB  #...........
      b/  4.9 KB  #...........

Biggest folders:
1. /tmp/demo13/videos  439.5 KB  ##########.. 81%
2. /tmp/demo13/photos  78.1 KB  ##.......... 14%
3. /tmp/demo13/photos/2024  78.1 KB  ##.......... 14%
```

The bars are each folder's share of the whole, so the answer is visible before the
numbers are read. The total says what it is: the size the files report, not the blocks
reserved on disk. The two differ for a sparse file or a compressed one, and a report
that quietly picks one of them is a report that misleads about what deleting a folder
would give back. `--depth` says how many levels to print, `--top` how many big folders
to list, and `--min-size 20M` hides the small stuff:

```bash
python3 space.py scan --in ~/Downloads --top 5 --min-size 20M
python3 space.py why  --in ~/Downloads --path ~/Downloads/videos
```

`why` answers the follow-up question, which is the one people actually ask: how much of
this folder is files sitting directly in it, and how much is the folders underneath. It
reports what it could not read and exits `1` for the same reason `scan` does: a number
missing part of the tree is not a clean answer.

`--json` gives a flat list of folders with their depth, bytes and what stopped them,
rather than a nested tree: the walk was written without recursion, and the JSON should
not put it back.

## What stops the walk

This is the part that decides whether the tool survives a real disk.

- **A depth limit.** The walk keeps its own stack of folders to open instead of calling
  itself, so a tree 200 levels deep does not exhaust the interpreter stack. `--max-depth`
  is a hard stop, and a folder it refuses to enter is marked in the report rather than
  silently counted as empty.
- **A folder already opened.** Directories are remembered by `(device, inode)`, and the
  root is remembered before the walk starts. Links are not followed by default;
  `--follow-links` follows them, and this is exactly what stops the loop: a link back to
  a parent is entered once, recognised the second time, and refused with the reason.
  Two names for one folder therefore count its files once.
- **A folder that cannot be read.** A permission error is collected with its path and
  reason, the folder is left out of the total, and the command exits `1` so a script
  knows the number is incomplete. Nothing is dropped quietly.
- **A hard link.** Two names for one file are counted once, because the disk holds it
  once. `--all-filesystems` is the other side of the same care: by default the walk
  stops at another mounted filesystem instead of reporting somebody else's disk as
  yours. Those stops are listed as notes, not failures, so scanning a real disk does
  not exit `1` for every mount it meets.

Exit codes, so a script can tell the cases apart:

| code | meaning |
| ---- | ------- |
| 0 | everything under the folder was read, or the only stops were notes |
| 1 | done, but something could not be read and is missing from the total |
| 2 | the request was wrong: no such folder, a path outside the walk, a size that is not a size |

## The page

`docs/index.html` walks an invented phone storage in the browser, in Arabic right to
left by default with an English toggle. Tap a folder to open it: each row shows its
size and its share of the whole, and the three things that stop the walk are written
under the tree. It is a demonstration of the shape, not of your disk: a web page cannot
read your folders, and this one does not try.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # walk, totals, report, CLI
node tests/test_space_js.js                            # the browser copy on the same cases
```

The tests build their own trees, so they cover what actually breaks a walk: a folder
that is its files plus everything under it, an empty folder, a link back to a parent, a
link to a file with and without `--follow-links`, a hard link counted once, a folder
that cannot be read, a tree 200 levels deep, a depth limit that stops it, a link back to
the parent with links followed, two names for one folder, a mount point that is a note
rather than a failure, a path outside the walk, a path typed with a trailing slash, a
size typed as `20M`, `why` on a folder it could not read, `--depth 0`, a negative
`--depth` or `--top`, and a size filter that hides everything.

38 Python tests and 27 browser checks.

MIT licensed.

---

المشروع 13 من 100 · Project 13 of 100
