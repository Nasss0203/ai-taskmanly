# Taskmanly · Dịch vụ AI (FastAPI)

Dịch vụ AI nội bộ của Taskmanly: phân loại yêu cầu, viết lại văn bản, tạo trang mới, lập kế hoạch sửa trang, trả lời câu hỏi về trang và tạo embedding. Dịch vụ chỉ nhận request từ backend NestJS, không kết nối cơ sở dữ liệu và không tự thay đổi dữ liệu nghiệp vụ; nó trả về bản nháp có cấu trúc, còn backend kiểm quyền và áp dụng.

| Kho | Vai trò |
|---|---|
| [be-task-management](https://github.com/Nasss0203/be-task-management) | Backend NestJS, gọi dịch vụ này |
| [fe-task-management](https://github.com/Nasss0203/fe-task-management) | Web người dùng, có khung chat AI |
| [admin-task](https://github.com/Nasss0203/admin-task) | Web quản trị, theo dõi lượt dùng AI |
| **ai-taskmanly** (kho này) | Dịch vụ AI |

## Mục lục

1. [Vị trí trong hệ thống](#1-vị-trí-trong-hệ-thống)
2. [Mô hình AI](#2-mô-hình-ai)
3. [Kiến trúc mã nguồn](#3-kiến-trúc-mã-nguồn)
4. [API nội bộ](#4-api-nội-bộ)
5. [Chạy trên máy](#5-chạy-trên-máy)
6. [Kiểm thử và đánh giá](#6-kiểm-thử-và-đánh-giá)
7. [CI/CD và triển khai](#7-cicd-và-triển-khai)

## 1. Vị trí trong hệ thống

```mermaid
flowchart LR
    FE[Web người dùng] --> BE[Backend NestJS]
    BE -- HTTP :8000<br/>X-Internal-Service-Token --> AI[FastAPI<br/>ai-taskmanly]
    AI --> OL[Ollama<br/>Qwen3]
    AI -. chỉ tạo nội dung trang .-> GM[Gemini API]
    GM -. lỗi thì chuyển về .-> OL
```

- Backend xác thực người dùng, kiểm quyền với workspace và trang, rồi chỉ gửi phần nội dung cần cho tác vụ.
- Dịch vụ chạy trên một máy EC2 GPU (g4dn.xlarge, GPU T4) ở tài khoản AWS riêng, cùng container Ollama. Cổng 8000 chỉ mở cho VPC của backend qua VPC Peering.
- Mọi route `/internal/v1/*` bắt buộc header `X-Internal-Service-Token` trùng `AI_INTERNAL_TOKEN` ở backend.

## 2. Mô hình AI

| Tác vụ | Nhà cung cấp | Mô hình mặc định |
|---|---|---|
| Tạo nội dung trang mới | Gemini, lỗi thì chuyển sang Ollama | `gemini-3.5-flash-lite` |
| Phân loại yêu cầu, viết lại văn bản, kế hoạch sửa trang, hỏi đáp | Ollama | `qwen3:4b` (có thể đặt riêng cho từng tác vụ) |
| Embedding trang | Ollama | `qwen3-embedding:0.6b` |

- Mỗi tác vụ chọn nhà cung cấp riêng qua biến `<TÁC_VỤ>_LLM_PROVIDER` (`ollama` hoặc `gemini`). Khi một tác vụ dùng Gemini, `app/llm/providers/fallback.py` gọi Gemini trước và tự chuyển sang Ollama khi Gemini lỗi, quá thời gian hoặc không phản hồi. Nếu Gemini trả về đầu ra sai định dạng thì báo lỗi, không chuyển.
- Đầu ra có cấu trúc: JSON schema lấy từ model Pydantic được truyền cho Ollama (tham số `format`) và Gemini (`responseJsonSchema`), sau đó kiểm lại bằng Pydantic và validator riêng của từng tác vụ.
- `LLM_PROVIDER=fake` trả kết quả cố định, dùng để thử nhanh khi không có Ollama.

## 3. Kiến trúc mã nguồn

```text
app/
├── main.py                 # tạo app, gắn router, khởi tạo provider theo cấu hình
├── api/
│   ├── v1/                 # /api/v1/health (công khai)
│   ├── internal/v1/        # các route nội bộ, kiểm token
│   ├── dependencies.py     # xác thực X-Internal-Service-Token
│   └── request_limits.py   # chặn body quá lớn hoặc lồng quá sâu trước khi đọc JSON
├── core/                   # cấu hình (pydantic-settings), lỗi, logging
├── llm/
│   ├── base.py             # giao diện LLMProvider
│   ├── factory.py
│   └── providers/          # ollama, gemini, fallback, fake, ollama_embedding
├── modules/<tác-vụ>/
│   ├── router.py           # route FastAPI
│   ├── schemas/            # request và response Pydantic
│   ├── services/           # điều phối: dựng prompt, gọi provider, kiểm kết quả
│   ├── prompts/            # prompt hệ thống
│   └── validators/         # kiểm tra nghiệp vụ trên đầu ra (nếu có)
└── shared/                 # loại block, bộ từ vựng tiếng Việt, parse JSON
evaluation/                 # bộ câu kiểm tra theo tác vụ (jsonl, json)
scripts/                    # đo chất lượng và tốc độ trên Ollama thật
training/                   # fine-tune planner trên Colab (xem training/README.md)
deploy/staging/             # compose, script triển khai trên EC2 GPU, cấu hình IAM/SSM
```

**Các module:**

| Module | Việc làm |
|---|---|
| `intent` | Phân loại câu yêu cầu thành `CREATE_PAGE`, `MODIFY_PAGE`, `WRITING`, `PAGE_QUESTION`, `GENERAL_QUESTION`, `OTHER` hoặc `UNCLEAR`; không gọi các tác vụ khác |
| `writing` | Viết lại đoạn văn: `IMPROVE`, `SHORTEN`, `EXPAND`, `SUMMARIZE`, `TRANSLATE`, `CONTINUE` |
| `page_composition` | Tạo bố cục và nội dung cho trang mới dưới dạng danh sách block |
| `page_intent` | Chuyển yêu cầu sửa trang thành chỉ dẫn có cấu trúc; yêu cầu chỉ đọc không bao giờ sinh thao tác sửa |
| `modification_planner` | Lập bản nháp các thao tác sửa block trên trang hiện tại |
| `page_question` | Trả lời câu hỏi dựa trên nội dung trang được gửi kèm |
| `general_question` | Trả lời câu hỏi chung không gắn với trang |
| `embedding` | Tạo vector cho nội dung trang để backend tìm trang liên quan |

## 4. API nội bộ

| Phương thức | Đường dẫn | Module |
|---|---|---|
| GET | `/api/v1/health` | Kiểm tra sống, không cần token |
| GET | `/internal/v1/health` | Kiểm tra sống, cần token |
| POST | `/internal/v1/intent` | `intent` |
| POST | `/internal/v1/writing` | `writing` |
| POST | `/internal/v1/page-composition` | `page_composition` |
| POST | `/internal/v1/page-intent` | `page_intent` |
| POST | `/internal/v1/modification-planner` | `modification_planner` |
| POST | `/internal/v1/page-question` | `page_question` |
| POST | `/internal/v1/general-question` | `general_question` |
| POST | `/internal/v1/embeddings` | `embedding` |

Đầu vào quá lớn bị từ chối bằng HTTP 422, không bị cắt bớt:

- Văn bản cho `writing`: 1–8000 ký tự, không rỗng. Chỉ dẫn cho các tác vụ trang và phân loại: 1–4000 ký tự.
- Ngữ cảnh có cấu trúc: tối đa 8000 byte JSON (UTF-8), 12 tầng lồng và 1000 nút. Chỉ dẫn và ngữ cảnh cộng lại: tối đa 10000 byte.
- Body HTTP: tối đa 65536 byte và 13 tầng JSON, kiểm khi đang đọc luồng, trước khi giải mã JSON.

Các giới hạn này dựa trên cửa sổ ngữ cảnh mặc định 16384 token.

## 5. Chạy trên máy

**Cần có:** Python 3.11 (tối thiểu 3.10), Ollama với mô hình `qwen3:4b`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
copy .env.example .env      # rồi điền giá trị
python -m uvicorn app.main:app --reload   # http://127.0.0.1:8000
```

Trên macOS hoặc Linux dùng `python3.11 -m venv .venv` và `source .venv/bin/activate`.

`requirements.txt` chỉ gồm thư viện chạy production; `requirements-dev.txt` thêm pytest và Ruff.

**Biến môi trường chính** (đủ danh sách trong `.env.example` và `app/core/config.py`):

| Biến | Ý nghĩa |
|---|---|
| `APP_ENV` | `development`, `production` hoặc `test` |
| `AI_INTERNAL_TOKEN` | Token giữa backend và dịch vụ: ít nhất 32 ký tự ASCII in được, ít nhất 12 ký tự khác nhau, không khoảng trắng, không lặp mẫu. Sinh ngẫu nhiên, không tự nghĩ. Chỉ `APP_ENV=test` cho phép bỏ trống |
| `LLM_PROVIDER` | `ollama` hoặc `fake` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Địa chỉ Ollama và mô hình mặc định |
| `OLLAMA_*_MODEL` | Mô hình riêng cho từng tác vụ (continue, page composition, planner, intent, writing, embedding) |
| `OLLAMA_NUM_CTX`, `OLLAMA_MODEL_NUM_GPU` | Cửa sổ ngữ cảnh; số lớp đặt lên GPU cho từng mô hình |
| `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_IDLE_TIMEOUT_SECONDS` | Thời gian tối đa cho cả request (phải nhỏ hơn `AI_SERVICE_TIMEOUT_MS` của backend) và thời gian im lặng tối đa khi stream |
| `PAGE_COMPOSITION_LLM_PROVIDER` và các `*_LLM_PROVIDER` khác | Chọn `ollama` hoặc `gemini` cho từng tác vụ |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Bắt buộc khi có tác vụ dùng Gemini |

Cấu hình sai làm dịch vụ dừng ngay khi khởi động; thông báo lỗi không in token.

**Chạy bằng Docker:**

```bash
docker build -t ai-taskmanly:local .
docker run --rm -p 8000:8000 --env-file .env ai-taskmanly:local
```

Image chỉ chứa `app/` và `requirements.txt`, chạy bằng user không phải root ở cổng 8000, `APP_ENV` mặc định là `production`.

**Ollama trên GPU 4 GB:** mô hình planner chỉ chạy nhanh khi nằm trọn trên GPU. Bật `OLLAMA_FLASH_ATTENTION=1` và `OLLAMA_KV_CACHE_TYPE=q8_0` cho Ollama, và đặt riêng từng mô hình trong `.env`, ví dụ `OLLAMA_MODEL_NUM_GPU={"qwen3:1.7b": 0, "qwen3:4b-instruct": 99}`. Đo ngày 31/10/2026 trên RTX 3050 Ti 4 GB bằng `python -m scripts.benchmark_ollama_stability --rounds 3`: planner giảm từ 31,4 s xuống 4,3 s.

## 6. Kiểm thử và đánh giá

```bash
python -m training.prepare_dataset   # sinh dữ liệu mà một số test cần, CI cũng chạy bước này
python -m pytest                     # unit test, dùng provider giả và HTTP mock
ruff check .                         # lint
pip-audit -r requirements.txt -r requirements-dev.txt --no-deps --disable-pip
```

Test không gọi Ollama, không tải mô hình và không cần GPU.

Đánh giá chất lượng trên mô hình thật dùng các script trong `scripts/` với bộ câu trong `evaluation/`, ví dụ:

```bash
python -m scripts.evaluate_intent
python -m scripts.evaluate_generation --capability planner --repeat 3
python -m scripts.evaluate_simulated_users
python -m scripts.evaluate_natural_vi
```

Bộ câu gồm câu của người dùng giả lập (có tập holdout riêng), câu tiếng Anh, câu hỏi về trang và câu đo độ tự nhiên của tiếng Việt.

## 7. CI/CD và triển khai

Workflow `.github/workflows/ci.yml`:

| Job | Chạy khi | Việc làm |
|---|---|---|
| Lint & Test | Push lên `main`, `develop`, `feat/**`, tag `v*.*.*` và pull request | Ruff, `pip-audit`, pytest trên Python 3.10 và 3.11 (độ phủ ở 3.11), test script triển khai |
| SonarQube Cloud analysis | Push nhánh và pull request | Gửi độ phủ lên SonarQube Cloud |
| Build Docker image | Sau khi test xanh | Build image runtime |
| Push image to ECR | Tag `vX.Y.Z` | Đẩy `ai-taskmanly:<sha>` lên ECR qua GitHub OIDC |
| Deploy to staging | Sau khi đẩy image | Gửi SSM document `TaskmanlyAiStagingDeploy` để máy GPU chạy bản mới |

Hai job cuối chỉ chạy khi biến repository `STAGING_PUSH_ENABLED` và `STAGING_DEPLOY_ENABLED` là `true`. Máy GPU đang tắt thì job triển khai báo lỗi; CI không tự bật máy.

**Phát hành một phiên bản:**

```bash
git tag vX.Y.Z origin/main
git push origin vX.Y.Z
```

Trên máy GPU, `/opt/taskmanly-ai-staging/ai-staging.sh` có các lệnh:

- `deploy <commit-sha>`: kéo image từ ECR, ghi tham số trong Parameter Store (`/taskmanly-ai/staging`) ra `ai.env` (quyền 600), chạy hai container, kiểm health, tải và nạp sẵn mô hình lên GPU để lượt hỏi đầu không phải chờ.
- `pull-models`, `load-models`: tải hoặc nạp lại mô hình, ví dụ sau khi bật lại máy.
- `status`: xem container, mô hình đang nạp và kết quả health.

`deploy/staging/compose.local.yml` bỏ phần GPU và CloudWatch để chạy thử cùng bộ container trên máy thường. Test script triển khai: `bash deploy/staging/tests/run.sh` (Linux, dùng lệnh `docker`, `aws`, `curl`, `git` giả).
