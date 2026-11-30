import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

COOKIE_NAME = "mri_viewer_session"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
VALID_MODES = {"none", "password", "users"}
VALID_ROLES = {"admin", "reviewer", "viewer"}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt_bytes.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    parts = stored.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(derived, expected)


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


class LoginInput(BaseModel):
    username: str = ""
    password: str = ""


class AuthManager:
    def __init__(self, config_getter, secret_dir: Path):
        self._config_getter = config_getter
        self._secret_dir = secret_dir
        self._cached_secret: str | None = None
        self._rate_lock = threading.Lock()
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _auth_cfg(self) -> dict:
        cfg = self._config_getter()
        auth = dict(cfg.get("auth", {}))
        if env_mode := os.environ.get("MRI_VIEWER_AUTH_MODE"):
            auth["mode"] = env_mode.strip().lower()
        if env_secret := os.environ.get("MRI_VIEWER_SESSION_SECRET"):
            auth["session_secret"] = env_secret
        if env_allow := os.environ.get("MRI_VIEWER_ALLOW_UNAUTH_REMOTE"):
            auth["allow_unauthenticated_remote"] = env_allow.strip().lower() in ("1", "true", "yes")
        return auth

    @property
    def mode(self) -> str:
        value = str(self._auth_cfg().get("mode", "none")).lower()
        return value if value in VALID_MODES else "none"

    @property
    def ttl_seconds(self) -> int:
        hours = float(self._auth_cfg().get("session_ttl_hours", 168))
        return max(60, int(hours * 3600))

    @property
    def cookie_secure(self) -> bool:
        return bool(self._auth_cfg().get("cookie_secure", False))

    def _secret(self) -> bytes:
        configured = str(self._auth_cfg().get("session_secret", "") or "").strip()
        if configured:
            return configured.encode("utf-8")
        if self._cached_secret:
            return self._cached_secret.encode("utf-8")
        secret_file = self._secret_dir / ".session-secret"
        if secret_file.exists():
            self._cached_secret = secret_file.read_text(encoding="utf-8").strip()
            if self._cached_secret:
                return self._cached_secret.encode("utf-8")
        self._secret_dir.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        self._cached_secret = generated
        return generated.encode("utf-8")

    def check_remote_auth_safety(self, host: str):
        cfg = self._auth_cfg()
        if host not in LOCAL_HOSTS and self.mode == "none" and not cfg.get("allow_unauthenticated_remote", False):
            raise RuntimeError(
                "Refusing to bind non-localhost host without authentication. "
                "Set host to 127.0.0.1, configure auth.mode (password/users) in config.json, "
                "or explicitly set auth.allow_unauthenticated_remote=true (or MRI_VIEWER_ALLOW_UNAUTH_REMOTE=1)."
            )

    def _sign_token(self, username: str, role: str) -> str:
        payload = json.dumps({"u": username, "r": role, "exp": int(time.time()) + self.ttl_seconds}, separators=(",", ":")).encode("utf-8")
        body = _b64_encode(payload)
        sig = hmac.new(self._secret(), body.encode("ascii"), hashlib.sha256).digest()
        return f"{body}.{_b64_encode(sig)}"

    def _verify_token(self, token: str | None) -> dict | None:
        if not token or "." not in token:
            return None
        try:
            body, sig_b64 = token.split(".", 1)
            expected = hmac.new(self._secret(), body.encode("ascii"), hashlib.sha256).digest()
            actual = _b64_decode(sig_b64)
            if not hmac.compare_digest(expected, actual):
                return None
            payload = json.loads(_b64_decode(body).decode("utf-8"))
            if int(payload.get("exp", 0)) <= int(time.time()):
                return None
            role = payload.get("r")
            username = payload.get("u")
            if not username or role not in VALID_ROLES:
                return None
            return {"username": str(username), "role": str(role)}
        except Exception:
            return None

    def current_user(self, request: Request) -> dict | None:
        if self.mode == "none":
            return {"username": "local", "role": "admin"}
        return self._verify_token(request.cookies.get(COOKIE_NAME))

    def _client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _check_rate_limit(self, ip: str):
        now = time.monotonic()
        with self._rate_lock:
            queue = self._failures[ip]
            while queue and now - queue[0] > 300.0:
                queue.popleft()
            if len(queue) >= 10:
                raise HTTPException(429, "尝试次数过多，请稍后再试")

    def _record_failure(self, ip: str):
        now = time.monotonic()
        with self._rate_lock:
            queue = self._failures[ip]
            while queue and now - queue[0] > 300.0:
                queue.popleft()
            queue.append(now)

    def _clear_failures(self, ip: str):
        with self._rate_lock:
            self._failures.pop(ip, None)

    def authenticate(self, username: str, password: str) -> dict | None:
        mode = self.mode
        cfg = self._auth_cfg()
        if mode == "none":
            return {"username": "local", "role": "admin"}
        if mode == "password":
            env_pwd = os.environ.get("MRI_VIEWER_PASSWORD")
            pwd_hash = str(cfg.get("password_hash", "") or "")
            valid = False
            if env_pwd is not None and env_pwd != "":
                valid = hmac.compare_digest(password, env_pwd)
            elif pwd_hash:
                valid = verify_password(password, pwd_hash)
            return {"username": "user", "role": "admin"} if valid else None
        if mode == "users":
            clean_user = username.strip()
            for entry in cfg.get("users", []):
                if entry.get("username") == clean_user and verify_password(password, str(entry.get("password_hash", ""))):
                    role = entry.get("role", "viewer")
                    return {"username": clean_user, "role": role if role in VALID_ROLES else "viewer"}
            return None
        return None

    def make_router(self) -> APIRouter:
        router = APIRouter()

        @router.get("/api/auth/status")
        def auth_status(request: Request):
            user = self.current_user(request)
            return {"mode": self.mode, "authenticated": user is not None, "user": user}

        @router.post("/api/auth/login")
        def auth_login(body: LoginInput, request: Request, response: Response):
            if self.mode == "none":
                user = {"username": "local", "role": "admin"}
                return {"mode": self.mode, "authenticated": True, "user": user}
            ip = self._client_ip(request)
            self._check_rate_limit(ip)
            user = self.authenticate(body.username, body.password)
            if user is None:
                self._record_failure(ip)
                raise HTTPException(401, "用户名或密码错误")
            self._clear_failures(ip)
            token = self._sign_token(user["username"], user["role"])
            response.set_cookie(
                key=COOKIE_NAME,
                value=token,
                httponly=True,
                samesite="lax",
                secure=self.cookie_secure,
                path="/",
                max_age=self.ttl_seconds,
            )
            return {"mode": self.mode, "authenticated": True, "user": user}

        @router.post("/api/auth/logout")
        def auth_logout(response: Response):
            response.delete_cookie(key=COOKIE_NAME, path="/", samesite="lax")
            return {"ok": True}

        return router


def make_dependencies(manager: AuthManager):
    def require_auth(request: Request) -> dict:
        user = manager.current_user(request)
        if user is None:
            raise HTTPException(401, "请先登录")
        return user

    def require_reviewer(user: dict = Depends(require_auth)) -> dict:
        if user["role"] not in ("admin", "reviewer"):
            raise HTTPException(403, "当前账号没有评分权限")
        return user

    def require_admin(user: dict = Depends(require_auth)) -> dict:
        if user["role"] != "admin":
            raise HTTPException(403, "需要管理员权限")
        return user

    return require_auth, require_reviewer, require_admin


def _cli():
    parser = argparse.ArgumentParser(description="MRI Viewer 认证工具")
    sub = parser.add_subparsers(dest="command", required=True)
    hp = sub.add_parser("hash-password", help="生成 scrypt 密码哈希")
    hp.add_argument("--password", default="", help="明文密码（不传则交互式输入）")
    args = parser.parse_args()
    if args.command == "hash-password":
        pwd = args.password or getpass.getpass("输入密码: ")
        if not pwd:
            print("密码不能为空", file=sys.stderr)
            raise SystemExit(1)
        print(hash_password(pwd))


if __name__ == "__main__":
    _cli()
