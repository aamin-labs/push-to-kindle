# AGENTS

## Start here

- For feature ownership, entry points, tests, and integration gaps, read [docs/feature-map.md](docs/feature-map.md) before changing code. Keep that file as the ownership inventory.
- Use the repository virtual environment. Install with `./setup.sh`; verify with `.venv/bin/python3 -m unittest discover -v`. Tests need no credentials or live services.
- Run the closest test module after each change, then the full suite once before committing. [CONTRIBUTING.md](CONTRIBUTING.md) covers lint setup and the offline CLI smoke check.
- Work on `main`. Use Conventional Commits. Keep shell wrappers thin and business logic in the owning Python modules.
- Use unit tests or local HTML previews for routine verification. Live SMTP sends, Gmail access, and installed automation checks need task authorization. URL dry-runs fetch websites; Gmail dry-runs log in and read mail. Dry-run prevents delivery and Gmail label/state updates, not network access.
- Article and Gmail previews accept `--output-dir` with `--dry-run` and create isolated run directories. Use the reported path. Local-file dry-run validates the source file and does not create a preview.
- Treat SMTP success as submission only. Kindle receipt requires a separate live check. Keep credentials out of logs and patches.

## Push to Kindle iPhone Shortcut lessons

- Keep Shortcuts dumb: collect URL, then call the Mac mini wrapper. Real logic belongs in repo scripts.
- For iOS **Run Script over SSH**, pass the URL as a quoted argument; do not rely on stdin/`read`, which can hang.
- Quote URL variables, especially `x.com/...?...` URLs. `zsh` may glob unquoted query strings and fail with `no matches found`.
- Prefer SSH key auth from Shortcuts over password auth. Add the full public key line to `~/.ssh/authorized_keys` on the Mac mini.
- Non-interactive SSH has a thin PATH. Wrapper scripts that need Homebrew tools should set:
  ```bash
  export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
  ```
- X/Twitter URLs route through defuddle → EPUB and require `pandoc` on the Mac mini.
- Debug iPhone runs from Mac mini with:
  ```bash
  tail -120 ~/logs/iphone-push-to-kindle.log
  ps aux | grep -E "send_to_kindle|iphone_push" | grep -v grep
  ```
- A Shortcut result of `0` means command exit code success, not proof that Gmail sent mail. Check logs/Gmail after.
