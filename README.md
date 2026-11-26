# Findie

Findie giúp đăng đồ nhặt được, tìm bằng ảnh hoặc mô tả, xác minh yêu cầu nhận đồ và trao trả trực tiếp hoặc qua đơn vị tiếp nhận. Backend dùng FastAPI, SQLAlchemy, PostgreSQL 17 và pgvector. Frontend dùng React và Vite. AI xử lý ảnh và tìm kiếm qua gateway mô hình. Cloudflare R2 lưu riêng tư ảnh đã xử lý.

Xem [kiến trúc và cấu trúc feature](docs/architecture.md), [luồng nghiệp vụ](docs/features-and-flows.md) và [quy trình chuyển dữ liệu Hackathon](docs/migration.md).

## Chạy cục bộ

### Chuẩn bị chung

Cài Docker có Docker Compose. Mở Bash hoặc Zsh tại thư mục gốc Findie. Cả hai cách bên dưới đều dùng PostgreSQL trong Docker.

Với `.env` cũ, sao lưu và đối chiếu [file mẫu](.env.example) trước khi nạp. Nếu `DATABASE_URL` đang dùng tài khoản quản trị PostgreSQL local, bỏ dòng đó để Findie tạo kết nối bằng `POSTGRES_APP_USER`.

```sh
test -f .env || cp .env.example .env
set -a
. ./.env
set +a
export COMPOSE_FILE=config/infra/compose.yaml COMPOSE_DISABLE_ENV_FILE=1
docker compose up -d --wait db
```

Nếu cổng `5432` đã được dùng, đặt `POSTGRES_PORT=5433` trong `.env` trước khi nạp cấu hình. Nếu chuyển dữ liệu từ Hackathon, làm theo [quy trình restore](docs/migration.md) trước bước migrate.

### Cách 1. Chạy backend và frontend ở hai terminal

Cài Python 3.12, uv, Node.js 24 và npm. Nếu đang chạy cách 2, dùng `docker compose stop backend frontend` để giải phóng cổng.

**Terminal 1 — Backend.** Dùng terminal vừa nạp `.env`.

```sh
uv sync --project backend --python 3.12 --frozen
uv run --project backend --frozen python -m scripts.provision_database
uv run --project backend --frozen python -m scripts.migrate
uv run --project backend --frozen python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend.** Mở terminal khác tại thư mục gốc Findie.

```sh
npm ci
npm run dev
```

### Cách 2. Chạy toàn bộ bằng Docker

Dùng terminal vừa nạp `.env`. Nếu đang chạy cách 1, nhấn `Ctrl+C` ở hai terminal ứng dụng trước. Bước khởi tạo và migrate chạy trong container backend tạm.

```sh
docker compose build
docker compose run --rm --no-deps --interactive=false -e POSTGRES_USER -e POSTGRES_PASSWORD backend \
  sh -ec 'python -m scripts.provision_database && python -m scripts.migrate'
docker compose up -d --wait
```

Khi database đã có schema mới nhất, chạy lại bằng `docker compose up -d --build --wait`.

### Mở ứng dụng

Mở [Findie](http://127.0.0.1:5173), [Swagger API](http://127.0.0.1:8000/docs) hoặc [trạng thái tích hợp](http://127.0.0.1:5173/api/system/status). Dùng `docker compose down` trong terminal đã nạp cấu hình để dừng các container và giữ dữ liệu PostgreSQL.

### Cấu hình Google, R2 và AI

- **Google OAuth.** Điền `Authentication__Google__ClientId` và `Authentication__Google__ClientSecret`. Đăng ký callback `http://127.0.0.1:5173/api/auth/google/signin` và mở ứng dụng bằng `127.0.0.1`. Dùng `ADMIN_EMAILS` để cấp quyền quản trị.
- **Cloudflare R2.** Điền các biến `Storage__*` cho bucket riêng tư. Nếu dùng `.env` cũ, xóa các biến `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID` và `R2_SECRET_ACCESS_KEY` còn trống để `Storage__*` có hiệu lực.
- **Gateway AI.** Dùng cấu hình `OLLAMA_*` và `AI_*` hiện có, hoặc theo [notebook Models Integration](notebooks/colab/models_integration.ipynb) trên Colab hoặc Kaggle để nhập `findie-colab.json`. Trên Kaggle, giữ **Draft Session** hoạt động. Sau khi đổi cấu hình, nạp lại `.env` và chạy lại backend ở terminal hoặc dùng `docker compose up -d --wait backend`. Khi chuyển dữ liệu, giữ nguyên model, revision và số chiều embedding của nguồn.

Môi trường production cần cookie Secure, `SESSION_SECRET` cố định và `CORS_ORIGINS` chỉ gồm origin được triển khai.

## Kiểm thử

```sh
uv run --project backend --frozen pytest -c config/backend/pytest.ini
npm run build
npm test
npm exec --workspace frontend -- playwright install chromium
npm run test:e2e
```

Chạy integration với `FINDIE_INTEGRATION=1` và DSN của **database thử** đã provision/migrate. Suite tạo dữ liệu đã gắn định danh ngẫu nhiên, sử dụng FastAPI/PostgreSQL thật và thay Google, R2, inference bằng fixture ở biên kiểm thử.
