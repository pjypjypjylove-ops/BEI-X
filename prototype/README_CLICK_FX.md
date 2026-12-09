# BEI-X Desk V5 — click effects
Open index.html in a modern browser. Original V4 assets are retained byte-for-byte.
- 29 props: 156 PNG overlays; per-frame durations in click_fx_manifest.json.
- Inert dolls: existing Room actions only; no doll animation.
- The overlays never move the base sprite or extend beyond its original alpha. They are removed after playback, on editor/reference changes, and on disabling effects.
- No network needed for click effects. Existing audio/weather code unchanged; live services not verified.
- Browser test report: click_fx_tests.json. Older browser_tests.json describes V4, not V5.
- Blind cord is a visual-only click effect; blind opening/closing is not implemented.
- Some props use highlights or shading instead of articulated physical movements because the original source has occluded parts. The lamp original baked lighting and other V4 limitations remain.
