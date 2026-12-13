"""结构化日志配置（PRD Phase 8 步骤 7）。

stdlib logging + 单行结构化格式；run_id 经 contextvars 贯穿请求/后台任务。
"""

import logging
import sys

from app.application.task_runner import run_id_var


class RunContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = run_id_var.get() or "-"
        return True


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [%(name)s] run=%(run_id)s %(message)s"
        )
    )
    handler.addFilter(RunContextFilter())
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers[:] = [handler]
