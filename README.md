# Findie

Findie giúp đăng đồ nhặt được, tìm bằng ảnh hoặc mô tả, xác minh yêu cầu nhận đồ và trao trả trực tiếp hoặc qua đơn vị tiếp nhận. Backend dùng FastAPI, SQLAlchemy, PostgreSQL 17 và pgvector. Frontend dùng React và Vite. AI xử lý ảnh và tìm kiếm qua gateway mô hình. Cloudflare R2 lưu riêng tư ảnh đã xử lý.

Xem [kiến trúc và cấu trúc feature](docs/architecture.md), [luồng nghiệp vụ](docs/features-and-flows.md) và [quy trình chuyển dữ liệu Hackathon](docs/migration.md).

## Chạy cục bộ

### 1. Chuẩn bị

Cài Docker có Docker Compose và Python 3 để nhập cấu hình AI. Mở Bash hoặc Zsh tại thư mục gốc Findie. Cả hai cách chạy bên dưới đều dùng PostgreSQL trong Docker.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
```

Giữ `.env` riêng tư. Điền Google OAuth dùng chung vào `Authentication__Google__ClientId` và `Authentication__Google__ClientSecret`. Điền cấu hình R2 do nhóm cung cấp vào các biến `Storage__*` theo [file mẫu](.env.example). Có thể thêm email quản trị vào `ADMIN_EMAILS`. Mở Findie bằng `http://127.0.0.1:5173` để khớp callback Google OAuth.

Với `.env` cũ, sao lưu và đối chiếu file mẫu. Nếu chuyển sang tên trong mẫu, bỏ các biến Google OAuth hoặc R2 tên cũ tương ứng vì backend ưu tiên tên cũ, kể cả khi giá trị trống. Nếu `DATABASE_URL` đang dùng tài khoản quản trị PostgreSQL local, bỏ dòng đó để Findie tạo kết nối bằng `POSTGRES_APP_USER`.

### 2. Chạy gateway AI trên Google Colab hoặc Kaggle

Gateway chạy model xử lý ảnh và tìm kiếm trên GPU. Findie và PostgreSQL chạy trên máy của bạn. Nếu đã có gateway tương thích, dùng cấu hình `OLLAMA_*` và `AI_*` hiện có.

1. Lấy **authtoken** trong [ngrok Dashboard](https://dashboard.ngrok.com/get-started/your-authtoken) để dùng làm `NGROK_AUTHTOKEN`. Tạo riêng `FINDIE_OLLAMA_TOKEN` để Findie xác thực với gateway.

   ```sh
   python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
   ```

2. Mở [notebook Models Integration](notebooks/colab/models_integration.ipynb) theo **một** trong hai cách.

   | Nền tảng | Cách mở và cấu hình |
   | --- | --- |
   | **Google Colab** | Vào **File → Upload notebook** và tải tệp `.ipynb` lên. Chọn **Runtime → Change runtime type → T4 GPU** nếu có. Thêm hai token vào **Secrets** và cấp quyền truy cập cho notebook. [Mở Colab](https://colab.research.google.com/) |
   | **Kaggle** | Tạo notebook rồi dùng **File → Import Notebook** để nhập tệp `.ipynb`. Trong **Session options**, chọn **Accelerator → GPU T4 x2** nếu có và bật **Internet**. Thêm hai token vào **Secrets** và cấp quyền cho notebook. [Hướng dẫn Kaggle Notebooks](https://www.kaggle.com/docs/notebooks) |

3. Chạy lần lượt các cell từ trên xuống đến khi thấy `Ngrok HTTPS: OK`. Notebook có thể hỏi token qua ô nhập ẩn. Có thể để trống `NGROK_DOMAIN` nếu dùng domain do ngrok cấp. `HF_TOKEN` là tùy chọn với các model Qwen công khai. Nếu bước cài thư viện yêu cầu khởi động lại, chọn **Restart session** trên Colab hoặc **Restart kernel** trên Kaggle rồi chạy lại từ đầu.
4. Chạy cell xuất cấu hình và tải `findie-colab.json` về máy. Colab tự mở hộp thoại tải xuống. Trên Kaggle, lấy tệp `/kaggle/working/findie-colab.json` từ bảng **Output** của phiên đang chạy.
5. Tại thư mục gốc Findie, chạy lệnh sau với đường dẫn tệp vừa tải. Khi được hỏi, nhập cùng `FINDIE_OLLAMA_TOKEN` đã dùng trong notebook. Script xác minh kết nối và revision model trước khi ghi cấu hình vào `.env`.

   ```sh
   python3 scripts/configure_ollama.py "/duong-dan/findie-colab.json"
   ```

Dùng notebook trong phiên GPU tương tác. Giữ **Draft Session** trên Kaggle hoạt động trong lúc demo. Nếu phiên kết thúc, chạy lại notebook, tải và nhập JSON mới rồi áp dụng lại cấu hình backend. GPU và thời lượng phiên phụ thuộc vào nền tảng. [Giới hạn runtime Colab](https://research.google.com/colaboratory/faq.html#resource-limits)

Khi chuyển dữ liệu từ hệ thống cũ, giữ nguyên model, revision và số chiều embedding của nguồn theo [hướng dẫn migration](docs/migration.md).

### 3. Khởi động ứng dụng

Nạp `.env` và khởi động cơ sở dữ liệu. Nếu cổng `5432` đã được dùng, đặt `POSTGRES_PORT=5433` trong `.env` trước khi chạy.

```sh
set -a
. ./.env
set +a
export COMPOSE_FILE=config/infra/compose.yaml COMPOSE_DISABLE_ENV_FILE=1
docker compose up -d --wait db
```

Nếu chuyển dữ liệu từ Hackathon, làm theo [quy trình restore](docs/migration.md) trước bước migrate.

#### Cách 1. Chạy backend và frontend ở hai terminal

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
npm --prefix frontend ci
npm run dev
```

#### Cách 2. Chạy toàn bộ bằng Docker

Dùng terminal vừa nạp `.env`. Nếu đang chạy cách 1, nhấn `Ctrl+C` ở hai terminal ứng dụng trước. Bước khởi tạo và migrate chạy trong container backend tạm.

```sh
docker compose build
docker compose run --rm --no-deps --interactive=false -e POSTGRES_USER -e POSTGRES_PASSWORD backend \
  sh -ec 'python -m scripts.provision_database && python -m scripts.migrate'
docker compose up -d --wait
```

Khi database đã có schema mới nhất, chạy lại bằng `docker compose up -d --build --wait`.

### 4. Mở ứng dụng và kiểm tra

1. Mở [Findie](http://127.0.0.1:5173) và xem [trạng thái tích hợp](http://127.0.0.1:5173/api/system/status). Khi đã cấu hình đầy đủ, `database` và `ai` sẽ là `ready`. `features.authentication` và `features.storage` cho biết hai tích hợp đã có cấu hình.
2. Đăng nhập bằng Google, thử tải một ảnh mẫu, duyệt và công khai bài, rồi tìm lại bằng mô tả hoặc ảnh để kiểm tra cả luồng. Có thể xem API tại [Swagger UI](http://127.0.0.1:8000/docs).

Sau khi sửa `.env` hoặc nhập lại cấu hình notebook, nạp lại `.env` như ở bước 3. Nếu chạy bằng terminal, dừng và khởi động lại backend. Nếu chạy bằng Docker, dùng `docker compose up -d --wait --force-recreate backend`.

Dùng `docker compose down` trong terminal đã nạp cấu hình để dừng các container và giữ dữ liệu PostgreSQL.

Môi trường production cần cookie Secure, `SESSION_SECRET` cố định và `CORS_ORIGINS` chỉ gồm origin được triển khai.

## Kiểm thử

```sh
uv run --project backend --frozen pytest -c config/backend/pytest.ini
npm run build
npm test
npm --prefix frontend exec -- playwright install chromium
npm run test:e2e
```

Chạy integration với `FINDIE_INTEGRATION=1` và DSN của **database thử** đã provision/migrate. Suite tạo dữ liệu đã gắn định danh ngẫu nhiên, sử dụng FastAPI/PostgreSQL thật và thay Google, R2, inference bằng fixture ở biên kiểm thử.
