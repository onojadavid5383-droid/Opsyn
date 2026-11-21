"""Compile a reviewed published form snapshot to the bounded XForm mapping v1.

No authorization is performed here. The caller must supply a policy-reviewed
snapshot and exact field allowlist. Unresolved field policies are rejected.
Spec: https://getodk.github.io/xforms-spec/
"""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import re
from typing import Any
from uuid import UUID
import xml.etree.ElementTree as ET

MAPPING_VERSION = '1'
XF = 'http://www.w3.org/2002/xforms'
HTML = 'http://www.w3.org/1999/xhtml'
JR = 'http://openrosa.org/javarosa'
ET.register_namespace('', XF)
ET.register_namespace('h', HTML)
ET.register_namespace('jr', JR)

# Every other field type/rule is rejected until its semantics are implemented.
TYPE_MAPPING = {
    'string': ('input', 'string'), 'text': ('input', 'string'),
    'integer': ('input', 'int'), 'float': ('input', 'decimal'),
    'date': ('input', 'date'), 'datetime': ('input', 'dateTime'),
    'time': ('input', 'time'), 'coordinates': ('input', 'geopoint'),
    'image': ('upload', 'binary'), 'file': ('upload', 'binary'),
    'enum': ('select1', 'select1'), 'radio': ('select1', 'select1'),
    'multiselect': ('select', 'select'),
}
CHOICE_TYPES = frozenset({'enum', 'radio', 'multiselect'})
KEY = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
XML_TEXT = re.compile(r'^[\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]*$')
KNOWN_FIELDS = frozenset({
    'id', 'schema_id', 'tenant_id', 'field_key', 'label', 'placeholder', 'help_text',
    'field_type', 'display_order', 'is_required', 'is_unique', 'is_readonly', 'is_hidden',
    'default_value', 'validation_rules', 'options', 'conditional_logic',
    'role_visibility', 'role_editable', 'stage_visible_from', 'stage_required_at',
    'department_owner', 'width', 'section_group', 'schema_version_id',
    'created_by', 'created_at', 'updated_at', 'is_deleted',
})


@dataclass(frozen=True)
class PublishedForm:
    tenant_id: str
    schema_id: str
    version_id: str
    version_number: int
    title: str
    field_snapshot: list[dict[str, Any]]


@dataclass(frozen=True)
class ExportContext:
    tenant_id: str
    allowed_field_keys: frozenset[str]
    policy_reference: str


@dataclass(frozen=True)
class Diagnostic:
    field_key: str | None
    code: str
    message: str


class CompileError(ValueError):
    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = tuple(diagnostics)
        super().__init__('; '.join(f'{d.field_key or "form"}: {d.message}' for d in diagnostics))


def _text(value: Any, *, nonempty: bool = False) -> bool:
    return (isinstance(value, str) and XML_TEXT.fullmatch(value) is not None
            and (not nonempty or bool(value.strip())))


def publication_form_id(tenant_id: str, schema_id: str) -> str:
    """Stable 58-character ID, within Central's 64-character xmlFormId limit."""
    identity = f'{UUID(tenant_id)}:{UUID(schema_id)}'.encode('ascii')
    digest = base64.b32encode(hashlib.sha256(identity).digest()).decode('ascii').rstrip('=').lower()
    return 'opsyn_' + digest


def validate_export(form: PublishedForm, context: ExportContext) -> None:
    """Fail closed before creating any XML; aggregate actionable diagnostics."""
    errors: list[Diagnostic] = []

    def fail(key: str | None, code: str, message: str) -> None:
        errors.append(Diagnostic(key, code, message))

    for name in ('tenant_id', 'schema_id', 'version_id'):
        try:
            value = getattr(form, name)
            if not isinstance(value, str) or str(UUID(value)) != value:
                raise ValueError('not a canonical UUID')
        except (ValueError, TypeError, AttributeError):
            fail(None, 'publication_identity', f'{name} must be a canonical published UUID.')
    if type(form.version_number) is not int or form.version_number < 1:
        fail(None, 'publication_version', 'Published version number must be a positive integer.')
    if not _text(form.title, nonempty=True):
        fail(None, 'title', 'Title must contain nonempty XML-safe text.')
    if form.tenant_id != context.tenant_id:
        fail(None, 'tenant_scope', 'Export context must match the published tenant.')
    if not _text(context.policy_reference, nonempty=True):
        fail(None, 'policy', 'An explicit reviewed export-policy reference is required.')
    if not isinstance(context.allowed_field_keys, frozenset):
        fail(None, 'field_scope', 'Field scope must be an explicit immutable allowlist.')
    if not isinstance(form.field_snapshot, list) or not form.field_snapshot:
        fail(None, 'snapshot', 'A nonempty published field snapshot is required.')
        raise CompileError(errors)

    keys: list[str] = []
    for field in form.field_snapshot:
        if not isinstance(field, dict):
            fail(None, 'field', 'Each snapshot field must be an object.')
            continue
        key = field.get('field_key')
        if not isinstance(key, str) or not KEY.fullmatch(key) or key == 'meta' or key.startswith('opsyn_') or key.lower().startswith('xml'):
            fail(str(key), 'field_key', 'Use a non-reserved XML field key containing letters, numbers or underscores.')
            continue
        keys.append(key)
        unknown = set(field) - KNOWN_FIELDS
        if unknown:
            fail(key, 'unsupported_metadata', 'Unsupported metadata: ' + ', '.join(sorted(unknown)))
        for name, expected in (('tenant_id', form.tenant_id), ('schema_id', form.schema_id)):
            if field.get(name) is not None and field[name] != expected:
                fail(key, 'field_identity', f'{name} does not match the publication.')
        kind = field.get('field_type')
        if not isinstance(kind, str) or kind not in TYPE_MAPPING:
            fail(key, 'unsupported_type', 'Unsupported field type; define a verified mapping first.')
        if not _text(field.get('label'), nonempty=True):
            fail(key, 'label', 'Label must contain nonempty XML-safe text.')
        if field.get('help_text') is not None and not _text(field['help_text']):
            fail(key, 'help_text', 'Help text must be XML-safe text.')
        if type(field.get('display_order', 0)) is not int:
            fail(key, 'order', 'Display order must be an integer.')
        for name in ('is_required', 'is_unique', 'is_readonly', 'is_hidden', 'is_deleted'):
            if name in field and type(field[name]) is not bool:
                fail(key, 'flag', f'{name} must be a boolean.')
        for name in ('is_unique', 'is_readonly', 'is_hidden', 'is_deleted'):
            if field.get(name):
                fail(key, 'unsupported_policy', f'{name} is not supported in mapping v1.')
        for name in ('role_visibility', 'role_editable', 'conditional_logic', 'validation_rules'):
            expected_type = list if name.startswith('role_') else dict
            if field.get(name) is not None and not isinstance(field[name], expected_type):
                fail(key, 'rule_shape', f'{name} must have the published snapshot container type.')
            if field.get(name):
                fail(key, 'unsupported_rule', f'{name} requires a verified translation or policy resolution.')
        for name in ('stage_visible_from', 'stage_required_at', 'department_owner'):
            if field.get(name) is not None:
                fail(key, 'unsupported_policy', f'{name} must be resolved before export.')
        if field.get('default_value') is not None:
            fail(key, 'unsupported_default', 'Defaults are not supported in mapping v1.')
        options = field.get('options')
        if isinstance(kind, str) and kind in CHOICE_TYPES:
            if not isinstance(options, list) or not options:
                fail(key, 'choices', 'Choice fields require a nonempty options list.')
            else:
                values: list[str] = []
                for option in options:
                    if not isinstance(option, dict) or set(option) != {'value', 'label'}:
                        fail(key, 'choices', 'Each choice must contain exactly value and label.')
                        continue
                    value = option['value']
                    if not _text(value, nonempty=True) or any(c.isspace() for c in value):
                        fail(key, 'choices', 'Choice values must be nonempty XML-safe tokens without whitespace.')
                    else:
                        values.append(value)
                    if not _text(option['label'], nonempty=True):
                        fail(key, 'choices', 'Choice labels must be nonempty XML-safe text.')
                if len(values) != len(set(values)):
                    fail(key, 'choices', 'Choice values must be unique.')
        elif options:
            fail(key, 'choices', 'Options are only supported on choice fields.')
    if len(keys) != len(set(keys)):
        fail(None, 'duplicate_key', 'Snapshot field keys must be unique.')
    if frozenset(keys) != context.allowed_field_keys:
        fail(None, 'field_scope', 'Export allowlist must exactly match the reviewed snapshot; no fields are silently omitted.')
    if errors:
        raise CompileError(errors)


def compile_form(form: PublishedForm, context: ExportContext) -> bytes:
    """Return deterministic UTF-8 XML for the supported reviewed snapshot."""
    validate_export(form, context)
    root = ET.Element(f'{{{HTML}}}html')
    head = ET.SubElement(root, f'{{{HTML}}}head')
    ET.SubElement(head, f'{{{HTML}}}title').text = form.title
    model = ET.SubElement(head, f'{{{XF}}}model')
    instance = ET.SubElement(model, f'{{{XF}}}instance')
    data = ET.SubElement(instance, 'data', {
        'xmlns': '', 'id': publication_form_id(form.tenant_id, form.schema_id),
        'version': str(form.version_number),
    })
    body = ET.SubElement(root, f'{{{HTML}}}body')
    fields = sorted(form.field_snapshot, key=lambda f: (f.get('display_order', 0), f['field_key']))
    for field in fields:
        key = field['field_key']
        kind = field['field_type']
        control_type, data_type = TYPE_MAPPING[kind]
        ET.SubElement(data, key)
        attrs = {'nodeset': f'/data/{key}', 'type': data_type}
        if field.get('is_required'):
            attrs['required'] = 'true()'
        ET.SubElement(model, f'{{{XF}}}bind', attrs)
        control_attrs = {'ref': f'/data/{key}'}
        if control_type == 'upload':
            control_attrs['mediatype'] = 'image/*' if kind == 'image' else '*/*'
        control = ET.SubElement(body, f'{{{XF}}}{control_type}', control_attrs)
        ET.SubElement(control, f'{{{XF}}}label').text = field['label']
        if field.get('help_text'):
            ET.SubElement(control, f'{{{XF}}}hint').text = field['help_text']
        if kind in CHOICE_TYPES:
            for option in field['options']:
                item = ET.SubElement(control, f'{{{XF}}}item')
                ET.SubElement(item, f'{{{XF}}}label').text = option['label']
                ET.SubElement(item, f'{{{XF}}}value').text = option['value']
    meta = ET.SubElement(data, 'meta')
    ET.SubElement(meta, 'instanceID')
    ET.SubElement(model, f'{{{XF}}}bind', {
        'nodeset': '/data/meta/instanceID', 'type': 'string', 'readonly': 'true()',
        f'{{{JR}}}preload': 'uid',
    })
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
