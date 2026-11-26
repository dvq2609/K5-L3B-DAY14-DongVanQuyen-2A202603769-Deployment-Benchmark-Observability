# Benchmark & Observability Report — Day 14

**Họ tên:** Đồng Văn Quyến(`2A202603769`)  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows 11, Python 3.14, Docker Desktop 29.9.3 (WSL2)

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Đảm bảo 95% người dùng nhận phản hồi dưới nửa giây (khớp ngưỡng mặc định của `load_test.py` và alert `AgentHighLatency` khi p95 tăng bất thường). |
| Error rate `/ask` | `< 2.0 %` | Cho phép sai số nhỏ từ lỗi upstream ngẫu nhiên (`MOCK_ERROR_RATE=0.01`), nhưng vẫn chặn kịp thời sự cố diện rộng (error budget = 2%). |
| Accuracy trên golden dataset | `≥ 90 %` *(mục tiêu sau sửa KB: `100 %`)* | Đảm bảo chất lượng câu trả lời không suy giảm khi cập nhật prompt/KB và không xảy ra regression trước khi deploy. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

*(Nguồn: `reports/load_v2_c1.json`, `load_v2_c10.json`, `load_v2_c50.json`, `load_v2_c100.json` — 300 requests/mức, `MOCK_SLOW_RATE=0.03`)*

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 3.73 | 204.9 | 239.3 | 1714.4 | 0.00% | PASS |
| 10 | 35.18 | 200.8 | 450.4 | 1704.2 | 0.67% | PASS |
| 50 | 97.61 | 205.9 | 526.2 | 1723.7 | 0.67% | FAIL |
| 100 | 68.95 | 591.9 | 3307.0 | 3523.8 | 1.33% | FAIL |

**Nhận xét:** RPS **không tăng tuyến tính** theo concurrency. Từ `c=1 → c=10 → c=50`, RPS tăng mạnh (`3.73 → 35.18 → 97.61`) vì `app.py` dùng `async/await` xử lý tốt I/O song song. Tuy nhiên tại `c=50`, `p95` đã vượt ngưỡng SLO (`526.2 ms > 500 ms`), và đến `c=100`, hệ thống chạm điểm bão hoà (event loop/socket/OS scheduling trên 1 tiến trình uvicorn bị nghẽn), làm **RPS tụt ngược xuống `68.95`** trong khi `p50` vọt lên `591.9 ms` và `p95` vọt lên `3307.0 ms`.

---

### 2.2 Tail latency

*(Nguồn: `reports/load_v2_slow_0.json`, `load_v2_slow_0.03.json`, `load_v2_slow_0.1.json` — 300 requests, `concurrency=20`)*

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 216.5 | 459.7 | 483.7 |
| 0.03 (mặc định) | 277.0 | 501.2 | 1717.5 |
| 0.1 | 395.5 | 1712.7 | 1735.8 |

**Nhận xét:** **p99 và p95** là hai chỉ số nhạy nhất với request chậm (tail latency). Khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03` (chỉ 3% request chậm), `avg` chỉ nhích nhẹ từ `216.5 ms` lên `277.0 ms` (trông vẫn rất "đẹp"), nhưng `p99` đã tăng gấp **3.5 lần** (`483.7 ms → 1717.5 ms`). Khi lên `0.1` (10% chậm), `avg` vẫn dưới `400 ms` (`395.5 ms`), nhưng `p95` đã vọt lên `1712.7 ms`. Vì giá trị trung bình (average) bị kéo phẳng bởi đa số request nhanh và **che giấu trải nghiệm tệ của nhóm người dùng đuôi dài**, SLO bắt buộc phải đặt theo **p95 hoặc p99**.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

*(Nguồn: `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`)*

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.35% (1/23) | 91.30% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 56.8 | 108.8 | 116.1 |
| Tổng cost (USD) | $0.000400 | $0.000758 | $0.000811 |
| Cost / câu đúng (USD) | $0.00039975 | $0.00003607 | $0.00003528 |
| Quality gate | FAIL | PASS (≥ 80%, 0 regression) | PASS (≥ 100%, 0 regression) |

**Những câu v2 trả lời sai ban đầu và cách đã sửa (`06-lab-complete/benchmark-observability/develop/utils/mock_llm.py`):**

| ID | Keyword bị thiếu | Đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Bổ sung tài liệu về JWT vs API key vào `KNOWLEDGE_BASE` với từ khoá `["jwt", "api key", "xác thực"]`, giải thích rõ JWT là token stateless có thời gian hết hạn (`exp`) và chữ ký số (`signature`). |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Bổ sung tài liệu về Kubernetes HPA vào `KNOWLEDGE_BASE` với từ khoá `["hpa", "kubernetes", "autoscal"]`, nêu rõ HPA tự scale dựa trên CPU, memory và custom metrics. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- **Chất lượng vs Chi phí**: Agent v2 (có bước RAG retrieval) dùng gần gấp đôi token (`108.8–116.1` vs `56.8` tokens/câu) nên tổng chi phí tăng gần gấp đôi (`$0.000811` vs `$0.000400`). Tuy nhiên xét trên **cost / câu trả lời đúng**, v2 sau sửa KB chỉ tốn **`$0.00003528`** — **rẻ hơn tới 11.3 lần** so với v1 (`$0.00039975`), vì v1 trả lời sai 22/23 câu.
- **Latency**: v2 chậm hơn một chút ở p50 (`200.7 ms` vs `175.6 ms`) do thêm bước retrieval (~20ms) và prompt dài hơn, đây là đánh đổi hoàn toàn xứng đáng để tăng accuracy từ `4.35%` lên `100%`.

**Cách dùng exit code của `run_eval.py` để chặn merge trong CI/CD:**
- `eval/run_eval.py` kết thúc bằng `raise SystemExit(0 if gate_ok else 1)`: trả **exit code `0`** khi `accuracy >= --min-accuracy` **và** không có câu nào bị regression so với `--baseline`; ngược lại trả **exit code `1`**.
- Trong GitHub Actions (CI job chạy trên Pull Request), chỉ cần khởi động agent rồi chạy:
  ```yaml
  - name: Run Eval Quality Gate
    run: |
      python eval/run_eval.py \
        --url http://localhost:8002 \
        --min-accuracy 0.95 \
        --baseline reports/eval_v2.json
  ```
  Nếu bước này trả **exit code `1`**, job CI sẽ báo **FAIL** và GitHub Branch Protection Rule sẽ tự động **chặn merge PR** cho đến khi chất lượng đạt chuẩn và hết regression.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`) — thấy rõ 4 Golden Signals (Traffic, Error rate, p95, In-flight, Instances, Cost 1h)
- [x] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`) — thấy rõ span `chat mock-llm-small` chiếm ~1691.8 ms (~98% tổng thời gian)
- [x] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`) — có event `exception` (`Upstream LLM error: 503 Service Unavailable (mock)`)
- [x] Trang Alerts của Prometheus với ≥ 2 alert đang **firing** (`screenshots/prometheus-alert-firing.png`)

*(Trả lời Exercise 7.4 — kiểm tra bảo mật endpoint `/metrics`):*
- `GET http://localhost:8080/metrics` qua Nginx trả về **`404`** vì `nginx.conf` cố tình chặn đường dẫn `/metrics` từ bên ngoài; chỉ Prometheus trong mạng nội bộ Docker (`obs_net`) mới scrape trực tiếp `agent:8000/metrics` để không làm lộ thông tin nội bộ hệ thống.

---

### 4.2 Thí nghiệm "phá hệ thống"

*(Chạy trên stack `-p k5-day14-observability` với Locust tạo tải liên tục)*

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`> 5%`, `for: 1m`) | ~75 giây (15s scrape + 60s `for`) | **Error rate** chuyển đỏ (~20%), **Requests/s theo status** tăng mạnh nhóm `5xx` |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`> 1s`, `for: 2m`) | ~135 giây (15s scrape + 120s `for`) | **Latency p50/p95/p99/avg** thấy `p95` vọt lên > 1.7s trong khi `avg` tăng ít hơn |
| C | `LLM_MODEL=mock-llm-large` *(hoặc tải cao 100 users)* | `LLMCostBurnRateHigh` (`> $2/h`, `for: 2m`) | ~135 giây (sau khi rate 5m vượt ngưỡng + 2m `for`) | **Cost USD/giờ** và **LLM p95** tăng vọt |
| D | `docker pause k5-day14-observability-agent-1` | `AgentInstanceDown` (`up == 0`, `for: 30s`) | **52 giây** (đo thực tế qua Prometheus API) | **Instances up** giảm, Prometheus `Targets` báo target down; lỗi 504 ở tầng Nginx không tăng panel Error rate của agent |
| E | `AGENT_VERSION=v1` | **Không có alert nào firing** | N/A | **Retrieval hit ratio** tụt về 0%, **Tokens/s** giảm, bảng **Agent Version** đổi sang `v1` |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**
- Các metric hạ tầng (latency, error rate, uptime) chỉ đo xem hệ thống **có chạy nhanh và không lỗi 5xx hay không**, hoàn toàn **không biết câu trả lời có đúng hay không** (silent quality degradation).
- Để phát hiện trong production, cần kết hợp:
  1. **Eval quality gate tự động trong CI/CD** (`eval/run_eval.py --baseline` trên golden dataset) để chặn merge/deploy trước khi ra production.
  2. **Online evaluation & business metrics**: theo dõi `retrieval_hit_ratio`, tỷ lệ feedback thumbs-up/down của người dùng, và chạy **LLM-as-a-Judge** trên mẫu ngẫu nhiên (vd 5% traffic thật) rồi đặt alert khi chất lượng/hit-ratio tụt bất thường.

---

### 4.3 Debug bằng trace

Chọn 1 trace chậm thực tế trích từ stack `k5-day14-observability`:

- **`trace_id`**: `a3879ab468253e1d8292d04b8d632ea8`
- **Tổng thời gian**: `~1720 ms` (gồm retrieval ~20 ms + LLM call `1691.8 ms` + overhead FastAPI ~8 ms)
- **Span chiếm nhiều thời gian nhất**: `chat mock-llm-small` (**`1691.8 ms`**, chiếm **~98.4%** tổng thời gian request → chứng tỏ nút thắt nằm ở upstream LLM, không phải ở code ứng dụng hay bước retrieval)
- **Dòng log JSON tương ứng** (grep theo `trace_id` từ `docker compose -p k5-day14-observability logs agent`):

```json
{"ts": "2026-11-26T12:37:24.632471+00:00", "level": "INFO", "service": "observable-agent", "instance": "ad0edfae60de", "event": "llm_call", "trace_id": "a3879ab468253e1d8292d04b8d632ea8", "span_id": "9c8241c0ca66e15a", "request_id": "a9fc311bad9b", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 76, "output_tokens": 39, "cost_usd": 3.5e-05, "llm_ms": 1691.8}
```

- **Trace lỗi minh hoạ** (`trace_id`: `753316931e48c546f467f70fb2596b67`):
```json
{"ts": "2026-11-26T12:37:23.382914+00:00", "level": "INFO", "service": "observable-agent", "instance": "ac14a8570aa7", "event": "llm_error", "trace_id": "753316931e48c546f467f70fb2596b67", "span_id": "f4eb3d4199eb1629", "request_id": "26a54dc5c0fb", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

*(Nguồn: `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` — dòng `POST /ask` và `Aggregated`)*

| Số instance | Endpoint | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---:|---:|---:|---:|---|
| 1 | `POST /ask` | 59.64 | 190 | 230 | 1700 | 86 / 7,145 (1.20%) |
| 1 | `Aggregated` | 65.51 | 190 | 220 | 1700 | 86 / 7,848 (1.10%) |
| 3 | `POST /ask` | 59.65 | 190 | 230 | 1700 | 59 / 7,138 (0.83%) |
| 3 | `Aggregated` | 65.63 | 190 | 220 | 1700 | 59 / 7,853 (0.75%) |

**Giải thích kết quả:** Scale từ **1 instance lên 3 instance** giúp phân tải đều và giảm nhẹ áp lực trên từng container, nhưng **p50 (`190 ms`), p95 (`230 ms`), p99 (`1700 ms`) và RPS (`59.64 → 59.65`) gần như không đổi**. Nguyên nhân là vì ứng dụng FastAPI dùng `async/await` (I/O-bound) nên 1 instance chưa hề bão hoà CPU với 100 Locust users (có `wait_time`), còn **nút thắt thực sự nằm ở độ trễ của LLM upstream** (`MOCK_LATENCY_MS` + 3% tail latency `MOCK_SLOW_MS=1500ms`). Muốn giảm p95/p99 trong trường hợp này phải tối ưu ở tầng LLM (streaming, semantic caching, chọn model nhanh hơn hoặc timeout/hedged request), không chỉ tăng số replica của web server.

---

## 6. Kết luận

- **3 điều quan trọng học được về benchmark & observability:**
  1. **Không bao giờ đặt SLO theo trung bình (average)**: Tail latency (p95/p99) mới phản ánh trải nghiệm thực của người dùng; chỉ 3–10% request chậm đã làm p95/p99 tăng gấp 3–4 lần trong khi `avg` trông vẫn ổn.
  2. **Hiệu năng (load test) và Chất lượng (eval) bổ trợ lẫn nhau**: Một bản deploy có thể xanh toàn bộ dashboard hạ tầng nhưng vẫn trả lời sai hàng loạt (như thí nghiệm `AGENT_VERSION=v1`), nên cần chạy eval với golden dataset và quality gate exit code trong CI.
  3. **Liên kết 3 trụ cột Metrics – Traces – Logs**: Metrics (Prometheus/Grafana) báo động *khi nào có lỗi*, Traces (OpenTelemetry/Jaeger) chỉ ra *chậm/lỗi ở span nào* (vd LLM chiếm 98.4% thời gian), và Logs JSON kèm `trace_id` cung cấp ngữ cảnh chi tiết để khắc phục nhanh.
- **Nếu đưa agent này lên production thật, nên thêm các metric / alert sau:**
  - **Tầng Load Balancer / Synthetic monitoring**: Giám sát lỗi `502/504` từ Nginx hoặc probe từ bên ngoài để phát hiện tình huống container treo (`docker pause`) mà metric nội bộ agent không ghi nhận được.
  - **Chất lượng & RAG metrics**: Alert khi `retrieval_hit_ratio` giảm đột ngột, tỷ lệ fallback/empty-answer tăng, hoặc điểm online LLM-as-a-Judge tụt dưới ngưỡng.
  - **Redis & Rate Limit / Budget metrics**: Theo dõi số lượng `429 Too Many Requests`, `402 Payment Required`, và latency/hit-rate của Redis để chủ động điều chỉnh quota trước khi ảnh hưởng người dùng thật.
