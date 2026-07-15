# Contributing

Contributions are welcome, especially browser adapters and portability fixes.

## Development setup

The client uses only the Python standard library. The receiver has a small set
of dependencies:

```bash
python3 -m venv .venv
.venv/bin/pip install -r server/requirements.txt
.venv/bin/python -m unittest -v \
  client/test_exporter.py \
  server/test_history_mcp.py \
  server/test_server_mcp.py
```

Before submitting a change, also run:

```bash
.venv/bin/python -m py_compile client/*.py server/*.py
bash -n client/install.sh
plutil -lint client/com.claude.browser-history-exporter.plist
```

`plutil` is macOS-specific. Contributors on other systems may omit that check.

For a new browser adapter, follow [Adding a browser](docs/adding-a-browser.md).
Never include a real browser database or browsing record in a fixture.
