# Desk interactions update (2026-12-13)

The 597 inventory files remain unchanged. The new JS/CSS layer is injected by `scripts/build_app.py` and is inherited by `scripts/server_build.py`.

- 81 individually traced key regions, independent pressed states, and synthesized mechanical audio; physical typing also plays audio, excluding password fields. Left, right and wheel mouse targets have separate sounds; scrolling the wheel triggers a tick.
- Click the blind cord to cycle open / half / closed. Slats are sampled from the original wall layer. Window frame and cord remain fixed.
- Both butterflies flap in place on click and at intervals; the inner orrery rotates, with its outer ring and stand fixed. Original pixel art remains the reference frame. Moving frames are derived approximations, not new artist-authored sprites.
- Desktop stage fits the viewport with its original aspect ratio, no external header/footer. Portrait layouts retain letterboxing rather than cropping; CRT expansion covers the viewport. Fullscreen API availability depends on the browser. The original CRT can be expanded from the lower-right controls.
- Removed white mouse/touch hover/filter effects, while retaining a muted keyboard focus indicator and text selection inside app content.
- Settings: sound on/off, volume, ornament motion on/off, blind position. Local preference storage, reduced-motion support. Sound is synthesized in the browser, not sampled from real switches.

## Local verification

```sh
python3 scripts/build_app.py
BEIX_MOCK_STORAGE=1 python3 tests/desk_interactions.py
python3 scripts/server_build.py
BEIX_BRIDGE=1 python3 tests/server_browser.py
```

52/52 desk assertions across Chromium 1280×720 and 390×844; 14/14 existing server browser regression assertions passed. Build verified all 597 original inventory files. See `desk-interactions-results.json` and `desk-server-regression.json`. The desk tests use a real Chromium renderer and synthetic input with mocked browser storage; the server tests use the existing local HTTP bridge. Audio checks verify Web Audio source starts rather than subjective hardware playback. Actual mobile hardware, Safari, production deployment, and all prior acceptance criteria have not been re-verified by this run.
