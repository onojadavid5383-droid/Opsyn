"""Pinned migration assets and PostgreSQL statement boundaries."""
from pathlib import Path
import tempfile
import unittest

from app.modules.field_collection.migration_support import BUNDLE, load_bundle, split_sql


class MigrationAssetJourney(unittest.TestCase):
    def test_real_bundle_loads_and_keeps_trigger_body_whole(self):
        statements, tables = load_bundle()
        self.assertEqual(len(tables), 21)
        functions = [s for s in statements if 'CREATE FUNCTION fc_inbox.guard_receipt_review()' in s]
        self.assertEqual(len(functions), 1)
        self.assertIn('RETURN NEW;', functions[0])
        self.assertIn('END;\n$$', functions[0].replace('\r\n', '\n'))

    def test_quoted_semicolons_comments_and_dollar_tags_preserve_boundaries(self):
        script = '''-- quote ' and ; in comment
        SELECT ';', 'it''s;safe', "a;""b";
        /* outer ; /* nested ' ; */ still ; */ SELECT 2;
        CREATE FUNCTION f() RETURNS void AS $body$ BEGIN PERFORM ';'; END; $body$ LANGUAGE plpgsql;
        -- trailing comment ; '
        '''
        statements = split_sql(script)
        self.assertEqual(len(statements), 3)
        self.assertIn("'it''s;safe'", statements[0])
        self.assertIn('SELECT 2', statements[1])
        self.assertIn("PERFORM ';'; END;", statements[2])

    def test_unterminated_strings_comments_and_function_body_fail_closed(self):
        for value in ("SELECT 'x", 'SELECT "x', '/* unfinished', 'SELECT $$unterminated'):
            with self.assertRaises(ValueError):
                split_sql(value)
        self.assertEqual(split_sql('-- comment only'), ())

    def test_changed_manifest_or_sql_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for original in BUNDLE.iterdir():
                (path / original.name).write_bytes(original.read_bytes())
            target = path / 'inbox_schema.sql'
            target.write_bytes(target.read_bytes() + b'\n-- changed\n')
            with self.assertRaisesRegex(ValueError, 'SQL changed'):
                load_bundle(path)
            (path / 'manifest.json').write_bytes(b'{"version":999}')
            with self.assertRaisesRegex(ValueError, 'manifest changed'):
                load_bundle(path)
