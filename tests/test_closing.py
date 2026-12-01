import sqlite3

from record.repository import RecordRepository
from tests.browser import WorkbenchCase, process_browser


class ClosingTest(WorkbenchCase):
    def _sampled(self, browser=None, number='dress'):
        if browser is None:
            browser = self.browser
        active = browser.open(number, self.revision.revision_id)
        self.assertEqual(active.status, 200, active.body)
        red = browser.submit(active.forms['set-A'], color='red')
        a = red.accepted_id()
        sampled = browser.submit(red.forms['sample-A'], target='B')
        return sampled, a, sampled.accepted_id()

    def test_closed_rehearsal(self):
        with process_browser(self.db_path) as first:
            page, a, b = self._sampled(first, 'process')
            saved = page.forms['sample-B']
            recap = first.submit(page.forms['close'])
            self.assertEqual(recap.status, 200, recap.body)
            self.assertEqual(recap.colors(), {'A': 'red', 'B': 'red', 'C': 'white'})
            self.assertEqual(recap.lamps['B']['data-action'], str(b))
            self.assertEqual(recap.lamps['B']['data-source'], str(a))
            rejected = first.submit(saved, target='C')
            self.assertEqual(rejected.status, 409, rejected.body)
        with process_browser(self.db_path) as reopened:
            self.assertEqual(reopened.recap('process').body, recap.body)
            closed = reopened.preview('process')
            self.assertEqual(closed.nodes['preview']['data-state'], 'closed')
            self.assertEqual(closed.lamps, recap.lamps)
            self.assertEqual(set(closed.forms), {'lookup'})
            rejected = reopened.submit(saved, target='C')
            self.assertEqual(rejected.status, 409, rejected.body)
            self.assertEqual(rejected.nodes['feedback']['data-choice'], str(b))
            self.assertEqual(rejected.nodes['feedback']['data-receipt'], '')
            self.assertEqual(rejected.action_count(), 2)
            receipt = reopened.receipt('process', b)
            self.assertEqual(receipt.status, 200, receipt.body)
            self.assertEqual(receipt.nodes['receipt']['data-source'], str(a))
            self.assertEqual(receipt.nodes['receipt']['data-state'], 'effective')

    def test_closed_operations(self):
        page, a, b = self._sampled()
        recap = self.browser.submit(page.forms['close'])
        self.assertEqual(recap.status, 200, recap.body)
        operations = (('set-C', {'color': 'blue'}), ('sample-B', {'target': 'C'}), ('withdraw-A', {}))
        for key, fields in operations:
            with self.subTest(form=key):
                rejected = self.browser.submit(page.forms[key], **fields)
                self.assertEqual(rejected.status, 409, rejected.body)
                self.assertEqual(rejected.nodes['feedback']['data-status'], 'rejected')
                self.assertEqual(rejected.nodes['feedback']['data-receipt'], '')
                self.assertIn('已收场', rejected.body)
                self.assertEqual(rejected.action_count(), 2)
                self.assertEqual(rejected.lamps, recap.lamps)
        with self.app.database.read() as connection:
            actions, withdrawals = RecordRepository(connection).read_history('dress')
        self.assertEqual(tuple(action.action_id for action in actions), (a, b))
        self.assertEqual(withdrawals, ())
        self.assertEqual(self.browser.recap('dress').body, recap.body)
        self.assert_receipt('dress', a, kind='set', lamp='A', color='red')
        self.assert_receipt('dress', b, kind='sample', lamp='B', color='red', source=a)

    def test_frozen_origins(self):
        page, a, b = self._sampled()
        recap = self.browser.submit(page.forms['close'])
        self.assertEqual(recap.status, 200, recap.body)
        self.assertEqual(recap.lamps['A']['data-action'], str(a))
        self.assertEqual(recap.lamps['A']['data-source'], '')
        self.assertEqual(recap.lamps['B']['data-action'], str(b))
        self.assertEqual(recap.lamps['B']['data-source'], str(a))
        self.assertEqual(recap.lamps['C']['data-action'], '')
        self.assertEqual(recap.lamps['C']['data-source'], '')
        self.assertEqual(self.browser.recap('dress').body, recap.body)
        self.assert_receipt('dress', b, kind='sample', lamp='B', color='red', source=a)

    def test_reclose(self):
        self.assertEqual(self.browser.request('POST', '/close', {'rehearsal': 'missing'}).status, 404)
        page, _, _ = self._sampled()
        self.assertEqual(self.browser.recap('dress').status, 409)
        closed = self.browser.submit(page.forms['close'])
        self.assertEqual(closed.status, 200, closed.body)
        latest = self.browser.submit(page.forms['close'])
        self.assertEqual(latest.status, 200, latest.body)
        self.assertEqual(closed.body, latest.body)

    def test_close_rolls_back_state_and_recap_together(self):
        page, _, _ = self._sampled()
        with self.app.database.write() as connection:
            connection.execute('''
                CREATE TRIGGER prevent_close BEFORE UPDATE OF closed ON rehearsals
                WHEN NEW.number = 'dress'
                BEGIN
                    SELECT RAISE(ABORT, 'close transaction test');
                END
            ''')
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'close transaction test'):
            self.app.close_session('dress')
        self.assertEqual(self.browser.preview('dress').nodes['preview']['data-state'], 'open')
        with self.app.database.read() as connection:
            self.assertIsNone(RecordRepository(connection).load_recap('dress'))
        with self.app.database.write() as connection:
            connection.execute('DROP TRIGGER prevent_close')
        recap = self.browser.submit(page.forms['close'])
        self.assertEqual(recap.status, 200, recap.body)
        self.assertEqual(recap.colors(), {'A': 'red', 'B': 'red', 'C': 'white'})
