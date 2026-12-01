from html import escape
from urllib.parse import urlencode

from effects.follow import ACTIVE, PAUSED
from record.actions import SAMPLING
from record.recap import RehearsalRecap
from record.receipts import ActionReceipt
from workbench.feedback import SubmissionFeedback
from workbench.forms import sample_choice_fields
from workbench.preview import Preview, PreviewLamp


_STYLE = '''
* { box-sizing: border-box; }
body { margin: 0; background: #f7f3eb; color: #29221f; font: 1rem/1.6 system-ui, sans-serif; }
header { background: #302520; color: #fff5e6; padding: 1rem max(1rem, calc((100% - 70rem)/2)); }
nav { display: flex; gap: 1.2rem; flex-wrap: wrap; }
nav a { color: #ffe1b6; }
main { max-width: 70rem; margin: auto; padding: 1.5rem 1rem 3rem; }
a { color: #763e26; }
form { margin: .65rem 0; }
label { display: inline-block; margin: .25rem .4rem .25rem 0; }
input, select, textarea, button { font: inherit; padding: .35rem .55rem; max-width: 100%; }
textarea { display: block; width: min(100%, 48rem); }
button { background: #733b28; color: white; border: 1px solid #572c1e; border-radius: .3rem; cursor: pointer; }
.table-wrap { overflow-x: auto; }
table { background: #fffaf0; width: 100%; border-collapse: collapse; }
th, td { border-bottom: 1px solid #dccfbd; padding: .65rem; text-align: left; vertical-align: top; }
.chip { display: inline-block; width: 1.25rem; height: 1.25rem; border: 1px solid #786754; border-radius: .2rem; vertical-align: middle; }
.notice { padding: .75rem 1rem; background: #e1efda; border-left: .3rem solid #3a643e; }
.notice[data-status=rejected] { background: #fbe2d6; border-color: #9b3a2a; }
'''


def _url(path: str, **query: object) -> str:
    return escape(path + '?' + urlencode(query))


def _number(value: int | None) -> str:
    return '' if value is None else str(value)


def _page(title: str, content: str) -> str:
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · 皮影剧团灯光排练台</title><style>{_STYLE}</style></head>
<body><header><strong>皮影剧团灯光排练台</strong>
<nav aria-label="主导航"><a href="/scenes/new">发行布景</a><a href="/rehearsals/new">开场与查场</a></nav></header>
<main><h1>{escape(title)}</h1>{content}</main></body></html>'''


def _hidden(name: str, value: str) -> str:
    return f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'


def _error(message: str) -> str:
    if not message:
        return ''
    return f'<p class="notice" data-status="rejected" role="alert">{escape(message)}</p>'


def render_error(message: str) -> str:
    return _page('请求未完成', _error(message))


def render_scene_input(error: str = '', fields: dict[str, str] | None = None, revision_id: int | None = None) -> str:
    fields = fields or {}
    issued = ''
    if revision_id is not None:
        opening = _url('/rehearsals/new', revision_id=revision_id)
        issued = (f'<p id="scene-output" class="notice" data-revision="{revision_id}">'
                  f'已发行第 {revision_id} 版。<a href="{opening}">按此版开场</a></p>')
    name = escape(fields.get('name', ''))
    palette = escape(fields.get('palette', ''))
    lamps = escape(fields.get('lamps', ''))
    return _page('发行布景', f'''{issued}{_error(error)}
<form id="publish-scene" action="/scenes/publish" method="post">
<label for="scene-name">布景名称</label><input id="scene-name" name="name" required maxlength="120" value="{name}">
<p><label for="palette">具名色样，每行填写标识 | 名称 | #RRGGBB</label></p>
<textarea id="palette" name="palette" rows="5" required placeholder="white | 白 | #f5eee0">\n{palette}</textarea>
<p><label for="lamps">灯位，每行填写标识 | 名称 | 底色 | 空格分隔的可用色</label></p>
<textarea id="lamps" name="lamps" rows="5" required placeholder="A | 左幕 | white | white red">\n{lamps}</textarea>
<p><button type="submit">发行固定版</button></p></form>''')


def render_opening(revision_id: str = '', error: str = '', number: str = '') -> str:
    return _page('开场与查场', f'''{_error(error)}
<form id="open-rehearsal" action="/rehearsals/open" method="post">
<label>发行号 <input type="number" min="1" name="revision_id" value="{escape(revision_id)}" required></label>
<label>场号 <input name="rehearsal" value="{escape(number)}" maxlength="64" required></label>
<button type="submit">开场</button></form>
<form id="find-rehearsal" action="/preview" method="get">
<label>已有场号 <input name="rehearsal" maxlength="64" required></label>
<button type="submit">查看校样</button></form>''')


def _receipt_link(rehearsal: str, action_id: int | None, empty_label: str) -> str:
    if action_id is None:
        return empty_label
    return f'<a href="{_url("/receipt", rehearsal=rehearsal, action_id=action_id)}">#{action_id}</a>'


def _render_feedback(feedback: SubmissionFeedback, rehearsal: str) -> str:
    choice = feedback.choice
    chosen_id = None if choice is None else choice.source_action_id
    detail = ''
    if choice is not None:
        detail = (f'原选择 #{choice.source_action_id}，目标灯 {escape(feedback.target or "")}。')
    receipt = _receipt_link(rehearsal, feedback.receipt_id, '')
    role = 'alert' if feedback.status == 'rejected' else 'status'
    return (f'<p id="feedback" class="notice" role="{role}" data-status="{feedback.status}" '
            f'data-receipt="{_number(feedback.receipt_id)}" data-choice="{_number(chosen_id)}" '
            f'data-target="{escape(feedback.target or "")}">{detail}{escape(feedback.message)} {receipt}</p>')


def _follow_form(view: Preview, lamp: PreviewLamp) -> str:
    key = escape(lamp.lamp)
    scope = _hidden('rehearsal', view.rehearsal)
    options = ['<option value="">（不跟色）</option>']
    for item in view.lamps:
        if item.lamp == lamp.lamp:
            continue
        selected = ' selected' if lamp.follow_source == item.lamp else ''
        options.append(
            f'<option value="{escape(item.lamp)}"{selected}>{escape(item.label)}（{escape(item.lamp)}）</option>'
        )
    return (f'<form id="follow-{key}" action="/follow" method="post">{scope}'
            f'{_hidden("target", lamp.lamp)}'
            f'<label>跟色来源 <select name="source">{"".join(options)}</select></label>'
            f'<button type="submit">设置跟色</button></form>')


def _follow_sample_form(view: Preview, lamp: PreviewLamp) -> str:
    if lamp.follow_state not in (ACTIVE, PAUSED) or not lamp.observation or lamp.action_id is None:
        return ''
    key = escape(lamp.lamp)
    scope = _hidden('rehearsal', view.rehearsal)
    targets = ''.join(f'<option value="{escape(item.lamp)}">{escape(item.label)}（{escape(item.lamp)}）</option>'
                      for item in view.lamps)
    return (f'<form id="sample-follow-{key}" action="/sample-follow" method="post">{scope}'
            f'{_hidden("source", lamp.lamp)}{_hidden("observation", lamp.observation)}'
            f'<label>按所见跟色取样给 <select name="target">{targets}</select></label>'
            f'<button type="submit">跟色取样</button></form>')


def _lamp_forms(view: Preview, lamp: PreviewLamp) -> str:
    key = escape(lamp.lamp)
    scope = _hidden('rehearsal', view.rehearsal)
    options = ''.join(
        f'<option value="{escape(color.key)}"{" selected" if color.key == lamp.color.key else ""}>'
        f'{escape(color.label)}（{escape(color.key)}）</option>' for color in lamp.allowed
    )
    forms = [f'''<form id="set-{key}" action="/set" method="post">{scope}{_hidden('lamp', lamp.lamp)}
<label>设色 <select name="color">{options}</select></label><button type="submit">试色</button></form>''']
    if lamp.choice is not None:
        fields = ''.join(_hidden(name, value) for name, value in sample_choice_fields(lamp.choice).items())
        targets = ''.join(f'<option value="{escape(item.lamp)}">{escape(item.label)}（{escape(item.lamp)}）</option>'
                          for item in view.lamps)
        forms.append(f'''<form id="sample-{key}" action="/sample" method="post">{fields}
<label>从 #{lamp.choice.source_action_id} 取样给 <select name="target">{targets}</select></label>
<button type="submit">取样</button></form>''')
        forms.append(f'''<form id="withdraw-{key}" action="/withdraw" method="post">{scope}
{_hidden('action_id', str(lamp.action_id))}<button type="submit">撤下 #{lamp.action_id}</button></form>''')
    forms.append(_follow_form(view, lamp))
    follow_sample = _follow_sample_form(view, lamp)
    if follow_sample:
        forms.append(follow_sample)
    return ''.join(forms)


def _effect_row(
    rehearsal: str, lamp: str, label: str, color: str, color_label: str, rgb: str,
    action_id: int | None, source_action_id: int | None, forms: str | None = None,
    follow_state: str = 'ordinary', follow_path: str = '',
) -> str:
    action = _receipt_link(rehearsal, action_id, '底色')
    source = _receipt_link(rehearsal, source_action_id, '无')
    operations = '' if forms is None else f'<td>{forms}</td>'
    return (f'<tr data-lamp="{escape(lamp)}" data-color="{escape(color)}" data-rgb="{escape(rgb)}" '
            f'data-action="{_number(action_id)}" data-source="{_number(source_action_id)}" '
            f'data-follow-state="{escape(follow_state)}" data-follow-path="{escape(follow_path)}">'
            f'<th scope="row">{escape(label)}（{escape(lamp)}）</th>'
            f'<td><span class="chip" aria-hidden="true" style="background:{escape(rgb)}"></span> '
            f'{escape(color_label)}（{escape(color)}）</td><td>{action}</td><td>{source}</td>{operations}</tr>')


def _effect_table(rows: str, writable: bool = False) -> str:
    operation = '<th scope="col">试色操作</th>' if writable else ''
    return (f'<div class="table-wrap"><table><thead><tr><th scope="col">灯位</th>'
            '<th scope="col">当前色样</th><th scope="col">动作原号</th><th scope="col">直接来源</th>'
            f'{operation}</tr></thead><tbody>{rows}</tbody></table></div>')


def render_preview(view: Preview, feedback: SubmissionFeedback | None = None) -> str:
    notice = '' if feedback is None else _render_feedback(feedback, view.rehearsal)
    rows = ''.join(_effect_row(
        view.rehearsal, lamp.lamp, lamp.label, lamp.color.key, lamp.color.label, lamp.color.rgb,
        lamp.action_id, lamp.source_action_id, None if view.closed else _lamp_forms(view, lamp),
        lamp.follow_state, lamp.follow_path,
    ) for lamp in view.lamps)
    refresh = _url('/preview', rehearsal=view.rehearsal)
    if view.closed:
        recap = _url('/recap', rehearsal=view.rehearsal)
        close = f'<p><a href="{recap}">领取收场单</a></p>'
    else:
        scope = _hidden('rehearsal', view.rehearsal)
        close = f'<form id="close" action="/close" method="post">{scope}<button type="submit">收场</button></form>'
    state = 'closed' if view.closed else 'open'
    return _page(f'排练 {view.rehearsal}', f'''{notice}
<section id="preview" data-rehearsal="{escape(view.rehearsal)}" data-revision="{view.revision_id}"
 data-state="{state}" data-action-count="{view.action_count}">
<p>{escape(view.scene_name)} · 第 {view.revision_id} 版 · {'已收场' if view.closed else '在排'} · 正式动作 {view.action_count} 笔
 <a href="{refresh}">刷新校样</a></p>
{_effect_table(rows, not view.closed)}
<form id="lookup" action="/receipt" method="get">{_hidden('rehearsal', view.rehearsal)}
<label>动作原号 <input type="number" min="1" name="action_id" required></label><button type="submit">查领</button></form>
{close}</section>''')


def render_receipt(receipt: ActionReceipt) -> str:
    action = receipt.action
    status = 'withdrawn' if receipt.withdrawn else 'effective'
    origin = _receipt_link(action.rehearsal, action.source_action_id, '无')
    preview = _url('/preview', rehearsal=action.rehearsal)
    follow_path = '' if action.follow_path is None else action.follow_path
    return _page(f'动作 #{action.action_id}', f'''
<dl id="receipt" data-action="{action.action_id}" data-order="{action.sequence}" data-kind="{escape(action.kind)}"
 data-lamp="{escape(action.lamp)}" data-color="{escape(action.color)}" data-source="{_number(action.source_action_id)}"
 data-follow-path="{escape(follow_path)}" data-state="{status}">
<dt>排练</dt><dd>{escape(action.rehearsal)}</dd><dt>受理序</dt><dd>{action.sequence}</dd>
<dt>动作</dt><dd>{'取样' if action.kind == SAMPLING else '人工设色'}</dd>
<dt>灯位</dt><dd>{escape(action.lamp)}</dd><dt>色样</dt><dd>{escape(action.color)}</dd>
<dt>直接来源</dt><dd>{origin}</dd><dt>当前状态</dt><dd>{'已撤销' if receipt.withdrawn else '有效'}</dd>
</dl><p><a href="{preview}">返回校样</a></p>''')


def render_recap(recap: RehearsalRecap) -> str:
    rows = ''.join(_effect_row(
        recap.rehearsal, lamp.lamp, lamp.label, lamp.color, lamp.color_label, lamp.rgb,
        lamp.action_id, lamp.source_action_id, None, lamp.follow_state, lamp.follow_path,
    ) for lamp in recap.lamps)
    preview = _url('/preview', rehearsal=recap.rehearsal)
    return _page(f'排练 {recap.rehearsal} 收场单', f'''
<section id="recap" data-rehearsal="{escape(recap.rehearsal)}" data-revision="{recap.revision_id}"
 data-action-count="{recap.action_count}"><p>{escape(recap.scene_name)} · 第 {recap.revision_id} 版 · 正式动作 {recap.action_count} 笔</p>
{_effect_table(rows)}<p><a href="{preview}">查看收场校样</a></p></section>''')
