import uvicorn
from backend.app import CONFIG, auth_manager

if __name__ == "__main__":
    host = CONFIG.get("host", "127.0.0.1")
    port = int(CONFIG.get("port", 8765))
    auth_manager.check_remote_auth_safety(host)
    uvicorn.run("backend.app:app", host=host, port=port, access_log=False, timeout_graceful_shutdown=2)
