import sys
import time
import webbrowser
import threading
import uvicorn


def open_browser():
    time.sleep(1.2)
    url = "http://127.0.0.1:8000"
    print(f"\n=======================================================")
    print(f" [JobMatch AI] Application UI running at: {url}")
    print(f" Opening default browser automatically...")
    print(f"=======================================================\n")
    try:
        webbrowser.open(url)
    except Exception as e:
        print(f"Could not open browser automatically: {e}")


if __name__ == "__main__":
    # Start browser opener in background thread
    threading.Thread(target=open_browser, daemon=True).start()

    # Run FastAPI / Uvicorn server
    uvicorn.run(
        "server.api:app",
        host="127.0.0.1",
        port=8000,
        log_level="info",
        reload=False
    )
