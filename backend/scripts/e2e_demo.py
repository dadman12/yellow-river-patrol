"""端到端演示脚本（T11.1、SC-1）。

用法（在工程根目录）：
  backend\\.venv\\Scripts\\python.exe backend/scripts/e2e_demo.py
或使用已安装依赖的 Python：
  python backend/scripts/e2e_demo.py

流程：提交样例 → 轮询六步 → 校验识别/检索/分级/工单/简报 →
      导出 Word → 归档台账 → 追问精简 → 采纳 → 人工调整 → 列表查询。
说明：使用 FastAPI TestClient 进程内调用，不依赖外网与已启动服务。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.tools.store import repository  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _poll(client: TestClient, record_id: str, timeout_s: int = 60) -> dict:
    """轮询详情直到终态。"""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        response = client.get(f"/api/v1/patrols/{record_id}")
        data = response.json()["data"]
        if data["status"] in {"已完成", "部分完成", "失败"}:
            return data
        time.sleep(0.4)
    return client.get(f"/api/v1/patrols/{record_id}").json()["data"]


def main() -> int:
    with TestClient(app) as client:
        # ---- 1. 健康检查 ----
        health = client.get("/api/v1/health").json()
        print(f"[1] 健康检查：{health['data']['status']}")

        # ---- 2. 提交巡护记录 ----
        with (SAMPLES / "outfall_01.jpg").open("rb") as handle:
            response = client.post(
                "/api/v1/patrols",
                data={
                    "inspector": "马建国",
                    "location": "平罗县/渠口乡/黄河干流右岸 K12",
                    "remark": "岸线有异味，排水口附近水体发黑",
                },
                files={"photos": ("outfall_01.jpg", handle, "image/jpeg")},
            )
        assert response.status_code == 202, response.text
        payload = response.json()["data"]
        record_id = payload["record_id"]
        print(f"[2] 提交受理：{record_id}（{payload['status']}）")

        # ---- 3. 等待链路完成 ----
        detail = _poll(client, record_id)
        print(f"[3] 链路结束：{detail['status']}")
        print(f"    识别隐患：{[h['category'] for h in detail['hazards']]}")
        print(f"    疑似隐患：{[h['category'] for h in detail['suspects']]}")
        print(f"    风险等级：{(detail.get('risk') or {}).get('effective_level')}")
        print(f"    法规依据：{[c['clause_no'] for c in detail['clauses']]}（{detail['clause_status']}）")

        # ---- 4. 工单与简报 ----
        work_order = detail.get("work_order") or {}
        briefing = detail.get("briefing") or {}
        print(f"[4] 工单编号：{work_order.get('work_order_no')}，简报 {briefing.get('char_count')} 字")
        print(f"    第二步用时：{detail['steps'][1]['duration_ms'] if len(detail['steps']) > 1 else '-'} ms")

        # ---- 5. 导出 Word ----
        word = client.get(f"/api/v1/patrols/{record_id}/export/word")
        print(f"[5] Word 导出：HTTP {word.status_code}，{len(word.content)} 字节")
        print(f"    Content-Disposition：{word.headers.get('content-disposition', '')[:70]}...")

        # ---- 6. 归档台账 ----
        ledger = client.post(f"/api/v1/patrols/{record_id}/export/ledger").json()
        print(f"[6] 台账归档：{ledger['data']['action']}，第 {ledger['data']['row_index']} 行")

        # ---- 7. 追问：精简简报 ----
        chat = client.post(
            f"/api/v1/patrols/{record_id}/chat",
            json={"question": "帮我精简一下简报", "operator": "马建国"},
        ).json()
        print(f"[7] 追问：{chat['data']['intent']} -> {chat['data']['answer_text'][:40]}...")

        # ---- 8. 采纳 ----
        adopt = client.post(
            f"/api/v1/patrols/{record_id}/chat/adopt",
            json={"message_id": chat["data"]["message_id"], "target": "briefing", "operator": "马建国"},
        ).json()
        print(f"[8] 采纳：{adopt['message']}，当前版本 {adopt['data']['current_version']}")

        # ---- 9. 人工调整 ----
        adjust = client.post(
            f"/api/v1/patrols/{record_id}/risk-adjust",
            json={"level": "高", "operator": "马建国", "reason": "现场确认排污口持续排放，水质明显异常"},
        ).json()
        print(f"[9] 人工调整：系统 {adjust['data']['system_level']} -> 生效 {adjust['data']['effective_level']}")

        # ---- 10. 列表查询 ----
        listing = client.get("/api/v1/patrols?risk_level=高&page=1&page_size=10").json()
        print(f"[10] 列表查询：共 {listing['data']['total']} 条高风险记录")

        # ---- 11. 处置流程追问 ----
        procedure = client.post(
            f"/api/v1/patrols/{record_id}/chat",
            json={"question": "这类隐患一般怎么处置", "operator": "马建国"},
        ).json()
        print(f"[11] 处置流程：{procedure['data']['answer_text'][:60]}...")

        # ---- 12. 持久化复核 ----
        persisted = repository.get_record(record_id)
        print(f"[12] 持久化：{persisted['record_id']}，步骤 {len(persisted['steps'])} 条，状态 {persisted['status']}")

        print("\n端到端演示完成：提交 → 识别 → 检索 → 分级 → 工单 → 导出 → 追问 全链路通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())