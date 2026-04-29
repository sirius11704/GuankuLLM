import datetime
import json
import os
import posixpath
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import List

import paramiko
import tkinter as tk
from tkinter import ttk, messagebox


if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent


def _resolve_project_root() -> Path:
    candidates = [APP_DIR, APP_DIR.parent, Path.cwd()]
    for c in candidates:
        if (c / "backend").exists() and (c / "frontend").exists():
            return c
    return APP_DIR.parent


PROJECT_ROOT = _resolve_project_root()
STATE_FILE = APP_DIR / ".deploy_state.json"

INCLUDE_DIRS = ["backend", "frontend"]
EXCLUDE_SEGMENTS = {
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".git",
    "uploads",
    "build",
}
EXCLUDE_SUFFIXES = {".db", ".zip", ".pyc", ".log"}


def load_last_deploy_ts() -> float:
    if not STATE_FILE.exists():
        return 0.0
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return float(data.get("last_deploy_ts", 0.0))
    except Exception:
        return 0.0


def save_last_deploy_ts(ts: float) -> None:
    payload = {"last_deploy_ts": ts, "updated_at": datetime.datetime.now().isoformat()}
    STATE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def should_skip(path: Path) -> bool:
    try:
        rel = path.relative_to(PROJECT_ROOT)
    except ValueError:
        rel = path

    rel_parts = rel.parts
    # Keep frontend production artifacts; they must be deployed.
    if len(rel_parts) >= 2 and rel_parts[0] == "frontend" and rel_parts[1] == "dist":
        return False

    parts = set(rel_parts)
    if parts & EXCLUDE_SEGMENTS:
        return True
    if path.suffix.lower() in EXCLUDE_SUFFIXES:
        return True
    # Local packaging output should not be uploaded.
    if len(rel_parts) >= 1 and rel_parts[0] == "dist":
        return True
    return False


def collect_changed_files(last_deploy_ts: float) -> List[Path]:
    changed: List[Path] = []
    for include in INCLUDE_DIRS:
        base = PROJECT_ROOT / include
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if should_skip(path):
                continue
            if path.stat().st_mtime > last_deploy_ts:
                changed.append(path)
    return changed


def has_app_changes(files: List[Path]) -> bool:
    for p in files:
        try:
            rel = p.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            rel = p.as_posix()
        if rel.startswith("backend/") or rel.startswith("frontend/"):
            return True
    return False


def build_package(files: List[Path]) -> str:
    temp_fd, temp_zip = tempfile.mkstemp(prefix="guanku_update_", suffix=".zip")
    os.close(temp_fd)
    with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for abs_path in files:
            arc_name = abs_path.relative_to(PROJECT_ROOT).as_posix()
            zf.write(abs_path, arc_name)
    return temp_zip


class OneClickUpdateApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Guanku 一键更新部署工具")
        self.root.geometry("700x560")
        self.root.resizable(False, False)
        self._build_ui()

    def _build_ui(self):
        frm = ttk.Frame(self.root, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        self.host_var = tk.StringVar()
        self.port_var = tk.StringVar(value="22")
        self.user_var = tk.StringVar(value="root")
        self.password_var = tk.StringVar()
        # Based on recent server run logs, backend is started from /root/backend.
        # Deploying to /root keeps backend/frontend path alignment.
        self.remote_root_var = tk.StringVar(value="/root")
        self.service_var = tk.StringVar(value="guanku-backend")
        self.full_pack_var = tk.BooleanVar(value=False)

        row = 0
        for label, var, show in [
            ("服务器IP/域名", self.host_var, None),
            ("SSH端口", self.port_var, None),
            ("服务器账号", self.user_var, None),
            ("服务器密码", self.password_var, "*"),
            ("远程项目目录", self.remote_root_var, None),
            ("后端服务名(systemd)", self.service_var, None),
        ]:
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky=tk.W, pady=6)
            ttk.Entry(frm, textvariable=var, show=show, width=56).grid(row=row, column=1, sticky=tk.W)
            row += 1

        ttk.Checkbutton(
            frm,
            text="强制全量打包（不只增量）",
            variable=self.full_pack_var,
        ).grid(row=row, column=1, sticky=tk.W, pady=8)
        row += 1

        ttk.Label(
            frm,
            text=f"本地项目根目录: {PROJECT_ROOT}（仅部署 backend/frontend）",
            foreground="#444",
        ).grid(row=row, column=1, sticky=tk.W, pady=(0, 6))
        row += 1

        self.progress = ttk.Progressbar(frm, mode="determinate", maximum=100, length=520)
        self.progress.grid(row=row, column=1, sticky=tk.W, pady=10)
        row += 1

        self.status_var = tk.StringVar(value="待执行")
        ttk.Label(frm, textvariable=self.status_var).grid(row=row, column=1, sticky=tk.W)
        row += 1

        btn_frame = ttk.Frame(frm)
        btn_frame.grid(row=row, column=1, sticky=tk.W, pady=10)
        self.run_btn = ttk.Button(btn_frame, text="开始一键部署", command=self.on_run_click)
        self.run_btn.pack(side=tk.LEFT)

        row += 1
        ttk.Label(frm, text="执行日志").grid(row=row, column=0, sticky=tk.NW, pady=6)
        self.log_text = tk.Text(frm, width=76, height=18, wrap=tk.WORD)
        self.log_text.grid(row=row, column=1, sticky=tk.W)
        self.log_text.configure(state=tk.DISABLED)

    def log(self, text: str):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def set_progress(self, value: int, status: str):
        self.progress["value"] = value
        self.status_var.set(status)

    def on_run_click(self):
        host = self.host_var.get().strip()
        port = self.port_var.get().strip()
        user = self.user_var.get().strip()
        pwd = self.password_var.get()
        remote_root = self.remote_root_var.get().strip()
        service = self.service_var.get().strip()

        if not host or not port or not user or not pwd or not remote_root:
            messagebox.showerror("参数错误", "请完整填写服务器连接与部署参数。")
            return
        try:
            port_num = int(port)
        except ValueError:
            messagebox.showerror("参数错误", "SSH端口必须是数字。")
            return

        confirm = messagebox.askyesno(
            "确认部署",
            "将自动扫描本地更新、打包、上传并部署到线上。确认继续？",
        )
        if not confirm:
            return

        self.run_btn.configure(state=tk.DISABLED)
        threading.Thread(
            target=self._run_deploy,
            args=(host, port_num, user, pwd, remote_root, service, self.full_pack_var.get()),
            daemon=True,
        ).start()

    def _run_deploy(self, host: str, port: int, user: str, pwd: str, remote_root: str, service: str, full_pack: bool):
        temp_zip = None
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            self.set_progress(5, "扫描本地更新文件")
            last_ts = 0.0 if full_pack else load_last_deploy_ts()
            changed_files = collect_changed_files(last_ts)
            if not changed_files:
                self.log("[INFO] 未检测到增量更新文件。")
                self.log(f"[INFO] 扫描目录: {PROJECT_ROOT}")
                self.set_progress(100, "无变更，已结束")
                messagebox.showinfo("完成", "未检测到更新文件，无需部署。")
                return

            if not has_app_changes(changed_files):
                self.log("[WARN] 检测到的变更不包含 backend/frontend，已阻止部署。")
                for idx, p in enumerate(changed_files[:20], start=1):
                    self.log(f"[SKIP {idx}] {p.relative_to(PROJECT_ROOT).as_posix()}")
                self.set_progress(100, "无业务代码变更，已停止")
                messagebox.showwarning("已停止", "本次变更不包含 backend/frontend，未执行部署。")
                return

            self.log(f"[INFO] 本次打包文件数: {len(changed_files)}")
            for idx, p in enumerate(changed_files[:20], start=1):
                self.log(f"[CHANGED {idx}] {p.relative_to(PROJECT_ROOT).as_posix()}")
            if len(changed_files) > 20:
                self.log(f"[INFO] 其余 {len(changed_files) - 20} 个文件省略显示")
            self.set_progress(20, "正在打包更新文件")
            temp_zip = build_package(changed_files)
            pkg_name = os.path.basename(temp_zip)
            remote_pkg = posixpath.join("/tmp", pkg_name)

            self.set_progress(35, "连接服务器")
            client.connect(
                hostname=host,
                port=port,
                username=user,
                password=pwd,
                timeout=15,
                banner_timeout=15,
                auth_timeout=15,
            )
            self.log("[INFO] SSH连接成功")

            self.set_progress(50, "上传更新包")
            sftp = client.open_sftp()
            sftp.put(temp_zip, remote_pkg)
            sftp.close()
            self.log(f"[INFO] 上传完成: {remote_pkg}")

            self.set_progress(70, "远程解压并覆盖部署")
            q_remote_root = json.dumps(remote_root)
            q_remote_pkg = json.dumps(remote_pkg)
            q_service = json.dumps(service)
            q_check_file = json.dumps(posixpath.join(remote_root, "backend/app/main.py"))
            deploy_cmd = (
                "set -u;"
                "echo \"[REMOTE] deploy start\";"
                f"mkdir -p {q_remote_root} || {{ echo \"[REMOTE][ERROR] mkdir failed\"; exit 11; }};"
                f"if ! command -v unzip >/dev/null 2>&1; then echo \"[REMOTE][ERROR] unzip command missing\"; exit 12; fi;"
                f"if ! unzip -o {q_remote_pkg} -d {q_remote_root} >/tmp/guanku_unzip.log 2>&1; then "
                "echo \"[REMOTE][ERROR] unzip failed\"; "
                "echo \"[REMOTE] ---- unzip log begin ----\"; "
                "cat /tmp/guanku_unzip.log || true; "
                "echo \"[REMOTE] ---- unzip log end ----\"; "
                "exit 13; "
                "fi;"
                f"if [ ! -f {q_check_file} ]; then "
                "echo \"[REMOTE][ERROR] path validation failed: backend/app/main.py not found\"; "
                "echo \"[REMOTE] current backend listing:\"; "
                f"ls -la {q_remote_root}/backend || true; "
                "exit 14; "
                "fi;"
                "if command -v systemctl >/dev/null 2>&1; then "
                f"TARGET_SERVICE={q_service}; "
                "if ! systemctl list-unit-files --type=service | awk '{print $1}' | grep -qx \"${TARGET_SERVICE}.service\"; then "
                "if systemctl list-unit-files --type=service | awk '{print $1}' | grep -qx 'guanku_backend.service'; then "
                "TARGET_SERVICE='guanku_backend'; "
                "elif systemctl list-unit-files --type=service | awk '{print $1}' | grep -qx 'guanku-backend.service'; then "
                "TARGET_SERVICE='guanku-backend'; "
                "fi; "
                "fi; "
                "echo \"[REMOTE] target service: ${TARGET_SERVICE}\"; "
                "if ! systemctl restart \"${TARGET_SERVICE}\" 2>&1; then "
                "echo \"[REMOTE][ERROR] systemctl restart failed\"; "
                "echo \"[REMOTE] ---- systemctl status begin ----\"; "
                "systemctl status \"${TARGET_SERVICE}\" --no-pager -l 2>&1 || true; "
                "echo \"[REMOTE] ---- systemctl status end ----\"; "
                "echo \"[REMOTE] ---- candidate services begin ----\"; "
                "systemctl list-unit-files --type=service 2>&1 | awk '/guanku|backend|uvicorn|gunicorn/ {print}' | head -n 50 || true; "
                "echo \"[REMOTE] ---- candidate services end ----\"; "
                "echo \"[REMOTE] trying fallback uvicorn start ...\"; "
                "if [ -d /root/backend ] && [ -x /root/backend/.venv/bin/python ]; then "
                "pkill -f \"uvicorn app.main:app\" >/dev/null 2>&1 || true; "
                "pkill -f \"gunicorn\" >/dev/null 2>&1 || true; "
                "cd /root/backend || exit 16; "
                "nohup ./.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 >/root/backend.log 2>&1 & "
                "sleep 3; "
                "if pgrep -f \"uvicorn app.main:app\" >/dev/null 2>&1; then "
                "echo \"[REMOTE] fallback uvicorn start success\"; "
                "echo \"[REMOTE] ---- backend.log tail begin ----\"; "
                "tail -n 60 /root/backend.log 2>&1 || true; "
                "echo \"[REMOTE] ---- backend.log tail end ----\"; "
                "else "
                "echo \"[REMOTE][ERROR] fallback uvicorn start failed\"; "
                "tail -n 120 /root/backend.log 2>&1 || true; "
                "exit 17; "
                "fi; "
                "else "
                "echo \"[REMOTE][ERROR] fallback path /root/backend or python venv not found\"; "
                "exit 18; "
                "fi; "
                "fi; "
                "else "
                "echo \"[REMOTE][WARN] systemctl not found, skip service restart\"; "
                "fi;"
                f"rm -f {q_remote_pkg} || true;"
                "echo \"DEPLOY_OK\";"
            )
            _, stdout, stderr = client.exec_command(deploy_cmd, timeout=120)
            out = stdout.read().decode("utf-8", errors="ignore")
            err = stderr.read().decode("utf-8", errors="ignore")
            code = stdout.channel.recv_exit_status()

            if out.strip():
                self.log("[STDOUT]")
                self.log(out.strip())
            if err.strip():
                self.log("[STDERR]")
                self.log(err.strip())

            if code != 0 or "DEPLOY_OK" not in out:
                self.log(f"[ERROR] 远程部署退出码: {code}")
                self.set_progress(100, "部署失败")
                messagebox.showerror("失败", "远程部署失败，请查看日志。")
                return

            save_last_deploy_ts(datetime.datetime.now().timestamp())
            self.set_progress(100, "部署完成")
            self.log("[SUCCESS] 部署完成")
            messagebox.showinfo("成功", "一键打包上传部署完成。")
        except Exception as e:
            self.log(f"[ERROR] {e}")
            self.set_progress(100, "执行失败")
            messagebox.showerror("失败", f"执行失败：{e}")
        finally:
            try:
                client.close()
            except Exception:
                pass
            if temp_zip and os.path.exists(temp_zip):
                try:
                    os.remove(temp_zip)
                except Exception:
                    pass
            self.run_btn.configure(state=tk.NORMAL)


def main():
    root = tk.Tk()
    OneClickUpdateApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
