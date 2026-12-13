# BEI-X

Laplace Mechanical Engineering Division — interactive personal homepage.

**Private development repository. Not production ready.** The approved V7 handoff is preserved in `prototype/`; `src/` contains the new local development layer. No paid services or public deployment have been configured.

## Run locally

```sh
python3 scripts/build_app.py
python3 -m http.server 4173 --bind 127.0.0.1 --directory dist
```

Open `http://127.0.0.1:4173`. The build verifies every approved V7 file before creating `dist/index.html`. Only generated dist should be served, and only locally. Do not expose this development build to the internet: editor mode is deliberately local, not authentication. Browser storage is not shared with other visitors/devices.

## Development documentation

- [Approved requirements](docs/PROJECT_SPEC.md)
- [Acceptance criteria](docs/ACCEPTANCE_TESTS.md)
- [Current development status and test commands](docs/DEVELOPMENT_STATUS.md)
- [Test scope](docs/DEVELOPMENT_TEST_SCOPE.md)
- [Actual browser results](docs/browser-results.json)
- [Approved asset inventory](docs/ASSET_INVENTORY.json)

Original import is complete. `scripts/import_handoff.py` and the manual import workflow remain as reference for verifying the approved archive, not as normal development steps. Preserve all original assets, private reference material and existing Room features. Never commit secrets or deploy without approval. Visitor AI requests must remain zero.

## Authenticated local server (new)

```sh
python3 scripts/server_build.py
python3 server/app.py --setup  # first run only; enter password in your own terminal
python3 server/app.py
```

The server binds to 127.0.0.1:4173 only. SQLite data and attachments live in `local-data/`. See [server implementation, backup/restore, actual test scope and limitations](docs/SERVER_STATUS.md). This is still **not a public deployment**. The old local preview remains available but is not the authenticated server build.
