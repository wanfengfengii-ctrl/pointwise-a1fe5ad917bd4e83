import json
import subprocess
import sys
import unittest
from contextlib import contextmanager
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode, urlsplit

from workbench.application import build_application
from workbench.http import serve


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'examples' / 'three_lamps.json'


@dataclass
class SavedForm:
    action: str
    method: str
    fields: dict[str, str] = field(default_factory=dict)
    options: dict[str, list[str]] = field(default_factory=dict)


class Page(HTMLParser):
    def __init__(self, status: int, body: str, location: str | None):
        super().__init__(convert_charrefs=True)
        self.status = status
        self.body = body
        self.location = location
        self.nodes = {}
        self.lamps = {}
        self.forms = {}
        self._form = None
        self._select = None
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        node_id = data.get('id')
        if node_id:
            self.nodes[node_id] = data
        if tag == 'tr' and 'data-lamp' in data:
            self.lamps[data['data-lamp']] = data
        if tag == 'form' and node_id:
            self._form = SavedForm(data['action'], data.get('method', 'get').upper())
            self.forms[node_id] = self._form
        if self._form is None:
            return
        if tag == 'input' and 'name' in data:
            self._form.fields[data['name']] = data.get('value', '')
        if tag == 'select':
            self._select = data['name']
            self._form.options[self._select] = []
        if tag == 'option' and self._select:
            value = data['value']
            self._form.options[self._select].append(value)
            if 'selected' in data or self._select not in self._form.fields:
                self._form.fields[self._select] = value

    def handle_endtag(self, tag):
        if tag in ('select', 'form'):
            self._select = None
        if tag == 'form':
            self._form = None

    def colors(self):
        return {lamp: row['data-color'] for lamp, row in self.lamps.items()}

    def accepted_id(self) -> int:
        feedback = self.nodes['feedback']
        if self.status != 200 or feedback['data-status'] != 'accepted':
            raise AssertionError(f'未受理动作。HTTP {self.status}\n{self.body}')
        return int(feedback['data-receipt'])

    def action_count(self):
        return int(self.nodes['preview']['data-action-count'])


class Browser:
    def __init__(self, port: int):
        self.port = port

    def request(self, method: str, path: str, fields: dict | None = None) -> Page:
        connection = HTTPConnection('127.0.0.1', self.port, timeout=5)
        body = None
        headers = {}
        if fields is not None:
            encoded = urlencode(fields)
            if method == 'GET':
                path += '?' + encoded
            else:
                body = encoded
                headers['Content-Type'] = 'application/x-www-form-urlencoded'
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return Page(response.status, response.read().decode('utf-8'), response.getheader('Location'))
        finally:
            connection.close()

    def submit(self, form: SavedForm, **selection) -> Page:
        for key, value in selection.items():
            if key in form.options and value not in form.options[key]:
                raise AssertionError(f'{value} is absent from the saved options for {key}')
        return self.request(form.method, form.action, {**form.fields, **selection})

    def preview(self, rehearsal: str) -> Page:
        return self.request('GET', '/preview', {'rehearsal': rehearsal})

    def receipt(self, rehearsal: str, action_id: int) -> Page:
        return self.request('GET', '/receipt', {'rehearsal': rehearsal, 'action_id': action_id})

    def recap(self, rehearsal: str) -> Page:
        return self.request('GET', '/recap', {'rehearsal': rehearsal})

    def open(self, rehearsal: str, revision_id: int) -> Page:
        form = self.request('GET', '/rehearsals/new').forms['open-rehearsal']
        response = self.submit(form, rehearsal=rehearsal, revision_id=revision_id)
        if response.status == 303:
            return self.request('GET', response.location)
        return response

    def publish(self, document: dict) -> Page:
        form = self.request('GET', '/scenes/new').forms['publish-scene']
        palette = '\n'.join(' | '.join(row[key] for key in ('key', 'label', 'rgb')) for row in document['colors'])
        lamps = '\n'.join(' | '.join((row['key'], row['label'], row['base'], ' '.join(row['allowed'])))
                          for row in document['lamps'])
        return self.submit(form, name=document['name'], palette=palette, lamps=lamps)


def scene_document() -> dict:
    return json.loads(SAMPLE.read_text(encoding='utf-8'))


@contextmanager
def running_browser(application):
    with serve(application, port=0) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .02})
        thread.start()
        try:
            yield Browser(server.server_port)
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def process_browser(database_path: Path):
    command = [sys.executable, '-B', '-m', 'workbench.http', '--database', str(database_path),
               'serve', '--port', '0']
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    lines = Queue()
    reader = Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True)
    reader.start()
    try:
        try:
            line = lines.get(timeout=8)
        except Empty as exc:
            raise RuntimeError('环回服务未在时限内报告监听地址。') from exc
        address = urlsplit(line.strip())
        if address.hostname != '127.0.0.1' or not address.port:
            raise RuntimeError(f'环回服务返回无效地址 {line!r}。')
        yield Browser(address.port)
    finally:
        if process.poll() is None:
            process.terminate()
        reader.join(timeout=2)
        if reader.is_alive():
            process.kill()
            reader.join(timeout=2)
        try:
            process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=3)


class WorkbenchCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = self.root / 'rehearsal.sqlite3'
        self.app = build_application(self.db_path)
        self.revision = self.app.initialize(SAMPLE)
        self.browser = self.enterContext(running_browser(self.app))

    def open(self, number='dress', revision_id=None):
        page = self.browser.open(number, revision_id or self.revision.revision_id)
        self.assertEqual(page.status, 200, page.body)
        self.assertEqual(page.nodes['preview']['data-rehearsal'], number)
        return page

    def assert_receipt(self, number, action_id, *, kind, lamp, color, source='', state='effective'):
        page = self.browser.receipt(number, action_id)
        self.assertEqual(page.status, 200, page.body)
        row = page.nodes['receipt']
        expected = (str(action_id), kind, lamp, color, str(source), state)
        actual = tuple(row['data-' + key] for key in ('action', 'kind', 'lamp', 'color', 'source', 'state'))
        self.assertEqual(actual, expected)
