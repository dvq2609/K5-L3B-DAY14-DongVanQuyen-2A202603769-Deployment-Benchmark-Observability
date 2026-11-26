# Day 14 Lab — Mission Answers

---

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secrets trong mã nguồn (dòng 17–18)**: `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"` được ghi cứng trực tiếp vào code. Khi push lên GitHub, toàn bộ credential bị lộ ngay lập tức và nằm mãi trong lịch sử Git.
2. **Không có quản lý cấu hình tập trung (dòng 21–22)**: `DEBUG = True` và `MAX_TOKENS = 500` được khai báo cứng, không tách biệt theo môi trường (`development` / `staging` / `production`), muốn đổi cấu hình phải sửa code và deploy lại.
3. **Dùng `print()` thay cho structured logging và log lộ secret (dòng 33–38)**: Dùng `print()` rất khó parse/lọc trên hệ thống thu thập log tập trung (Loki, Datadog). Nghiêm trọng hơn, dòng 34 (`print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`) in trực tiếp API key ra stdout/log.
4. **Không có Health Check & Readiness endpoints (dòng 42–43)**: Thiếu `GET /health` và `GET /ready` nên nền tảng cloud/orchestrator không biết tiến trình có bị treo để tự restart hay chưa sẵn sàng nhận traffic.
5. **Bind cố định `host="localhost"` và `port=8000` (dòng 51–52)**: `localhost` chỉ nhận kết nối nội bộ trên cùng máy, không thể nhận traffic từ bên ngoài Docker container. `port=8000` không đọc biến môi trường `PORT` do các nền tảng như Railway/Render cấp tự động.
6. **Bật `reload=True` (dòng 53)**: Chế độ auto-reload chỉ dành cho môi trường phát triển; chạy trên production gây tốn tài nguyên và dễ làm gián đoạn kết nối.
7. **Không có Graceful Shutdown & thiếu kiểm soát CORS**: Không có `lifespan` hay xử lý tín hiệu `SIGTERM`, nên khi container dừng sẽ cắt ngang các request đang xử lý và không dọn dẹp kết nối tài nguyên.

---

### Exercise 1.2: Chạy và kiểm thử bản `develop`

- **Nhận xét lưu ý K5**: Endpoint `POST /ask` ở bản `develop` nhận `question` qua query parameter (`def ask_agent(question: str)`), gửi JSON body sẽ bị lỗi `422`.
- **Lệnh kiểm thử**:
  ```bash
  curl -X POST "http://localhost:8000/ask?question=Hello"
  ```
- **Kết quả nhận được**:
  ```http
  HTTP/1.1 200 OK
  content-type: application/json

  {"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
  ```
- **Log server in ra (minh hoạ lỗi lộ secret)**:
  ```text
  [DEBUG] Got question: Hello
  [DEBUG] Using key: sk-hardcoded-fake-key-never-do-this
  [DEBUG] Response: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.
  ```

---

### Exercise 1.3: Chạy bản `production` và bảng so sánh

- **Kết quả kiểm thử bản `production`**:
  - `GET /health`:
    ```json
    {"status":"ok","uptime_seconds":1.5,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T10:08:48.712122+00:00"}
    ```
  - `GET /ready`:
    ```json
    {"ready":true}
    ```
  - `POST /ask` (`{"question": "Hello"}`):
    ```json
    {"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","model":"gpt-4o-mini"}
    ```

- **Bảng so sánh `develop` vs `production`**:

| Feature | Develop (`develop/app.py`) | Production (`production/app.py` + `config.py`) | Tại sao quan trọng? |
| :--- | :--- | :--- | :--- |
| **Config & Secrets** | Hardcode trực tiếp trong code (`OPENAI_API_KEY`, `DATABASE_URL`, `PORT=8000`) | Tách ra `config.py`, đọc từ biến môi trường (`os.getenv`), có `validate()` fail-fast khi thiếu `AGENT_API_KEY` ở production | Tránh lộ secret lên Git; dễ đổi cấu hình giữa dev/staging/prod mà không cần sửa code hay build lại image (12-Factor #3). |
| **Health & Readiness** | Không có (`❌`) | Có `GET /health` (liveness + uptime), `GET /ready` (trả `503` khi `is_ready=False`), và `GET /metrics` (`✅`) | Cloud platform dùng `/health` để biết khi nào cần restart container bị treo; Load balancer dùng `/ready` để không gửi traffic vào instance đang khởi động hoặc sắp tắt. |
| **Logging** | Dùng `print()` dạng text tự do, in cả `OPENAI_API_KEY` ra stdout | Structured JSON logging (`logging.basicConfig` + `json.dumps`), chỉ log metadata (`question_length`, `client_ip`), tuyệt đối không log secret | Log dạng JSON giúp công cụ giám sát (Loki, Datadog, ELK) tự động parse, truy vấn và đặt cảnh báo nhanh; không làm rò rỉ dữ liệu nhạy cảm. |
| **Graceful Shutdown** | Không có — tắt đột ngột | Quản lý vòng đời bằng FastAPI `lifespan` + đăng ký `signal.signal(signal.SIGTERM, handle_sigterm)` | Khi deploy phiên bản mới hoặc scale down, server ngừng nhận request mới (`is_ready = False`), xử lý nốt request đang chạy rồi mới thoát, tránh lỗi `502` hoặc mất dữ liệu. |
| **Network & Runtime** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, `port=settings.port`, `reload=settings.debug` | `0.0.0.0` cho phép nhận kết nối từ bên ngoài container; đọc `PORT` giúp tương thích tự động với Railway/Render/Cloud Run; tắt `reload` để ổn định và tiết kiệm CPU/RAM. |
| **API Validation & CORS** | Nhận query param đơn giản, không cấu hình CORS | Nhận JSON body, kiểm tra thiếu `question` trả `422`, cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` | Chuẩn hoá hợp đồng API, báo lỗi rõ ràng và kiểm soát domain frontend được phép gọi API. |

- **Ví dụ cụ thể anti-pattern đã được sửa (kèm dòng code)**:
  - Trong `develop/app.py` (dòng 17–18, 34): hardcode `OPENAI_API_KEY` và in thẳng ra console bằng `print()`.
  - Trong `production/config.py` (dòng 27, 32, 37–46) và `production/app.py` (dòng 28–32, 111–115): đọc toàn bộ key từ `os.getenv(...)`, kiểm tra bắt buộc khi `environment == "production"`, và log dạng JSON chỉ ghi `question_length` và `client_ip`.

---

## Part 2: Docker

### Exercise 2.1: Phân tích `02-docker/develop/Dockerfile`

1. **Base image**: `python:3.11` (bản Debian + Python đầy đủ, dung lượng lớn ~1 GB).
2. **Working directory**: `/app` (`WORKDIR /app` — thư mục làm việc mặc định trong container nơi chứa code và chạy lệnh).
3. **Tại sao `COPY requirements.txt` đứng trước `COPY app.py`**: Để tận dụng **Docker build layer cache**. Khi mã nguồn (`app.py`) thay đổi nhưng `requirements.txt` không đổi, Docker tái sử dụng cache ở layer `pip install`, giúp build lại rất nhanh thay vì tải và cài lại toàn bộ thư viện.
4. **Khác nhau giữa `CMD` và `ENTRYPOINT`**:
   - `CMD` định nghĩa lệnh/tham số mặc định khi container khởi động và **có thể bị ghi đè** nếu truyền lệnh mới trong `docker run <image> <command>`.
   - `ENTRYPOINT` cố định chương trình thực thi chính của container; các tham số truyền thêm trong `docker run` sẽ được **nối vào sau** `ENTRYPOINT` (và thường kết hợp với `CMD` để truyền tham số mặc định).

---

### Exercise 2.2: Build và chạy container `develop`

- **Lệnh build (chạy từ gốc repo)**:
  ```bash
  docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
  ```
- **Kiểm thử container (`POST /ask?question=What+is+Docker`)**:
  ```http
  HTTP/1.1 200 OK
  content-type: application/json

  {"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
  ```

---

### Exercise 2.3: Multi-stage build và so sánh kích thước image

- **Stage 1 (`builder` — `python:3.11-slim`)**: Cài đặt các công cụ biên dịch (`gcc`, `libpq-dev`) và cài toàn bộ Python dependencies với `pip install --no-cache-dir --user -r requirements.txt` vào `/root/.local`.
- **Stage 2 (`runtime` — `python:3.11-slim`)**: Tạo non-root user `appuser`, chỉ `COPY --from=builder /root/.local /home/appuser/.local`, copy `main.py` và `utils/mock_llm.py`, thiết lập `HEALTHCHECK` và chạy `uvicorn` với 2 workers dưới quyền `appuser`.
- **Tại sao image nhỏ hơn đáng kể**: Dùng base `python:3.11-slim` thay cho `python:3.11` full, đồng thời loại bỏ hoàn toàn các công cụ build (`gcc`, `libpq-dev`, apt cache) ở stage `builder` khỏi image cuối cùng.

- **Kết quả đo thực tế bằng `docker images my-agent`**:

| Image | Tag | Kích thước đo được |
| :--- | :--- | ---: |
| `my-agent` | `develop` | **1.67 GB** (~1,670 MB) |
| `my-agent` | `advanced` | **240 MB** |
| **Chênh lệch** | | **Giảm 1,430 MB (~85.6%)** |

---

### Exercise 2.4: Docker Compose Stack (`02-docker/production/docker-compose.yml`)

- **Các service trong stack & cách giao tiếp**:
  Stack khởi chạy **4 service** nằm chung mạng nội bộ `internal` (bridge network), chỉ duy nhất `nginx` mở cổng ra ngoài (`80`, `443`):

  ```text
  Client (HTTP :80 / HTTPS :443)
          │
          ▼
    ┌───────────┐
    │   nginx   │  (Reverse Proxy / Load Balancer, image nginx:alpine)
    └─────┬─────┘
          │ http://agent:8000 (mạng nội bộ internal)
          ▼
    ┌───────────┐
    │   agent   │  (FastAPI + Uvicorn 2 workers, depends_on redis & qdrant healthy)
    └──┬─────┬──┘
       │     │
       │     └──────────────┐
       ▼ redis://redis:6379 ▼ http://qdrant:6333
  ┌─────────┐          ┌──────────┐
  │  redis  │          │  qdrant  │
  │ (cache) │          │ (vector) │
  └─────────┘          └──────────┘
  ```

- **Trạng thái các service khi chạy `docker compose -p k5-day14-docker up -d --build`**:
  ```text
  SERVICE   STATUS                    PORTS
  agent     Up 15 seconds (healthy)   8000/tcp
  nginx     Up 15 seconds             0.0.0.0:80->80/tcp, [::]:80->80/tcp, 0.0.0.0:443->443/tcp, [::]:443->443/tcp
  qdrant    Up 26 seconds (healthy)   6333-6334/tcp
  redis     Up 26 seconds (healthy)   6379/tcp
  ```

- **Kết quả kiểm thử qua Nginx (cổng 80)**:
  - `GET http://localhost/health`:
    ```http
    HTTP/1.1 200 OK
    Server: nginx
    X-Frame-Options: DENY
    X-Content-Type-Options: nosniff
    X-XSS-Protection: 1; mode=block

    {"status":"ok","uptime_seconds":14.6,"version":"2.0.0","timestamp":"2026-11-26T10:19:28.514927"}
    ```
  - `POST http://localhost/ask` (`{"question":"Explain microservices"}`):
    ```http
    HTTP/1.1 200 OK
    {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
    ```
  - Đã dọn stack sạch bằng `docker compose -p k5-day14-docker down -v`.

---

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deploy Agent Part 6 (`06-lab-complete/`) lên Cloud

- **Nền tảng sử dụng**: Render (Web Service `Docker` + Render Key Value `Redis`)
- **Public URL**: https://lab-day14-agent.onrender.com
- **Screenshots**: `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

---

### So sánh `railway.toml` với `render.yaml`

| Tiêu chí | `railway.toml` (Railway) | `render.yaml` (Render Blueprint) | Vì sao khác nhau? |
| :--- | :--- | :--- | :--- |
| **Định dạng & phạm vi** | TOML ngắn gọn, cấu hình **từng service đơn lẻ** (`[build]`, `[deploy]`). | YAML dạng **Infrastructure-as-Code (Blueprint)**, khai báo được nhiều service cùng lúc (`services:`, database, Redis). | Railway ưu tiên cấu hình tối giản trên dashboard/CLI cho từng service; Render dùng Blueprint để đồng bộ toàn bộ kiến trúc từ Git. |
| **Cách khai báo build** | `builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"`. | `type: web`, `runtime: docker`, `dockerfilePath: ./Dockerfile`. | Render quản lý nhiều loại tài nguyên (`web`, `worker`, `cron`, `keyvalue`) nên cần khai báo rõ `type` và `runtime`. |
| **Health check** | `healthcheckPath = "/health"`, `healthcheckTimeout = 30`, `restartPolicyType = "ON_FAILURE"`. | `healthCheckPath: /health`. | Cả hai đều gọi `GET /health` để kiểm tra container sống trước khi định tuyến traffic (zero-downtime deploy). |
| **Biến môi trường & Secret** | Không khai báo trong `railway.toml`; quản lý qua Railway Dashboard hoặc `railway variables set` và reference giữa các service (vd `${{Redis.REDIS_URL}}`). | Khai báo trực tiếp trong `envVars:` của `render.yaml`, dùng `generateValue: true` (tự sinh secret) hoặc `sync: false` (nhập tay trên dashboard) để tránh lộ secret lên Git. | Render Blueprint cần biết danh sách biến môi trường ngay khi khởi tạo từ Git, còn Railway tách riêng phần biến môi trường ở tầng project/service. |

---

### Exercise 3.3: Phân tích CI/CD Pipeline của GCP Cloud Run (`cloudbuild.yaml` & `service.yaml`)

Pipeline trong `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` tự động chạy qua **4 bước tuần tự** (`waitFor`) mỗi khi push lên nhánh `main`:
1. **`test`**: Chạy container `python:3.11-slim`, cài `requirements.txt` + `pytest` và chạy `pytest tests/ -v` — chặn build ngay nếu test fail.
2. **`build`**: Build Docker image và gắn 2 tag (`$COMMIT_SHA` để truy vết chính xác phiên bản và `latest` để tận dụng `--cache-from` tăng tốc build).
3. **`push`**: Đẩy các image tag lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **`deploy`**: Chạy `gcloud run deploy` triển khai image `$COMMIT_SHA` lên Cloud Run (`asia-southeast1`), cấu hình public endpoint, `min-instances=1` (tránh cold start), `max-instances=10`, giới hạn `1 CPU / 512Mi RAM`, và nạp secret an toàn từ **Secret Manager** (`--set-secrets`) tương ứng với khai báo IaC trong `service.yaml` (có `livenessProbe` ở `/health`, `startupProbe` ở `/ready`, `containerConcurrency: 80`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)

- **API key được kiểm tra ở đâu**: Trong dependency `verify_api_key` (dòng 39–54), dùng `APIKeyHeader(name="X-API-Key", auto_error=False)` và gắn vào endpoint `POST /ask` qua `Depends(verify_api_key)` (dòng 70). So sánh với biến môi trường `AGENT_API_KEY`.
- **Điều gì xảy ra nếu thiếu hoặc sai key**: Thiếu header `X-API-Key` → trả về **`401 Unauthorized`**; có header nhưng sai giá trị → trả về **`403 Forbidden`**.
- **Cách rotate API key an toàn**: Sinh key mới, cập nhật biến môi trường `AGENT_API_KEY` trên nền tảng cloud (hoặc hỗ trợ đồng thời 2 key trong giai đoạn chuyển tiếp), sau đó thu hồi key cũ mà không cần sửa code.

- **Kết quả kiểm thử (`AGENT_API_KEY=secret-key-123`)**:
  - **Không có key (`401`)**:
    ```http
    HTTP/1.1 401 Unauthorized
    content-type: application/json

    {"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
    ```
  - **Có key hợp lệ (`200`)**:
    ```http
    HTTP/1.1 200 OK
    content-type: application/json

    {"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
    ```

---

### Exercise 4.2: JWT Authentication (`04-api-gateway/production/`)

- **JWT Flow (`auth.py`)**:
  1. Client gửi `username` / `password` (`student` / `demo123`) tới `POST /auth/token`.
  2. Server xác thực qua `authenticate_user`, tạo JWT ký bằng thuật toán `HS256` (`create_token`) chứa payload `sub` (username), `role`, `iat`, `exp` (hết hạn sau 60 phút).
  3. Client đính kèm header `Authorization: Bearer <REDACTED_TOKEN>` khi gọi `POST /ask`.
  4. Dependency `verify_token` giải mã & kiểm tra chữ ký + hạn dùng (stateless, không cần truy vấn DB mỗi request). Nếu thiếu token hoặc hết hạn → `401`; token sai chữ ký → `403`.

- **Kết quả kiểm thử (`curl -i`, đã che token)**:
  - **Không có token (`401`)**:
    ```http
    HTTP/1.1 401 Unauthorized
    www-authenticate: Bearer
    content-type: application/json
    x-content-type-options: nosniff
    x-frame-options: DENY
    x-xss-protection: 1; mode=block
    referrer-policy: strict-origin-when-cross-origin

    {"detail":"Authentication required. Include: Authorization: Bearer <token>"}
    ```
  - **Có token hợp lệ (`200`)** (`Authorization: Bearer <REDACTED_TOKEN>`):
    ```http
    HTTP/1.1 200 OK
    content-type: application/json
    x-content-type-options: nosniff
    x-frame-options: DENY

    {"question":"Explain JWT","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
    ```

---

### Exercise 4.3: Rate Limiting (`04-api-gateway/production/rate_limiter.py`)

- **Thuật toán sử dụng**: **Sliding Window** (cửa sổ trượt 60 giây) dùng `collections.deque` lưu danh sách timestamp của từng user; mỗi request mới sẽ `popleft()` các timestamp cũ hơn `now - window_seconds` rồi kiểm tra `len(window) >= max_requests`.
- **Giới hạn mặc định**:
  - `user` (`student`): **10 requests / 60 giây** (`rate_limiter_user`).
  - `admin` (`teacher`): **100 requests / 60 giây** (`rate_limiter_admin`).
- **Cách phân quyền / bypass cho admin**: Trong `app.py` (dòng 141), dựa vào `user["role"]` lấy từ JWT để chọn `rate_limiter_admin` thay vì `rate_limiter_user` (hoặc bỏ qua check nếu cần bypass hoàn toàn).

- **Kết quả vòng lặp kiểm thử vượt giới hạn (tài khoản `student` — 10 req/phút)**:
  ```text
  Request 1..10 -> HTTP 200
  Request 11    -> HTTP 429
  Request 12    -> HTTP 429
  ```
- **Output `curl -i` khi chạm ngưỡng (`429 Too Many Requests`)**:
  ```http
  HTTP/1.1 429 Too Many Requests
  x-ratelimit-limit: 10
  x-ratelimit-remaining: 0
  x-ratelimit-reset: 1795688781
  retry-after: 59
  content-type: application/json

  {"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
  ```

---

### Exercise 4.4: Cost Guard (`04-api-gateway/production/cost_guard.py`)

- **Vì sao cần cả Rate Limit và Cost Guard**:
  - **Rate Limit** bảo vệ **tốc độ** (chống spam/DDoS làm sập server, giới hạn số request/phút).
  - **Cost Guard** bảo vệ **tiền bạc** (chống hóa đơn LLM tăng vọt khi user gửi ít request nhưng mỗi request chứa prompt/response rất dài, tốn nhiều token).
- **Cách triển khai Cost Guard trong production (Stateless với Redis)**:
  - Trong bản mẫu `cost_guard.py`, `check_budget()` kiểm tra ngân sách user (`$1/ngày`, vượt → `402 Payment Required`), ngân sách toàn hệ thống (`$10/ngày`, vượt → `503`), và ghi log cảnh báo ở mức `80%`; sau khi gọi LLM xong, `record_usage()` tính chi phí theo giá input/output token (`PRICE_PER_1K_INPUT_TOKENS`, `PRICE_PER_1K_OUTPUT_TOKENS`) và cộng dồn.
  - Để chạy trên nhiều instance (stateless), chuyển phần lưu trữ từ dict trong RAM sang **Redis**: dùng key theo chu kỳ như `budget:{user_id}:{YYYY-MM}` (hoặc theo ngày `YYYY-MM-DD`), đọc tổng chi phí hiện tại bằng `GET` để chặn với mã **`402`** nếu vượt ngưỡng, và cộng dồn an toàn bằng `INCRBYFLOAT` kèm đặt TTL (`EXPIRE`) để tự reset khi sang chu kỳ mới.

---

## Part 5: Scaling & Reliability

### Exercise 5.1: Health Check (`/health`) vs Readiness Check (`/ready`) (`05-scaling-reliability/develop/app.py`)

- **Liveness probe (`GET /health`)**: Trả lời câu hỏi *"Process/container còn sống không?"*. Trả `200 OK` (kèm `status`, `uptime_seconds`, `checks`) khi tiến trình còn hoạt động. Nếu endpoint này timeout hoặc lỗi liên tục, nền tảng (Docker/Kubernetes/Railway) sẽ **restart container**.
- **Readiness probe (`GET /ready`)**: Trả lời câu hỏi *"Instance này đã sẵn sàng nhận traffic chưa?"*. Trả `200 OK` khi mọi dependency (model, DB, Redis) đã sẵn sàng và `_is_ready = True`; trả **`503 Service Unavailable`** khi đang khởi động, đang tắt (`shutdown`), hoặc mất kết nối Redis/DB. Load balancer dùng `/ready` để **tạm ngừng route traffic** vào instance chưa sẵn sàng mà không cần kill/restart nó.

---

### Exercise 5.2: Graceful Shutdown (`SIGTERM`)

- Trong `05-scaling-reliability/develop/app.py`:
  1. Middleware `track_requests` đếm số request đang xử lý (`_in_flight_requests`).
  2. Đăng ký handler cho `SIGTERM`/`SIGINT` và cấu hình `uvicorn.run(..., timeout_graceful_shutdown=30)`.
  3. Khi nhận `SIGTERM` (lúc `docker stop` hoặc rolling deploy), FastAPI kích hoạt nhánh shutdown trong `lifespan`: đặt `_is_ready = False` để Load Balancer ngừng gửi request mới, vòng lặp chờ `_in_flight_requests == 0` (tối đa 30s) để hoàn tất toàn bộ request đang chạy, rồi mới thoát sạch (exit code `0`).
- **Ý nghĩa**: Tránh cắt ngang kết nối người dùng (lỗi 502/504) và tránh làm hỏng dữ liệu ghi dở khi deploy phiên bản mới (zero-downtime deployment).

---

### Exercise 5.3: Stateless Design — Vì sao state trong RAM hỏng khi scale nhiều instance?

- **Anti-pattern (Stateful in-memory)**: Lưu `conversation_history = {}` hoặc bộ đếm rate limit trong RAM của từng process Python. Khi chạy nhiều instance sau Load Balancer (Nginx), request 1 vào `agent-1` nhưng request 2 lại vào `agent-2` (không có dữ liệu của `agent-1`) → mất ngữ cảnh hội thoại, đếm sai rate limit, và mất sạch state nếu 1 container restart.
- **Giải pháp (Stateless + Redis)**: Tách toàn bộ state (session history, rate limit counter, cost guard) ra lưu chung trong **Redis**. Mọi instance `agent` đều hoàn toàn tương đương nhau (stateless), có thể scale ngang (`--scale agent=N`) hoặc restart bất kỳ instance nào mà không mất dữ liệu.

---

### Exercise 5.4 & 5.5: Load Balancing (`--scale agent=3`) & Kiểm thử Stateless (`test_stateless.py`)

- **Lệnh thực hiện** (tại `05-scaling-reliability/production/`, sau khi tạo `.env.local` rỗng):
  ```bash
  docker compose -p k5-day14-scaling up -d --build --scale agent=3
  python test_stateless.py
  docker compose -p k5-day14-scaling down -v
  ```

- **Trạng thái các container đang chạy**:
  ```text
  NAME                       SERVICE   STATUS
  k5-day14-scaling-agent-1   agent     Up 10 seconds (healthy)
  k5-day14-scaling-agent-2   agent     Up 10 seconds (healthy)
  k5-day14-scaling-agent-3   agent     Up 10 seconds (healthy)
  k5-day14-scaling-nginx-1   nginx     Up 10 seconds
  k5-day14-scaling-redis-1   redis     Up 21 seconds (healthy)
  ```

- **Kết quả chạy `python test_stateless.py` (qua Nginx cổng `8080`, endpoint `POST /chat`)**:
  ```text
  Session ID: 577b0744-a4f8-4f9e-8031-3aaa11cb4298

  Request 1: [instance-c51679]  Q: What is Docker?
  Request 2: [instance-18678e]  Q: Why do we need containers?
  Request 3: [instance-8474a3]  Q: What is Kubernetes?
  Request 4: [instance-c51679]  Q: How does load balancing work?
  Request 5: [instance-18678e]  Q: What is Redis used for?

  Total requests: 5
  Instances used: {'instance-18678e', 'instance-c51679', 'instance-8474a3'}
  ✅ All requests served despite different instances!

  --- Conversation History ---
  Total messages: 10 (5 user + 5 assistant)
  ✅ Session history preserved across all instances via Redis!
  ```

- **Giải thích kết quả**:
  - 5 request liên tiếp trong cùng 1 `session_id` được Nginx phân phối đều sang cả **3 container khác nhau** (`instance-c51679`, `instance-18678e`, `instance-8474a3`).
  - Khi gọi `GET /chat/{session_id}/history`, hệ thống trả về đầy đủ **10 tin nhắn** (5 câu hỏi + 5 câu trả lời) theo đúng thứ tự, chứng minh toàn bộ trạng thái hội thoại đã được chia sẻ thống nhất qua Redis thay vì nằm cục bộ trong RAM của từng instance.

---

## Part 6: Final Project — Output `check_production_ready.py`

Chạy đầy đủ (có Docker, môi trường POSIX Linux) trên `06-lab-complete/`:

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

- **Thông số đo thực tế nổi bật**:
  - Kích thước Docker image (multi-stage `python:3.11-slim`, non-root `appuser`): **238 MB** (< 500 MB).
  - Rate limit (sliding window Redis sorted set): chặn **429** sau đúng 5 request (`RATE_LIMIT_PER_MINUTE=5`) và giữ nguyên trạng thái sau khi restart agent.
  - Cost guard (Redis `INCRBYFLOAT`): chặn **402** ngay request đầu khi budget = `0.000001 USD`.
  - Graceful shutdown: `SIGTERM` khi đang có request vẫn trả `200` và thoát với `exit code 0`; `docker stop` tắt êm trong **0.7s** (< 10s).
  - Structured logging: **12 dòng JSON hợp lệ** cho toàn bộ log ứng dụng.

---

## AI Log

| Phần | Đã hỏi AI gì | Nhận được gì | Tự kiểm tra / điều chỉnh thế nào |
| :--- | :--- | :--- | :--- |
| **Tổng quan & CP1** | Đọc repo, kiểm tra các yêu cầu cần hoàn thiện và hướng dẫn thực hiện CP1; hỗ trợ xử lý lỗi `curl` trên PowerShell và chạy kiểm thử Exercise 1.2–1.3. | Lộ trình 8 checkpoint theo Rubric K5, giải thích lỗi alias `curl` trên PowerShell (`curl.exe`), chạy kiểm thử thực tế `develop/app.py` và `production/app.py`, tổng hợp kết quả vào `MISSION_ANSWERS.md`. | Đã đối chiếu lại mã nguồn thực tế trong `01-localhost-vs-production/develop/app.py`, `production/app.py`, `production/config.py` và xác nhận output HTTP 200 thật từ cả hai phiên bản. |
| **CP2 (Part 2 — Docker)** | Hướng dẫn Exercise 2.1–2.4, chạy build 2 image Docker (`develop` & `advanced`), đo dung lượng thực tế và chạy stack Docker Compose với Nginx. | Build và chạy kiểm thử trực tiếp trên Docker Desktop, đo được `my-agent:develop` (1.67 GB) và `my-agent:advanced` (240 MB — giảm 85.6%), test `/health` và `/ask` qua Nginx trả 200 OK, điền Part 2 vào `MISSION_ANSWERS.md`. | Đã kiểm tra trực tiếp `Dockerfile` và `docker-compose.yml` của cả hai bản, xác nhận số MB đo thật từ `docker images` và dọn sạch stack bằng `docker compose -p k5-day14-docker down -v`. |
| **CP3 (Part 4 — API Security)** | Chạy kiểm thử Exercise 4.1–4.3 (`develop` API key và `production` JWT + Rate Limiting) và giải thích cơ chế Cost Guard (Exercise 4.4). | Cài `pyjwt`, chạy kiểm thử thực tế thu được đầy đủ mã `401 / 200 / 429` (đã che token), phân tích thuật toán Sliding Window và thiết kế Cost Guard với Redis, cập nhật Part 4 vào `MISSION_ANSWERS.md`. | Đã kiểm tra lại `auth.py`, `rate_limiter.py`, `cost_guard.py` và xác nhận đúng ngưỡng 10 req/phút của tài khoản `student` (request thứ 11 trả `429` kèm `Retry-After`). |
| **CP4 (Part 5 — Scaling & Reliability)** | Chạy stack 3 instance với Nginx + Redis (`-p k5-day14-scaling --scale agent=3`), chạy `test_stateless.py` và điền Part 5 vào `MISSION_ANSWERS.md`. | Bật stack 3 agent + Redis + Nginx thành công, chạy `test_stateless.py` ghi nhận traffic chia đều cho cả 3 instance (`instance-c51679`, `instance-18678e`, `instance-8474a3`) và lưu trọn 10 tin nhắn trong Redis, dọn stack sạch sẽ. | Đã đọc `05-scaling-reliability/develop/app.py`, `docker-compose.yml` và `test_stateless.py` để đối chiếu cơ chế `/health`, `/ready`, `SIGTERM` và thiết kế stateless. |
| **CP5 (Part 6 — Final Project)** | Đọc khung `06-lab-complete/` và hoàn thiện toàn bộ `TODO` (code Python, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `railway.toml`, `render.yaml`) để đạt `PASS 12/12`. | Viết đầy đủ 6 module trong `06-lab-complete/app/` (env config, Redis client, API key auth, sliding-window rate limiter, Redis cost guard, JSON logging + lifespan shutdown + `/health`/`/ready`/`/ask`) và toàn bộ file cấu hình Docker/Cloud. Chạy `python check_production_ready.py` đạt **`PASS 12/12` (43/43 checks passed)**, image **238 MB**, `docker stop` **0.7s**. | Giữ nguyên tuyệt đối `check_production_ready.py`; đã kiểm tra chạy thực tế với Redis container, restart stateless, SIGTERM và Docker build/run/stop. |
| **CP6 (Part 3 — Cloud Deployment)** | So sánh `railway.toml` với `render.yaml`, phân tích pipeline CI/CD Cloud Run từ `cloudbuild.yaml` & `service.yaml`, và chuẩn bị mẫu `DEPLOYMENT.md`. | Điền bảng so sánh cấu hình Railway vs Render, tóm tắt 4 bước pipeline Cloud Build/Cloud Run vào `MISSION_ANSWERS.md`, tạo khung `DEPLOYMENT.md` sẵn sàng điền URL thực tế sau khi deploy. | Đã đọc trực tiếp `03-cloud-deployment/production-cloud-run/cloudbuild.yaml`, `service.yaml` và đối chiếu với `06-lab-complete/railway.toml`, `render.yaml`. |
| **CP7 (Part 7 Bước 1 — Benchmark & Eval Local)** | Chạy 4 mức concurrency, 3 mức `MOCK_SLOW_RATE`, eval v1/v2, bổ sung `KNOWLEDGE_BASE` để đạt 23/23 PASS và điền phần local của `BENCHMARK_REPORT.md`. | Chạy tạo đủ 10 file JSON trong `reports/`, sửa `KNOWLEDGE_BASE` trong `mock_llm.py` cho `security-02` và `scaling-03` đạt **100% (23/23, 0 regression)**, điền đầy đủ mục 1–3 trong `BENCHMARK_REPORT.md` khớp 100% số liệu JSON. | Đã giữ nguyên `golden_dataset.jsonl`, đối chiếu trực tiếp từng con số từ 10 file JSON trong `reports/` trước khi ghi báo cáo. |
| **CP8 (Part 7 Bước 2 — Observability Stack)** | Bật stack Docker `-p k5-day14-observability`, sửa lỗi `PYTHONUSERBASE` trong `production/Dockerfile`, chạy Locust headless `scale_1` & `scale_3`, kích hoạt alert firing, trích `trace_id` + log JSON và hoàn thiện `BENCHMARK_REPORT.md`. | Thu được `scale_1_stats.csv` và `scale_3_stats.csv`, trích được trace chậm (`a3879ab468253e1d8292d04b8d632ea8`, 1691.8ms) + trace lỗi (`753316931e48c546f467f70fb2596b67`) khớp dòng log JSON thật, kích hoạt ≥ 2 alert firing đồng thời trên Prometheus và hoàn thiện toàn bộ mục 4–6 của `BENCHMARK_REPORT.md`. | Đã đối chiếu trực tiếp số liệu từ `benchmark-results/scale_1_stats.csv` & `scale_3_stats.csv`, log container thật và trạng thái thực tế từ Prometheus API. |
