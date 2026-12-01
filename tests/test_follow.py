import json
from pathlib import Path

from tests.browser import WorkbenchCase, process_browser

FOLLOW_SCENE = Path(__file__).resolve().parents[1] / 'examples' / 'follow_lamps.json'


class FollowCase(WorkbenchCase):
    def _follow_scene(self):
        document = json.loads(FOLLOW_SCENE.read_text(encoding='utf-8'))
        published = self.browser.publish(document)
        self.assertEqual(published.status, 201, published.body)
        return int(published.nodes['scene-output']['data-revision'])

    def _open_follow(self, number='dress'):
        revision = self._follow_scene()
        return self.open(number, revision)

    def _follow(self, page, target, source):
        return self.browser.submit(page.forms[f'follow-{target}'], source=source)

    def _row(self, page, lamp):
        return page.lamps[lamp]

    def test_follow_pause_and_resume(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-B'], color='blue')
        b_blue = page.accepted_id()
        # A 保持幕白；B 不允许幕白，关系登记后暂停，显示自己的普通灯效。
        page = self._follow(page, 'B', 'A')
        self.assertEqual(self._row(page, 'B')['data-follow-state'], 'paused')
        self.assertEqual(self._row(page, 'B')['data-color'], 'blue')
        self.assertEqual(self._row(page, 'B')['data-follow-path'], 'B')
        self.assertEqual(self._row(page, 'B')['data-action'], str(b_blue))
        # C 跟 B：B 暂停的蓝对 C 许可，C 实显蓝，灯路 C B。
        page = self._follow(page, 'C', 'B')
        self.assertEqual(self._row(page, 'C')['data-follow-state'], 'active')
        self.assertEqual(self._row(page, 'C')['data-color'], 'blue')
        self.assertEqual(self._row(page, 'C')['data-follow-path'], 'C B')
        # A 改蓝后 B 恢复跟色，C 随链跟到 A。
        page = self.browser.submit(page.forms['set-A'], color='blue')
        self.assertEqual(self._row(page, 'B')['data-follow-state'], 'active')
        self.assertEqual(self._row(page, 'B')['data-color'], 'blue')
        self.assertEqual(self._row(page, 'C')['data-follow-path'], 'C B A')

    def test_cycle_rejected_keeps_state(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-A'], color='red')
        page = self.browser.submit(page.forms['set-B'], color='red')
        page = self._follow(page, 'B', 'A')
        page = self._follow(page, 'C', 'B')
        before = self._row(page, 'C')
        rejected = self.browser.request(
            'POST', '/follow', {'rehearsal': 'dress', 'target': 'A', 'source': 'C'},
        )
        self.assertEqual(rejected.status, 422)
        self.assertEqual(rejected.nodes['feedback']['data-status'], 'rejected')
        self.assertEqual(self._row(rejected, 'C'), before)
        # 自跟也成环。
        self.assertEqual(
            self.browser.request('POST', '/follow',
                                 {'rehearsal': 'dress', 'target': 'A', 'source': 'A'}).status,
            422,
        )
        # 未知灯位是 422 业务拒绝；未知场号是 404。
        self.assertEqual(
            self.browser.request('POST', '/follow',
                                 {'rehearsal': 'dress', 'target': 'X', 'source': 'A'}).status,
            422,
        )
        self.assertEqual(
            self.browser.request('POST', '/follow',
                                 {'rehearsal': 'missing', 'target': 'A', 'source': 'B'}).status,
            404,
        )

    def test_clear_follow(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-A'], color='blue')
        page = self._follow(page, 'B', 'A')
        self.assertEqual(self._row(page, 'B')['data-follow-state'], 'active')
        cleared = self._follow(page, 'B', '')
        self.assertEqual(cleared.status, 200)
        self.assertEqual(self._row(cleared, 'B')['data-follow-state'], 'ordinary')
        self.assertEqual(self._row(cleared, 'B')['data-follow-path'], 'B')

    def test_follow_sample_writes_ordinary_action_with_pre_write_path(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-A'], color='red')
        a_red = page.accepted_id()
        page = self.browser.submit(page.forms['set-B'], color='red')
        b_red = page.accepted_id()
        page = self._follow(page, 'B', 'A')   # 该版 B 允许朱红，active
        page = self._follow(page, 'C', 'B')
        self.assertEqual(self._row(page, 'B')['data-follow-state'], 'active')
        # 写入前 C 的实显：灯路 C B A，根动作是链末 A 的朱红动作。
        pre = self._row(page, 'C')
        self.assertEqual(pre['data-follow-path'], 'C B A')
        self.assertEqual(pre['data-action'], str(a_red))
        saved = page.forms['sample-follow-C']
        result = self.browser.submit(saved, target='A')
        self.assertEqual(result.status, 200, result.body)
        sample_id = result.accepted_id()
        # A 变红后 C 经 B 跟到 A，灯路 C B A，根动作是新取样原号。
        self.assertEqual(self._row(result, 'C')['data-follow-path'], 'C B A')
        self.assertEqual(self._row(result, 'C')['data-action'], str(sample_id))
        # 取样写入 A：A 的根动作即本笔取样。
        self.assertEqual(self._row(result, 'A')['data-action'], str(sample_id))
        # 原执固定写入前的灯路与根动作（开页时 C 看到的根动作）。
        receipt = self.browser.receipt('dress', sample_id).nodes['receipt']
        self.assertEqual(receipt['data-kind'], 'sample')
        self.assertEqual(receipt['data-source'], str(a_red))
        self.assertEqual(receipt['data-follow-path'], 'C B A')

    def test_stale_observation_returns_409_without_action(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-A'], color='red')
        a_red = page.accepted_id()
        page = self.browser.submit(page.forms['set-B'], color='red')
        page = self._follow(page, 'B', 'A')
        page = self._follow(page, 'C', 'B')
        self.assertEqual(self._row(page, 'C')['data-action'], str(a_red))
        saved = page.forms['sample-follow-C']
        count = page.action_count()
        # 中途让 C 的所见变蓝再回到朱红，旧页即使三项恢复也须作废。
        page = self.browser.submit(page.forms['set-A'], color='blue')
        self.assertEqual(self._row(page, 'C')['data-color'], 'blue')
        page = self.browser.submit(page.forms['set-A'], color='red')
        self.assertEqual(self._row(page, 'C')['data-color'], 'red')
        rejected = self.browser.submit(saved, target='A')
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.nodes['feedback']['data-receipt'], '')
        # 409 不产生动作，动作数维持拒绝前的现值。
        current_count = rejected.action_count()
        # 无法识别的依据同样 409。
        garbage = self.browser.request(
            'POST', '/sample-follow',
            {'rehearsal': 'dress', 'source': 'C', 'target': 'A', 'observation': '###'},
        )
        self.assertEqual(garbage.status, 409)
        # 新表单仍可办理。
        fresh = self.browser.submit(rejected.forms['sample-follow-C'], target='A')
        self.assertEqual(fresh.status, 200)
        self.assertEqual(fresh.action_count(), current_count + 1)

    def test_unrelated_change_keeps_page_valid(self):
        page = self._open_follow()
        page = self.browser.submit(page.forms['set-A'], color='red')
        a_red = page.accepted_id()
        page = self.browser.submit(page.forms['set-B'], color='red')
        page = self._follow(page, 'B', 'A')
        page = self._follow(page, 'C', 'B')
        saved = page.forms['sample-follow-C']
        # 在不影响 C 所见（朱红、灯路 C B A、根动作 a_red）的灯上办理一笔普通设色。
        page = self.browser.submit(page.forms['set-C'], color='blue')
        self.assertEqual(self._row(page, 'C')['data-follow-state'], 'active')
        self.assertEqual(self._row(page, 'C')['data-action'], str(a_red))
        result = self.browser.submit(saved, target='A')
        self.assertEqual(result.status, 200, result.body)

    def test_follow_sample_color_permission(self):
        # 单独发行一版：C 仅允许幕白，跟色取样的朱红对 C 不许可须 422。
        document = json.loads(FOLLOW_SCENE.read_text(encoding='utf-8'))
        document['lamps'][2]['allowed'] = ['white']
        published = self.browser.publish(document)
        self.assertEqual(published.status, 201, published.body)
        page = self.open('limited', int(published.nodes['scene-output']['data-revision']))
        page = self.browser.submit(page.forms['set-B'], color='red')
        # A 保持幕白；B 不允许幕白，关系登记后暂停，显示自身朱红（正式动作根）。
        page = self._follow(page, 'B', 'A')
        self.assertEqual(self._row(page, 'B')['data-follow-state'], 'paused')
        self.assertEqual(self._row(page, 'B')['data-color'], 'red')
        form = page.forms['sample-follow-B']
        before = page.action_count()
        rejected = self.browser.request('POST', '/sample-follow', {
            'rehearsal': 'limited', 'source': 'B', 'target': 'C',
            'observation': form.fields['observation'],
        })
        self.assertEqual(rejected.status, 422)
        self.assertEqual(rejected.action_count(), before)
        self.assertIn('不允许色样 red', rejected.body)

    def test_recap_freezes_follow_display_and_survives_restart(self):
        with process_browser(self.db_path) as browser:
            page = self.open('process', self._follow_scene())
            page = browser.submit(page.forms['set-A'], color='red')
            page = browser.submit(page.forms['set-B'], color='red')
            page = self._follow(page, 'B', 'A')
            page = self._follow(page, 'C', 'B')
            expected = self._row(page, 'C')
            recap = browser.submit(page.forms['close'])
            self.assertEqual(recap.status, 200)
            self.assertEqual(self._row(recap, 'C'), expected)
            # 收场后写入一律 409。
            self.assertEqual(browser.submit(page.forms['follow-A'], source='B').status, 409)
        with process_browser(self.db_path) as browser:
            reopened = browser.recap('process')
            self.assertEqual(reopened.status, 200)
            self.assertEqual(self._row(reopened, 'C'), expected)
