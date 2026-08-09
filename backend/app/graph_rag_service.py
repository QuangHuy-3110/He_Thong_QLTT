from django.db.models import Q
from django.core.cache import cache
from .models import LessonPlan, Directory, User, DocumentChunk, remove_vietnamese_accents
from .embedding_service import get_embedding
import re

# Pre-compiled Regex Patterns for Performance
INVALID_FILE_CHARS = re.compile(r'[\/:*?"<>|\r\n\t]')
YAML_PATTERN = re.compile(r'^---\n.+?\n---\n*', re.DOTALL)
WORD_PATTERN = re.compile(r'\w+')
CODE_BLOCK_START = re.compile(r"^```(?:json)?\n")
CODE_BLOCK_END = re.compile(r"\n```$")

class GraphCacheManager:
    CACHE_KEY_PREFIX = "kms_knowledge_graph"

    @classmethod
    def get_cache_key(cls, user_id=None):
        if not user_id:
            return f"{cls.CACHE_KEY_PREFIX}_public"
        try:
            user = User.objects.get(id=user_id)
            if user.role == 'ADMIN':
                return f"{cls.CACHE_KEY_PREFIX}_admin"
            else:
                return f"{cls.CACHE_KEY_PREFIX}_user_{user_id}"
        except Exception:
            return f"{cls.CACHE_KEY_PREFIX}_public"

    @classmethod
    def get_graph(cls, user_id=None):
        key = cls.get_cache_key(user_id)
        return cache.get(key)

    @classmethod
    def set_graph(cls, graph_data, user_id=None):
        key = cls.get_cache_key(user_id)
        cache.set(key, graph_data, timeout=86400)

    @classmethod
    def invalidate_all(cls):
        cache.clear()

    @classmethod
    def invalidate_cache(cls, user_id=None):
        cache.clear()

def build_virtual_knowledge_graph(user_id=None, focus_lesson_id=None, hop_depth=2):
    """
    Xây dựng toàn bộ Đồ thị Tri thức dưới dạng danh sách Nodes và Edges.
    - Nếu focus_lesson_id được truyền vào: Trả về đồ thị sơ đồ tư duy (mindmap) của riêng tài liệu đó theo hop_depth.
    - Nếu không: Trả về toàn bộ đồ thị tri thức hệ thống.
    """
    # Nếu đang ở chế độ focus bài giảng, lấy đồ thị đầy đủ của user (từ cache nếu có) rồi chạy BFS
    if focus_lesson_id:
        full_graph = build_virtual_knowledge_graph(user_id=user_id)
        nodes = full_graph.get("nodes", [])
        edges = full_graph.get("edges", [])
        
        target_id = f"lesson_{focus_lesson_id}"
        # Đảm bảo bài giảng focus tồn tại
        if not any(n["id"] == target_id for n in nodes):
            return {"nodes": [], "edges": []}
            
        visited = {target_id}
        for _ in range(hop_depth):
            next_nodes = set()
            for edge in edges:
                if edge["source"] in visited:
                    next_nodes.add(edge["target"])
                if edge["target"] in visited:
                    next_nodes.add(edge["source"])
            visited.update(next_nodes)
            
        filtered_nodes = []
        for node in nodes:
            if node["id"] in visited:
                node_copy = dict(node)
                if node["id"] == target_id:
                    node_copy["val"] = 35 # Nút trung tâm nổi bật nhất
                    node_copy["details"] = f"Tài liệu trọng tâm | " + node_copy.get("details", "")
                filtered_nodes.append(node_copy)
                
        filtered_edges = [edge for edge in edges if edge["source"] in visited and edge["target"] in visited]
        return {"nodes": filtered_nodes, "edges": filtered_edges}

    # Nếu truy vấn toàn bộ đồ thị, thử lấy từ cache trước
    cached_graph = GraphCacheManager.get_graph(user_id)
    if cached_graph is not None:
        return cached_graph

    nodes = []
    edges = []
    
    # 1. Thu thập Nodes Thư mục
    dirs = Directory.objects.all()
    for d in dirs:
        nodes.append({
            "id": f"dir_{d.id}",
            "label": d.name,
            "type": "directory",
            "val": 20,
            "color": "#3b82f6", # Blue
            "details": f"Thư mục {'Công khai' if d.is_public else 'Cá nhân'}"
        })
        if d.parent:
            edges.append({
                "source": f"dir_{d.parent.id}",
                "target": f"dir_{d.id}",
                "type": "SUB_DIR",
                "color": "#93c5fd"
            })

    # 2. Thu thập Nodes Giáo án (Bài giảng)
    lps = LessonPlan.objects.only('id', 'title', 'attributes').prefetch_related('directories')
    if user_id:
        try:
            req_user = User.objects.get(id=user_id)
            if req_user.role != 'ADMIN':
                lps = lps.filter(Q(status='PUBLISHED') | Q(creator=req_user))
        except (User.DoesNotExist, ValueError, TypeError):
            lps = lps.filter(status='PUBLISHED')
    else:
        lps = lps.filter(status='PUBLISHED')
        
    tags_seen = set()
    
    for lp in lps:
        nodes.append({
            "id": f"lesson_{lp.id}",
            "label": lp.title,
            "type": "lesson",
            "val": 25,
            "color": "#f59e0b", # Amber
            "details": f"Môn: {lp.attributes.get('Môn học', 'Chưa rõ')} | Lớp: {', '.join(lp.attributes.get('lop', [])) if isinstance(lp.attributes.get('lop'), list) else lp.attributes.get('lop', 'Chưa rõ')}"
        })
        
        for d in lp.directories.all():
            edges.append({
                "source": f"dir_{d.id}",
                "target": f"lesson_{lp.id}",
                "type": "CONTAINS_FILE",
                "color": "#fcd34d"
            })
            
        raw_tags = lp.attributes.get("Từ khóa kiến thức", []) or lp.attributes.get("knowledge_tags", [])
        if isinstance(raw_tags, str):
            raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
            
        if not raw_tags:
            keywords = ["trải nghiệm", "hướng nghiệp", "kỹ năng", "tự học", "hợp tác", "môi trường", "xã hội", "bản thân", "dinh dưỡng", "sinh học", "công nghệ"]
            for kw in keywords:
                if kw in lp.title.lower():
                    raw_tags.append(kw.title())
                    
        for tag in raw_tags:
            tag_slug = tag.strip().lower()
            if not tag_slug:
                continue
            if tag_slug not in tags_seen:
                tags_seen.add(tag_slug)
                
                sanitized_tag = re.sub(r'[^a-zA-Z0-9_\-]', '', remove_vietnamese_accents(tag_slug).replace(' ', '_'))
                concept_cache_key = f"concept_desc_{sanitized_tag}"
                details = cache.get(concept_cache_key)
                if details is None:
                    details = "Khái niệm kiến thức / Chủ đề"
                    try:
                        from .models import ConceptNote
                        concept_db = ConceptNote.objects.filter(name__iexact=tag.strip()).first()
                        if concept_db and concept_db.description and concept_db.description.strip():
                            # Lấy nội dung định nghĩa không dính YAML hay tiêu đề
                            lines = [l.strip() for l in concept_db.description.splitlines() if l.strip() and not l.strip().startswith('---') and not l.strip().startswith('#') and not l.strip().startswith('type:') and not l.strip().startswith('name:') and not l.strip().startswith('subject:') and not l.strip().startswith('-') and not l.strip().startswith('*')]
                            if lines:
                                details = ' '.join(lines)
                            else:
                                details = concept_db.description.strip()
                    except Exception as db_err:
                        print(f"[Graph Concept DB] Error reading ConceptNote: {db_err}")
                    cache.set(concept_cache_key, details, timeout=86400)

                nodes.append({
                    "id": f"tag_{tag_slug}",
                    "label": tag.strip(),
                    "type": "tag",
                    "val": 12,
                    "color": "#8b5cf6", # Purple
                    "details": details
                })
            edges.append({
                "source": f"lesson_{lp.id}",
                "target": f"tag_{tag_slug}",
                "type": "HAS_TAG",
                "color": "#c084fc"
            })
            
    graph_data = {"nodes": nodes, "edges": edges}
    GraphCacheManager.set_graph(graph_data, user_id)
    return graph_data


def retrieve_graph_rag_context(query, user_id=None, focus_lesson_id=None, depth=2, api_key=None):
    """
    Hàm truy xuất Hybrid Search kết hợp:
      - Vector Search trên pgvector (hoặc Keyword Search dự phòng).
      - Graph Traversal (1-hop / 2-hop) từ các nút kết quả.
      - Chế độ tập trung vào tài liệu chi tiết (focus_lesson_id) nếu được chỉ định.
    Trả về:
      - context: Chuỗi văn bản để đưa vào prompt cho LLM.
      - retrieved_graph: Tập hợp con của đồ thị (Nodes & Edges liên quan) để Frontend highlight.
      - suggested_questions: Mảng các câu hỏi gợi ý phù hợp ngữ cảnh.
    """
    retrieved_node_ids = set()
    retrieved_chunks = []
    focused_lesson = None
    sister_lessons = []
    
    # --- CHẾ ĐỘ 1: TẬP TRUNG TÀI LIỆU CHỈ ĐỊNH (FOCUS MODE) VỚI ĐỘ SÂU ĐỒ THỊ 1-3 (ƯU TIÊN GIẢM DẦN) ---
    if focus_lesson_id:
        try:
            focused_lesson = LessonPlan.objects.get(id=focus_lesson_id)
            retrieved_node_ids.add(f"lesson_{focused_lesson.id}")
            
            # Lấy các thư mục chứa bài giảng
            for d in focused_lesson.directories.all():
                retrieved_node_ids.add(f"dir_{d.id}")

            # Đặt độ sâu quét (Depth: 1 -> 3)
            max_depth = max(1, min(int(depth or 2), 3))
            
            # Quét các bài giảng liên kết qua Đồ thị RAG theo từng Cấp độ Ưu tiên
            # Level 1: Cùng thư mục trực tiếp (Direct Category)
            level1_lessons = []
            for d in focused_lesson.directories.all():
                sisters = d.lesson_plans.exclude(id=focused_lesson.id).filter(status='PUBLISHED')[:3]
                for s in sisters:
                    if s not in level1_lessons:
                        level1_lessons.append(s)
                        retrieved_node_ids.add(f"lesson_{s.id}")

            # Level 2: Cùng Khái niệm/Thuật ngữ tri thức (Shared Concept Notes)
            level2_lessons = []
            if max_depth >= 2:
                concepts = focused_lesson.concept_notes.all()
                for c in concepts:
                    retrieved_node_ids.add(f"tag_{c.name.strip().lower()}")
                    for related_lp in c.lessons.exclude(id=focused_lesson.id).filter(status='PUBLISHED')[:4]:
                        if related_lp not in level1_lessons and related_lp not in level2_lessons:
                            level2_lessons.append(related_lp)
                            retrieved_node_ids.add(f"lesson_{related_lp.id}")

            # Level 3: Mở rộng 2-hop (Bài giảng cùng môn học / cùng tác giả / liên kết mở rộng)
            level3_lessons = []
            if max_depth >= 3:
                subject_val = focused_lesson.attributes.get('Môn học', '')
                if subject_val:
                    broad_matches = LessonPlan.objects.filter(
                        attributes__icontains=subject_val, 
                        status='PUBLISHED'
                    ).exclude(id=focused_lesson.id)[:3]
                    for bm in broad_matches:
                        if bm not in level1_lessons and bm not in level2_lessons and bm not in level3_lessons:
                            level3_lessons.append(bm)
                            retrieved_node_ids.add(f"lesson_{bm.id}")

            # QUY TRÌNH RE-RANKING 2 GIAI ĐOẠN (2-STAGE RE-RANKING FUNNEL)
            # Giai đoạn 1: Mở rộng phễu ứng viên ban đầu lấy Top 20 Chunks
            # Giai đoạn 2: Chấm điểm Cross-Encoder (N-gram Fuzzy Search + Cross Semantic Matching) -> Cắt đúng Top 5 tốt nhất!
            focus_chunks_qs = DocumentChunk.objects.filter(lesson_plan=focused_lesson)
            
            if focus_chunks_qs.exists() and len(query.strip()) > 3:
                chunk_scores = {}
                k_rrf = 60
                
                # --- GIAI ĐOẠN 1: MỞ RỘNG PHỄU THU THẬP TOP 20 ỨNG VIÊN ---
                # A. Vector Cosine Search (Top 20 ứng viên ban đầu)
                try:
                    from pgvector.django import CosineDistance
                    query_vec = get_embedding(query, api_key=api_key, provider="api" if api_key else "local")
                    top_vector_chunks = focus_chunks_qs.annotate(
                        distance=CosineDistance('embedding', query_vec)
                    ).order_by('distance')[:20]
                    
                    for rank, chk in enumerate(top_vector_chunks, start=1):
                        c_id = chk.id
                        if c_id not in chunk_scores:
                            chunk_scores[c_id] = {'chunk': chk, 'score': 0.0, 'vector_rank': rank}
                        chunk_scores[c_id]['score'] += 1.0 / (k_rrf + rank)
                except Exception as ve:
                    print(f"[RAG Funnel Vector] Warning: {ve}")

                # B. Full-Text Search (Mở rộng phễu FTS)
                try:
                    words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) >= 2]
                    filtered_words = [w for w in words if w not in ["là", "gì", "trong", "bài", "học", "giảng", "này", "thế", "nào", "của", "cho", "với"]]
                    if filtered_words:
                        kw_q = Q()
                        for w in filtered_words[:6]:
                            kw_q |= Q(content__icontains=w) | Q(heading__icontains=w)
                        top_fts_chunks = focus_chunks_qs.filter(kw_q)[:20]
                        for rank, chk in enumerate(top_fts_chunks, start=1):
                            c_id = chk.id
                            if c_id not in chunk_scores:
                                chunk_scores[c_id] = {'chunk': chk, 'score': 0.0}
                            chunk_scores[c_id]['score'] += 1.0 / (k_rrf + rank)
                except Exception as fe:
                    print(f"[RAG Funnel FTS] Warning: {fe}")

                # Nếu chưa đủ 20 ứng viên (bài giảng ngắn), nạp tất cả chunks của bài học vào phễu Re-ranker
                if len(chunk_scores) < 20:
                    for chk in focus_chunks_qs:
                        if chk.id not in chunk_scores:
                            chunk_scores[chk.id] = {'chunk': chk, 'score': 0.01}

                # --- GIAI ĐOẠN 2: CROSS-ENCODER & FUZZY KEYWORD RE-RANKING TRÊN PHỄU TOP 20 ---
                query_clean = query.strip().lower()
                words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) >= 2]
                filtered_words = [w for w in words if w not in ["là", "gì", "trong", "bài", "học", "giảng", "này", "thế", "nào", "của", "cho", "với"]]

                for c_id, data in chunk_scores.items():
                    chk = data['chunk']
                    chunk_text_lower = (chk.content + " " + (chk.heading or "")).lower()
                    
                    # 1. Chấm điểm Tìm kiếm Mờ (Fuzzy Keyword Matching): Đếm số từ ghép trùng khớp
                    fuzzy_matches = sum(1 for w in filtered_words if w in chunk_text_lower)
                    
                    # 2. Chấm điểm Cụm từ N-gram dài (Ví dụ: "nhật ký", "sức khỏe 30 ngày")
                    exact_phrase_bonus = 0.0
                    for i in range(len(filtered_words) - 1):
                        bigram = f"{filtered_words[i]} {filtered_words[i+1]}"
                        if bigram in chunk_text_lower:
                            exact_phrase_bonus += 3.0
                            
                    # 3. Tổng hợp Cross-Rerank Score = Base RRF + Fuzzy Matches + Bigram Bonus
                    cross_score = data['score'] + (fuzzy_matches * 1.5) + exact_phrase_bonus
                    data['rerank_score'] = cross_score

                # CẮT NGHIÊM NGẶT TOP 5 CHUNKS CÓ ĐIỂM RE-RANK CAO NHẤT
                reranked_items = sorted(chunk_scores.values(), key=lambda x: x['rerank_score'], reverse=True)[:5]
                
                # Sắp xếp lại Top 5 theo chunk_index tự nhiên từ trên xuống dưới
                sorted_focus_chunks = sorted([item['chunk'] for item in reranked_items], key=lambda chk: chk.chunk_index)
                
                if sorted_focus_chunks:
                    for chk in sorted_focus_chunks:
                        retrieved_chunks.append({
                            "title": focused_lesson.title,
                            "content": f"### [{chk.heading or f'Phần {chk.chunk_index+1}'}]\n{chk.content}",
                            "type": "focus_chunk"
                        })
            elif focus_chunks_qs.exists():
                # Trường hợp không có query (ví dụ mở đầu phiên chat): Nạp Top 3 chunks tổng quan
                for chk in focus_chunks_qs[:3]:
                    retrieved_chunks.append({
                        "title": focused_lesson.title,
                        "content": f"### [{chk.heading or 'Nội dung'}]\n{chk.content}",
                        "type": "focus_chunk"
                    })
            else:
                # Dự phòng nếu bài học chưa chạy Phase Semantic Chunking: Nạp preview cắt gọn 3500 chars
                preview = focused_lesson.content_preview or ""
                retrieved_chunks.append({
                    "title": focused_lesson.title,
                    "content": preview[:3500],
                    "type": "focus"
                })
            
            # Lưu lại danh sách bài học phân cấp ưu tiên để đưa vào Context Prompt
            sister_lessons = level1_lessons
            concept_related_lessons = level2_lessons
            extended_lessons = level3_lessons
        except LessonPlan.DoesNotExist:
            pass

    # --- CHẾ ĐỘ 2: TRUY VẤN TOÀN CỤC HOẶC TÌM KIẾM BỔ TRỢ ---
    # Chạy tìm kiếm ngữ nghĩa/toàn văn để tìm các tài liệu khớp
    candidates = LessonPlan.objects.filter(status='PUBLISHED')
    if user_id:
        try:
            req_user = User.objects.get(id=user_id)
            if req_user.role != 'ADMIN':
                candidates = LessonPlan.objects.filter(Q(status='PUBLISHED') | Q(creator=req_user))
        except (User.DoesNotExist, ValueError, TypeError):
            pass
            
    matched_lessons = []
    
    # Nếu có query tìm kiếm cụ thể (không phải lời chào đơn thuần)
    is_genuine_query = len(query.strip()) > 3 and not any(greet in query.lower() for greet in ["hello", "hi", "xin chào", "chào bạn"])
    
    if is_genuine_query:
        # A. Thu thập kết quả từ Vector Search và Full-Text Search để làm Reciprocal Rank Fusion (RRF)
        chunk_scores = {}  # {chunk_id: {'chunk': chunk, 'rrf_score': float}}
        k_rrf = 60  # RRF constant parameter

        # 1. Vector Cosine Search Rank (Top 20 ứng viên ban đầu)
        try:
            from pgvector.django import CosineDistance
            query_vector = get_embedding(query, api_key=api_key, provider="api" if api_key else "local")
            vector_chunks = DocumentChunk.objects.filter(lesson_plan__in=candidates).annotate(
                distance=CosineDistance('embedding', query_vector)
            ).order_by('distance')[:20]

            for rank, chunk in enumerate(vector_chunks, start=1):
                c_id = chunk.id
                if c_id not in chunk_scores:
                    chunk_scores[c_id] = {'chunk': chunk, 'score': 0.0}
                chunk_scores[c_id]['score'] += 1.0 / (k_rrf + rank)
        except Exception as e:
            print(f"[RAG Retrieval] Vector Search warning: {e}")

        # 2. Keyword Full-Text Search Rank (Top 20 ứng viên ban đầu)
        try:
            words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) >= 2]
            filtered_words = [w for w in words if w not in ["là", "gì", "trong", "bài", "học", "giảng", "này", "thế", "nào", "của", "cho", "với"]]
            if filtered_words:
                keyword_q = Q()
                for word in filtered_words[:6]:
                    keyword_q |= Q(content__icontains=word) | Q(heading__icontains=word)
                
                kw_chunks = DocumentChunk.objects.filter(lesson_plan__in=candidates).filter(keyword_q)[:20]
                for rank, chunk in enumerate(kw_chunks, start=1):
                    c_id = chunk.id
                    if c_id not in chunk_scores:
                        chunk_scores[c_id] = {'chunk': chunk, 'score': 0.0}
                    chunk_scores[c_id]['score'] += 1.0 / (k_rrf + rank)
        except Exception as e:
            print(f"[RAG Retrieval] FTS Keyword Search warning: {e}")

        # --- GIAI ĐOẠN 2: CROSS-ENCODER & FUZZY MATCHING RE-RANKING TRÊN PHỄU TOP 20 ---
        words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) >= 2]
        filtered_words = [w for w in words if w not in ["là", "gì", "trong", "bài", "học", "giảng", "này", "thế", "nào", "của", "cho", "với"]]

        for c_id, data in chunk_scores.items():
            chk = data['chunk']
            chunk_text_lower = (chk.content + " " + (chk.heading or "")).lower()
            
            # A. Chấm điểm Tìm kiếm mờ (Fuzzy Matching từ đơn)
            fuzzy_matches = sum(1 for w in filtered_words if w in chunk_text_lower)
            
            # B. Chấm điểm Cụm từ N-gram dài (Bigram)
            exact_phrase_bonus = 0.0
            for i in range(len(filtered_words) - 1):
                bigram = f"{filtered_words[i]} {filtered_words[i+1]}"
                if bigram in chunk_text_lower:
                    exact_phrase_bonus += 3.0
                    
            # C. Tổng hợp Cross-Rerank Score
            data['rerank_score'] = data['score'] + (fuzzy_matches * 1.5) + exact_phrase_bonus

        # Sort chunks theo Cross-Rerank Score cao nhất và chọn lọc Top 5 tốt nhất
        sorted_rrf_items = sorted(chunk_scores.values(), key=lambda item: item['rerank_score'], reverse=True)[:5]

        for item in sorted_rrf_items:
            chunk = item['chunk']
            if chunk.lesson_plan not in matched_lessons:
                matched_lessons.append(chunk.lesson_plan)
            retrieved_chunks.append({
                "title": chunk.lesson_plan.title,
                "content": f"### Mục: {chunk.heading or 'Nội dung'}\n{chunk.content}",
                "type": "rrf_hybrid"
            })

        # Fallback nếu RRF không tìm ra chunk phù hợp (ví dụ bài học mới hoặc dữ liệu chưa tạo vector)
        if not matched_lessons:
            words = [w.lower() for w in WORD_PATTERN.findall(query) if len(w) > 2]
            if words:
                keyword_q = Q()
                for word in words[:4]:
                    keyword_q |= Q(title__icontains=word) | Q(content_preview__icontains=word)
                k_matches = candidates.filter(keyword_q).exclude(id=focus_lesson_id if focus_lesson_id else -1)[:3]
                for match in k_matches:
                    if match not in matched_lessons:
                        matched_lessons.append(match)
                        retrieved_chunks.append({
                            "title": match.title,
                            "content": match.content_preview[:2000] if match.content_preview else "",
                            "type": "keyword_fallback"
                        })
                        
    # Thêm các bài giảng tìm thấy vào danh sách nút được kích hoạt
    for lp in matched_lessons[:3]:
        retrieved_node_ids.add(f"lesson_{lp.id}")
        for d in lp.directories.all():
            retrieved_node_ids.add(f"dir_{d.id}")

    # --- CHẠY GRAPH TRAVERSAL ĐỂ GOM TIẾP CÁC NÚT LIÊN QUAN (1-hop / 2-hop) ---
    all_graph = build_virtual_knowledge_graph(user_id)
    retrieved_nodes = []
    retrieved_edges = []
    
    # Tạo set các slug từ khóa có trong tiêu đề các bài giảng đã gom
    relevant_tag_slugs = set()
    for node_id in list(retrieved_node_ids):
        if node_id.startswith("lesson_"):
            title = next((n["label"] for n in all_graph["nodes"] if n["id"] == node_id), "").lower()
            for kw in ["trải nghiệm", "hướng nghiệp", "kỹ năng", "tự học", "hợp tác", "môi trường", "xã hội", "bản thân", "dinh dưỡng", "sinh học", "công nghệ"]:
                if kw in title:
                    relevant_tag_slugs.add(f"tag_{kw}")

    # Thêm từ khóa vào các nút cần lấy
    for tag_id in relevant_tag_slugs:
        retrieved_node_ids.add(tag_id)

    # Lọc danh sách Nodes & Edges thuộc về tập hợp nút được kích hoạt
    for node in all_graph["nodes"]:
        if node["id"] in retrieved_node_ids:
            # Highlight các nút này lên
            highlighted_node = dict(node)
            highlighted_node["highlighted"] = True
            highlighted_node["val"] = node["val"] * 1.5 # Phóng to nút RAG
            retrieved_nodes.append(highlighted_node)
            
    for edge in all_graph["edges"]:
        if edge["source"] in retrieved_node_ids and edge["target"] in retrieved_node_ids:
            highlighted_edge = dict(edge)
            highlighted_edge["highlighted"] = True
            retrieved_edges.append(highlighted_edge)

    # --- XÂY DỰNG CHUỖI CONTEXT PROMPT ---
    context_parts = []
    
    if focused_lesson:
        lop_attr = focused_lesson.attributes.get('lop', '')
        lop_str = ", ".join(lop_attr) if isinstance(lop_attr, list) else str(lop_attr or 'Chưa rõ')
        mon_str = focused_lesson.attributes.get('Môn học') or focused_lesson.attributes.get('mon_hoc') or 'Hoạt động trải nghiệm hướng nghiệp'
        mach_str = focused_lesson.attributes.get('Mạch kiến thức') or focused_lesson.attributes.get('mach_kien_thuc') or 'Chưa rõ'
        chu_de_str = focused_lesson.attributes.get('Chủ đề') or focused_lesson.attributes.get('chu_de') or 'Chưa rõ'
        
        # Tiến trình hoạt động dạy học nếu có
        tien_trinh = focused_lesson.attributes.get('tien_trinh_day_hoc', [])
        tien_trinh_str = ""
        if isinstance(tien_trinh, list) and len(tien_trinh) > 0:
            tt_items = []
            for idx, act in enumerate(tien_trinh, start=1):
                if isinstance(act, dict):
                    act_name = act.get('name') or act.get('ten_hoat_dong') or f"Hoạt động {idx}"
                    act_time = act.get('time') or act.get('thoi_gian') or ""
                    time_info = f" ({act_time})" if act_time else ""
                    tt_items.append(f"  + Hoạt động {idx}: {act_name}{time_info}")
                else:
                    tt_items.append(f"  + Hoạt động {idx}: {act}")
            tien_trinh_str = "\n- **Tiến trình dạy học (Các hoạt động):**\n" + "\n".join(tt_items)

        # Nạp nội dung từ Top-K Semantic Chunks đã được lọc thông minh bằng RRF (Vector + FTS)
        f_chunks_text = [chk["content"] for chk in retrieved_chunks if chk.get("type") in ["focus_chunk", "focus"]]
        if f_chunks_text:
            content_section = "\n\n".join(f_chunks_text)
        else:
            content_section = (focused_lesson.content_preview or "")[:3500]

        context_parts.append(
            f"### TÀI LIỆU TRỌNG TÂM ĐANG XEM:\n"
            f"- **Tiêu đề bài giảng:** {focused_lesson.title}\n"
            f"- **ID bài giảng:** {focused_lesson.id}\n"
            f"- **Tác giả (Người đăng):** {focused_lesson.creator.full_name or focused_lesson.creator.username}\n"
            f"- **Đối tượng giảng dạy:** {focused_lesson.target_student or 'Chưa rõ'}\n"
            f"- **Môn học / Phân môn:** {mon_str}\n"
            f"- **Lớp:** {lop_str}\n"
            f"- **Mạch kiến thức:** {mach_str}\n"
            f"- **Chủ đề:** {chu_de_str}\n"
            f"- **Mô tả bài giảng:** {focused_lesson.description or 'Chưa có mô tả'}\n"
            f"{tien_trinh_str}\n"
            f"- **NỘI DUNG SEMANTIC CHUNKS ĐƯỢC CHỌN LỌC THEO CÂU HỎI (Top-K RRF Search):**\n"
            f"{content_section}\n"
        )
        
        # Đưa thông tin các bài giảng liên quan phân cấp theo Đồ thị RAG (Độ sâu 1 -> 3)
        context_parts.append("\n### BÀI GIẢNG LIÊN QUAN TRÊN ĐỒ THỊ GRAPH RAG (THEO ĐỘ SÂU & ƯU TIÊN):")
        
        if sister_lessons:
            context_parts.append("1. **[Mức 1 - Ưu tiên cao nhất] Bài giảng cùng Danh mục/Thư mục (1-hop Direct):**")
            for sis in sister_lessons:
                context_parts.append(f"  - 📚 Bài giảng: \"{sis.title}\" (Tác giả: {sis.creator.full_name or sis.creator.username})")
        
        if 'concept_related_lessons' in locals() and concept_related_lessons:
            context_parts.append("2. **[Mức 2 - Ưu tiên trung bình] Bài giảng chung Khái niệm/Thực thể Tri thức (2-hop Concept):**")
            for crl in concept_related_lessons:
                context_parts.append(f"  - 💡 Bài giảng: \"{crl.title}\" (Tác giả: {crl.creator.full_name or crl.creator.username})")

        if 'extended_lessons' in locals() and extended_lessons:
            context_parts.append("3. **[Mức 3 - Ưu tiên mở rộng] Bài giảng cùng Môn học / Lĩnh vực (3-hop Extended):**")
            for ext in extended_lessons:
                context_parts.append(f"  - 🌐 Bài giảng: \"{ext.title}\" (Tác giả: {ext.creator.full_name or ext.creator.username})")
                
    # Thống kê & Thuộc tính của tất cả tài liệu PUBLISHED hệ thống để LLM trả lời so sánh, thống kê chéo (chỉ nạp khi không ở chế độ Focus tài liệu để tối ưu hóa ngữ cảnh)
    if not focus_lesson_id:
        all_lessons = LessonPlan.objects.filter(status='PUBLISHED').select_related('creator')
        if all_lessons.exists():
            catalog_lines = []
            catalog_lines.append("### DANH MỤC & THUỘC TÍNH TẤT CẢ TÀI LIỆU TRÊN HỆ THỐNG (Dùng cho truy vấn thống kê, tìm kiếm chéo theo thuộc tính):")
            catalog_lines.append(f"- **Tổng số tài liệu công khai trên hệ thống:** {all_lessons.count()}")
            for lp in all_lessons:
                # Filter clean attributes
                clean_attrs = {}
                for k, v in lp.attributes.items():
                    if k not in ["tien_trinh_day_hoc", "knowledge_tags"]:
                        clean_attrs[k] = v
                attrs_str = ", ".join([f"{k}: {v}" for k, v in clean_attrs.items()]) if clean_attrs else "Không có thuộc tính định danh"
                catalog_lines.append(
                    f"- **Bài giảng:** {lp.title} (ID: {lp.id})\n"
                    f"  * Tác giả: {lp.creator.full_name or lp.creator.username} | Đối tượng: {lp.target_student or 'Chưa rõ'}\n"
                    f"  * Mô tả ngắn: {lp.description or 'Chưa có mô tả'}\n"
                    f"  * Siêu dữ liệu thuộc tính: {attrs_str}"
                )
            context_parts.append("\n".join(catalog_lines) + "\n")


    if retrieved_chunks:
        context_parts.append("### CÁC TÀI LIỆU TRÍCH XUẤT LIÊN QUAN TỪ HỆ THỐNG (Vector Search & Graph RAG):")
        # Gom nhóm các đoạn trích theo tài liệu để hiển thị gộp thông tin thuộc tính & nội dung
        from collections import defaultdict
        lesson_chunks = defaultdict(list)
        for chunk in retrieved_chunks:
            if chunk["type"] == "focus":
                continue
            lesson_chunks[chunk["title"]].append(chunk["content"])
            
        for title, contents in lesson_chunks.items():
            # Tìm đối tượng bài giảng tương ứng để lấy attributes
            try:
                lesson_obj = LessonPlan.objects.filter(title=title).first()
            except Exception:
                lesson_obj = None
                
            attr_str = ""
            desc_str = ""
            creator_str = ""
            id_str = ""
            if lesson_obj:
                id_str = f" (ID: {lesson_obj.id})"
                creator_str = f" - Tác giả: {lesson_obj.creator.full_name or lesson_obj.creator.username}"
                desc_str = f" - Mô tả: {lesson_obj.description or 'Chưa có mô tả'}\n"
                
                # Format các thuộc tính
                attrs = []
                for k, v in lesson_obj.attributes.items():
                    if k not in ["tien_trinh_day_hoc", "knowledge_tags"]:
                        attrs.append(f"**{k}:** {v}")
                if attrs:
                    attr_str = f" - Thuộc tính: {', '.join(attrs)}\n"
            
            combined_content = "\n[Đoạn trích]:\n".join([c[:1200] for c in contents])
            
            context_parts.append(
                f"- **Bài giảng:** {title}{id_str}{creator_str}\n"
                f"{desc_str}"
                f"{attr_str}"
                f" - **Nội dung trích xuất (Markdown):**\n\"\"\"\n{combined_content}\n\"\"\"\n"
            )

    context_str = "\n".join(context_parts)

    # --- TỰ ĐỘNG SINH CÂU HỎI GỢI Ý PHÙ HỢP NGỮ CẢNH ---
    suggested_questions = []
    if focused_lesson:
        suggested_questions = [
            f"Tóm tắt hoạt động dạy học của bài {focused_lesson.title}?",
            f"Tìm kiếm các tài liệu tương tự hoặc liên quan đến bài {focused_lesson.title}?",
            f"Phương pháp sư phạm áp dụng cho giáo án {focused_lesson.title}?"
        ]
    else:
        suggested_questions = [
            "Hệ thống có bao nhiêu tài liệu và phân bố môn học như thế nào?",
            "Tìm tài liệu môn Vật lý thuộc lớp 10?",
            "Đề xuất giáo án về Quy luật Mendel?"
        ]

    return {
        "context": context_str,
        "retrieved_graph": {"nodes": retrieved_nodes, "edges": retrieved_edges},
        "suggested_questions": suggested_questions,
        "retrieved_node_ids": list(retrieved_node_ids)
    }
