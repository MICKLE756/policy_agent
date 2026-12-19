"""容器文件的上传与下载。

容器与本地之间只通过文件传递，不靠对话上下文记忆——这样每一阶段的输入都能
由本地文件核对，流程也可中断续跑。

所有请求都过 :func:`core.remote.api.retry_network`：一次下载失败不该让整轮
（通常已跑了几十分钟）作废。
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from .api import Api, retry_network

logger = logging.getLogger(__name__)


def build_multipart(name: str, payload: bytes) -> tuple[bytes, str]:
    """构造单文件 multipart 体，返回 ``(body, boundary)``。

    上传接口要求字段名是 ``file``（注意与 skill zip 的 ``files`` 不同）。
    """
    boundary = "----frcli" + uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
        "Content-Type: text/plain; charset=utf-8\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + payload + tail, boundary


def upload_texts(api: Api, container_id: str, items: list[tuple[str, str]]) -> list[str]:
    """把若干段文本上传到容器，返回容器内路径。

    每项任务使用独立文件名，返回服务端实际路径。
    """
    paths: list[str] = []
    for name, text in items:
        body, boundary = build_multipart(name, text.encode("utf-8"))
        result = retry_network(
            lambda: api.request(
                "POST", f"/containers/{container_id}/files",
                data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                timeout=180,
            ),
            label=f"上传 {name}",
        )
        paths.append(str(result.get("path") or f"/mnt/data/{name}"))
    return paths


def list_files(api: Api, container_id: str) -> list[dict]:
    """分页列出容器内全部文件（只拿元数据，不下载内容）。"""
    files: list[dict] = []
    seen = set()
    after = ""
    while True:
        query = f"/containers/{container_id}/files?limit=100"
        if after:
            query += f"&after={after}"
        page = retry_network(lambda: api.request("GET", query), label="列举文件")
        batch = page.get("data") or []
        files.extend(batch)
        if not page.get("has_more"):
            break
        after = str(page.get("last_id") or (batch and batch[-1].get("id")) or "")
        if not after or after in seen:
            raise ValueError("容器文件分页游标缺失或重复")
        seen.add(after)
    return files


def download_files(api: Api, container_id: str, dest: Path,
                   only: tuple[str, ...] | None = None,
                   names: set[str] | None = None) -> list[Path]:
    """下载容器里的文件到 ``dest``。

    :param only: 只取这些后缀。取证阶段只要 ``.json``、成稿阶段只要 ``.html``
        和 ``.json``——否则每次自检重试都会把几十份原文重新下一遍。
    :param names: 只取这些文件名（如下载单个 ``url_check.json``），与 ``only``
        同时给时两个条件都要满足。

    容器按 20 分钟**空闲**过期，拿到结果要尽快下载，别把容器当长期存储。
    """
    dest.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for item in list_files(api, container_id):
        file_id = item.get("id")
        name = Path(str(item.get("path") or file_id)).name
        if not file_id or not name or name in {".", ".."}:
            continue
        if names and name not in names:
            continue
        if only and Path(name).suffix.lower() not in only:
            continue
        content = retry_network(
            lambda fid=file_id: api.request(
                "GET", f"/containers/{container_id}/files/{fid}/content",
                timeout=180, raw=True,
            ),
            label=f"下载 {name}",
        )
        target = dest / name
        target.write_bytes(content)
        saved.append(target)
        logger.info("已下载：%s", target)
    return saved
