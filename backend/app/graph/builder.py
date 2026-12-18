"""StateGraph 装配与条件边（FR-9.1、FR-9.2、FR-9.4）。

结构：线性主链 + 第 1 步后一个终止条件边；
第 3、5 步失败不改变后继边（降级后继续）。
如果运行环境未安装 langgraph，运行器会退化为等价顺序执行器
（`runner.NODE_SEQUENCE`），接口与行为保持一致。
"""

from __future__ import annotations

from typing import Any

from app.graph.nodes import compose, grade, prepare_export, recognize, retrieve, summarize

NODE_SEQUENCE = [
    ("recognize", "图像识别", recognize.run),
    ("summarize", "隐患汇总", summarize.run),
    ("retrieve", "法规检索", retrieve.run),
    ("grade", "风险分级", grade.run),
    ("compose", "文案生成", compose.run),
    ("prepare_export", "导出准备", prepare_export.run),
]


def langgraph_available() -> bool:
    try:
        import langgraph  # noqa: F401

        return True
    except Exception:
        return False


def build_graph(sequence, execute) -> Any:
    """每次运行绑定独立的步骤记录和超时上下文，包括断点续跑。"""
    from langgraph.graph import END, StateGraph

    graph = StateGraph(dict)

    def wrap(step):
        def process(payload):
            stop = execute(*step, payload["patrol"])
            return {"patrol": payload["patrol"], "stop": stop}
        return process

    for name, label, func in sequence:
        graph.add_node(name, wrap((name, label, func)))
    graph.set_entry_point(sequence[0][0])
    for current, following in zip(sequence, sequence[1:]):
        graph.add_conditional_edges(
            current[0], lambda payload: "end" if payload.get("stop") else "next",
            {"end": END, "next": following[0]},
        )
    graph.add_edge(sequence[-1][0], END)
    return graph.compile()
