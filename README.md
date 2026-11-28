# git-large-blob-audit

Find large file contents stored in the history reachable from local Git refs. It reports the blob ID, size, and one path hint; it does not print file contents or change objects, refs, the index, or the working tree. No network access is performed.

```powershell
py .\git_large_blob_audit.py C:\work\project
py .\git_large_blob_audit.py C:\work\project --threshold 1048576 --limit 30 --format json
```

The default threshold is 10 MiB and is inclusive. Files removed from the current checkout can still appear if their blob remains reachable from a ref. Identical content is counted once by object ID. Paths are hints from Git's object walk, since one blob can be referenced by multiple paths. Only refs reachable through local `--all` are inspected; unreachable objects are excluded.

The scanner reads `git rev-list --objects -z --all` to safely parse path hints and sends unique object IDs to `git cat-file --batch-check` for type and size. See the official [git-rev-list documentation](https://git-scm.com/docs/git-rev-list) and [git-cat-file documentation](https://git-scm.com/docs/git-cat-file). Requires Git and Python 3.10 or newer.

Test with:

```powershell
py -m unittest discover -s tests -v
```

MIT License. See [LICENSE](LICENSE).
