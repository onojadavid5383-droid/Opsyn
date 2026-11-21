# IF-4B.22 — Assigned collection instructions

Date: 14 November 2026. Status: **implemented and verified; [implementation note](IF-4B.22-implementation-note.md)**.
Authority: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).
Use the existing authenticated delivery service and workspace assignment rules.

The assigned capturer explicitly requests a manual collection brief from the
work detail page. Display the exact published form title/ID/version, named
reference and box values, and position accuracy requirement. Explain that these
values are entered in the matching downloaded form, with a separate upload and
Opsyn evidence review. This is not native import, automatic prefill or collector
provisioning. Never display server credentials or App User QR/token material.

One UI attempt retains its delivery retry key across uncertain responses.
Only the server-authorized capture action exposes the control; department or
role level alone is insufficient. Do not fetch automatically. A failed or denied
request hides previously displayed instructions, and a denied parent refresh or
changed account/assignment unmounts the panel. The delivery service rechecks
published XML, open form, collector grant and the pinned package/current target.

Acceptance before claiming completion:

1. Behavioral UI tests: explicit request, pending state, exact returned field
   names/values, same-key retry after uncertain result, refusal clears cached
   values, reviewer/paused/denied workspace has no control.
2. API/DB checks exercise the actual restricted role and JWT, one idempotent
   delivery audit, different actor denial, closed/moved package and provider
   change. Reuse IF-4B.21/native contracts without claiming they are rerun unless
   executed on the new source.
3. Real shared-host browser: collector obtains instructions and rechecks persisted
   audit identity through a same-key retry; current grant denial removes the
   instructions. Reload shows no cached brief and causes no automatic delivery.
   Separate reviewer cannot retrieve a brief. Verify
   original domain records unchanged and inspect desktop/narrow screenshots.
4. Preserve tested source snapshots, use a fresh disposable browser clone,
   keep credentials/raw traces private, and save lint/build/negative-restored
   and browser/DB proof in a mandatory implementation note.

No new schema, permission model or client-compatibility claim. Broader assignment
issuance administration, trusted policy lifecycle and collector provisioning
remain later work; physical-device/production gates remain open.
