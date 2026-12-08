# 📚 Hệ Thống Quản Lý Tri Thức (KMS - Knowledge Management System)

🌐 **Live Demo (Web đã triển khai):** [https://quanghuy-3110.github.io/He_Thong_QLTT/](https://quanghuy-3110.github.io/He_Thong_QLTT/)

Hệ thống Quản lý Tri thức (**KMS - Hệ Thống QLTT**) là nền tảng web toàn diện theo kiến trúc **Client-Server 3 lớp (3-tier)**, hỗ trợ lưu trữ, tổ chức, phê duyệt, trực quan hóa đồ thị tri thức và khai thác kho học liệu / giáo án thông minh, tích hợp **Trợ lý AI Chatbot sử dụng kiến trúc Graph RAG Hybrid** kết hợp **Vector Search (`pgvector`)** và **Đồ thị Tri thức (Knowledge Graph)**.

---

## 📑 Mục lục
1. [Tính năng nổi bật](#-tính-năng-nổi-bật)
2. [Kiến trúc Tổng thể Hệ thống (3 Tầng Lõi)](#-kiến-trúc-tổng-thể-hệ-thống-3-tầng-lõi)
3. [Kiến trúc AI Chatbot (Graph RAG Hybrid)](#-kiến-trúc-ai-chatbot-graph-rag-hybrid)
   - [Luồng Hỏi Đáp Thời Gian Thực (Streaming SSE & Graph RAG)](#31-luồng-hỏi-đáp-thời-gian-thực-streaming-sse--graph-rag)
   - [Thuật toán Truy xuất Phễu 2 Giai đoạn & BFS Hop Distance (1–3)](#32-thuật-toán-truy-xuất-phễu-2-giai-đoạn--bfs-hop-distance-13)
   - [Bộ Phân Loại Ý Định Truy Vấn (Query Intent Classifier — 6 Chế độ)](#33-bộ-phân-loại-ý-định-truy-vấn-query-intent-classifier--6-chế-độ)
   - [Tối ưu hóa LLM, Thread-Safety & Cơ chế Fallback](#34-tối-ưu-hóa-llm-thread-safety--cơ-chế-fallback)
4. [Lộ trình Xử lý Tài liệu Nền 5 Bước (`bg_processor.py`)](#-lộ-trình-xử-lý-tài-liệu-nền-5-bước-bg_processorpy)
5. [Tầng Bảo mật & Tích hợp Keycloak IAM](#-tầng-bảo-mật--tích-hợp-keycloak-iam)
6. [Tầng Lưu trữ Dữ liệu (`pgvector` & Obsidian Vault)](#-tầng-lưu-trữ-dữ-liệu-pgvector--obsidian-vault)
7. [Sơ đồ Cơ sở dữ liệu (ERD)](#-sơ-đồ-cơ-sở-dữ-liệu-erd)
8. [Công nghệ sử dụng](#-công-nghệ-sử-dụng)
9. [Cấu trúc thư mục dự án](#-cấu-trúc-thư-mục-dự-án)
10. [Hướng dẫn cài đặt & chạy dự án (Local)](#-hướng-dẫn-cài-đặt--chạy-dự-án-local)

---

## ✨ Tính năng nổi bật

- **Quản lý Giáo án & Học liệu (`LessonPlan`):**
  - Tải lên, xem trước và quản lý tài liệu định dạng `.docx`, `.md`.
  - Phân loại theo **Cây thư mục đa cấp (`Directory`: Public / Private)** với mô hình phân quyền đệ quy (*Folder Tree Auth*) và thuộc tính động (`attributes` dạng JSONB).
  - Thuật toán chống trùng lặp tài liệu siêu tốc (dựa trên `difflib.SequenceMatcher`), theo dõi **Lịch sử chỉnh sửa (`LessonPlanEditHistory`)** và đánh giá (`LessonPlanRating`).
- **Quy trình Phê duyệt (`ApprovalRequest`):**
  - Gửi yêu cầu duyệt bài giảng lên thư mục công khai với chế độ duyệt thủ công hoặc tự động (`approval_mode`, `auto_approval_reason`).
- **Mạng lưới Tri thức & Wiki (`ConceptNote` & Obsidian Vault):**
  - Quản lý các khái niệm tri thức (`ConceptNote`), tự động đồng bộ tệp `.md` kèm liên kết chéo WikiLinks (`[[Khái niệm]]`) tương thích **Obsidian**, trực quan hóa trên **Knowledge Graph Canvas 2D** và **Sơ đồ tư duy đối xứng (Mindmap)**.
- **Trợ lý AI Chatbot (Graph RAG Hybrid):**
  - Giao diện **Floating Widget** co giãn linh hoạt (`ChatbotWorkspace.tsx`), hỗ trợ phản hồi thời gian thực (**Streaming SSE**).
  - Tự động phân loại 6 ý định truy vấn, nén ngữ cảnh động giảm **72% token**, đính kèm liên kết trích dẫn thông minh `[Tên đề mục](lesson://<id>?text=<từ_khóa>)` giúp tự động chuyển tab, cuộn mượt và bôi vàng văn bản.
- **Bảo mật & Định danh tập trung (Keycloak IAM):**
  - Tích hợp **OAuth2 ROPC Flow**, xác thực ngoại tuyến **JWKS Caching**, phân quyền tự động (`ADMIN`, `TEACHER`, `USER`) và đồng bộ dữ liệu hai chiều với Keycloak Server.

---

## 🏗️ Kiến trúc Tổng thể Hệ thống (3 Tầng Lõi)

Hệ thống được thiết kế theo mô hình **Client-Server 3 lớp** với 3 phân hệ lõi: **Bảo mật & Tích hợp**, **Xử lý Trí tuệ Nhân tạo (AI)** và **Lưu trữ Dữ liệu**.

![Kiến trúc Tổng thể Hệ thống 3 Tầng Lõi](docs/diagrams/01_architecture.svg)

---

## 🧠 Kiến trúc AI Chatbot (Graph RAG Hybrid)

### 3.1. Luồng Hỏi Đáp Thời Gian Thực (Streaming SSE & Graph RAG)

![Luồng Hỏi Đáp Thời Gian Thực (Streaming SSE & Graph RAG)](docs/diagrams/02_chatbot_rag_sequence.svg)

### 3.2. Thuật toán Truy xuất Phễu 2 Giai đoạn & BFS Hop Distance (1–3)

![Thuật toán Truy xuất Phễu 2 Giai đoạn & BFS Hop Distance](docs/diagrams/03_reranking_bfs_hops.svg)

### 3.3. Bộ Phân Loại Ý Định Truy Vấn (Query Intent Classifier — 6 Chế độ)

Mỗi câu hỏi tại `graph_rag_service.py` được phân luồng tự động thành **2 tầng với 6 chế độ**:

| Tầng | Ý định (`Intent`) | Điều kiện kích hoạt | Chiến lược xây dựng ngữ cảnh | Đầu ra |
| :--- | :--- | :--- | :--- | :--- |
| **Tầng 1** | `GREETING` | Từ khóa chào hỏi | **Bypass RAG** | Lời chào thân thiện, giới thiệu vai trò và gợi ý 3 câu hỏi mẫu. |
| **Tầng 1** | `SYS_INFO` | Hỏi về hệ thống (`kms là gì...`) | **Bypass RAG** | Tóm tắt 4 tính năng nổi bật (Graph RAG, Focus Mode, Thống kê, Trích dẫn nhanh). |
| **Tầng 2** | `FOCUS_QA` | Đang mở chi tiết 1 bài giảng hoặc nhắc tên tài liệu | Giới hạn quét trong bài giảng đang xem, Phễu 2 giai đoạn Top 5 + BFS (Depth 1–3). **Nén context 72%**. | Trả lời bám sát tiến trình sư phạm, kèm link trích dẫn `[Tên đề mục](lesson://<id>?text=<từ_khóa>)`. |
| **Tầng 2** | `STATISTICAL` | Từ khóa: *bao nhiêu, thống kê, tổng số, liệt kê...* | Gọi Backend ORM đếm tổng số và lấy siêu dữ liệu Top 10 bài giảng. | Trả lời tổng số liệu kèm **Bảng Markdown** thống kê chi tiết. |
| **Tầng 2** | `COMPARATIVE` | Từ khóa: *giống nhau, khác nhau, so sánh, đối chiếu...* | Gom thông tin từ các nút khái niệm chung (*Common Concept Tags*) + Top 5 Chunks giữa các bài học. | Bảng đối chiếu mục tiêu, phương pháp, đối tượng và các khái niệm chung trên đồ thị. |
| **Tầng 2** | `GENERAL_KMS` | Hỏi lý thuyết chung hoặc tra cứu tự do | Phễu 2 giai đoạn (Top 20 RRF -> Top 5) + duyệt đồ thị RAG mở rộng. | Trả lời dựa trên CSDL kèm trích dẫn; kích hoạt cảnh báo nếu khái niệm chưa có trong CSDL. |

### 3.4. Tối ưu hóa LLM, Thread-Safety & Cơ chế Fallback
- **Cloud LLM API & Streaming SSE:** Tích hợp trực tiếp Google Gemini (`gemini-1.5-flash`, `gemini-2.0-flash`) và OpenAI/OpenRouter qua luồng **Server-Sent Events (SSE)** cho hiệu ứng gõ chữ tức thì.
- **Nén ngữ cảnh động (Context Compression):** Ở chế độ `FOCUS_QA`, tự động loại bỏ danh mục bài giảng không liên quan, nén ngữ cảnh từ **14.874 ký tự xuống 4.103 ký tự (giảm 72% token)**.
- **Xử lý cắt trang Token an toàn (Truncation Handling):** Kiểm tra tín hiệu `finishReason` tại ngưỡng `maxOutputTokens: 4096` để cảnh báo và gợi ý *"Tiếp tục"* nếu câu trả lời bị ngắt.
- **An toàn đa luồng cho Local LLM (`_gguf_model_lock`):** Dùng `threading.Lock()` trong `llm_runner.py` bao bọc tiến trình suy luận mô hình cục bộ (`Qwen 2.5 3B/7B GGUF`), ngăn chặn xung đột KV-cache ở tầng C-level.
- **Cơ chế Fallback tự động:** Khi gặp lỗi `HTTP 403 Forbidden` hoặc hết quota API Key, `embedding_service.py` tự động chuyển sang bộ sinh vector nội bộ **Deterministic SHA-256 Embedding** (hoạt động offline 100%).

---

## 🔄 Lộ trình Xử lý Tài liệu Nền 5 Bước (`bg_processor.py`)

Khi tải lên giáo án mới, lớp `BackgroundProcessManager` chạy trên luồng riêng biệt thực hiện 5 pha khép kín:

![Lộ trình Xử lý Tài liệu Nền 5 Bước](docs/diagrams/04_bg_pipeline_5_phases.svg)

---

## 🔐 Tầng Bảo mật & Tích hợp Keycloak IAM

- **OAuth2 ROPC Flow:** Người dùng đăng nhập trực tiếp trên giao diện Web KMS; Django Backend đóng vai trò trung gian gọi `/protocol/openid-connect/token` của Keycloak để lấy JWT.
- **Xác thực ngoại tuyến (`KeycloakJWTAuthentication`):** Tự động tải và cache bộ khóa công khai **JWKS** (`/protocol/openid-connect/certs`) để xác minh chữ ký **RS256** cục bộ, loại bỏ độ trễ mạng.
- **Auto-Provisioning & Local Fallback:** Tự động ánh xạ Client Roles (`KMS_ADMIN`, `KMS_TEACHER`) sang quyền nội bộ và tự động chuyển về xác thực CSDL Django nếu Keycloak offline.
- **Đồng bộ hai chiều (Bidirectional Sync):**
  - *Web ➔ Keycloak:* Tạo/sửa/đổi mật khẩu/xóa user trên Web tự động gọi Keycloak Admin API.
  - *Keycloak ➔ Web:* API `sync_keycloak_to_local_db` đồng bộ danh sách người dùng từ Keycloak về PostgreSQL cục bộ.

---

## 🗄️ Tầng Lưu trữ Dữ liệu (`pgvector` & Obsidian Vault)

- **PostgreSQL + `pgvector` (1536 chiều):**
  - **HNSW Index (`chunk_vector_hnsw_idx`):** Cấu hình `m=16`, `ef_construction=64`, toán tử `vector_cosine_ops` trên `DocumentChunk.embedding` giúp tăng tốc tìm kiếm vector tương đồng.
  - **GIN Trigram Index (`lp_title_trgm_idx`, `lp_content_trgm_idx`):** Dùng `gin_trgm_ops` tăng tốc **90%** tìm kiếm mờ (Fuzzy Search) và Full-Text Search.
  - **Tối ưu truy vấn:** Khắc phục lỗi **N+1 Query** bằng `prefetch_related('directories')` và sử dụng **Column Projection** (`.only('id', 'title', 'attributes')`) giúp giảm **95% băng thông** khi tải đồ thị tri thức.
- **Đồng bộ Obsidian Vault & Dọn dẹp Note mồ côi (`Django Signals`):**

![Cơ chế Django Signals dọn dẹp Obsidian Vault](docs/diagrams/05_obsidian_signals_cleanup.svg)

---

## 🗄️ Sơ đồ Cơ sở dữ liệu (ERD)

![Sơ đồ Cơ sở dữ liệu (ERD)](docs/diagrams/06_database_erd.svg)

---

## 🛠️ Công nghệ sử dụng

### Backend (`backend/`)
- **Framework:** Python 3.12+, Django, Django REST Framework (DRF)
- **Cơ sở dữ liệu:** PostgreSQL (Supabase) + Extension `pgvector`
- **Lưu trữ file:** Supabase Storage / Amazon S3 (`django-storages`, `boto3`)
- **Xác thực:** JWT (`PyJWT`), Keycloak IAM (OAuth2 ROPC & JWKS)
- **Xử lý tài liệu & AI:** `python-docx`, `numpy`, `pgvector`, `requests`, Google Gemini API, Local GGUF (`Qwen 2.5`)

### Frontend (`protoc/`)
- **Framework:** React 18, TypeScript, Vite
- **Giao diện & Biểu đồ:** Tailwind CSS, Material UI (`@mui/material`), Radix UI, Ant Design Icons, Recharts
- **Xem tài liệu:** `@cyntler/react-doc-viewer`

---

## 📁 Cấu trúc thư mục dự án

```text
He_Thong_QLTT/
├── backend/                        # Mã nguồn Backend (Django REST Framework)
│   ├── app/                        # Ứng dụng chính
│   │   ├── models.py               # User, LessonPlan, Directory, DocumentChunk, ConceptNote, AIChat...
│   │   ├── views.py                # REST API endpoints & Streaming SSE
│   │   ├── serializers.py          # DRF Serializers
│   │   ├── graph_rag_service.py    # Graph RAG Hybrid, 2-Stage Re-ranking, BFS Hops & Intent Classifier
│   │   ├── embedding_engine.py     # Engine tạo vector embedding (Gemini / SHA-256 Fallback)
│   │   ├── embedding_service.py    # Dịch vụ tìm kiếm & quản lý embedding
│   │   ├── llm_client.py           # Kết nối Cloud LLM API (Gemini / OpenAI / OpenRouter)
│   │   ├── llm_runner.py           # Thực thi Local LLM GGUF với _gguf_model_lock
│   │   ├── bg_processor.py         # BackgroundProcessManager (Lộ trình 5 bước)
│   │   ├── ai_processor.py         # Xử lý AI (tóm tắt, trích xuất thực thể, mindmap)
│   │   ├── docx_parser.py          # Đọc & phân tích file .docx
│   │   ├── md_parser.py            # Đọc & phân tích file .md
│   │   └── keycloak_auth.py        # Xác thực Keycloak IAM (ROPC, JWKS, Bidirectional Sync)
│   ├── kms_core/                   # Cấu hình cốt lõi Django (settings.py, urls.py)
│   ├── requirements.txt            # Danh sách thư viện Python
│   ├── seed.py / seed_advanced.py  # Script khởi tạo dữ liệu mẫu
│   └── .env.example                # Mẫu biến môi trường
├── protoc/                         # Mã nguồn Frontend (React + TypeScript + Vite)
│   ├── src/
│   │   ├── app/
│   │   │   └── components/chatbot/ # Giao diện AI Chatbot (ChatbotWorkspace.tsx, SettingsTab.tsx)
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts              # Cấu hình Vite & Proxy API (/api, /media -> 127.0.0.1:8000)
├── docs/                           # Tài liệu kiến trúc, hướng dẫn & sơ đồ hệ thống
│   ├── diagrams/                   # Sơ đồ SVG (Kiến trúc, Graph RAG, Pipeline, ERD)
│   └── *.md                        # Tài liệu kỹ thuật (ERP, RAG/LLM, Keycloak, Deploy...)
└── README.md                       # Tài liệu tổng quan dự án
```

---

## 🚀 Hướng dẫn cài đặt & chạy dự án (Local)

### 1. Yêu cầu tiên quyết
- **Python** >= 3.10 (khuyên dùng 3.12)
- **Node.js** >= 18 LTS
- **PostgreSQL** >= 14 (có cài extension `pgvector`) hoặc sử dụng **Supabase**

### 2. Cài đặt và chạy Backend
```bash
cd backend

# Tạo và kích hoạt môi trường ảo
python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\activate
# Linux/macOS:
# source venv/bin/activate

# Cài đặt thư viện
pip install -r requirements.txt

# Tạo file .env từ mẫu và cấu hình DATABASE_URL (PostgreSQL/Supabase)
cp .env.example .env

# Chạy migration và khởi động server
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```
*Backend sẽ chạy tại: `http://127.0.0.1:8000` (Health check: `/api/health/`, Admin: `/admin/`).*

### 3. Cài đặt và chạy Frontend
Mở một terminal mới:
```bash
cd protoc

# Cài đặt thư viện
npm install

# Khởi chạy môi trường dev
npm run dev
```
*Frontend sẽ chạy tại: `http://localhost:5173/He_Thong_QLTT/`.*

---

## 📄 Tài liệu tham khảo thêm trong repo
- [Kiến trúc hệ thống ERP / KMS](docs/kien_truc_he_thong_erp.md)
- [Kiến trúc Chatbot RAG chi tiết](docs/kien_truc_chatbot_rag_chi_tiet.md)
- [Tổng quan hệ thống](docs/he_thong.md)
- [Hệ thống RAG & LLM](docs/he_thong_rag_llm.md)
- [Tích hợp Keycloak SSO](docs/keycloak_integration.md)
- [Hướng dẫn cài đặt Supabase Storage](docs/huong_dan_cai_dat_supabase_storage.md)
- [Hướng dẫn deploy GitHub Pages](docs/huong_dan_deploy_github_pages.md)
- [Hướng dẫn deploy miễn phí](docs/huong_dan_deploy_mien_phi.md)
- [Hướng dẫn kết nối server mới](docs/huong_dan_ket_noi_server_moi.md)
