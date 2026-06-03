# U Stock — US Narrative Markets

美股叙事看板：FastAPI 实时行情 API + React/Vite 前端。

## 前端生产构建（混淆）

```bash
cd us-narrative-market
npm install
npm run build
```

生产包输出到 `us-narrative-market/dist/`（Terser 压缩 + javascript-obfuscator，无 source map）。

开发模式（未混淆）：

```bash
npm run dev
```

API 代理至 `http://127.0.0.1:8000`。

## 后端

```bash
pip install -r requirements.txt
python live_market_server.py
```

环境变量见 `.env.example`（勿提交 `.env`）。
