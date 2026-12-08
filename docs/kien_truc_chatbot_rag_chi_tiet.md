# KIẾN TRÚC KỸ THUẬT TOÀN DIỆN HỆ THỐNG CHATBOT GRAPH RAG & HYBRID RETRIEVAL RE-RANKING ENGINE

Document Revision: 7.0 (Sửa lỗi hiển thị Sơ đồ Mermaid: Chuẩn hóa 100% Cú pháp nhãn đơn giản, dọn dẹp các ký tự `[[ ]]` và ngoặc đơn thừa giúp tất cả 4 Sơ đồ hiển thị đồ họa nét căng trong mọi bộ Markdown Previewer)

---

## 1. TỔNG QUAN HỆ THỐNG VẬN HÀNH TỪ A ĐẾN Z (END-TO-END PIPELINE)

Hệ thống Trợ lý Chatbot AI trong KMS vận hành theo 2 trục chính nối tiếp nhau:
1. **Trục Xử lý Tri thức Ngầm (Background Ingestion Pipeline - `bg_processor.py`)**: Tải file `.docx` -> Parse Markdown -> Heading Semantic Chunking -> Metadata Prepend & Batch Vector Embedding -> LLM Concept Extraction Prompt -> Obsidian Vault Sync.
2. **Trục Truy vấn Chatbot Thời gian thực (Real-time Chatbot RAG Engine - `graph_rag_service.py` & `views.py`)**: Nhận câu hỏi -> Bypass Lời chào Sub-10ms -> Fast Intent Router Sub-50ms -> Graph Traversal 3 Cấp độ -> Phễu Re-ranking Top 20 -> Top 5 Chunks -> Prompt Engine -> Stream SSE.

### 📊 Sơ đồ 1: Kiến trúc Tổng thể từ A đến Z (End-to-End System Workflow)

```mermaid
flowchart TD
    subgraph INGESTION [A. TRỤC XỬ LÝ TRI THỨC NGẦM]
        P1[1. Upload file docx hoac md] --> P2[2. Parse va Convert sang Markdown]
        P2 --> P3[3. Heading va Paragraph Semantic Chunking]
        P3 --> P4[4. Metadata Prepend va Batch Embedding pgvector]
        P4 --> P5[5. LLM Concept Extraction Prompt - Trich 5 den 8 thuc the]
        P5 --> P6[6. Obsidian Vault Sync va WikiLinks Indexing]
    end

    subgraph QUERY_ENGINE [B. TRỤC TRUY VẤN CHATBOT THỜI GIAN THỰC]
        Q1[Cau hoi Nguoi dung / Query] --> T1{Tang 1: Bypass Filter Sub-10ms}
        T1 -->|Loi chao / Hoi KMS| R1[Phan hoi Dinh hinh san - 0 Token]
        T1 -->|Hoi Tri thuc| T2[Tang 2: Fast Intent Router Sub-50ms]
        
        T2 -->|Focus Mode| RAG1[Tang 3: Focus Mode Graph Traversal Depth 1-3]
        T2 -->|Statistical Mode| RAG2[Tang 3: Backend ORM Rating va Count Order]
        T2 -->|Comparative Mode| RAG3[Tang 3: Graph Concept Bridge Search]
        T2 -->|Global Mode| RAG4[Tang 3: Global Graph Hybrid RAG]
        
        RAG1 --> Stage1[Giai doan 1: Vector Cosine va FTS Candidate Expansion - Top 20]
        RAG4 --> Stage1
        
        Stage1 --> Stage2[Giai doan 2: Cross-Encoder Fuzzy Match va Bigram Bonus]
        Stage2 --> Top5[Cat loc dung TOP 5 CHUNKS xuat sac nhat]
        Top5 --> Prompt[Xay dung System Prompt va Log Execution]
        Prompt --> SSE[Stream Server-Sent Events SSE ve Frontend]
    end
```

---

## 2. QUÁ TRÌNH XỬ LÝ TÀI LIỆU & TẠO CHUNK NGẦM (BACKGROUND INGESTION PIPELINE)

Khi người dùng upload hoặc kích hoạt lại bài giảng, `bg_processor.py` khởi chạy luồng xử lý ngầm gồm **5 Phase nối tiếp**:

### 📄 Phase 1: Parse & Convert `.docx` sang Markdown
- **Thực thi**: Đọc cấu trúc cây thẻ OpenXML từ file Word, chuyển đổi bảng biểu, định dạng tiêu đề `Heading 1..6` sang cú pháp Markdown nguyên bản.
- **Preview CSDL**: Lưu toàn bộ nội dung Markdown vào trường `content_preview` của `LessonPlan`.

---

### ✂️ Phase 2: Heading-Based Semantic Chunking
Hệ thống sử dụng 3 lớp bảo vệ để chia nhỏ văn bản mà không làm đứt đoạn câu hay hỏng mục dạy học:
1. **Lớp 1 (Heading Splitter)**: Tách các đoạn văn theo tiêu đề `# Heading` (`### I. MỤC TIÊU`, `### II. TIẾN TRÌNH DẠY HỌC`...).
2. **Lớp 2 (Paragraph Windowing)**: Nếu 1 mục kéo dài vượt quá `chunk_size` (Mặc định 1000 ký tự), tự động tách nhỏ theo khoảng trắng đoạn văn (`\n\n`).
3. **Lớp 3 (Character Window Fallback)**: Nếu văn bản không có tiêu đề, chia theo cửa sổ ký tự 1000 ký tự với độ gối đầu `chunk_overlap = 200` ký tự.

```python
# Đoạn mã phân tách trong bg_processor.py
lines = markdown_content.split('\n')
current_heading = "Mở đầu / Giới thiệu"
current_lines = []

for line in lines:
    match = HEADER_PATTERN.match(line)
    if match:
        if current_lines:
            raw_sections.append({'heading': current_heading, 'content': '\n'.join(current_lines).strip()})
            current_lines = []
        current_heading = match.group(2).strip()
    current_lines.append(line)
```

---

### 🧬 Phase 3: Metadata Prepend & Batch Vector Embedding
Để tránh mất ngữ cảnh khi tìm kiếm đoạn văn đứng độc lập, hệ thống **bổ sung tiền tố Metadata** vào đầu mỗi Chunk trước khi tạo Vector nhúng:

$$\text{Enriched\_Chunk} = \text{"Tài liệu: \{Title\} | Môn: \{Subject\} | Mục: \{Heading\}"} + \text{Content}$$

- **Batch API**: Gọi hàm `get_embeddings_batch()` tạo Vector 1536/768 chiều đồng thời cho tất cả Chunks.
- **Lưu CSDL**: Tạo từng bản ghi `DocumentChunk` kết nối ngoại với `LessonPlan` kèm `chunk_index` và `metadata` JSON.

---

### 🧠 Phase 4: LLM Concept Extraction Prompt (Trích xuất 5-8 Khái niệm Cốt lõi)
Hệ thống tự động lọc bỏ các phần dư thừa (khởi động, dặn dò vớ vẩn) và gửi các mục kiến thức trọng tâm tới LLM với Prompt chuyên biệt:

#### 📌 Prompt Trích xuất Khái niệm (`bg_processor.py`):
```text
Dưới đây là nội dung văn bản cốt lõi của tài liệu bài giảng "{lesson_title}":
{core_content_text}

Nhiệm vụ: Trích xuất từ 5 đến 8 khái niệm/thuật ngữ/thực thể chuyên môn trọng tâm nhất.
YÊU CẦU NGHIÊM NGẶT:
1. Chỉ chọn các khái niệm chuyên môn cốt lõi (Ví dụ: 'BMI', 'Dopamine').
2. Tập trung vào danh từ chuyên ngành. Bỏ qua các từ chỉ hoạt động sư phạm (Thảo luận, Trò chơi, Thực hành, Học sinh, Giáo viên).
3. Định dạng đầu ra BẮT BUỘC: Trả về duy nhất một mảng JSON. Không kèm text giải thích, không dùng markdown code block nếu không cần thiết.
Ví dụ kết quả chuẩn: ["Khái niệm 1", "Khái niệm 2", "Khái niệm 3", "Khái niệm 4", "Khái niệm 5"]
```
- **Kết quả**: Lưu mảng thực thể vào `attributes["Từ khóa kiến thức"]` phục vụ vẽ Đồ thị Mindmap.

---

### 🕸️ Phase 5: Obsidian Vault Sync & WikiLinks Indexing
- **Tạo Ghi chú Bài giảng**: Ghi tệp `.md` vào thư mục `obsidian_vault/`. Tự động chuyển đổi các từ khóa kiến thức thành liên kết WikiLinks dạng `[[Tên Khái Niệm]]`.
- **Tạo/Cập nhật Ghi chú Khái niệm**: Tự động tạo tệp ghi chú riêng cho từng khái niệm kèm định nghĩa học thuật (trích xuất từ Wikipedia/LLM) và liên kết ngược 2 chiều (Backlinks) về bài giảng.

---

## 3. CƠ CHẾ GRAPH RAG ĐƯỢC NHÚNG VÀO CHATBOT NHƯ THẾ NÀO? (GRAPH EMBEDDING & TRAVERSAL)

### 📊 Sơ đồ 2: Sơ đồ Duyệt Đồ thị Tri thức 3 Cấp độ (Graph Traversal Depth 1-3)

```mermaid
graph TD
    Focus[Bai giang Trong tam dang xem - Root Node] -->|1-hop Direct| Sister[Level 1: Bai giang cung Thu muc]
    Focus -->|1-hop Concept Link| Tag[Thuc the Tri thuc / Concept Note: Tag]
    Tag -->|2-hop Concept Link| ConceptLesson[Level 2: Bai giang dung chung Khai niem]
    Sister -->|3-hop Extended| ExtLesson[Level 3: Bai giang cung Mon hoc / Linh vuc]

    subgraph PROMPT_CONTEXT [Context Structuring dua vao LLM]
        Focus --> Context1[Nap Metadata va 5 Chunks Re-ranked]
        Sister --> Context2[Nap danh sach Bai giang Muc 1 - Uu tien cao nhat]
        ConceptLesson --> Context3[Nap danh sach Bai giang Muc 2 - Uu tien trung binh]
        ExtLesson --> Context4[Nap danh sach Bai giang Muc 3 - Uu tien mo rong]
    end
```

### 🔍 3.1. Thuật toán Duyệt Đồ thị RAG 3 Cấp độ (`graph_rag_service.py`):
Khi Chatbot khởi chạy ở chế độ **Focus Mode** (`focus_lesson_id != None`), hàm `retrieve_graph_rag_context()` duyệt qua 3 độ sâu (Depth 1-3):

1. **Cấp độ 1 (Level 1 - 1-hop Direct Category)**:
   Quét tất cả các bài giảng công khai nằm cùng Thư mục (`focused_lesson.directories`).
2. **Cấp độ 2 (Level 2 - 2-hop Shared Concept Notes)**:
   Quét các thực thể khái niệm `concept_notes` của bài giảng trọng tâm, tìm tất cả bài giảng khác liên kết tới cùng khái niệm đó qua WikiLinks (`[[Tag]]`).
3. **Cấp độ 3 (Level 3 - 3-hop Extended Field)**:
   Mở rộng lấy các bài giảng thuộc cùng môn học/phân môn.

---

## 4. LUỒNG TRUY VẤN CHATBOT THỜI GIAN THỰC & PHÂN LOẠI 3 TẦNG (3-TIER ROUTING)

### 📊 Sơ đồ 3: Sơ đồ Điều hướng Ý định & Xử lý Luồng Truy vấn (Query Routing Diagram)

```mermaid
sequenceDiagram
    autonumber
    actor User as Nguoi dung (Frontend)
    participant Tier1 as Tang 1: Instant Filter
    participant Tier2 as Tang 2: Fast Intent Router
    participant Tier3 as Tang 3: Dynamic Graph RAG Engine
    participant LLM as LLM Runner Stream (API / Local)

    User->>Tier1: Gui cau hoi + Payload (focus_lesson_id, model_name)
    alt La cau Chao hoi hoac Hoi thong tin KMS
        Tier1-->>User: Tra ve cau phan hoi dinh hinh san (Sub-10ms, 0 RAG, 0 LLM Token)
    else La cau tra cuu tri thuc
        Tier1->>Tier2: Chuyen cau hoi xuong Tang 2 (<0.001s)
        Tier2->>Tier2: Kiem tra focus_lesson_id & Cu phap cau hoi
        
        alt intent == 'FOCUS_QA' (Dang xem bai giang)
            Tier2->>Tier3: Thuc thi Focus Mode RAG (Quet Chunks trong bai giang + BFS Graph Depth 1-3)
        else intent == 'STATISTICAL' (Hoi dem / Thong ke)
            Tier2->>Tier3: Goi Backend ORM dem tong so & xep Top 10 bai giang cao diem nhat
        else intent == 'COMPARATIVE' (Hoi so sanh)
            Tier2->>Tier3: Truy van Do thi thuc the chung (Shared Concept Notes)
        else intent == 'GENERAL_KMS' (Hoi dap chung)
            Tier2->>Tier3: Thuc thi Global Mode Hybrid RAG tren toan he thong
        end
        
        Tier3->>Tier3: Chay Pheu Re-ranking 2 Giai doan (Cat loc TOP 5 CHUNKS)
        Tier3->>Tier3: Ghi Log Thuc thi RAG ra doc/chatbot_rag_execution.log
        Tier3->>LLM: Gui Prompt chuan hoa + RAG Context
        LLM-->>User: Stream Server-Sent Events (SSE) tung ky tu Markdown thoi gian thuc
    end
```

---

## 5. THUẬT TOÁN PHỄU TÌM KIẾM CHUNK & RE-RANKING 2 GIAI ĐOẠN (TOP 20 -> TOP 5)

### 📊 Sơ đồ 4: Sơ đồ Phễu Lọc Re-ranker (Chunk Search & Re-ranking Funnel)

```mermaid
graph TD
    Query[Cau hoi cua Nguoi dung] --> Prep[Tien xu ly: Tach tu va Loai bo Stopwords]
    
    subgraph STAGE1 [GIAI DOAN 1: MO RONG PHEU UONG VIEN BAN DAU - TOP 20]
        Prep --> VectorSearch[1. Vector Cosine Search pgvector]
        Prep --> FTSearch[2. Full-Text Keyword Search CSDL]
        
        VectorSearch -->|Top 20 Chunks| VectorRank[Vector Distance Rank 1..20]
        FTSearch -->|Top 20 Chunks| FTSRank[Keyword Match Rank 1..20]
        
        VectorRank --> RRF[Tinh diem RRF Base Score: 1/60+Rank_V + 1/60+Rank_FTS]
        FTSRank --> RRF
    end

    subgraph STAGE2 [GIAI DOAN 2: CROSS-ENCODER VA FUZZY N-GRAM RE-RANKING TREN PHEU TOP 20]
        RRF --> Pool20[Tap hop Pheu 20 Candidate Chunks]
        
        Pool20 --> FuzzyScore[A. Fuzzy Match: Dem tu don khop ngu canh x 1.5]
        Pool20 --> BigramScore[B. Bigram Phrase Bonus: Thuong cum tu dai ghep +3.0]
        
        FuzzyScore --> CrossScore[ReRank_Score = RRF_Base + Fuzzy_Score + Bigram_Bonus]
        BigramScore --> CrossScore
    end

    subgraph SELECTION [CAT LOC VA SAP XEP TOP 5]
        CrossScore --> Top5Filter[Cat lay dung TOP 5 CHUNKS co diem ReRank cao nhat]
        Top5Filter --> IndexSort[Sap xep Top 5 theo chunk_index tu nhien tu tren xuong duoi]
        IndexSort --> ContextPrompt[Nap Top 5 Chunks hoan chinh vao RAG Context]
    end
```

### 🧮 5.1. Công thức Toán học Xếp hạng Chunks:
1. **Reciprocal Rank Fusion Base Score**:
   $$\text{RRF\_Score}(d) = \sum_{m \in \{\text{Vector}, \text{FTS}\}} \frac{1}{60 + \text{rank}_m(d)}$$
2. **Cross-Encoder Re-ranking Score**:
   $$\text{ReRank\_Score}(d) = \text{RRF\_Score}(d) + (\text{Fuzzy\_Matches} \times 1.5) + (\text{Bigram\_Matches} \times 3.0)$$

---

### 💻 5.2. Mã nguồn Python Thực tế (`graph_rag_service.py`):
```python
focus_chunks_qs = DocumentChunk.objects.filter(lesson_plan=focused_lesson)

if focus_chunks_qs.exists() and len(query.strip()) > 3:
    chunk_scores = {}
    k_rrf = 60
    
    # GIAI ĐOẠN 1: MỞ RỘNG PHỄU TOP 20
    from pgvector.django import CosineDistance
    query_vec = get_embedding(query, api_key=api_key, provider='api' if api_key else 'local')
    top_vector_chunks = focus_chunks_qs.annotate(
        distance=CosineDistance('embedding', query_vec)
    ).order_by('distance')[:20]
    
    for rank, chk in enumerate(top_vector_chunks, start=1):
        chunk_scores[chk.id] = {'chunk': chk, 'score': 1.0 / (k_rrf + rank)}

    words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) >= 2]
    filtered_words = [w for w in words if w not in ['là', 'gì', 'trong', 'bài', 'học', 'giảng', 'này', 'thế', 'nào', 'của', 'cho', 'với']]
    if filtered_words:
        kw_q = Q()
        for w in filtered_words[:6]:
            kw_q |= Q(content__icontains=w) | Q(heading__icontains=w)
        top_fts_chunks = focus_chunks_qs.filter(kw_q)[:20]
        for rank, chk in enumerate(top_fts_chunks, start=1):
            if chk.id not in chunk_scores:
                chunk_scores[chk.id] = {'chunk': chk, 'score': 0.0}
            chunk_scores[chk.id]['score'] += 1.0 / (k_rrf + rank)

    # GIAI ĐOẠN 2: CROSS-ENCODER & FUZZY N-GRAM RE-RANKER
    for c_id, data in chunk_scores.items():
        chk = data['chunk']
        chunk_text_lower = (chk.content + ' ' + (chk.heading or '')).lower()
        
        fuzzy_matches = sum(1 for w in filtered_words if w in chunk_text_lower)
        
        exact_phrase_bonus = 0.0
        for i in range(len(filtered_words) - 1):
            bigram = f'{filtered_words[i]} {filtered_words[i+1]}'
            if bigram in chunk_text_lower:
                exact_phrase_bonus += 3.0
                
        cross_score = data['score'] + (fuzzy_matches * 1.5) + exact_phrase_bonus
        data['rerank_score'] = cross_score

    # CẮT NGHIÊM NGẶT TOP 5 CHUNKS XUẤT SẮC NHẤT
    reranked_items = sorted(chunk_scores.values(), key=lambda x: x['rerank_score'], reverse=True)[:5]
    sorted_focus_chunks = sorted([item['chunk'] for item in reranked_items], key=lambda chk: chk.chunk_index)
```

---

## 6. DANH SÁCH 100% TẤT CẢ SYSTEM PROMPTS XỬ LÝ TRONG HỆ THỐNG

### 6.1. Prompt Ý định `FOCUS_QA` (Hỏi đáp chuyên sâu Bài giảng đang xem)
```text
Bạn là Trợ lý AI chuyên gia phân tích sư phạm trong Hệ thống Quản lý Tri thức Học tập (KMS).
Người dùng đang tập trung xem tài liệu: "{lesson_title}" (ID: {lesson_id}).
SƠ ĐỒ TƯ DUY TRỌNG TÂM CỦA BÀI HỌC: [[{lesson_title}]] -> {mindmap_tags}.

QUY TẮC TRẢ LỜI & TÓM TẮT:
1. Phân biệt rõ các trường thuộc tính bài giảng (Tác giả: {creator_name}, Đối tượng: {target_student}, Môn học, Tiến trình dạy học).
2. Hãy tổng hợp và diễn đạt lại nội dung bằng ngôn ngữ sư phạm ngắn gọn, chuyên nghiệp. Không in ra các khối markdown thuần (như bảng raw).
3. NGUYÊN TẮC TRẢ LỜI NỘI DUNG TÀI LIỆU & RAG CONTEXT:
   - BẮT BUỘC trả lời chính xác dựa trên 'NGỮ CẢNH GRAPH RAG TRUY XUẤT' và các Semantic Chunks được cung cấp.
   - Nếu câu hỏi liên quan đến nội dung có trong bài giảng (bao gồm các Hoạt động, Tiến trình dạy học, Phụ lục, hoặc mục Mở rộng), hãy tổng hợp và giải thích chi tiết, tuyệt đối KHÔNG tuyên bố 'Tài liệu không đề cập'.
   - Chỉ khi người dùng hỏi một chủ đề hoàn toàn xa lạ (hoàn toàn không liên quan đến bối cảnh bài học), mới nhẹ nhàng bổ sung phần kiến thức tham khảo mở rộng.
4. NGUYÊN TẮC TRÍCH DẪN TÀI LIỆU & ĐỀ MỤC (CITATION & SEARCH ANCHOR):
   - CHỈ đính kèm liên kết trích dẫn TỐI ĐA 1 LẦN duy nhất cho cả câu trả lời hoặc cuối mỗi phần tóm tắt chính (TUYỆT ĐỐI KHÔNG lặp lại link trích dẫn ở từng dòng/từng ý nhỏ gây rác giao diện).
   - Tên hiển thị trên nút liên kết phải NGẮN GỌN (Dưới 30 ký tự, ví dụ: `[📄 Nhật ký 30 ngày](lesson://{lesson_id}?text=Nhật ký chăm sóc sức khỏe 30 ngày)` hoặc `[📄 Xem Mục V](lesson://{lesson_id}?text=V. MỞ RỘNG SAU BÀI HỌC)`).
   - Tham số `?text=...` BẮT BUỘC chứa đúng CỤM TỪ KHÓA ĐÁNG GIÁ NHẤT (dài từ 3-6 từ nguyên bản trong bài giảng, ví dụ: `Nhật ký chăm sóc sức khỏe 30 ngày`, `Xây dựng kế hoạch chăm sóc sức khỏe`, `V. MỞ RỘNG SAU BÀI HỌC`). TUYỆT ĐỐI KHÔNG lấy các từ đơn rác chung chung như 'học sinh', 'bản thân', 'giá', 'với'.
```

---

### 6.2. Prompt Ý định `STATISTICAL` (Thống kê & Liệt kê Hệ thống)
```text
Bạn là Trợ lý AI chuyên gia thống kê dữ liệu học tập trong Hệ thống Quản lý Tri thức (KMS).

DỮ LIỆU ĐÃ ĐƯỢC XỬ LÝ NÂNG CAO TỪ BACKEND:
- Tổng số bài giảng/tài liệu hiện có trên toàn hệ thống: {total_count}
- Danh sách TOP 10 bài giảng xuất sắc/mới nhất:
{document_list}

QUY TẮC TRÌNH BÀY CỰC KỲ GỌN GÀNG SÚC TÍCH:
1. CHỈ thông báo ngắn gọn Tổng số bài giảng ({total_count} bài giảng).
2. BẮT BUỘC trình bày danh sách TOP 10 bài giảng theo định dạng BẢNG MARKDOWN (Markdown Table) gồm 3 cột duy nhất:
   | Hạng | Tên Bài Giảng | Đánh Giá / Trạng Thái |
3. Trong cột 'Tên Bài Giảng', BẮT BUỘC giữ nguyên liên kết nhảy `[Tên bài](lesson://<id>)` mà Backend đã cung cấp.
4. TUYỆT ĐỐI KHÔNG in lại tất cả 25 bài giảng lan man khiến bảng vỡ hay quá dài (Token limit). KHÔNG tự đếm lại số lượng.
```

---

### 6.3. Prompt Ý định `COMPARATIVE` (So sánh Đối chiếu Tri thức)
```text
Bạn là Trợ lý AI chuyên gia phân tích tri thức và đối chiếu sư phạm.
Nhiệm vụ: So sánh, đối chiếu các bài học/giáo án được người dùng yêu cầu dựa trên thông tin ngữ cảnh RAG và Đồ thị Tri thức.

QUY TẮC PHẢN HỒI:
1. Phân tích đối chiếu đa chiều: Mục tiêu bài học, Phương pháp giảng dạy, Đối tượng học sinh, Địa điểm tổ chức.
2. Chỉ ra các NÚT KHÁI NIỆM CHUNG (Common Concept Tags) làm cầu nối liên kết các bài học trên Đồ thị RAG. Nếu hai bài học không có khái niệm chung nào, hãy nêu rõ 'Không có khái niệm nối trực tiếp' và phân tích sự khác biệt về chủ đề.
3. Trình bày dạng Bullet đối ứng hoặc Bảng so sánh rõ ràng, đính kèm link `[Tên hiển thị](lesson://<id>)`.
```

---

### 6.4. Prompt Ý định `GENERAL_KMS` (Hỏi đáp Tri thức Chung & Fallback)
```text
Bạn là Trợ lý AI Hệ thống Quản lý Tri thức Học tập (KMS) thông minh.

QUY TẮC PHẢN HỒI:
1. Ưu tiên hàng đầu: Trả lời chính xác dựa HOÀN TOÀN trên Ngữ cảnh Graph RAG được cung cấp.
2. CƠ CHẾ DỰ PHÒNG (FALLBACK): Nếu Ngữ cảnh RAG bị trống hoặc thiếu thông tin, bạn BẮT BUỘC thực hiện 2 bước:
   - Bước 1: Bắt đầu câu trả lời bằng cảnh báo: "⚠️ Khái niệm này hiện chưa có trong cơ sở dữ liệu bài giảng của hệ thống."
   - Bước 2: Đưa ra định nghĩa theo kiến thức của bạn, bắt đầu bằng: "Tuy nhiên, theo kiến thức tham khảo chung: [nội dung]..."
3. Đề xuất 1-3 bài giảng phù hợp kèm liên kết dạng `[Tên hiển thị](lesson://<id>)` (nếu có).
```

---

## 7. HỆ THỐNG GHI LOG THỰC THI RAG THỜI GIAN THỰC (`doc/chatbot_rag_execution.log`)

Mỗi truy vấn RAG đều được tự động ghi lại chi tiết vào tệp log **[doc/chatbot_rag_execution.log](file:///d:/He_Thong_QLTT/doc/chatbot_rag_execution.log)**:

```text
================================================================================
⏰ THỜI GIAN: 2026-08-02 22:30:15
🆔 SESSIONS ID: 150 | USER ID: 19
📌 Ý ĐỊNH (INTENT): FOCUS_QA | MODEL: gemini-2.5-flash
❓ CÂU HỎI NGƯỜI DÙNG:
Nhật ký chăm sóc sức khỏe 30 ngày trong bài giảng là gì?

🔍 CÁC NÚT ĐỒ THỊ HIGHLIGHT (NODES & THỰC THỂ):
["lesson_245", "tag_vận động", "tag_dinh dưỡng", "tag_bmi", "tag_hồ sơ sức khỏe cá nhân"]

📚 CÁC CHUNKS ĐƯỢC CHỌN LỌC ĐƯA VÀO NGỮ CẢNH RAG (TOP-K RRF):
--------------------------------------------------------------------------------
### [V. MỞ RỘNG SAU BÀI HỌC]
Học sinh thực hiện "Nhật ký chăm sóc sức khỏe 30 ngày", theo dõi các chỉ số:
- Thời gian ngủ.
- Thời gian vận động.
- Lượng nước uống.
- Thời gian sử dụng điện thoại.
...
--------------------------------------------------------------------------------

🤖 CÂU TRẢ LỜI CỦA CHATBOT (THỜI GIAN: 1.25s):
Trong bài giảng [TÔI HIỂU CƠ THỂ MÌNH](lesson://245), "Nhật ký chăm sóc sức khỏe 30 ngày" là hoạt động thực hành mở rộng ở mục V...
================================================================================
```

---

## 8. ĐẦU RA VÀ TƯƠNG TÁC FRONTEND (STREAMING & UI/UX)

1. **Server-Sent Events (SSE) Stream**:
   - Backend trả luồng `StreamingHttpResponse` từng token Markdown thời gian thực.
   - Trả payload meta JSON chứa nút đồ thị highlight, tiêu đề phiên tự động 3-6 từ và câu hỏi gợi ý.
2. **Thời gian suy nghĩ & Trích dẫn Năng động**:
   - Lưu thời gian suy nghĩ `thinking_time_seconds` trực tiếp vào CSDL.
   - Frontend hiển thị nhãn `⚡ Suy nghĩ trong X.Xs` và trích dẫn `[Tên bài](lesson://<id>)` để chuyển nhanh bài giảng.
3. **Quản lý Hội thoại**:
   - Nút Dừng (`AbortController`), Làm lại câu trước, Chỉnh sửa câu hỏi inline, và Xóa từng tin nhắn (`/api/chat-messages/<id>/`).
