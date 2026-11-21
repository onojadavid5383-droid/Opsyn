# Physical field-client pilot — provisional baseline

Decision: user, 14 November 2026 (Africa/Lagos). Device is **not yet confirmed**.
This is a separate Android compatibility milestone. It does not block server/API,
compiler, artifact validation, browser work or other independent implementation.

| Item | Provisional target |
|---|---|
| Device | Android smartphone, preferably Samsung Galaxy A-series or equivalent |
| Android | 12 or newer |
| RAM | At least 4 GB |
| Collection app | ODK Collect v2026.3.4, subject to compatibility verification |
| Capabilities | GPS, camera, offline form collection, synchronization with ODK Central |
| Server | Existing chosen ODK Central disposable pilot; production hosting remains separate |

The selected version has an [official ODK release](https://github.com/getodk/collect/releases/tag/v2026.3.4),
checked 14 November 2026. Release presence does not establish Opsyn/device
compatibility. Retain the user's version pin; do not silently substitute a newer
release. No device installation or physical-device result is claimed here.

When hardware is available, record actual model, Android/build version, RAM,
installed Collect version, Central version, exact form/version/artifact hashes,
Opsyn source/build identity and the assigned collector/separate reviewer.
Store credentials, App User QR material and authenticated traces privately.

Required physical journeys:

1. Download the correct assigned form/version and enter the exact manual work
   reference/asset values. Native import/prefill is only claimed if separately
   implemented and verified.
2. Collect and save while offline. Record actual GPS accuracy and verify the
   assignment's accuracy gate; poor/invalid GPS must not be presented as accepted
   evidence. Capture camera photos and verify they remain attached after save/
   app restart. Record any device/OS-specific restrictions.
3. Restore connectivity, interrupt/retry submission and media upload, and confirm
   genuine Central synchronization. Validate stable source identity, complete
   photos, missing-media behavior and retained XML/media hashes in Opsyn.
4. Confirm successful assigned Opsyn intake without duplicate receipt/work on
   retry. Evidence remains pending until explicitly forwarded and reviewed by
   the separately assigned authorized department/staff member.
5. Record pass/fail results for offline capture, GPS accuracy, photo attachments,
   retries and the full Collect → Central → Opsyn round trip. Keep failures and
   corrected reruns distinct. Successful position review does not itself prove
   whole-project/street completion, optical tests or customer migration.

API/OpenRosa, validator and controlled-provider browser evidence remain separate
from physical-device proof. KoboCollect/GIC compatibility needs its own identified
client/version and journey before it is claimed supported.
