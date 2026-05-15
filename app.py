import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List

from flask import Flask, jsonify, redirect, render_template, request, url_for

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "carbon_passport_demo.db"

app = Flask(__name__)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(row) for row in rows]


def init_db(force: bool = False) -> None:
    """Create and seed the SQLite database.

    Set force=True to reset demo data.
    """
    if DB_PATH.exists() and not force:
        return
    with get_db() as conn:
        schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
        demo_data = (BASE_DIR / "demo_data.sql").read_text(encoding="utf-8")
        conn.executescript(schema)
        conn.executescript(demo_data)
        conn.commit()


def total_points(user_id: int = 1) -> int:
    with get_db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(points), 0) AS total FROM points_ledger WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["total"])


def get_product_payload(product_id: str) -> Dict[str, Any] | None:
    with get_db() as conn:
        product = conn.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if product is None:
            return None

        nodes = conn.execute(
            """
            SELECT * FROM supply_chain_nodes
            WHERE product_id = ?
            ORDER BY step_order ASC
            """,
            (product_id,),
        ).fetchall()

        stages = conn.execute(
            """
            SELECT * FROM carbon_stages
            WHERE product_id = ?
            ORDER BY id ASC
            """,
            (product_id,),
        ).fetchall()

        recycle_options = conn.execute(
            "SELECT * FROM recycle_options WHERE active = 1 ORDER BY points DESC"
        ).fetchall()
        reward_items = conn.execute(
            """
            SELECT * FROM reward_items
            WHERE active = 1
            ORDER BY points_required ASC, id ASC
            """
        ).fetchall()

    stage_dicts = rows_to_dicts(stages)
    total_carbon = round(sum(float(stage["carbon_kg"]) for stage in stage_dicts), 2)
    positive_total = sum(max(float(stage["carbon_kg"]), 0) for stage in stage_dicts) or 1
    for stage in stage_dicts:
        stage["percent"] = round(max(float(stage["carbon_kg"]), 0) / positive_total * 100, 1)

    return {
        "product": dict(product),
        "nodes": rows_to_dicts(nodes),
        "carbon_stages": stage_dicts,
        "recycle_options": rows_to_dicts(recycle_options),
        "reward_items": rows_to_dicts(reward_items),
        "total_carbon": total_carbon,
        "points_total": total_points(user_id=1),
    }


def calculate_care_advice(
    wash_frequency: str,
    water_temp: str,
    drying_method: str,
    years_used: float,
) -> Dict[str, Any]:
    """Simplified usage-phase carbon model for demo.

    Important: this is not a certified LCA calculation. It is a parameterized
    demo model. In a real deployment, the coefficients should be replaced by
    audited enterprise data or a third-party emission factor database.
    """
    washes_per_year_map = {
        "weekly": 52,
        "twice_month": 24,
        "monthly": 12,
        "after_each_wear": 78,
    }
    water_temp_kg_map = {
        "cold": 0.04,
        "warm": 0.08,
        "hot": 0.13,
    }
    drying_kg_map = {
        "air": 0.00,
        "spin": 0.03,
        "dryer": 0.32,
    }

    washes_per_year = washes_per_year_map.get(wash_frequency, 24)
    wash_carbon = water_temp_kg_map.get(water_temp, 0.08)
    drying_carbon = drying_kg_map.get(drying_method, 0.00)
    ironing_carbon = 0.02

    estimated = (wash_carbon + drying_carbon + ironing_carbon) * washes_per_year * years_used

    # Baseline: weekly hot wash + dryer + ironing for the same usage period.
    baseline = (0.13 + 0.32 + 0.02) * 52 * years_used
    saving = max(baseline - estimated, 0)

    tips = []
    if water_temp != "cold":
        tips.append("将温水/热水洗改为 30℃ 以下冷水洗，可减少加热用能。")
    else:
        tips.append("你已选择冷水洗，这是降低使用阶段排放的关键动作。")

    if drying_method == "dryer":
        tips.append("建议减少烘干机使用，优先自然晾晒或低速脱水后晾晒。")
    elif drying_method == "spin":
        tips.append("低速脱水比烘干更节能，若条件允许可进一步改为自然晾晒。")
    else:
        tips.append("自然晾晒能显著降低使用阶段排放，也更符合低碳洗护理念。")

    if wash_frequency == "after_each_wear":
        tips.append("若衣物无明显污渍，可适当减少洗涤频率，延长衣物寿命。")
    elif wash_frequency == "weekly":
        tips.append("建议满桶洗涤，避免单件频繁洗涤。")
    else:
        tips.append("你当前洗涤频率较低，有利于降低水、电和洗涤剂消耗。")

    if years_used < 3:
        tips.append("建议至少穿着 3 年以上，延长使用年限通常比频繁购买新衣更低碳。")
    else:
        tips.append("较长使用周期有助于摊薄单次穿着的环境影响。")

    return {
        "estimated_use_carbon": round(estimated, 2),
        "baseline_use_carbon": round(baseline, 2),
        "estimated_saving": round(saving, 2),
        "advice": tips,
    }


@app.route("/")
def index():
    with get_db() as conn:
        products = conn.execute("SELECT * FROM products ORDER BY production_date DESC").fetchall()
    return render_template("index.html", products=rows_to_dicts(products))


@app.route("/lookup")
def lookup():
    product_id = (request.args.get("product_id") or "").strip()
    if not product_id:
        return "缺少衣服 ID", 400
    if get_product_payload(product_id) is None:
        return f"未找到产品：{product_id}<br><a href='{url_for('index')}'>返回首页</a>", 404
    return redirect(url_for("passport", product_id=product_id))


@app.route("/scan")
def scan():
    with get_db() as conn:
        products = conn.execute("SELECT * FROM products ORDER BY production_date DESC").fetchall()
    return render_template("scan.html", products=rows_to_dicts(products))


@app.route("/carbon-rules")
def carbon_rules():
    return render_template("carbon_rules.html")


@app.route("/passport/<product_id>")
def passport(product_id: str):
    payload = get_product_payload(product_id)
    if payload is None:
        return "未找到产品", 404

    with get_db() as conn:
        conn.execute(
            "INSERT INTO scan_events (product_id, user_id, event_type) VALUES (?, ?, ?)",
            (product_id, 1, "scan_passport"),
        )
        conn.commit()

    return render_template("passport.html", **payload)


@app.route("/api/product/<product_id>")
def api_product(product_id: str):
    payload = get_product_payload(product_id)
    if payload is None:
        return jsonify({"error": "product_not_found"}), 404
    return jsonify(payload)


@app.route("/api/care-advice", methods=["POST"])
def api_care_advice():
    data = request.get_json(silent=True) or request.form
    product_id = data.get("product_id", "SRS-POLO-0001")
    user_id = int(data.get("user_id", 1))
    wash_frequency = data.get("wash_frequency", "twice_month")
    water_temp = data.get("water_temp", "cold")
    drying_method = data.get("drying_method", "air")
    years_used = float(data.get("years_used", 3))

    result = calculate_care_advice(wash_frequency, water_temp, drying_method, years_used)
    advice_text = json.dumps(result["advice"], ensure_ascii=False)

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO care_profiles (
                product_id, user_id, wash_frequency, water_temp, drying_method,
                years_used, estimated_use_carbon, baseline_use_carbon,
                estimated_saving, advice
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id,
                user_id,
                wash_frequency,
                water_temp,
                drying_method,
                years_used,
                result["estimated_use_carbon"],
                result["baseline_use_carbon"],
                result["estimated_saving"],
                advice_text,
            ),
        )
        conn.execute(
            "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
            (user_id, product_id, "完成低碳洗护问答", 10),
        )
        conn.commit()

    result["points_awarded"] = 10
    result["points_total"] = total_points(user_id)
    return jsonify(result)


@app.route("/api/recycle", methods=["POST"])
def api_recycle():
    data = request.get_json(silent=True) or request.form
    product_id = data.get("product_id", "SRS-POLO-0001")
    user_id = int(data.get("user_id", 1))
    method_code = data.get("method_code", "campus_box")

    with get_db() as conn:
        option = conn.execute(
            "SELECT * FROM recycle_options WHERE method_code = ? AND active = 1",
            (method_code,),
        ).fetchone()
        if option is None:
            return jsonify({"error": "invalid_recycle_method"}), 400

        certificate_no = f"ECO-{uuid.uuid4().hex[:10].upper()}"
        points = int(option["points"])
        conn.execute(
            """
            INSERT INTO recycle_records (
                product_id, user_id, method_code, status, points_awarded, certificate_no
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (product_id, user_id, method_code, "booked", points, certificate_no),
        )
        conn.execute(
            "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
            (user_id, product_id, f"预约回收：{option['title']}", points),
        )
        conn.commit()

    return jsonify(
        {
            "status": "booked",
            "method_title": option["title"],
            "points_awarded": points,
            "certificate_no": certificate_no,
            "points_total": total_points(user_id),
        }
    )


@app.route("/api/rewards")
def api_rewards():
    user_id = int(request.args.get("user_id", 1))
    with get_db() as conn:
        rewards = conn.execute(
            """
            SELECT * FROM reward_items
            WHERE active = 1
            ORDER BY points_required ASC, id ASC
            """
        ).fetchall()
        redemptions = conn.execute(
            """
            SELECT rr.*, ri.title, ri.item_code
            FROM reward_redemptions rr
            JOIN reward_items ri ON ri.id = rr.reward_item_id
            WHERE rr.user_id = ?
            ORDER BY rr.created_at DESC, rr.id DESC
            LIMIT 10
            """,
            (user_id,),
        ).fetchall()
    return jsonify(
        {
            "points_total": total_points(user_id),
            "reward_items": rows_to_dicts(rewards),
            "recent_redemptions": rows_to_dicts(redemptions),
        }
    )


@app.route("/api/redeem", methods=["POST"])
def api_redeem():
    data = request.get_json(silent=True) or request.form
    user_id = int(data.get("user_id", 1))
    item_code = data.get("item_code")

    if not item_code:
        return jsonify({"error": "missing_item_code"}), 400

    with get_db() as conn:
        item = conn.execute(
            "SELECT * FROM reward_items WHERE item_code = ? AND active = 1",
            (item_code,),
        ).fetchone()
        if item is None:
            return jsonify({"error": "invalid_reward_item"}), 400

        current_points = total_points(user_id)
        required = int(item["points_required"])
        stock = int(item["stock"])

        if stock <= 0:
            return jsonify({"error": "out_of_stock", "message": "该奖品库存不足"}), 400
        if current_points < required:
            return jsonify(
                {
                    "error": "insufficient_points",
                    "message": "积分不足，无法兑换该奖品",
                    "points_total": current_points,
                    "points_required": required,
                }
            ), 400

        redeem_code = f"RWD-{uuid.uuid4().hex[:10].upper()}"
        conn.execute(
            """
            INSERT INTO reward_redemptions (
                user_id, reward_item_id, points_spent, status, redeem_code
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, int(item["id"]), required, "redeemed", redeem_code),
        )
        conn.execute(
            "UPDATE reward_items SET stock = stock - 1 WHERE id = ?", (int(item["id"]),)
        )
        conn.execute(
            "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
            (user_id, None, f"兑换奖品：{item['title']}", -required),
        )
        conn.commit()

    return jsonify(
        {
            "status": "redeemed",
            "item_title": item["title"],
            "item_type": item["item_type"],
            "points_spent": required,
            "redeem_code": redeem_code,
            "points_total": total_points(user_id),
        }
    )


@app.route("/api/dashboard")
def api_dashboard():
    with get_db() as conn:
        scan_count = conn.execute("SELECT COUNT(*) AS c FROM scan_events").fetchone()["c"]
        care_count = conn.execute("SELECT COUNT(*) AS c FROM care_profiles").fetchone()["c"]
        recycle_count = conn.execute("SELECT COUNT(*) AS c FROM recycle_records").fetchone()["c"]
        total_points_issued = conn.execute(
            "SELECT COALESCE(SUM(points), 0) AS s FROM points_ledger"
        ).fetchone()["s"]
        reward_redemption_count = conn.execute("SELECT COUNT(*) AS c FROM reward_redemptions").fetchone()["c"]
    return jsonify(
        {
            "scan_count": scan_count,
            "care_count": care_count,
            "recycle_count": recycle_count,
            "total_points_issued": total_points_issued,
            "reward_redemption_count": reward_redemption_count,
        }
    )


if __name__ == "__main__":
    force_seed = os.environ.get("RESET_DEMO_DB") == "1"
    init_db(force=force_seed)
    app.run(host="127.0.0.1", port=5000, debug=True)
