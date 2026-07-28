#!/usr/bin/env python3
"""GitHub 仓库创建、推送、配置 secret —— 一条龙"""

import os
import json
import subprocess
import requests

TOKEN = os.environ.get("GITHUB_TOKEN", "")
USERNAME = os.environ.get("GITHUB_USER", "zidane-xd")
REPO_NAME = os.environ.get("GITHUB_REPO", "kingmed-daily-report")
WECOM_KEY = os.environ.get("WECOM_KEY", "")
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

HEADERS = {
    "Authorization": f"token {TOKEN}",
    "Accept": "application/vnd.github+json",
}

API_BASE = "https://api.github.com"


def create_repo():
    """创建 GitHub 仓库"""
    print("[1/4] 创建仓库...")
    url = f"{API_BASE}/user/repos"
    data = {
        "name": REPO_NAME,
        "description": "金域医学沈阳 · 每日情报日报（云端兜底版）",
        "private": False,
        "auto_init": False,
    }
    resp = requests.post(url, headers=HEADERS, json=data)
    if resp.status_code in (201, 200):
        print(f"  ✅ 仓库创建成功: {resp.json().get('html_url')}")
        return resp.json()["html_url"]
    elif resp.status_code == 422:
        print(f"  ⚠️ 仓库已存在，使用现有仓库")
        return f"https://github.com/{USERNAME}/{REPO_NAME}"
    else:
        print(f"  ❌ 创建失败: {resp.status_code} {resp.text}")
        raise Exception(f"Failed to create repo: {resp.text}")


def init_git_and_push():
    """初始化 git 并推送"""
    print("[2/4] 初始化 Git 并推送...")

    os.chdir(PROJECT_DIR)

    # 设置 git 用户信息
    subprocess.run(["git", "init"], check=True)
    subprocess.run(["git", "config", "user.name", USERNAME], check=True)
    subprocess.run(["git", "config", "user.email", "414832396@qq.com"], check=True)

    # 检查 remote 是否已存在
    result = subprocess.run(["git", "remote", "get-url", "origin"],
                            capture_output=True, text=True)
    remote_url = f"https://{USERNAME}:{TOKEN}@github.com/{USERNAME}/{REPO_NAME}.git"

    if result.returncode != 0:
        subprocess.run(["git", "remote", "add", "origin", remote_url], check=True)
    else:
        subprocess.run(["git", "remote", "set-url", "origin", remote_url], check=True)

    # 添加所有文件
    subprocess.run(["git", "add", "-A"], check=True)

    # 提交
    result = subprocess.run(["git", "commit", "-m", "初始化云端日报脚本"],
                            capture_output=True)
    if result.returncode != 0:
        print("  ⚠️ 没有新变更需要提交（或已是最新）")

    # 推送到 main 分支
    result = subprocess.run(
        ["git", "push", "-u", "origin", "main"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        # 试试 master
        result = subprocess.run(
            ["git", "push", "-u", "origin", "master"],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            # 强制推送到 main
            subprocess.run(
                ["git", "checkout", "-b", "main"],
                capture_output=True
            )
            subprocess.run(
                ["git", "push", "-u", "origin", "main", "--force"],
                check=True
            )
    print("  ✅ 代码推送成功")


def get_public_key():
    """获取仓库的 public key（用于加密 secret）"""
    print("[3/4] 获取仓库 public key...")
    url = f"{API_BASE}/repos/{USERNAME}/{REPO_NAME}/actions/secrets/public-key"
    resp = requests.get(url, headers=HEADERS)
    if resp.status_code == 200:
        data = resp.json()
        print("  ✅ Public key 获取成功")
        return data["key_id"], data["key"]
    else:
        print(f"  ❌ 获取失败: {resp.status_code}")
        raise Exception(f"Failed to get public key: {resp.text}")


def encrypt_secret(public_key, value):
    """使用 libsodium 加密 secret"""
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.backends import default_backend

    public_key_bytes = base64.b64decode(public_key)
    public_key_obj = serialization.load_der_public_key(
        public_key_bytes, backend=default_backend()
    )
    encrypted = public_key_obj.encrypt(
        value.encode(),
        padding.PKCS1v15()
    )
    return base64.b64encode(encrypted).decode()


def set_secret():
    """设置 WECOM_WEBHOOK_KEY secret"""
    print("[4/4] 设置 WECOM_WEBHOOK_KEY secret...")

    key_id, public_key = get_public_key()

    # 使用 PyNaCl 加密
    import base64
    try:
        import nacl.encoding
        import nacl.public
        public_key_bytes = base64.b64decode(public_key)
        sealed_box = nacl.public.SealedBox(nacl.public.PublicKey(public_key_bytes))
        encrypted_bytes = sealed_box.encrypt(WECOM_KEY.encode())
        encrypted_value = base64.b64encode(encrypted_bytes).decode()
    except ImportError:
        # fallback: 使用 cryptography
        encrypted_value = encrypt_secret_with_cryptography(public_key, WECOM_KEY)

    url = f"{API_BASE}/repos/{USERNAME}/{REPO_NAME}/actions/secrets/WECOM_WEBHOOK_KEY"
    data = {
        "encrypted_value": encrypted_value,
        "key_id": key_id,
    }
    resp = requests.put(url, headers=HEADERS, json=data)
    if resp.status_code in (201, 204):
        print("  ✅ WECOM_WEBHOOK_KEY 设置成功")
    else:
        print(f"  ❌ 设置失败: {resp.status_code} {resp.text}")


def encrypt_secret_with_cryptography(public_key_b64, value):
    """使用 cryptography 库加密 secret"""
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.backends import default_backend

    key_bytes = base64.b64decode(public_key_b64)
    public_key = serialization.load_der_public_key(key_bytes, backend=default_backend())
    encrypted = public_key.encrypt(
        value.encode(),
        padding.PKCS1v15()
    )
    return base64.b64encode(encrypted).decode()


def main():
    print("=" * 60)
    print("金域医学沈阳 · GitHub 部署工具")
    print("=" * 60)

    try:
        repo_url = create_repo()
        init_git_and_push()
        set_secret()

        print()
        print("=" * 60)
        print("🎉 部署完成！")
        print("=" * 60)
        print(f"仓库地址: {repo_url}")
        print(f"Actions 页面: {repo_url}/actions")
        print(f"Secret 配置: {repo_url}/settings/secrets/actions")
        print()
        print("> GitHub Actions 将在每天 8:30（北京时间）自动运行")
        print("> 你可以在 Actions 页面手动触发测试")

    except Exception as e:
        print(f"\n❌ 部署失败: {e}")
        raise


if __name__ == "__main__":
    main()
