# app.py
import os
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file, flash
from datetime import datetime, timedelta, date
import io
import openpyxl
import pymongo

import dgr_values
import mongo_connector
from config import AC_CAPACITY_MW, DC_CAPACITY_MW, EXCEL_TEMPLATE_PATH

# simple users (demo). Replace with secure auth in production.
USERS = {
    "admin": {"pw": "adminpass", "role": "admin"},
    "om": {"pw": "ompass", "role": "om"},
    "crm": {"pw": "crmpass", "role": "crm"}
}

MONGO_URI = "mongodb+srv://selvaram58_db_user:cFhijYBal60CGpAi@dgr-demo.dh1kxon.mongodb.net/"
MONGO_DB = "scada_db"
client = pymongo.MongoClient(MONGO_URI)
db = client[MONGO_DB]
USER_INPUTS_COLL = db["dgr_user_inputs"]

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "replace-this-with-secure-key")

def login_required(role=None):
    def wrapper(f):
        from functools import wraps
        @wraps(f)
        def inner(*args, **kwargs):
            if "user" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role and session.get("role") != "admin":
                return "Forbidden", 403
            return f(*args, **kwargs)
        return inner
    return wrapper

def minutes_from_hhmm(hhmm: str) -> int:
    try:
        hh, mm = hhmm.split(":")
        return int(hh) * 60 + int(mm)
    except Exception:
        return 0

def hhmm_from_minutes(minutes: int) -> str:
    m = int(round(minutes))
    hh = m // 60
    mm = m % 60
    return f"{hh:02d}:{mm:02d}"

def compute_plf(daily_kwh: float, ac_mw: float) -> float:
    try:
        ac_kw = ac_mw
        if ac_kw <= 0:
            return 0.0
        return round((daily_kwh / (ac_kw * 24.0)), 2)
    except Exception:
        return 0.0

def compute_monthly_plf(mtd_kwh: float, ac_mw: float, days: int) -> float:
    try:
        ac_kw = ac_mw
        if ac_kw <= 0 or days <= 0:
            return 0.0
        return round((mtd_kwh / (ac_kw * 24.0 * 30)), 2)
    except Exception:
        return 0.0

def compute_yearly_plf(ytd_kwh: float, ac_mw: float, day_of_year: int) -> float:
    try:
        ac_kw = ac_mw
        if ac_kw <= 0 or day_of_year <= 0:
            return 0.0
        return round((ytd_kwh / (ac_kw * 24.0 * 365)), 2)
    except Exception:
        return 0.0

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    username = request.form.get("username")
    pw = request.form.get("password")
    if username in USERS and USERS[username]["pw"] == pw:
        session["user"] = username
        session["role"] = USERS[username]["role"]
        return redirect(url_for("dashboard"))
    flash("Invalid credentials")
    return redirect(url_for("login"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required()
def dashboard():
    role = session.get("role")
    customers = list(mongo_connector.get_customer_table_map().keys())
    return render_template("dashboard.html", role=role, customers=customers, date=date)

@app.route("/om", methods=["GET"])
@login_required(role="om")
def om_page():
    customers = list(mongo_connector.get_customer_table_map().keys())
    return render_template("om_input.html", customers=customers, date=date)

@app.route("/api/get-kpis", methods=["POST"])
@login_required()
def api_get_kpis():
    payload = request.json or {}
    customer = payload.get("customer")
    start_iso = payload.get("start_date")
    end_iso = payload.get("end_date") or start_iso
    if not customer or not start_iso:
        return jsonify({"error": "customer and start_date required"}), 400
    try:
        start_dt = datetime.strptime(start_iso, "%Y-%m-%d").date()
        end_dt = datetime.strptime(end_iso, "%Y-%m-%d").date()
    except Exception:
        return jsonify({"error": "invalid date format"}), 400

    rows = []
    cur = start_dt
    while cur <= end_dt:
        dgr_date = cur.strftime("%d-%b-%Y")
        vals = dgr_values.get_generation_values(customer, dgr_date, n_from_end=10)
        ac = AC_CAPACITY_MW.get(customer, 0.0)
        plf = compute_plf(vals.get("daily", 0.0), ac) if ac else None
        rows.append({
            "date": cur.strftime("%Y-%m-%d"),
            "daily": vals.get("daily", 0.0),
            "mtd": vals.get("mtd", 0.0),
            "ytd": vals.get("ytd", 0.0),
            "plf": plf
        })
        cur += timedelta(days=1)

    return jsonify({"rows": rows})

@app.route("/api/save-om-input", methods=["POST"])
@login_required(role="om")
def api_save_om_input():
    payload = request.json or {}
    customer = payload.get("customer")
    date_iso = payload.get("date")
    gf = payload.get("gf", "00:00")
    fm = payload.get("fm", "00:00")
    sm = payload.get("sm", "00:00")
    um = payload.get("um", "00:00")
    weather = payload.get("weather", "")
    if not customer or not date_iso:
        return jsonify({"error": "customer and date required"}), 400
    try:
        dt = datetime.strptime(date_iso, "%Y-%m-%d").date()
    except Exception:
        return jsonify({"error": "invalid date format"}), 400

    doc = {
        "customer": customer,
        "date": date_iso,
        "gf_mins": minutes_from_hhmm(gf),
        "fm_mins": minutes_from_hhmm(fm),
        "sm_mins": minutes_from_hhmm(sm),
        "um_mins": minutes_from_hhmm(um),
        "gf_hhmm": gf,
        "fm_hhmm": fm,
        "sm_hhmm": sm,
        "um_hhmm": um,
        "weather": weather,
        "modified_by": session.get("user"),
        "modified_at": datetime.now()
    }
    USER_INPUTS_COLL.update_one({"customer": customer, "date": date_iso}, {"$set": doc}, upsert=True)
    return jsonify({"ok": True})

@app.route("/api/get-om-input", methods=["POST"])
@login_required(role="om")
def api_get_om_input():
    payload = request.json or {}
    customer = payload.get("customer")
    date_iso = payload.get("date")
    if not customer or not date_iso:
        return jsonify({"error": "customer and date required"}), 400
    rec = USER_INPUTS_COLL.find_one({"customer": customer, "date": date_iso}, {"_id": 0})
    if not rec:
        return jsonify({"found": False, "record": None})
    rec["gf_hhmm"] = hhmm_from_minutes(rec.get("gf_mins", 0))
    rec["fm_hhmm"] = hhmm_from_minutes(rec.get("fm_mins", 0))
    rec["sm_hhmm"] = hhmm_from_minutes(rec.get("sm_mins", 0))
    rec["um_hhmm"] = hhmm_from_minutes(rec.get("um_mins", 0))
    return jsonify({"found": True, "record": rec})

@app.route("/download-report", methods=["POST"])
@login_required()
def download_report():
    payload = request.json or {}
    customer = payload.get("customer")
    start_iso = payload.get("start_date")
    end_iso = payload.get("end_date") or start_iso
    if not customer or not start_iso:
        return jsonify({"error": "customer and start_date required"}), 400
    try:
        start_dt = datetime.strptime(start_iso, "%Y-%m-%d").date()
        end_dt = datetime.strptime(end_iso, "%Y-%m-%d").date()
    except Exception:
        return jsonify({"error": "invalid date format"}), 400

    if not os.path.exists(EXCEL_TEMPLATE_PATH):
        return jsonify({"error": f"Template not found at {EXCEL_TEMPLATE_PATH}"}), 500

    wb = openpyxl.load_workbook(EXCEL_TEMPLATE_PATH)
    ws = wb.active

    ws["C4"] = customer
    ws["C5"] = customer

    LOCATION_MAP = { "Imagica": "Mumbai", "TMD": "Tirupati", "PGCIL": "Delhi" }
    location = LOCATION_MAP.get(customer, "LOCATION_PLACEHOLDER")
    ws["G4"] = location
    ws["G5"] = location

    ac = AC_CAPACITY_MW.get(customer, 0.0)
    dc = DC_CAPACITY_MW.get(customer, 0.0)
    ws["K4"] = ac
    ws["K5"] = dc

    ws["C6"] = start_dt.strftime("%Y-%m-%d")
    ws["G6"] = end_dt.strftime("%Y-%m-%d")
    ws["R5"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    start_row = 11
    cur_row = start_row
    rows_meta = []
    cur = start_dt
    while cur <= end_dt:
        dgr_date = cur.strftime("%d-%b-%Y")
        vals = dgr_values.get_generation_values(customer, dgr_date, n_from_end=10)
        daily = vals.get("daily", 0.0)
        mtd = vals.get("mtd", 0.0)
        ytd = vals.get("ytd", 0.0)

        ac_mw = AC_CAPACITY_MW.get(customer, 0.0)
        daily_plf = compute_plf(daily, ac_mw) if ac_mw else 0.0
        days_in_month_upto = cur.day
        monthly_plf = compute_monthly_plf(mtd, ac_mw, days_in_month_upto) if ac_mw else 0.0
        day_of_year = cur.timetuple().tm_yday
        yearly_plf = compute_yearly_plf(ytd, ac_mw, day_of_year) if ac_mw else 0.0

        rec = USER_INPUTS_COLL.find_one({"customer": customer, "date": cur.strftime("%Y-%m-%d")}, {"_id": 0})
        if rec:
            gf_mins = rec.get("gf_mins", 0)
            fm_mins = rec.get("fm_mins", 0)
            sm_mins = rec.get("sm_mins", 0)
            um_mins = rec.get("um_mins", 0)
            weather = rec.get("weather", "")
        else:
            gf_mins = fm_mins = sm_mins = um_mins = 0
            weather = ""

        O_mins = 13 * 60
        P_mins = max(0, O_mins - gf_mins)
        generation_mins = max(0, P_mins - (fm_mins + sm_mins + um_mins))
        plant_avail = round((generation_mins / P_mins) * 100.0, 2) if P_mins > 0 else 0.0

        gf_hhmm = hhmm_from_minutes(gf_mins)
        fm_hhmm = hhmm_from_minutes(fm_mins)
        sm_hhmm = hhmm_from_minutes(sm_mins)
        um_hhmm = hhmm_from_minutes(um_mins)
        O_hhmm = hhmm_from_minutes(O_mins)
        P_hhmm = hhmm_from_minutes(P_mins)

        ws[f"C{cur_row}"] = daily
        ws[f"D{cur_row}"] = daily
        ws[f"E{cur_row}"] = mtd
        ws[f"F{cur_row}"] = ytd
        ws[f"G{cur_row}"] = daily_plf
        ws[f"H{cur_row}"] = monthly_plf
        ws[f"I{cur_row}"] = yearly_plf
        ws[f"J{cur_row}"] = plant_avail
        ws[f"K{cur_row}"] = gf_hhmm
        ws[f"L{cur_row}"] = fm_hhmm
        ws[f"M{cur_row}"] = sm_hhmm
        ws[f"N{cur_row}"] = um_hhmm
        ws[f"O{cur_row}"] = O_hhmm
        ws[f"P{cur_row}"] = P_hhmm
        try:
            q_val = round((P_mins / O_mins) * 100.0, 2) if O_mins > 0 else 0.0
        except Exception:
            q_val = 0.0
        ws[f"Q{cur_row}"] = q_val
        ws[f"R{cur_row}"] = weather

        rows_meta.append({
            "daily": daily,
            "mtd": mtd,
            "ytd": ytd,
            "daily_plf": daily_plf,
            "monthly_plf": monthly_plf,
            "yearly_plf": yearly_plf,
            "plant_avail": plant_avail,
            "gf_mins": gf_mins,
            "fm_mins": fm_mins,
            "sm_mins": sm_mins,
            "um_mins": um_mins,
            "generation_mins": generation_mins,
            "operating_mins": P_mins,
            "grid_availability_pct": q_val
        })

        cur_row += 1
        cur += timedelta(days=1)

    if rows_meta:
        total_daily = sum(r["daily"] for r in rows_meta)
        total_mtd = sum(r["mtd"] for r in rows_meta)
        total_ytd = sum(r["ytd"] for r in rows_meta)
        avg_daily_plf = round(sum(r["daily_plf"] for r in rows_meta) / len(rows_meta), 2)
        avg_monthly_plf = round(sum(r["monthly_plf"] for r in rows_meta) / len(rows_meta), 2)
        avg_yearly_plf = round(sum(r["yearly_plf"] for r in rows_meta) / len(rows_meta), 2)
        avg_plant_avail = round(sum(r["plant_avail"] for r in rows_meta) / len(rows_meta), 2)
        sum_gf = sum(r["gf_mins"] for r in rows_meta)
        sum_fm = sum(r["fm_mins"] for r in rows_meta)
        sum_sm = sum(r["sm_mins"] for r in rows_meta)
        sum_um = sum(r["um_mins"] for r in rows_meta)
        avg_generation_mins = round(sum(r["generation_mins"] for r in rows_meta) / len(rows_meta))
        avg_operating_mins = round(sum(r["operating_mins"] for r in rows_meta) / len(rows_meta))
        avg_grid_avail = round(sum(r["grid_availability_pct"] for r in rows_meta) / len(rows_meta), 2)

        out_row = cur_row + 1
        ws[f"C{out_row}"] = total_daily
        ws[f"D{out_row}"] = total_daily
        ws[f"E{out_row}"] = total_mtd
        ws[f"F{out_row}"] = total_ytd
        ws[f"G{out_row}"] = avg_daily_plf
        ws[f"H{out_row}"] = avg_monthly_plf
        ws[f"I{out_row}"] = avg_yearly_plf
        ws[f"J{out_row}"] = avg_plant_avail
        ws[f"K{out_row}"] = hhmm_from_minutes(sum_gf)
        ws[f"L{out_row}"] = hhmm_from_minutes(sum_fm)
        ws[f"M{out_row}"] = hhmm_from_minutes(sum_sm)
        ws[f"N{out_row}"] = hhmm_from_minutes(sum_um)
        ws[f"O{out_row}"] = hhmm_from_minutes(13 * 60)
        ws[f"P{out_row}"] = hhmm_from_minutes(avg_operating_mins)
        ws[f"Q{out_row}"] = avg_grid_avail
        ws[f"R{out_row}"] = "GRAND TOTAL"

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)

    filename = f"{customer}_DGR_{start_iso}_to_{end_iso}.xlsx"
    return send_file(bio, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False, host="0.0.0.0", port=5000)
