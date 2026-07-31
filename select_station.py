# station_select_app.py
"""
Pepper EMS – Single-port station selector
Run:  python select_station.py
Then open http://<host-ip>:5005 on any tablet.
The selector now serves all station pages from one port.
"""

import datetime
import os

# import win32print
from flask import Flask, jsonify, render_template, request

from finaltest_web_app import (
    check_operator as final_check_operator,
    check_serial_in_ems as final_check_serial,
    get_finaltest_records,
    insert_finaltest,
    update_ems_finaltest,
    _row_to_list as final_row_to_list,
)
from pairing_web_app import (
    build_batch_code,
    build_serial_num,
    check_mainboard,
    check_operator as pairing_check_operator,
    check_suiteboard,
    get_next_unit_count,
    get_pairing_records,
    insert_depanel,
    insert_ems_main,
    insert_pairing,
    parse_panel_sn,
    parse_series_num,
    # PRINTER_NAME,
    # print_qr_label,
    _row_to_list as pairing_row_to_list,
)
from pretest_web_app import (
    check_operator as pretest_check_operator,
    check_serial_in_ems as pretest_check_serial,
    get_pretest_records,
    insert_pretest,
    update_ems_pretest,
    _row_to_list as pretest_row_to_list,
)
from sewing_web_app import (
    check_operator as sewing_check_operator,
    check_serial_in_ems as sewing_check_serial,
    get_sewing_records,
    insert_sewing,
    update_ems_sewing,
    _row_to_list as sewing_row_to_list,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)


def _ok(data: dict):
    return jsonify({"ok": True, **data}), 200


def _err(msg: str, code: int = 400):
    return jsonify({"ok": False, "error": msg}), code


@app.route("/")
def index():
    return render_template("select_station.html")


@app.route("/pairing")
def pairing_page():
    return render_template("index.html")


@app.route("/pairing/api/login", methods=["POST"])
def pairing_api_login():
    emp = (request.json.get("operator") or "").strip().upper()
    shift = (request.json.get("shift") or "").strip()
    if not emp:
        return _err("Enter employee number.")
    try:
        if not pairing_check_operator(emp):
            return _err(f"Employee '{emp}' not found in database.")
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    return _ok({"operator": emp, "shift": shift})


@app.route("/pairing/api/check_mainboard", methods=["POST"])
def pairing_api_check_mainboard():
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


@app.route("/pairing/api/check_suiteboard", methods=["POST"])
def pairing_api_check_suiteboard():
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


@app.route("/pairing/api/pair", methods=["POST"])
def pairing_api_pair():
    data = request.json
    operator = (data.get("operator") or "").strip()
    shift = (data.get("shift") or "").strip()
    mb_serial = (data.get("mainboard") or "").strip()
    sb_serial = (data.get("suiteboard") or "").strip()
    mb_po = (data.get("mb_po") or "").strip()
    sb_po = (data.get("sb_po") or "").strip()
    print_err = None  # printing disabled
    if mb_po != sb_po:
        return _err(f"PO mismatch — Mainboard: {mb_po}, Suiteboard: {sb_po}")

    try:
        unit_count = get_next_unit_count()
        serial_num = build_serial_num(unit_count)
        batch_code = build_batch_code(unit_count)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        insert_pairing({
            "serial_num": serial_num,
            "po_num": mb_po,
            "operator_en": operator,
            "shift": shift,
            "date_time": now_str,
            "main_board": mb_serial,
            "suitboard": sb_serial,
            "batch_code": batch_code,
            "remarks": None,
            "status": 1,
        })
        insert_depanel({
            "serial_num": serial_num,
            "panel_sn": parse_panel_sn(serial_num),
            "po_num": mb_po,
            "operator_en": operator,
            "shift": shift,
            "date_time": now_str,
            "series_num": parse_series_num(serial_num),
        })
        insert_ems_main({
            "serial_num": serial_num,
            "po_num": mb_po,
            "pairing": 1,
            "pretest": 0,
            "sewing": 0,
            "finaltest": 0,
            "packaging": 0,
        })
    except Exception as e:
        return _err(f"DB error: {e}", 500)

    # print_err = print_qr_label(serial_num)
    try:
        rows = get_pairing_records(50)
        table_rows = [pairing_row_to_list(r) for r in rows]
    except Exception:
        table_rows = []

    return _ok({
        "serial_num": serial_num,
        "batch_code": batch_code,
        "print_error": print_err,
        "table_rows": table_rows,
    })


@app.route("/pairing/api/records", methods=["GET"])
def pairing_api_records():
    try:
        rows = get_pairing_records(50)
        return _ok({"table_rows": [pairing_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)


# @app.route("/pairing/api/printer_status", methods=["GET"])
# def pairing_api_printer_status():
#     try:
#         available = [p[2] for p in win32print.EnumPrinters(
#             win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
#         )]
#     except Exception as e:
#         return _ok({"configured": PRINTER_NAME, "found": False, "available": [], "error": str(e)})

#     return _ok({"configured": PRINTER_NAME, "found": PRINTER_NAME in available, "available": available})


# @app.route("/pairing/api/test_print", methods=["POST"])
# def pairing_api_test_print():
#     err = print_qr_label("KPME-TEST-0000")
#     if err:
#         return _err(f"Print failed: {err}")
#     return _ok({"message": "Test label sent — Serial: KPME-TEST-0000"})


# @app.route("/pairing/api/reprint", methods=["POST"])
# def pairing_api_reprint():
#     serial_num = (request.json.get("serial_num") or "").strip()
#     if not serial_num:
#         return _err("No serial number provided.")
#     err = print_qr_label(serial_num)
#     if err:
#         return _err(f"Print failed: {err}")
#     return _ok({"message": f"Label reprinted — Serial: {serial_num}"})


@app.route("/pretest")
def pretest_page():
    return render_template("pretest.html")


@app.route("/pretest/api/login", methods=["POST"])
def pretest_api_login():
    emp = (request.json.get("operator") or "").strip().upper()
    shift = (request.json.get("shift") or "").strip()
    if not emp:
        return _err("Enter employee number.")
    try:
        if not pretest_check_operator(emp):
            return _err(f"Employee '{emp}' not found in database.")
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    return _ok({"operator": emp, "shift": shift})


@app.route("/pretest/api/check_serial", methods=["POST"])
def pretest_api_check_serial():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a serial number.")
    try:
        row = pretest_check_serial(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    if row is None:
        return _err(f"Serial '{serial}' not found. Not yet paired?")
    if not row.get("pairing"):
        return _err(f"Serial '{serial}' has not completed pairing.")
    if row.get("pretest") == 1:
        return _err(f"Serial '{serial}' already passed pretest.")
    return _ok({"serial_num": serial, "po_num": str(row.get("po_num", ""))})


@app.route("/pretest/api/submit", methods=["POST"])
def pretest_api_submit():
    data = request.json
    operator = (data.get("operator") or "").strip()
    shift = (data.get("shift") or "").strip()
    serial_num = (data.get("serial_num") or "").strip()
    po_num = (data.get("po_num") or "").strip()
    result = (data.get("result") or "").strip().upper()
    remarks = (data.get("remarks") or "").strip() or None
    if result not in ("PASS", "FAIL"):
        return _err("Invalid result value.")
    status = 1 if result == "PASS" else 0
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        insert_pretest({"serial_num": serial_num, "po_num": po_num, "operator_en": operator, "shift": shift, "date_time": now_str, "remarks": remarks, "status": status})
        update_ems_pretest(serial_num, status)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    try:
        table_rows = [pretest_row_to_list(r) for r in get_pretest_records(50)]
    except Exception:
        table_rows = []
    return _ok({"serial_num": serial_num, "result": result, "table_rows": table_rows})


@app.route("/pretest/api/records", methods=["GET"])
def pretest_api_records():
    try:
        rows = get_pretest_records(50)
        return _ok({"table_rows": [pretest_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)


@app.route("/sewing")
def sewing_page():
    return render_template("sewing.html")


@app.route("/sewing/api/login", methods=["POST"])
def sewing_api_login():
    emp = (request.json.get("operator") or "").strip().upper()
    shift = (request.json.get("shift") or "").strip()
    if not emp:
        return _err("Enter employee number.")
    try:
        if not sewing_check_operator(emp):
            return _err(f"Employee '{emp}' not found in database.")
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    return _ok({"operator": emp, "shift": shift})


@app.route("/sewing/api/check_serial", methods=["POST"])
def sewing_api_check_serial():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a serial number.")
    try:
        row = sewing_check_serial(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    if row is None:
        return _err(f"Serial '{serial}' not found. Not yet paired?")
    if not row.get("pairing"):
        return _err(f"Serial '{serial}' has not completed pairing.")
    if not row.get("pretest"):
        return _err(f"Serial '{serial}' has not passed pretest.")
    if row.get("sewing") == 1:
        return _err(f"Serial '{serial}' already passed sewing.")
    return _ok({"serial_num": serial, "po_num": str(row.get("po_num", ""))})


@app.route("/sewing/api/submit", methods=["POST"])
def sewing_api_submit():
    data = request.json
    operator = (data.get("operator") or "").strip()
    shift = (data.get("shift") or "").strip()
    serial_num = (data.get("serial_num") or "").strip()
    po_num = (data.get("po_num") or "").strip()
    result = (data.get("result") or "").strip().upper()
    remarks = (data.get("remarks") or "").strip() or None
    if result not in ("PASS", "FAIL"):
        return _err("Invalid result value.")
    status = 1 if result == "PASS" else 0
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        insert_sewing({"serial_num": serial_num, "po_num": po_num, "operator_en": operator, "shift": shift, "date_time": now_str, "remarks": remarks, "status": status})
        update_ems_sewing(serial_num, status)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    try:
        table_rows = [sewing_row_to_list(r) for r in get_sewing_records(50)]
    except Exception:
        table_rows = []
    return _ok({"serial_num": serial_num, "result": result, "table_rows": table_rows})


@app.route("/sewing/api/records", methods=["GET"])
def sewing_api_records():
    try:
        rows = get_sewing_records(50)
        return _ok({"table_rows": [sewing_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)


@app.route("/finaltest")
def finaltest_page():
    return render_template("finaltest.html")


@app.route("/finaltest/api/login", methods=["POST"])
def finaltest_api_login():
    emp = (request.json.get("operator") or "").strip().upper()
    shift = (request.json.get("shift") or "").strip()
    if not emp:
        return _err("Enter employee number.")
    try:
        if not final_check_operator(emp):
            return _err(f"Employee '{emp}' not found in database.")
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    return _ok({"operator": emp, "shift": shift})


@app.route("/finaltest/api/check_serial", methods=["POST"])
def finaltest_api_check_serial():
    serial = (request.json.get("serial") or "").strip()
    if not serial:
        return _err("Enter a serial number.")
    try:
        row = final_check_serial(serial)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    if row is None:
        return _err(f"Serial '{serial}' not found. Not yet paired?")
    if not row.get("pairing"):
        return _err(f"Serial '{serial}' has not completed pairing.")
    if not row.get("pretest"):
        return _err(f"Serial '{serial}' has not passed pretest.")
    if not row.get("sewing"):
        return _err(f"Serial '{serial}' has not passed sewing.")
    if row.get("finaltest") == 1:
        return _err(f"Serial '{serial}' already passed final test.")
    return _ok({"serial_num": serial, "po_num": str(row.get("po_num", ""))})


@app.route("/finaltest/api/submit", methods=["POST"])
def finaltest_api_submit():
    data = request.json
    operator = (data.get("operator") or "").strip()
    shift = (data.get("shift") or "").strip()
    serial_num = (data.get("serial_num") or "").strip()
    po_num = (data.get("po_num") or "").strip()
    result = (data.get("result") or "").strip().upper()
    remarks = (data.get("remarks") or "").strip() or None
    if result not in ("PASS", "FAIL"):
        return _err("Invalid result value.")
    status = 1 if result == "PASS" else 0
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        insert_finaltest({"serial_num": serial_num, "po_num": po_num, "operator_en": operator, "shift": shift, "date_time": now_str, "remarks": remarks, "status": status})
        update_ems_finaltest(serial_num, status)
    except Exception as e:
        return _err(f"DB error: {e}", 500)
    try:
        table_rows = [final_row_to_list(r) for r in get_finaltest_records(50)]
    except Exception:
        table_rows = []
    return _ok({"serial_num": serial_num, "result": result, "table_rows": table_rows})


@app.route("/finaltest/api/records", methods=["GET"])
def finaltest_api_records():
    try:
        rows = get_finaltest_records(50)
        return _ok({"table_rows": [final_row_to_list(r) for r in rows]})
    except Exception as e:
        return _err(f"DB error: {e}", 500)


if __name__ == "__main__":
    import socket

    from waitress import serve

    host = "0.0.0.0"
    port = 5006

    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print(f"Starting server at http://{local_ip}:{port}")
    serve(app, host=host, port=port)