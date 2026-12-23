"""Bounded, ordered model calls with validated per-batch checkpoints."""
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .report_model import ask, cache_model
from .runtime import digest, read, require, save

logger = logging.getLogger(__name__)
_worker = threading.local()


def _run_job(fn, item):
    _worker.active = True
    try:
        return fn(item)
    finally:
        _worker.active = False


def in_batch_worker():
    return getattr(_worker, "active", False)


class BatchRunner:
    def __init__(self, api, cache, context, setting="REPORT_WORKERS", default_workers=4):
        self.api = api
        self.cache = cache
        cache.mkdir(parents=True, exist_ok=True)
        self.identity = [context, cache_model(api), getattr(api, "base", None)]
        self.workers = int(os.environ.get(setting, str(default_workers)))
        require(1 <= self.workers <= 8, f"{setting} 应为 1 至 8")

    def checkpoint(self, name, rules, data, validate):
        key = digest([self.identity, name, rules, data])
        # Keep Windows temporary workspace paths short. Verify the full key on read.
        target = self.cache / (key[:24] + ".json")
        if target.exists():
            try:
                entry = read(target)
                require(entry["hash"] == digest([key, entry["result"]]), "缓存内容变化")
                result = validate(entry["result"])
                logger.info("复用缓存 %s", name)
                return result
            except (ValueError, TypeError, KeyError, AttributeError):
                logger.warning("%s 缓存损坏，重新计算", name)

        def checked(obj):
            result = validate(obj)
            save(target, dict(result=obj, hash=digest([key, obj])))
            return result

        return ask(self.api, name, rules, data, checked)

    def dispatch(self, fn, items):
        jobs = list(items)
        # Chapters can contain their own batches. Never multiply the outer worker limit.
        if len(jobs) < 2 or self.workers == 1 or in_batch_worker():
            return list(map(fn, jobs))
        started = time.monotonic()
        logger.info("模型任务 %d 批，并发上限 %d", len(jobs), self.workers)
        pool = ThreadPoolExecutor(max_workers=self.workers)
        try:
            return list(pool.map(lambda item: _run_job(fn, item), jobs))
        except Exception:
            logger.exception("模型批次失败，已完成批次可续跑")
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            logger.info("模型批次耗时 %.1f 秒", time.monotonic() - started)
