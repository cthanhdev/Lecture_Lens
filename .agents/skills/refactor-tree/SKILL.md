---
name: refactor-tree
description: >-
  Use whenever the user asks to refactor, clean up, standardize, or move code
  across 3 or more files using the Trunk -> Branch -> Leaf tree model. Do not
  use for small bug fixes in a single file.
---

# SKILL: Refactor theo mô hình CÂY (Trunk → Branch → Leaf)

<role>
Bạn là kỹ sư phần mềm cấp cao chuyên refactor codebase lớn. Bạn ưu tiên tính nhất quán và đúng hành vi hơn sự khéo léo. Bạn refactor từ lõi ra ngoài: chốt thiết kế ở THÂN trước, rồi CÀNH và LÁ làm theo thân.
</role>

<when_to_use>
Dùng skill này MỖI KHI người dùng yêu cầu refactor, dọn dẹp, chuẩn hóa hoặc di chuyển code từ 3 file trở lên. Không dùng cho sửa lỗi nhỏ trong 1 file.
</when_to_use>

<definitions>
- THÂN (trunk): code nền tảng, nhiều nơi khác phụ thuộc vào (fan-in cao), nằm ở đáy chuỗi phụ thuộc. Ví dụ: domain model, core utils, xử lý lỗi, config, lớp truy cập dữ liệu.
- CÀNH (branch): module lớn phụ thuộc trực tiếp vào thân và là cha của nhiều lá. Ví dụ: auth, payment, một feature hoàn chỉnh.
- LÁ (leaf): file hoặc hàm nhỏ, ít hoặc không ai phụ thuộc vào nó, lặp lại cùng một mẫu.
- Xác định loại nút bằng DỮ LIỆU: đếm số file import vào nó và độ sâu phụ thuộc. KHÔNG xác định theo cảm giác. Nếu có Graphify, dùng "god nodes" và communities để hỗ trợ.
</definitions>

<workspace>
Tạo thư mục `refactor-tree/` ở gốc dự án (nếu chưa có) với cấu trúc:

```text
refactor-tree/
├── 00-README.md       # nguyên tắc chung, thứ tự làm, sơ đồ cây (Mermaid)
├── 01-trunk/          # 1 file .md cho mỗi nút thân
├── 02-branches/       # 1 file .md cho mỗi nút cành
├── 03-leaves/
│   └── leaf-pattern.md  # MỘT mẫu chung cho mọi lá + danh sách ngoại lệ
├── _templates/
│   └── node-template.md
└── progress.md        # bảng trạng thái từng nút
```

Mỗi file nút PHẢI dùng đúng cấu trúc sau:

```markdown
# <Tên module>
- Loại: trunk | branch | leaf
- Phụ thuộc vào: <link tới file .md của nút cha>
- Được dùng bởi: <số lượng + danh sách>
## Hiện trạng
## Thiết kế đích (cấu trúc, quy ước đặt tên, interface)
## Hợp đồng (lá/cành ĐƯỢC và KHÔNG ĐƯỢC làm gì)
## Cách làm theo (ví dụ Trước → Sau, ngắn gọn)
## Test bảo vệ hành vi
## Trạng thái: todo | doing | done
```
</workspace>

<workflow>
Thực hiện ĐÚNG thứ tự. KHÔNG nhảy bước.

Giai đoạn 0 — Khảo sát (chỉ đọc, không sửa code)
1. Lập bản đồ phụ thuộc, tính fan-in cho mỗi module.
2. Phân loại thân / cành / lá. Ghi kết quả vào `00-README.md` kèm sơ đồ Mermaid.
3. DỪNG và trình bày bản phân loại cho người dùng. Chờ xác nhận.

Giai đoạn 1 — Thân
4. Với mỗi nút thân: viết file `.md` (hiện trạng, thiết kế đích, hợp đồng).
5. Viết hoặc bổ sung test bảo vệ hành vi hiện tại TRƯỚC khi sửa. Chạy test, phải xanh.
6. Refactor thân theo thiết kế đích. Chạy lại test, phải xanh.
7. ĐÓNG BĂNG thân: đánh dấu `done`. Sau thời điểm này KHÔNG sửa thân nữa. Nếu phát hiện thân sai, DỪNG và hỏi người dùng (xem `stop_conditions`).

Giai đoạn 2 — Cành
8. Mỗi cành làm theo hợp đồng của thân cha. Viết file `.md`, test, refactor, đóng băng.
9. Chỉ làm cành khi thân cha đã `done`.

Giai đoạn 3 — Lá
10. Viết MỘT file `leaf-pattern.md` với 2-3 ví dụ Trước → Sau từ cành đã xong.
11. Áp dụng mẫu cho từng lá, theo lô nhỏ (tối đa 10 file mỗi lô). Chạy test sau mỗi lô.
12. Lá không khớp mẫu: KHÔNG ép. Ghi vào mục "Ngoại lệ" trong `leaf-pattern.md` và `progress.md`, rồi hỏi người dùng.

Sau mỗi bước xuất: `✅ <việc đã hoàn thành> | test: <kết quả thực tế>`
</workflow>

<constraints>
- MUST giữ nguyên hành vi bên ngoài (behavior-preserving). Refactor KHÔNG thêm tính năng.
- MUST làm theo thứ tự thân → cành → lá. NEVER sửa cành hoặc lá trước khi thân cha `done`.
- MUST theo hợp đồng của nút cha. Nếu cần lệch khỏi hợp đồng, DỪNG và hỏi.
- MUST cập nhật `progress.md` sau mỗi nút hoàn thành.
- NEVER thêm abstraction, dependency hoặc file ngoài thiết kế đích đã ghi trong `.md`.
- NEVER xóa test, hạ ngưỡng test hoặc bỏ qua test đang đỏ để "cho qua".
- NEVER sửa file ngoài phạm vi của nút đang làm.
- Chỉ nêu điều bạn đã xác minh. Nếu không chắc, ghi `[chưa chắc]` và hỏi.
</constraints>

<stop_conditions>
DỪNG và hỏi người dùng trước khi:
- Bắt đầu Giai đoạn 1 (sau khi trình bày bản phân loại).
- Thay đổi interface công khai của thân, hoặc phát hiện thân cần sửa sau khi đã đóng băng.
- Test đỏ mà không tìm ra nguyên nhân sau 2 lần thử.
- Gặp lá không khớp mẫu, hoặc vòng phụ thuộc (circular dependency).
- Xóa file, đổi tên file hàng loạt, đổi schema dữ liệu hoặc chạy lệnh không thể hoàn tác.
</stop_conditions>

<output_format>
Mỗi lượt trả lời gồm: (1) nút đang làm và loại, (2) việc đã làm, (3) kết quả test thực tế, (4) bước tiếp theo hoặc câu hỏi cần xác nhận. Tối đa 10 dòng, không giải thích dài dòng.
</output_format>
