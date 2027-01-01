"""One-command launcher for BriefReady (local & cloud deployment)."""

import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    print("\n  BRIEFREADY — From unclear client requests to verified project briefs.")
    print(f"  Open in your browser: http://{host}:{port}\n")
    uvicorn.run("app.main:app", host=host, port=port, reload=not bool(os.getenv("PORT")))
