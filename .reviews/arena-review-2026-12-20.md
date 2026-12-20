# Arena second opinion, project 13

- endpoint: https://api.arena.ai/v1/chat/completions
- model requested: arena-auto (router answered as arena-router)
- probe: HTTP 200, cost 0.000243 USD
- review: HTTP 200, prompt 13768 tokens, completion 1035, cost 0.044768 USD, finish stop
- the key was written with vault.write-file, read inside the command, and deleted after.

### 1. What’s still wrong, most serious first

1. `diskreport/tree.py`, `README` — `st_size` measures apparent size, not disk space used or reclaimable; a sparse file can top the report while using almost no space.
2. `diskreport/cli.py`, `diskreport/report.py` — `why` hides read failures and returns 0; depth truncation can also go unreported, especially at the root or in JSON.
3. `docs/space.js` — The walker rejects edges but totals and ranks the original graph: shared folders can count twice, `biggest()` can loop on a cycle, and rescanning at a lower depth can reuse old totals.
4. `diskreport/tree.py` — `find()` rejects descendants of `/` because it checks for a `//` prefix; the filesystem boundary check also misses file targets on another device.
5. `diskreport/cli.py` — `--json` puts recursion back into a stack-safe scan: both `node_payload()` and JSON encoding can fail on a sufficiently deep tree.
6. `diskreport/tree.py`, `README` — A followed file symlink can double-count its target, while a directory alias is treated as a read failure even when nothing is missing.
7. `diskreport/cli.py`, `diskreport/report.py` — `--depth 0` prints children, negative `--top` slices the list, and no matches after filtering is reported as “This folder is empty.”
8. `tests/test_tree.py`, `tests/test_cli.py`, `tests/test_space_js.js` — Permission tests depend on the runner not being privileged; the JS cycle test checks `walk()` but never calls `biggest()`.

### 2. Smallest fixes for the top three

1. Call the metric **apparent file size** in the output and README. Don’t imply the number is space a deletion would recover.
2. Make `why` surface the walk’s diagnostics in text and JSON and return 1 on read failures, like `scan`. Report depth stops separately, including at the root, and define exit 0 as “no read failures within the requested scope.” The direct-files-versus-subfolders split is already a useful feature once users can tell whether the numbers are partial.
3. Build a fresh result tree containing only accepted child edges. Mark directories seen when scheduling them, then use that result tree for totals, ranking, and rendering. Test a shared folder, a cycle passed to `biggest()`, and a deep scan followed by a shallow one.

### 3. Broken interface behavior

- `docs/app.js` — Enter or Space toggles a folder, but `draw()` destroys the focused row. Restore focus to the replacement row so keyboard users can keep navigating.
- `docs/app.js` — It never renders `result.errors` or stop reasons, and it expands raw children even if the walk skipped them. A skipped folder can show `NaN GB`; a zero-total tree can show `NaN%`. The sample doesn’t exercise those cases. The browser copy also says it uses inodes, but it uses object identity.
- `docs/index.html` — Not supplied, so the required element IDs and script loading order can’t be verified.
