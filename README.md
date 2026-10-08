# Findie

Khung dự án cho ứng dụng cộng đồng tìm đồ thất lạc bằng hình ảnh hoặc mô tả. Hiện tại **chỉ có cấu trúc thư mục và cấu hình chạy local**, chưa triển khai chức năng sản phẩm.

## Công nghệ

- Frontend: React, TypeScript, Tailwind CSS, Vite, Node.js 24.
- Backend: Python 3.12, FastAPI, Pydantic Settings.
- Database: PostgreSQL 16, SQLAlchemy, Alembic.
- Lưu ảnh: biến môi trường Cloudflare R2; chưa cài SDK hoặc kết nối R2.

Xem [cấu trúc và kiến trúc](docs/architecture.md). Thư mục `api`, `models`, `schemas`, `services`, `components`, `pages` và `tests` được dành sẵn cho các bước triển khai tiếp theo.

## Chạy toàn bộ bằng Docker

Yêu cầu Docker Engine/Docker Desktop và Docker Compose. Chạy tại thư mục gốc:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
docker compose up --build -d
```

Nếu đã có `.env`, giữ file hiện tại thay vì sao chép đè. Các biến R2 có thể để trống. Docker Compose tự đổi hostname PostgreSQL từ `localhost` sang `db` cho backend trong container.

| Dịch vụ | Địa chỉ |
| --- | --- |
| Giao diện khởi tạo | http://localhost:5173 |
| Swagger API | http://localhost:8000/docs |
| Kiểm tra tiến trình API | http://localhost:8000/health |
| PostgreSQL | localhost:5432 |

```bash
docker compose ps
docker compose logs -f
curl http://localhost:8000/health
docker compose down
```

`/health` trả về `{"status":"ok"}` khi API đang chạy; endpoint này chưa kiểm tra database hoặc R2. `docker compose down` giữ dữ liệu PostgreSQL trong volume. Chỉ dùng `docker compose down -v` khi muốn xóa database local.

Các cổng Docker chỉ được mở trên `127.0.0.1`. Cấu hình này dành cho phát triển local. Nếu cổng 5432, 8000 hoặc 5173 đã được dùng, cần đổi cấu hình tương ứng trước khi chạy.

## Chạy backend và frontend trực tiếp

Yêu cầu Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 24 và npm. Chuẩn bị hai file `.env` như trên, rồi chỉ khởi động PostgreSQL:

```bash
docker compose up -d db
```

Terminal backend:

```bash
cd backend
uv sync --frozen
uv run --env-file ../.env uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal frontend:

```bash
cd frontend
npm ci
npm run dev
```

Nếu đã chạy toàn bộ bằng Docker, chạy `docker compose stop backend frontend` trước để giải phóng cổng. Backend đọc biến môi trường từ lệnh `uv run --env-file`; frontend dùng `frontend/.env`. `VITE_API_BASE_URL` được chuẩn bị cho bước nối API, trang khởi tạo chưa gọi API.

## Database và migration

Chưa có model hoặc migration nghiệp vụ. Alembic đã được cấu hình dùng `DATABASE_URL` và metadata SQLAlchemy. Để kiểm tra kết nối database và cấu hình migration khi database đang chạy:

```bash
cd backend
uv run --env-file ../.env alembic current
```

Hoặc nếu backend chạy bằng Docker:

```bash
docker compose exec backend alembic current
```

Chưa có revision nên lệnh không in revision nào. Chỉ tạo migration sau khi có model nghiệp vụ; không tạo bảng tự động khi backend khởi động. Khi bổ sung model, đăng ký model đó với metadata trong `backend/alembic/env.py` trước khi dùng autogenerate.

## Biến môi trường

| Biến | Mục đích |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Khởi tạo PostgreSQL local |
| `DATABASE_URL` | Chuỗi kết nối backend chạy trực tiếp; Docker dùng hostname `db` |
| `CORS_ORIGINS` | Danh sách JSON các origin frontend; giữ dấu nháy đơn bao ngoài như file mẫu |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME` | Cấu hình R2 dành riêng cho backend, chưa sử dụng |
| `VITE_API_BASE_URL` | URL API dành cho frontend, chưa sử dụng |

Mật khẩu PostgreSQL mẫu chỉ dùng local. Với cấu hình Docker Compose hiện tại, dùng tên người dùng, mật khẩu và tên database chỉ gồm chữ, số, `_` hoặc `-` vì URL được ghép trực tiếp từ các biến. Nếu đổi thông tin PostgreSQL, cập nhật cả `DATABASE_URL` cho backend chạy trực tiếp. Các biến khởi tạo PostgreSQL chỉ áp dụng khi volume dữ liệu còn trống. Không đưa khóa R2 vào biến `VITE_*`. Các file `.env` và thư mục dependency đã được bỏ qua trong Git.

## Kiểm tra cấu hình

```bash
docker compose config --quiet
cd frontend
npm run build
```

Dependency được khóa trong `backend/uv.lock` và `frontend/package-lock.json`. Docker backend dùng `backend/requirements.txt` được xuất từ lockfile. Sau khi thay đổi dependency Python, cập nhật file này:

```bash
cd backend
uv export --frozen --no-dev --no-hashes --no-header --output-file requirements.txt
```

Frontend đã bật kiểm tra TypeScript ở chế độ strict. Tailwind được tích hợp bằng `@tailwindcss/vite` trong `frontend/vite.config.ts` và `@import "tailwindcss"` trong `frontend/src/styles.css`, theo [hướng dẫn Tailwind cho Vite](https://tailwindcss.com/docs/installation/using-vite).

Chỉnh sửa mã trong `backend/app` hoặc `frontend/src` sẽ được cập nhật bởi dev server khi chạy Docker. Nếu thay đổi dependency hoặc cấu hình build, chạy lại `docker compose up --build -d`. Chưa có test nghiệp vụ vì chưa xây dựng chức năng.

## Phạm vi chưa triển khai

Đăng tin, upload ảnh lên R2, tìm kiếm ảnh/ngôn ngữ tự nhiên, đăng nhập, liên hệ nhận đồ và kiểm duyệt đều chưa được xây dựng. Chưa chọn mô hình AI hoặc thiết kế schema dữ liệu nghiệp vụ.
