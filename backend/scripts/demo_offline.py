"""离线端到端验证脚本（不依赖 HTTP 与外部网络）。

用途：
1. 沙箱/断网环境下验证"识别 → 检索 → 分级 → 工单 → 导出 → 追问"全链路；
2. 作为比赛演示的离线兜底脚本（HTTP 版见 e2e_demo.py）。

用法：
  python backend/scripts/demo_offline.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import init_schema  # noqa: E402
from app.graph.runner import run_patrol  # noqa: E402
from app.tools.docgen.ledger_writer import append_ledger  # noqa: E402
from app.tools.docgen.word_builder import build_word  # noqa: E402
from app.tools.llm.intent import classify_intent  # noqa: E402
from app.tools.llm.rewrite import shorten_briefing, rewrite_suggestions  # noqa: E402
from app.tools.store import repository  # noqa: E402
from app.tools.store.numbering import new_id  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _save_sample(record_id: str, sample_name: str) -> dict:
    """同步落盘样例照片（等价于接口层的上传守卫）。"""
    source = SAMPLES / sample_name
    target_dir = settings.storage.uploads / record_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"1_{source.stem}.jpg"
    target.write_bytes(source.read_bytes())
    with Image.open(target) as image:
        width, height = image.size
    return {
        "file_name": sample_name,
        "original_path": str(target),
        "width": width,
        "height": height,
    }


def main() -> int:
    settings.storage.ensure_dirs()
    init_schema()

    # ---- 1. 受理 ----
    record_id = new_id("rec")
    photo = _save_sample(record_id, "outfall_01.jpg")
    repository.create_record(
        "马建国",
        "平罗县/渠口乡/黄河干流右岸 K12",
        "岸线有异味，排水口附近水体发黑",
        [photo],
        record_id=record_id,
    )
    print(f"[1] 受理记录：{record_id}")

    # ---- 2. 跑链路 ----
    result = run_patrol(record_id)
    print(f"[2] 链路状态：{result['status']}，耗时 {result.get('elapsed_ms')} ms")

    detail = repository.get_record(record_id)
    print(f"[3] 识别：正式 {[h['category'] for h in detail['hazards']]} / 疑似 {[h['category'] for h in detail['suspects']]}")
    print(f"[4] 检索：{[c['clause_no'] for c in detail['clauses']]}（{detail['clause_status']}）")
    print(f"[5] 分级：{(detail.get('risk') or {}).get('effective_level')}｜{(detail.get('risk') or {}).get('rule_text')}")

    work_order = detail.get("work_order") or {}
    briefing = detail.get("briefing") or {}
    print(f"[6] 工单：{work_order.get('work_order_no')}，建议 {len(detail.get('suggestions', []))} 条")
    print(f"[7] 简报：{briefing.get('char_count')} 字 -> {briefing.get('text', '')[:40]}...")

    # ---- 3. 导出 ----
    snapshot = dict(work_order)
    snapshot["photo_paths"] = [photo["original_path"]]
    snapshot["photos"] = detail["photos"]
    snapshot["briefing_text"] = briefing.get("text", "")
    word = build_word(snapshot)
    print(f"[8] Word：{len(word)} 字节")

    ledger = append_ledger(snapshot)
    print(f"[9] 台账：{ledger['action']}，第 {ledger['row_index']} 行，共 {ledger['total_rows']} 行")

    # ---- 4. 追问与采纳 ----
    question = "帮我精简一下简报"
    intent = classify_intent(question)
    short = shorten_briefing(briefing.get("text", ""), detail["patrol"], detail.get("risk"))
    message_id = repository.save_chat_message(record_id, question, intent, short, "briefing", short)
    version = repository.append_version(record_id, "briefing", short, origin="chat_adopt", char_count=len(short))
    repository.mark_message_adopted(message_id)
    print(f"[10] 追问：{intent} -> {short[:40]}...（简报版本 {version}）")

    procedure_intent = classify_intent("这类隐患一般怎么处置")
    print(f"[11] 意图识别：{procedure_intent}")
    rewrite = rewrite_suggestions(detail["hazards"], (detail.get("risk") or {}).get("effective_level", "高"))
    print(f"[12] 整改意见重写：{rewrite.splitlines()[0][:50]}...")

    # ---- 5. 人工调整与列表 ----
    repository.add_adjustment(record_id, "高", "马建国", "现场确认排污口持续排放，水质明显异常")
    total, items = repository.list_records(risk_level="高", page=1, page_size=10)
    print(f"[13] 人工调整 + 列表：{total} 条高风险，首条 {items[0]['record_id'] if items else '无'}")

    print("\n离线全链路验证通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())