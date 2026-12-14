# Bài làm Ngày 27 · FinOps

Họ tên: Đặng Quang Duy
Mã sinh viên: 2A202603984

> Trả lời ngắn gọn, dẫn số liệu bạn chạy được. Câu hỏi đầy đủ nằm trong README của từng bài.
> Kết quả chạy: `ex01_cost_ledger.txt`, `showback.md`, `pareto.csv`, `ex07_gate_results.txt`. `pytest -q`: 55 passed.

## Bài 1 · Unit economics

1. Per call: A (Sonnet) $0.0100, B (Haiku) $0.0005, nên **B rẻ hơn 20 lần**. Per resolved ticket: A $0.1652, B $0.6486, nên **B đắt hơn khoảng 3.9 lần**. Term lớn nhất của B là **human escalation**: 30 ticket × $1.50 = $45.00 trên tổng $45.40 (≈ 99%). Phần model + tool chỉ là $0.40.
2. Gọi x là cost escalation/ticket. A: (3.2 + 8x)/92, B: (0.4 + 30x)/70. Cho hai vế bằng nhau: 224 + 560x = 36.8 + 2760x, suy ra **x ≈ $0.085/ticket**. Escalation đắt hơn mức này thì A (Sonnet) rẻ hơn per resolved ticket. Rẻ hơn thì B thắng.
3. "Requests served" và "per token" chỉ đo **đầu vào**, không đo **kết quả**. Model rẻ per token nhưng giải quyết ít hơn sẽ cần nhiều call/retry hơn (B 4 call so với A 3 call) và đẩy việc sang người. Chi phí bị chuyển sang dòng ngân sách khác (nhân sự CSKH) nên dashboard token trông "tiết kiệm" trong khi tổng chi phí tăng. Đơn vị đúng là cost per **outcome** (resolved ticket).

## Bài 2 · Visibility & attribution

1. Report trả lời **acme tốn nhất: $0.1320 (40.8%)**, tiếp theo là lawfirm $0.1160 (35.8%) và startup_x $0.0487 (15.1%). Nhóm `(untagged)` là $0.0270 (8.3%, chính là req-012: không có tag tenant và không có team_id). Con số này **lớn hơn khoảng cách giữa acme và lawfirm ($0.016)**. Nếu req-012 thuộc lawfirm thì lawfirm ($0.143) mới là tenant tốn nhất, nên câu trả lời chưa chắc chắn cho tới khi xử lý phần untagged. Theo tag bắt buộc (`user_id`, `feature`, `model`), có 5.8% spend prod bị thiếu (req-007 thiếu user, req-008 thiếu feature).
2. Luật ở gateway, theo hai bước:
   - **Tự điền tag từ ngữ cảnh đáng tin** thay vì bắt client gửi: `tenant`/`team_id` lấy từ virtual API key (mỗi key gắn một tenant), `user_id` lấy từ auth token, `feature` lấy từ key/route riêng cho từng feature. Nhờ đó request hợp lệ không bị chặn vì client quên tag.
   - Sau khi tự điền mà vẫn thiếu `user_id`/`feature`/`model` thì **chặn (HTTP 400) ở env:prod**. Ở dev/staging chỉ cảnh báo. Cần chạy chế độ log-only (shadow) 1–2 tuần, xem danh sách request sẽ bị chặn rồi mới bật enforce, để không chặn nhầm job nội bộ hay health check (cho phép một allowlist có `feature:system`).
3. **Bắt đầu bằng showback.** Tag còn thiếu (8.3% spend không xác định tenant) và phương pháp phân bổ chưa được các tenant đồng ý, nên tính tiền thật lúc này sẽ gây tranh cãi. Rủi ro của showback: **không có hệ quả tài chính nên hành vi khó thay đổi**, vì team/tenant xem report nhưng không tối ưu. Cách giảm rủi ro: đặt mốc chuyển sang chargeback (ví dụ khi untagged < 2% trong 2 tháng liên tục) và gắn budget alert theo tenant.

## Bài 3 · Routing & cascade theo Pareto

1. Gate 90% chọn **ngưỡng 0.6**: resolution 90.5%, escalate 17.4%, **$0.00199/resolved**, so với Sonnet-only $0.00819/resolved (resolution 98.3%), tức **tiết kiệm ≈ 75.7%**. Đổi lại, resolution giảm 7.8 điểm %.
2. Với `human_cost_usd=1.5`, ngưỡng tối ưu (qua gate) chuyển lên **1.0**: $0.0345/resolved, resolution 98.3%. Ngưỡng 0.6 khi đó tốn $0.1595/resolved. Một ticket không giải quyết được tốn $1.50, gấp khoảng 180 lần một call Sonnet (~$0.008), nên tối đa hoá resolution quan trọng hơn hẳn tiết kiệm tiền model. Thậm chí ngưỡng 1.0 vẫn **đắt hơn Sonnet-only** ($0.0341/resolved), vì thế khi human cost cao, cấu hình tốt nhất là gọi thẳng Sonnet.
3. Ở **ngưỡng 1.0**: escalate 100%, $0.00860/resolved, đắt hơn Sonnet-only $0.00819 khoảng 5%. Ticket bị escalate trả **cả** call Haiku lẫn call Sonnet. Một call Haiku tốn 1/20 call Sonnet (giá $0.10/$0.50 so với $2/$10), nên cascade chỉ rẻ hơn khi tỉ lệ escalate < khoảng 95%. Ở 0.9 (escalate 70.7%) cascade vẫn rẻ hơn ($0.00620).
4. Cần kiểm thêm trước khi đưa ngưỡng vào production:
   - **Biên an toàn thống kê:** 90.5% trên n=1000 có khoảng tin cậy 95% ≈ ±1.8 điểm, nên ngưỡng 0.6 chỉ qua gate 0.5 điểm và có thể đang fail thật. Cần tập eval lớn hơn, hoặc chọn 0.7 (93.8%) để có biên.
   - **Confidence của Haiku có calibrated trên dữ liệu thật** hay không (phân phối dễ/khó thật khác 70/30).
   - Chất lượng theo **từng segment** (tenant, loại ticket, ngôn ngữ), tránh trường hợp trung bình đạt nhưng một nhóm khách bị tệ hẳn.
   - **Latency:** ticket bị escalate chịu hai lần gọi tuần tự, cần kiểm p95 latency/TTFT so với SLO (bài 7).
   - Chạy shadow/canary trên traffic thật, theo dõi drift và chạy lại eval định kỳ.

## Bài 4 · Prompt caching

1. Hit rate hoà vốn (Sonnet): **TTL 5m: 20.8%** (= 0.25/1.20), **TTL 1h: 51.3%** (= 1/1.95). Chỉ nên trả thêm cho TTL 1h khi khoảng cách giữa các request dùng chung prefix thường **lớn hơn 5 phút nhưng nhỏ hơn 1 giờ** (traffic thưa, ban đêm, tenant nhỏ, agent có bước chờ tool/người dài), sao cho hit rate thực tế với 1h vượt 51.3% trong khi với 5m sẽ thấp. Traffic dày (100k req/ngày ≈ 1 req/giây) thì 5m đã đủ giữ cache nóng, trả 2x write là phí.
2. Prompt cache khớp theo **prefix tính từ token đầu tiên**. Đặt order ID lên đầu thì segment đầu tiên khác nhau ở mỗi đơn, nên khoá cache gần như là duy nhất cho từng đơn: chỉ hit khi cùng một order ID quay lại (2 hit / 8 miss so với 9/1 khi để prefix ổn định trước). Mỗi miss vẫn **ghi** toàn bộ 8,020 tokens prefix với hệ số 1.25x mà không bao giờ được đọc lại, nên cost còn cao hơn không cache. Đây chính là ứng viên +11% cost ở bài 7.
3. Khi cache hit 80%: request còn $0.01004, trong đó output 500 × $10/MTok = $0.0050, tức **≈ 50% cost** (input prefix chỉ còn $0.0046, suffix $0.0004). Đòn bẩy tiếp theo là **giảm output tokens**:
   - đặt `max_tokens`, yêu cầu trả lời ngắn hoặc có cấu trúc, bỏ phần lặp lại câu hỏi;
   - route câu dễ sang model rẻ hơn (cascade, bài 3);
   - dùng **Batch API (−50%)** cho tác vụ không cần realtime.
4. (tuỳ chọn) Chạy `ex04_prompt_caching/llamacpp_experiment.py`: llama.cpp b13171 (Vulkan, GTX 1650), Qwen2.5-0.5B-Instruct Q4_K_M, prompt 8,200 token chia segment giống `SEGMENT_TOKENS`, cùng 10 order ID như bài, mỗi layout dùng một server mới. Kết quả lưu ở `ex04_llamacpp_results.txt`:

   | Layout | Hit | Token lấy từ cache | TTFT median | TTFT trung bình |
   |---|---:|---:|---:|---:|
   | Prefix ổn định trước | 9/10 | 87.8% | 210 ms | 1,446 ms |
   | Order ID lên đầu | 2/10 | 19.6% | 11,843 ms | 11,623 ms |

   - Hit rate khớp đúng mô phỏng (9/1 so với 2/8). Với layout prefix ổn định trước, từ request thứ 2 server dùng lại 8,004 token và chỉ xử lý 196 token mới (order + câu hỏi).
   - Với layout order ID lên đầu, chỉ 4 token đầu (phần chung trước mã đơn) được dùng lại, server phải prefill lại 8,196 token. Hit duy nhất là khi A1 và B2 quay lại **ngay liền sau** nhau: llama.cpp chỉ giữ cache của prompt gần nhất trong slot.
   - TTFT median giảm khoảng **56 lần** (210 ms so với 11.8 s). Trên phần cứng tự host, prefix cache tiết kiệm trực tiếp latency và GPU-time, không chỉ tiền API.
   - Lưu ý: TTFT của các lần miss dao động mạnh (4.5–23 s) vì GPU laptop bị nóng và giảm xung. Lần chạy lặp lại bị lỗi `vk::Queue::submit: ErrorDeviceLost` (driver Vulkan trên GTX 1650), nên số liệu là của một lần chạy và chỉ nên dùng để xem chênh lệch bậc độ lớn.

## Bài 5 · Semantic-cache trap

1. Ở ngưỡng 0.85: **8 hit, 7 false hit, false-hit rate 88%**. Chỉ 1 hit đúng (paraphrase "giao hàng chủ nhật"). Hậu quả với khách hàng:
   - nhận trạng thái, hoàn tiền, phí ship của **đơn hàng khác**, hoặc huỷ/đổi địa chỉ nhầm đơn;
   - mã giảm giá SALE20 bị báo theo SALE50;
   - "số điện thoại … đã đặt đơn nào" trả về đơn của người khác, tức **lộ dữ liệu cá nhân (PII)**.

   Đây là lỗi sai nội dung và lỗi bảo mật, không chỉ là lỗi chất lượng.
2. Ở 0.95 false hit về 0 nhưng **hits cũng về 0**: cache vô dụng, mất cả paraphrase tốt (0.924). Phân phối hai loại **chồng lên nhau**: near-miss cao nhất 0.930 (SALE50/SALE20), cao hơn paraphrase tốt nhất 0.924, nên **không có ngưỡng nào tách được** hai nhóm. Similarity đo độ giống bề mặt, không đo "cùng đáp án". Cần thêm tín hiệu khác (entity guard) thay vì chỉ chỉnh ngưỡng.
3. Entity guard chỉ bắt các từ **có chữ số**, nên bỏ sót:
   - phủ định / có-không ("có giao chủ nhật không" so với "không giao chủ nhật à");
   - ngày giờ viết bằng chữ ("thứ hai" so với "thứ ba", "hôm nay" so với "ngày mai");
   - số lượng bằng chữ ("thiếu một món" so với "thiếu hai món");
   - tên riêng/sản phẩm/địa điểm không có số ("ship Hà Nội" so với "ship Đà Nẵng", "iPhone Pro" so với "iPhone Pro Max");
   - trạng thái/thì ("đã hoàn tiền" so với "chưa hoàn tiền");
   - chủ thể ("đơn của tôi" so với "đơn của mẹ tôi").

   Ngoài ra guard có thể chặn nhầm khi cùng một entity được viết khác dạng ("0903 123 456" so với "0903123456").
4. Chưa đo được vì không có API key. Giả thuyết: embedding thật kéo paraphrase lên cao (thường > 0.9), nhưng cũng **gần như không nhạy với chữ số**, nên các near-miss chỉ khác 1–2 chữ số sẽ có similarity ~0.95–0.99, tức vẫn cao hơn hoặc ngang paraphrase. Bẫy **không nhẹ đi mà nguy hiểm hơn**: điểm cao tạo cảm giác an toàn để nâng ngưỡng, nhưng near-miss vẫn lọt. Entity guard (hoặc chỉ cache câu hỏi không chứa entity) vẫn bắt buộc.

## Bài 6 · Log sampling

1. 50,000 log còn 8,538, tức **giảm 5.9 lần**. 1M log/ngày (4 KB): $2.10 còn $0.36/ngày. Mức giảm thấp hơn "10–100x" vì:
   - 567 trace (11.3%) thuộc diện phải giữ (WARN 5%, ERROR 2%, chậm 3%, đắt 1%), giữ trọn 10 log, tổng 5,670 log, tức **66% số log giữ lại**;
   - trace ở đây chỉ có 10 log, trong đó 60% là INFO (giữ 10%). Hệ thống thật có nhiều DEBUG hơn và tỉ lệ trace lỗi thấp hơn nên giảm mạnh hơn.

   Dù vậy, **ERROR giữ được 98/98**.
2. Dùng chung một `bucket(trace_id)` để quyết định **nhất quán cho cả trace**: hoặc giữ toàn bộ chuỗi INFO của một request, hoặc bỏ hết, nên khi xem lại có đủ các bước của agent loop. Tung đồng xu riêng cho từng log sẽ cho ra trace rời rạc (có bước 3 mà mất bước 2), không debug được. Nhờ dùng hash nên mọi service/collector tự đưa ra cùng quyết định mà không cần phối hợp, và kết quả lặp lại được.
3. Head sampling quyết định **ngay khi request bắt đầu**, lúc chưa biết request sẽ chậm hay tốn tiền. Với tỉ lệ 10%, nó **bỏ khoảng 90% trace chậm hơn 10s và trace cost > $1**, đúng những trace quan trọng nhất cho SLO và FinOps (chưa kể khoảng 90% trace lỗi nếu lỗi xảy ra muộn). Tail sampling phải buffer cả trace tới khi kết thúc rồi mới quyết định.
4. Cách chỉnh policy mà không vỡ ngân sách log:
   - Thêm **baseline nhỏ giữ trọn trace bình thường**, ví dụ `bucket < 0.01` thì giữ mọi level. Cách này chỉ thêm khoảng 0.1 log/trace (≈ +1% volume) mà đủ mẫu để xem pattern đầy đủ.
   - Cho phép **tăng sampling tạm thời theo feature/tenant/khoảng thời gian** (dynamic sampling có TTL) khi đang điều tra.
   - Chuyển log không index sang **storage rẻ (archive/S3)**, chỉ index phần đã sample. Dùng metrics/aggregate (đếm bước, phân phối latency) cho pattern tổng quát thay vì log thô.
   - Đặt **ngân sách cứng** (event/ngày) và cảnh báo khi vượt.

## Bài 7 · Cut-validation gate

1. Rẻ nhất là **100% Haiku**: $0.00049/resolved (−94% so với baseline). Bị loại vì **eval 0.818 < 0.90** (`eval_below_min`) và **giảm 0.102 > 0.02** so với baseline 0.92 (`eval_regression`). Tiết kiệm có được nhờ làm hỏng chất lượng: khách không được giải quyết và chi phí dồn sang người (đúng bài học bài 1). Ứng viên duy nhất PASS là cascade ngưỡng 0.6 (−76% cost, eval 0.905, p95 latency 3900 ms, TTFT 700 ms).
2. Scale-to-zero (−17% cost) fail vì cold start: p95 latency 9400 ms > 4000 và **p95 TTFT 8900 ms > 800**. Các cách giữ phần lớn khoản tiết kiệm mà vẫn qua SLO:
   - **Giữ `min_replicas = 1` (warm pool tối thiểu) ban đêm** thay vì về 0: chi phí một replica nhỏ đêm thấp hơn nhiều so với lượng GPU tiết kiệm được khi scale down phần còn lại, và không còn cold start.
   - **Fallback sang API** (Sonnet/Haiku hosted) khi replica đang ở 0: request đầu được phục vụ ngay qua API trong lúc replica khởi động.
   - **Pre-warm theo lịch** trước giờ có traffic.

   Sau khi áp dụng, chạy lại gate để xác nhận.
3. Gate tồn tại để **xác minh** rằng lần cắt thực sự đạt mục tiêu, không chỉ để bảo vệ chất lượng. Ứng viên "order ID lên đầu" giữ nguyên chất lượng nhưng cost **tăng 11%** (trả cache write premium mà không có hit). Ship nó nghĩa là thêm độ phức tạp và rủi ro mà không có lợi ích, trong khi đội vẫn tin mình đã "bật cache để tiết kiệm". Cost cũng là một SLO: thay đổi gắn nhãn "cắt cost" mà không giảm cost per resolved là regression và phải bị chặn bằng số đo, không dựa vào ý định.
4. Gắn script vào:
   - **CI của mọi PR** thay đổi cấu hình router/ngưỡng cascade, model, prompt template/thứ tự prefix, cấu hình cache hay autoscaling: chạy eval + replay benchmark để sinh file candidate, exit code 1 thì chặn merge;
   - **bước pre-deploy/canary**: chạy lại trên traffic canary thật trước khi rollout 100%;
   - **job định kỳ** (hằng tuần) để phát hiện drift.

   **Quyền override:** không phải tác giả thay đổi tự quyết. Cần owner của service cùng một người phía FinOps/Product duyệt (two-person rule), có lý do bằng văn bản, thời hạn và kế hoạch rollback, và mọi override được ghi log để review sau.
