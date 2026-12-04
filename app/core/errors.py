"""统一错误码与异常定义（docs/error-codes.md 保持同步）。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorCode:
    code: int
    msg: str


BAD_REQUEST = ErrorCode(400, "请求参数错误")
UNAUTHORIZED = ErrorCode(401, "未授权或凭证已过期")
FORBIDDEN = ErrorCode(403, "禁止访问")
NOT_FOUND = ErrorCode(404, "资源不存在")
CONFLICT = ErrorCode(409, "资源冲突")
UNSUPPORTED_FILE = ErrorCode(4001, "不支持的文件格式")
FILE_TOO_LARGE = ErrorCode(4002, "文件超过大小限制")
INVALID_CSV = ErrorCode(4003, "CSV 格式错误")
KB_NOT_READY = ErrorCode(4004, "知识库尚无可用文档")
LLM_ERROR = ErrorCode(5001, "模型调用失败")
JUDGE_PARSE_ERROR = ErrorCode(5002, "裁判输出解析失败")
INTERNAL = ErrorCode(500, "服务内部错误")


class AppError(Exception):
    def __init__(self, error: ErrorCode, msg: str | None = None, *, detail: str | None = None):
        super().__init__(msg or error.msg)
        self.code = error.code
        self.msg = msg or error.msg
        self.detail = detail
