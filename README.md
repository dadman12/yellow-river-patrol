# 黄河护哨 · 宁夏沿黄生态网格员巡护智能体

> 演示路线 · 现场上报 → 风险复核 → 工单导出。默认使用模拟识别和本地条文。

**全栈开发** · Python 3.11 · FastAPI · Vue 3 · TypeScript · SQLite

一名巡护员在河面发现漂浮垃圾。上报后，管理人员需要知道发现地点、照片中有哪些证据、风险等级为什么这样定，以及下一步如何处置。黄河护哨把这些信息保存在同一条巡护记录中，支持人工复核并导出工单。

[看处理流程](#巡护流程) · [看分级规则](#风险如何判定) · [本地启动](#本地启动) · [接口与源码](#接口与源码)

![结果页左侧为现场照片和标注框，右侧为处理进度](docs/result.png)

*原项目演示画面。复核时先看标注位置，再核对处理进度和风险依据。默认演示使用模拟识别，输出不能用于评估模型准确率。*

## 巡护流程

```mermaid
flowchart LR
 A[照片与点位] --> B[识别与标注] --> C[汇总隐患]
 C --> D[检索并核对条款] --> E[规则分级]
 E --> F[生成工单和简报] --> G[人工复核]
 G --> H[Word 工单]
 G --> I[Excel 台账]
```

![巡护员填写点位和说明，上传现场照片](docs/report.png)

**建议演示一次完整巡护。** 用网格员账号填入虚构点位和说明，上传一张不含人脸、车牌的河道照片。打开结果页，对照每步进度查看隐患摘要和条款。随后人工调整风险等级，比较调整前后的工单，最后将记录写入台账。

## 风险如何判定

系统覆盖河道漂浮垃圾、堤岸破损、排污口、岸边违规堆物和河道违建。识别结果进入[分级引擎](backend/app/tools/risk/engine.py)后，只对正式隐患分级。同类隐患跨照片合计，数量相加，面积占比上限为 100%。空清单判为无风险，有隐患时按命中的最高等级汇总，同时保留触发理由。以下为默认配置的部分例子。

| 场景 | 触发条件 | 复核重点 |
| --- | --- | --- |
| 漂浮垃圾 | 数量达到 5 处或面积占比达到 10% | 检查密集小目标是否漏检或重复计数 |
| 堤岸破损 | 面积占比达到 15% | 查看框选范围与拍摄角度 |
| 依据不足 | 规则无法提供充分依据 | 保守给出中风险并提示人工复核 |

例如同一张照片只有 3 处漂浮垃圾，但汇总面积占比为 12%，仍会触发面积规则。该占比描述图像范围，不能直接换算成河道实际污染面积。阈值定义见[配置文件](backend/app/core/config.py)。

## 执行路径

[运行器](backend/app/graph/runner.py)在 LangGraph 可用时调用 [StateGraph 构建器](backend/app/graph/builder.py)。一次请求单独编译当前需要执行的节点，人工调整后可从分级或文案节点重新进入。条件边检查终止状态，识别失败时结束；可恢复的检索或文案异常会记录降级原因。默认 60 秒预算在节点开始前检查，不会强制打断正在执行的模型调用。缺少 LangGraph 时按相同顺序执行。

## 实现取舍

- **处理进度** 创建巡护后，接口以 HTTP 202 返回。前端可以按记录查询处理进度，运行器支持从指定节点恢复状态。参阅[运行器](backend/app/graph/runner.py)和[步骤时间线](frontend/src/components/StepTimeline.vue)。
- **检索依据** 可选 Chroma 或关键词检索。[条文校验器](backend/app/tools/knowledge/verifier.py)对照本地源文件核验编号和文本。随包的 [14 条节选](backend/data/regulation_source.jsonl)是演示稿，校验仅说明与该文件一致。
- **模型切换** [识别器工厂](backend/app/tools/vision/factory.py)支持 mock、YOLO、视觉语言模型及混合模式。默认关闭外部调用，真实识别需另配适配类别的权重或服务。
- **结果交付** [文书模块](backend/app/tools/docgen)按记录生成 Word 工单，另提供 Excel 台账写入，便于逐条派单和集中汇总。

## 本地启动

使用 Windows PowerShell、Python 3.11 和 Node.js 22.12+。解压后进入含有本 README 的目录。默认安装[演示依赖](backend/requirements-demo.txt)，首次安装需联网。原项目[完整依赖](backend/requirements.txt)单独保留供模型环境参考，未打包训练权重。

**终端一 · 初始化数据库、知识库和 API**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-demo.txt
Copy-Item backend/.env.example backend/.env
.\.venv\Scripts\python.exe backend/scripts/init_db.py
.\.venv\Scripts\python.exe backend/scripts/init_kb.py
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

复制环境文件仅需执行一次。默认 `VISION_PROVIDER=mock`、`KNOWLEDGE_MODE=keyword`，无需训练权重或云端密钥。

### 前端启动

另开一个 PowerShell 终端，从仓库根目录执行以下命令。

```powershell
Set-Location frontend
npm ci
npm run dev
```

打开 Vite 输出的本地地址，通常为 http://localhost:5173/ 。

登录页提供网格员 `grid` 和管理员 `admin`，本地演示密码均为 `DemoOnly-2026`。请勿将演示账号用于公网服务。

## 接口与源码

| 请求 | 作用 |
| --- | --- |
| `POST /api/v1/patrols` | 提交巡护人、点位、照片和备注 |
| `GET /api/v1/patrols/{record_id}/progress` | 查看单条任务进度 |
| `POST /api/v1/patrols/{record_id}/clauses/retry` | 重新检索条款 |
| `POST /api/v1/patrols/{record_id}/risk-adjust` | 记录人工调整 |
| `GET /api/v1/patrols/{record_id}/export/word` | 获取巡护工单 |

完整路由见 [patrols.py](backend/app/api/routers/patrols.py)。移动端源码位于 [Android 构建指南](mobile-app/README.md)，以上步骤只启动 Web 端。

**排查提示** 页面能打开但无法上报时，先检查后端是否监听 8000，再核对 [Vite 代理](frontend/vite.config.ts)。条款为空时，检查源文件和初始化输出，确认关键词索引已经生成。
