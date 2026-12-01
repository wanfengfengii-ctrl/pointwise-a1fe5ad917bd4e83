# 皮影剧团灯光排练台

舞美发行附有灯位、底色和可用色的布景版。灯光师在浏览器试色、取样和撤下试色。领班用动作原号核对每笔取样，收场后按场号复领固定灯效。应用使用 Python 3.11 标准库、SQLite 和服务端 HTML/CSS，监听本机环回地址。

## 运行

```sh
python3 -B -m workbench.http --database /tmp/shadow-rehearsal.sqlite3 seed
python3 -B -m workbench.http --database /tmp/shadow-rehearsal.sqlite3 serve --port 8000
```

访问终端打印的地址。`seed` 打印三灯样例的发行号。也可以直接启动服务，再使用页面上的「发行布景」录入纸表。开场输入发行号及未使用的场号。数据库路径的父目录须已存在。`serve` 初始化表结构，`seed` 显式导入样例。同一库再次执行 `seed` 返回原发行号，人工新增的发行版、排练及动作保留。需要修改样例配置时，可通过正常发行另建版本。

```sh
python3 -B check_project.py
python3 -B -m examples.demo
```

`check_project.py` 由运行平台物化。直接使用 unittest 时可运行 `python3 -B -m unittest discover -s tests -t . -v`。演示用临时库启动环回 HTTP，从实际页面提交表单，打印当前灯效及按原号查回的出处。业务断言失败时退出码非零。

## 工作流程

1. 舞美在发行页面录入布景名称、色样行和灯位行。色样行格式为 `标识 | 名称 | #RRGGBB`，灯位行格式为 `标识 | 名称 | 底色标识 | 空格分隔的可用色标识`。
2. 发行成功后记录返回的发行号。无效修订不会替换前版。
3. 灯光师按发行号输入新场号开场，从页面查看该版底色。后续发行同名新版可供其他排练使用。
4. 在 A 灯试红，记下页面反馈中的动作原号。从 A 的试色给 B 取样，再从 B 的试色给 C 取样。
5. 保留一张有 B 原试色的校样。人工把 B 设为同样的红色。通过旧表单取样时，仍按它原先选中的试色裁决。
6. 撤下 A 的试色。此时依赖 A 的取样失效，B 的人工设色维持有效。旧 B 试色已失效时，提交旧表单会显示拒因及当前校样。从新校样选择 B 的人工色仍可取样。
7. 领班按动作原号核查当时使用的直接来源，确认当前灯效后收场。
8. 重启服务后按原场号复领收场单和动作。已收场的页面只读，收场前保留的写入表单也无法写入。

## HTTP 接口

写入请求使用 `application/x-www-form-urlencoded`。灯位、色样标识使用 1–40 个 ASCII 字母、数字、下划线或短横线。场号同一规则，最多 64 字符。发行号和动作原号使用正整数。

| 请求 | 参数 | 正常返回 |
| --- | --- | --- |
| `GET /` 或 `GET /rehearsals/new` | 无 | 开场及重读校样入口 |
| `GET /scenes/new` | 无 | 布景录入表单 |
| `POST /scenes/publish` | `name`, `palette`, `lamps` | 201，固定发行号 |
| `POST /rehearsals/open` | `rehearsal`, `revision_id` | 303，定位到新场校样 |
| `GET /preview` | `rehearsal` | 200，当前或收场校样 |
| `POST /set` | `rehearsal`, `lamp`, `color` | 200，原号及更新校样 |
| `POST /sample` | `rehearsal`, `target`, `source_action_id` | 200，原号及更新校样 |
| `POST /withdraw` | `rehearsal`, `action_id` | 200，撤销反馈及更新校样 |
| `GET /receipt` | `rehearsal`, `action_id` | 200，原动作、直接来源及当前状态 |
| `POST /close` | `rehearsal` | 200，固定收场单，再次提交可复领 |
| `GET /recap` | `rehearsal` | 200，固定收场单 |

字段解析失败返回 400。未知排练或未知、跨场原号返回 404。重用场号、取样来源已撤销、收场后写入、未收场时查收场单返回 409。发行校验失败、未知开场版或目标灯位和色样不适用返回 422。有效请求中的业务拒绝不产生成功动作原号。排练存在时，设色、取样、撤销的业务反馈与当前校样一起显示。校样可通过页面链接以 GET 刷新。

## 灯效和出处

一场排练只读取开场时绑定的布景版。正式动作有唯一原号及场内受理序，人工设色无父来源，取样固定引用同场较早的直接来源。受理时检查其效力及目标灯对具名色样的许可。对固定版、动作序列和撤销事实按受理序计算灯效。已撤动作及以失效动作为来源的后继均失效，各灯显示最后一个仍有效的动作，无有效动作则显示底色。再次撤下已失效动作维持原状。覆盖改变显示，旧动作可以继续有效。相同 RGB 或相同具名色的多次设色仍各有原号。

`Application` 提供 `publish`、`open_session`、`preview`、`set_color`、`sample`、`withdraw`、`lookup`、`close_session` 和 `recap`。`scene.intake` 提供发行输入解析。`effects.projection.project_effects` 可直接用固定版、场内有序动作及撤销事实计算结果。HTTP 校样、按号查领与收场共用该计算。收场事务同时保存每灯色样、显示值、原动作和直接来源并关闭写入。
