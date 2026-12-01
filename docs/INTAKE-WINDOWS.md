# Exact-byte review hashes and Windows checkouts

Baseline: dfb6821588a7d76eb4c67e4dead992c666fe648a on intake-test-data.

## Original execution and reproduction

The original 175-test run used a plain, GitHub-blob-verified Linux source snapshot, not a Git working-tree checkout. The exports had LF bytes matching D5; Git did not perform checkout conversion. The command was `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s cell_signaling -v`. The runtime checked during this investigation is Linux x86_64, Python 3.12.16, Git 2.56.1. `git config --show-origin --get core.autocrlf` prints nothing (unset); the original plain snapshot has no local Git config. The Python version was not separately logged in the original run, so the current version is a verified investigation fact, not a recovered historical log.

A disposable copy of the baseline had all four exports converted from LF to CRLF without modifying D5 or source code. This reproduced exactly 175 tests with four failures and nine demo mismatches, all not_established. No repository export was changed for reproduction. This confirms CRLF conversion is sufficient to explain the supplied Windows symptoms; it does not inspect the actual Windows machine's Git config.

- `test_all_fourteen_match_frozen_answer_key`: all four D5 hashes mismatched, review was withdrawn, and nine expected supported/gap/needs_review labels became not_established.
- `test_name_and_email_alone_never_link`: the first assertion failed because the unreviewed inventory caused an early continue before identity classification. This is not evidence that a name/email was linked. Restoring only the temporary inventory to LF made this test pass (1 test, 0.009s, OK), while other exports stayed CRLF. The failure preceded the test's later email-only mutation.
- `test_removing_sofia_confirmation_reduces_certainty`: the initial supported baseline assertion failed before D3 was removed, because review had already been withdrawn.
- `test_review_does_not_resolve_conflict_or_unknown_identity`: its initial all(file_review.values()) assertion failed; the conflict-specific assertions were not reached.

Full reproduction and corrected-suite transcripts are in `docs/validation/`.

## Correction

`.gitattributes` contains `/examples/intake_v1/exports/** -text`. Git must preserve exact export bytes in its index and checkout even with core.autocrlf=true. No normalization is added to hashing, and D5 hashes are unchanged.

The intake API retains its audit and provisional evaluator output but sets `processing_status=review_hash_mismatch` and `assessment_usable=false` when a supplied file differs from its D5 hash. `hash_mismatches` names each file, the expected and actual SHA-256, and a message identifying line-ending conversion as one possible cause. Consumers must honor assessment_usable; provisional per-asset rows are not usable conclusions when false. The CLI prints those messages to stderr and exits 2 before any coverage comparison table. With --json it also prints the marked audit result. It never suggests rewriting D5 to bypass review.

No existing tests, expected labels, decisions, exports or evaluator files were modified. Three new tests cover CRLF diagnostics, CLI blocking and real Git attributes/index/checkout behavior.

## Safe PowerShell verification checkout

The following creates a separate local verification copy. It does not reset, overwrite, delete or clean your existing work. If the destination exists, Git refuses rather than overwriting it. The Git operations were exercised in disposable Linux repositories with core.autocrlf=true and a deliberately edited original export: the original bytes survived and the new worktree passed all 178 tests. Windows PowerShell is not installed in this environment, so native PowerShell execution has not been tested; no claim of a Windows runtime test is made.

Run from PowerShell, stopping if any command fails:

```powershell
Set-Location C:\Users\wde10\PycharmProjects\cell-signaling-grc
git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed; stop here.' }
git worktree add --detach ..\cell-signaling-grc-intake-verified origin/intake-test-data
if ($LASTEXITCODE -ne 0) { throw 'Verification folder was not created; stop here.' }
Set-Location ..\cell-signaling-grc-intake-verified
git rev-parse HEAD
git check-attr text -- examples/intake_v1/exports/asset_inventory.csv examples/intake_v1/exports/ownership_register.csv examples/intake_v1/exports/org_directory.csv examples/intake_v1/exports/source_note.txt
python -m unittest discover -s cell_signaling -v
python -m cell_signaling.intake_demo
```

Expect `text: unset` for all four files, 178 tests with OK, and 14 matching assets. This is a detached verification worktree, not a new branch for development. The original folder and any unsaved/local modifications are left intact. Open this separate folder in PyCharm to verify the fix. Do not replace or delete the original folder to follow these steps.
