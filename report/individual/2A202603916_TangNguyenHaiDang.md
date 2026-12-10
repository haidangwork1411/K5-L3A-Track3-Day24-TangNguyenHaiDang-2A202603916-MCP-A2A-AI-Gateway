# Báo cáo Day 24 · Track 3 · Tăng Nguyễn Hải Đăng · 2A202603916

Fork: https://github.com/haidangwork1411/K5-L3A-Track3-Day24-TangNguyenHaiDang-2A202603916-MCP-A2A-AI-Gateway

## 0. Dự đoán (viết và commit TRƯỚC khi chạy thí nghiệm)

Commit dự đoán: 968725f86ea0e54ba444d50670d446ae280aae6a

| Điều kiện | Dự đoán `retries` | Dự đoán `fallback_cases` | Vì sao |
|---|---|---|---|
| `fault=0` | 0 | 0 | Không tiêm lỗi 503; nếu môi trường ổn định thì không cần retry và không fallback. |
| `fault=0.05` | khoảng 10–35 | khoảng 0–1 | Lỗi 503 thường được xử lý trong tối đa 3 lần thử; ba lần lỗi liên tiếp hiếm. |
| `fault=0.2` | khoảng 65–120 | khoảng 1–6 | Lỗi 503 xuất hiện thường hơn; một số lời gọi có thể lỗi cả 3 lần và khiến case fallback. |

Đây là **dự đoán, không phải số đo thí nghiệm**. Baseline là lượt `dev` cuối với 100 case,
379 `requests`, 379 `server_calls`, 0 `cache_hits`, 0 `retries`, 0 `failures` và 0
`fallback_cases`; lượt này không phải lần chạy `fault=...` chính thức.

Giả sử khoảng 379 lời gọi logic như baseline, lỗi 503 độc lập với xác suất `p` trên mỗi lần gọi,
không có lỗi khác và không có cache hit: số retry kỳ vọng xấp xỉ `379 × (p + p²)`,
lần lượt khoảng 0, 20 và 91; `server_calls` tương ứng khoảng 379, 399 và 470.
Xác suất một lời gọi thất bại cả 3 lần là `p³`, cho khoảng 0, 0,05 và 3 lỗi cạn retry.
Vì CLI dừng các tool còn lại của case khi fallback, số `requests` thực tế có thể dưới 379;
`failures` và `fallback_cases` dự kiến thường gần nhau trong workflow hiện tại. Đây chỉ là
ước lượng, không phải khoảng bảo đảm: số lời gọi phụ thuộc nhánh xử lý, lỗi ngẫu nhiên có thể
lệch kỳ vọng, và mô hình độc lập bỏ qua lỗi mạng hay trạng thái thực tế khác.

Gateway chỉ retry lỗi tạm thời, tối đa 3 lần thử tổng cộng, timeout 60 giây mỗi lần; chờ
backoff khoảng 0,5 rồi 1 giây trước jitter ±25%. Cache theo case/tool/arguments và gộp lời gọi
đồng thời có thể giảm lời gọi server, nhưng baseline này không có cache hit. Nếu cạn retry,
CLI ghi fallback `insufficient_evidence` cho case và tiếp tục xử lý các case còn lại.

Sau khi chạy: dự đoán nào sai, sai vì cơ chế gì?

Cả ba dự đoán đều nằm trong khoảng đã nêu: `fault=0` có 0 retry và 0 fallback;
`fault=0.05` có 23 retry và 0 fallback; `fault=0.2` có 98 retry và 2 fallback.
Không có dự đoán nào lệch khỏi khoảng, nhưng một lượt đo cho mỗi điều kiện không đủ chứng minh
xu hướng luôn lặp lại. Lỗi 503 được tiêm ngẫu nhiên; retry có giới hạn che được phần lớn lỗi,
nhưng hai case ở `fault=0.2` gặp lỗi liên tiếp và cạn số lần thử.

## 1. Thí nghiệm độ bền

Số liệu được Codex chạy và lấy trực tiếp từ `results/runs.csv`:

| `note` | `workflow_sha` | `cases` | `requests` | `server_calls` | `cache_hits` | `retries` | `failures` | `fallback_cases` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `fault=0` | `2859824f88db` | 100 | 379 | 379 | 0 | 0 | 0 | 0 |
| `fault=0.05` | `2859824f88db` | 100 | 379 | 402 | 0 | 23 | 0 | 0 |
| `fault=0.2` | `2859824f88db` | 100 | 379 | 477 | 0 | 98 | 2 | 2 |

- Ở `fault=0.05`, có 23 retry và 0 fallback; ở `fault=0.2`, có 98 retry và 2 fallback.
  Trong ba lượt này, retry che được mọi lỗi đến điều kiện 0.05; ở 0.2 hai case vẫn cạn retry.
- `server_calls - requests` là 0 tại `fault=0`, 23 tại `fault=0.05` và 98 tại `fault=0.2`.
  Mỗi lần thử lại tăng `server_calls`; ba lượt có 0 `cache_hits`, nên các chênh lệch này
  đúng bằng số retry. `requests` là lời gọi logic, không phải số lần thử trên server.
- Ở `fault=0.2`, `L3A_MOCK_023` và `L3A_MOCK_038` cạn 3 lần thử `get_policy` và rơi
  về `insufficient_evidence`, `needs_investigation`, hoàn 0 BRL. Hai kết luận này cần kiểm tra lại.
- Trong lượt `fault=0.2`, `requests` vẫn là 379 vì hai lỗi cạn retry xảy ra tại bước policy cuối;
  nếu lỗi xảy ra sớm hơn, CLI có thể bỏ qua các tool còn lại của case và làm `requests` giảm.
  Tăng retry cải thiện khả năng vượt lỗi tạm thời nhưng làm tăng server calls và thời gian chờ
  do backoff; chưa đo riêng tổng độ trễ từng lượt nên không định lượng thời gian này.

## 2. Naive so với resilient (`day24 simulate`)

Codex đã chạy `day24 simulate`; bảng dưới là kết quả mô phỏng, không phải evidence của 100 case:

| Kịch bản | Naive | Calls naive | Resilient | Calls resilient | Retry | Dedup | LLM / chi tiết |
|---|---|---:|---|---:|---:|---:|---|
| `happy_path` | OK | 4 | OK | 4 | 0 | 0 | — |
| `transient_timeout` | CRASH | 2 | OK | 3 | 1 | 0 | Timeout được thử lại |
| `server_503_twice` | CRASH | 1 | OK | 4 | 2 | 0 | Hai lần 503 được thử lại |
| `hung_call` | OK | 2 | OK | 3 | 1 | 0 | Timeout cắt lời gọi treo |
| `full_outage` | CRASH | 2 | FALLBACK | 4 | 2 | 0 | `transient → insufficient_evidence` |
| `not_found` | CRASH | 1 | FALLBACK | 1 | 0 | 0 | `not_found → insufficient_evidence` |
| `bad_response` | CRASH | 2 | FALLBACK | 2 | 0 | 0 | `invalid_response → insufficient_evidence` |
| `duplicate_calls` | OK | 5 | OK | 2 | 0 | 3 | Idempotency giảm gọi trùng |
| `llm_primary_down` | CRASH | 1 | OK | 1 | 0 | 0 | `secondary` |
| `llm_bad_json` | CRASH | 1 | OK | 1 | 0 | 0 | `secondary` |
| `llm_all_down` | CRASH | 1 | FALLBACK | 1 | 0 | 0 | `rule_fallback` |

Trong `duplicate_calls`, cache theo idempotency key và chia sẻ lời gọi đang chạy giúp giảm từ
5 xuống 2 server calls, dedup 3. Trong `transient_timeout`, timeout là lỗi tạm thời: retry một
lần giúp resilient hoàn tất thay vì crash. Với outage kéo dài, not-found hoặc response sai,
resilience không thể tạo dữ liệu thật; fallback báo thiếu evidence. Simulation LLM dùng provider
giả lập, không gọi LLM API.

## 3. Phân tích 3 case

Các kết luận dưới đây là output của solver ở lượt `final`, không phải kết quả được oracle
hay scorer xác nhận. Dữ liệu gọi lại qua MCP có `result_hash` khớp audit của ref final;
ref được dẫn bên dưới là ref trong output và trace final.

### 3.1 Case `insufficient_evidence`: L3A_MOCK_007

Khách nói đã trả tiền đơn `17730abfa8d9d28e57620c6e99043790` nhưng không nhận được tin.
Coordinator giao order-agent gọi `get_order`; ref
`ev_MOCK_Tx0U4CE9xHjrWeC_pI3bw_cYft61OOkc` trả `found=false`. Agent ghi
`tool_result_consumed` và handoff; không có căn cứ để kết luận đơn bị hủy hay tiền đã bị thu.
Solver trả `insufficient_evidence`, `needs_investigation`, confidence 0,2, hoàn 0 BRL và
`ESCALATE_TO_MANUAL_REVIEW`. Verifier ghi `verification_completed`.

Điểm khó là phân biệt bằng chứng đơn không tìm thấy với lỗi truy cập gateway và với một lời
khiếu nại đã bị bác bỏ: `found=false` chỉ cho biết nguồn không có đơn trong scope, không chứng minh
khách chưa thanh toán ở mọi nguồn khác.

### 3.2 Case có `data_conflicts`: L3A_MOCK_021

Khách nói đơn `be8e82214fcaada34c6b645f54e20737` giao trễ 22 ngày và yêu cầu bồi thường.
Coordinator giao order-agent và shipment-agent; các ref final:

- `get_order`: `ev_MOCK_0XDjLdhLXKUuOdCX2EOJ0BSJzTs9ho6Z`, ngày giao theo order là
  08/01/2018; ngày hẹn là 18/12/2017.
- `get_order_items`: `ev_MOCK_zUKVLYKFReXz3FwMHev1xgCl-q6YC1-H`, phí ship 14,10 BRL,
  hạn bàn giao 04/12/2017 03:31:44.
- `get_shipment`: `ev_MOCK_TgA6qr1p8kljMMi0WA33Er2ie1lfGgiw`, ngày giao 09/01/2018
  19:35:24; bàn giao hãng vận chuyển 29/11/2017 18:59:01.
- Policy `late_delivery`: `ev_MOCK_MoYLBBQauKUQRJcilhokCv8lJViuKI-P`; policy
  `data_sources`: `ev_MOCK_Xx18vVUj22jrEQE-qfNCHoHUqvSD_s_t`.

Hai nguồn khác ngày giao; policy chọn shipment. Shipment giao sau ngày hẹn, còn bàn giao hãng
trước hạn item, nên solver kết luận `late_delivery_logistics`, trách nhiệm `carrier_loggi`,
confidence 0,9, đề xuất hoàn 14,10 BRL phí ship và `ISSUE_REFUND`. Trace ghi mỗi lần dùng ref,
handoff và `verification_completed`. Điểm khó là so ngày lịch cho giao trễ nhưng so cả ngày giờ
cho bàn giao; kiểm một nguồn duy nhất có thể bỏ sót conflict.

### 3.3 Case chưa chắc: L3A_MOCK_013

Khách nói thấy cùng khoản tiền hai lần ở đơn `c1ca2478a5335407d83a9fa4ff2363c5`.
Coordinator giao order-agent lấy order ref `ev_MOCK_rYDjNHp1TrfEGKOtqbHpxEgulog8O2L6` và
item ref `ev_MOCK_waWCiRBe-U9VbTUenvNptKbtW3gUyTim`; giá hàng 108 BRL, ship 18,33 BRL.
Payment-agent gọi `get_payments` ref `ev_MOCK_wxVKWfoNXZ5HCgv5HLsBcSwmpEKDWWr7`: có hai
capture 126,33 BRL cùng authorization `auth_81636a1a88ab`. Policy-agent gọi payments ref
`ev_MOCK_ocuzqEt7EsG0NZxkjiUAXdOUuWs7qG6E`; policy mô tả duplicate theo cùng authorization
và số tiền. Solver trả `duplicate_charge`, trách nhiệm payment provider, confidence 0,9,
đề xuất hoàn 126,33 BRL và `ISSUE_REFUND`; trace ghi consumed/handoff và verifier.

Kết luận phù hợp policy quan sát được, nhưng chưa chắc điểm scorer và mức confidence 0,9:
confidence là heuristic, chưa được hiệu chỉnh; oracle và tiêu chí riêng tư không có trong repo.
Cần đối chiếu scorer nếu được cung cấp và kiểm tra cách chọn entity của refund line; không coi
mức confidence này là xác suất đã được kiểm chứng.

## 4. Giới hạn

Bài là **mô phỏng**; không suy trực tiếp các kết quả này sang vận hành thực tế.

| Phần mô phỏng | Giới hạn, hệ quả và cách kiểm chứng thêm |
|---|---|
| Dữ liệu theo cấu trúc Olist, có tình huống được tiêm thêm | Olist lịch sử và refund/lỗi được bổ sung không đại diện mọi đơn hiện tại; độ đúng trên bộ lab không bảo đảm đúng trên dữ liệu vận hành. Cần đánh giá trên tập dữ liệu thực được phép sử dụng. |
| Lời khiếu nại sinh từ mẫu câu | Câu tiếng Anh theo mẫu ít đa dạng hơn lời khách thực; phân loại từ khóa có thể bỏ sót câu mới. Cần thử tập khiếu nại đa dạng, đã ẩn danh và được gán nhãn. |
| Gateway chạy local, lỗi tiêm ngẫu nhiên theo `--fault-rate` | Lỗi 503 giả lập và máy local không bao phủ mất mạng kéo dài, tải đồng thời hoặc độ trễ production; chưa có số đo latency. Cần đo trên môi trường kiểm thử có workload và lỗi đại diện. |
| Chấm bằng scorer so với đáp án có sẵn | Điểm đối chiếu oracle không thay thế đánh giá của nhân viên chăm sóc khách hàng và oracle riêng không được xem; cần đối chiếu mẫu kết quả với chuyên gia và tiêu chí thực tế. |

## 5. Ghi nhận hỗ trợ


- **Codex:** triển khai solver rule-based; chạy
  kiểm thử, chạy fault experiments và simulation; phân tích số liệu,
  soạn kiến trúc.

- **Tài liệu:** README, GUIDE, RULES, RUBRIC, CHECKPOINTS, SUBMISSION, resilience, schema và
  template báo cáo của lab. Người được trao đổi: giảng viên về quy định sử dụng AI.

## 6. Bonus (nếu làm)

Không thực hiện bonus MCP Apps hoặc AG-UI.
