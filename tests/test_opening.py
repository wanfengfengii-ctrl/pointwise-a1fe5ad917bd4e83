import json

from tests.browser import SAMPLE, WorkbenchCase, scene_document
from workbench.application import build_application


class OpeningTest(WorkbenchCase):
    def _issue_blue_revision(self):
        revised = scene_document()
        revised['lamps'][0]['base'] = 'blue'
        published = self.browser.publish(revised)
        self.assertEqual(published.status, 201, published.body)
        return int(published.nodes['scene-output']['data-revision'])

    def _revision_count(self):
        with self.app.database.read() as connection:
            return connection.execute('SELECT COUNT(*) FROM scene_revisions').fetchone()[0]

    def test_pinned_scene(self):
        old = self.open('first')
        self.assertEqual(old.colors(), {'A': 'white', 'B': 'white', 'C': 'white'})
        new_revision = self._issue_blue_revision()
        current = self.browser.preview('first')
        self.assertEqual(current.nodes['preview']['data-revision'], str(self.revision.revision_id))
        self.assertEqual(current.colors(), {'A': 'white', 'B': 'white', 'C': 'white'})
        new = self.open('second', new_revision)
        self.assertEqual(new.nodes['preview']['data-revision'], str(new_revision))
        self.assertEqual(new.colors(), {'A': 'blue', 'B': 'white', 'C': 'white'})
        self.assertNotIn('sample-A', new.forms)

    def test_open_rejections(self):
        self.open('first')
        new_revision = self._issue_blue_revision()
        self.assertEqual(self.browser.open('first', new_revision).status, 409)
        self.assertEqual(self.browser.open('unknown-version', new_revision + 500).status, 422)
        self.assertEqual(self.browser.preview('unknown-version').status, 404)
        self.assertEqual(self.browser.preview('first').colors()['A'], 'white')

    def test_invalid_base_color(self):
        invalid = scene_document()
        invalid['lamps'][0]['base'] = 'red'
        invalid['lamps'][0]['allowed'] = ['white']
        count = self._revision_count()
        rejected = self.browser.publish(invalid)
        self.assertEqual(rejected.status, 422, rejected.body)
        self.assertIn('底色须为该灯的可用色', rejected.body)
        self.assertNotIn('scene-output', rejected.nodes)
        self.assertEqual(self._revision_count(), count)
        self.assertEqual(self.open().colors()['A'], 'white')

    def test_duplicate_lamp(self):
        invalid = scene_document()
        invalid['lamps'].append(dict(invalid['lamps'][0], label='另一盏 A'))
        count = self._revision_count()
        rejected = self.browser.publish(invalid)
        self.assertEqual(rejected.status, 422, rejected.body)
        self.assertIn('灯位重复', rejected.body)
        self.assertEqual(self._revision_count(), count)
        self.assertEqual(self.open().colors()['A'], 'white')

    def test_seed_repeat(self):
        revised = self._issue_blue_revision()
        page = self.open('manual', revised)
        applied = self.browser.submit(page.forms['set-B'], color='red')
        receipt_id = applied.accepted_id()
        manual_count = self._revision_count()
        edited_sample = self.root / 'three_lamps.json'
        edited = scene_document()
        edited['lamps'][0]['base'] = 'blue'
        edited_sample.write_text(json.dumps(edited), encoding='utf-8')
        reopened = build_application(self.db_path)
        reopened.initialize()
        first_repeat = reopened.initialize(SAMPLE)
        second_repeat = reopened.initialize(edited_sample)
        self.assertEqual(first_repeat, self.revision)
        self.assertEqual(second_repeat, self.revision)
        self.assertEqual(self._revision_count(), manual_count)
        after = self.browser.preview('manual')
        self.assertEqual(after.nodes['preview']['data-revision'], str(revised))
        self.assertEqual(after.colors(), {'A': 'blue', 'B': 'red', 'C': 'white'})
        self.assertEqual(after.action_count(), 1)
        self.assert_receipt('manual', receipt_id, kind='set', lamp='B', color='red')
        self.assertEqual(self.open('from-seed').colors()['A'], 'white')

    def test_failed_seed_can_be_retried(self):
        sample = self.root / 'repairable.json'
        invalid = scene_document()
        invalid['lamps'][0]['base'] = 'unknown'
        sample.write_text(json.dumps(invalid), encoding='utf-8')
        from scene.publication import PublicationRejected
        with self.assertRaises(PublicationRejected):
            self.app.initialize(sample, seed_key='repairable')
        self.assertEqual(self._revision_count(), 1)
        sample.write_text(json.dumps(scene_document()), encoding='utf-8')
        issued = self.app.initialize(sample, seed_key='repairable')
        self.assertNotEqual(issued.revision_id, self.revision.revision_id)
        self.assertEqual(self._revision_count(), 2)
