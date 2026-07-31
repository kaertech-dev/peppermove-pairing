# pairing_web_app.py
"""
Pepper EMS – Pairing Station (Web)
Run:  python app.py
Then open http://<host-ip>:5001 on any tablet browser on the same network.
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
ZPL_FILE    = os.path.join(BASE_DIR, "label.txt")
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


def check_mainboard(serial: str) -> dict | None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("check_mainboard"), (serial,))
            return cur.fetchone()


def check_suiteboard(serial: str) -> dict | None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("check_suiteboard"), (serial,))
            return cur.fetchone()


def get_pairing_records(limit: int = 50) -> list:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("get_pairing_records"), (limit,))
            return cur.fetchall()


def get_next_unit_count() -> int:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_query("get_unit_count"))
            row = cur.fetchone()
            return (row["cnt"] if row else 0) + 1


def _run_insert(query_name: str, record: dict) -> None:
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(_query(query_name), record)
            conn.commit()
        except pymysql.IntegrityError as e:
            raise RuntimeError(f"Duplicate or constraint error: {e}") from e


def insert_pairing(record: dict) -> None:
    _run_insert("insert_pairing", record)

def insert_depanel(record: dict) -> None:
    _run_insert("insert_depanel", record)

def insert_ems_main(record: dict) -> None:
    _run_insert("insert_ems_main", record)

# ─────────────────────────────────────────────
# SERIAL / BATCH CODE
# ─────────────────────────────────────────────

def _date_parts() -> tuple[str, str]:
    now = datetime.datetime.now()
    return str(now.year)[-2:], str(now.timetuple().tm_yday).zfill(3)

def build_serial_num(unit_count: int) -> str:
    year, jdate = _date_parts()
    return f"KPME{year}{jdate}{unit_count:04d}"

def build_batch_code(unit_count: int) -> str:
    year, jdate = _date_parts()
    group = str(((unit_count - 1) // 100) + 1).zfill(2)
    return f"{year}{jdate}{group}"

def parse_panel_sn(serial_num: str) -> str:
    return serial_num[:9]

def parse_series_num(serial_num: str) -> str:
    return serial_num[9:]

# ─────────────────────────────────────────────
# PRINTER
# ─────────────────────────────────────────────

PRINTER_NAME = _CFG.get("printer", "name", fallback="")

def load_zpl(path: str) -> str:
    if not os.path.exists(path):
        raise FileNotFoundError(f"ZPL file not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()

def inject_zpl_values(zpl: str, serial_num: str, batch_code: str) -> str:
    replacements = iter([serial_num, batch_code])

    def _replacer(m: re.Match) -> str:
        try:
            return f"{m.group(1)}{next(replacements)}{m.group(2)}"
        except StopIteration:
            return m.group(0)

    zpl = re.sub(r"(\^A0N,77,71\^FD)[^\^]+(\^FS)", _replacer, zpl)
    zpl = re.sub(
        r"(\^FD\\&\(01\)PEMS05\(10\))[^\^]+(\(21\))[^\^]+(\^FS)",
        lambda m: f"{m.group(1)}{batch_code}{m.group(2)}{serial_num}{m.group(3)}",
        zpl,
    )
    return zpl.replace("{DATE}", datetime.datetime.now().strftime("%Y %m %d"))

def build_qr_zpl(serial_num: str) -> str:
    zpl = load_zpl(QR_ZPL_FILE)
    return zpl.replace("{SERIAL}", serial_num)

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

# ── helpers ──────────────────────────────────

def _row_to_list(row: dict) -> list:
    return [
        row.get("serial_num", ""),
        row.get("po_num", ""),
        row.get("operator_en", ""),
        row.get("shift", ""),
        str(row.get("date_time", "")),
        row.get("main_board", ""),
        row.get("suitboard", ""),
        row.get("batch_code", ""),
        "PASS" if row.get("status") == 1 else "FAIL",
    ]

def _ok(data: dict) -> tuple:
    return jsonify({"ok": True, **data}), 200

def _err(msg: str, code: int = 400) -> tuple:
    return jsonify({"ok": False, "error": msg}), code

# ── routes ────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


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


@app.route("/api/check_mainboard", methods=["POST"])
def api_check_mainboard():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a mainboard serial.")
    try:
        rec = check_mainboard(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    if rec is None:
        return _err(f"Mainboard '{serial}' not found.")
    return _ok({"po_num": str(rec.get("po_num", ""))})


@app.route("/api/check_suiteboard", methods=["POST"])
def api_check_suiteboard():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a suiteboard serial.")
    try:
        rec = check_suiteboard(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    if rec is None:
        return _err(f"Suiteboard '{serial}' not found.")
    return _ok({"po_num": str(rec.get("po_num", ""))})


@app.route("/api/pair", methods=["POST"])
def api_pair():
    data         = request.json
    operator     = (data.get("operator") or "").strip()
    shift        = (data.get("shift") or "").strip()
    mb_serial    = (data.get("mainboard") or "").strip()
    sb_serial    = (data.get("suiteboard") or "").strip()
    mb_po        = (data.get("mb_po") or "").strip()
    sb_po        = (data.get("sb_po") or "").strip()

    if mb_po != sb_po:
        return _err(f"PO mismatch — Mainboard: {mb_po}, Suiteboard: {sb_po}")

    serial_num = ""
    try:
        unit_count = get_next_unit_count()
        serial_num = build_serial_num(unit_count)
        batch_code = build_batch_code(unit_count)
        now_str    = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        insert_pairing({
            "serial_num":  serial_num,
            "po_num":      mb_po,
            "operator_en": operator,
            "shift":       shift,
            "date_time":   now_str,
            "main_board":  mb_serial,
            "suitboard":   sb_serial,
            "batch_code":  batch_code,
            "remarks":     None,
            "status":      1,
        })
        insert_depanel({
            "serial_num":  serial_num,
            "panel_sn":    parse_panel_sn(serial_num),
            "po_num":      mb_po,
            "operator_en": operator,
            "shift":       shift,
            "date_time":   now_str,
            "series_num":  parse_series_num(serial_num),
        })
        insert_ems_main({
            "serial_num": serial_num,
            "po_num":     mb_po,
            "pairing":    1,
            "pretest":    0,
            "sewing":     0,
            "finaltest":  0,
            "packaging":  0,
        })
    except Exception as e:
        return _err(f"DB error: {e}", 500)

    # print_err = print_qr_label(serial_num)

    try:
        rows = get_pairing_records(50)
        table_rows = [_row_to_list(r) for r in rows]
    except Exception:
        table_rows = []

    return _ok({
        "serial_num":  serial_num,
        "batch_code":  batch_code,
        # "print_error": print_err,
        "table_rows":  table_rows,
    })


@app.route("/api/records", methods=["GET"])
def api_records():
    try:
        rows = get_pairing_records(50)
        return _ok({"table_rows": [_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)

# @app.route("/api/printer_status", methods=["GET"])
# def api_printer_status():
#     try:
#         available = [p[2] for p in win32print.EnumPrinters(
#             win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
#         )]
#     except Exception as e:
#         return _ok({"configured": PRINTER_NAME, "found": False, "available": [], "error": str(e)})

#     return _ok({
#         "configured": PRINTER_NAME,
#         "found":      PRINTER_NAME in available,
#         "available":  available,
#     })

# @app.route("/api/test_print", methods=["POST"])
# def api_test_print():
#     TEST_SERIAL = "KPME-TEST-0000"
#     err = print_qr_label(TEST_SERIAL)
#     if err:
#         return _err(f"Print failed: {err}")
#     return _ok({"message": f"Test label sent — Serial: {TEST_SERIAL}"})

# @app.route("/api/reprint", methods=["POST"])
# def api_reprint():
#     serial_num = (request.json.get("serial_num") or "").strip()
#     if not serial_num:
#         return _err("No serial number provided.")
#     err = print_qr_label(serial_num)
#     if err:
#         return _err(f"Print failed: {err}")
#     return _ok({"message": f"Label reprinted — Serial: {serial_num}"})
 
# if __name__ == "__main__":
#     from waitress import serve
#     import socket

#     host = "0.0.0.0"
#     port = 5001


#     hostname = socket.gethostname()
#     local_ip = socket.gethostbyname(hostname)
    
    
#     print(f"Starting server at http://{local_ip}:{port}")
#     serve(app, host=host, port=port)