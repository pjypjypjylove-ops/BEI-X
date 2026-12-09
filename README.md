# BEI-X

Laplace Mechanical Engineering Division — interactive personal homepage.

## Development baseline

Use [PROJECT_SPEC](docs/PROJECT_SPEC.md) and [ACCEPTANCE_TESTS](docs/ACCEPTANCE_TESTS.md) as the approved requirements. See [development status](docs/DEVELOPMENT_STATUS.md). Keep the V7 desk geometry, artwork, Room and existing interactions intact. Do not use the incomplete Work implementation as the baseline.

## One-time import

1. Upload the original `BEI-X_Work_Handoff.zip` to the repository root. SHA-256: `a18a9a6a971db2e38cb0c1f02a858ea3f377e6004e1da7d6b5c8fd9d86575d3e`.
2. If GitHub Actions is available within your free allowance, manually run **Import approved V7 handoff** on `main`. Alternatively, in a local clone run `python3 scripts/import_handoff.py`, then commit `prototype/` and `references/` and push normally.
3. The importer checks 597 original files against the approved inventory and imports 9 design references. It refuses to overwrite changed files. Confirm the resulting commit before starting implementation.

Once imported, open `prototype/index.html` locally (or serve the repository locally). This is the V7 prototype, not a production-ready site. Test PC/mobile and existing interactions before adding Profile and Gallery.

## Constraints

Private repository. No public deployment, paid upgrades, API secrets, or production authentication are configured. Do not commit personal credentials or unapproved private content. Visitor dialogue must use approved stored lines without AI requests.
