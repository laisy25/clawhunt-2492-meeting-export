# 会员空间平台 · 运营辅助 · 会后总结导出（S5-OPS-037）

已生效（effective）会后总结的两个导出接口：内部纪要 Word 与行动项 CSV。代码、迁移、
测试、虚构样例导出文件都在本仓；本机已用真 PostgreSQL 16.9 跑过建表、导出与审计。

```
GET /api/ops/meeting-summaries/{draft_id}/export.docx
GET /api/ops/meeting-summaries/{draft_id}/action-items.csv
```

## 一、导出规则

| 规则 | 落地位置 | 说明 |
| --- | --- | --- |
| 仅 effective 可导出 | `app/services/export_service.py::MeetingSummaryExporter.export` | 其它状态统一 409 `draft_not_effective`，响应里给 `status` 与 `required_status` |
| 内容取最终稿 | 同上 `_final_version()` | 同一 `meeting_id` 链上取 `revision` 最大的 effective 稿；请求老版本也导出最终稿 |
| 姓名还原 | `app/services/legend.py` | `speaker_legend` 把 S1/S2 还原成姓名，正文内联代号一起替换；未登记代号保留并进「待确认问题」 |
| 页眉与水印 | `app/services/docx_writer.py` | 页眉固定「内部纪要，不对外」；`has_confidential=true` 时页眉加 VML 水印「含不公开内容」，对该节每一页生效 |
| 章节顺序 | `app/services/content.py::SECTION_TITLES` | 会议信息、概要、要点、决议、行动项表、对接线索、待确认问题 |
| CSV 兼容 Excel | `app/services/csv_writer.py` | UTF-8 BOM + CRLF，列头：任务、负责人、截止日期、优先级、来源分段 |
| 审计 | `app/services/export_service.py` | 每次导出（含被 409 拒绝）写 `ops_export_audit`；成功记录 sha256、字节数、action_item_count、version_used |

Word 里行动项表固定四列（任务、负责人、截止、优先级），优先级按 高/中/低 输出；
CSV 多一列「来源分段」，对应行动项来自哪个章节。

## 二、目录

```
app/
  main.py              应用装配、/healthz
  api/routes.py        两个导出接口与响应头
  models.py            ops_meeting_summary_draft / ops_export_audit
  db.py                引擎与会话
  config.py            环境变量
  fixtures.py          虚构样例数据（含 S 代号与 speaker_legend）
  services/
    legend.py          代号 → 姓名
    content.py         导出内容模型（姓名、日期、优先级归一）
    docx_writer.py     Word 模板与整页水印
    csv_writer.py      BOM CSV
    export_service.py  门禁 + 最终稿 + 渲染 + 审计
migrations/            Alembic（0001 建两张表）
scripts/
  make_samples.py          生成 samples/ 下三份虚构样例
  render_watermark_png.py  Word → PDF → PNG，逐页校验水印（含同内容对照组）
  http_demo.py             真 uvicorn 真端口跑两个接口与 409
  pg_live_check.py         真 PostgreSQL 16 上 21 项复核
  run_tests.py             跑 pytest 并写 evidence/tests.txt
samples/                虚构样例导出文件（1 份 Word + 1 份 CSV + 1 份非密级 Word）
evidence/               测试输出、真库复核、HTTP 演示、水印截图与逐页校验
```

## 三、环境变量

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `OPS_DATABASE_URL` | 生产必填 | 例 `postgresql+psycopg://ops_app:***@127.0.0.1:5432/ops`；不填则用 `var/` 下的 SQLite 演示库 |
| `OPS_EXPORT_ACTOR_DEFAULT` | 否 | 请求没带 `X-Operator` 时写进审计的操作人，默认 `ops-console` |
| `OPS_DISPLAY_TIMEZONE` | 否 | 库内时间统一 UTC，展示用这个时区，默认 `Asia/Shanghai` |

密钥、连接串只在环境变量里，代码与仓里没有任何账号或客户数据。

本机实测环境（版本取自 `requirements.txt` 与本机 `python -c "import ..."` 输出）：

| 组件 | 本机版本 | 生产建议 |
| --- | --- | --- |
| Python | 3.14.0 | 3.11+ |
| FastAPI | 0.141.1 | 0.115+ |
| SQLAlchemy | 2.1.9 | 2.0+ |
| Alembic | 1.20.1 | 1.13+ |
| python-docx | 1.2.0 | 1.1+ |
| psycopg | 3.3.9 | 3.1+ |
| PostgreSQL | 16.9 | 16 |

## 四、本机运行

```bash
python -m pip install -r requirements.txt
set OPS_DATABASE_URL=sqlite+pysqlite:///./var/ops_meeting.sqlite3   # Windows cmd
python -m app.seed                                                  # 建表 + 灌虚构数据
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/docs` 可直接调两个接口。`app.seed` 会打印各草稿 id：

| 草稿 | 状态 | 用途 |
| --- | --- | --- |
| MS-2026-1203 r1 | effective，含密级 | 带水印的 Word 样例 |
| MS-2026-1126 r2 | effective，最终稿 | 导出内容取最终稿 |
| MS-2026-1126 r1 | effective，旧版本 | 请求它也会导出 r2 |
| MS-2026-1204 r1 | draft | 409 |
| MS-2026-1205 r1 | pending_review | 409 |
| MS-2026-1206 r2 | superseded | 409 |
| MS-2026-1207 r1 | effective 但已软删除 | 404 |

## 五、生产运行（PostgreSQL 16）

```bash
set OPS_DATABASE_URL=postgresql+psycopg://ops_app:***@127.0.0.1:5432/ops
python -m alembic upgrade head
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

本机复核（真 PG 16.9，端口 55621 的临时实例）：

```
OPS_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55621/ops2492
python -m alembic upgrade head
python scripts/pg_live_check.py        # evidence/pg-live.txt：21 项全过
```

## 六、测试与证据

```bash
python -m pytest                 # 75 passed
python scripts/run_tests.py      # 同上，输出写 evidence/tests.txt
python scripts/make_samples.py
python scripts/render_watermark_png.py
python scripts/http_demo.py
python scripts/pg_live_check.py  # 需要 OPS_DATABASE_URL 指向真库
```

`evidence/` 里有什么：

| 文件 | 内容 |
| --- | --- |
| `tests.txt` | `python -m pytest` 完整输出（75 passed） |
| `pg-live.txt` | 真 PostgreSQL 16.9：迁移、jsonb/uuid、CHECK、唯一约束、两接口、审计，21 项 |
| `http-demo.txt` | 真 uvicorn：200/409/404、响应头、CSV 前 3 字节、审计行 |
| `watermark-page1.png`、`watermark-page2.png` | 含密级样例两页截图（150 dpi），每页都有水印 |
| `watermark-detail.png` | 第 2 页水印局部放大 |
| `watermark-pages.txt` | 逐页水印校验（同内容、去掉密级的对照组分数为 0） |
| `sample-confidential.pdf` | Word 导出的 PDF（截图来源） |

水印校验不只看文字抽取：水印是 #C0C0C0 的 WordArt，Word 导出 PDF 时可能把字形转成
矢量路径，所以按颜色统计笔画像素并做形态学腐蚀，再用「同一份内容、仅去掉密级标记」的
对照组证明分数确实来自水印。

## 七、对接点（本单范围外）

- **行动项同步到待办/商机**：不在本单。建议订阅 `ai.draft.effective` 事件，事件体至少带
  `draft_id`、`meeting_id`、`revision`、`org_id`、`site_id`、`effective_at`：

  ```json
  {
    "event": "ai.draft.effective",
    "draft_id": "03656045-f5b2-59eb-9cd7-1c0a23d11885",
    "meeting_id": "a1b2c3d4-0000-4000-8000-000000000001",
    "revision": 2,
    "org_id": "00000000-0000-4000-8000-000000000492",
    "site_id": "00000000-0000-4000-8000-00000000a01",
    "effective_at": "2026-12-03T09:00:00Z"
  }
  ```

  消费方拿到事件后有两种接法，任选其一：

  ```python
  import httpx

  # 接法一：直接调导出接口，落一份 CSV 给对方（内网回环要 trust_env=False，别走系统代理）
  csv_text = httpx.get(
      f"{BASE}/api/ops/meeting-summaries/{event['draft_id']}/action-items.csv",
      headers={"X-Operator": "todo-sync"}, timeout=10, trust_env=False,
  ).content.decode("utf-8-sig")

  # 接法二：复用同一份内容模型，拿结构化行动项（含来源分段）
  from app.services.content import build_payload
  payload = build_payload(draft)            # draft 用本服务的会话按 draft_id 读取
  for item in payload.action_items:         # 任务/负责人/截止/优先级/来源分段
      ...
  ```

  两种接法共用同一处门禁与代号还原，不会出现「导出的人名和推送的人名不一致」。
- **S5-GW（模型网关与 AI 复核队列）**：本单只消费已生效的草稿，不调用模型。若草稿由
  S5-GW 生成，本服务按依赖工单的接口桩处理：`app/fixtures.py` 提供虚构草稿，
  `status/effective_at/revision` 按 S5-GW 的约定字段落库即可，导出侧无需改动。
- **鉴权**：本单按平台约定不实现登录，操作人由网关注入 `X-Operator`，可选 `X-Org-Id`
  做租户过滤（不匹配按 404 处理，不暴露存在性）。接入网关鉴权后这两个头由网关签发。

## 八、验收访问

仓库是公开仓（`laisy25/clawhunt-2492-meeting-export`，默认分支 `main`），可直接 clone 或在
线查看 `evidence/` 下的测试输出、真库复核、HTTP 演示与水印截图（PNG 在 GitHub 上可直接预览）。
需要打包时用 `git archive --format=zip --prefix=clawhunt-2492/ HEAD -o clawhunt-2492-src.zip`，
产物与本 README 列出的文件一一对应。

## 九、样例与边界

`samples/` 下三份文件的数据全部虚构（企业名带「（虚构）」），不对应任何真实个人或企业；
导出文件里不出现客户名称。

含：两个导出接口、Word 模板（页眉/七章/行动项表/整页水印）、CSV（BOM/列头/来源分段）、
代号还原、最终稿选取、审计、Alembic 迁移、75 条测试、样例文件与证据、README。

不含：行动项推送待办/商机、导出历史列表页、批量导出、PDF 导出、Word 模板可视化配置、
真实 S5-GW 联调、Docker 镜像与 CI 配置。验收以接口行为为准，交付后 3 个工作日内免费修缺陷。
