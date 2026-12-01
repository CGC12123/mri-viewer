[← 返回主页](../README_ZH.md) · 简体中文 | [English](configuration_en.md)

# 服务配置、登录认证与远程访问

项目根目录提供了脱敏模板 [`config.example.json`](../config.example.json)，可复制为 `config.json`（默认已被 `.gitignore` 忽略）后按服务器实际路径修改。

## `config.json` 完整示例

```json
{
  "datasets": [
    {
      "id": "curated",
      "name": "Example dataset",
      "root": "/path/to/data/reference"
    }
  ],
  "inference_sources": [
    {
      "id": "baseline",
      "name": "Baseline Model",
      "root": "/path/to/runs/baseline/inference"
    }
  ],
  "browse_roots": ["/path/to/data", "/path/to/runs"],
  "host": "127.0.0.1",
  "port": 8765,
  "auth": {
    "mode": "none",
    "allow_unauthenticated_remote": false,
    "session_ttl_hours": 168,
    "cookie_secure": false,
    "password_hash": "",
    "users": []
  }
}
```

### 字段说明

- `datasets`：预设参考数据集列表。`id` 须唯一（阅片页优先打开 `curated`，不存在则自动回退到首个可用数据集）；`root` 指向包含 `cases.json` 的目录。
- `inference_sources`：预设推理结果目录列表。
- `browse_roots`：允许界面目录选择器与 API 访问的服务器目录白名单。**请仅填写存放数据集与推理结果的最小目录集合**，避免开放整个用户主目录。
- `config.json` 与 `.run/viewer-state.json` 采用**双层合并**机制：
  - `config.json` 作为基础配置只读加载；`.run/viewer-state.json` 仅保存运行时新增项、名称/路径覆盖与隐藏列表。
  - 后续往 `config.json` 新增推理源会自动出现在界面中；界面中的编辑或删除也会持久保留而不互相覆盖。
  - 若某个配置的目录暂时不可达，系统会优雅降级并在前端标记「不可用」，不会阻止服务启动。

---

## 登录认证与角色权限（RBAC）

支持三种认证模式（通过 `auth.mode` 配置，也可通过环境变量 `MRI_VIEWER_AUTH_MODE` 临时覆盖）：

| 模式 | 适用场景 | 说明 |
| --- | --- | --- |
| `none` | 本机访问 / SSH 端口转发 | 无需登录；仅建议与 `host: "127.0.0.1"` 配合使用 |
| `password` | 个人或小团队临时共享 | 单访问密码登录，使用 `auth.password_hash`（或环境变量 `MRI_VIEWER_PASSWORD`） |
| `users` | 多人协作阅片 / 盲评 | 在 `auth.users` 中配置独立账号、密码哈希与角色权限 |

### 1. 生成密码哈希（`scrypt`）

切勿在 `config.json` 中存放明文密码。使用内置 CLI 生成 `scrypt` 哈希：

```bash
python -m backend.auth hash-password
```

将输出的 `scrypt$...` 字符串填入 `auth.password_hash` 或 `auth.users[*].password_hash`。

### 2. 多用户与角色说明（`mode: "users"`）

```json
"auth": {
  "mode": "users",
  "allow_unauthenticated_remote": false,
  "session_ttl_hours": 168,
  "cookie_secure": false,
  "users": [
    { "username": "admin", "password_hash": "scrypt$...", "role": "admin" },
    { "username": "doctor", "password_hash": "scrypt$...", "role": "reviewer" },
    { "username": "guest", "password_hash": "scrypt$...", "role": "viewer" }
  ]
}
```

- `admin`：拥有全部权限（阅片、评分、增删改数据集/对比方法、服务器目录浏览）。
- `reviewer`：可阅片并提交/保存病例评分与备注，隐藏目录浏览与配置修改操作。
- `viewer`：仅只读阅片与对比查看。

### 3. 安全护栏与会话机制

- 登录成功后下发 `HttpOnly` + `SameSite=Lax` HMAC-SHA256 签名 Cookie（`mri_viewer_session`），登录失败连续 10 次触发 300 秒 IP 限流（HTTP 429）。
- **非本机启动保护**：当 `host` 设为 `0.0.0.0` 等非本机地址且 `auth.mode` 为 `none` 时，`run.py` 默认拒绝启动（除非显式设置 `allow_unauthenticated_remote: true` 或 `MRI_VIEWER_ALLOW_UNAUTH_REMOTE=1`）。

---

## 访问方式与环境变量

| 使用场景 | `host` | 建议 `auth.mode` | 浏览器访问地址 |
| --- | --- | --- | --- |
| 服务器本机访问 | `127.0.0.1` | `none` | `http://127.0.0.1:8765/` |
| SSH 隧道转发访问 | `127.0.0.1` | `none` | `http://127.0.0.1:18765/` |
| 内网其他电脑直连 | `0.0.0.0` | `password` / `users` | `http://SERVER_IP:8765/` |

SSH 端口转发命令（在本地电脑终端运行）：

```bash
ssh -p SSH_PORT -N -L 18765:127.0.0.1:8765 USER@SERVER_IP
```

常用环境变量：

- `MRI_VIEWER_CONFIG`：指定自定义配置文件路径（默认 `./config.json`）。
- `MRI_VIEWER_STATE`：指定运行时状态文件路径（默认 `./.run/viewer-state.json`）。
- `MRI_VIEWER_AUTH_MODE` / `MRI_VIEWER_PASSWORD` / `MRI_VIEWER_SESSION_SECRET` / `MRI_VIEWER_ALLOW_UNAUTH_REMOTE`：覆盖对应认证配置项。
