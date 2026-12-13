# Cloud AI preparation — 2026-12-14

Target: phone-based administrator authoring without a continuously running laptop, and zero visitor AI requests. No public deployment or live cloud request was made.

- Added `server/cloud_dialogue.py`, a transport-injected Cloudflare OpenAI-compatible request/response adapter. Candidate model `@cf/openai/gpt-oss-20b` (not a live quality test); 12,000-byte payload limit, 700 output tokens, one request, strict JSON/speaker validation and no tool execution. The adapter is disabled without a supplied transport; the application still uses the existing optional loopback provider. The adapter is **not** a live Cloudflare integration. The provider's terms, eligibility, model availability and free account/billing status must be checked before implementing a production transport. A responsible operator must manage approved services and secrets without exposing keys to the browser or committing them. Do not use an account or service contrary to its eligibility rules. The 20-attempt application limit is not a guarantee of zero charges; the actual provider must enforce the Free plan. Do not enable paid fallback.
- Added admin-only `/api/admin/dialogue-ai/import`: validates pasted scene JSON without any inference call, publication, history write or quota consumption. This is available even when the model is disabled. In Dialogue Studio, paste a `{"lines":[{"speaker":"beili","text":"연구 기록을 정리하자."}]}` object, review, bring into the existing editor, save draft, then publish separately. Existing manual editor remains. Keep authoring fictional, age-appropriate and non-immersive. Do not paste personal identifiers or secrets.
- Existing server binds loopback; this is not accessible from a phone outside the host. A production migration must preserve authorization, private drafts, media access checks, backup integrity and quotas. Workers/D1 are not a drop-in runtime for the Python HTTP/SQLite server; design and independently test the migration, including media storage, secure cookies, CSRF, rate limits, usage caps and no automatic billing, before deployment. No public reference artwork upload.

Verification: 597 baseline files verified on build; 8 protocol/local HTTP tests, 4 existing AI HTTP tests, 11 existing server HTTP tests, 12 Chromium UI assertions (including 2 mobile import checks) passed. UI uses the existing HTTP bridge and mock browser storage. Cloud responses were fixtures only. Native browser networking, actual model responses, production auth and deployment remain untested.

Official references checked 2026-12-14:
- https://developers.cloudflare.com/workers-ai/platform/pricing/
- https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/
- https://developers.cloudflare.com/workers-ai/models/gpt-oss-20b/
- https://www.cloudflare.com/terms/
- https://www.cloudflare.com/privacypolicy/
