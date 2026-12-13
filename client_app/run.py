"""Entry point:  python run.py   (Client UI on http://127.0.0.1:5000)"""
import os

from leave_client import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.getenv("CLIENT_HOST", "127.0.0.1"),
        port=int(os.getenv("CLIENT_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        use_reloader=False,
    )
