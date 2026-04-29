import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import paramiko


REMOTE_UPDATE_SCRIPT = r"""
python3 - <<'PY'
import glob
import os
import sqlite3
import subprocess
import sys

provider = os.environ.get("ROTATE_PROVIDER", "").strip().lower()
api_key = os.environ.get("ROTATE_API_KEY", "").strip()
db_override = os.environ.get("ROTATE_DB_PATH", "").strip()

if provider not in ("deepseek", "qwen"):
    print("ERROR: provider must be deepseek or qwen")
    sys.exit(1)

if len(api_key) < 10:
    print("ERROR: api key length is invalid")
    sys.exit(1)

key_map = {
    "deepseek": "deepseek_api_key",
    "qwen": "qwen_api_key",
}
config_key = key_map[provider]

# Scan likely DB locations on server.
# Note: /root/*/file only matches one level under /root, NOT /root/consulting_v2.db
seen = set()
db_files = []


def add_path(p: str) -> None:
    p = os.path.normpath(p)
    if p and os.path.isfile(p) and p not in seen:
        db_files.append(p)
        seen.add(p)


if db_override:
    add_path(db_override)
    if not db_files:
        print(f"ERROR: ROTATE_DB_PATH not found or not a file: {db_override}")
        sys.exit(1)
else:
    # Explicit common paths (match backend/app/core/config.py: ROOT_DIR/../consulting_v2.db)
    for p in (
        "/root/consulting_v2.db",
        "/root/backend/../consulting_v2.db",
        "/root/GuankuLLM-v0.0.1/consulting_v2.db",
        "/root/guanku/consulting_v2.db",
        "/var/www/GuankuLLM/consulting_v2.db",
        "/var/www/GuankuLLM-v0.0.1/consulting_v2.db",
        "/opt/GuankuLLM/consulting_v2.db",
        "/srv/GuankuLLM/consulting_v2.db",
    ):
        add_path(p)

    patterns = [
        "/root/*/consulting_v2.db",
        "/root/*/*/consulting_v2.db",
        "/opt/*/consulting_v2.db",
        "/srv/*/consulting_v2.db",
        "/home/*/*/consulting_v2.db",
    ]
    for p in patterns:
        for item in glob.glob(p):
            add_path(item)

    try:
        result = subprocess.run(
            [
                "find", "/root", "/opt", "/home", "/var/www", "/srv",
                "-maxdepth", "7",
                "-name", "consulting_v2.db",
            ],
            shell=False,
            capture_output=True,
            text=True,
            timeout=45,
        )
        for line in (result.stdout or "").splitlines():
            line = line.strip()
            if line:
                add_path(line)
    except Exception as e:
        print(f"WARN: find fallback skipped: {e}")

    db_files = sorted(seen, key=lambda x: (len(x), x))

if not db_files:
    print("ERROR: no consulting_v2.db found (try setting custom path in tool)")
    sys.exit(1)

updated = 0
ok_paths = []
for db_path in db_files:
    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='systemconfig'")
        if not cur.fetchone():
            conn.close()
            continue

        cur.execute("SELECT key FROM systemconfig WHERE key=?", (config_key,))
        exists = cur.fetchone()
        if exists:
            cur.execute(
                "UPDATE systemconfig SET value=?, description=? WHERE key=?",
                (api_key, f"{provider} provider api key (managed by admin)", config_key),
            )
        else:
            cur.execute(
                "INSERT INTO systemconfig(key, value, description) VALUES(?, ?, ?)",
                (config_key, api_key, f"{provider} provider api key (managed by admin)"),
            )
        conn.commit()
        conn.close()
        updated += 1
        ok_paths.append(db_path)
    except Exception as e:
        print(f"WARN: {db_path} update failed: {e}")

if updated == 0:
    print("ERROR: no database updated")
    sys.exit(1)

masked = api_key[:4] + "***" + api_key[-4:]
paths_joined = "; ".join(ok_paths)
print(f"OK: provider={provider}, updated_db_count={updated}, db_paths=({paths_joined}), masked={masked}")
PY
"""


class RotateKeyApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Guanku API Key 轮换工具")
        self.root.geometry("560x470")
        self.root.resizable(False, False)

        self._build_ui()

    def _build_ui(self):
        frm = ttk.Frame(self.root, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="服务器地址/IP").grid(row=0, column=0, sticky=tk.W, pady=6)
        self.host_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.host_var, width=48).grid(row=0, column=1, sticky=tk.W)

        ttk.Label(frm, text="SSH端口").grid(row=1, column=0, sticky=tk.W, pady=6)
        self.port_var = tk.StringVar(value="22")
        ttk.Entry(frm, textvariable=self.port_var, width=12).grid(row=1, column=1, sticky=tk.W)

        ttk.Label(frm, text="服务器账号").grid(row=2, column=0, sticky=tk.W, pady=6)
        self.user_var = tk.StringVar(value="root")
        ttk.Entry(frm, textvariable=self.user_var, width=20).grid(row=2, column=1, sticky=tk.W)

        ttk.Label(frm, text="服务器密码").grid(row=3, column=0, sticky=tk.W, pady=6)
        self.password_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.password_var, show="*", width=48).grid(row=3, column=1, sticky=tk.W)

        ttk.Label(frm, text="Key类型").grid(row=4, column=0, sticky=tk.W, pady=6)
        self.provider_var = tk.StringVar(value="deepseek")
        provider_box = ttk.Combobox(
            frm,
            textvariable=self.provider_var,
            values=["deepseek", "qwen"],
            state="readonly",
            width=18,
        )
        provider_box.grid(row=4, column=1, sticky=tk.W)

        ttk.Label(frm, text="新的API Key").grid(row=5, column=0, sticky=tk.W, pady=6)
        self.key_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.key_var, show="*", width=48).grid(row=5, column=1, sticky=tk.W)

        ttk.Label(frm, text="数据库路径(可选)").grid(row=6, column=0, sticky=tk.W, pady=6)
        self.db_path_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.db_path_var, width=48).grid(row=6, column=1, sticky=tk.W)

        self.run_btn = ttk.Button(frm, text="执行轮换", command=self.on_rotate_click)
        self.run_btn.grid(row=7, column=1, sticky=tk.W, pady=(12, 8))

        ttk.Label(
            frm,
            text="说明：留空时自动在服务器上查找 consulting_v2.db；若仍失败可填绝对路径。",
            foreground="#444",
        ).grid(row=8, column=0, columnspan=2, sticky=tk.W, pady=(0, 8))

        ttk.Label(frm, text="执行日志").grid(row=9, column=0, sticky=tk.NW)
        self.log_text = tk.Text(frm, width=64, height=10, wrap=tk.WORD)
        self.log_text.grid(row=9, column=1, sticky=tk.W)
        self.log_text.configure(state=tk.DISABLED)

    def log(self, msg: str):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def on_rotate_click(self):
        host = self.host_var.get().strip()
        port_text = self.port_var.get().strip()
        username = self.user_var.get().strip()
        password = self.password_var.get()
        provider = self.provider_var.get().strip()
        api_key = self.key_var.get().strip()

        if not host or not username or not password or not provider or not api_key:
            messagebox.showerror("参数错误", "请完整填写服务器地址、账号、密码、Key类型和新Key。")
            return

        try:
            port = int(port_text)
        except ValueError:
            messagebox.showerror("参数错误", "SSH端口必须是数字。")
            return

        if len(api_key) < 10:
            messagebox.showerror("参数错误", "新的API Key长度不合法。")
            return

        confirm = messagebox.askyesno(
            "确认执行",
            f"确认将 {provider} 的Key轮换到服务器 {host} 吗？\n\n执行后请尽快在供应商后台禁用旧Key。",
        )
        if not confirm:
            return

        self.run_btn.configure(state=tk.DISABLED)
        db_path = self.db_path_var.get().strip()

        threading.Thread(
            target=self._do_rotate,
            args=(host, port, username, password, provider, api_key, db_path),
            daemon=True,
        ).start()

    def _do_rotate(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        provider: str,
        api_key: str,
        db_path: str,
    ):
        self.log(f"[INFO] 正在连接服务器 {host}:{port} ...")
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            client.connect(
                hostname=host,
                port=port,
                username=username,
                password=password,
                timeout=12,
                banner_timeout=12,
                auth_timeout=12,
            )
            self.log("[INFO] SSH连接成功，开始执行轮换 ...")

            parts = [
                f"export ROTATE_PROVIDER={json.dumps(provider)}",
                f"ROTATE_API_KEY={json.dumps(api_key)}",
            ]
            if db_path:
                parts.append(f"ROTATE_DB_PATH={json.dumps(db_path)}")
            command = " ".join(parts) + f"; {REMOTE_UPDATE_SCRIPT}"
            stdin, stdout, stderr = client.exec_command(command, timeout=120)
            out = stdout.read().decode("utf-8", errors="ignore").strip()
            err = stderr.read().decode("utf-8", errors="ignore").strip()
            code = stdout.channel.recv_exit_status()

            if out:
                self.log("[STDOUT]")
                self.log(out)
            if err:
                self.log("[STDERR]")
                self.log(err)

            if code == 0:
                self.log("[SUCCESS] Key轮换完成。")
                messagebox.showinfo("完成", "Key轮换成功。请立即在供应商后台禁用旧Key。")
                self.key_var.set("")
                self.password_var.set("")
            else:
                self.log(f"[ERROR] 远程执行失败，exit_code={code}")
                messagebox.showerror("失败", f"轮换失败，exit_code={code}。请查看日志。")
        except Exception as e:
            self.log(f"[ERROR] {e}")
            messagebox.showerror("失败", f"执行失败：{e}")
        finally:
            try:
                client.close()
            except Exception:
                pass
            self.run_btn.configure(state=tk.NORMAL)


def main():
    root = tk.Tk()
    app = RotateKeyApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
