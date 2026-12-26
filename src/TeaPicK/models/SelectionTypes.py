from enum import IntEnum, StrEnum


class SelectionStatus(StrEnum):
    """课程卡片/任务状态枚举（兼容纯字符串比较）。"""

    IDLE = "idle"
    SELECTING = "selecting"
    RETRYING = "retrying"
    SUCCESS = "success"
    FAILED = "failed"


class SelectResultCode(IntEnum):
    """单次选课响应解析状态码枚举（兼容纯整数比较）。"""

    SUCCESS = 200
    ALREADY_SELECTED = 201
    FAILED = 400
    SESSION_EXPIRED = 401
    NOT_FOUND = 404
    PERMANENT_FAILED = 409


class SelectOutcome(StrEnum):
    """单门课程一轮尝试的结果枚举（兼容纯字符串比较）。"""

    SUCCESS = "success"
    ALREADY_SELECTED = "already_selected"
    RETRY = "retry"
    SESSION_EXPIRED = "session_expired"
    PERMANENT_FAILED = "permanent_failed"
    STOPPED = "stopped"
