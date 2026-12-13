"""Entry point:  python run.py   (API on http://127.0.0.1:5001)"""
import os

from leave_api import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "5001")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        use_reloader=False,
    )
