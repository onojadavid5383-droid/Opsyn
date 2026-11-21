# ============================================================
# Chunk 5.2 (DC-43): a duct is an item of a construction package over HTTP too -- released, stepped, tested, given
# evidence and defects like a cable. Found by the browser run: the services accepted ducts, the request models didn't.
# As-built capture stays for devices and cables (no duct route submissions yet).
# ============================================================

import pytest
from pydantic import ValidationError

from app.modules.deployment import router


@pytest.mark.parametrize("model, body", [
    (router.PackageItem, {"kind": "duct", "id": "x"}),
    (router.Item, {"kind": "duct", "id": "x"}),
    (router.TestRequest, {"kind": "duct", "id": "x", "test_kind": "MANDREL", "result": "PASS"}),
    (router.EvidenceRequest, {"kind": "duct", "id": "x", "filename": "a.txt", "content_type": "text/plain",
                              "size_bytes": 1, "sha256": "0" * 64}),
])
def test_a_duct_is_a_package_item_over_http(model, body):
    assert model(**body).kind == "duct"


def test_a_defect_can_be_about_a_duct():
    defect = router.DefectRequest
    assert defect(**{**{k: "x" for k, f in defect.model_fields.items() if f.is_required()},
                     "severity": "BLOCKING", "target_kind": "duct"}).target_kind == "duct"


def test_as_built_capture_stays_for_devices_and_cables():
    with pytest.raises(ValidationError):
        router.AsBuiltRequest(kind="duct", id="x", geometry={})


def test_not_verified_names_ducts_only_when_some_are_among_them():
    from app.modules.deployment.service import not_verified_words
    assert not_verified_words(3, 0) == "3 devices and cables are not verified yet"
    assert not_verified_words(3, 1) == "4 devices, cables and ducts are not verified yet"
