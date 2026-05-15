"""Dependency-free demo server for 衣循码.

Run:
    python stdlib_app.py
Then open:
    http://127.0.0.1:5000
"""

import json
import os
import mimetypes
import sqlite3
import uuid
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "carbon_passport_demo.db"
HOST = "127.0.0.1"
PORT = 5000


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(force=False):
    if DB_PATH.exists() and not force:
        return
    with get_db() as conn:
        conn.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        conn.executescript((BASE_DIR / "demo_data.sql").read_text(encoding="utf-8"))
        conn.commit()


def rows_to_dicts(rows):
    return [dict(row) for row in rows]


def total_points(user_id=1):
    with get_db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(points), 0) AS total FROM points_ledger WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["total"])


def get_product_payload(product_id):
    with get_db() as conn:
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            return None
        nodes = conn.execute(
            "SELECT * FROM supply_chain_nodes WHERE product_id = ? ORDER BY step_order ASC",
            (product_id,),
        ).fetchall()
        stages = conn.execute(
            "SELECT * FROM carbon_stages WHERE product_id = ? ORDER BY id ASC",
            (product_id,),
        ).fetchall()
        options = conn.execute(
            "SELECT * FROM recycle_options WHERE active = 1 ORDER BY points DESC"
        ).fetchall()
        rewards = conn.execute(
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
        "recycle_options": rows_to_dicts(options),
        "reward_items": rows_to_dicts(rewards),
        "total_carbon": total_carbon,
        "points_total": total_points(1),
    }


def calculate_care_advice(wash_frequency, water_temp, drying_method, years_used):
    washes_per_year_map = {"weekly": 52, "twice_month": 24, "monthly": 12, "after_each_wear": 78}
    water_temp_kg_map = {"cold": 0.04, "warm": 0.08, "hot": 0.13}
    drying_kg_map = {"air": 0.00, "spin": 0.03, "dryer": 0.32}
    washes_per_year = washes_per_year_map.get(wash_frequency, 24)
    wash_carbon = water_temp_kg_map.get(water_temp, 0.08)
    drying_carbon = drying_kg_map.get(drying_method, 0.00)
    ironing_carbon = 0.02
    estimated = (wash_carbon + drying_carbon + ironing_carbon) * washes_per_year * years_used
    baseline = (0.13 + 0.32 + 0.02) * 52 * years_used
    saving = max(baseline - estimated, 0)

    tips = []
    tips.append("你已选择冷水洗，这是降低使用阶段排放的关键动作。" if water_temp == "cold" else "将温水/热水洗改为 30℃ 以下冷水洗，可减少加热用能。")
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
    tips.append("建议至少穿着 3 年以上，延长使用年限通常比频繁购买新衣更低碳。" if years_used < 3 else "较长使用周期有助于摊薄单次穿着的环境影响。")

    return {
        "estimated_use_carbon": round(estimated, 2),
        "baseline_use_carbon": round(baseline, 2),
        "estimated_saving": round(saving, 2),
        "advice": tips,
    }


def layout(title, body):
    return f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>{escape(title)}</title>
  <link rel=\"stylesheet\" href=\"/static/style.css\">
</head>
<body>{body}</body>
</html>"""


def render_index():
    with get_db() as conn:
        products = rows_to_dicts(conn.execute("SELECT * FROM products ORDER BY production_date DESC").fetchall())
    cards = []
    for p in products:
        cards.append(f"""
        <article class=\"card product-card\">
          <a class=\"product-image-link\" href=\"/passport/{escape(p['id'])}\" aria-label=\"打开{escape(p['name'])}低碳护照\">
            <div class=\"product-image-wrap\">
              <img class=\"product-image primary-image\" src=\"/static/{escape(p['image_main'])}\" alt=\"{escape(p['name'])}\">
              <img class=\"product-image hover-image\" src=\"/static/{escape(p['image_hover'])}\" alt=\"{escape(p['name'])}细节图\">
            </div>
          </a>
          <div class=\"product-card-body\">
            <p class=\"tag\">{escape(p['category'])}</p>
            <h2>{escape(p['name'])}</h2>
            <p>{escape(p['material'])} · {escape(p['color'])} · {escape(p['size'])}</p>
            <p class=\"muted\">{escape(p['low_carbon_tags'])}</p>
            <div class=\"card-actions\">
              <a class=\"button\" href=\"/passport/{escape(p['id'])}\">打开低碳护照</a>
              <a class=\"secondary-button\" href=\"/scan\">扫码查看</a>
            </div>
            <div class=\"qr-mini\"><img src=\"/static/qrcodes/{escape(p['id'])}.png\" alt=\"{escape(p['name'])}二维码\"><span>Demo 二维码</span></div>
          </div>
        </article>""")
    body = f"""
    <main class=\"container\">
      <section class=\"hero\">
        <p class=\"eyebrow\">低碳护照 Demo</p>
        <h1>衣循码：一衣一码服饰低碳护照</h1>
        <p class=\"lead\">选择一件 demo 产品，进入扫码后的消费者页面。鼠标悬停在图片上，可查看对应的细节图。</p>
        <div class=\"hero-actions\">
          <a class=\"button\" href=\"/scan\">扫描二维码获取衣服详细信息</a>
          <a class=\"secondary-button\" href=\"/carbon-rules\">了解碳排放计算规则</a>
        </div>
        <form class=\"lookup-form\" action=\"/lookup\" method=\"get\">
          <label for=\"productIdLookup\">输入衣服 ID 获取详细信息</label>
          <div class=\"lookup-row\">
            <input id=\"productIdLookup\" name=\"product_id\" value=\"SRS-POLO-0001\" aria-label=\"衣服 ID\">
            <button type=\"submit\">查询</button>
          </div>
          <p class=\"muted small\">可试用：SRS-POLO-0001、SRS-TEE-0002、SRS-NONIRON-0003、SRS-LONGSLEEVE-0004</p>
        </form>
      </section>
      <section class=\"grid product-grid\">{''.join(cards)}</section>
    </main>"""
    return layout("衣循码 Demo 产品列表", body)

def render_passport(product_id):
    payload = get_product_payload(product_id)
    if not payload:
        return None
    p = payload["product"]
    with get_db() as conn:
        conn.execute(
            "INSERT INTO scan_events (product_id, user_id, event_type) VALUES (?, ?, ?)",
            (product_id, 1, "scan_passport"),
        )
        conn.commit()

    nodes_html = []
    for node in payload["nodes"]:
        nodes_html.append(f"""
        <div class=\"timeline-item\">
          <div class=\"dot\">{node['step_order']}</div>
          <div class=\"timeline-content\">
            <h3>{escape(node['node_name'])} <span>{escape(node['location'])}</span></h3>
            <p>{escape(node['process'])}</p>
            <p class=\"green\">{escape(node['low_carbon_highlight'])}</p>
            <p class=\"muted\">碳排估算：{node['carbon_kg']:.2f} kgCO₂e</p>
          </div>
        </div>""")

    bars_html = []
    for stage in payload["carbon_stages"]:
        width = stage["percent"] if stage["carbon_kg"] >= 0 else 18
        negative = " negative" if stage["carbon_kg"] < 0 else ""
        bars_html.append(f"""
        <div class=\"bar-row\">
          <div class=\"bar-label\"><strong>{escape(stage['stage_name'])}</strong><span>{stage['carbon_kg']:.2f} kgCO₂e</span></div>
          <div class=\"bar-track\"><div class=\"bar-fill{negative}\" style=\"width: {width}%;\"></div></div>
          <p class=\"muted small\">{escape(stage['description'])}</p>
        </div>""")

    recycle_cards = []
    for option in payload["recycle_options"]:
        recycle_cards.append(f"""
        <article class=\"card recycle-card\">
          <h3>{escape(option['title'])}</h3>
          <p>{escape(option['description'])}</p>
          <p class=\"points\">+{option['points']} 积分</p>
          <button data-method=\"{escape(option['method_code'])}\" class=\"recycle-btn\">预约回收</button>
        </article>""")

    reward_cards = []
    for item in payload["reward_items"]:
        item_type = "实物奖品" if item["item_type"] == "physical" else "电子券"
        reward_cards.append(f"""
        <article class=\"card reward-card\">
          <p class=\"tag\">{escape(item_type)}</p>
          <h3>{escape(item['title'])}</h3>
          <p>{escape(item['description'])}</p>
          <p class=\"points\">{item['points_required']} 积分</p>
          <p class=\"muted small\">库存：{item['stock']}</p>
          <button data-item=\"{escape(item['item_code'])}\" class=\"redeem-btn\">立即兑换</button>
        </article>""")

    body = f"""
    <main class=\"container\">
      <nav class=\"top-nav\">
        <a class=\"secondary-button\" href=\"/\">← 返回选择衣服</a>
        <a class=\"secondary-button\" href=\"/scan\">扫描二维码 / 输入 ID</a>
        <a class=\"secondary-button\" href=\"/carbon-rules\">了解碳排放计算规则</a>
      </nav>

      <section class=\"hero passport-hero passport-hero-grid\">
        <div>
          <p class=\"eyebrow\">十如仕低碳护照</p>
          <h1>{escape(p['name'])}</h1>
          <p class=\"lead\">{escape(p['story'])}</p>
        </div>
        <div class=\"passport-product-visual product-image-wrap\">
          <img class=\"product-image primary-image\" src=\"/static/{escape(p['image_main'])}\" alt=\"{escape(p['name'])}\">
          <img class=\"product-image hover-image\" src=\"/static/{escape(p['image_hover'])}\" alt=\"{escape(p['name'])}细节图\">
        </div>
        <div class=\"passport-summary\">
          <div class=\"summary-grid\">
            <div><span>产品编号</span><strong>{escape(p['id'])}</strong></div>
            <div><span>面料</span><strong>{escape(p['material'])}</strong></div>
            <div><span>生产批次</span><strong>{escape(p['batch_no'])}</strong></div>
            <div><span>当前积分</span><strong id=\"pointsTotal\">{payload['points_total']}</strong></div>
          </div>
          <p class=\"tagline\">低碳标签：{escape(p['low_carbon_tags'])}</p>
        </div>
      </section>

      <section class=\"section two-col\">
        <div><p class=\"eyebrow\">01 / Lifecycle</p><h2>这件产品的一生</h2><p class=\"muted\">以下为 demo 数据。正式落地时可替换为企业真实批次数据和第三方核算因子。</p></div>
        <div class=\"timeline\">{''.join(nodes_html)}</div>
      </section>

      <section class=\"section\">
        <p class=\"eyebrow\">02 / Carbon Book</p><h2>生命周期碳足迹账本</h2>
        <p class=\"big-number\">{payload['total_carbon']:.2f} <span>kgCO₂e / 件</span></p>
        <div class=\"bars\">{''.join(bars_html)}</div>
      </section>

      <section class=\"section carbon-rule-preview\">
        <p class=\"eyebrow\">Carbon Method</p><h2>碳排放估算规则</h2>
        <p class=\"muted\">本 Demo 采用“分阶段加总 + 回收抵扣”的参数化估算模型，便于将来替换为企业真实生产数据或第三方核算因子。</p>
        <div class=\"formula-box\"><strong>单件产品总碳足迹</strong> = 原料阶段 + 纺纱/织造/针织 + 染整制衣 + 包装运输 + 使用阶段 − 回收抵扣</div>
        <details>
          <summary>展开查看当前 Demo 的计算说明</summary>
          <ul>
            <li>生产端数据来自 demo 表 carbon_stages，按阶段存储 kgCO₂e / 件的估算值。</li>
            <li>使用阶段由洗涤频率、水温、干燥方式、预计穿着年限计算。</li>
            <li>低碳洗护助手公式为：（洗涤系数 + 干燥系数 + 熨烫系数）× 年洗涤次数 × 使用年限。</li>
            <li>正式落地时，示例系数应替换为企业能源、用水、物流、工艺数据以及第三方排放因子。</li>
          </ul>
        </details>
        <a class=\"secondary-button\" href=\"/carbon-rules\">查看完整计算规则</a>
      </section>

      <section class=\"section two-col\">
        <div><p class=\"eyebrow\">03 / AI Care Assistant</p><h2>低碳洗护助手</h2><p class=\"muted\">系统负责参数化计算，AI/规则模块负责把结果转化为消费者可理解的建议。</p></div>
        <form id=\"careForm\" class=\"card form-card\">
          <input type=\"hidden\" name=\"product_id\" value=\"{escape(p['id'])}\"><input type=\"hidden\" name=\"user_id\" value=\"1\">
          <label>洗涤频率<select name=\"wash_frequency\"><option value=\"weekly\">每周一次</option><option value=\"twice_month\" selected>每月两次</option><option value=\"monthly\">每月一次</option><option value=\"after_each_wear\">每次穿后都洗</option></select></label>
          <label>水温<select name=\"water_temp\"><option value=\"cold\" selected>冷水 / 30℃ 以下</option><option value=\"warm\">温水</option><option value=\"hot\">热水</option></select></label>
          <label>干燥方式<select name=\"drying_method\"><option value=\"air\" selected>自然晾晒</option><option value=\"spin\">低速脱水后晾晒</option><option value=\"dryer\">烘干机</option></select></label>
          <label>预计穿着年限<input name=\"years_used\" type=\"number\" min=\"1\" max=\"10\" step=\"0.5\" value=\"3\"></label>
          <button type=\"submit\">生成我的低碳洗护建议</button><div id=\"careResult\" class=\"result hidden\"></div>
        </form>
      </section>

      <section class=\"section\">
        <p class=\"eyebrow\">04 / Recycling</p><h2>旧衣回收与积分</h2>
        <div class=\"grid recycle-grid\">{''.join(recycle_cards)}</div><div id=\"recycleResult\" class=\"result hidden\"></div>
      </section>

      <section class=\"section\">
        <p class=\"eyebrow\">05 / Rewards Store</p><h2>积分兑换奖品</h2>
        <p class=\"muted\">用户可将扫码、洗护问答、旧衣回收获得的积分兑换为棉袜、折扣券、维修服务等权益，形成“低碳行为—积分激励—复购转化”的闭环。</p>
        <div class=\"grid reward-grid\">{''.join(reward_cards)}</div><div id=\"redeemResult\" class=\"result hidden\"></div>
      </section>
    </main>
    <script>
      const careForm=document.getElementById('careForm');const careResult=document.getElementById('careResult');const recycleResult=document.getElementById('recycleResult');const redeemResult=document.getElementById('redeemResult');const pointsTotal=document.getElementById('pointsTotal');
      function formToJson(form){{return Object.fromEntries(new FormData(form).entries());}}
      careForm.addEventListener('submit',async(e)=>{{e.preventDefault();const payload=formToJson(careForm);const res=await fetch('/api/care-advice',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(payload)}});const data=await res.json();pointsTotal.textContent=data.points_total;careResult.classList.remove('hidden');careResult.innerHTML=`<h3>你的低碳洗护方案</h3><p>预计使用阶段碳排：<strong>${{data.estimated_use_carbon}}</strong> kgCO₂e</p><p>相对基准场景预计减少：<strong>${{data.estimated_saving}}</strong> kgCO₂e</p><p>本次获得：<strong>+${{data.points_awarded}}</strong> 积分</p><ul>${{data.advice.map(item=>`<li>${{item}}</li>`).join('')}}</ul>`;}});
      document.querySelectorAll('.recycle-btn').forEach(btn=>{{btn.addEventListener('click',async()=>{{const payload={{product_id:'{escape(p['id'])}',user_id:1,method_code:btn.dataset.method}};const res=await fetch('/api/recycle',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(payload)}});const data=await res.json();pointsTotal.textContent=data.points_total;recycleResult.classList.remove('hidden');recycleResult.innerHTML=`<h3>回收预约成功</h3><p>方式：<strong>${{data.method_title}}</strong></p><p>状态：${{data.status}}</p><p>环保证书编号：<strong>${{data.certificate_no}}</strong></p><p>本次获得：<strong>+${{data.points_awarded}}</strong> 积分</p>`;recycleResult.scrollIntoView({{behavior:'smooth',block:'center'}});}});}});
      document.querySelectorAll('.redeem-btn').forEach(btn=>{{btn.addEventListener('click',async()=>{{const payload={{user_id:1,item_code:btn.dataset.item}};const res=await fetch('/api/redeem',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(payload)}});const data=await res.json();redeemResult.classList.remove('hidden');if(!res.ok){{redeemResult.innerHTML=`<h3>兑换未成功</h3><p>${{data.message||'请稍后再试'}}</p>${{data.points_total!==undefined?`<p>当前积分：<strong>${{data.points_total}}</strong>，所需积分：<strong>${{data.points_required}}</strong></p>`:''}}`;redeemResult.scrollIntoView({{behavior:'smooth',block:'center'}});return;}}pointsTotal.textContent=data.points_total;redeemResult.innerHTML=`<h3>兑换成功</h3><p>奖品：<strong>${{data.item_title}}</strong></p><p>消耗积分：<strong>${{data.points_spent}}</strong></p><p>兑换后剩余积分：<strong>${{data.points_total}}</strong></p><p>兑换码：<strong>${{data.redeem_code}}</strong></p><p>请在门店、小程序或活动现场出示该兑换码核销。</p>`;redeemResult.scrollIntoView({{behavior:'smooth',block:'center'}});}});}});
    </script>"""
    return layout(f"{p['name']}｜低碳护照", body)

def render_scan_page():
    with get_db() as conn:
        products = rows_to_dicts(conn.execute("SELECT * FROM products ORDER BY production_date DESC").fetchall())
    qr_cards = []
    for p in products:
        qr_cards.append(f"""
        <article class=\"card qr-demo-card\">
          <img src=\"/static/qrcodes/{escape(p['id'])}.png\" alt=\"{escape(p['name'])}二维码\">
          <div><strong>{escape(p['name'])}</strong><p class=\"muted small\">{escape(p['id'])}</p><a class=\"secondary-button\" href=\"/passport/{escape(p['id'])}\">直接打开</a></div>
        </article>""")
    body = f"""
    <main class=\"container narrow\">
      <nav class=\"top-nav\"><a class=\"secondary-button\" href=\"/\">← 返回选择衣服</a><a class=\"secondary-button\" href=\"/carbon-rules\">了解计算规则</a></nav>
      <section class=\"hero\">
        <p class=\"eyebrow\">QR Scanner</p>
        <h1>扫描二维码 / 输入衣服 ID</h1>
        <p class=\"lead\">扫描吊牌二维码或输入衣服 ID，即可打开对应的低碳护照与详细信息。摄像头扫描依赖浏览器 BarcodeDetector 能力；不支持时可直接使用下方输入框。</p>
        <form class=\"lookup-form\" action=\"/lookup\" method=\"get\">
          <label for=\"manualProductId\">衣服 ID</label>
          <div class=\"lookup-row\">
            <input id=\"manualProductId\" name=\"product_id\" value=\"SRS-POLO-0001\" aria-label=\"衣服 ID\">
            <button type=\"submit\">获取衣服详细信息</button>
          </div>
          <p class=\"muted small\">Demo 默认 ID：SRS-POLO-0001。也可输入 SRS-TEE-0002、SRS-NONIRON-0003、SRS-LONGSLEEVE-0004。</p>
        </form>
      </section>
      <section class=\"section scan-grid\">
        <div>
          <p class=\"eyebrow\">Camera</p>
          <h2>摄像头扫码</h2>
          <p class=\"muted\">点击“启动摄像头”后，将二维码放入画面。识别到产品 ID 或低碳护照链接后会自动跳转。</p>
          <div class=\"card-actions\"><button id=\"startScan\" type=\"button\">启动摄像头</button><button id=\"stopScan\" class=\"secondary-button\" type=\"button\">停止</button></div>
          <p id=\"scanStatus\" class=\"result\">等待启动摄像头。</p>
        </div>
        <video id=\"scanVideo\" class=\"scanner-video\" muted playsinline></video>
      </section>
      <section class=\"section\">
        <p class=\"eyebrow\">Demo QR Codes</p>
        <h2>测试用二维码</h2>
        <p class=\"muted\">可用手机打开本页，再用电脑摄像头扫描；也可以直接点击“直接打开”。</p>
        <div class=\"grid qr-demo-grid\">{''.join(qr_cards)}</div>
      </section>
    </main>
    <script>
      const video = document.getElementById('scanVideo');
      const statusBox = document.getElementById('scanStatus');
      const startBtn = document.getElementById('startScan');
      const stopBtn = document.getElementById('stopScan');
      let stream = null;
      let timer = null;
      function goFromCode(raw) {{
        const code = String(raw || '').trim();
        if (!code) return;
        statusBox.textContent = '识别结果：' + code;
        const match = code.match(/\/passport\/([^/?#]+)/);
        if (match) {{ window.location.href = '/passport/' + encodeURIComponent(match[1]); return; }}
        if (/^SRS-[A-Z0-9-]+$/i.test(code)) {{ window.location.href = '/passport/' + encodeURIComponent(code.toUpperCase()); return; }}
        try {{
          const url = new URL(code);
          const parts = url.pathname.split('/passport/');
          if (parts.length > 1) {{ window.location.href = '/passport/' + encodeURIComponent(parts[1].split('/')[0]); return; }}
        }} catch (e) {{}}
      }}
      async function startScanning() {{
        if (!('BarcodeDetector' in window)) {{
          statusBox.textContent = '当前浏览器不支持 BarcodeDetector 摄像头扫码。请使用 Chrome/Edge，或直接输入 Demo ID。';
          return;
        }}
        try {{
          stream = await navigator.mediaDevices.getUserMedia({{ video: {{ facingMode: 'environment' }} }});
          video.srcObject = stream;
          await video.play();
          const detector = new BarcodeDetector({{ formats: ['qr_code'] }});
          statusBox.textContent = '正在扫描二维码……';
          timer = window.setInterval(async () => {{
            if (video.readyState < 2) return;
            const codes = await detector.detect(video).catch(() => []);
            if (codes.length) goFromCode(codes[0].rawValue);
          }}, 600);
        }} catch (err) {{ statusBox.textContent = '无法启动摄像头：' + err.message; }}
      }}
      function stopScanning() {{
        if (timer) window.clearInterval(timer);
        timer = null;
        if (stream) stream.getTracks().forEach(t => t.stop());
        stream = null;
        statusBox.textContent = '摄像头已停止。';
      }}
      startBtn.addEventListener('click', startScanning);
      stopBtn.addEventListener('click', stopScanning);
    </script>"""
    return layout("扫描二维码｜衣循码", body)

def render_carbon_rules():
    body = """
    <main class=\"container narrow\">
      <nav class=\"top-nav\"><a class=\"secondary-button\" href=\"/\">← 返回选择衣服</a><a class=\"secondary-button\" href=\"/scan\">扫描二维码 / 输入 ID</a></nav>
      <section class=\"hero\">
        <p class=\"eyebrow\">Carbon Calculation</p>
        <h1>碳排放估算规则说明</h1>
        <p class=\"lead\">本页用于向用户解释“衣循码”如何估算一件衣服的生命周期碳足迹。当前数值为参赛 Demo 示例，不是第三方认证碳标签。</p>
      </section>
      <section class=\"section\">
        <h2>1. 总体公式</h2>
        <div class=\"formula-box\"><strong>单件衣服总碳足迹</strong> = 原料阶段 + 纺纱/织造/针织 + 染整制衣 + 包装运输 + 使用阶段 − 回收抵扣</div>
        <p class=\"muted\">单位统一为 kgCO₂e / 件，即每件产品对应的二氧化碳当量。</p>
      </section>
      <section class=\"section\">
        <h2>2. 生产阶段如何估算</h2>
        <div class=\"rule-table\">
          <div><strong>原料阶段</strong><span>棉花种植、采摘、原料准备等。</span></div>
          <div><strong>纺纱/织造/针织</strong><span>纱线、面料生产过程中的用电与设备运行。</span></div>
          <div><strong>染整制衣</strong><span>染色、后整理、裁剪、缝制、检验等。</span></div>
          <div><strong>包装运输</strong><span>包装材料、仓储和物流配送。</span></div>
          <div><strong>回收抵扣</strong><span>旧衣回收、转赠、再生利用带来的示例抵扣。</span></div>
        </div>
      </section>
      <section class=\"section\">
        <h2>3. 使用阶段如何估算</h2>
        <div class=\"formula-box\">使用阶段碳排 =（洗涤系数 + 干燥系数 + 熨烫系数）× 年洗涤次数 × 使用年限</div>
        <ul>
          <li>洗涤频率：每周一次、每月两次、每月一次、每次穿后都洗。</li>
          <li>水温：冷水、温水、热水。水温越高，加热用能越高。</li>
          <li>干燥方式：自然晾晒、低速脱水后晾晒、烘干机。烘干机通常能耗最高。</li>
          <li>穿着年限：使用时间越长，单次穿着分摊的环境影响越低。</li>
        </ul>
      </section>
      <section class=\"section\">
        <h2>4. 数据分级</h2>
        <p><strong>A 级：</strong>企业真实批次数据，如用电量、蒸汽、水耗、染化料、物流距离。</p>
        <p><strong>B 级：</strong>同工艺或同批次平均数据。</p>
        <p><strong>C 级：</strong>行业估算或 Demo 示例系数，用于原型验证。</p>
        <p class=\"muted\">当前 Demo 使用 C 级示例数据。正式落地时，应优先替换为 A 级或 B 级数据，并由专业方法进行核算。</p>
      </section>
    </main>"""
    return layout("碳排放计算规则｜衣循码", body)


class Handler(BaseHTTPRequestHandler):
    def send_text(self, status, content, content_type="text/html; charset=utf-8"):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, payload):
        self.send_text(status, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/":
            return self.send_text(200, render_index())
        if path == "/scan":
            return self.send_text(200, render_scan_page())
        if path == "/carbon-rules":
            return self.send_text(200, render_carbon_rules())
        if path == "/lookup":
            from urllib.parse import parse_qs
            product_id = (parse_qs(parsed.query).get("product_id", [""])[0] or "").strip()
            if not product_id:
                return self.send_text(400, "缺少衣服 ID")
            if get_product_payload(product_id) is None:
                return self.send_text(404, f"未找到产品：{escape(product_id)}<br><a href='/'>返回首页</a>")
            self.send_response(302)
            self.send_header("Location", f"/passport/{product_id}")
            self.end_headers()
            return
        if path.startswith("/passport/"):
            product_id = path.split("/passport/", 1)[1]
            html = render_passport(product_id)
            return self.send_text(200, html) if html else self.send_text(404, "未找到产品")
        if path.startswith("/static/"):
            rel_path = path.split("/static/", 1)[1]
            file_path = (BASE_DIR / "static" / rel_path).resolve()
            static_root = (BASE_DIR / "static").resolve()
            if not str(file_path).startswith(str(static_root)) or not file_path.is_file():
                return self.send_text(404, "Static file not found")
            content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
            data = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path.startswith("/api/product/"):
            product_id = path.split("/api/product/", 1)[1]
            payload = get_product_payload(product_id)
            return self.send_json(200, payload) if payload else self.send_json(404, {"error": "product_not_found"})
        if path == "/api/rewards":
            user_id = 1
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
            return self.send_json(200, {
                "points_total": total_points(user_id),
                "reward_items": rows_to_dicts(rewards),
                "recent_redemptions": rows_to_dicts(redemptions),
            })
        if path == "/api/dashboard":
            with get_db() as conn:
                payload = {
                    "scan_count": conn.execute("SELECT COUNT(*) AS c FROM scan_events").fetchone()["c"],
                    "care_count": conn.execute("SELECT COUNT(*) AS c FROM care_profiles").fetchone()["c"],
                    "recycle_count": conn.execute("SELECT COUNT(*) AS c FROM recycle_records").fetchone()["c"],
                    "reward_redemption_count": conn.execute("SELECT COUNT(*) AS c FROM reward_redemptions").fetchone()["c"],
                    "total_points_issued": conn.execute("SELECT COALESCE(SUM(points), 0) AS s FROM points_ledger").fetchone()["s"],
                }
            return self.send_json(200, payload)
        return self.send_text(404, "Not found")

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        return json.loads(raw or "{}")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            data = self.read_json_body()
        except json.JSONDecodeError:
            return self.send_json(400, {"error": "invalid_json"})

        if path == "/api/care-advice":
            product_id = data.get("product_id", "SRS-POLO-0001")
            user_id = int(data.get("user_id", 1))
            years_used = float(data.get("years_used", 3))
            result = calculate_care_advice(
                data.get("wash_frequency", "twice_month"),
                data.get("water_temp", "cold"),
                data.get("drying_method", "air"),
                years_used,
            )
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
                        data.get("wash_frequency", "twice_month"),
                        data.get("water_temp", "cold"),
                        data.get("drying_method", "air"),
                        years_used,
                        result["estimated_use_carbon"],
                        result["baseline_use_carbon"],
                        result["estimated_saving"],
                        json.dumps(result["advice"], ensure_ascii=False),
                    ),
                )
                conn.execute(
                    "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
                    (user_id, product_id, "完成低碳洗护问答", 10),
                )
                conn.commit()
            result["points_awarded"] = 10
            result["points_total"] = total_points(user_id)
            return self.send_json(200, result)

        if path == "/api/recycle":
            product_id = data.get("product_id", "SRS-POLO-0001")
            user_id = int(data.get("user_id", 1))
            method_code = data.get("method_code", "campus_box")
            with get_db() as conn:
                option = conn.execute(
                    "SELECT * FROM recycle_options WHERE method_code = ? AND active = 1",
                    (method_code,),
                ).fetchone()
                if not option:
                    return self.send_json(400, {"error": "invalid_recycle_method"})
                cert = f"ECO-{uuid.uuid4().hex[:10].upper()}"
                points = int(option["points"])
                conn.execute(
                    """
                    INSERT INTO recycle_records (product_id, user_id, method_code, status, points_awarded, certificate_no)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (product_id, user_id, method_code, "booked", points, cert),
                )
                conn.execute(
                    "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
                    (user_id, product_id, f"预约回收：{option['title']}", points),
                )
                conn.commit()
            return self.send_json(200, {
                "status": "booked",
                "method_title": option["title"],
                "points_awarded": points,
                "certificate_no": cert,
                "points_total": total_points(user_id),
            })
        if path == "/api/redeem":
            user_id = int(data.get("user_id", 1))
            item_code = data.get("item_code")
            if not item_code:
                return self.send_json(400, {"error": "missing_item_code"})
            with get_db() as conn:
                item = conn.execute(
                    "SELECT * FROM reward_items WHERE item_code = ? AND active = 1",
                    (item_code,),
                ).fetchone()
                if not item:
                    return self.send_json(400, {"error": "invalid_reward_item"})
                current = total_points(user_id)
                required = int(item["points_required"])
                stock = int(item["stock"])
                if stock <= 0:
                    return self.send_json(400, {"error": "out_of_stock", "message": "该奖品库存不足"})
                if current < required:
                    return self.send_json(400, {
                        "error": "insufficient_points",
                        "message": "积分不足，无法兑换该奖品",
                        "points_total": current,
                        "points_required": required,
                    })
                redeem_code = f"RWD-{uuid.uuid4().hex[:10].upper()}"
                conn.execute(
                    """
                    INSERT INTO reward_redemptions (user_id, reward_item_id, points_spent, status, redeem_code)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, int(item["id"]), required, "redeemed", redeem_code),
                )
                conn.execute("UPDATE reward_items SET stock = stock - 1 WHERE id = ?", (int(item["id"]),))
                conn.execute(
                    "INSERT INTO points_ledger (user_id, product_id, action, points) VALUES (?, ?, ?, ?)",
                    (user_id, None, f"兑换奖品：{item['title']}", -required),
                )
                conn.commit()
            return self.send_json(200, {
                "status": "redeemed",
                "item_title": item["title"],
                "item_type": item["item_type"],
                "points_spent": required,
                "redeem_code": redeem_code,
                "points_total": total_points(user_id),
            })
        return self.send_json(404, {"error": "not_found"})


if __name__ == "__main__":
    init_db(force=os.environ.get("RESET_DEMO_DB") == "1")
    print(f"衣循码 Demo 已启动：http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
