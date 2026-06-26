"""PaperRadar 用户认证模块
JWT token + bcrypt 密码哈希
"""
import os
import json
import hashlib
import hmac
import time
import base64
from typing import Optional
from datetime import datetime, timedelta

# JWT secret
SECRET_KEY = os.environ.get("PAPERRADAR_SECRET", "paperradar-default-secret-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRE_DAYS = 30


def hash_password(password: str) -> str:
    """密码哈希 (使用 hashlib 兼容无 bcrypt 环境)"""
    salt = os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}${h.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    """验证密码"""
    try:
        salt, h = hashed.split("$", 1)
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
        return hmac.compare_digest(check.hex(), h)
    except:
        return False


def create_token(user_id: int, username: str) -> str:
    """创建 JWT token"""
    header = base64.urlsafe_b64encode(json.dumps({"alg": ALGORITHM, "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload_data = {
        "sub": user_id,
        "username": username,
        "exp": int(time.time()) + TOKEN_EXPIRE_DAYS * 86400,
        "iat": int(time.time()),
    }
    payload = base64.urlsafe_b64encode(json.dumps(payload_data).encode()).rstrip(b"=").decode()
    msg = f"{header}.{payload}"
    sig = hmac.new(SECRET_KEY.encode(), msg.encode(), hashlib.sha256).digest()
    signature = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{msg}.{signature}"


def verify_token(token: str) -> Optional[dict]:
    """验证 JWT token, 返回 payload 或 None"""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, payload, signature = parts

        # 验证签名
        msg = f"{header}.{payload}"
        expected = hmac.new(SECRET_KEY.encode(), msg.encode(), hashlib.sha256).digest()
        expected_sig = base64.urlsafe_b64encode(expected).rstrip(b"=").decode()
        if not hmac.compare_digest(signature, expected_sig):
            return None

        # 解码 payload
        # 补齐 base64 padding
        payload += "=" * (4 - len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))

        # 检查过期
        if data.get("exp", 0) < time.time():
            return None

        return data
    except:
        return None
