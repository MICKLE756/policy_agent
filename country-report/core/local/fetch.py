"""下载、抽文本、落盘：取数的底层实现。

2026-12-08 自 ``Financial-Report`` 的 ``pipeline/fetch.py`` 收编——FR_CLI 完全
自包含，不再跨项目导入，此后两份各自演化。台账登记（store_document）、EDGAR、
Wayback 不在此列。下载逻辑有 bug 改这里，不要同步那边。

第三方依赖全部懒加载：``requests`` 只在下载时 import，``pypdf`` 只在解析 PDF
时 import，``curl_cffi`` 可选（命中反爬回退时才用）。只跑分析、不取数的机器
不需要安装它们。
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import random
import re
import time
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_TAG = re.compile(r"<[^>]+>")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
BLOCKED = {401, 403, 405}
IMPERSONATE = ("chrome142", "chrome131", "chrome124")
CONNECT_TIMEOUT = 10          # 建立连接
STALL_TIMEOUT = 40            # 相邻两个数据块之间的最长等待
PDF_DEADLINE = 360            # 整份 PDF 的墙上时间。直传约 150 秒，分段握手后留出余量
HTML_DEADLINE = 40
CHUNK = 64 * 1024
PDF_SLICE = 2 * 1024 * 1024   # 一段失败只重下这一段，避免 16 MB 整包被代理掐断
SLICE_TRIES = 3


def _proxy() -> str:
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return ""


def _challenge(data: bytes) -> bool:
    """200 但正文是 JS 验证页时，不能当作原文。"""
    head = data[:5000].decode("utf-8", errors="replace").lower()
    marks = ("_fs-ch-", "just a moment", "请稍候", "pardon our interruption",
             "incapsula", "challenge validation")
    return any(mark in head for mark in marks)


def _acceptable(url: str, data: bytes) -> bool:
    if not data or _challenge(data):
        return False
    if urlparse(url).path.lower().endswith(".pdf") and data[:4] != b"%PDF":
        return False
    return True


def _pause() -> None:
    try:
        lo = float(os.environ.get("FETCH_SLEEP_MIN", "0.8"))
        hi = float(os.environ.get("FETCH_SLEEP_MAX", "1.8"))
    except ValueError:
        lo, hi = 0.8, 1.8
    if hi < lo:
        lo, hi = hi, lo
    if hi > 0:
        time.sleep(random.uniform(lo, hi))


def _pdf(url: str) -> bool:
    """路径以 .pdf 结尾，或 KT&G 这种没有后缀的附件直链。后者按 HTML 的 40 秒上限会被截断。"""
    path = urlparse(url).path.lower()
    return path.endswith(".pdf") or "/attach/download/" in path


def _headers(url: str) -> dict:
    """PDF 改用 PDF 的 Accept，并带同站 Referer。HTML 仍用通用头。"""
    headers = dict(HEADERS)
    if _pdf(url):
        headers["Accept"] = "application/pdf,*/*"
        site = urlparse(url)
        headers["Referer"] = f"{site.scheme}://{site.netloc}/"
    return headers


def _deadline(url: str) -> float:
    return time.time() + (PDF_DEADLINE if _pdf(url) else HTML_DEADLINE)


def _read_body(response, url: str, deadline: float) -> bytes | None:
    """按块读入内存。块间停滞由请求超时打断；整份再受 ``deadline`` 限制。

    不在这里落盘：校验通过后仍由 ``write_document`` 写原始文件。
    """
    buf = io.BytesIO()
    try:
        for chunk in response.iter_content(CHUNK):
            if time.time() > deadline:
                logger.warning("下载超过时限 %s", url)
                return None
            if chunk:
                buf.write(chunk)
    finally:
        close = getattr(response, "close", None)
        if close:
            close()
    return buf.getvalue()


def _range_total(header: str | None) -> int | None:
    """从 ``Content-Range: bytes 0-99/1234`` 取出总长度。"""
    match = re.search(r"/(\d+)\s*$", header or "")
    return int(match.group(1)) if match else None


def _curl_open(curl_requests, url: str, proxy: str | None, name: str, headers: dict):
    """发一次指纹请求。断连或超时返回 ``None``，由调用方决定是否重试这一段。"""
    try:
        return curl_requests.get(
            url, headers=headers, timeout=(CONNECT_TIMEOUT, STALL_TIMEOUT),
            impersonate=name, proxy=proxy, stream=True,
        )
    except Exception as exc:
        logger.warning("指纹 %s 失败 %s %s", name, type(exc).__name__, url)
        return None


def _curl_pdf(curl_requests, url: str, proxy: str | None, name: str, deadline: float):
    """分段下载 PDF。返回 ``(正文, 是否被拦截)``。

    服务器若忽略 Range 而回 200，则按整包读完。某一段超时只重下这一段。
    """
    total: int | None = None
    parts: list[bytes] = []
    start = 0
    while time.time() <= deadline:
        headers = _headers(url)
        end = start + PDF_SLICE - 1
        if total is not None:
            end = min(end, total - 1)
        headers["Range"] = f"bytes={start}-{end}"
        response = data = None
        status = 0
        for _ in range(SLICE_TRIES):
            response = _curl_open(curl_requests, url, proxy, name, headers)
            if response is None:
                continue
            status = int(getattr(response, "status_code", 0) or 0)
            if status in BLOCKED:
                response.close()
                logger.warning("指纹 %s 未取得 %s %s", name, status, url)
                return None, True
            if status not in (200, 206):
                response.close()
                logger.warning("指纹 %s 未取得 %s %s", name, status, url)
                return None, False
            if total is None:
                total = _range_total(response.headers.get("content-range"))
            try:
                data = _read_body(response, url, deadline)
            except Exception as exc:
                logger.warning("指纹 %s 失败 %s %s", name, type(exc).__name__, url)
                data = None
            if data:
                break
        if not data:
            return None, False
        if status == 200:               # 服务器不支持分段，正文已是整份
            return (data if _acceptable(url, data) else None), False
        parts.append(data)
        start += len(data)
        if total is not None and start >= total:
            blob = b"".join(parts)
            if len(blob) != total or not _acceptable(url, blob):
                logger.warning("指纹 %s 未取得 206 %s", name, url)
                return None, False
            return blob, False
        if total is None:               # 206 却没有总长度，无法续传
            return None, False
    logger.warning("下载超过时限 %s", url)
    return None, False


def _curl_get(url: str) -> bytes | None:
    try:
        from curl_cffi import requests as curl_requests
    except ImportError:
        logger.error("浏览器指纹不可用 %s", url)
        return None
    proxy = _proxy() or None
    deadline = _deadline(url)
    for name in IMPERSONATE:
        if _pdf(url):
            data, blocked = _curl_pdf(curl_requests, url, proxy, name, deadline)
            if data is not None:
                logger.info("指纹 %s 取得 %s 字节 %s", name, len(data), url)
                return data
            if not blocked:             # 断连、超时、缺段都不换指纹
                return None
            continue
        response = _curl_open(curl_requests, url, proxy, name, _headers(url))
        if response is None:
            continue
        status = int(getattr(response, "status_code", 0) or 0)
        if status == 200:
            try:
                data = _read_body(response, url, deadline)
            except Exception as exc:
                logger.warning("指纹 %s 失败 %s %s", name, type(exc).__name__, url)
                return None
            if data is None:
                logger.warning("指纹 %s 超时 %s", name, url)
                continue
            if data and _acceptable(url, data):
                logger.info("指纹 %s 取得 %s 字节 %s", name, len(data), url)
                return data
            logger.warning("指纹 %s 未取得 %s %s", name, status, url)
            return None
        response.close()
        logger.warning("指纹 %s 未取得 %s %s", name, status, url)
        if status not in BLOCKED:       # 只有 401/403/405 才换下一个指纹
            break
    return None


def http_get(url: str) -> bytes | None:
    """下载一个 URL，返回原始字节；失败返回 ``None``。

    requests 直连失败、被拦截、或返回 JS 验证页 / 伪 PDF 时，回退 curl_cffi
    浏览器指纹。PDF 按 2 MB 分段续传，整份上限 360 秒；PDF 超时或断连不换指纹。
    HTML 整页超时后改走指纹，并在超时后轮换。
    """
    try:
        import requests
    except ImportError:
        raise SystemExit("取数需要 requests：pip install requests")
    logger.info("下载 %s", url)
    _pause()
    try:
        response = requests.get(
            url, timeout=(CONNECT_TIMEOUT, STALL_TIMEOUT), headers=_headers(url), stream=True,
        )
        status = response.status_code
        data = _read_body(response, url, _deadline(url))
    except requests.RequestException as exc:
        logger.warning("下载失败 %s %s", type(exc).__name__, url)
        return _curl_get(url)
    if data is None:                    # HTML 超时改走指纹；PDF 超时不换指纹
        return None if _pdf(url) else _curl_get(url)
    if status == 200 and _acceptable(url, data):
        logger.info("下载完成 %s 字节 %s", len(data), url)
        return data
    logger.warning("下载未取得 %s %s", status, url)
    if status in BLOCKED or _challenge(data) or (_pdf(url) and data[:4] != b"%PDF"):
        return _curl_get(url)
    return None


def _html_charset(data: bytes) -> str:
    """从页面开头的 meta charset 识别编码。认不出时用 UTF-8。"""
    head = data[:8192]
    match = re.search(br"(?is)<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9._-]+)", head)
    if not match:
        match = re.search(br"(?is)<meta[^>]+content\s*=\s*[\"'][^\"']*charset\s*=\s*([A-Za-z0-9._-]+)", head)
    if not match:
        return "utf-8"
    name = match.group(1).decode("ascii", "ignore")
    try:
        import codecs
        codecs.lookup(name)
    except LookupError:
        return "utf-8"
    return name


def usable_text(text: str) -> bool:
    """正文过短，或去掉脚本未启用提示后仍不足时，不能当作已抽出原文。"""
    body = " ".join((text or "").split())
    if len(body) < 400:
        return False
    low = body.lower()
    if "javascript is disabled" in low or "enable javascript" in low:
        stripped = re.sub(
            r"you appear to have javascript disabled.{0,160}enabled\.?",
            " ", low, flags=re.I)
        stripped = re.sub(r"enable javascript.{0,80}", " ", stripped, flags=re.I)
        if len(" ".join(stripped.split())) < 400:
            return False
    return True


def html_to_text(data: bytes) -> str:
    try:
        text = data.decode(_html_charset(data), errors="replace")
    except LookupError:
        text = data.decode("utf-8", errors="replace")
    text = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<ix:header.*?</ix:header>|<ix:hidden.*?</ix:hidden>", " ", text)
    text = re.sub(r"(?is)<ix:references.*?</ix:references>|<ix:resources.*?</ix:resources>", " ", text)
    # 块级标签转换行（表格行/段落分开，分窗抽取才有结构）；行内标签转空格
    text = re.sub(r"(?i)</(p|div|tr|table|h[1-6]|li|section)>", "\n", text)
    text = re.sub(r"(?i)<(br|hr)\s*/?>", "\n", text)
    text = re.sub(r"(?i)</t[dh]>", " | ", text)
    text = _TAG.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def pdf_to_text(data: bytes) -> str:
    """PDF 文本。FY25 公告的三个全年科目行用 pypdf 能还原，所以解析器留在 pypdf。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("解析 PDF 需要 pypdf：pip install pypdf")
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def content_hash(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def write_manifest(directory: Path, manifest: dict) -> Path:
    path = Path(directory) / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def write_document(folder: Path, *, doc_id: str, url: str, form: str, as_of: str,
                   data: bytes) -> dict:
    """只写磁盘：原始文件、extracted.txt、manifest.json，不登记台账。"""
    digest = content_hash(data)
    name = Path(urlparse(url).path).name or "document"
    if name.lower() in {"manifest.json", "extracted.txt", ".", ".."} or any(c in name for c in '<>:"|?*'):
        name = "original"
    if "." not in name:
        name += ".html" if data[:4] != b"%PDF" else ".pdf"
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    try:
        text = pdf_to_text(data) if data[:4] == b"%PDF" else html_to_text(data)
    except Exception as exc:
        logger.error("正文解析失败 %s：%s", doc_id, exc)
        text = ""
    if data[:4] == b"%PDF" and not text:
        logger.warning("PDF 未取出正文 %s", doc_id)
    text = text.strip()
    status = "extracted" if usable_text(text) else "unreadable"
    if status == "extracted":
        (folder / "extracted.txt").write_text(text, encoding="utf-8")
    write_manifest(folder, {
        "doc_id": doc_id, "url": url, "form": form, "as_of": as_of,
        "sha256": digest, "filename": name, "read_status": status,
    })
    return {"content_hash": digest, "name": name, "text": text, "status": status}
