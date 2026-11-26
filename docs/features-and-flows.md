# Chức năng và luồng Findie

| Nghiệp vụ | Luồng |
| --- | --- |
| Tài khoản | Google OAuth xác minh email và định danh Google. Session FastAPI quản lý đăng nhập, hồ sơ và đăng xuất. |
| Đăng đồ | Người nhặt đăng mô tả, vị trí, thời điểm và bên giữ. Ảnh được nhận diện/che tự động rồi người quản lý duyệt. Cần ít nhất một ảnh duyệt trước khi xuất bản. |
| Tìm đồ | Dùng ảnh, mô tả hoặc cả hai, kèm bộ lọc. Chỉ trả bài đang công khai và còn có thể nhận. Tin đã trả/ẩn giữ trong lịch sử theo quyền. |
| Claim và chat | Người tìm gửi câu trả lời xác minh. Người giữ duyệt claim để hai bên mở hội thoại. Chat realtime qua WebSocket. Khi đổi custody hoặc đã trả, lịch sử chỉ đọc. |
| Tiếp nhận | Người nhặt yêu cầu chuyển đến điểm tiếp nhận. Nhân viên đúng điểm xác nhận nhận thực tế rồi mới đổi bên giữ. Điểm đã nhận công khai hướng dẫn nhận đồ. |
| Trao trả | Người giữ xác minh và xác nhận trao trả thực tế. Bên giữ là cá nhân cần claim đã duyệt. Staff có quyền trả trực tiếp tại điểm với ghi chú xác minh. |
| Theo dõi | Lưu truy vấn, nhận kết quả phù hợp mới, đánh dấu đã đọc hoặc xóa truy vấn. Thông báo chat và claim cập nhật theo quyền. |
| Quản trị | Admin quản lý trạng thái người dùng, bài đăng, ảnh, điểm tiếp nhận, quyền nhân viên và xem thống kê. |

Ba kiểu custody hiện có là người giữ cá nhân, điểm tiếp nhận và địa điểm bên ngoài. Người dùng chỉ xem hội thoại và bằng chứng mà họ có quyền truy cập. Luồng duyệt, tiếp nhận và trả đồ kiểm tra trạng thái và version để tránh ghi hai lần khi thao tác đồng thời.
