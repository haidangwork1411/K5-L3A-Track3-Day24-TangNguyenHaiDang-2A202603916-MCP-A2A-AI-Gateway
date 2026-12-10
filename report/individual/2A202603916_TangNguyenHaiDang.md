# Báo cáo Day 24 · Track 3 · Tăng Nguyễn Hải Đăng · 2A202603916

Fork: https://github.com/haidangwork1411/K5-L3A-Track3-Day24-TangNguyenHaiDang-2A202603916-MCP-A2A-AI-Gateway

## 0. Dự đoán (viết và commit TRƯỚC khi chạy thí nghiệm)

Commit dự đoán: <điền mã commit>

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

<điền đối chiếu>

## 1. Thí nghiệm độ bền

Số lấy từ `results/runs.csv` (cột `note`, `requests`, `server_calls`, `retries`, `failures`,
`fallback_cases`).

| `note` | `workflow_sha` | `requests` | `server_calls` | `retries` | `failures` | `fallback_cases` |
|---|---|---|---|---|---|---|
| `fault=0` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |
| `fault=0.05` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |
| `fault=0.2` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |

Giải thích bằng số (nêu metric và điều kiện cho mọi so sánh):

- Retry che được lỗi tới mức `fault` nào? <điền>
- Vì sao `server_calls` lớn hơn `requests` khi có lỗi, và lớn hơn bao nhiêu? <điền>
- Case nào bị fallback ở `fault=0.2`, và điều đó ảnh hưởng gì tới kết luận của case? <điền>

## 2. Naive so với resilient (`day24 simulate`)

<điền bảng kết quả `day24 simulate`>

Một kịch bản naive crash hoặc gọi trùng, và cơ chế nào trong `resilience.py` sửa nó: <điền>

## 3. Phân tích 3 case

Mỗi case: lời khách nói gì, agent nào gọi tool nào, `evidence_ref` nào, kết luận và confidence.

### 3.1 Một case `insufficient_evidence`

<điền case_id và phân tích>

### 3.2 Một case có `data_conflicts`

<điền case_id và phân tích>

### 3.3 Một case bạn làm sai hoặc không chắc

<điền case_id, vì sao sai hoặc không chắc, sẽ sửa thế nào>

## 4. Giới hạn

Bài là **mô phỏng**. Với mỗi phần, nêu một hệ quả cụ thể cho kết luận của bạn:

| Phần mô phỏng | Hệ quả cho kết luận |
|---|---|
| Dữ liệu theo cấu trúc Olist, có tình huống được tiêm thêm | <điền> |
| Lời khiếu nại sinh từ mẫu câu | <điền> |
| Gateway chạy local, lỗi tiêm ngẫu nhiên theo `--fault-rate` | <điền> |
| Chấm bằng scorer so với đáp án có sẵn | <điền> |

## 5. Ghi nhận hỗ trợ

AI đã dùng (công cụ, cho phần nào), tài liệu đã đọc, người đã trao đổi:

<điền>

## 6. Bonus (nếu làm)

<điền: bài nào, thư mục `advanced/...`, cách chạy, ảnh chụp hoặc GIF, test>
