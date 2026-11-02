import uvicorn

from backend.app import CONFIG


if __name__ == "__main__":
    uvicorn.run("backend.app:app", host=CONFIG["host"], port=CONFIG["port"], access_log=False)
