"""OpenAI HTTP 客户端与网络重试。

这一层只负责「把请求发出去、把错误分类」，不理解业务语义。

错误约定
--------
所有失败统一抛 :class:`ApiError`：

* ``status == 0``   → 网络层错误（超时、连接重置、DNS 失败），**可重试**
* ``status == 429`` → 限流，**可重试**（退避后）
* ``5xx``           → 服务端故障，**可重试**
* 其他 ``4xx``      → 请求本身有问题（参数错、鉴权失败），**不要重试**

:func:`retry_network` 按这条规则决定是否重试。
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..config import ENV_FILE

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """一次 API 调用的失败。``status=0`` 表示没能拿到 HTTP 状态码。"""

    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status} {body}".strip())


def retry_network(fn, attempts: int = 4, base_delay: int = 5, label: str = "请求"):
    """执行 ``fn``，遇可重试错误时按指数退避重试。

    退避 5 → 10 → 20 → 40 秒，封顶 60 秒。4xx（429 除外）直接抛出——
    重试同样的参数不会成功。
    """
    for i in range(attempts):
        try:
            return fn()
        except ApiError as exc:
            retryable = exc.status == 0 or exc.status == 429 or 500 <= exc.status < 600
            if not retryable or i == attempts - 1:
                raise
            delay = min(base_delay * (2 ** i), 60)
            logger.warning("%s失败（%s），%ss 后重试（%s/%s）", label, exc.status or "网络", delay, i + 1, attempts)
            time.sleep(delay)


class Api:
    """最小的 OpenAI REST 客户端。

    只用标准库 ``urllib``，不引入 SDK——这个工具要能在受管的 conda 环境里裸跑，
    减少依赖面。
    """

    def __init__(self) -> None:
        self.key = os.environ.get("OPENAI_API_KEY") or ""
        if not self.key:
            raise SystemExit(f"OPENAI_API_KEY 为空：{ENV_FILE}")
        self.base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = os.environ.get("OPENAI_MODEL") or "gpt-6.1-terra"

        self.report_backend = os.environ.get("COUNTRY_REPORT_BACKEND", "container").strip().lower()
        if self.report_backend not in ("direct", "container"):
            raise SystemExit("COUNTRY_REPORT_BACKEND 仅支持 direct 或 container")
        self.container_runner = None
        if self.report_backend == "container":
            from .container_runner import ContainerRunner
            self.container_runner = ContainerRunner(self)

    def close(self) -> None:
        runner = self.container_runner
        if runner:
            runner.close()

    def _redact(self, text: str) -> str:
        """抹掉错误信息里可能回显的 API key，并截断到 800 字符。

        错误信息会进日志，key 一旦泄漏就会随日志扩散，所以在最靠近出口的地方处理。
        """
        return text.replace(self.key, "***")[:800]

    def request(self, method: str, path: str, payload: dict | None = None,
                data: bytes | None = None, headers: dict | None = None,
                timeout: int = 120, raw: bool = False):
        """发一个请求。

        :param payload: JSON 请求体；给了就自动设 ``Content-Type``
        :param data: 原始字节体（multipart 上传用），与 ``payload`` 二选一
        :param raw: True 时返回 ``bytes``（下载文件用），否则解析 JSON
        """
        head = {"Authorization": f"Bearer {self.key}"}
        body = data
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            head["Content-Type"] = "application/json"
        if headers:
            head.update(headers)

        req = Request(self.base + path, data=body, headers=head, method=method)
        try:
            with urlopen(req, timeout=timeout) as resp:
                content = resp.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ApiError(exc.code, self._redact(" ".join(detail.split()))) from exc
        except URLError as exc:
            raise ApiError(0, self._redact(str(exc.reason))) from exc
        except (TimeoutError, OSError, IncompleteRead) as exc:
            # socket 读超时、连接被重置、正文读到一半断开：统一按「网络错误」处理，status=0。
            # 这条分支是实跑中补上的——最初漏了它，一次读超时或截断就让整轮取证作废，
            # 而服务端任务其实已经跑完。
            raise ApiError(0, self._redact(f"{type(exc).__name__}: {exc}")) from exc

        if raw:
            return content
        if not content:
            return {}
        return json.loads(content.decode("utf-8"))

    def upload_zip(self, path: str, zip_path: Path) -> dict:
        """以 multipart 上传 skill zip。字段名固定为 ``files``（接口要求）。"""
        payload = zip_path.read_bytes()
        boundary = "----frcli" + uuid.uuid4().hex
        filename = zip_path.name
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'
            "Content-Type: application/zip\r\n\r\n"
        ).encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
        return self.request(
            "POST", path, data=head + payload + tail,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            timeout=180,
        )
