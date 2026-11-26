# Deployment Information — Day 14 Final Project

## Public URL
https://lab-day14-agent.onrender.com

## Platform
Render (Web Service `Docker` + Render Key Value `Valkey 8 / Redis`, Region `Singapore`)

## Environment Variables Set (trên Cloud Dashboard — không ghi giá trị thật vào Git)
- `PORT` (tự động cấp bởi nền tảng)
- `ENVIRONMENT=production`
- `REDIS_URL` (kết nối tới dịch vụ Redis trên cloud)
- `AGENT_API_KEY` (secret đặt trên dashboard)
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`

## Verification Commands (4 lệnh tự kiểm CP6)

Đặt biến môi trường local trước khi chạy:
```bash
export BASE="https://lab-day14-agent.onrender.com"
export AGENT_API_KEY="<YOUR_API_KEY>"
```

1. **Liveness (`GET /health` → `200`)**:
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
# Expected: 200
```

2. **Readiness (`GET /ready` → `200`, xác nhận Redis hoạt động)**:
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
# Expected: 200
```

3. **Auth reject (`POST /ask` không có key → `401`)**:
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'
# Expected: 401
```

4. **Auth success (`POST /ask` có `X-API-Key` → `200`)**:
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
# Expected: 200
```

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
