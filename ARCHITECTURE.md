# Architecture Record · Day 24 · Track 3

## 1. System overview

`day24 run` nạp 100 input → coordinator trong `solve_case` gọi các vai specialist →
`ResilientGateway` → MCP Evidence Gateway local → evidence → verifier nội bộ → output và trace.
CLI validate schema, ghi `outputs/`, `traces/trace.jsonl` và số đo vào `results/runs.csv`.
Sau final run, `day24 package` tạo ZIP có manifest, output, trace và audit của ref được trích.

Các agent là vai và sự kiện trong cùng workflow Python, không phải các tiến trình riêng hay một
triển khai giao thức A2A qua mạng. LLM gateway do starter cung cấp có failover; solver hiện tại
dùng luật xác định, không gọi LLM. Các kịch bản LLM trong simulation dùng provider giả lập.

## 2. Agent ownership

| Actor | Input | Quyền tool / trách nhiệm | Handoff |
|---|---|---|---|
| Coordinator | Case và kết quả specialist | Chọn một order ID, phân loại hướng điều tra, ghép output; không tự gọi tool | Giao việc qua `task_assigned` |
| Order/item | Case ID, order ID | `get_order`, `get_order_items`; xác định đơn và item | Evidence về coordinator |
| Payment | Case ID, order ID | `get_payments`; kiểm capture, authorization và tổng tiền | Evidence về coordinator |
| Shipment | Case ID, order ID | `get_shipment`; kiểm ngày giao và thời điểm bàn giao | Evidence về coordinator |
| Refund | Case ID, order ID | `get_refunds`; kiểm trạng thái hoàn | Evidence về coordinator |
| Policy | Case ID, topic | `get_policy`: refund, payments, late_delivery, refund_sla, data_sources theo nhánh | Evidence về coordinator |
| Verifier | Output dự thảo, evidence đã nhận | Không gọi tool; kiểm bất biến được mô tả ở mục 6 | `verification_completed` |

Đây là phân quyền theo cấu trúc các lời gọi `ask()` trong code; không có cơ chế sandbox độc lập
cho từng vai. Specialist và coordinator dùng chung tiến trình, evidence được trả trực tiếp.

## 3. Giao tiếp giữa các agent

Với mỗi tool, coordinator ghi `task_assigned` với `target` và `decision_code`; specialist gọi
tool kèm `case_id`, ghi `tool_result_consumed` với ref, rồi ghi `handoff` về coordinator.
Envelope trên trace gồm `case_id`, `actor`, `target`, `decision_code`, `tool_name` và refs khi
phù hợp. Các vai là chuỗi actor, không có message broker hoặc mạng A2A. Luồng không lặp giữa
agent: các nhánh `solve_case` gọi tuần tự và kết thúc. Timeout thuộc gateway, không có timeout
riêng cho handoff. CLI ghi `case_received` và `case_finalized`.

## 4. Evidence lifecycle

MCP client validate response theo schema evidence; server xác thực Bearer key, giới hạn entity
trong scope của case, phát ref và ghi audit. `ask()` ghi ref đã nhận vào `seen`, trace và output;
không tạo ref, không dùng chéo case. Server trả `found=false` như evidence khi entity vắng mặt.
Packaging chọn audit của refs được trích; verify đối chiếu key. Scorer còn kiểm provenance theo
case/run/scope; local verify không thay thế kiểm tra đó. Trace không chứa prompt hoặc suy luận riêng.

## 5. Failure policy

- Gateway phân loại timeout/mạng/5xx/429 là transient; thử tối đa 3 lần tổng cộng, timeout
  60 giây/lần, backoff 0,5 rồi 1 giây với jitter ±25%. Cache theo case/tool/arguments, gộp lời
  gọi đang chạy; xóa cache case sau khi xử lý. Retry không bảo đảm server chỉ nhận một lần khi
  timeout; cache chủ yếu tránh lời gọi lặp sau khi nhận kết quả.
- `not_found` dạng lỗi và `invalid_request` không retry, được cache âm; response sai contract
  không retry. Entity vắng mặt trả thành công với `found=false` là trường hợp khác.
- Solver dùng `call()`; khi `GatewayError` thoát ra, CLI ghi fallback `insufficient_evidence`,
  `needs_investigation`, confidence 0,2 và hoàn 0, cùng `verification_completed`. Lỗi lập trình
  không được gateway tự chuyển thành fallback.
- Khi ngày giao giữa order và shipment khác nhau, solver gọi policy `data_sources`, chọn shipment
  theo luật đã mã hóa, ghi `data_conflicts`. Solver không tự diễn giải policy mới nếu policy đổi.
- Nếu kiểm tra trong `finish()` thất bại, solver hạ xuống fallback với ref đã nhận. Không có lớp
  validate riêng cho nội dung từng specialist; lỗi ngoài các kiểm tra hiện có có thể lọt qua.

## 6. Verification invariants

`finish()` kiểm tổng refund lines bằng số hoàn, ref thuộc tập evidence đã nhận, entity ID xuất
hiện trong data đã nhận, confidence nằm trong [0,1], `no_action` không hoàn tiền,
`action_required` có action và `insufficient_evidence` hoàn 0 với confidence không quá 0,3.
CLI kiểm output schema và case ID; MCP client kiểm evidence schema. Đây không phải kiểm chứng
ngữ nghĩa đầy đủ: verifier chưa chứng minh độc lập từng claim, policy, trách nhiệm hoặc tính đúng
của confidence. Scope/ref ownership được dựa thêm vào server, audit và kiểm tra đóng gói.

## 7. Reproducibility

Python 3.12.3, môi trường `.venv`, cài `pip install -e ".[dev]"`; `pyproject.toml` quy định
khoảng phiên bản, không có lockfile. Phiên bản cài chính: mcp 2.3.0, httpx2 2.18.1,
jsonschema 4.26.0, pytest 8.4.2, ruff 0.17.6. Solver rules-only, không dùng model.
CLI xử lý tuần tự từng case; không cấu hình seed cho fault injection hoặc jitter, nên số đo
có thể thay đổi. Ba lượt fault dùng cùng `workflow_sha=2859824f88db`. Final run dùng server
mặc định không fault và `day24 run --note "final"`. Chạy local trên CPU, không ghi key vào tài liệu.
