# station_select_app.py
"""
Pepper EMS – Station Selector Landing Page
Run:  python station_select_app.py
Then open http://<host-ip>:5005 on any tablet — operators pick their station
and are redirected to the correct port automatically.
"""

import os
from flask import Flask, render_template

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)

@app.route("/")
def index():
    return render_template("select_station.html")

if __name__ == "__main__":
    import socket
    from waitress import serve

    host = "0.0.0.0"
    port = 5005

    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print(f"Starting server at http://{local_ip}:{port}")
    serve(app, host=host, port=port)