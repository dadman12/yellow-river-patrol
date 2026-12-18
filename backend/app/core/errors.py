"""业务异常与错误码表（NFR-3.3、FR-7.5、FR-9.4）。

统一约定：接口层只捕获 BizError 并映射为
`{code, message, data, trace_id}` 包裹，任何情况下不向前端暴露堆栈。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class ErrorSpec:
    """单个错误码的协议定义。"""

    code: str
    http_status: int
    message: str
    retryable: bool = False


# 19 条错误码（design §2.2.1 + 演示登录）
_ERROR_SPECS: Tuple[ErrorSpec, ...] = (
    ErrorSpec("AUTH_INVALID", 401, "账号或密码错误"),
    ErrorSpec("AUTH_REQUIRED", 401, "登录状态已失效，请重新登录"),
    ErrorSpec("VALIDATION_ERROR", 400, "输入内容不符合要求，请检查后重试"),
    ErrorSpec("PHOTO_REQUIRED", 400, "请上传至少一张现场照片"),
    ErrorSpec("PHOTO_FORMAT_UNSUPPORTED", 400, "仅支持 JPG/PNG 格式照片"),
    ErrorSpec("PHOTO_TOO_LARGE", 400, "单张照片不得超过 10MB"),
    ErrorSpec("PHOTO_COUNT_EXCEEDED", 400, "最多上传 3 张照片"),
    ErrorSpec("RECORD_NOT_FOUND", 404, "记录不存在或已被移除"),
    ErrorSpec("RECORD_NOT_READY", 409, "记录处理中，请稍候", True),
    ErrorSpec("RECOGNITION_FAILED", 502, "识别失败，请重试或更换照片", True),
    ErrorSpec("CLAUSE_RETRY_FAILED", 502, "法规检索仍不可用，可稍后重试", True),
    ErrorSpec("COMPOSE_FAILED", 500, "文案生成失败，可单独重试", True),
    ErrorSpec("LEDGER_LOCKED", 409, "台账写入失败，请关闭占用文件后重试", True),
    ErrorSpec("LEDGER_NOT_FOUND", 404, "台账尚未生成，请先写入 Excel 台账", False),
    ErrorSpec("STORAGE_FULL", 507, "存储空间不足，请清理后重试", False),
    ErrorSpec("EXPORT_FAILED", 500, "导出失败，请重试", True),
    ErrorSpec("CHAIN_TIMEOUT", 504, "处理超时，已保留已完成结果，请重试", True),
    ErrorSpec("INTENT_UNCLEAR", 200, "您是想精简简报、重写整改意见，还是查询处置流程？", False),
    ErrorSpec("INTERNAL_ERROR", 500, "系统繁忙，请稍后重试", True),
    ErrorSpec("OK", 200, "成功", False),
)

ERRORS: Dict[str, ErrorSpec] = {spec.code: spec for spec in _ERROR_SPECS}
ERROR_MESSAGES: Dict[str, str] = {code: spec.message for code, spec in ERRORS.items()}


class BizError(Exception):
    """业务异常：携带错误码与可直接展示的中文说明。"""

    def __init__(self, code: str, message: str | None = None, detail: str = ""):
        spec = ERRORS.get(code) or ERRORS["INTERNAL_ERROR"]
        self.code = code if code in ERRORS else "INTERNAL_ERROR"
        self.http_status = spec.http_status
        self.message = message or spec.message
        self.retryable = spec.retryable
        self.detail = detail
        super().__init__(self.message)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "detail": self.detail,
        }