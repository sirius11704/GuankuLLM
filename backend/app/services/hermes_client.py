"""
统一 Hermes 子进程调用层

所有 Hermes 调用（wecom_message_service、hermes_bridge、lobster_client、agents API）
共用此客户端，确保一致的超时、日志和错误处理。
"""
import os
import subprocess
import time
import logging
from dataclasses import dataclass
from typing import Optional

from app.services.hermes_task_tracker import get_tracker

logger = logging.getLogger("hermes.client")

# ── 大 prompt 阈值：超过此大小的 prompt 写入临时文件而非 CLI 参数 ──
LARGE_PROMPT_THRESHOLD = int(os.environ.get("HERMES_LARGE_PROMPT_THRESHOLD", "40000"))

# ── 超时等级（可通过环境变量覆盖） ──
TIMEOUT_PRESETS = {
    "fast":   int(os.environ.get("HERMES_FAST_TIMEOUT", "30")),
    "normal": int(os.environ.get("HERMES_NORMAL_TIMEOUT", "90")),
    "slow":   int(os.environ.get("HERMES_SLOW_TIMEOUT", "180")),
    "heavy":  int(os.environ.get("HERMES_HEAVY_TIMEOUT", "300")),
}


def _resolve_hermes_bin() -> str:
    """解析 Hermes 二进制路径：环境变量 > pydantic settings > 默认值"""
    bin_path = os.environ.get("HERMES_BIN", "")
    if bin_path:
        return bin_path
    try:
        from app.core.config import settings
        return settings.HERMES_BIN
    except Exception:
        return "/usr/local/bin/hermes"


DEFAULT_BIN = _resolve_hermes_bin()

# Hermes 项目目录（soul.md / agents.md / mcp.json 所在位置）
HERMES_PROJECT_DIR = os.environ.get(
    "HERMES_PROJECT_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "hermes"),
)
HERMES_MCP_CONFIG = os.path.join(HERMES_PROJECT_DIR, "mcp.json")

# 全局单例
_global_hermes: Optional["HermesClient"] = None

def get_hermes_client() -> "HermesClient":
    global _global_hermes
    if _global_hermes is None:
        _global_hermes = HermesClient()
    return _global_hermes


@dataclass
class HermesResult:
    """Hermes 调用结果"""
    ok: bool
    pending: bool = False        # 进程仍在运行（首次超时未杀），调用方应继续等待
    popen_handle: object = None  # subprocess.Popen，仅在 pending=True 时有值
    stdout: str = ""
    stderr: str = ""
    exit_code: Optional[int] = None
    error_type: Optional[str] = None
    elapsed_ms: float = 0.0
    # ── 异步收集（pending 时有效，用 queue 替代 communicate 避免丢 stdout）──
    _collector_thread: object = None   # threading.Thread
    _output_queue: object = None       # queue.Queue → ("done"|"error", stdout, stderr, rc)


class HermesClient:
    """统一的 Hermes 子进程调用器。

    每次调用自动记录结构化日志：开始、成功（含耗时）、超时、失败。
    """

    def __init__(self, bin_path: str = DEFAULT_BIN,
                 project_dir: str = HERMES_PROJECT_DIR,
                 mcp_config_path: str = HERMES_MCP_CONFIG):
        self.bin = bin_path
        self.project_dir = project_dir
        self.mcp_config_path = mcp_config_path

    # ── 公开 API ──

    def health_check(self) -> dict:
        """检查 Hermes 是否可用。

        Returns:
            {"ok": True, "version": "...", "response_ms": 123}
            或 {"ok": False, "error": "..."}
        """
        import os as _os
        if not _os.path.isfile(self.bin):
            return {"ok": False, "error": f"Hermes 二进制文件不存在: {self.bin}"}

        result = self.call(
            prompt="回复 'OK'（只回复这两个字母，不要其他内容）",
            timeout=TIMEOUT_PRESETS["fast"],
            log_context={"operation": "health_check"},
        )
        health = {
            "ok": result.ok and len(result.stdout) > 0,
            "version": self._get_version(),
            "response_ms": int(result.elapsed_ms),
            "error": result.error_type if not result.ok else None,
        }
        get_tracker().update_health(health["version"], health)
        return health

    def call(
        self,
        prompt: str,
        *,
        timeout: int = 90,
        accept_hooks: bool = True,
        log_context: Optional[dict] = None,
    ) -> HermesResult:
        """通过 subprocess 调用 Hermes（-z 聊天模式）。

        Args:
            prompt: 传给 Hermes 的提示词
            timeout: 超时秒数
            accept_hooks: 是否添加 --accept-hooks 标志
            log_context: 附加日志上下文字典（msgid, user_id, intent 等）

        Returns:
            HermesResult，调用者自行决定如何处理失败
        """
        ctx = log_context or {}
        ctx_str = " ".join(f"{k}={v}" for k, v in ctx.items()) if ctx else "-"
        caller = ctx.get("caller", "unknown")

        logger.info(
            "Hermes call START | %s | timeout=%ds | prompt_len=%d",
            ctx_str, timeout, len(prompt),
        )

        task_id = get_tracker().start_task(prompt, timeout, caller, metadata={
            "agent_key": ctx.get("agent_key", ""),
            "channel": ctx.get("channel", ""),
            "username": ctx.get("username", ""),
            "system_user_id": ctx.get("system_user_id", ""),
        })

        cmd = self._build_cmd(prompt, accept_hooks)

        t0 = time.perf_counter()
        try:
            r = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                input=prompt if self._needs_stdin(prompt) else None,
                **self._call_kwargs(),
            )
            elapsed = (time.perf_counter() - t0) * 1000

            if r.returncode != 0:
                stderr_tail = (r.stderr or "no stderr").strip()[:200]
                logger.warning(
                    "Hermes call FAILED | %s | exit_code=%d | elapsed=%.0fms | stderr=%s",
                    ctx_str, r.returncode, elapsed, stderr_tail,
                )
                get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                          error_type="bad_exit", exit_code=r.returncode)
                return HermesResult(
                    ok=False,
                    stdout=r.stdout.strip(),
                    stderr=r.stderr.strip(),
                    exit_code=r.returncode,
                    error_type="bad_exit",
                    elapsed_ms=elapsed,
                )

            output = r.stdout.strip()
            if not output:
                logger.warning(
                    "Hermes call EMPTY | %s | elapsed=%.0fms",
                    ctx_str, elapsed,
                )
                get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                          error_type="empty")
                return HermesResult(
                    ok=False,
                    stderr=r.stderr.strip(),
                    exit_code=0,
                    error_type="empty",
                    elapsed_ms=elapsed,
                )

            logger.info(
                "Hermes call OK | %s | elapsed=%.0fms | output_len=%d",
                ctx_str, elapsed, len(output),
            )
            get_tracker().finish_task(task_id, ok=True, elapsed_ms=elapsed,
                                      output_len=len(output))
            return HermesResult(
                ok=True,
                stdout=output,
                stderr=r.stderr.strip(),
                exit_code=0,
                elapsed_ms=elapsed,
            )

        except subprocess.TimeoutExpired:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.error(
                "Hermes call TIMEOUT | %s | timeout=%ds | elapsed=%.0fms",
                ctx_str, timeout, elapsed,
            )
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="timeout")
            return HermesResult(
                ok=False,
                error_type="timeout",
                elapsed_ms=elapsed,
            )
        except FileNotFoundError:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.error(
                "Hermes call MISSING | %s | binary=%s",
                ctx_str, self.bin,
            )
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="not_found")
            return HermesResult(
                ok=False,
                stderr=f"Hermes 二进制文件不存在: {self.bin}",
                error_type="not_found",
                elapsed_ms=elapsed,
            )
        except Exception as e:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.exception(
                "Hermes call EXCEPTION | %s | elapsed=%.0fms",
                ctx_str, elapsed,
            )
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="exception")
            return HermesResult(
                ok=False,
                stderr=str(e)[:500],
                error_type="exception",
                elapsed_ms=elapsed,
            )

    def call_extended(
        self,
        prompt: str,
        *,
        initial_timeout: int = 90,
        extended_timeout: int = 180,
        accept_hooks: bool = True,
        log_context: Optional[dict] = None,
    ) -> HermesResult:
        """通过 Popen + 线程收集调用 Hermes，首次超时不杀进程，不丢 stdout。

        与 call() 不同：使用守护线程调用 proc.communicate() 收集输出，
        主线程通过 queue.Queue 等待。超时后进程和收集线程均保持存活，
        stdout 不会丢失。调用方可通过 _output_queue 继续等待结果。

        Args:
            prompt: 传给 Hermes 的提示词
            initial_timeout: 首次等待秒数（超时后不杀进程）
            extended_timeout: 扩展等待秒数（仅供日志记录）
            accept_hooks: 是否添加 --accept-hooks 标志
            log_context: 附加日志上下文字典

        Returns:
            HermesResult；若 pending=True 则 popen_handle + _output_queue 有值
        """
        import queue
        import threading as _thr

        ctx = log_context or {}
        ctx_str = " ".join(f"{k}={v}" for k, v in ctx.items()) if ctx else "-"
        caller = ctx.get("caller", "unknown")

        logger.info(
            "Hermes call_extended START | %s | init_timeout=%ds | ext_timeout=%ds | prompt_len=%d",
            ctx_str, initial_timeout, extended_timeout, len(prompt),
        )

        cmd = self._build_cmd(prompt, accept_hooks)

        task_id = get_tracker().start_task(prompt, extended_timeout, caller, metadata={
            "agent_key": ctx.get("agent_key"),
            "channel": ctx.get("channel"),
            "username": ctx.get("username"),
            "system_user_id": ctx.get("system_user_id"),
        })

        t0 = time.perf_counter()
        use_stdin = self._needs_stdin(prompt)
        try:
            popen_kwargs = {
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                **self._call_kwargs(),
            }
            if use_stdin:
                popen_kwargs["stdin"] = subprocess.PIPE
            proc = subprocess.Popen(cmd, **popen_kwargs)
            if use_stdin:
                proc.stdin.write(prompt)
                proc.stdin.close()
        except FileNotFoundError:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.error("Hermes call_extended MISSING | %s | binary=%s", ctx_str, self.bin)
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="not_found")
            return HermesResult(
                ok=False,
                stderr=f"Hermes 二进制文件不存在: {self.bin}",
                error_type="not_found",
                elapsed_ms=elapsed,
            )
        except Exception as e:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.exception("Hermes call_extended EXCEPTION | %s", ctx_str)
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="exception")
            return HermesResult(
                ok=False,
                stderr=str(e)[:500],
                error_type="exception",
                elapsed_ms=elapsed,
            )

        # ── 守护线程收集输出：stdout 永远不会丢失 ──
        output_q: queue.Queue = queue.Queue()

        def _collect_output() -> None:
            try:
                out, err = proc.communicate()
                output_q.put(("done", out or "", err or "", proc.returncode))
            except Exception as _e:
                output_q.put(("error", "", str(_e)[:500], -1))

        collector = _thr.Thread(target=_collect_output, daemon=True, name="hermes-collect")
        collector.start()

        # ── 等待 initial_timeout ──
        try:
            status, stdout_s, stderr_s, rc = output_q.get(timeout=initial_timeout)
            elapsed = (time.perf_counter() - t0) * 1000

            output = stdout_s.strip()
            if status == "done" and rc == 0 and output:
                logger.info(
                    "Hermes call_extended OK (within init) | %s | elapsed=%.0fms | output_len=%d",
                    ctx_str, elapsed, len(output),
                )
                get_tracker().finish_task(task_id, ok=True, elapsed_ms=elapsed,
                                          output_len=len(output))
                return HermesResult(
                    ok=True,
                    stdout=output,
                    stderr=stderr_s.strip(),
                    exit_code=0,
                    elapsed_ms=elapsed,
                )
            else:
                stderr_tail = stderr_s.strip()[:200] if stderr_s else "no stderr"
                logger.warning(
                    "Hermes call_extended FAILED | %s | status=%s rc=%s | stderr=%s",
                    ctx_str, status, rc, stderr_tail,
                )
                get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                          error_type="bad_exit", exit_code=rc)
                return HermesResult(
                    ok=False,
                    stdout=output,
                    stderr=stderr_s.strip(),
                    exit_code=rc,
                    error_type="bad_exit",
                    elapsed_ms=elapsed,
                )

        except queue.Empty:
            # ── 首次超时：进程仍在运行，收集线程继续保持 ──
            elapsed = (time.perf_counter() - t0) * 1000
            logger.warning(
                "Hermes call_extended PENDING (init timeout) | %s | init=%ds | elapsed=%.0fms → proc alive, collector thread running",
                ctx_str, initial_timeout, elapsed,
            )
            return HermesResult(
                ok=False,
                pending=True,
                popen_handle=proc,
                _collector_thread=collector,
                _output_queue=output_q,
                error_type="timeout",
                elapsed_ms=elapsed,
            )

    @staticmethod
    def wait_extended(proc, timeout: int = 180) -> HermesResult:
        """继续等待一个 pending 状态的 Hermes 进程。

        Args:
            proc: subprocess.Popen 句柄（来自 call_extended 返回的 popen_handle）
            timeout: 继续等待的秒数

        Returns:
            HermesResult；如果再次超时会 kill 进程
        """
        import logging as _logging
        _logger = _logging.getLogger("hermes.client")
        t0 = time.perf_counter()
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
            elapsed = (time.perf_counter() - t0) * 1000
            output = stdout.strip() if stdout else ""
            if proc.returncode == 0 and output:
                _logger.info(
                    "Hermes wait_extended OK | elapsed=%.0fms | output_len=%d",
                    elapsed, len(output),
                )
                return HermesResult(
                    ok=True,
                    stdout=output,
                    stderr=(stderr or "").strip(),
                    exit_code=0,
                    elapsed_ms=elapsed,
                )
            else:
                stderr_tail = (stderr or "no stderr").strip()[:200]
                _logger.warning(
                    "Hermes wait_extended FAILED | exit_code=%d | stderr=%s",
                    proc.returncode, stderr_tail,
                )
                return HermesResult(
                    ok=False,
                    stdout=output,
                    stderr=(stderr or "").strip(),
                    exit_code=proc.returncode,
                    error_type="bad_exit",
                    elapsed_ms=elapsed,
                )
        except subprocess.TimeoutExpired:
            elapsed = (time.perf_counter() - t0) * 1000
            _logger.error(
                "Hermes wait_extended TIMEOUT (killing proc) | timeout=%ds | elapsed=%.0fms",
                timeout, elapsed,
            )
            proc.kill()
            try:
                proc.communicate(timeout=5)
            except Exception:
                pass
            return HermesResult(
                ok=False,
                error_type="timeout_extended",
                elapsed_ms=elapsed,
            )

    def call_cmd(
        self,
        args: list,
        *,
        timeout: int = 30,
        accept_hooks: bool = True,
        log_context: Optional[dict] = None,
    ) -> HermesResult:
        """通过子命令模式调用 Hermes（如 'hermes mcp list'）。

        Args:
            args: 子命令参数列表，如 ["mcp", "list"]
        """
        ctx = log_context or {}
        ctx_str = " ".join(f"{k}={v}" for k, v in ctx.items()) if ctx else "-"
        caller = ctx.get("caller", "unknown")
        cmd_desc = " ".join(args)

        cmd = [self.bin] + args
        if accept_hooks:
            cmd.append("--accept-hooks")

        logger.info(
            "Hermes cmd START | %s | timeout=%ds | cmd=%s",
            ctx_str, timeout, cmd_desc,
        )

        task_id = get_tracker().start_task(cmd_desc, timeout, caller)

        t0 = time.perf_counter()
        try:
            r = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                **self._call_kwargs(),
            )
            elapsed = (time.perf_counter() - t0) * 1000

            if r.returncode != 0:
                stderr_tail = (r.stderr or "no stderr").strip()[:200]
                logger.warning(
                    "Hermes cmd FAILED | %s | exit_code=%d | elapsed=%.0fms | stderr=%s",
                    ctx_str, r.returncode, elapsed, stderr_tail,
                )
                get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                          error_type="bad_exit", exit_code=r.returncode)
                return HermesResult(
                    ok=False,
                    stdout=r.stdout.strip(),
                    stderr=r.stderr.strip(),
                    exit_code=r.returncode,
                    error_type="bad_exit",
                    elapsed_ms=elapsed,
                )

            logger.info(
                "Hermes cmd OK | %s | elapsed=%.0fms | output_len=%d",
                ctx_str, elapsed, len(r.stdout.strip()),
            )
            get_tracker().finish_task(task_id, ok=True, elapsed_ms=elapsed,
                                      output_len=len(r.stdout.strip()))
            return HermesResult(
                ok=True,
                stdout=r.stdout.strip(),
                stderr=r.stderr.strip(),
                exit_code=0,
                elapsed_ms=elapsed,
            )

        except subprocess.TimeoutExpired:
            elapsed = (time.perf_counter() - t0) * 1000
            logger.error(
                "Hermes cmd TIMEOUT | %s | timeout=%ds",
                ctx_str, timeout,
            )
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=elapsed,
                                      error_type="timeout")
            return HermesResult(ok=False, error_type="timeout", elapsed_ms=elapsed)
        except FileNotFoundError:
            logger.error("Hermes cmd MISSING | %s | binary=%s", ctx_str, self.bin)
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=0,
                                      error_type="not_found")
            return HermesResult(ok=False, stderr=f"Hermes 未找到: {self.bin}", error_type="not_found", elapsed_ms=0)
        except Exception as e:
            logger.exception("Hermes cmd EXCEPTION | %s", ctx_str)
            get_tracker().finish_task(task_id, ok=False, elapsed_ms=0,
                                      error_type="exception")
            return HermesResult(ok=False, stderr=str(e)[:500], error_type="exception", elapsed_ms=0)

    # ── 私有 ──

    def _build_cmd(self, prompt: str, accept_hooks: bool = True) -> list:
        """构建 Hermes 命令行参数。

        小 prompt → CLI -z 直接传递；超大 prompt → stdin 管道，避免 OS ARG_MAX 限制。
        同时始终提供 stdin，作为 hermes 读取 prompt 的备用通道。
        """
        if len(prompt) > LARGE_PROMPT_THRESHOLD:
            logger.info("Large prompt (%d chars), using stdin passthrough", len(prompt))
            cmd = [self.bin, "--accept-hooks"] if accept_hooks else [self.bin]
        else:
            cmd = [self.bin, "-z", prompt]
            if accept_hooks:
                cmd.append("--accept-hooks")
        return cmd

    @staticmethod
    def _needs_stdin(prompt: str) -> bool:
        """判断 prompt 是否应通过 stdin 传递（避免 CLI 参数过长）。"""
        return len(prompt) > LARGE_PROMPT_THRESHOLD

    def _call_kwargs(self) -> dict:
        """子进程调用的额外参数：设置 cwd 到 Hermes 项目目录以加载 soul.md/agents.md/mcp.json。"""
        kwargs = {}
        if os.path.isdir(self.project_dir):
            kwargs["cwd"] = self.project_dir
        return kwargs

    def _get_version(self) -> str:
        """尝试获取 Hermes 版本号"""
        try:
            r = subprocess.run(
                [self.bin, "--version"],
                capture_output=True, text=True, timeout=10,
                encoding="utf-8", errors="replace",
            )
            return (r.stdout or r.stderr or "unknown").strip()
        except Exception:
            return "unknown"
