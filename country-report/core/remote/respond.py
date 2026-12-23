"""发起响应、轮询状态、取回复文本。

一轮分析在服务端是独立任务，客户端只负责「提交 + 等 + 取」。这里的关键是
**把「查询失败」和「任务失败」分开**：客户端读超时不代表任务没跑完。
"""

from __future__ import annotations

import json
import logging
import time

from .api import Api, ApiError, retry_network
from ..config import TERMINAL

logger = logging.getLogger(__name__)

def start_response(api: Api, container_id: str, text: str,
                   allow_search: bool = False) -> dict:
    """提交一次 responses 调用，返回初始响应对象。

    默认要求 ``background: true``（长任务必须后台跑）。若该模型/接口不支持，
    接口会回 400 并提到 background，此时去掉该字段重试一次。

    """
    tools: list[dict] = [{
        "type": "shell",
        "environment": {"type": "container_reference", "container_id": container_id},
    }]
    if allow_search:
        tools.insert(0, {"type": "web_search"})

    payload = {
        "model": api.model,
        "background": True,
        "tools": tools,
        "input": text,
    }
    payload["tool_choice"] = "required"
    try:
        return retry_network(lambda: api.request("POST", "/responses", payload, timeout=180),
                             label="发起响应")
    except ApiError as exc:
        if exc.status == 400 and "background" in exc.body.lower():
            payload.pop("background")
            return api.request("POST", "/responses", payload, timeout=3600)
        raise


def poll_response(api: Api, response_id: str, max_idle_failures: int = 8) -> dict:
    """轮询响应状态，直到终态或超时。

    服务端任务独立于这条连接：客户端读超时不代表任务失败，所以单次查询失败
    只累加计数、不终止；**查询成功就立刻把计数清零**，这样偶发抖动不会累积到
    上限，真正断网才会放弃。

    :param max_idle_failures: 连续多少次查询失败才放弃
    """
    deadline = time.time() + 170 * 60
    started = time.time()
    failures = 0
    backoff = 5

    while True:
        try:
            body = api.request("GET", f"/responses/{response_id}", timeout=90)
        except ApiError as exc:
            # 4xx（429 除外）是请求本身的问题，重试无意义
            if 400 <= exc.status < 500 and exc.status != 429:
                raise
            failures += 1
            logger.warning("轮询失败（第 %s/%s 次，%s），%ss 后重试",
                           failures, max_idle_failures, exc.status or "网络", backoff)
            if failures >= max_idle_failures:
                raise ApiError(0, f"连续 {failures} 次查询失败，放弃：{response_id}") from exc
            if time.time() > deadline:
                raise ApiError(0, f"超过 170 分钟仍未结束：{response_id}") from exc
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue

        # 查询成功，重置失败计数
        failures, backoff = 0, 5
        status = body.get("status")
        if not status and body.get("output"):
            status = "completed"
        status = status or "in_progress"
        logger.info("分析状态：%s", status)
        if status in TERMINAL:
            return body
        if time.time() > deadline:
            raise ApiError(0, f"超过 170 分钟仍未结束：{response_id}")
        time.sleep(3 if time.time() - started < 30 else 15)


def output_text(body: dict) -> str:
    """取回复里的正文（拼所有 message 的文本块，跳过工具调用记录）。"""
    parts: list[str] = []
    for item in body.get("output") or []:
        if item.get("type") != "message":
            continue
        for block in item.get("content") or []:
            if block.get("type") in {"output_text", "text"}:
                parts.append(block.get("text") or "")
    return "\n".join(part for part in parts if part).strip()


def search_only(api: Api, text: str, background: bool = True) -> dict:
    """主持阶段联网检索。PDF 正文由下载阶段另行提取。

    :param background: 默认 True（后台排队 + 轮询）。主持步骤（K0 交底稿、版图）
        传 False：同步提交、长超时等完成，避开后台队列长时间 `queued` 不调度。
    """
    payload = {
        "model": api.model,
        "tools": [{"type": "web_search"}],
        "input": text,
    }
    if background:
        payload["background"] = True
    timeout = 180 if background else 3600
    try:
        started = retry_network(lambda: api.request("POST", "/responses", payload, timeout=timeout),
                                label="发起检索")
    except ApiError as exc:
        if background and exc.status == 400 and "background" in exc.body.lower():
            payload.pop("background", None)
            started = api.request("POST", "/responses", payload, timeout=3600)
        else:
            raise
    response_id = str(started.get("id") or "")
    if not response_id:
        raise ApiError(0, "检索响应里没有 response id")
    logger.info("search response_id：%s", response_id)
    # 非后台同步返回的已是终态；后台任务才轮询
    if started.get("status") in TERMINAL or started.get("output"):
        return started
    return poll_response(api, response_id)


def research_text(api, stage, prompt):
    """Host research can search. Evidence-only tasks never enable this tool."""
    if getattr(api, "report_backend", "direct") == "container":
        result = retry_network(lambda: api.container_runner.execute(
            "host/" + stage, "读取输入文件中的 prompt 字段，按其中的专家协议和输出契约进行联网研究。",
            json.dumps({"prompt": prompt}, ensure_ascii=False), allow_search=True),
            label="host/" + stage)
        return json.dumps(result, ensure_ascii=False)
    return output_text(search_only(api, prompt, background=False))
