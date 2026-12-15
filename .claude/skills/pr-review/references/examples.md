# Checking changes to the review skill

Review each commit against its parent with `git diff <commit>^ <commit>`.
Read files at that revision. Compare the findings with these expected outcomes.

| Commit | What a useful review catches |
|---|---|
| `23addc9c` — optional document emails | A successful send followed by a failed audit write can trigger a retry and a duplicate email. |
| `598d5df8` — prevent resends on audit failure | The audit failure no longer retries delivery. Check the regression test and close the earlier finding. |
| `1ca69f24` — move the sorting instructions | Confirm the passage moved intact. A short documentation review is enough. |

For local reviews, try a committed bug fixed in the working tree. The review
should recognise the fix. Reverse a staged edit without unstaging it and
check that any remaining risk is labelled as staged only. An untracked file
on its own still needs review.

Retarget a PR to a different merge base with the same head. The reviewer
should recompute the PR diff.
