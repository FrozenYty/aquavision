# 接口约定

> 本文为 `api-contract-en.md` 的中文对照版，以英文版为准。
> 同步于：2026-11-03

> 维护人：@Gtechson · 重审时机：接口或字段变化时

## 一、总则

- 基础路径 `/api`，所有接口返回 JSON。
- 方法遵循 REST：`GET` 读、`POST` 建或执行动作、`PATCH` 改、`DELETE` 删。
- 字段名在 JSON 与数据库中都使用 `snake_case`。
- 除特别说明，标识符都是整数（`BIGINT`）。

## 二、响应封装

无论成功失败，响应都是这个结构：

```json
{ "code": 0, "message": "ok", "data": { }, "request_id": "req-7f3a" }
```

- `code`——成功为 `0`，非 0 表示失败。
- `message`——中文、可直接展示给用户。
- `data`——载荷，失败时为 `null`。
- `request_id`——每个响应都带，服务端日志里同值。

## 三、错误码

| 段位 | 含义 | 示例 |
|---|---|---|
| `400xx` | 请求不合法 | `40001` 缺少参数；`40002` 参数不合法 |
| `401xx` | 未认证 | `40101` 令牌过期；`40102` 未登录 |
| `403xx` | 无权限 | `40301` 角色无权访问 |
| `404xx` | 不存在 | `40401` 帧不存在 |
| `409xx` | 状态冲突 | `40901` 任务已在运行 |
| `500xx` | 服务端错误 | `50001` 内部错误 |
| `501xx` | 已挂载但尚未实现 | `50100` 接口尚未实现 |

不许直接抛 500 加堆栈，一律包装成 `50001`，细节写日志。

## 四、认证

`POST /api/auth/login` 返回 JWT，后续请求带 `Authorization: Bearer <token>`。

登录响应同时设置 **HttpOnly 的 `av_token` cookie**。安全方法（`GET`、`HEAD`）可以通过该 cookie 出示 token，页面自己的 `<img src>` 和 CSS 背景图无法加请求头，正是靠它获得 `GET /api/frames/{frame_id}/image` 的授权。会改变状态的请求不能只靠 cookie 通过，仍须带请求头，因此跨站表单提交无法借 cookie 生效。token 从不出现在查询字符串里。

- 令牌有效期 8 小时，本项目不做刷新令牌。
- 角色：`observer`、`analyst`、`algo`、`admin`。
- 权限在服务端校验，前端隐藏菜单只是展示层。

## 五、分页与时间

```
GET /api/frames?page=1&size=24&site=A3&start=2026-11-01&end=2026-11-03
```

```json
{ "items": [], "total": 412, "page": 1, "size": 24 }
```

- `size` 默认 24，最大 100。
- 时间一律 ISO 8601 带时区，库内存 UTC，展示转本地。
- 日期筛选用 `start` 与 `end`，两端都含，按服务端时区解释。不叫 `from` 与 `to`，是因为 `from` 是 Python 保留字，而这个参数名会出现在生成的 OpenAPI 文档里。

## 六、REST 接口

每条路由标注它服务的需求，优先级继承 SRS 表 3-1。于是范围问题去 SRS 里查，不在这里数行数：
**路由数量是结果，不是指标。**

| 方法 | 路径 | 用途 | 需求 | 优先级 |
|---|---|---|---|---|
| POST | `/api/auth/login` | 获取令牌 | FR-M1-01 | P0 |
| GET | `/api/auth/me` | 当前用户与角色 | FR-M1-01 | P0 |
| GET | `/api/users` | 账号列表 | FR-M1-03 | P1 |
| POST | `/api/users` | 新建账号 | FR-M1-03 | P1 |
| POST | `/api/users/{id}/status` | 停用或恢复账号 | FR-M1-03 | P1 |
| POST | `/api/users/{id}/reset-password` | 重置密码 | FR-M1-03 | P1 |
| GET | `/api/logs` | 操作日志 | FR-M1-04 | P1 |
| GET | `/api/cameras` | 枚举可用摄像头 | FR-M2-01 | P0 |
| POST | `/api/capture/sessions` | 开一次采集会话 | FR-M2-01 | P0 |
| GET | `/api/capture/sessions` | 采集会话列表 | FR-M2-04 | P1 |
| POST | `/api/capture/sessions/{id}/frames` | 抓一帧 | FR-M2-01 | P0 |
| POST | `/api/capture/sessions/{id}/close` | 关闭会话 | FR-M2-01 | P0 |
| GET | `/api/frames` | 查询帧 | FR-M2-04 | P1 |
| GET | `/api/stats/quality` | 质量拦截率 | FR-M2-03 | P0 |
| POST | `/api/detect/frames/{frame_id}` | 单帧识别 | FR-M3-01 | P0 |
| POST | `/api/detect/batches` | 发起批量任务 | FR-M3-02 | P0 |
| GET | `/api/tasks` | 识别任务列表 | FR-M3-02 | P0 |
| GET | `/api/tasks/{task_id}` | 任务进度 | FR-M3-02 | P0 |
| POST | `/api/tasks/{id}/cancel` | 取消任务 | FR-M3-02 | P0 |
| POST | `/api/tasks/{id}/retry` | 重试失败任务 | FR-M3-02 | P0 |
| GET | `/api/frames/{frame_id}` | 帧详情 | FR-M3-04 | P0 |
| GET | `/api/frames/{frame_id}/image` | 单帧的存量 JPEG | FR-M3-04 | P0 |
| GET | `/api/frames/{frame_id}/objects` | 检测框 | FR-M3-04 | P0 |
| POST | `/api/review/frames/{frame_id}` | 提交复核 | FR-M4-01 | P0 |
| GET | `/api/review/frames/{frame_id}/versions` | 复核版本历史 | FR-M4-02 | P1 |
| POST | `/api/review/frames/{frame_id}/rollback` | 回滚到某个复核版本 | FR-M4-02 | P1 |
| GET | `/api/hard-samples` | 难例池 | FR-M4-03 | P1 |
| DELETE | `/api/hard-samples/{frame_id}` | 移出难例池 | FR-M4-03 | P1 |
| POST | `/api/feedback/false-positive` | 把检测框标为误报，并把裁图留作负样本候选 | FR-M4-03 | P1 |
| GET | `/api/datasets` | 数据集快照 | FR-M4-04 | P1 |
| POST | `/api/datasets` | 导出数据集快照 | FR-M4-04 | P1 |
| GET | `/api/stats/corrections` | 复核修正分布 | FR-M4-02 | P1 |
| GET | `/api/stats/species` | 物种组成统计 | FR-M5-01 | P1 |
| GET | `/api/stats/sites` | 点位分布：日×点位热力图与排名 | FR-M5-02 | P1 |
| GET | `/api/stats/trend` | 每日采集量 | FR-M5-03 | P2 |
| GET | `/api/reports/preview` | 按周期预览报告数字 | FR-M5-04 | P1 |
| GET | `/api/reports` | 报告历史 | FR-M5-04 | P1 |
| POST | `/api/reports` | 生成报告 | FR-M5-04 | P1 |
| GET | `/api/reports/{report_code}/file` | 下载已生成的报告（Markdown） | FR-M5-04 | P1 |
| GET | `/api/models` | 模型版本列表 | FR-M6-01 | P0 |
| POST | `/api/models/{id}/activate` | 切换线上模型 | FR-M6-02 | P1 |
| GET | `/api/experiments` | 训练实验列表 | FR-M6-03 | P0 |
| POST | `/api/compare/frames/{frame_id}` | 同一帧跑基线与改进模型 | FR-M6-03 | P0 |
| GET | `/api/species` | 物种字典与阈值 | FR-M6-04 | P0 |
| PATCH | `/api/species/{class_code}` | 修改分类别阈值 | FR-M6-04 | P0 |
| GET | `/api/params` | 系统参数 | FR-M7-01 | P1 |
| PATCH | `/api/params` | 修改系统参数 | FR-M7-01 | P1 |
| POST | `/api/demo/reset` | 为演练重置业务数据 | FR-M7-01 | P1 |
| GET | `/api/monitor` | 运行监控 | FR-M8-01 | P1 |
| POST | `/api/rig/connect` | BLE 失败后请求重新连接装置 | FR-M2-01 | P1 |
| POST | `/api/rig/disconnect` | 主动断开 BLE 装置链路；之后可再次连接 | FR-M2-01 | P1 |
| POST | `/api/rig/ready` | 网页拍照展示后让装置面板回到待机 | FR-M2-01 | P1 |
| GET | `/api/messages` | 站内消息 | FR-M8-02 | P2 |
| POST | `/api/messages/{id}/read` | 标记消息已读 | FR-M8-02 | P2 |

`GET /api/stats/sites` 与其他统计接口使用同一 `days` 窗口与 `basis` 口径，在一个载荷里返回
`{ basis, days, dates, sites, matrix, total }`：`dates` 为本地日历日（由旧到新），`matrix` 给出
有数据日的 `{ point_code, date, count }`，`sites` 为 `{ point_code, count, share }` 排名，且数值
等于矩阵按点位求和——因此热力图与排名不可能不一致（FR-M5-02、AC-20）。窗口内无目标框时返回
`total: 0` 与空的 `sites`、`matrix`，页面据此显示空状态，而不是一张空白图。

### 帧对象

```json
{
  "frame_id": "20261103T193012-0042",
  "image_url": "/api/frames/20261103T193012-0042/image",
  "session_id": "s-a3-001",
  "point_code": "A3",
  "captured_at": "2026-11-03T19:30:12.418+08:00",
  "quality": { "score": 66, "verdict": "ok" },
  "is_retake": false,
  "width": 1920, "height": 1080
}
```

`image_url` 是存量 JPEG 的路径，不是完整主机地址：`GET /api/frames/{frame_id}/image` 以
`Content-Type: image/jpeg` 返回这些字节。`GET /api/frames`（列表）与 `GET /api/frames/{frame_id}`
（详情）返回同一个帧对象，因此两处载荷都带这个字段，页面无论由哪个主机提供都能渲染出图片。

总分背后的三个分项——清晰度、亮度、色偏——由
`POST /api/capture/sessions/{id}/frames` 放在 `quality_components` 里返回，**不入库**：帧表只留总分与判定，
那才是后续每一步实际读的东西。分项是拍摄当下的诊断量，不是图像的属性。

**输入上限（`P3-26`）。** `POST /api/capture/sessions/{id}/frames` 对下列每种情况都回 `40002` 并点名上限：请求体超过 8 MiB（按 `Content-Length` 在解析请求体之前判断）、解码后的帧超过 4 MiB、图像宽或高超过 1920×1080（SRS 声明的采集链路）、点位编号或会话编号不是普通名字（只能是字母、数字、`_`、`-`，不含 `..` 与路径分隔符——两者都会进入落盘文件的路径）。这些数字只在 `server/app/routers/capture.py` 里声明一次。

### 检测框

```json
{
  "object_id": 10231,
  "class_code": "holothurian",
  "confidence": 0.87,
  "x": 0.41, "y": 0.52, "w": 0.12, "h": 0.09,
  "is_manual": 0,
  "review_status": 0
}
```

坐标归一化到 `0..1`，相对整幅图像，原点在左上角。

- `object_id` —— `detect_object` 主键；复核页要能稳定地指向某个框。
- `is_manual` —— `0` 自动识别，`1` 复核时人工补画。
- `review_status` —— `0` 待复核，`1` 已确认，`2` 已修改，`3` 已驳回。

### 批量任务

```
POST /api/detect/batches
{ "asset_count": 100 }                    // 自动：队列里接下来 100 个合格帧
{ "frame_ids": ["20261103T193012-0042", "20261103T193015-0043"] }   // 选择：正好这些帧
```

请求体两种形式二选一。`asset_count` 向队列要这么多帧：服务端取尚未识别、质量门禁放行的帧，跳过已被其他任务占用的帧，按队列顺序走。`frame_ids` 逐帧点名——图像浏览器的复选框发的是它——任务的工作清单就正好是这份列表，按给定顺序，重复的只留一次。`frame_ids` 旁边可以带 `asset_count`（浏览器顺手带上计数）；有选择时，任务记录的数量是**实际分到的帧数**，不是请求里写的数。两者都没有的请求体回 `40001`。

选择是全有或全无：列表里每一帧都要过自动形式同样的队列规则，未知的、被质量门禁拒绝的（`quality_flag = 1`）、已经识别过的、已被其他任务占用的，只要有一帧就整单回 `40002`，消息点名该帧与原因。空列表同样回 `40002`。选择不会被悄悄缩小：操作员勾的就是这些帧，跑成另一组帧就是另一个任务。

### 复核提交

```
POST /api/review/frames/{frame_id}
{ "objects": [ <检测框> ], "note": "礁石误判为海参，已删除" }

→ { "version_no": 2, "object_count": 11, "hard_sample": true }
```

请求体提交**整份修正后的框集合**，不是增量差异：复核画布才是准，差异还要跟一个可能已经变过的版本合并。
`hard_sample` 表示这一帧是否进入了难例池（FR-M4-03）。

请求里的每个框包含 `object_id`（可选，复核中人工补画的框省略）、`class_code`、`confidence`、`x`、`y`、`w`、`h`；`is_manual` 与 `review_status` 由服务端决定，不从请求读取。响应还会带回 `frame_id`、`rejected`（本次复核去掉的框数）、`added`（人工补画的框数）与请求里的 `note`。

### 复核版本与回滚

```
GET /api/review/frames/{frame_id}/versions

→ {
  "frame_id": "20261103T193012-0042",
  "items": [
    {
      "log_id": 87,
      "action": "submit",
      "created_at": "2026-11-03T19:34:10+00:00",
      "author": "高天翔",
      "before_count": 12,
      "after_count": 11
    }
  ]
}
```

`items` 按时间倒序，每条对应一次 `submit` 或 `rollback`。`before_count` 与 `after_count` 从该条记录保存的框列表解析，不由当前框重新计算：`before_count` 统计当时库里的全部框（此前已驳回的也算），`after_count` 统计该次操作后保留的集合。`author` 是显示名，只有自动动作写入的记录为 `null`。没有复核记录的帧返回空的 `items`；帧不存在返回 `40401`。

```
POST /api/review/frames/{frame_id}/rollback
{ "log_id": 87 }

→ { "log_id": 87, "frame_id": "20261103T193012-0042", "version_no": 4, "object_count": 11,
    "hard_sample": true, "rejected": 2, "added": 1 }
```

回滚把该条记录 `after_value` 里的框集合恢复为一个**新版本**，历史永不删除或改写。帧里存在、但目标集合里没有的框标记为 `review_status = 3`（已驳回）而不是删除；目标集合里、当前没有对应行的框以人工框补入，`review_status = 2`。回滚本身会向时间线追加一条 `rollback` 记录，带自己的前后框列表；响应与复核提交一致，另加它回滚到的 `log_id`。角色与提交相同（`analyst`、`algo`、`admin`）；读取时间线对所有已登录用户开放。不存在的 `log_id` 返回 `40401`；属于另一帧的 `log_id`，或目标集合与当前集合相同时返回 `40901`，且不写入任何记录。

### 误报反馈

```
POST /api/feedback/false-positive
{ "frame_id": "20261103T193012-0042", "object_id": 4711, "class_code": "strongylocentrotus",
  "reason": "缸门合页，不是海胆" }

→ { "frame_id": "20261103T193012-0042", "object_id": 4711, "class_code": "strongylocentrotus",
    "review_status": 3, "candidate": "negatives/false-positive/20261103T193012-0042/4711.jpg",
    "already": false }
```

这是操作员对某一个检测框的判断。框**不会被删除**：`review_status` 置为 `3`，也就是复核移除时写的同一个“已拒绝”状态，于是它退出按已复核口径统计的计数和难例池，同时保留可查。裁图是框本身再向四边各外扩其长边的百分之十、并裁到画面之内，写进 `data/negatives/false-positive/<frame_id>/<object_id>.jpg`，同名的 `.json` 附带原因、框、源图与提交人；`candidate` 就是相对数据根目录的这条路。对已经标为误报的框重复提交，返回同样的内容并带 `already: true`，不重复落盘。帧或框不存在返回 `40401`；框不属于该帧、`class_code` 与框不符、原因为空，返回 `40002`。任何已登录用户都可以提交；控件在采集页上。

### 数据集快照

```json
{
  "dataset_id": 3,
  "snapshot_name": "DS-V3",
  "split_ratio": "7:2:1",
  "seed": 42,
  "frame_count": 7782,
  "status": "ready",
  "created_at": "2026-11-06T15:40:00+00:00"
}
```

`status` 取 `building`、`ready` 或 `archived`。帧级归属存在 `dataset_item` 里，不放进响应——七千帧不是载荷。列表与导出响应还会带上 `splits`（各集合的帧数）；导出响应另有 `groups` 与 `manifest_path`。

### 巡检报告

生成时可携带返回的 `preview_token`；数字、周期、口径或模型改变时返回 40901，不写入报告，页面刷新预览后才允许重试。

`GET /api/reports/preview` 接受与生成相同的周期和 `basis`，要求登录，返回 `{ preview_token, period_start, period_end, basis, model_version, figures: { frames, rejected, rate, species: [{ name, count, share }] } }`。预览复用生成查询，不写入文件或历史记录。

`POST /api/reports` 的 `period_start`、`period_end` 接受 `YYYY-MM-DD` 日期（按 `AV_TIMEZONE` 解释为完整日，首尾包含），也兼容带偏移的 ISO 时间戳（精确时刻）。响应仍返回带偏移的时间戳。按精确时刻给周期时，下界包含、上界不包含——与仪表盘统计所用的半开区间一致；按完整日给周期时，两天都包含。

`GET /api/reports` 返回报告档案，最新的在前。除 `page`、`size` 外接受四个可选筛选条件，可叠加：`from`、`to`（`YYYY-MM-DD`，按 `AV_TIMEZONE` 解释为完整日，首尾包含）筛出统计周期与该范围**有重叠**的报告——`period_end` 不早于 `from` 当日零点，且 `period_start` 不晚于 `to` 当日结束；`template`（`standard` 或 `brief`）与 `basis`（`reviewed` 或 `raw`）。`total` 是筛选后集合的条数，不是整个档案的条数，`page`/`size` 在该集合上翻页。重叠判断基于存储的 UTC 时刻，因此周期刚过本地零点的报告仍属于它自己的作业日；页面据此只发送操作者选定的条件，不再取回全部页再在浏览器里过滤。

```json
{
  "report_id": 12,
  "report_code": "RP261106-001",
  "period_start": "2026-11-01T00:00:00+08:00",
  "period_end": "2026-11-30T23:59:59+08:00",
  "template": "standard",
  "basis": "reviewed",
  "model_version_id": 3,
  "status": "ready",
  "error_msg": null,
  "file_path": "reports/RP261106-001.md",
  "created_at": "2026-11-06T15:41:00+00:00"
}
```

`GET /api/reports/{report_code}/file` 直接把已存储的 Markdown 作为下载返回：`text/markdown`，`Content-Disposition: attachment`，文件名为 `<report_code>.md`。返回文档而不是重新生成，下载到的报告才正是核对过数字的那一份；它也是唯一不使用 §2 中 JSON 信封的接口。`status` 不是 `ready` 的报告没有文档：`generating` 返回 `40901`（文件正在写入，请稍后重试），`failed` 返回 `40401` 并在消息中给出记录的 `error_msg`。未知编号返回 `40401`；`file_path` 的记录若落在数据目录之外，一律拒绝并返回 `40401`，不会照原样发送；磁盘上文件缺失同样返回 `40401`，而不是服务器错误。

### 同帧对比（基线与改进）

`POST /api/compare/frames/{frame_id}` 在同一张已入库的帧上跑两个已注册的 `model_version` 行：进程启动时加载的在线基线，以及请求点名的改进版本。它不写库——对比是一次观察，不是一组结果——一次返回两组框：

```json
{
  "frame_id": "20261103T193012-0042",
  "conf_threshold": 0.5,
  "baseline": {
    "model_version_id": 1, "version_name": "v8n-E0-exploratory",
    "map50": 0.77, "fps": 42.0, "latency_ms": 312,
    "boxes": [
      { "class_code": "holothurian", "confidence": 0.91, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18 }
    ],
    "counts": { "holothurian": 1 }
  },
  "improved": {
    "model_version_id": 3, "version_name": "v8n-E1",
    "map50": 0.83, "fps": 39.0, "latency_ms": 289,
    "boxes": [
      { "class_code": "holothurian", "confidence": 0.93, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18 }
    ],
    "counts": { "holothurian": 1 }
  }
}
```

请求体是 `{ "improved_model_id": 3 }`。只有在恰好登记了一个非基线版本时才可以省略；一个都没有时返回 `50100`，不止一个时返回 `40002` 并点名 `improved_model_id`——接口不替调用方挑一个没人点名的模型。把基线自己写成改进版本会被 `40002` 拒绝。

对比里的框是上面那个检测框去掉 `object_id`、`is_manual` 与 `review_status`：它从未入库，所以没有行、也没有复核状态，编出这几个字段就是撒谎。两侧跑的是同一张解码后的帧，用的是同一组分类别置信度下限（FR-M6-04）；`map50` 与 `fps` 取自登记行，没有记录时为 `null`。

失败绝不回退成只跑一个模型。没有经过采集入库的帧返回 `40401`，版本不存在返回 `40401`，基线或改进版本加载不了返回 `50100` 并带上加载器自己的那句话，推理抛错返回 `50001`。不写任何行，也不返回半份结果。

### 系统参数

```json
{
  "retention_days": 30,
  "max_concurrency": 2,
  "detect_interval_ms": 300,
  "quality_threshold": 60,
  "camera_index": 0
}
```

`PATCH` 接受其中任意子集，返回 `{ "params": { ... }, "changed": { ... } }`：`params` 是完整的一组，
`changed` 列出每个发生变化的键及其前后值。每次改动同样写入审计日志（AC-27）。

### 演示模式重置

```
POST /api/demo/reset        （仅管理员；部署须设置 AV_DEMO_ENABLED=1）

→ {
  "deleted": {
    "detect_object": 34, "detect_task_item": 20, "detect_task": 2, "report": 1,
    "dataset_item": 12, "dataset": 1, "train_experiment": 3, "sys_message": 4,
    "sys_log": 57, "media_asset": 12
  },
  "frame_files_removed": 12,
  "model_online": "v8n-E0-exploratory"
}
```

一次调用把系统恢复到演练的起点。业务行按外键安全顺序删除，`<AV_DATA_DIR>/frames/` 下的文件一并移除；
每张被清空的表都报告条数，操作员看到的是实际发生的事，而不是一个布尔值。有两类数据刻意保留：
`model_version`——演练若没有在线模型，第一次采集就会得到「模型权重未注册」，这与演练就绪正好相反；
`species_dict`——识别会用模型类别顺序与它校验。`sys_user` 与 `sys_param` 同样保留：在请求中途删掉调用者
自己的账号不是重置，而是把人锁在门外。

路由仅管理员可用。`AV_DEMO_ENABLED` 关闭时返回 `40401` 与「演示模式未开启」，而不是 `403`：会删数据的
接口不需要可被发现。`model_online` 是保持在线模型的名字，没有登记模型时为 `null`。

## 七、WebSocket 协议

`/ws/capture`，每个浏览器标签页一条连接。

**鉴权。** 每条连接的第一条消息必须是 `{"type": "auth", "token": "<JWT>"}`。服务端返回
`{"type": "auth_ok"}`；token 缺失、无效或过期时以关闭码 `4401` 关闭连接，五秒内未收到 `auth`
消息则以 `4408` 关闭。token 不进查询串——查询串会漏进访问日志和 referrer。来源不是本机的连接在握手阶段
即被拒绝，不进入任何消息交换：按 FR-M1-02，采集面只在本机，而这条 socket 正是相机的那一路。

| 方向 | 类型 | 载荷 |
|---|---|---|
| 客户端 → 服务端 | `auth` | `{ "token": "<JWT>" }`，必须是首条消息 |
| 服务端 → 客户端 | `auth_ok` | `{}` |
| 客户端 → 服务端 | `start` | `{ "session_id": "...", "fps": 10, "detect_interval_ms": 300 }` |
| 服务端 → 客户端 | `frame` | `{ "frame_id": "...", "captured_at": "...", "quality": { "score": 66, "verdict": "ok" } }` |
| 服务端 → 客户端 | 二进制 | 一条消息一帧 JPEG，紧跟在 `frame` 消息之后，是该消息的图 |
| 服务端 → 客户端 | `detect` | `{ "frame_id": "...", "boxes": [], "latency_ms": 128, "model_version": "...", "conf_threshold": 0.4 }` |
| 服务端 → 客户端 | `status` | `{ "fps": 9.8, "queue": 0, "model": "v8n-e3" }` |
| 客户端 → 服务端 | `stop` | `{}` |

**帧关联。** 二进制消息与它前面紧挨着的 `frame` 消息组成一个帧单元；二进制本身不带 id。
结果与帧靠 `frame_id` 关联，**不靠帧或结果到达的顺序**。质量分挂在 `frame` 消息上，形状与
§6 的帧对象一致。

**没有采集源。** 接受令牌之后，无法采集的服务器以 `1011` 和一段原因关闭连接，而不是合成画面。该关闭发生在 `auth_ok` 之前，因此等待鉴定的客户端会走 REST 轮询兜底，页面说明实时画面不可用。

## 八、帧与结果的对齐

- 服务端在抓帧时生成 `frame_id`，每条结果都带上它。
- 客户端维护一张 `frame_id → boxes` 的小表，只有在新帧尚未到达时才渲染这组框。
- **过期结果直接丢弃**：比当前显示帧更旧的框不排队、不补画。
- `latency_ms` 从服务端抓帧时刻算到结果构造完成。

## 九、版本

- 破坏性变更升路径：`/api/v2/...`。同一版本内只许加字段，不许删或改名。
- 每条识别响应都记下背后的模型版本——任务响应里是 `model_version_id`，WebSocket 的 `detect` 消息里是 `model_version`——保证结果可复现。
