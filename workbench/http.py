import argparse
import logging
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from effects.follow import FollowCycleRejected, ObservationStale
from effects.follow_actions import FollowSamplingRejected, FollowTargetRejected
from effects.sampling import SamplingRejected
from effects.setting import SettingRejected
from effects.withdrawal import WithdrawalRejected
from record.receipts import ActionNotFound
from rehearsal.admission import RehearsalClosed, RehearsalNotFound
from rehearsal.closing import RecapNotReady
from rehearsal.opening import OpeningRejected
from scene.intake import SceneInputError, parse_scene_form
from scene.publication import PublicationRejected
from workbench.application import Application, build_application
from workbench.feedback import accepted_feedback, rejected_feedback
from workbench.forms import (
    FormError,
    parse_follow_form,
    parse_follow_sample_form,
    parse_form,
    parse_sample_form,
    positive_number,
    required,
)
from workbench.pages import render_error, render_opening, render_preview, render_recap, render_receipt, render_scene_input


class WorkbenchHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, application: Application, **kwargs):
        self.application = application
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        logging.getLogger(__name__).info(format, *args)

    def _send(self, status: int, html: str, *, location: str | None = None) -> None:
        payload = html.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        if location is not None:
            self.send_header('Location', location)
        self.end_headers()
        self.wfile.write(payload)

    def _request_url(self):
        try:
            return urlsplit(self.path)
        except ValueError as exc:
            raise FormError('请求地址无法解析。') from exc

    def do_GET(self):
        try:
            url = self._request_url()
            fields = parse_form(url.query)
            if url.path in ('/', '/rehearsals/new'):
                self._send(200, render_opening(fields.get('revision_id', '')))
            elif url.path == '/scenes/new':
                self._send(200, render_scene_input())
            elif url.path == '/preview':
                self._send(200, render_preview(self.application.preview(required(fields, 'rehearsal'))))
            elif url.path == '/receipt':
                receipt = self.application.lookup(required(fields, 'rehearsal'), positive_number(fields, 'action_id'))
                self._send(200, render_receipt(receipt))
            elif url.path == '/recap':
                self._send(200, render_recap(self.application.recap(required(fields, 'rehearsal'))))
            else:
                self._send(404, render_error('页面未找到。'))
        except FormError as exc:
            self._send(400, render_error(str(exc)))
        except (RehearsalNotFound, ActionNotFound) as exc:
            self._send(404, render_error(str(exc)))
        except RecapNotReady as exc:
            self._send(409, render_error(str(exc)))

    def _body_fields(self) -> dict[str, str]:
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise FormError('请提交网页表单编码的请求。')
        length = self.headers.get('Content-Length', '')
        if not length.isascii() or not length.isdecimal() or len(length) > 6 or int(length) > 262144:
            raise FormError('表单长度无效。')
        try:
            body = self.rfile.read(int(length)).decode('utf-8')
        except UnicodeError as exc:
            raise FormError('表单须采用 UTF-8 编码。') from exc
        return parse_form(body)

    def do_POST(self):
        try:
            path = self._request_url().path
            fields = self._body_fields()
            if path == '/scenes/publish':
                self._publish(fields)
            elif path == '/rehearsals/open':
                self._open(fields)
            elif path in ('/set', '/sample', '/withdraw'):
                self._change_effect(path, fields)
            elif path == '/follow':
                self._follow(fields)
            elif path == '/sample-follow':
                self._sample_follow(fields)
            elif path == '/close':
                self._send(200, render_recap(self.application.close_session(required(fields, 'rehearsal'))))
            else:
                self._send(404, render_error('页面未找到。'))
        except FormError as exc:
            self._send(400, render_error(str(exc)))
        except RehearsalNotFound as exc:
            self._send(404, render_error(str(exc)))

    def _publish(self, fields: dict[str, str]) -> None:
        try:
            data = parse_scene_form(fields.get('name', ''), fields.get('palette', ''), fields.get('lamps', ''))
            revision = self.application.publish(data)
        except (SceneInputError, PublicationRejected) as exc:
            self._send(422, render_scene_input(error=str(exc), fields=fields))
            return
        self._send(201, render_scene_input(revision_id=revision.revision_id))

    def _open(self, fields: dict[str, str]) -> None:
        number = required(fields, 'rehearsal')
        revision_id = positive_number(fields, 'revision_id')
        try:
            rehearsal = self.application.open_session(number, revision_id)
        except OpeningRejected as exc:
            status = 409 if exc.duplicate else 422
            self._send(status, render_opening(str(revision_id), str(exc), number))
            return
        location = '/preview?' + urlencode({'rehearsal': rehearsal.number})
        self._send(303, '', location=location)

    def _change_effect(self, path: str, fields: dict[str, str]) -> None:
        number = required(fields, 'rehearsal')
        choice = None
        target = None
        status = 200
        try:
            if path == '/sample':
                form = parse_sample_form(fields)
                choice, target = form.choice, form.target
                action = self.application.sample(choice.rehearsal, target, choice.source_action_id)
                feedback = accepted_feedback('取样已受理。', action.action_id, choice, target)
            elif path == '/set':
                action = self.application.set_color(number, required(fields, 'lamp'), required(fields, 'color'))
                feedback = accepted_feedback('设色已受理。', action.action_id)
            else:
                action_id = positive_number(fields, 'action_id')
                self.application.withdraw(number, action_id)
                feedback = accepted_feedback(f'已撤下试色 #{action_id}。')
        except SamplingRejected as exc:
            status = {'missing_source': 404, 'withdrawn_source': 409}.get(exc.reason, 422)
            feedback = rejected_feedback(str(exc), choice, target)
        except (RehearsalClosed, SettingRejected, WithdrawalRejected) as exc:
            status = {RehearsalClosed: 409, SettingRejected: 422, WithdrawalRejected: 404}[type(exc)]
            feedback = rejected_feedback(str(exc), choice, target)
        self._send(status, render_preview(self.application.preview(number), feedback))

    def _follow(self, fields: dict[str, str]) -> None:
        number, target, source = parse_follow_form(fields)
        try:
            self.application.set_follow(number, target, source)
        except FollowCycleRejected as exc:
            feedback = rejected_feedback(str(exc), target=target)
            self._send(422, render_preview(self.application.preview(number), feedback))
            return
        except FollowTargetRejected as exc:
            feedback = rejected_feedback(str(exc), target=target)
            self._send(422, render_preview(self.application.preview(number), feedback))
            return
        except RehearsalClosed as exc:
            feedback = rejected_feedback(str(exc), target=target)
            self._send(409, render_preview(self.application.preview(number), feedback))
            return
        message = '跟色关系已解除。' if source == '' else f'灯位 {target} 已改跟 {source}。'
        self._send(200, render_preview(self.application.preview(number), accepted_feedback(message)))

    def _sample_follow(self, fields: dict[str, str]) -> None:
        number, source, target, observation = parse_follow_sample_form(fields)
        try:
            action = self.application.sample_follow(number, source, target, observation)
        except ObservationStale as exc:
            feedback = rejected_feedback(str(exc), target=target)
            self._send(409, render_preview(self.application.preview(number), feedback))
            return
        except FollowSamplingRejected as exc:
            status = {'withdrawn_source': 409}.get(exc.reason, 422)
            feedback = rejected_feedback(str(exc), target=target)
            self._send(status, render_preview(self.application.preview(number), feedback))
            return
        except RehearsalClosed as exc:
            feedback = rejected_feedback(str(exc), target=target)
            self._send(409, render_preview(self.application.preview(number), feedback))
            return
        feedback = accepted_feedback('跟色取样已受理。', action.action_id, target=target)
        self._send(200, render_preview(self.application.preview(number), feedback))

def serve(application: Application, port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(('127.0.0.1', port), partial(WorkbenchHandler, application=application))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='皮影剧团灯光排练台')
    parser.add_argument('--database', type=Path, required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    seed = commands.add_parser('seed', help='发行三灯样例')
    seed.add_argument('--sample', type=Path, default=Path(__file__).resolve().parents[1] / 'examples' / 'three_lamps.json')
    run = commands.add_parser('serve', help='打开本机环回服务')
    run.add_argument('--port', type=int, default=8000)
    args = parser.parse_args(argv)
    application = build_application(args.database)
    if args.command == 'seed':
        try:
            revision = application.initialize(args.sample)
        except (SceneInputError, PublicationRejected) as exc:
            parser.exit(1, f'{exc}\n')
        print(revision.revision_id)
        return 0
    if not 0 <= args.port <= 65535:
        parser.error('监听端口须在 0–65535 范围内。')
    application.initialize()
    with serve(application, args.port) as server:
        print(f'http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
