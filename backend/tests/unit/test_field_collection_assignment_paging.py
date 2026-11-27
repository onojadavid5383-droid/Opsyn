"""U31: choices filtered after the query must still fill each keyset page."""
import unittest
from unittest.mock import patch

from app.modules.field_collection import assignment_options as options


class FilledPaging(unittest.IsolatedAsyncioTestCase):
    def source(self, ids, accepted):
        self.fetches = 0
        async def fetch(cursor, n):
            self.fetches += 1
            return [{'id': i} for i in ids if cursor is None or i > int(cursor)][:n]
        async def accept(row):
            return {'id': row['id']} if row['id'] in accepted else None
        return fetch, accept

    async def walk(self, fetch, accept, limit):
        seen, cursor = [], None
        for _ in range(100):
            page = await options._filled(fetch, accept, cursor, limit)
            seen.extend(item['id'] for item in page['data'])
            if not page['has_more']:
                self.assertIsNone(page['next_cursor'])
                return seen
            self.assertNotEqual(page['next_cursor'], cursor)
            cursor = page['next_cursor']
        self.fail('Paging did not terminate.')

    async def test_rejected_rows_before_accepted_still_fill_the_first_page(self):
        # The pre-U31 shape: 41 unusable connections sort before the one usable one.
        fetch, accept = self.source(range(1, 43), {42})
        page = await options._filled(fetch, accept, None, 25)
        self.assertEqual(page, {'success': True, 'data': [{'id': 42}], 'has_more': False, 'next_cursor': None})

    async def test_full_page_reports_more_only_when_rows_follow(self):
        fetch, accept = self.source(range(1, 11), set(range(1, 11)))
        page = await options._filled(fetch, accept, None, 10)
        self.assertEqual((len(page['data']), page['has_more'], page['next_cursor']), (10, False, None))
        page = await options._filled(fetch, accept, None, 4)
        self.assertEqual(([x['id'] for x in page['data']], page['has_more'], page['next_cursor']), ([1, 2, 3, 4], True, '4'))

    async def test_walk_returns_every_accepted_row_once_in_order(self):
        accepted = {3, 4, 9, 17, 18, 19, 40, 77, 100}
        fetch, accept = self.source(range(1, 101), accepted)
        for limit in (1, 2, 3, 50):
            self.assertEqual(await self.walk(fetch, accept, limit), sorted(accepted))

    async def test_scan_cap_bounds_work_and_still_makes_progress(self):
        fetch, accept = self.source(range(1, 31), {30})
        with patch.object(options, 'SCAN_CAP', 10):
            page = await options._filled(fetch, accept, None, 5)
            self.assertEqual((page['data'], page['has_more'], page['next_cursor']), ([], True, '10'))
            self.assertEqual(await self.walk(fetch, accept, 5), [30])

    async def test_no_rows(self):
        fetch, accept = self.source([], set())
        self.assertEqual(await options._filled(fetch, accept, None, 5),
                         {'success': True, 'data': [], 'has_more': False, 'next_cursor': None})


if __name__ == '__main__':
    unittest.main()
