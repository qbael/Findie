# Kiến trúc khởi tạo Findie

Findie hướng tới ứng dụng cộng đồng đăng tin đồ bị mất hoặc nhặt được, tìm kiếm bằng ảnh hoặc mô tả ngôn ngữ tự nhiên. Phiên bản hiện tại chỉ khởi tạo cấu trúc thư mục và cấu hình chạy phát triển cục bộ; các chức năng sản phẩm chưa được triển khai.

## Công nghệ

| Thành phần | Lựa chọn | Trạng thái hiện tại |
| --- | --- | --- |
| Giao diện web | React, TypeScript, Tailwind CSS, Vite | Khung giao diện ban đầu; TypeScript strict và Tailwind qua Vite plugin |
| Backend | Python 3.12, FastAPI | `GET /health` trả về `{"status":"ok"}` |
| Dữ liệu | PostgreSQL 16, SQLAlchemy, Alembic | Cấu hình và thư mục migration; chưa có bảng dữ liệu |
| Hình ảnh | Cloudflare R2 | Biến cấu hình; chưa cài SDK hoặc triển khai upload/download |

## Cấu trúc thư mục

```text
Findie/
├── frontend/
│   ├── src/
│   │   ├── components/    # Thành phần giao diện dùng lại
│   │   ├── pages/         # Các trang của ứng dụng
│   │   └── services/      # Gọi API backend
│   ├── tests/             # Chưa có test chức năng
│   └── .env.example       # Cấu hình frontend mẫu
├── backend/
│   ├── app/
│   │   ├── api/           # Các route API
│   │   ├── models/        # Model SQLAlchemy, chưa có model nghiệp vụ
│   │   ├── schemas/       # Schema dữ liệu vào và ra
│   │   └── services/      # Xử lý nghiệp vụ và tích hợp bên ngoài
│   ├── alembic/
│   │   └── versions/      # Chưa có migration nghiệp vụ
│   └── tests/             # Chưa có test chức năng
├── docs/
│   └── architecture.md
├── .env.example           # Cấu hình backend và PostgreSQL mẫu
└── README.md              # Hướng dẫn chạy cục bộ
```

Các thư mục nghiệp vụ được tạo sẵn để đặt mã khi triển khai; việc có thư mục không đồng nghĩa chức năng đã hoạt động.

## Cấu hình chạy cục bộ

Docker Compose chạy PostgreSQL, backend tại `http://localhost:8000` và frontend tại `http://localhost:5173`. Xem [README](../README.md) để chuẩn bị file môi trường và chạy các dịch vụ.

Backend đọc cấu hình bằng Pydantic Settings: `DATABASE_URL`, `CORS_ORIGINS`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`. Các giá trị R2 để trống trong cấu hình mẫu và chỉ điền khi triển khai tích hợp lưu ảnh. Khóa truy cập R2 thuộc backend, không đưa vào cấu hình frontend hoặc commit vào Git.

Endpoint `/health` chỉ xác nhận tiến trình API đang hoạt động; chưa kiểm tra kết nối PostgreSQL hoặc R2.

## Chức năng dự kiến — chưa triển khai

- Đăng và xem tin đồ bị mất hoặc nhặt được, kèm mô tả, địa điểm, thời gian và hình ảnh.
- Lưu thông tin tin đăng trong PostgreSQL và ảnh trong Cloudflare R2.
- Tìm kiếm bằng mô tả ngôn ngữ tự nhiên và hình ảnh; cần chọn và đánh giá mô hình hỗ trợ tiếng Việt trước khi triển khai tìm kiếm ngữ nghĩa.
- Xác thực người dùng, quyền sở hữu tin đăng, liên hệ nhận đồ, kiểm duyệt và bảo vệ dữ liệu cá nhân trước khi mở ứng dụng công khai.

Chưa có API tin đăng, schema cơ sở dữ liệu, dịch vụ lưu ảnh hoặc cơ chế tìm kiếm. Chưa chọn mô hình AI hoặc thuật toán so khớp ảnh.
