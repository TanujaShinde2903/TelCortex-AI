from app import create_app
from app.extensions import socketio

app = create_app()

if __name__ == "__main__":
    print("=" * 55)
    print("  TelCortex AI — Telecom Intelligence Platform")
    print("  API running on http://localhost:4444")
    print("=" * 55)
    # debug=False: with debug=True, Werkzeug's DebuggedApplication + SocketIO middleware
    # can return 404 for some API routes (e.g. /api/command-center) over HTTP while
    # the app routes exist; use_reloader=False avoids duplicate listeners on Windows.
    socketio.run(
        app,
        host="0.0.0.0",
        port=4444,
        debug=False,
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )
