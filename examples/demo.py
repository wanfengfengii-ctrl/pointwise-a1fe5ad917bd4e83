import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.browser import SAMPLE, running_browser
from workbench.application import build_application


def verify(actual, expected):
    if actual != expected:
        raise AssertionError(f'预期 {expected!r}，实得 {actual!r}')


def main():
    with TemporaryDirectory() as root:
        app = build_application(Path(root) / 'rehearsal.sqlite3')
        revision = app.initialize(SAMPLE)
        with running_browser(app) as browser:
            number = 'sample-run'
            page = browser.open(number, revision.revision_id)
            verify(page.colors(), {'A': 'white', 'B': 'white', 'C': 'white'})
            trial = browser.submit(page.forms['set-A'], color='red')
            a = trial.accepted_id()
            inherited = browser.submit(trial.forms['sample-A'], target='B')
            b1 = inherited.accepted_id()
            saved = inherited.forms['sample-B']
            third = browser.submit(saved, target='C')
            c = third.accepted_id()
            manual = browser.submit(third.forms['set-B'], color='red')
            b2 = manual.accepted_id()
            current = browser.submit(manual.forms['withdraw-A'])
            verify(current.status, 200)
            colors = {'A': 'white', 'B': 'red', 'C': 'white'}
            verify(current.colors(), colors)
            verify(current.lamps['B']['data-action'], str(b2))
            receipt = browser.receipt(number, c).nodes['receipt']
            downstream = {'state': receipt['data-state'], 'source': int(receipt['data-source'])}
            expected_receipt = {'state': 'withdrawn', 'source': b1}
            verify(downstream, expected_receipt)
            print('POINTWISE_SCENARIO ' + json.dumps({
                'case_id': 'V05',
                'input': {'base': 'white', 'set_A': a, 'B_from_A': b1, 'C_from_B': c, 'manual_B': b2, 'withdraw': a},
                'expected': colors, 'actual': current.colors(),
                'downstream_expected': expected_receipt, 'downstream_actual': downstream,
                'code_paths': ['effects/withdrawal.py', 'effects/projection.py', 'workbench/preview.py', 'record/receipts.py'],
                'oracle': 'A 的独立设色撤下时，B 的原取样和沿用该取样的 C 一同失效，B 的人工设色仍有效。',
            }, ensure_ascii=False))
            rejected = browser.submit(saved, target='C')
            verify(rejected.status, 409)
            feedback = rejected.nodes['feedback']
            verify(feedback['data-status'], 'rejected')
            verify(feedback['data-choice'], str(b1))
            verify(feedback['data-receipt'], '')
            verify(rejected.colors(), colors)
            verify(rejected.action_count(), 4)
            fresh = browser.submit(current.forms['sample-B'], target='C')
            active_id = fresh.accepted_id()
            verify(fresh.action_count(), 5)
            receipt = browser.receipt(number, active_id).nodes['receipt']
            verify(receipt['data-source'], str(b2))
            recap = browser.submit(fresh.forms['close'])
            verify(recap.status, 200)
            verify(recap.colors(), {'A': 'white', 'B': 'red', 'C': 'red'})
            verify(recap.lamps['C']['data-action'], str(active_id))
            verify(recap.lamps['C']['data-source'], str(b2))
            verify(browser.recap(number).body, recap.body)
            print(f'旧单 HTTP {rejected.status}，所选原试色 #{b1}。新取样 #{active_id} 来自 #{b2}。')
            print('收场灯色 ' + json.dumps(recap.colors(), ensure_ascii=False))


if __name__ == '__main__':
    main()
