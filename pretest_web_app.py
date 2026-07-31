# pretest_web_app.py
"""
Pepper EMS – Pretest Station (Web)
Run:  python pretest_web_app.py
Then open http://<host-ip>:5002 on any tablet browser on the same network.
"""

import os
import re
import datetime
import configparser

import pymysql
# import win32print
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify

# ─────────────────────────────────────────────
# PATHS
# ─────────────────────────────────────────────

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.ini")
QR_ZPL_FILE = os.path.join(BASE_DIR, "qr_label.txt")

load_dotenv(os.path.join(BASE_DIR, ".env"))

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

def _load_ini(path: str) -> configparser.RawConfigParser:
    cfg = configparser.RawConfigParser()
    if not os.path.exists(path):
        raise FileNotFoundError(f"Config file not found: {path}")
    cfg.read(path, encoding="utf-8")
    return cfg

_CFG = _load_ini(CONFIG_FILE)

def _tables() -> dict[str, str]:
    return dict(_CFG["tables"])

def _query(name: str) -> str:
    raw = _CFG.get("queries", name)
    raw = "\n".join(line.strip() for line in raw.strip().splitlines())
    return raw.format(**_tables())

# ─────────────────────────────────────────────
# DATABASE
# ─────────────────────────────────────────────

DB_HOST = os.getenv("DB_HOST") or _CFG.get("database", "host",     fallback="192.168.1.38")
DB_PORT = int(os.getenv("DB_PORT") or _CFG.get("database", "port", fallback="3306"))
DB_USER = os.getenv("DB_USER") or _CFG.get("database", "user",     fallback="labeling")
DB_PASS = os.getenv("DB_PASSWORD") or _CFG.get("database", "password", fallback="labeling")


def get_conn() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT,
        user=DB_USER, password=DB_PASS,
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
    )


def check_operator(emp_num: str) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("check_operator"), (emp_num,))
            return cur.fetchone() is not None


def check_serial_in_ems(serial_num: str) -> dict | None:
    """Check if serial exists in ems_main and return its row."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("check_ems_main"), (serial_num,))
            return cur.fetchone()


def get_pretest_records(limit: int = 50) -> list:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("get_pretest_records"), (limit,))
            return cur.fetchall()


def insert_pretest(record: dict) -> None:
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(_query("insert_pretest"), record)
            conn.commit()
        except pymysql.IntegrityError as e:
            raise RuntimeError(f"Duplicate or constraint error: {e}") from e


def update_ems_pretest(serial_num: str, status: int) -> None:
    """Update the pretest column in ems_main."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("update_ems_pretest"), (status, serial_num))
        conn.commit()

# ─────────────────────────────────────────────
# PRINTER
# ─────────────────────────────────────────────

# PRINTER_NAME = _CFG.get("printer", "name", fallback="")

# def load_zpl(path: str) -> str:
#     if not os.path.exists(path):
#         raise FileNotFoundError(f"ZPL file not found: {path}")
#     with open(path, "r", encoding="utf-8") as fh:
#         return fh.read()

# def build_qr_zpl(serial_num: str) -> str:
#     zpl = load_zpl(QR_ZPL_FILE)
#     return zpl.replace("{SERIAL}", serial_num)

# def printer_exists(name: str) -> bool:
#     printers = win32print.EnumPrinters(
#         win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
#     )
#     return name in {p[2] for p in printers}

# def send_to_printer(zpl: str, printer_name: str) -> None:
#     hp = win32print.OpenPrinter(printer_name)
#     try:
#         win32print.StartDocPrinter(hp, 1, ("ZPL Label", None, "RAW"))
#         win32print.StartPagePrinter(hp)
#         win32print.WritePrinter(hp, zpl.encode("utf-8"))
#         win32print.EndPagePrinter(hp)
#         win32print.EndDocPrinter(hp)
#     finally:
#         win32print.ClosePrinter(hp)

# def print_qr_label(serial_num: str) -> str | None:
#     """Print QR label. Returns error string or None on success."""
#     try:
#         if not PRINTER_NAME:
#             raise RuntimeError("No printer configured in config.ini [printer] name")
#         if not printer_exists(PRINTER_NAME):
#             raise RuntimeError(f"Printer '{PRINTER_NAME}' not found")
#         send_to_printer(build_qr_zpl(serial_num), PRINTER_NAME)
#         return None
#     except Exception as e:
#         return str(e)

# ─────────────────────────────────────────────
# FLASK APP
# ─────────────────────────────────────────────

app = Flask(__name__)

def _row_to_list(row: dict) -> list:
    return [
        row.get("serial_num", ""),
        row.get("po_num", ""),
        row.get("operator_en", ""),
        row.get("shift", ""),
        str(row.get("date_time", "")),
        row.get("remarks", "") or "",
        "PASS" if row.get("status") == 1 else "FAIL",
    ]

def _ok(data: dict) -> tuple:
    return jsonify({"ok": True, **data}), 200

def _err(msg: str, code: int = 400) -> tuple:
    return jsonify({"ok": False, "error": msg}), code

# ── routes ────────────────────────────────────

@app.route("/")
def index():
    return render_template("pretest.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    emp   = (request.json.get("operator") or "").strip().upper()
    shift = (request.json.get("shift") or "").strip()
    if not emp:
        return _err("Enter employee number.")
    try:
        if not check_operator(emp):
            return _err(f"Employee '{emp}' not found in database.")
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    return _ok({"operator": emp, "shift": shift})


@app.route("/api/check_serial", methods=["POST"])
def api_check_serial():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a serial number.")
    try:
        row = check_serial_in_ems(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)

    if row is None:
        return _err(f"Serial '{serial}' not found. Not yet paired?")

    # Check if pairing was completed
    if not row.get("pairing"):
        return _err(f"Serial '{serial}' has not completed pairing.")

    # Check if already passed pretest
    if row.get("pretest") == 1:
        return _err(f"Serial '{serial}' already passed pretest.")

    return _ok({
        "serial_num": serial,
        "po_num":     str(row.get("po_num", "")),
    })


@app.route("/api/submit", methods=["POST"])
def api_submit():
    data       = request.json
    operator   = (data.get("operator") or "").strip()
    shift      = (data.get("shift") or "").strip()
    serial_num = (data.get("serial_num") or "").strip()
    po_num     = (data.get("po_num") or "").strip()
    result     = (data.get("result") or "").strip().upper()   # "PASS" or "FAIL"
    remarks    = (data.get("remarks") or "").strip() or None

    if result not in ("PASS", "FAIL"):
        return _err("Invalid result value.")

    status  = 1 if result == "PASS" else 0
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        insert_pretest({
            "serial_num":  serial_num,
            "po_num":      po_num,
            "operator_en": operator,
            "shift":       shift,
            "date_time":   now_str,
            "remarks":     remarks,
            "status":      status,
        })
        # Only update ems_main to pretest=1 if PASS
        update_ems_pretest(serial_num, status)
    except Exception as e:
        return _err(f"DB error: {e}", 500)

    # print_err = None
    # if result == "PASS":
    #     print_err = print_qr_label(serial_num)

    try:
        rows = get_pretest_records(50)
        table_rows = [_row_to_list(r) for r in rows]
    except Exception:
        table_rows = []

    return _ok({
        "serial_num":  serial_num,
        "result":      result,
        # "print_error": print_err,
        "table_rows":  table_rows,
    })


@app.route("/api/records", methods=["GET"])
def api_records():
    try:
        rows = get_pretest_records(50)
        return _ok({"table_rows": [_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)


# if __name__ == "__main__":
#     from waitress import serve
#     import socket
#     host = "0.0.0.0"
#     port = 5006

#     hostname = socket.gethostname()
#     local_ip = socket.gethostbyname(hostname)

#     print(f"Starting server at http://{local_ip}:{port}")
#     serve(app, host=host, port=port)