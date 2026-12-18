"""环境自检脚本（NFR-6.3、NFR-6.4）。

逐项输出 PASS/FAIL/WARN 与修复建议；不因单项失败中断其余检查。
退出码：0 全部通过（允许 WARN），1 存在 FAIL。
"""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402

results: list[tuple[str, str, str]] = []


def check(name: str, status: str, advice: str) -> None:
    results.append((name, status, advice))


def _weight_class_count() -> int:
    """读取本地权重类别数；失败返回 -1。"""
    try:
        from ultralytics import YOLO
    except Exception:
        return -1
    weight = settings.resolve_path(settings.vision.model_path)
    if not Path(weight).exists():
        return -1
    try:
        model = YOLO(str(weight))
        return len(getattr(model, "names", {}) or {})
    except Exception:
        return -1


def main() -> int:
    # 1. Python 版本
    version = sys.version_info
    if version >= (3, 10):
        check("Python 版本", "PASS", f"{version.major}.{version.minor}")
    else:
        check("Python 版本", "FAIL", "需要 Python 3.10 及以上")

    # 2. 核心依赖
    required = ["fastapi", "uvicorn", "docx", "openpyxl", "PIL"]
    missing = []
    for module in required:
        try:
            importlib.import_module(module)
        except Exception:
            missing.append(module)
    check("核心依赖", "PASS" if not missing else "FAIL", "缺少：" + ", ".join(missing) if missing else "全部可导入")

    # 3. 视觉依赖（可选）
    try:
        import ultralytics  # noqa: F401

        check("视觉依赖", "PASS", "ultralytics 可用（真实推理通路就绪）")
    except Exception:
        check("视觉依赖", "WARN", "未安装 ultralytics，将使用 mock 识别")

    # 4. YOLO 权重与类别数
    weight = settings.resolve_path(settings.vision.model_path)
    if not weight.exists():
        check("YOLO 权重", "WARN", "缺失时自动使用 mock 识别；如需真实推理请放置 yolo11n.pt")
    else:
        count = _weight_class_count()
        if count == 5:
            check("YOLO 权重", "PASS", f"五类权重：{weight}")
        elif count > 0:
            check(
                "YOLO 权重",
                "WARN",
                f"权重为 {count} 类通用权重（非五类隐患权重），auto 模式将回落到 mock；"
                "如需强制真实推理设置 VISION_PROVIDER=yolo",
            )
        else:
            check("YOLO 权重", "WARN", f"权重无法加载：{weight}")

    # 5. 向量检索与嵌入模型（可选）
    try:
        import chromadb  # noqa: F401

        check("向量检索依赖", "PASS", f"chromadb {chromadb.__version__}")
    except Exception:
        check("向量检索依赖", "WARN", "未安装 chromadb，将使用关键词检索")

    embedding_dir = settings.resolve_path(settings.knowledge.embedding_dir)
    if embedding_dir.exists():
        check("本地嵌入模型", "PASS", str(embedding_dir))
    else:
        check("本地嵌入模型", "WARN", f"缺失：{embedding_dir}，将降级为关键词检索")

    # 6. 中文字体
    font_candidates = [Path("C:/Windows/Fonts/simhei.ttf"), Path("C:/Windows/Fonts/msyh.ttc")]
    if any(path.exists() for path in font_candidates):
        check("中文字体", "PASS", "系统字体可用")
    else:
        check("中文字体", "WARN", "标注图标签将降级为英文类别码")

    # 7. 知识库目录可写
    try:
        kb_dir = settings.resolve_path(settings.knowledge.persist_dir)
        kb_dir.mkdir(parents=True, exist_ok=True)
        probe = kb_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        check("知识库目录", "PASS", str(kb_dir))
    except Exception as exc:
        check("知识库目录", "FAIL", f"不可写：{exc}")

    # 8. storage 目录可写
    try:
        settings.storage.ensure_dirs()
        probe = settings.storage.root / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        check("存储目录", "PASS", str(settings.storage.root))
    except Exception as exc:
        check("存储目录", "FAIL", f"不可写：{exc}")

    # 9. Node 可用（前端构建）
    node = shutil.which("node")
    check("Node.js", "PASS" if node else "WARN", node or "未找到 node，前端需单独安装")

    for name, status, advice in results:
        print(f"[{status}] {name}：{advice}")

    failed = [item for item in results if item[1] == "FAIL"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())