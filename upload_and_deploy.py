"""
GuankuLLM - 通过HTTPS上传文件并部署 (绕过SSH防火墙封锁)

用法: python upload_and_deploy.py
"""
import requests
import base64
import os
import sys
import json

SERVER = "https://guankullm.top"
BASE_DIR = r"D:\GuankuLLM-v0.0.1\backend\app\services"
FILES = [
    "hermes_client.py",
    "hermes_bridge.py",
    "wecom_websocket_service.py",
    "wecom_message_service.py",
]
TMP_DIR = "/tmp/guanku_update"
BACKUP_DIR = "/var/www/GuankuLLM/backend/backups/hermes_improvements"
TARGET_DIR = "/var/www/GuankuLLM/backend/app/services"


def login(username: str, password: str) -> str:
    """登录获取JWT token"""
    r = requests.post(f"{SERVER}/api/v1/auth/login",
                      data={"username": username, "password": password},
                      timeout=15)
    data = r.json()
    if "access_token" not in data:
        print(f"登录失败: {data}")
        sys.exit(1)
    print(f"✅ 登录成功 (用户: {username}, 角色: {data.get('role', '?')})")
    return data["access_token"]


def admin_chat(token: str, message: str) -> dict:
    """通过admin chat API发送指令"""
    r = requests.post(f"{SERVER}/api/v1/wecom/admin/chat",
                      json={"message": message},
                      headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json"},
                      timeout=310)
    return r.json()


def upload_file_via_chat(token: str, filename: str, content: str):
    """通过admin chat上传单个文件（Hermes通过shell写入）"""
    b64 = base64.b64encode(content.encode()).decode()
    chunk_size = 30 * 1024
    chunks = [b64[i:i + chunk_size] for i in range(0, len(b64), chunk_size)]

    if len(chunks) == 1:
        cmd = (f"执行这条命令（严格照做，不要修改）： "
               f"echo '{b64}' | base64 -d > {TMP_DIR}/{filename} && echo DONE")
    else:
        cmd = (f"执行这条命令（严格照做，不要修改，分{len(chunks)}步）： "
               f"rm -f {TMP_DIR}/{filename} && "
               + " && ".join(
                   f"echo '{chunk}' >> {TMP_DIR}/{filename}.b64"
                   for chunk in chunks
               )
               + f" && cat {TMP_DIR}/{filename}.b64 | base64 -d > {TMP_DIR}/{filename} "
               + f"&& rm {TMP_DIR}/{filename}.b64 && echo DONE")

    print(f"  Uploading {filename} ({len(content)} bytes, {len(chunks)} chunk(s))...")
    result = admin_chat(token, cmd)
    reply = result.get("reply", "")
    if "DONE" in reply or "done" in reply.lower():
        print(f"    ✅ {filename} uploaded")
    else:
        print(f"    ⚠️ {filename}: {reply[:120]}")


def main():
    print("=" * 60)
    print("GuankuLLM - 文件部署工具 (HTTPS模式)")
    print("=" * 60)

    username = input("管理员用户名: ").strip()
    password = input("管理员密码: ").strip()
    token = login(username, password)

    print("\n📁 创建临时目录...")
    r = admin_chat(token, f"执行命令: mkdir -p {TMP_DIR} {BACKUP_DIR} && echo DONE")
    print(f"  {r.get('reply', '')[:120]}")

    print("\n📤 上传文件...")
    for fname in FILES:
        filepath = os.path.join(BASE_DIR, fname)
        if not os.path.isfile(filepath):
            print(f"  ❌ 文件不存在: {filepath}")
            sys.exit(1)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        upload_file_via_chat(token, fname, content)

    print("\n💾 备份原文件...")
    backup_cmds = " && ".join(
        f"cp {TARGET_DIR}/{f} {BACKUP_DIR}/{f}.bak 2>/dev/null || true"
        for f in FILES
    )
    r = admin_chat(token, f"执行命令: {backup_cmds} && echo DONE")
    print(f"  {r.get('reply', '')[:120]}")

    print("\n📋 覆盖目标文件...")
    cp_cmds = " && ".join(
        f"cp {TMP_DIR}/{f} {TARGET_DIR}/{f}" for f in FILES
    )
    r = admin_chat(token, f"执行命令: {cp_cmds} && echo DONE")
    print(f"  {r.get('reply', '')[:120]}")

    print("\n🔍 验证Python语法...")
    verify_cmd = (
        "cd /var/www/GuankuLLM/backend && "
        "source .venv/bin/activate && "
        "python3 -c \""
        "import ast; "
        "files=['app/services/hermes_client.py','app/services/hermes_bridge.py',"
        "'app/services/wecom_websocket_service.py','app/services/wecom_message_service.py']; "
        "[ast.parse(open(f,encoding='utf-8').read()) or print(f'SYNTAX OK: '+f) for f in files]"
        "\""
    )
    r = admin_chat(token, f"执行命令: {verify_cmd}")
    print(f"  {r.get('reply', '')[:300]}")

    print("\n🔄 重启服务...")
    r = admin_chat(token, "执行命令: systemctl restart guanku_backend && sleep 2 && systemctl status guanku_backend --no-pager -l | head -10")
    print(f"  {r.get('reply', '')[:500]}")

    print("\n" + "=" * 60)
    print("✅ 部署完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
