# Opsyn Field Collection & As-Built Capture — Specification

Nov 24, 2026 · @David

## Purpose and scope

Field teams use one ODK form per construction package to confirm every proposed item street by street, record its real ID and location, and feed an approved as-built design and as-built BOQ back into Opsyn.

- **Where it lives:** OpSyn-V1.1-main (the running app). Opsyn-main holds only the form builder and has no ODK code.
- **Items covered:** FAT, FDT, closures, poles, handholes. Poles and handholes are optional and do not change cable paths in this phase.
- **Cables covered:** box-to-box cables only. Box-to-customer drops are not physical on the infrastructure page and are not rerouted.
- **Reuses:** the existing XForm compiler, ODK Central publishing, submission inbox, auto-design naming, topology, slack logic, BOQ and design export.

## Workflow

&#91;embedded content: field-to-as-built flow · capture, review, two approvals, revoke loop\]

A capture reaches the as-built only after department review and two approvals; a revoked approval sends the package back to review.

## Capture statuses and form behaviour

Every item ends in one of four statuses, and everything except **Not installed** goes into the as-built.

| Status | When | Form asks for | In as-built | Cables |
| --- | --- | --- | --- | --- |
| Installed | Installed within 7 m of the proposed point | Field ID, GPS | Yes, at the GPS point | No reroute unless the reviewer approves one |
| Adjusted | Installed more than 7 m from the proposed point | Field ID, GPS | Yes, at the GPS point | Rerouted to the new point |
| Added | No proposed item at that spot | Type, field ID, GPS, the box it connects to | Yes | New box-to-box cable to the linked box, under the cascade rules |
| Not installed | Proposed but not built | Nothing more, form moves on | No | Flagged for the reviewer and left out |

Form flow:

1. Pick the street. The list shows every proposed item on it, including borrowed items.
2. Pick the item. Already-captured items stay in the list, marked captured.
3. Answer "Installed?". No → Not installed, done. Yes → enter field ID and capture GPS.
4. For a recapture, give a reason.
5. For an item not in the list, use "Add new item" on that street.

Installed vs Adjusted is worked out by Opsyn from the distance to the proposed point, not chosen by the collector. The splitter ratio of an added box is set by its position in the chain, not entered on the form.

## Getting the street → item list into ODK

The form creator picks the list source when building the form. Both are built from the released design.

|  | CSV attachment | ODK Central Entities |
| --- | --- | --- |
| How it works | Opsyn writes street, code, type, status to a CSV attached to the form. `select_one_from_file` with `choice_filter` on street | Opsyn pushes items into a Central dataset. The form selects from it, filtered by street |
| Design change | Republish the form, collectors update it | Update the dataset, no republish |
| "Captured" seen by teammates | No | Yes, after the phone syncs |
| Works offline | Yes | Yes |
| Requirement | Compiler support for file-based choices + media upload to Central | A self-hosted Central and Collect version that supports Entities updated from forms |

When CSV is picked, the form builder warns that teams will not see each other's captures. The self-hosted Central in use supports Entities.

## Topology, cascade and box-to-box cables

As-built logic reads the topology already in Opsyn and flags anything outside it. The current topology is one sequential cascading, wings (A to D), each wing a fixed chain.

| Position | Box | Feeds |
| --- | --- | --- |
| 0 | 1:2 (FDT) | Position 1 |
| 1–3 | 1:9 | The next 1:9, or the 1:8 |
| 4 | 1:8 | Nothing; it closes the wing and is always farthest from the 1:2 |

Rules:

1. Feed runs 1:2 → 1:9 → 1:8 only. The reverse is never allowed.
2. A wing holds at most three 1:9s and one 1:8. A capture that exceeds it is flagged for the reviewer.
3. Every box-to-box cable ends at exactly two boxes. A box is never dropped onto a cable mid-span.
4. An added box takes its place in the chain from its location along the route. Its ratio comes from that position.
5. Inserting a box between two boxes retires the cable between them and creates two new cables, named by the existing auto-design naming logic.
6. Each box keeps two identifiers: the **field ID** (physical label, never changes) and the **design code** (from position, regenerated when the chain changes).

**Extending a wing (worked case).** A wing has 1:9s at positions 1 and 2 and the 1:8 at 4, so position 3 is free. In the field, engineers move the 1:8 out to the new farthest point and install the new 1:9 in the gap. Opsyn records the 1:8 as Adjusted and the new box as Added at position 3 (1:9). It retires the 2 → 1:8 cable and creates 2 → new 1:9 and new 1:9 → 1:8. No splitter swap is needed because the ratios are already correct in the field.

## Streets and borrowed items

An item belongs to the street it physically sits on. When its FDT or wing belongs to another street, it is tagged **borrowed** and references its source street.

- Street names and groupings come straight from the design. The planned geocoding logic fills streets with no OSM name.
- Applies to proposed items and to captures. An added or relocated box that lands on another street is borrowed into that street.
- **ODK form:** a borrowed item appears under the street it sits on, labelled with its source street.
- **BOQ:** a borrowed item is counted on the street where it sits.

## Review, adjustment, approval and revocation

A department is assigned to review captured data. Everyone in it can review; only its manager or team lead, given the right, approves the as-built design and then the as-built BOQ.

**Review of a submission**

- Status, field ID, position and linked box from one submission are accepted or rejected together. No partial acceptance.
- The reviewer sees flags: cables at Not installed boxes, captures outside the topology, conflicting captures, late arrivals after reassignment.
- Within 7 m, the reviewer may approve a reroute; otherwise cables stay as designed.

**Point adjustment**

- Any captured item can be moved on the map, by the reviewer only, before approval.
- The original GPS point is kept. The moved point is stored beside it with who, when and a reason.
- Status is recalculated after a move (within 7 m → Installed, beyond → Adjusted), and reroute uses the moved point.

**Approval**

1. Approver approves the as-built design. Opsyn generates the as-built geometry and reroutes cables.
2. Approver approves the as-built BOQ.
3. After approval, points are locked in Opsyn.

**Revocation**

- The approver can revoke an approval, with a reason.
- Revoking the design approval also revokes the BOQ approval.
- The revoked version is kept as history. Users with the right can then adjust and resubmit for approval.

## Assignment, duplicates and reassignment

Work is assigned by package to teams set up in Opsyn, and each assigned package becomes its own ODK form on the collector's phone.

**Assignment**

- A collector sees only the packages they are assigned to, and can hold several across projects.
- A submission is accepted only if the selected item belongs to a package assigned to that collector.
- Jobs can be reassigned to anyone at any time.
- Team leads see progress across every project under them (for example, items captured per street).

**Duplicates and recapture**

| Case | Rule |
| --- | --- |
| Recapture by the same team (as set up in Opsyn, not ODK app users) | Latest approved capture wins; older ones kept in history |
| Conflicting captures from different collectors | Reviewer compares them on the map and picks one |
| Any recapture | A reason is required |

**Reassignment mid-job**

- ODK access stays open for a **48-hour grace period** after reassignment.
- Opsyn compares each submission's capture time with the reassignment time. Captures made before it are accepted.
- Because phone clocks can be changed, every submission arriving after reassignment goes to the reviewer marked "submitted after reassignment".
- The collector is told their rights were removed through Opsyn (SMS, email or in-app), since ODK Collect cannot show a custom message. After 48 hours, access is removed and further submissions are refused.

## As-built output and BOQ

On design approval Opsyn generates the as-built automatically, shown side by side with the proposed design, and the as-built BOQ follows for its own approval.

- **Geometry:** installed, adjusted and added items at their captured (or reviewer-moved) points. The approved design revision is never edited; the as-built is stored separately.
- **Cable lengths:** rerouted box-to-box cables take new lengths from the road route. Slack is checked against the existing slack logic.
- **BOQ columns:** proposed, as-built and difference.
- **Difference column shows:** items proposed but not built (Not installed), and items built but not proposed (Added).
- **Per street:** borrowed items counted on the street where they sit.
- **Export:** existing BOQ and design export, unchanged.

## Roles and permissions

Review sits with the planning, design and GIS department; approval sits with named individuals given that right. Packages are assigned and reassigned only by named staff in the department in charge of data. The existing admin role in Opsyn stays as it is.

| Action | Collector | Field team lead | Reviewer (planning, design, GIS dept) | Approver (manager / senior team lead) |
| --- | --- | --- | --- | --- |
| See assigned packages in ODK | ✓ | ✓ | √ | √ |
| Capture / recapture (with reason) | ✓ | ✓ |  |  |
| Adjust a captured point |  |  | ✓ |  |
| Accept or reject a submission |  |  | ✓ | √ |
| Pick between conflicting captures |  |  | ✓ | √ |
| Approve a reroute within 7 m |  |  | ✓ | √ |
| Approve as-built design |  |  |  | ✓ |
| Approve as-built BOQ |  |  |  | ✓ |
| Revoke an approval (with reason) |  |  |  | ✓ |
| Adjust and resubmit after revocation |  |  | ✓ |  |
| Assign or reassign packages (data department staff only) |  | – |  | – |
| Progress view across projects |  | ✓ | ✓ | ✓ |

## Build gaps and order

About 70% of the pipeline exists in OpSyn-V1.1; the work below, in build order, closes the rest. References were re-checked against the code on Nov 25, 2026 (commit `2dc5a14`). The phased plan is in `docs/plans/Field_Collection_AsBuilt_Implementation_Plan.md`.

| # | Work | Exists today | Gap |
| --- | --- | --- | --- |
| 0 | Data model and permissions | `net_assets.asset_code` / `proposed_code`; `teams` (department, lead); approval feature keys | `field_id` column (design code stays in `asset_code`, no overwrite); capture status; point-adjustment history; package assignments; review, approve, revoke and assign permissions |
| 1 | Street attribution and borrowed tagging | Engine-made items carry `attributes.road_name` (`"UNASSIGNED"` when unnamed); no geocoding code | Street on every item, including hand-drawn ones (snap to nearest named road until geocoding lands); source street and borrowed tag; re-derive when a box is added or moved |
| 2 | Capture form and street → item list, CSV and Entities | `field_collection/compiler.py`: static choices only; rejects conditional logic, defaults, hidden and read-only fields. No Entities code in `central.py` | `relevant`, `calculate`, hidden fields, `select_one_from_file` + `choice_filter`; CSV attachment upload; Entities dataset sync and form `entities` block; locked "As-built capture" template with the list source as the creator's choice |
| 3 | Package-level assignment | `register_position_work_item` takes one `target_id` and one collector; issuance limited to the project owner or an admin | Work item per package, assigned to teams by data-department staff; Central form access per assignment; refuse items outside the collector's packages |
| 4 | One submission, one review package, status calculation | Separate `DEVICE_ID` and `ASSET_POSITION` kinds; `forward_position` requires the code field to equal the design code; 2 m tolerance (`tenants.settings.field_tolerances`), beyond it a variation is required | One bundle of status, field ID, point and linked box, accepted or rejected as one; item picked by design code, field ID in its own field; 7 m threshold, Installed / Adjusted / Added / Not installed; intake flags. Acceptance stages the capture in `asbuilt_geom` only: today `accept()` also writes `geom` |
| 5 | Review workspace and point adjustment | Submission list, `ReviewDrawer.tsx` on the map | Flags, conflict comparison on the map, reviewer move with original point kept and status recalculated, reroute approval within 7 m |
| 6 | Cascade placement and cable rebuild | `cascade_rules.check_feed()` / `restamp_fdt()`, `MAX_FAT_PER_WING = 4`, auto-design naming (`device_codes.next_code`) | Place added box by position, retire and create named cables, flag over-limit wings and reverse feeds, regenerate design codes while field IDs stay fixed |
| 7 | Two-step approval, reroute and revocation | `accept_asbuilt()` freezes revision B and raises the as-built BOQ (`submit_asbuilt_boq`, BOQ approval steps); requires every item `VERIFIED`. `recalc.reroute()` is called only from the design editor. Approval has `withdraw()` and `reopen()`, no revoke | Not installed items excluded from the all-verified blocker; on design approval apply staged points and chain changes, then call `reroute()`; then BOQ approval; lock after approval; revoke with reason, design revoke also revokes BOQ, revoked version kept |
| 8 | As-built BOQ | `compute_boq(installed=True)`, per-street BOQ, slack logic, export | Proposed / as-built / difference columns; borrowed items counted on the street where they sit |
| 9 | Reassignment grace period | Collector check in `issuance.py`; Central form access grant and revoke; in-app notifications (`approval._notify`), no SMS | 48 h window, capture-time check, late-arrival flag, scheduled access removal, in-app and email notice (SMS once a provider is chosen) |
| 10 | Team lead progress view | Progress roll-ups per package in `deployment/service.py` | Captured vs proposed per street, package and project |

Decisions (Nov 25, 2026; plan section 2):

- **Adjusted items:** the as-built design approval covers them. No VARIATION is raised for a position beyond 7 m; variations stay for substitutions and connection changes.
- **Reviewer and approver:** one person may hold both rights on the same package. Capturer and reviewer stay separate, as today.
- **Field ID:** the Nov 21 rule (chunk C.9) holds. When a capture is accepted the field ID replaces `asset_code`, and `proposed_code` keeps the design code. A chain change regenerates the design code in `proposed_code`. No separate `field_id` column.
- **Acceptance:** accepting a capture stages it in `asbuilt_geom`; `geom` changes only on design approval.
- **Form:** a locked "As-built capture" template; the list source (CSV or Entities) is the creator's one choice.
- **Collector notice:** in-app and email; SMS once a provider is chosen.
- **Entities:** the Central and Collect versions in use are checked by a readiness check before an Entities form is published.

## Open items

- [x] Can one person be both reviewer and approver on the same package, or should separation of duties be enforced?
- [x] Self-hosted ODK Central and Collect versions: do they support Entities updated from forms?
- [x] Same-team rule for duplicates: confirm it uses Opsyn team membership, not ODK app users.
