# US Narrative Market（实时版）

**不再使用静态 JSON 或模拟数据。** 行情由本地 API 从 Yahoo Finance 实时拉取。

## 必须同时运行两个服务

### 1. 实时行情 API（终端 1）

```bash
cd "C:\Users\TZH\Desktop\新建文件夹 (2)"
pip install httpx fastapi uvicorn
python live_market_server.py
```

- 数据源：**Yahoo Finance**（价格、24h 涨跌幅）
- 默认每 **90 秒** 全量刷新
- 首次启动约 **3–5 分钟** 拉完 4000+ 标的

### 2. 前端（终端 2）

```bash
cd us-narrative-market
npm install
npm run dev
```

打开 http://localhost:5173（通过 Vite 代理访问 `/api/market`）

或一键：`.\start_dev.ps1`

## 可选：市值 + 真实行业赛道

注册 [Financial Modeling Prep](https://financialmodelingprep.com) 免费 API Key，写入环境变量：

```powershell
$env:FMP_API_KEY = "你的key"
python live_market_server.py
```

将提供：**市值**、**公司全称**、**GICS 行业** → 映射为 AI / 光通信等赛道标签。

## 数据说明

| 字段 | 来源 |
|------|------|
| 价格、24h% | Yahoo Finance spark（最近交易日收盘价） |
| 市值 | FMP quote（需 API Key） |
| 赛道 | FMP profile 的 sector/industry（需 API Key） |
| 涨跌家数、情绪指数 | 由上述实时数据统计 |
| 赛道涨跌贡献 | Σ(市值×24h%)，基于实时数据计算 |

## 更新股票列表

重新抓取 Binance 列表后，重启 `live_market_server.py` 即可。
