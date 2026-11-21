"""Pure snapshot-to-XForm journey; run with unittest, without DB fixtures."""
import copy
import unittest
import xml.etree.ElementTree as ET

from app.modules.field_collection.compiler import (
    CompileError, ExportContext, PublishedForm, compile_form,
)

TENANT = '00000000-0000-0000-0000-000000000001'
SCHEMA = '00000000-0000-0000-0000-000000000002'
VERSION = '00000000-0000-0000-0000-000000000003'
OTHER = '00000000-0000-0000-0000-000000000004'
NS = {'h': 'http://www.w3.org/1999/xhtml', 'x': 'http://www.w3.org/2002/xforms'}


def field(key='box_id', kind='string', **extra):
    return dict(field_key=key, field_type=kind, label=extra.pop('label', key), **extra)


def inputs(fields=None, **changes):
    fields = fields if fields is not None else [field(is_required=True)]
    data = dict(tenant_id=TENANT, schema_id=SCHEMA, version_id=VERSION,
                version_number=1, title='PCC installation', field_snapshot=fields)
    data.update(changes)
    return PublishedForm(**data), ExportContext(
        tenant_id=TENANT, allowed_field_keys=frozenset(f['field_key'] for f in fields),
        policy_reference='reviewed-export-policy-v1',
    )


class CompilerJourney(unittest.TestCase):
    def test_installation_snapshot_to_typed_form_without_mutation(self):
        fields = [field(is_required=True, label='Box <A> & Ìbàdàn'),
                  field('outputs', 'integer'), field('position', 'coordinates'),
                  field('photo', 'image'), field('condition', 'enum', options=[
                      {'value': 'good', 'label': 'Good'}, {'value': 'bad', 'label': 'Bad'}])]
        form, context = inputs(fields)
        before = copy.deepcopy(form)
        xml = compile_form(form, context)
        root = ET.fromstring(xml)
        self.assertEqual(root.find('h:body/x:input/x:label', NS).text, 'Box <A> & Ìbàdàn')
        binds = {b.attrib['nodeset']: b.attrib for b in root.findall('h:head/x:model/x:bind', NS)}
        self.assertEqual(binds['/data/box_id']['required'], 'true()')
        self.assertEqual(binds['/data/outputs']['type'], 'int')
        self.assertEqual(binds['/data/position']['type'], 'geopoint')
        self.assertEqual(binds['/data/photo']['type'], 'binary')
        instance = root.find('h:head/x:model/x:instance', NS)[0]
        self.assertEqual(instance.tag, 'data')
        self.assertEqual(instance.find('box_id').tag, 'box_id')
        self.assertEqual(instance.attrib['version'], '1')
        self.assertIsNotNone(instance.find('meta/instanceID'))
        self.assertEqual(form, before)
        self.assertEqual(xml, compile_form(form, context))

    def test_supported_type_controls(self):
        types = {'string': ('input', 'string'), 'text': ('input', 'string'),
                 'integer': ('input', 'int'), 'float': ('input', 'decimal'),
                 'date': ('input', 'date'), 'datetime': ('input', 'dateTime'),
                 'time': ('input', 'time'), 'coordinates': ('input', 'geopoint'),
                 'image': ('upload', 'binary'), 'file': ('upload', 'binary'),
                 'enum': ('select1', 'select1'), 'radio': ('select1', 'select1'),
                 'multiselect': ('select', 'select')}
        for kind, (control, data_type) in types.items():
            with self.subTest(kind=kind):
                extra = {'options': [{'value': 'a', 'label': 'A'}]} if kind in ('enum', 'radio', 'multiselect') else {}
                root = ET.fromstring(compile_form(*inputs([field(kind=kind, **extra)])))
                self.assertIsNotNone(root.find(f'h:body/x:{control}', NS))
                self.assertEqual(root.find('h:head/x:model/x:bind', NS).attrib['type'], data_type)

    def test_order_and_required_false(self):
        form, context = inputs([field('z', display_order=2), field('a', display_order=1)])
        root = ET.fromstring(compile_form(form, context))
        self.assertEqual([c.attrib['ref'] for c in root.find('h:body', NS)], ['/data/a', '/data/z'])
        self.assertNotIn('required', root.find('h:head/x:model/x:bind', NS).attrib)

    def test_diagnostics_reject_unsupported_semantics_and_policy(self):
        cases = [field(kind='computed'), field(validation_rules={'pattern': 'x'}),
                 field(conditional_logic={'action': 'hide'}), field(is_unique=True),
                 field(is_readonly=True), field(is_hidden=True), field(role_visibility=['manager']),
                 field(role_editable=['manager']), field(stage_visible_from=1),
                 field(stage_required_at=1), field(department_owner=OTHER),
                 field(default_value='x'), field(default_value=0), field(default_value=False),
                 field(new_validation_semantics=True)]
        for candidate in cases:
            with self.subTest(candidate=candidate):
                with self.assertRaises(CompileError) as error:
                    compile_form(*inputs([candidate]))
                self.assertTrue(error.exception.diagnostics)
                self.assertEqual(error.exception.diagnostics[0].field_key, 'box_id')

    def test_invalid_keys_options_flags_and_text_fail_closed(self):
        candidates = [field('meta'), field('opsyn_secret'), field('XMLreserved'), field('a/b'), field('1key'),
                      field(is_required='false'), field(label='bad\x01text'),
                      field(kind='enum', options=[]),
                      field(kind='enum', options=[{'value': 'a b', 'label': 'Bad'}]),
                      field(kind='enum', options=[{'value': 'a', 'label': 'A'}, {'value': 'a', 'label': 'B'}]),
                      field(kind='enum', options=[{'value': 'a', 'label': 'A', 'filter': 'x'}]),
                      field(options=[{'value': 'a', 'label': 'A'}]), field(display_order=True),
                      field(validation_rules=[]), field(conditional_logic=[]), field(role_visibility='')]
        for candidate in candidates:
            with self.subTest(candidate=candidate), self.assertRaises(CompileError):
                compile_form(*inputs([candidate]))

    def test_duplicate_keys_empty_snapshot_and_invalid_envelope(self):
        for fields in ([field(), field()], []):
            with self.subTest(fields=fields), self.assertRaises(CompileError):
                compile_form(*inputs(fields))
        for change in ({'version_number': 0}, {'version_number': True}, {'version_id': 'draft'},
                       {'schema_id': 'bad'}, {'title': '\x00'}, {'title': ''}):
            with self.subTest(change=change), self.assertRaises(CompileError):
                compile_form(*inputs(**change))

    def test_export_scope_and_tenant_are_explicit(self):
        form, _ = inputs()
        for context in [ExportContext(OTHER, frozenset({'box_id'}), 'policy'),
                        ExportContext(TENANT, frozenset(), 'policy'),
                        ExportContext(TENANT, frozenset({'box_id', 'secret'}), 'policy'),
                        ExportContext(TENANT, frozenset({'box_id'}), '')]:
            with self.subTest(context=context), self.assertRaises(CompileError):
                compile_form(form, context)
        for extra in ({'tenant_id': OTHER}, {'schema_id': OTHER}):
            with self.subTest(extra=extra), self.assertRaises(CompileError):
                compile_form(*inputs([field(**extra)]))

    def test_all_errors_reported_without_partial_xml(self):
        with self.assertRaises(CompileError) as error:
            compile_form(*inputs([field('a', 'computed'), field('b', 'lookup')]))
        self.assertEqual({d.field_key for d in error.exception.diagnostics}, {'a', 'b'})

    def test_equal_order_has_stable_key_tie_break(self):
        a, context = inputs([field('b'), field('a')])
        b, _ = inputs([field('a'), field('b')])
        self.assertEqual(compile_form(a, context), compile_form(b, context))

    def test_form_identity_fits_central_limit_and_separates_tenants(self):
        form, context = inputs()
        def identifier(xml):
            return ET.fromstring(xml).find('h:head/x:model/x:instance', NS)[0].attrib['id']
        first = identifier(compile_form(form, context))
        self.assertLessEqual(len(first), 64)
        other_form = PublishedForm(OTHER, form.schema_id, form.version_id, form.version_number,
                                   form.title, form.field_snapshot)
        other_context = ExportContext(OTHER, context.allowed_field_keys, context.policy_reference)
        self.assertNotEqual(first, identifier(compile_form(other_form, other_context)))


if __name__ == '__main__':
    unittest.main()
