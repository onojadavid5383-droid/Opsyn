# XForm mapping v1

Input is `PublishedForm`, populated from an immutable published schema version, plus a policy-reviewed `ExportContext`. UUIDs and a positive published version are required. No database loading, authorization, route, provider publication or inventory update is implemented by this module.

| Opsyn field | XForm control | Bind type |
|---|---|---|
| string, text | input | string |
| integer | input | int |
| float | input | decimal |
| date, datetime, time | input | date, dateTime, time |
| coordinates | input | geopoint |
| enum, radio | select1 | select1 |
| multiselect | select | select |
| image, file | upload | binary (`image/*`, `*/*`) |

Supported semantics: stable keys, labels, help text, required boolean, choice value/label pairs, deterministic display order and per-instance ID preload. Coordinates follow ODK geopoint ordering (latitude longitude altitude accuracy), not GeoJSON longitude/latitude; conversion belongs to the future validated ingestion adapter. No captured coordinate values are converted by compilation.

All other types, nonempty validation rules/conditional logic, defaults (including false/zero), uniqueness, hidden/readonly/deleted fields and unresolved role/department/stage policies fail with diagnostics. This includes address, boolean, email, phone, URL, currency, rating, signature, lookup, computed, section headers and repeats. Values containing XML-invalid characters, duplicate/reserved names and malformed options are rejected. Choice values are nonempty tokens without whitespace and must be unique.

Known producer provenance and visual hints (width, placeholder, section group) are not rendered or used to authorize access. Only label/help text and supported field semantics are compiled. Unknown metadata fails closed. The caller must resolve policy before invoking compilation; a string policy reference is traceability, not proof of authorization. The exact immutable field allowlist must match the reviewed snapshot: compilation never silently removes forbidden fields. No public export endpoint is registered.

Form ID is stable per tenant/schema: `opsyn_` plus lowercase unpadded Base32 of the full SHA-256 of canonical `tenant_uuid:schema_uuid` (58 characters, within Central's 64-character limit). Form version is the published version number. Mapping version and source snapshot fingerprint accompany the publication artifact. A future publisher must prevent differing artifacts from replacing an already-published provider form/version; a mapping change requires an explicit publication/version policy.

References: [ODK XForms specification](https://getodk.github.io/xforms-spec/), [ODK Validate](https://github.com/getodk/validate). External validation checks parser compatibility, not field-device/server compatibility or enforcement of Opsyn domain rules.
