# 衣循码：一衣一码服饰低碳护照 Demo

这是一个可直接运行的 MVP：SQLite + HTML/CSS/JS。默认版本不依赖第三方库；也附带 Flask 版本。

## 功能

- 产品列表与单件服饰低碳护照
- 首页输入衣服 ID 获取详细信息，默认 Demo ID：`SRS-POLO-0001`
- 二维码扫描页：支持摄像头扫码识别产品二维码，也支持手动输入 ID
- 每个产品卡片附带 Demo 二维码
- 供应链生命周期时间轴
- 生命周期碳足迹账本
- 碳排放估算规则说明页
- 低碳洗护建议生成
- 旧衣回收预约与积分发放
- 积分商城：棉袜、折扣券、免邮券、维修服务等兑换
- 兑换成功后显示兑换后剩余积分
- 兑换记录、库存扣减、积分扣减
- 内置 SQLite demo 数据

## 运行方式 A：无依赖版本，推荐

```bash
cd carbon_passport_demo
python stdlib_app.py
```

打开浏览器访问：

```text
http://127.0.0.1:5000
```

## 运行方式 B：Flask 版本

```bash
cd carbon_passport_demo
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
python app.py
```

## 常用页面

```text
http://127.0.0.1:5000/
http://127.0.0.1:5000/scan
http://127.0.0.1:5000/carbon-rules
http://127.0.0.1:5000/passport/SRS-POLO-0001
```

## 重置数据库

无依赖版本：

```bash
RESET_DEMO_DB=1 python stdlib_app.py
```

Flask 版本：

```bash
RESET_DEMO_DB=1 python app.py
```

Windows PowerShell：

```powershell
$env:RESET_DEMO_DB="1"; python stdlib_app.py
```

## 主要文件

- `stdlib_app.py`：无第三方依赖的可运行后端，推荐演示使用
- `app.py`：Flask 后端和 API
- `schema.sql`：数据库表结构，包含奖品表 `reward_items` 和兑换记录表 `reward_redemptions`
- `demo_data.sql`：数据库 demo 数据，包含免邮券、低碳棉袜、折扣券、再生帆布袋等奖品
- `templates/index.html`：产品列表页
- `templates/passport.html`：低碳护照详情页
- `templates/scan.html`：二维码扫描与 ID 查询页
- `templates/carbon_rules.html`：碳排放计算规则说明页
- `static/images/`：商品图片
- `static/qrcodes/`：四个 Demo 产品二维码
- `static/style.css`：页面样式
- `carbon_passport_demo.db`：已生成的 SQLite demo 数据库

## Demo 产品 ID

- `SRS-POLO-0001`：Polo 衫
- `SRS-TEE-0002`：T 恤
- `SRS-NONIRON-0003`：免烫衬衫
- `SRS-LONGSLEEVE-0004`：长袖衬衫

## API 示例

### 获取产品护照数据

```bash
curl http://127.0.0.1:5000/api/product/SRS-POLO-0001
```

### 生成低碳洗护建议

```bash
curl -X POST http://127.0.0.1:5000/api/care-advice \
  -H "Content-Type: application/json" \
  -d '{"product_id":"SRS-POLO-0001","user_id":1,"wash_frequency":"twice_month","water_temp":"cold","drying_method":"air","years_used":3}'
```

### 预约回收

```bash
curl -X POST http://127.0.0.1:5000/api/recycle \
  -H "Content-Type: application/json" \
  -d '{"product_id":"SRS-POLO-0001","user_id":1,"method_code":"campus_box"}'
```

### 查看奖品列表与最近兑换记录

```bash
curl http://127.0.0.1:5000/api/rewards
```

### 兑换奖品

```bash
curl -X POST http://127.0.0.1:5000/api/redeem \
  -H "Content-Type: application/json" \
  -d '{"user_id":1,"item_code":"cotton_socks"}'
```

内置奖品 demo：

- `free_shipping_coupon`：免邮券，30 积分
- `repair_service`：衬衫小修服务券，60 积分
- `cotton_socks`：低碳棉袜，80 积分
- `discount_20`：20 元折扣券，120 积分
- `recycled_tote`：再生帆布袋，150 积分
- `natural_dye_handkerchief`：天然染手帕，180 积分

Demo 默认给演示用户 100 初始积分，方便现场演示兑换流程。正式落地时可删除该初始积分，改为通过扫码、洗护问答、回收等行为累积积分。

## 数据说明

当前碳足迹数据为 Demo 示例值，不代表真实产品核算结果。正式落地时，应替换为企业真实批次数据、能源数据、运输数据和第三方核算因子。
