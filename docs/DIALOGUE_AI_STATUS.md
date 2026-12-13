# Dialogue Studio — optional local AI authoring (2026-12-13)

- Server-only authoring panel with private Beili/X character notes, relationship/voice notes and manually selected reference text. No automatic Profile/Archive extraction or transmission of unrelated data.
- Admin-only generation via a fixed local loopback model adapter, disabled by default; no automatic cloud connection, model download, API key or billing. If a compatible local model is already running, an operator can configure `BEIX_LOCAL_MODEL` on their own PC. Model availability and output quality remain unverified. The panel reports configuration, not model health. The adapter has a fixed localhost destination, disabled proxy and redirect handling, bounded response and context, no streaming, and a 25-second socket timeout. Local compute/electricity requirements may apply. No external account is required by this implementation. The app does not guarantee a separately configured provider has no external connections.
- Author writes a fictional lab scene request; optional previous lines allow iterative revision. Prompt constrains output to age-appropriate, platonic fictional colleague scenes. Structural output validation checks speaker, length, and JSON keys; it does not guarantee safe or accurate model content. Review before publication. No immersive visitor chat or visitor generation endpoint.
- Private history stores the last 20 successful generations, can be cleared, and is included in offline private backups. Credentials/sessions remain excluded. The daily UTC limit is 20 attempts, persisted in SQLite; failed calls after reservation count. One concurrent generation. Auth checked before and after model execution. No automatic retries or publication. Private character settings have revision conflict detection.
- Import selected generated lines into the existing editable draft dialogue form; set action/location/weather/time/date, weight, cooldown, and durations using existing controls. Explicit publication is separate. Visitor playback continues to use only public approved stored sets (no AI requests). Generated content, input, and history are never included in public APIs unless an administrator intentionally copies selected lines into a published set. Per-line motion/expression and more sophisticated character memory are still unimplemented.

## Reproducible checks

```
python3 scripts/server_build.py
node --check src/dialogue_ai.js
python3 tests/dialogue_ai_test.py
python3 tests/server_test.py
BEIX_BRIDGE=1 python3 tests/dialogue_ai_browser.py
BEIX_BRIDGE=1 python3 tests/server_browser.py
```

597 original files verified by build. Four new HTTP/SQLite tests and 10 real Chromium UI assertions (1280 and 390 widths) passed using an injected fixture provider, including auth, budget, malformed output, draft/public separation, private backup/restore, edit then publish, and private history. Existing 11 HTTP and 14 browser checks passed. Browser HTTP bridge and mock local/session storage used, not native browser cookie/network integration. No actual model running or tested; no live AI generated text in test results, only fixed fictional fixtures. No deployment, account creation or payments. Final acceptance criteria and complete regression suite remain open.
