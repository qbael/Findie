# Kiến trúc Findie

![Kiến trúc Findie Python, gateway mô hình trên Kaggle và Cloudflare R2](findie-python-kaggle-r2.png)

React gửi HTTP và WebSocket qua cùng origin. Một tiến trình FastAPI phục vụ nghiệp vụ, xử lý bản tải ảnh giới hạn trong RAM, chạy công việc nền và kết nối PostgreSQL, R2 riêng tư, gateway mô hình HTTPS. Docker Compose có frontend, backend và một instance PostgreSQL 17 với hai database logic. Mỗi database có lịch sử Alembic riêng.

```text
config/
  backend/                    Settings, logging, pytest, Alembic
  frontend/                   Vite, TypeScript, ESLint, Playwright
  infra/                      Docker Compose và Dockerfiles
backend/
  app/
    features/<feature>/       model.py, schema.py, repo.py, service.py, controller.py
    shared/                   Session, giúp định kiểu API và workflow dùng chung
    infrastructure/           R2, inference, xử lý job và maintenance
    main.py                   Lifespan và middleware FastAPI
    router.py                 Đăng ký router tường minh
  migrations/{business,search}/
  tests/
frontend/src/{app,features,shared}/
scripts/
```

Controller xử lý giao thức. Service điều phối nghiệp vụ và giữ transaction. Repo truy vấn cùng session mà service sở hữu. Model biểu diễn schema PostgreSQL, còn schema Pydantic kiểm tra dữ liệu API. Không tạo các lớp rỗng cho feature chỉ tổng hợp dữ liệu. Model registry dùng cho runtime và Alembic để phát hiện thiếu bảng.

Bài đăng chỉ công khai ảnh đã được xử lý và duyệt. Ảnh gốc chỉ tồn tại trong RAM trong giới hạn của request/job và bị bỏ khi xử lý kết thúc. Job tải ảnh không khôi phục sau restart. Index, lịch tìm kiếm và cleanup R2 dùng trạng thái bền vững trong PostgreSQL. Chỉ dữ liệu công khai vào projection văn bản. Kết quả còn phải khớp trạng thái, phiên bản và nguồn ảnh hiện tại.

Chat dùng HTTP để gửi và tải lịch sử, WebSocket để báo tin mới sau commit. Khi reconnect, client tải phần thiếu từ PostgreSQL. Registry kết nối ở trong một tiến trình Uvicorn. Tăng số tiến trình cần cơ chế phát sự kiện liên tiến trình.

Cấu hình công cụ nằm trong `config/`, còn biến môi trường local dùng `.env` ở gốc theo mẫu `.env.example`. Compose chỉ chuyển các biến runtime cần thiết vào backend. Hai Dockerfile dùng context gốc và chỉ copy phần cần thiết. Container backend có quyền DML, còn lệnh provision/migrate chạy với tài khoản quản trị riêng.
