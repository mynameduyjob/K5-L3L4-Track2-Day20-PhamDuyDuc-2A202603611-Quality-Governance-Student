# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên dữ liệu tích hợp (`results/quality.json` khóa `integration`, `results/integration.json`), sáu chiều đo ghi nhận: Q01 accuracy 32/4.054 (`HOLD`), Q02 consistency 8/2.000 (`HOLD`), Q03 completeness 9/4.252 (`QUARANTINE`), Q04 validity 27/4.252 (`QUARANTINE`), Q05 uniqueness 162/4.090 (`WARN`), và Q06 timeliness 60/4.252 (`PASS` vì đạt 98,59% ≥ 95%, kèm `late_receipt_notice = WARN`), khiến `intake_action` là `HOLD` trước khi phục hồi để công bố 1.630 hàng (`358.429.000 VND`) trên 42 nhóm. Hai rule dùng `WARN` thay cho `HOLD` là Q05 (trùng khóa do cơ chế nhận at-least-once, vốn được Silver khử trùng an toàn theo `(order_id, source_seq)`) và Q06 (độ trễ nhận > 300s chỉ ảnh hưởng độ tươi); nếu đổi sang `HOLD`, mọi đợt phát lại Kafka (150 replay trong lô) hoặc nghẽn mạng ngắn sẽ dừng toàn bộ luồng công bố Gold không cần thiết. Gold phải đối soát theo nhóm `(cutoff_utc, order_date_utc, region, currency)` thay vì tổng lô vì sai số dương và âm giữa các vùng, ngày hoặc tiền tệ có thể tự triệt tiêu khi cộng gộp. Trong `results/gate.json` (`hold.order_diffs`), ứng viên ngây thơ cộng lặp đơn `O-1042` thành `480.000 VND` so với `240.000 VND` ở Silver (lệch nhóm NORTH `700.000` vs `460.000 VND`, 3 vs 2 hàng), nên cổng trả `HOLD / GROUP_MISMATCH` và giữ nguyên con trỏ tại `gold-prev`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Trong `results/quarantine.jsonl`, bản ghi bị Q01 bắt với `ingest_id = orders:0:816` (`code = ACCURACY_MISMATCH`, `raw_ref = order_events.jsonl#L817`, `run_id = ecdb7c50-584e-5ea2-90b8-f0f0f1323726`) thuộc đơn `O-00141` tại `source_seq = 2`. Đọc `data/integration/order_events.jsonl#L817`, sự kiện này có `amount_vnd = 261500` (số nguyên không âm) và `status = "paid"`, nên hoàn toàn hợp lệ theo các điều kiện cục bộ của Q04 (validity). Tuy nhiên khi đối chiếu theo khóa `(O-00141, 2)` trong `data/integration/payments_ledger.csv`, sổ cái thanh toán ghi `amount_vnd = 261000` (chênh 500 VND), cho thấy validity chỉ xác nhận kiểu và miền giá trị của từng hàng chứ không thể phát hiện sai lệch so với sự thật nghiệp vụ. Trong hệ thống thật, cần đối chiếu với nguồn sự thật độc lập ngoài luồng CDC như sổ cái kế toán/cổng thanh toán cho doanh thu (Q01) và ảnh chụp trạng thái từ hệ thống nguồn tại cùng mốc cutoff cho trạng thái đơn (Q02).

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Trong `results/ci/results.xml` và `results/ci/summary.json`, ca `minor_rename` bị `BLOCK` với reason `BREAKING_REQUIRES_MAJOR` (`fixture_check = SKIPPED`) vì đổi `status` sang `order_status` tạo hai thay đổi phá tương thích (`REMOVE status`, `ADD required order_status`) nhưng chỉ tăng minor lên `1.5.0`; ca `major_unapproved` bị `BLOCK` với `MISSING_CONSUMER_APPROVAL` do thiếu phê duyệt gắn đúng SHA-256 candidate; ca `major_approved` đạt `PASS / MIGRATION_VERIFIED` (`fixture_check = PASS`) nhờ tăng major lên `2.0.0`, đủ phê duyệt tin cậy và vượt qua kiểm tra fixture với migration. Để triển khai đổi tên an toàn, cần phát hành version `2.0.0`, giữ song song cả `status` và `order_status` (expand–contract qua alias) tối thiểu 14–30 ngày và nhận đủ phê duyệt gắn SHA-256 trên nhánh `base` từ ba consumer bắt buộc trong `contracts/ownership.yaml`: `revenue_dashboard`, `cancel_training_set` và `orders_agent`. Dòng RACI trích từ `contracts/ownership.yaml` gồm đúng một A: `orders_owner (A)`, `orders_steward (R)`, `platform_custodian (R)`, `privacy_officer (C)`, cùng các consumer `revenue_dashboard (C)`, `cancel_training_set (C)`, `orders_agent (C)`. Cơ chế kiểm phê duyệt đọc registry từ `base` trong `.github/workflows/contracts.yml` giúp ngăn PR tự sửa danh sách duyệt để vượt cổng CI.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong `results/lineage/deck/events.jsonl`, run ID thật của `normalize_orders` là `7924f02e-8cad-5692-bb04-7b3993fccb16` (trùng `_ol_run_id` trên bảng Silver ở `results/gate.json` và mang facet `version = delta:14` từ manifest Day 19); ở ca `full` là `c840ad71-0d4f-544e-8637-065fbd10fef4`. Đường lineage cấp cột tới view là `source.orders/status → bronze.order_events/after.status → silver.orders/status → serving.orders_agent/order_status` (`results/lineage/deck/impact.json`, `results/lineage/full/impact.json`). Với độ phủ `2/3` ở ca `deck`, hệ thống chỉ quan sát được hai cạnh từ Bronze trở đi nên chỉ khẳng định được `CONFIRMED_IMPACT` từ `bronze.order_events/after.status`, còn từ `source.orders/status` phải kết luận `POSSIBLE_IMPACT` vì thiếu tín hiệu xác nhận khâu nạp. Để nâng độ phủ lên `3/3` và xác nhận `CONFIRMED_IMPACT` xuyên suốt tới view (như `results/lineage/full/impact.json`), cần bổ sung cặp sự kiện OpenLineage `START`/`COMPLETE` của job ingest phát cạnh `source.orders/status → bronze.order_events/after.status` thuộc cùng lô chạy.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

Theo `results/audit.jsonl` và `results/access.json`, `req-01` (`agent_north`, `read`, `orders_agent`, vùng `NORTH`) được `ALLOW / ALLOW_REGION`, thực thi đúng 1 truy vấn SQL ràng buộc vùng từ registry tin cậy và trả 1 hàng (`O-1042`, `masked_email: n***@orders.invalid`, `delivery_note` đã thay `[PHONE]`), trong khi `req-03` (`agent_north` yêu cầu vùng `SOUTH`) bị `DENY / REGION_DENIED` và `req-05` (đọc trực tiếp `silver.orders`) bị `DENY / RESOURCE_DENIED`, đều trả 0 hàng với 0 lượt gọi SQL. Trên bộ kiểm công khai `results/pii.json`, detector đạt `precision = 1.0`, `recall = 1.0` (`tp = 78`, `fp = 0`, `fn = 0`, `errors = []`) nên không có lỗi trên tập công khai, nhưng trong thực tế vẫn có thể bỏ sót dữ liệu phi mẫu như `full_name` hoặc biến thể số định danh. Khi detector bỏ sót, nhãn `classification` trong `contracts/customers.odcs.yaml` (`restricted` mặc định cho cột chưa gắn nhãn) cùng projection cố định của view `serving.orders_agent` đóng vai trò lớp phòng vệ theo lược đồ để chặn rò rỉ cột nhạy cảm. Theo Luật 91/2025/QH15 (Điều 2 khoản 1 & 11, Điều 3 khoản 2–4, Điều 14) và Nghị định 356/2025/NĐ-CP (Điều 3 khoản 1, 7, 11; Điều 9 khoản 2; Điều 29 khoản 1) tại `docs/LEGAL_NOTES.md`, cần bảo vệ `full_name`, `email`, `phone`, `national_id` và `customer_id` (liên kết được cá nhân); view đã loại cột định danh thô, che email, lọc vùng và thay PII trong `delivery_note`, song mã đơn và email che vẫn có nguy cơ tái liên kết nếu ghép dữ liệu ngoài. Dữ liệu `quarantine` chứa envelope thô chỉ nên lưu tối đa 30 ngày phục vụ đối soát và phát lại (xóa sớm hơn khi hết mục đích; riêng hồ sơ vi phạm lưu tối thiểu 5 năm từ ngày khắc phục theo Điều 29 Nghị định 356/2025/NĐ-CP và ngoại lệ `legal_hold` cần ghi nhận lý do cùng người phê duyệt).
