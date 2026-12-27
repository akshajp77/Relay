# Relay project workflow

Treat this checkout as the source of truth. Preserve user edits and inspect status and diffs before staging explicit paths. Keep the existing Docker lab and reports private. Never run an outage drill as part of tests or routine maintenance.

For a new feature, branch from current main with a descriptive feature/ name. For a fix use fix/. Keep changes focused, add tests and update CHANGELOG.md. Run python3 -m unittest discover -v before committing and leave the pre-commit checks enabled. Record tested checkpoints locally, report the branch and short commit hash and flag uncommitted changes. Do not rewrite shared history. Get explicit authorization before publishing, pushing or changing remote visibility.
