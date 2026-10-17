# Contributing to push-to-kindle

## Set up development tools

Use Python 3.10 or newer. Run these commands from the repository root:

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements-dev.txt
.venv/bin/pre-commit install
```

Tests and local HTML previews need no credentials. For live operations, use `.env.example` as the configuration template. Keep `.env` private.

## Make a change

Work on `main` and keep each change bounded. Use [the feature map](docs/feature-map.md) to find the owning module and its tests.

Run the closest test module during development, for example:

```bash
.venv/bin/python3 -m unittest test_kindle_delivery -v
```

Before committing, run:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python3 -m unittest discover -v
```

The full suite includes a real CLI smoke check using local HTML and temporary output directories. It uses fake SMTP and IMAP services for delivery tests. No live credentials, network access, or Kindle device are needed.

CI runs these lint, format, and test checks on Python 3.10 and 3.12. There is no configured static type checker. Keep new signatures annotated and do not describe compilation or lint as typechecking.

Commit with a Conventional Commit message:

```bash
git commit -m "fix: preserve separate Kindle previews"
```

## Verify a local preview manually

Create a local HTML file containing `<p>Preview check</p>`, then run:

```bash
.venv/bin/python3 send_to_kindle.py --html-file /path/to/input.html \
  --title "Preview check" --dry-run --output-dir /tmp/kindle-review
```

Open the printed path. Each run creates a unique child directory. Existing previews remain intact. Avoid remote assets in the fixture when checking offline behavior.

URL previews fetch websites. Gmail previews log into IMAP and read mail, while preserving labels and processed-message state. Live sends and account checks are separate, explicitly authorized validation steps. SMTP acceptance does not establish Kindle receipt.

## Report issues

Include the command, expected behavior, actual error, Python version, and operating system. Remove credentials and private email content before sharing logs.

## License

Contributions use the [MIT License](LICENSE).
