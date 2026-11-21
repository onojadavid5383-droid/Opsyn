import pytest
from fastapi import HTTPException
from app.modules.catalogue.service import _product_fields, PRODUCT_CLASSES

@pytest.mark.parametrize("product_class,prefix", PRODUCT_CLASSES.items())
def test_class_generates_code(product_class, prefix):
    body = {"product_class": product_class, "product_name": "Test", "unit": "each"}
    first = _product_fields(body, partial=False)
    assert first["product_class"] == product_class
    assert first["product_code"].startswith(prefix + "-")
    assert first["product_code"] != _product_fields(body, partial=False)["product_code"]

@pytest.mark.parametrize("value", ["unknown", [], 42, ""])
def test_invalid_class_rejected(value):
    with pytest.raises(HTTPException) as exc:
        _product_fields({"product_class": value}, partial=True)
    assert exc.value.status_code == 422
