from tests.browser import WorkbenchCase, scene_document


class WorkbenchTest(WorkbenchCase):
    def test_set_and_sample(self):
        page = self.open()
        red = self.browser.submit(page.forms['set-A'], color='red')
        a = red.accepted_id()
        form = red.forms['sample-A']
        self.assertEqual(form.fields['source_action_id'], str(a))
        sampled = self.browser.submit(form, target='B')
        b = sampled.accepted_id()
        self.assertEqual(sampled.colors(), {'A': 'red', 'B': 'red', 'C': 'white'})
        self.assertEqual(sampled.action_count(), 2)
        self.assertEqual(sampled.lamps['B']['data-action'], str(b))
        self.assertEqual(sampled.lamps['B']['data-source'], str(a))
        self.assert_receipt('dress', a, kind='set', lamp='A', color='red')
        self.assert_receipt('dress', b, kind='sample', lamp='B', color='red', source=a)
        self.assertEqual(self.browser.receipt('dress', b).nodes['receipt']['data-order'], '2')

    def test_disallowed_sample_color(self):
        data = scene_document()
        data['lamps'][2]['allowed'] = ['white']
        published = self.browser.publish(data)
        self.assertEqual(published.status, 201, published.body)
        page = self.open(revision_id=int(published.nodes['scene-output']['data-revision']))
        red = self.browser.submit(page.forms['set-A'], color='red')
        a = red.accepted_id()
        rejected = self.browser.submit(red.forms['sample-A'], target='C')
        self.assertEqual(rejected.status, 422, rejected.body)
        self.assertEqual(rejected.colors(), {'A': 'red', 'B': 'white', 'C': 'white'})
        self.assertEqual(rejected.action_count(), 1)
        self.assertEqual(self.browser.preview('dress').action_count(), 1)
        feedback = rejected.nodes['feedback']
        self.assertEqual(feedback['data-status'], 'rejected')
        self.assertEqual(feedback['data-choice'], str(a))
        self.assertEqual(feedback['data-target'], 'C')
        self.assertEqual(feedback['data-receipt'], '')
        self.assertIn('灯位 C 不允许色样 red', rejected.body)
        self.assert_receipt('dress', a, kind='set', lamp='A', color='red')

    def test_visible_sample_still_valid(self):
        page = self.open()
        red = self.browser.submit(page.forms['set-A'], color='red')
        a = red.accepted_id()
        derived = self.browser.submit(red.forms['sample-A'], target='B')
        b1 = derived.accepted_id()
        saved = derived.forms['sample-B']
        covered = self.browser.submit(derived.forms['set-B'], color='red')
        b2 = covered.accepted_id()
        self.assertEqual(derived.lamps['B']['data-rgb'], covered.lamps['B']['data-rgb'])
        self.assertNotEqual(b1, b2)
        self.assertEqual(covered.forms['sample-B'].fields['source_action_id'], str(b2))
        result = self.browser.submit(saved, target='C')
        c = result.accepted_id()
        self.assert_receipt('dress', c, kind='sample', lamp='C', color='red', source=b1)
        projected = self.browser.submit(result.forms['withdraw-A'])
        self.assertEqual(projected.status, 200, projected.body)
        self.assertEqual(projected.colors(), {'A': 'white', 'B': 'red', 'C': 'white'})
        self.assert_receipt('dress', a, kind='set', lamp='A', color='red', state='withdrawn')
        self.assert_receipt('dress', c, kind='sample', lamp='C', color='red', source=b1, state='withdrawn')

    def test_lookup_scope(self):
        page = self.open('one')
        red = self.browser.submit(page.forms['set-A'], color='red')
        a = red.accepted_id()
        self.open('two')
        self.assertEqual(self.browser.receipt('two', a).status, 404)
        self.assertEqual(self.browser.receipt('one', a + 500).status, 404)
        for source in (a, a + 500):
            result = self.browser.request('POST', '/sample', {'rehearsal': 'two', 'source_action_id': source, 'target': 'B'})
            self.assertEqual(result.status, 404, result.body)
            self.assertEqual(result.action_count(), 0)
        result = self.browser.request('POST', '/withdraw', {'rehearsal': 'two', 'action_id': a})
        self.assertEqual(result.status, 404, result.body)
        self.assert_receipt('one', a, kind='set', lamp='A', color='red')

    def test_malformed_form_and_invalid_setting_leave_history_empty(self):
        self.open()
        rejected = self.browser.request('POST', '/sample', {'rehearsal': 'dress', 'source_action_id': '0', 'target': 'B'})
        self.assertEqual(rejected.status, 400)
        for lamp, color in (('X', 'red'), ('A', 'unknown')):
            rejected = self.browser.request('POST', '/set', {'rehearsal': 'dress', 'lamp': lamp, 'color': color})
            self.assertEqual(rejected.status, 422, rejected.body)
            self.assertEqual(rejected.nodes['feedback']['data-status'], 'rejected')
            self.assertEqual(rejected.action_count(), 0)
        self.assertEqual(self.browser.preview('dress').colors(), {'A': 'white', 'B': 'white', 'C': 'white'})
