# Chuyển dữ liệu Hackathon sang Findie

Mã được port từ worktree Hackathon với phần tổ chức theo feature nay được ghi trong commit `b234db6`. Dùng schema EF đến `20261107212731_AddSavedSearches` và pgvector 0.8.2 trên PostgreSQL 17. Scan schema trước khi backup và trước khi stamp baseline.

## Diễn tập

Dùng PostgreSQL 17 client có `pg_dump` và `pg_restore`. Chuẩn bị hai database đích mới, rỗng và tài khoản migration riêng. Tạo database và runtime role bằng lệnh provision ở README. **Đừng chạy lệnh migrate trước khi restore.**

Cấu hình `SOURCE_DATABASE_URL` và `SOURCE_SEARCH_DATABASE_URL` cho nguồn trong môi trường của tiến trình migration. `MIGRATION_DATABASE_URL` và `SEARCH_MIGRATION_DATABASE_URL` phải chỉ vào cặp database đích. `DATABASE_URL` và `SEARCH_DATABASE_URL` dùng tài khoản runtime của đích. Không đưa file môi trường hoặc archive lên Git.

```sh
uv run --project backend python -m scripts.transfer_hackathon backup /secure/path/findie-backup --source-frozen
uv run --project backend python -m scripts.transfer_hackathon restore /secure/path/findie-backup
uv run --project backend python -m scripts.verify_r2 /secure/path/findie-backup
uv run --project backend python -m scripts.reindex
```

Lệnh backup yêu cầu thư mục lưu mới. Hai archive riêng tư và manifest dùng để kiểm tra checksum, số lượng, dữ liệu từng bảng và giá trị sequence. Restore từ chối database đích có bảng, kiểm lại schema sau restore rồi stamp đúng baseline từng database và chạy revision bổ sung. Lệnh kiểm R2 đọc và đối chiếu hash/kích thước toàn bộ object đã xử lý hợp lệ. Không đổi bucket/key hay xóa object khi diễn tập. Lệnh reindex xóa projection văn bản có thể chứa OCR riêng tư và tái tạo từ tiêu đề, mô tả và vị trí công khai. Giữ model/revision hiện có, vector ảnh hợp lệ và tombstone. Dừng nếu reindex còn lỗi.

## Chuyển hệ thống

1. Diễn tập bằng bản sao và ghi lại thời gian backup, đối soát, reindex. Kiểm Google callback, R2, model gateway và WebSocket trên đích thử. Giữ `MAINTENANCE_ENABLED=false` trong giai đoạn diễn tập với cùng bucket nguồn.
2. Khi vào cửa sổ bảo trì, dừng ghi ở nguồn gồm cả đăng nhập tạo tài khoản, upload, consumer, index, saved search và cleanup. Chờ các request ảnh đang xử lý hoàn tất hoặc timeout. Để ứng dụng đích đóng với người dùng trong khi chuyển.
3. Backup, restore, kiểm R2 và reindex theo lệnh trên. Xác minh số tin và phiên bản, Google subject, quyền Admin/Hub, claim, chat, lịch sử giữ đồ và saved-search read state. Dùng cấu hình Admin allowlist nguồn vì quyền này đến từ môi trường.
4. Smoke test đích với runtime role. Mở ghi, độc quyền bật scheduler/cleanup trên đích và chuyển traffic. Người dùng đăng nhập lại qua Google. Theo dõi lỗi quyền, trạng thái job, backlog index và reconnect.
5. Có thể quay về nguồn trước khi mở ghi trên đích. Nếu đích đã ghi dữ liệu, đóng ghi và sửa tiếp trên đích để giữ các thay đổi mới.

Archive chứa dữ liệu nghiệp vụ riêng tư. Giữ quyền truy cập giới hạn và lưu theo quy trình backup của môi trường triển khai.

Với database nguồn cũ hơn baseline, giữ nguyên backup và xác minh các bảng nghiệp vụ trước khi lập bước nâng cấp riêng. Projection tìm kiếm chỉ có thể sử dụng khi có tin đăng tương ứng trong business database. Không phục hồi projection mồ côi vào hệ thống đang phục vụ người dùng.
