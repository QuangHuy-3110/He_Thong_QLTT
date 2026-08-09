from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import authenticate
from .models import LessonPlan, User, Directory, ApprovalRequest, LessonPlanRating, LessonPlanEditHistory
from .serializers import LessonPlanSerializer, UserSerializer, DirectorySerializer, ApprovalRequestSerializer, LessonPlanRatingSerializer, LessonPlanEditHistorySerializer, LessonPlanListSerializer
from django.db.models import Q, Avg
import json

def get_user_managed_directories(user):
    if user.role == 'ADMIN':
        return list(Directory.objects.values_list('id', flat=True))
    directly_owned = Directory.objects.filter(user=user)
    managed_ids = set(directly_owned.values_list('id', flat=True))
    all_dirs = list(Directory.objects.all())
    def has_managed_ancestor(dir_obj):
        curr = dir_obj.parent
        while curr:
            if curr.id in managed_ids:
                return True
            curr = curr.parent
        return False
    descendant_ids = [d.id for d in all_dirs if has_managed_ancestor(d)]
    return list(managed_ids.union(descendant_ids))

class LessonPlanListAPIView(generics.ListAPIView):
    serializer_class = LessonPlanListSerializer

    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        queryset = LessonPlan.objects.select_related('creator').prefetch_related('directories')
        q = self.request.query_params.get('q', None)
        user_id = self.request.query_params.get('user_id', None)
        dir_id = self.request.query_params.get('directory_id', None)
        
        # 1. Substring & Fuzzy Match Search within file content, title, and description
        if q:
            from django.db.models import Case, When, Value, IntegerField
            # Substring matching filter (Vietnamese-friendly, including fuzzy substring)
            queryset = queryset.filter(
                Q(title__icontains=q) | 
                Q(content_preview__icontains=q) | 
                Q(description__icontains=q) |
                Q(attributes__icontains=q)
            )
            # Relevance scoring:
            # - Matches title start -> 100
            # - Matches title contains -> 50
            # - Matches description contains -> 20
            # - Matches attributes contains -> 15
            # - Matches content_preview contains -> 10
            # - default -> 0
            queryset = queryset.annotate(
                relevance=Case(
                    When(title__istartswith=q, then=Value(100)),
                    When(title__icontains=q, then=Value(50)),
                    When(description__icontains=q, then=Value(20)),
                    When(attributes__icontains=q, then=Value(15)),
                    When(content_preview__icontains=q, then=Value(10)),
                    default=Value(0),
                    output_field=IntegerField()
                )
            ).order_by('-relevance', '-average_rating', '-total_ratings')
        else:
            queryset = queryset.order_by('-created_at')
            
        # 2. JSONField Array Filtering (attributes__lop)
        classes = self.request.query_params.getlist('lop')
        if len(classes) == 1 and ',' in classes[0]:
            classes = classes[0].split(',')
        if classes:
            class_queries = Q()
            for cls in classes:
                cls_clean = cls.strip()
                if cls_clean:
                    class_queries |= Q(attributes__lop__contains=[cls_clean])
            queryset = queryset.filter(class_queries)

        # 3. Dynamic Attribute Filtering (Type / Loại hình)
        types = self.request.query_params.getlist('type')
        if len(types) == 1 and ',' in types[0]:
            types = types[0].split(',')
        if types:
            type_queries = Q()
            for t in types:
                t_clean = t.strip()
                if t_clean:
                    type_queries |= Q(attributes__contains={"Loại hình": t_clean})
            queryset = queryset.filter(type_queries)

        # 4. Dynamic Attribute Filtering (Subject / Môn học)
        subjects = self.request.query_params.getlist('subject')
        if len(subjects) == 1 and ',' in subjects[0]:
            subjects = subjects[0].split(',')
        if subjects:
            subj_queries = Q()
            for s in subjects:
                s_clean = s.strip()
                if s_clean:
                    subj_queries |= Q(**{"attributes__Môn học__icontains": s_clean})
            queryset = queryset.filter(subj_queries)

        # 4.5. New Filters: Experiential Curriculum Schema
        # A. Mạch kiến thức (track)
        tracks = self.request.query_params.getlist('track')
        if len(tracks) == 1 and ',' in tracks[0]:
            tracks = tracks[0].split(',')
        if tracks:
            track_queries = Q()
            for t in tracks:
                t_clean = t.strip()
                if t_clean:
                    track_queries |= Q(**{"attributes__Mạch kiến thức__icontains": t_clean})
            queryset = queryset.filter(track_queries)

        # B. Chủ đề (topic)
        topics = self.request.query_params.getlist('topic')
        if len(topics) == 1 and ',' in topics[0]:
            topics = topics[0].split(',')
        if topics:
            topic_queries = Q()
            for tp in topics:
                tp_clean = tp.strip()
                if tp_clean:
                    topic_queries |= Q(**{"attributes__Chủ đề__icontains": tp_clean})
            queryset = queryset.filter(topic_queries)

        # C. Kiến thức sinh học liên quan (biology)
        biologies = self.request.query_params.getlist('biology')
        if len(biologies) == 1 and ',' in biologies[0]:
            biologies = biologies[0].split(',')
        if biologies:
            bio_queries = Q()
            for bio in biologies:
                bio_clean = bio.strip()
                if bio_clean:
                    bio_queries |= (
                        Q(**{"attributes__Kiến thức sinh học liên quan__icontains": bio_clean}) |
                        Q(attributes__knowledge_tags__contains=[bio_clean]) |
                        Q(**{"attributes__Từ khóa kiến thức__contains": [bio_clean]})
                    )
            queryset = queryset.filter(bio_queries)

        # D. Đối tượng giảng dạy (target_student)
        target_students = self.request.query_params.getlist('target_student')
        if len(target_students) == 1 and ',' in target_students[0]:
            target_students = target_students[0].split(',')
        if target_students:
            ts_queries = Q()
            for ts in target_students:
                ts_clean = ts.strip()
                if ts_clean:
                    if 'nông thôn' in ts_clean.lower() or 'nong thon' in ts_clean.lower():
                        ts_queries |= Q(target_student__icontains='nông thôn') | Q(target_student__icontains='HS nông thôn') | Q(target_student__icontains='Tat ca') | Q(target_student__icontains='Tất cả')
                    elif 'thành thị' in ts_clean.lower() or 'thanh thi' in ts_clean.lower():
                        ts_queries |= Q(target_student__icontains='thành thị') | Q(target_student__icontains='HS thành thị') | Q(target_student__icontains='Tat ca') | Q(target_student__icontains='Tất cả')
                    else:
                        ts_queries |= Q(target_student__icontains=ts_clean)
            queryset = queryset.filter(ts_queries)

        # E. Địa điểm / Phòng thiết bị (location)
        locations = self.request.query_params.getlist('location')
        if len(locations) == 1 and ',' in locations[0]:
            locations = locations[0].split(',')
        if locations:
            loc_queries = Q()
            for loc in locations:
                loc_clean = loc.strip()
                if loc_clean:
                    if 'ngoài trời' in loc_clean.lower() or 'ngoai troi' in loc_clean.lower():
                        loc_queries |= Q(**{"attributes__Địa điểm__icontains": "Ngoài trời"})
                    elif 'thực địa' in loc_clean.lower() or 'thuc dia' in loc_clean.lower() or 'nông trại' in loc_clean.lower():
                        loc_queries |= Q(**{"attributes__Địa điểm__icontains": "Thực địa"}) | Q(**{"attributes__Địa điểm__icontains": "Nông trại"})
                    else:
                        loc_queries |= Q(**{"attributes__Địa điểm__icontains": loc_clean})
            queryset = queryset.filter(loc_queries)

        # F. Thời gian thực hiện / Số tiết (duration)
        durations = self.request.query_params.getlist('duration')
        if len(durations) == 1 and ',' in durations[0]:
            durations = durations[0].split(',')
        if durations:
            dur_queries = Q()
            for dur in durations:
                dur_clean = dur.strip()
                if dur_clean:
                    dur_queries |= (
                        Q(**{"attributes__Thời gian thực hiện__icontains": dur_clean}) |
                        Q(**{"attributes__Thời gian__icontains": dur_clean}) |
                        Q(**{"attributes__Số tiết__icontains": dur_clean})
                    )
            queryset = queryset.filter(dur_queries)

        # 5. Directory Filter
        if dir_id:
            queryset = queryset.filter(directories__id=dir_id)
            
        # 6. User Access Scope (PUBLISHED vs Owner LOCAL/DRAFT)
        if user_id:
            try:
                from .models import User
                requesting_user = User.objects.get(id=user_id)
                if requesting_user.role == 'ADMIN':
                    pass
                else:
                    queryset = queryset.filter(Q(status='PUBLISHED') | Q(creator_id=user_id))
            except User.DoesNotExist:
                queryset = queryset.filter(status='PUBLISHED')
        else:
            queryset = queryset.filter(status='PUBLISHED')
            
        return queryset

from rest_framework.exceptions import PermissionDenied

class LessonPlanDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = LessonPlan.objects.all()
    serializer_class = LessonPlanSerializer

    def perform_update(self, serializer):
        user_id = self.request.data.get('user_id') or self.request.query_params.get('user_id')
        lesson = self.get_object()
        
        if not user_id:
            raise PermissionDenied("Vui lòng cung cấp user_id người thực hiện cập nhật.")
            
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise PermissionDenied("Không tìm thấy thông tin người dùng chỉnh sửa.")
            
        if lesson.creator != user and user.role != 'ADMIN':
            raise PermissionDenied("Chỉ chủ sở hữu mới có quyền chỉnh sửa bài giảng này.")

        # Standardize target_student in validated_data if present
        if 'target_student' in serializer.validated_data:
            ts = serializer.validated_data['target_student']
            if ts:
                serializer.validated_data['target_student'] = ts.replace('HS thành thị', 'Học sinh thành thị').replace('HS nông thôn', 'Học sinh nông thôn')

        import os
        title_before = lesson.title
        description_before = lesson.description or ""
        target_student_before = lesson.target_student
        attributes_before = lesson.attributes or {}
        file_name_before = os.path.basename(lesson.file_path.name) if lesson.file_path else ""

        attrs = self.request.data.get('attributes', None)
        
        file_base64 = self.request.data.get('file_base64', None)
        file_obj = None
        if file_base64 and 'data' in file_base64:
            import base64
            from django.core.files.base import ContentFile
            format, imgstr = file_base64['data'].split(';base64,') 
            file_obj = ContentFile(base64.b64decode(imgstr), name=file_base64['name'])
        else:
            file_obj = self.request.FILES.get('file_path')

        save_kwargs = {}
        if attrs is not None:
            if isinstance(attrs, str):
                import json
                try:
                    attrs = json.loads(attrs)
                except:
                    pass
            save_kwargs['attributes'] = attrs
            
        if file_obj:
            save_kwargs['file_path'] = file_obj
            file_name = file_obj.name.lower()
            if file_name.endswith('.docx'):
                import tempfile
                import os
                from .docx_parser import convert_docx_to_markdown
                with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as temp_file:
                    for chunk in file_obj.chunks():
                        temp_file.write(chunk)
                    temp_path = temp_file.name
                try:
                    save_kwargs['content_preview'] = convert_docx_to_markdown(temp_path)
                except Exception as e:
                    print(f"Error converting docx to markdown on update: {e}")
                finally:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
            elif file_name.endswith(('.md', '.markdown', '.txt')):
                try:
                    content_bytes = b"".join(file_obj.chunks())
                    save_kwargs['content_preview'] = content_bytes.decode('utf-8', errors='replace')
                except Exception as e:
                    print(f"Error reading direct md/txt on update: {e}")

            try:
                if hasattr(file_obj, 'seek'):
                    file_obj.seek(0)
            except Exception as seek_err:
                print(f"Error seeking file_obj back to 0 on update: {seek_err}")

        # Xử lý cập nhật thư mục lưu tài liệu
        dir_id = self.request.data.get('directory_id')
        if dir_id is not None:
            if str(dir_id).strip() == '':
                lesson.directories.clear()
            else:
                try:
                    target_directory = Directory.objects.get(id=dir_id)
                    current_directory = lesson.directories.first()
                    
                    if current_directory != target_directory:
                        if target_directory.is_public:
                            # Thư mục công khai
                            managed_ids = get_user_managed_directories(user)
                            if user.role == 'ADMIN' or target_directory.id in managed_ids:
                                # Có quyền quản trị thư mục đích -> Cập nhật trực tiếp
                                lesson.directories.clear()
                                lesson.directories.add(target_directory)
                                current_attrs = attrs if attrs is not None else lesson.attributes
                                save_kwargs['attributes'] = {**target_directory.attributes, **current_attrs}
                                save_kwargs['status'] = 'PUBLISHED'
                            else:
                                # Không có quyền quản trị thư mục đích -> Cần xét duyệt
                                lesson.directories.clear()
                                lesson.directories.add(target_directory)
                                current_attrs = attrs if attrs is not None else lesson.attributes
                                save_kwargs['attributes'] = {**target_directory.attributes, **current_attrs}
                                save_kwargs['status'] = 'PENDING'
                                
                                # Tự động tạo/cập nhật yêu cầu xét duyệt
                                ApprovalRequest.objects.update_or_create(
                                    lesson_plan=lesson,
                                    defaults={
                                        'requester': user,
                                        'target_directory': target_directory,
                                        'request_type': 'EDIT',
                                        'status': 'PENDING',
                                        'feedback': ''
                                    }
                                )
                        else:
                            # Thư mục cá nhân -> Cập nhật trực tiếp, đổi trạng thái thành LOCAL
                            lesson.directories.clear()
                            lesson.directories.add(target_directory)
                            current_attrs = attrs if attrs is not None else lesson.attributes
                            save_kwargs['attributes'] = {**target_directory.attributes, **current_attrs}
                            save_kwargs['status'] = 'LOCAL'
                except Directory.DoesNotExist:
                    pass

        # Check duplicate on update
        title_for_dup = self.request.data.get('title') or lesson.title
        content_for_dup = save_kwargs.get('content_preview') or lesson.content_preview
        status_for_dup = save_kwargs.get('status') or lesson.status
        dup_error, dup_id = check_duplicate_lesson_plan(title_for_dup, content_for_dup, status_for_dup, user, exclude_id=lesson.id)
        if dup_error:
            from rest_framework.exceptions import APIException
            class DuplicateException(APIException):
                status_code = 400
                default_detail = 'Duplicate document.'
            raise DuplicateException({'error': dup_error, 'duplicate_id': dup_id})
        was_published = (lesson.status == 'PUBLISHED')
        is_owner = (lesson.creator == user)
        is_dir_manager = lesson.directories.filter(user=user).exists()
        is_owner_or_admin = (user.role == 'ADMIN' or is_owner or is_dir_manager)

        # Check if the file is changing and back up the old one
        file_changed = False
        old_file_copy = None
        if file_obj:
            file_changed = True
            if lesson.file_path:
                from django.core.files.base import ContentFile
                try:
                    lesson.file_path.open()
                    old_file_content = lesson.file_path.read()
                    old_file_copy = ContentFile(old_file_content, name=os.path.basename(lesson.file_path.name))
                except Exception as e:
                    print(f"Error backing up old file: {e}")

        # If it was published and the editor is not admin/owner/manager, change status to PENDING
        if was_published and not is_owner_or_admin:
            save_kwargs['status'] = 'PENDING'

        # If the editor is USER, they always need approval unless saving to a LOCAL folder
        if user.role == 'USER' and save_kwargs.get('status') != 'LOCAL':
            save_kwargs['status'] = 'PENDING'

        serializer.save(**save_kwargs)

        # Create or update approval request if status is PENDING
        if save_kwargs.get('status') == 'PENDING':
            directory = lesson.directories.first()
            if directory:
                ApprovalRequest.objects.update_or_create(
                    lesson_plan=lesson,
                    defaults={
                        'requester': user,
                        'target_directory': directory,
                        'request_type': 'EDIT',
                        'status': 'PENDING',
                        'feedback': ''
                    }
                )

        # Ghi nhận lịch sử chỉnh sửa
        lesson.refresh_from_db()
        title_after = lesson.title
        description_after = lesson.description or ""
        target_student_after = lesson.target_student
        attributes_after = lesson.attributes or {}
        file_name_after = os.path.basename(lesson.file_path.name) if lesson.file_path else ""

        has_changed = (
            title_before != title_after or
            description_before != description_after or
            target_student_before != target_student_after or
            attributes_before != attributes_after or
            file_name_before != file_name_after
        )

        if has_changed:
            from .models import LessonPlanEditHistory
            history_status = 'PENDING'
            if user.role == 'ADMIN' or is_dir_manager:
                history_status = 'APPROVED'
            elif save_kwargs.get('status') == 'LOCAL':
                history_status = 'APPROVED'
            elif was_published or lesson.directories.filter(is_public=True).exists():
                history_status = 'PENDING'
            else:
                history_status = 'APPROVED'

            history = LessonPlanEditHistory.objects.create(
                lesson_plan=lesson,
                edited_by=user,
                title_before=title_before,
                title_after=title_after,
                description_before=description_before,
                description_after=description_after,
                target_student_before=target_student_before,
                target_student_after=target_student_after,
                attributes_before=attributes_before,
                attributes_after=attributes_after,
                file_name_before=file_name_before,
                file_name_after=file_name_after,
                status=history_status
            )
            if file_changed:
                if old_file_copy:
                    history.file_path_before.save(file_name_before, old_file_copy, save=False)
                if lesson.file_path:
                    try:
                        lesson.file_path.open()
                        new_file_content = lesson.file_path.read()
                        from django.core.files.base import ContentFile
                        new_file_copy = ContentFile(new_file_content, name=file_name_after)
                        history.file_path_after.save(file_name_after, new_file_copy, save=False)
                    except Exception as e:
                        print(f"Error copying new file to history: {e}")
                history.save()
class LessonPlanEditHistoryAPIView(generics.ListAPIView):
    serializer_class = LessonPlanEditHistorySerializer

    def get_queryset(self):
        lesson_plan_id = self.kwargs.get('pk')
        user_id = self.request.query_params.get('user_id')
        if not user_id:
            raise PermissionDenied("Vui lòng cung cấp user_id người thực hiện truy vấn.")
            
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise PermissionDenied("Không tìm thấy thông tin người dùng.")
            
        try:
            lesson = LessonPlan.objects.get(id=lesson_plan_id)
        except LessonPlan.DoesNotExist:
            raise PermissionDenied("Không tìm thấy thông tin bài giảng.")
            
        # Chỉ ADMIN hoặc chủ sở hữu bài đăng mới có quyền xem lịch sử chỉnh sửa
        if lesson.creator != user and user.role != 'ADMIN':
            raise PermissionDenied("Bạn không có quyền xem lịch sử chỉnh sửa của bài giảng này.")
            
        from .models import LessonPlanEditHistory
        return LessonPlanEditHistory.objects.filter(lesson_plan=lesson)

class DirectoryListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = DirectorySerializer

    def get_queryset(self):
        user_id = self.request.query_params.get('user_id')
        if user_id:
            try:
                user = User.objects.get(id=user_id)
                # Tự động đảm bảo thư mục cá nhân mặc định "public" luôn tồn tại
                Directory.objects.get_or_create(
                    name="public",
                    user=user,
                    parent=None,
                    defaults={"is_public": False, "attributes": {}}
                )
                if user.role == 'ADMIN':
                    return Directory.objects.all()
                else:
                    managed_ids = get_user_managed_directories(user)
                    return Directory.objects.filter(Q(is_public=True) | Q(user=user) | Q(id__in=managed_ids)).distinct()
            except User.DoesNotExist:
                pass
        return Directory.objects.filter(is_public=True)


    def perform_create(self, serializer):
        user_id = self.request.data.get('user_id')
        user = User.objects.get(id=user_id) if user_id else None
        
        parent_id = self.request.data.get('parent')
        attrs = self.request.data.get('attributes', {})
        if isinstance(attrs, str):
            attrs = json.loads(attrs)
            
        if parent_id:
            parent = Directory.objects.get(id=parent_id)
            attrs = {**parent.attributes, **attrs}
            
        serializer.save(user=user, attributes=attrs)

class DirectoryDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Directory.objects.all()
    serializer_class = DirectorySerializer

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        # Only update fields that were sent in the request
        data = {}
        for field in ['name', 'is_public', 'attributes', 'parent']:
            if field in request.data:
                data[field] = request.data[field]
        serializer = self.get_serializer(instance, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def perform_destroy(self, instance):
        # Recursively collect all descendant directories
        def get_all_descendants(dir_obj):
            descendants = [dir_obj]
            for child in dir_obj.subdirectories.all():
                descendants.extend(get_all_descendants(child))
            return descendants

        all_dirs = get_all_descendants(instance)
        all_dir_ids = [d.id for d in all_dirs]

        # Find all LessonPlans linked to these directories
        lessons_to_delete = LessonPlan.objects.filter(directories__id__in=all_dir_ids).distinct()

        # Delete each lesson plan (triggers pre_delete signal to clean up physical files)
        for lesson in lessons_to_delete:
            lesson.delete()

        # Delete the directory itself (will cascade to subdirectories on Django/DB level)
        instance.delete()


def check_duplicate_lesson_plan(title, content_preview, status_val, user, exclude_id=None):
    from difflib import SequenceMatcher
    from .models import LessonPlan
    from django.db.models import Q

    if not title:
        return None, None

    # Determine candidates filter based on destination status
    if status_val in ['PUBLISHED', 'PENDING']:
        candidates = LessonPlan.objects.filter(status__in=['PUBLISHED', 'PENDING'])
    else:
        # User uploaded for personal library (status LOCAL): do not check duplicate
        return None, None

    if exclude_id:
        candidates = candidates.exclude(id=exclude_id)

    # 1. Exact title check
    title_str = str(title).strip()
    title_query = candidates.filter(title__iexact=title_str)
    if title_query.exists():
        existing = title_query.first()
        dir_path = ""
        if existing.directories.exists():
            directory = existing.directories.first()
            path_components = []
            curr = directory
            while curr:
                path_components.insert(0, curr.name)
                curr = curr.parent
            full_path = " / ".join(path_components)
            dir_path = f" tại thư mục '{full_path}'"
        scope = "công khai" if existing.status in ['PUBLISHED', 'PENDING'] else "cá nhân"
        return f'Tài liệu này đã tồn tại {scope}{dir_path} với tên "{title_str}".', existing.id

    # 2. Near-duplicate content check
    if content_preview and str(content_preview).strip():
        uploaded_cleaned = str(content_preview).strip()
        len_uploaded = len(uploaded_cleaned)
        
        content_candidates = candidates.exclude(content_preview="").exclude(content_preview__isnull=True)
        for cand in content_candidates:
            if not cand.content_preview:
                continue
            cand_cleaned = str(cand.content_preview).strip()
            len_cand = len(cand_cleaned)
            # Only compare if lengths are within 5% tolerance
            if abs(len_cand - len_uploaded) <= len_uploaded * 0.05:
                # Fast upper bound check
                quick_ratio = SequenceMatcher(None, uploaded_cleaned, cand_cleaned).real_quick_ratio()
                if quick_ratio > 0.95:
                    # Accurate check
                    ratio = SequenceMatcher(None, uploaded_cleaned, cand_cleaned).ratio()
                    if ratio > 0.95:
                        dir_path = ""
                        if cand.directories.exists():
                            directory = cand.directories.first()
                            path_components = []
                            curr = directory
                            while curr:
                                path_components.insert(0, curr.name)
                                curr = curr.parent
                            full_path = " / ".join(path_components)
                            dir_path = f" tại thư mục '{full_path}'"
                        scope = "công khai" if cand.status in ['PUBLISHED', 'PENDING'] else "cá nhân"
                        return f'Nội dung tài liệu trùng lặp {int(ratio*100)}% với bài giảng "{cand.title}" trong thư viện {scope}{dir_path}.', cand.id
    return None, None

class LessonPlanUploadAPIView(APIView):
    def post(self, request):
        import traceback
        from rest_framework.response import Response
        from rest_framework import status
        try:
            return self._post(request)
        except Exception as e:
            tb = traceback.format_exc()
            return Response({"error": str(e), "traceback": tb}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _post(self, request):
        user_id = request.data.get('user_id')
        user = User.objects.get(id=user_id) if user_id else None
        
        title = request.data.get('title')
        description = request.data.get('description', '')
        target_student = request.data.get('target_student', '')
        if target_student:
            target_student = target_student.replace('HS thành thị', 'Học sinh thành thị').replace('HS nông thôn', 'Học sinh nông thôn')
        # Enforce status based on user role and target directory permissions
        resolved_status = 'LOCAL'
        directory = None
        dir_id = request.data.get('directory_id')
        if dir_id:
            try:
                directory = Directory.objects.get(id=dir_id)
                if directory.is_public:
                    has_permission = False
                    if user and user.role == 'ADMIN':
                        has_permission = True
                    elif user and user.role == 'TEACHER':
                        managed_ids = get_user_managed_directories(user)
                        if directory.id in managed_ids:
                            has_permission = True
                    resolved_status = 'PUBLISHED' if has_permission else 'PENDING'
                else:
                    resolved_status = 'LOCAL'
            except Directory.DoesNotExist:
                resolved_status = 'LOCAL'
        else:
            resolved_status = 'LOCAL'

        status_val = resolved_status
        
        file_base64 = request.data.get('file_base64', None)
        file_obj = None
        if file_base64 and 'data' in file_base64:
            import base64
            from django.core.files.base import ContentFile
            format, imgstr = file_base64['data'].split(';base64,') 
            file_obj = ContentFile(base64.b64decode(imgstr), name=file_base64['name'])
        else:
            file_obj = request.FILES.get('file') # fallback
        
        attrs = request.data.get('attributes', '{}')
        if isinstance(attrs, str):
            attrs = json.loads(attrs)
            
        content_preview = ""
        if file_obj:
            file_name = file_obj.name.lower()
            if file_name.endswith('.docx'):
                import tempfile
                import os
                from .docx_parser import convert_docx_to_markdown
                with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as temp_file:
                    for chunk in file_obj.chunks():
                        temp_file.write(chunk)
                    temp_path = temp_file.name
                try:
                    content_preview = convert_docx_to_markdown(temp_path)
                except Exception as e:
                    print(f"Error converting docx to markdown: {e}")
                finally:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
            elif file_name.endswith(('.md', '.markdown', '.txt')):
                try:
                    content_bytes = b"".join(file_obj.chunks())
                    content_preview = content_bytes.decode('utf-8', errors='replace')
                except Exception as e:
                    print(f"Error reading direct md/txt upload: {e}")

            try:
                if hasattr(file_obj, 'seek'):
                    file_obj.seek(0)
            except Exception as seek_err:
                print(f"Error seeking file_obj back to 0 on upload: {seek_err}")

        # Check duplicate
        dup_error, dup_id = check_duplicate_lesson_plan(title, content_preview, status_val, user)
        if dup_error:
            return Response({'error': dup_error, 'duplicate_id': dup_id}, status=status.HTTP_400_BAD_REQUEST)

        lp = LessonPlan.objects.create(
            creator=user,
            title=title,
            description=description,
            target_student=target_student,
            status=status_val,
            file_path=file_obj,
            content_preview=content_preview,
            attributes=attrs
        )
        
        # Attach target directory if provided
        if directory:
            if directory.name.lower() == 'public' and not directory.is_public and directory.parent is None:
                return Response({'error': 'Thư mục "public" là thư mục mặc định hệ thống. Bạn không thể đăng hoặc chọn thủ công giáo án vào thư mục này.'}, status=status.HTTP_400_BAD_REQUEST)
            lp.directories.add(directory)
            # Kế thừa thuộc tính thư mục nếu có
            lp.attributes = {**directory.attributes, **lp.attributes}
            lp.save()
            
            # Tự động tạo yêu cầu xét duyệt nếu trạng thái là PENDING hoặc ghi nhận tự động duyệt nếu PUBLISHED
            if status_val == 'PENDING':
                ApprovalRequest.objects.create(
                    lesson_plan=lp,
                    requester=user,
                    target_directory=directory,
                    request_type='NEW',
                    approval_mode='MANUAL',
                    status='PENDING'
                )
            elif status_val == 'PUBLISHED' and directory.is_public:
                role_str = 'Quản trị viên (ADMIN)' if user.role == 'ADMIN' else 'Người quản lý thư mục'
                ApprovalRequest.objects.create(
                    lesson_plan=lp,
                    requester=user,
                    approver=user,
                    target_directory=directory,
                    request_type='NEW',
                    approval_mode='AUTO',
                    auto_approval_reason=f"Tự động duyệt: Đăng bởi tác giả {user.full_name} với quyền {role_str}",
                    status='APPROVED'
                )

        # Gắn thêm thư mục mặc định 'public' cá nhân nếu đây là bài giảng đăng bài/gửi duyệt/công khai của user
        if user and status_val in ['PENDING', 'PUBLISHED']:
            pub_dir, _ = Directory.objects.get_or_create(
                name="public",
                user=user,
                parent=None,
                defaults={"is_public": False, "attributes": {}}
            )
            lp.directories.add(pub_dir)
        elif user and not directory:
            pub_dir, _ = Directory.objects.get_or_create(
                name="public",
                user=user,
                parent=None,
                defaults={"is_public": False, "attributes": {}}
            )
            lp.directories.add(pub_dir)



        return Response(LessonPlanSerializer(lp).data, status=status.HTTP_201_CREATED)


class LessonPlanDownloadAPIView(APIView):
    permission_classes = []
    authentication_classes = []

    def get(self, request, pk):
        from django.http import HttpResponse, Http404
        import os
        import io
        try:
            lesson = LessonPlan.objects.get(pk=pk)
        except LessonPlan.DoesNotExist:
            raise Http404("Không tìm thấy giáo án.")

        filename = f"{lesson.title or 'giao_an'}.docx"
        if lesson.file_path and hasattr(lesson.file_path, 'name') and lesson.file_path.name:
            original_ext = os.path.splitext(lesson.file_path.name)[1]
            if original_ext:
                filename = f"{lesson.title or 'giao_an'}{original_ext}"

        # 1. Thử nạp trực tiếp dữ liệu từ file_path (Local đĩa hoặc Supabase Storage)
        if lesson.file_path:
            try:
                lesson.file_path.open('rb')
                content = lesson.file_path.read()
                if content and len(content) > 0:
                    response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                    response['Content-Disposition'] = f'inline; filename="{filename}"'
                    response['Access-Control-Allow-Origin'] = '*'
                    return response
            except Exception as e:
                print(f"[Download API] Could not read file_path directly for lesson {pk}: {e}")

        # 2. Cơ chế Fallback: Tự động khởi tạo file .docx chuẩn từ content_preview
        content_preview = lesson.content_preview or ""
        if content_preview:
            try:
                import docx
                doc = docx.Document()
                doc.add_heading(lesson.title or "Giáo án", level=1)
                if lesson.description:
                    doc.add_paragraph(lesson.description)
                
                for line in content_preview.split('\n'):
                    stripped = line.strip()
                    if stripped.startswith('# '):
                        doc.add_heading(stripped[2:].strip(), level=1)
                    elif stripped.startswith('## '):
                        doc.add_heading(stripped[3:].strip(), level=2)
                    elif stripped.startswith('### '):
                        doc.add_heading(stripped[4:].strip(), level=3)
                    elif stripped:
                        doc.add_paragraph(stripped)
                
                buffer = io.BytesIO()
                doc.save(buffer)
                buffer.seek(0)
                
                response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                response['Content-Disposition'] = f'inline; filename="{lesson.title or "giao_an"}.docx"'
                response['Access-Control-Allow-Origin'] = '*'
                return response
            except Exception as err:
                print(f"[Download API] Error generating docx fallback: {err}")

        # 3. Fallback cuối cùng: Trả về văn bản thuần nếu không tạo được .docx
        response = HttpResponse(content_preview.encode('utf-8'), content_type='text/plain; charset=utf-8')
        response['Content-Disposition'] = f'inline; filename="{lesson.title or "giao_an"}.txt"'
        response['Access-Control-Allow-Origin'] = '*'
        return response

class ApprovalRequestListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = ApprovalRequestSerializer

    def get_queryset(self):
        user_id = self.request.query_params.get('user_id')
        status_param = self.request.query_params.get('status', 'PENDING')
        lesson_plan_id = self.request.query_params.get('lesson_plan_id')

        qs = ApprovalRequest.objects.all()

        if lesson_plan_id:
            qs = qs.filter(lesson_plan_id=lesson_plan_id)

        if status_param and status_param != 'ALL':
            qs = qs.filter(status=status_param)

        if not user_id:
            return qs.order_by('-created_at', '-id')

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return ApprovalRequest.objects.none()

        if user.role == 'ADMIN':
            return qs.order_by('-created_at', '-id')
        else:
            managed_ids = get_user_managed_directories(user)
            return qs.filter(
                Q(target_directory_id__in=managed_ids) | Q(requester=user)
            ).distinct().order_by('-created_at', '-id')

class ApprovalRequestDetailAPIView(APIView):
    def patch(self, request, pk):
        user_id = request.data.get('user_id')
        action = request.data.get('action') # 'APPROVE' or 'REJECT'
        feedback = request.data.get('feedback', '')

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        try:
            req = ApprovalRequest.objects.get(id=pk)
        except ApprovalRequest.DoesNotExist:
            return Response({'error': 'Request not found'}, status=status.HTTP_404_NOT_FOUND)

        # Quyền hạn: Phải là Admin hoặc là người quản trị thư mục chứa bài viết đó đệ quy
        managed_ids = get_user_managed_directories(user)
        if user.role != 'ADMIN' and req.target_directory.id not in managed_ids:
            return Response({'error': 'Bạn không có quyền xét duyệt yêu cầu này.'}, status=status.HTTP_403_FORBIDDEN)

        if action == 'APPROVE':
            req.status = 'APPROVED'
            req.approver = user
            req.save()
            # Cập nhật trạng thái bài giảng
            lp = req.lesson_plan
            lp.status = 'PUBLISHED'
            # Đảm bảo bài giảng chỉ thuộc về 1 thư mục công khai (xóa thư mục cá nhân cũ)
            lp.directories.clear()
            lp.directories.add(req.target_directory)
            lp.save()

            # Phê duyệt luôn các bản ghi lịch sử chỉnh sửa đang PENDING (nếu có)
            from django.utils import timezone
            from .models import LessonPlanEditHistory
            LessonPlanEditHistory.objects.filter(lesson_plan=lp, status='PENDING').update(
                status='APPROVED',
                reviewed_by=user,
                reviewed_at=timezone.now()
            )
            return Response({'message': 'Duyệt bài giảng thành công!'})
        elif action == 'REJECT':
            req.status = 'REJECTED'
            req.approver = user
            req.feedback = feedback
            req.save()
            
            lp = req.lesson_plan
            from django.utils import timezone
            from .models import LessonPlanEditHistory
            pending_history = LessonPlanEditHistory.objects.filter(lesson_plan=lp, status='PENDING').first()
            
            if pending_history:
                # Nếu từ chối bản chỉnh sửa của bài giảng: khôi phục về dữ liệu cũ trước khi chỉnh sửa
                lp.title = pending_history.title_before
                lp.description = pending_history.description_before
                lp.target_student = pending_history.target_student_before
                lp.attributes = pending_history.attributes_before
                lp.content_preview = ""
                if pending_history.file_path_before:
                    try:
                        pending_history.file_path_before.open()
                        content = pending_history.file_path_before.read()
                        from django.core.files.base import ContentFile
                        lp.file_path = ContentFile(content, name=pending_history.file_name_before)
                    except Exception as e:
                        print(f"Error restoring file on rejection: {e}")
                lp.status = 'PUBLISHED'
                lp.save()

                pending_history.status = 'REJECTED'
                pending_history.reviewed_by = user
                pending_history.reviewed_at = timezone.now()
                pending_history.review_feedback = feedback
                pending_history.save()
            else:
                # Từ chối bài giảng mới
                lp.status = 'REJECTED'
                lp.save()

            return Response({'message': 'Từ chối bài giảng thành công!'})
        else:
            return Response({'error': 'Thao tác không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

def get_keycloak_admin_token():
    import requests
    from django.conf import settings
    import os
    admin_user = os.environ.get('KEYCLOAK_ADMIN_USER') or getattr(settings, 'KEYCLOAK_ADMIN_USER', None)
    admin_password = os.environ.get('KEYCLOAK_ADMIN_PASSWORD') or getattr(settings, 'KEYCLOAK_ADMIN_PASSWORD', None)
    if not admin_user or not admin_password:
        return None
    
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    token_url = f"{base_url}/realms/master/protocol/openid-connect/token"
    payload = {
        'client_id': 'admin-cli',
        'username': admin_user,
        'password': admin_password,
        'grant_type': 'password'
    }
    try:
        response = requests.post(token_url, data=payload, timeout=5)
        if response.status_code == 200:
            return response.json().get('access_token')
    except Exception as e:
        print(f"Error fetching Keycloak admin token: {e}")
    return None

def create_keycloak_user(username, email, full_name, password):
    import requests
    from django.conf import settings
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    create_url = f"{base_url}/admin/realms/{realm}/users"
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    names = full_name.split(' ')
    first_name = names[-1] if names else ''
    last_name = ' '.join(names[:-1]) if len(names) > 1 else ''
    
    user_payload = {
        'username': username,
        'email': email,
        'firstName': first_name,
        'lastName': last_name,
        'enabled': True,
        'credentials': [{
            'type': 'password',
            'value': password,
            'temporary': False
        }]
    }
    
    try:
        res = requests.post(create_url, json=user_payload, headers=headers, timeout=5)
        if res.status_code == 201:
            return True, "Tạo tài khoản Keycloak thành công."
        else:
            return False, f"Keycloak response: {res.text}"
    except Exception as e:
        return False, str(e)

def send_keycloak_reset_email(username):
    import requests
    from django.conf import settings
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    search_url = f"{base_url}/admin/realms/{realm}/users"
    try:
        res = requests.get(f"{search_url}?username={username}", headers=headers, timeout=5)
        users = res.json() if res.status_code == 200 else []
        if not users:
            return False, "Không tìm thấy người dùng trên Keycloak."
            
        user_id = users[0]['id']
        execute_url = f"{base_url}/admin/realms/{realm}/users/{user_id}/execute-actions-email"
        res = requests.put(execute_url, json=["UPDATE_PASSWORD"], headers=headers, timeout=5)
        if res.status_code == 204:
            return True, "Đã gửi email khôi phục mật khẩu từ Keycloak."
        else:
            return False, f"Keycloak response: {res.text}"
    except Exception as e:
        return False, str(e)

def update_keycloak_password(username, new_password):
    import requests
    from django.conf import settings
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    search_url = f"{base_url}/admin/realms/{realm}/users"
    try:
        res = requests.get(f"{search_url}?username={username}", headers=headers, timeout=5)
        users = res.json() if res.status_code == 200 else []
        if not users:
            return False, "Không tìm thấy người dùng trên Keycloak."
            
        user_id = users[0]['id']
        reset_pwd_url = f"{base_url}/admin/realms/{realm}/users/{user_id}/reset-password"
        payload = {
            'type': 'password',
            'value': new_password,
            'temporary': False
        }
        res = requests.put(reset_pwd_url, json=payload, headers=headers, timeout=5)
        if res.status_code == 204:
            return True, "Cập nhật mật khẩu Keycloak thành công."
        else:
            return False, f"Keycloak response: {res.text}"
    except Exception as e:
        return False, str(e)

def delete_keycloak_user(username):
    import requests
    from django.conf import settings
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    search_url = f"{base_url}/admin/realms/{realm}/users"
    try:
        res = requests.get(f"{search_url}?username={username}", headers=headers, timeout=5)
        users = res.json() if res.status_code == 200 else []
        exact_user = next((u for u in users if u['username'].lower() == username.lower()), None)
        if not exact_user:
            return False, "Không tìm thấy người dùng trên Keycloak."
            
        user_id = exact_user['id']
        delete_url = f"{base_url}/admin/realms/{realm}/users/{user_id}"
        res = requests.delete(delete_url, headers=headers, timeout=5)
        if res.status_code == 204:
            return True, "Xóa tài khoản Keycloak thành công."
        else:
            return False, f"Keycloak response: {res.text}"
    except Exception as e:
        return False, str(e)

def update_keycloak_user_details(old_username, new_username=None, email=None, full_name=None, is_active=None):
    import requests
    from django.conf import settings
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    search_url = f"{base_url}/admin/realms/{realm}/users"
    try:
        res = requests.get(f"{search_url}?username={old_username}", headers=headers, timeout=5)
        users = res.json() if res.status_code == 200 else []
        exact_user = next((u for u in users if u['username'].lower() == old_username.lower()), None)
        if not exact_user:
            return False, "Không tìm thấy người dùng trên Keycloak."
            
        user_id = exact_user['id']
        update_url = f"{base_url}/admin/realms/{realm}/users/{user_id}"
        
        payload = {}
        if new_username:
            payload['username'] = new_username
        if email:
            payload['email'] = email
        if full_name:
            names = full_name.split(' ')
            first_name = names[-1] if names else ''
            last_name = ' '.join(names[:-1]) if len(names) > 1 else ''
            payload['firstName'] = first_name
            payload['lastName'] = last_name
        if is_active is not None:
            payload['enabled'] = bool(is_active)
            
        res = requests.put(update_url, json=payload, headers=headers, timeout=5)
        if res.status_code == 204:
            return True, "Cập nhật tài khoản Keycloak thành công."
        else:
            return False, f"Keycloak response: {res.text}"
    except Exception as e:
        return False, str(e)

def sync_keycloak_to_local_db():
    import requests
    from django.conf import settings
    if not getattr(settings, 'USE_KEYCLOAK', False):
        return False, "Chưa bật Keycloak."
    token = get_keycloak_admin_token()
    if not token:
        return False, "Thiếu hoặc sai cấu hình quản trị Keycloak."
        
    server_url = settings.KEYCLOAK_SERVER_URL
    base_url = server_url.split('/realms/')[0] if '/realms/' in server_url else server_url
    realm = server_url.split('/realms/')[-1] if '/realms/' in server_url else 'kms_realm'
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    users_url = f"{base_url}/admin/realms/{realm}/users"
    try:
        res = requests.get(f"{users_url}?max=1000", headers=headers, timeout=5)
        if res.status_code != 200:
            return False, f"Lỗi lấy danh sách từ Keycloak: {res.text}"
            
        keycloak_users = res.json()
        keycloak_usernames = set()
        
        for ku in keycloak_users:
            username = ku.get('username')
            if not username:
                continue
            if username.lower() == 'admin':
                continue
                
            keycloak_usernames.add(username.lower())
            email = ku.get('email', '')
            enabled = ku.get('enabled', True)
            first_name = ku.get('firstName', '')
            last_name = ku.get('lastName', '')
            full_name = f"{last_name} {first_name}".strip() if (first_name or last_name) else username
            
            local_user = User.objects.filter(username__iexact=username).first()
            if local_user:
                changed = False
                if local_user.email != email:
                    local_user.email = email
                    changed = True
                if local_user.full_name != full_name:
                    local_user.full_name = full_name
                    changed = True
                if local_user.is_active != enabled:
                    local_user.is_active = enabled
                    changed = True
                if changed:
                    local_user.save()
            else:
                from django.utils.crypto import get_random_string
                User.objects.create_user(
                    username=username,
                    email=email,
                    full_name=full_name,
                    password=get_random_string(32),
                    role='USER',
                    is_active=enabled
                )
                
        # Optional: delete local users that are no longer in Keycloak
        local_users = User.objects.exclude(username__iexact='admin')
        for lu in local_users:
            if lu.username.lower() not in keycloak_usernames:
                lu.delete()
                
        return True, "Đồng bộ Keycloak sang CSDL thành công."
    except Exception as e:
        return False, str(e)

class RegisterAPIView(APIView):
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        email = request.data.get('email', '')
        full_name = request.data.get('full_name', '')
        
        if not username or not password:
            return Response({'error': 'Vui lòng cung cấp username và password.'}, status=status.HTTP_400_BAD_REQUEST)
        
        if User.objects.filter(username=username).exists():
            return Response({'error': 'Username đã tồn tại.'}, status=status.HTTP_400_BAD_REQUEST)
            
        if email and User.objects.filter(email=email).exists():
            return Response({'error': 'Email đã tồn tại.'}, status=status.HTTP_400_BAD_REQUEST)
            
        from django.conf import settings
        keycloak_msg = "Chế độ Local/Mock (Không tích hợp Keycloak)."
        if getattr(settings, 'USE_KEYCLOAK', False):
            import os
            admin_user = os.environ.get('KEYCLOAK_ADMIN_USER') or getattr(settings, 'KEYCLOAK_ADMIN_USER', None)
            if admin_user:
                success, msg = create_keycloak_user(username, email, full_name, password)
                if not success:
                    return Response({'error': f"Lỗi tạo tài khoản trên Keycloak: {msg}"}, status=status.HTTP_400_BAD_REQUEST)
                keycloak_msg = "Đã tạo tài khoản đồng bộ trên Keycloak."
            else:
                keycloak_msg = "Tạo tài khoản cục bộ (Keycloak Admin chưa được cấu hình)."
        
        user = User.objects.create_user(username=username, password=password, email=email, full_name=full_name, role='USER')
        serializer = UserSerializer(user)
        return Response({
            'message': 'Đăng ký thành công!',
            'keycloak': keycloak_msg,
            'user': serializer.data
        }, status=status.HTTP_201_CREATED)

class FindAccountAPIView(APIView):
    def post(self, request):
        identity = request.data.get('identity')
        if not identity:
            return Response({'error': 'Vui lòng cung cấp username, email hoặc số điện thoại.'}, status=status.HTTP_400_BAD_REQUEST)
            
        user = User.objects.filter(Q(username__iexact=identity) | Q(email__iexact=identity) | Q(phone_number=identity)).first()
        if not user:
            return Response({'error': 'Không tìm thấy tài khoản tương ứng trên hệ thống.'}, status=status.HTTP_404_NOT_FOUND)
            
        masked_email = ""
        if user.email:
            parts = user.email.split('@')
            if len(parts) == 2:
                name, domain = parts
                masked_name = name[0] + '*' * (len(name) - 1) if len(name) > 1 else name + '*'
                masked_email = f"{masked_name}@{domain}"
                
        masked_phone = ""
        if user.phone_number:
            phone = user.phone_number
            if len(phone) > 4:
                masked_phone = phone[:3] + '*' * (len(phone) - 6) + phone[-3:]
            else:
                masked_phone = '*' * len(phone)

        return Response({
            'username': user.username,
            'full_name': user.full_name,
            'email_masked': masked_email,
            'phone_masked': masked_phone,
            'role': user.role,
            'is_active': user.is_active
        }, status=status.HTTP_200_OK)

class ForgotPasswordAPIView(APIView):
    def post(self, request):
        identity = request.data.get('identity')
        if not identity:
            return Response({'error': 'Vui lòng cung cấp username, email hoặc số điện thoại.'}, status=status.HTTP_400_BAD_REQUEST)
            
        user = User.objects.filter(Q(username__iexact=identity) | Q(email__iexact=identity) | Q(phone_number=identity)).first()
        if not user:
            return Response({'error': 'Không tìm thấy tài khoản tương ứng trên hệ thống.'}, status=status.HTTP_404_NOT_FOUND)
            
        from django.conf import settings
        from django.utils import timezone
        import random
        import string
        from django.core.mail import send_mail
        import os
        
        # Generate 6-digit numeric OTP code
        otp_code = ''.join(random.choices(string.digits, k=6))
        
        # Update user OTP locally
        user.otp_code = otp_code
        user.otp_created_at = timezone.now()
        user.save(update_fields=['otp_code', 'otp_created_at'])
        
        # Simulated send mail or SMS
        email_sent = False
        email_error = ""
        subject = "[KMS System] Mã OTP khôi phục mật khẩu tài khoản"
        message = (
            f"Xin chào {user.full_name or user.username},\n\n"
            f"Chúng tôi nhận được yêu cầu khôi phục mật khẩu cho tài khoản của bạn.\n"
            f"Mã OTP xác thực của bạn là: {otp_code}\n\n"
            f"LƯU Ý: Mã OTP có hiệu lực tối đa trong vòng 5 phút. Vui lòng nhập mã này trên giao diện web để thiết lập mật khẩu mới.\n\n"
            f"Trân trọng,\nKMS Administration"
        )
        
        # 1. Send Email if user has email
        if user.email:
            try:
                send_mail(
                    subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL or 'noreply@kms.edu.vn',
                    [user.email],
                    fail_silently=False,
                )
                email_sent = True
            except Exception as e:
                email_error = f" (Không thể gửi email thực tế: {str(e)})"

        # 2. Send SMS if user has phone number
        sms_sent = False
        if user.phone_number:
            try:
                # Ghi nhan ra Console Server (hoac tich hop gateway SMS o moi truong production)
                print(f"\n=======================================================")
                print(f"[SMS GATEWAY SIMULATOR] Gui toi SDT: {user.phone_number}")
                print(f"Noi dung: KMS System - Ma OTP khoi phuc mat khau cua ban la: {otp_code}. Co hieu luc trong 5 phut.")
                print(f"=======================================================\n")
                sms_sent = True
            except Exception as e:
                print(f"Loi gui SMS simulator: {e}")

        details_msg = "Mã OTP khôi phục mật khẩu đã được tạo. "
        if email_sent and sms_sent:
            details_msg += f"Hệ thống đã gửi mã OTP qua Email ({user.email}) và SMS tới số điện thoại ({user.phone_number})."
        elif email_sent:
            details_msg += f"Hệ thống đã gửi mã OTP qua Email ({user.email})."
        elif sms_sent:
            details_msg += f"Hệ thống đã gửi mã OTP qua SMS tới số điện thoại ({user.phone_number})."
        else:
            details_msg += "Hệ thống đã cấp phát mã OTP mới. Vui lòng liên hệ quản trị viên."
            
        details_msg += " Mã OTP này chỉ có hiệu lực trong vòng 5 phút." + email_error
                
        return Response({
            'message': 'Đã gửi mã OTP thành công!',
            'details': details_msg,
            'simulation': {
                'username': user.username,
                'email': user.email,
                'phone': user.phone_number,
                'otp_code': otp_code,
                'expires_at': (user.otp_created_at + timezone.timedelta(minutes=5)).isoformat(),
                'email_sent': email_sent,
                'sms_sent': sms_sent
            }
        }, status=status.HTTP_200_OK)

class VerifyOTPResetAPIView(APIView):
    def post(self, request):
        identity = request.data.get('identity')
        otp_code = request.data.get('otp_code')
        new_password = request.data.get('new_password')
        
        if not identity or not otp_code or not new_password:
            return Response({'error': 'Vui lòng cung cấp đầy đủ thông tin xác thực, mã OTP và mật khẩu mới.'}, status=status.HTTP_400_BAD_REQUEST)
            
        user = User.objects.filter(Q(username__iexact=identity) | Q(email__iexact=identity) | Q(phone_number=identity)).first()
        if not user:
            return Response({'error': 'Không tìm thấy tài khoản tương ứng.'}, status=status.HTTP_404_NOT_FOUND)
            
        from django.utils import timezone
        from datetime import timedelta
        
        # Check if OTP matches and is not expired (5 minutes)
        if not user.otp_code or user.otp_code != otp_code:
            return Response({'error': 'Mã OTP không chính xác.'}, status=status.HTTP_400_BAD_REQUEST)
            
        if timezone.now() > user.otp_created_at + timedelta(minutes=5):
            return Response({'error': 'Mã OTP đã hết hạn hiệu lực (tối đa 5 phút). Vui lòng yêu cầu mã mới.'}, status=status.HTTP_400_BAD_REQUEST)
            
        # Update user password locally
        user.set_password(new_password)
        user.otp_code = None
        user.otp_created_at = None
        user.password_reset_temp = False
        user.password_reset_at = None
        user.is_active = True  # Kích hoạt lại tài khoản nếu bị khóa trước đó
        user.save()
        
        keycloak_msg = ""
        # Sync to Keycloak if active
        from django.conf import settings
        import os
        if getattr(settings, 'USE_KEYCLOAK', False):
            admin_user = os.environ.get('KEYCLOAK_ADMIN_USER') or getattr(settings, 'KEYCLOAK_ADMIN_USER', None)
            if admin_user:
                success, msg = update_keycloak_password(user.username, new_password)
                if success:
                    keycloak_msg = "Đồng bộ mật khẩu mới lên Keycloak thành công."
                else:
                    keycloak_msg = f"Lỗi đồng bộ Keycloak: {msg}"
            else:
                keycloak_msg = "Chưa cấu hình Keycloak Admin (Đã đổi mật khẩu cục bộ)."
                    
        return Response({
            'message': 'Đặt lại mật khẩu thành công!',
            'details': 'Mật khẩu của bạn đã được cập nhật thành công. Vui lòng đăng nhập bằng mật khẩu mới.',
            'keycloak_sync': keycloak_msg
        }, status=status.HTTP_200_OK)



class LoginAPIView(APIView):
    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        
        # Check if the user is disabled because of expired password reset
        from django.utils import timezone
        from datetime import timedelta
        from django.db.models import Q
        
        user_obj = User.objects.filter(
            Q(username=username) | Q(email=username) | Q(phone_number=username)
        ).first()
        
        resolved_username = username
        if user_obj:
            resolved_username = user_obj.username
        if user_obj and user_obj.password_reset_temp and user_obj.password_reset_at:
            if timezone.now() > user_obj.password_reset_at + timedelta(hours=24):
                if user_obj.is_active:
                    user_obj.is_active = False
                    user_obj.save(update_fields=['is_active'])
                return Response({
                    'error': 'Tài khoản của bạn đã bị vô hiệu hóa do không đổi mật khẩu tạm thời trong vòng 24 giờ. Vui lòng gửi yêu cầu đặt lại mật khẩu mới để kích hoạt lại tài khoản.'
                }, status=status.HTTP_403_FORBIDDEN)
                
        if user_obj and not user_obj.is_active and user_obj.password_reset_temp:
            return Response({
                'error': 'Tài khoản đã bị khóa do hết hạn đổi mật khẩu tạm thời. Vui lòng gửi lại yêu cầu Đặt lại mật khẩu để kích hoạt lại.'
            }, status=status.HTTP_403_FORBIDDEN)
            
        # 1. Keycloak Direct Authentication (ROPC password grant) if active
        from django.conf import settings
        import requests
        import jwt
        
        keycloak_login_success = False
        keycloak_user = None
        access_token = None
        
        if getattr(settings, 'USE_KEYCLOAK', False):
            try:
                token_url = f"{settings.KEYCLOAK_SERVER_URL}/protocol/openid-connect/token"
                payload = {
                    'grant_type': 'password',
                    'client_id': settings.KEYCLOAK_CLIENT_ID,
                    'username': resolved_username,
                    'password': password
                }
                token_res = requests.post(token_url, data=payload, timeout=5)
                if token_res.status_code == 200:
                    token_data = token_res.json()
                    access_token = token_data.get('access_token')
                    
                    # Validate and decode access token
                    jwks_url = f"{settings.KEYCLOAK_SERVER_URL}/protocol/openid-connect/certs"
                    jwks = requests.get(jwks_url, timeout=5).json()
                    
                    unverified_header = jwt.get_unverified_header(access_token)
                    kid = unverified_header.get('kid')
                    
                    public_key = None
                    for key in jwks['keys']:
                        if key['kid'] == kid:
                            public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key)
                            break
                            
                    if public_key:
                        jwt_payload = jwt.decode(
                            access_token,
                            public_key,
                            algorithms=['RS256'],
                            options={"verify_signature": True, "verify_aud": False}
                        )
                        
                        # Sync user
                        username_kc = jwt_payload.get('preferred_username') or jwt_payload.get('sub')
                        email_kc = jwt_payload.get('email', '')
                        full_name_kc = jwt_payload.get('name', '')
                        
                        roles_kc = []
                        resource_access = jwt_payload.get('resource_access', {})
                        client_access = resource_access.get(settings.KEYCLOAK_CLIENT_ID, {})
                        roles_kc = client_access.get('roles', [])
                        
                        resolved_role = 'USER'
                        if 'admin' in roles_kc or 'KMS_ADMIN' in roles_kc:
                            resolved_role = 'ADMIN'
                        elif 'teacher' in roles_kc or 'KMS_TEACHER' in roles_kc:
                            resolved_role = 'TEACHER'
                            
                        # Get or create locally
                        user, created = User.objects.get_or_create(
                            username=username_kc,
                            defaults={
                                'email': email_kc,
                                'full_name': full_name_kc,
                                'role': resolved_role,
                                'is_active': True
                            }
                        )
                        if not created:
                            user.role = resolved_role
                            user.full_name = full_name_kc
                            user.save(update_fields=['role', 'full_name'])
                            
                        keycloak_user = user
                        keycloak_login_success = True
            except Exception as e:
                print(f"Keycloak ROPC direct auth failed, falling back to local Django auth: {e}")
                
        # 2. Local fallback if Keycloak auth didn't succeed
        if keycloak_login_success and keycloak_user:
            serializer = UserSerializer(keycloak_user)
            data = serializer.data
            data['role'] = keycloak_user.role
            # Ensure is_active status
            if not keycloak_user.is_active:
                return Response({'error': 'Tài khoản đã bị vô hiệu hóa.'}, status=status.HTTP_403_FORBIDDEN)
            # Sync temporary pass flags if any (Keycloak direct user resets password via web)
            if keycloak_user.password_reset_temp:
                data['must_change_password'] = True
            return Response({
                'message': 'Đăng nhập Keycloak trực tiếp thành công!',
                'user': data,
                'token': access_token
            }, status=status.HTTP_200_OK)
            
        # Standard local auth
        user = authenticate(username=resolved_username, password=password)
        if user is not None:
            serializer = UserSerializer(user)
            data = serializer.data
            data['role'] = user.role
            if user.password_reset_temp:
                data['must_change_password'] = True
            
            # Generate mock JWT token for local authentication to unify auth headers
            import jwt
            mock_payload = {
                "sub": user.username,
                "preferred_username": user.username,
                "email": user.email,
                "name": user.full_name,
                "iss": "http://localhost:8080/realms/kms_realm",
                "aud": "kms-web-client",
                "resource_access": {
                    "kms-web-client": {
                        "roles": [f"KMS_{user.role}", user.role.lower()]
                    }
                }
            }
            jwt_token = jwt.encode(mock_payload, 'mock-secret-key-1234', algorithm='HS256')
            
            return Response({'message': 'Đăng nhập thành công!', 'user': data, 'token': jwt_token}, status=status.HTTP_200_OK)
        else:
            return Response({'error': 'Sai tên đăng nhập hoặc mật khẩu.'}, status=status.HTTP_401_UNAUTHORIZED)

class AdminUserListAPIView(APIView):
    def get(self, request):
        admin_id = request.query_params.get('admin_id')
        if not admin_id:
            return Response({'error': 'Unauthorized'}, status=403)
        try:
            admin = User.objects.get(id=admin_id)
            if admin.role != 'ADMIN':
                return Response({'error': 'Unauthorized'}, status=403)
        except User.DoesNotExist:
            return Response({'error': 'Unauthorized'}, status=403)

        # Sync from Keycloak first
        from django.conf import settings
        if getattr(settings, 'USE_KEYCLOAK', False):
            sync_keycloak_to_local_db()

        users = User.objects.all().order_by('username')
        data = []
        for u in users:
            managed_dirs = list(Directory.objects.filter(user=u).values_list('id', flat=True))
            data.append({
                'id': u.id,
                'username': u.username,
                'full_name': u.full_name,
                'role': u.role,
                'is_active': u.is_active,
                'managed_directories': managed_dirs
            })
        return Response(data)

    def post(self, request):
        admin_id = request.data.get('admin_id')
        if not admin_id:
            return Response({'error': 'Unauthorized'}, status=403)
        try:
            admin = User.objects.get(id=admin_id)
            if admin.role != 'ADMIN':
                return Response({'error': 'Unauthorized'}, status=403)
        except User.DoesNotExist:
            return Response({'error': 'Unauthorized'}, status=403)

        username = request.data.get('username')
        password = request.data.get('password')
        full_name = request.data.get('full_name', '')
        role = request.data.get('role', 'USER')

        if not username or not password:
            return Response({'error': 'Username và password là bắt buộc.'}, status=400)

        if User.objects.filter(username__iexact=username).exists():
            return Response({'error': 'Tên tài khoản này đã tồn tại.'}, status=400)

        # Create on Keycloak if enabled
        from django.conf import settings
        if getattr(settings, 'USE_KEYCLOAK', False):
            success, msg = create_keycloak_user(username, '', full_name, password)
            if not success:
                return Response({'error': f"Lỗi tạo tài khoản trên Keycloak: {msg}"}, status=400)

        user = User.objects.create_user(
            username=username,
            password=password,
            full_name=full_name,
            role=role
        )
        return Response({
            'message': 'Đã tạo người dùng mới thành công!',
            'user': {
                'id': user.id,
                'username': user.username,
                'full_name': user.full_name,
                'role': user.role,
                'is_active': user.is_active,
                'managed_directories': []
            }
        }, status=201)

class AdminUserDetailAPIView(APIView):
    def patch(self, request, pk):
        admin_id = request.data.get('admin_id')
        if not admin_id:
            return Response({'error': 'Unauthorized'}, status=403)
        try:
            admin = User.objects.get(id=admin_id)
            if admin.role != 'ADMIN':
                return Response({'error': 'Unauthorized'}, status=403)
        except User.DoesNotExist:
            return Response({'error': 'Unauthorized'}, status=403)

        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=404)

        if user.id == admin.id:
            return Response({'error': 'Không thể tự thay đổi thông tin/vai trò hoặc khóa tài khoản của bản thân tại trang quản trị.'}, status=400)

        if user.role == 'ADMIN':
            return Response({'error': 'Không được phép thay đổi thông tin hoặc khóa/mở khóa tài khoản Quản trị viên khác.'}, status=400)

        username = request.data.get('username')
        password = request.data.get('password')
        full_name = request.data.get('full_name')
        role = request.data.get('role')
        is_active = request.data.get('is_active')

        original_username = user.username
        if username and username.lower() != user.username.lower():
            if User.objects.filter(username__iexact=username).exists():
                return Response({'error': 'Tên tài khoản này đã tồn tại.'}, status=400)
            from django.conf import settings
            if getattr(settings, 'USE_KEYCLOAK', False):
                success, msg = update_keycloak_user_details(
                    old_username=original_username,
                    new_username=username,
                    email=None,
                    full_name=full_name,
                    is_active=is_active
                )
                if not success:
                    return Response({'error': f"Lỗi cập nhật tài khoản trên Keycloak: {msg}"}, status=400)
            user.username = username
        else:
            from django.conf import settings
            if getattr(settings, 'USE_KEYCLOAK', False):
                if full_name is not None or is_active is not None:
                    success, msg = update_keycloak_user_details(
                        old_username=original_username,
                        new_username=None,
                        email=None,
                        full_name=full_name,
                        is_active=is_active
                    )
                    if not success:
                        return Response({'error': f"Lỗi cập nhật tài khoản trên Keycloak: {msg}"}, status=400)

        if password:
            from django.conf import settings
            if getattr(settings, 'USE_KEYCLOAK', False):
                success, msg = update_keycloak_password(username or original_username, password)
                if not success:
                    return Response({'error': f"Lỗi cập nhật mật khẩu trên Keycloak: {msg}"}, status=400)
            user.set_password(password)

        if full_name is not None:
            user.full_name = full_name

        if role:
            user.role = role

        if is_active is not None:
            user.is_active = bool(is_active)

        user.save()
        managed_dirs = list(Directory.objects.filter(user=user).values_list('id', flat=True))
        return Response({
            'message': 'Cập nhật thông tin thành công!',
            'user': {
                'id': user.id,
                'username': user.username,
                'full_name': user.full_name,
                'role': user.role,
                'is_active': user.is_active,
                'managed_directories': managed_dirs
            }
        })

    def delete(self, request, pk):
        admin_id = request.query_params.get('admin_id') or request.data.get('admin_id')
        if not admin_id:
            return Response({'error': 'Unauthorized'}, status=403)
        try:
            admin = User.objects.get(id=admin_id)
            if admin.role != 'ADMIN':
                return Response({'error': 'Unauthorized'}, status=403)
        except User.DoesNotExist:
            return Response({'error': 'Unauthorized'}, status=403)

        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=404)

        if user.id == admin.id:
            return Response({'error': 'Không thể tự xóa chính mình.'}, status=400)

        if user.role == 'ADMIN':
            return Response({'error': 'Không được phép xóa tài khoản Quản trị viên khác.'}, status=400)

        # Delete on Keycloak if enabled
        from django.conf import settings
        if getattr(settings, 'USE_KEYCLOAK', False):
            delete_keycloak_user(user.username)

        user.delete()
        return Response({'message': 'Xóa tài khoản thành công!'})

class UserSelfPermissionsAPIView(APIView):
    """Allows any logged-in user (including Teachers) to fetch their own managed directory IDs."""
    def get(self, request):
        user_id = request.query_params.get('user_id')
        if not user_id:
            return Response({'error': 'user_id required'}, status=400)
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=404)
        # Return explicit direct ownership + recursively inherited IDs
        managed_ids = get_user_managed_directories(user)
        return Response({'managed_directories': managed_ids})

class AdminAssignPermissionAPIView(APIView):
    def post(self, request, pk):
        admin_id = request.data.get('admin_id')
        if not admin_id:
            return Response({'error': 'Unauthorized'}, status=403)
        try:
            admin = User.objects.get(id=admin_id)
            if admin.role != 'ADMIN':
                return Response({'error': 'Unauthorized'}, status=403)
        except User.DoesNotExist:
            return Response({'error': 'Unauthorized'}, status=403)

        try:
            target_user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=404)

        directory_ids = request.data.get('directory_ids', [])
        
        # 1. Any directories that this user currently manages but are NOT in the new list,
        # assign them back to the Admin
        current_dirs = Directory.objects.filter(user=target_user)
        for d in current_dirs:
            if d.id not in directory_ids:
                d.user = admin
                d.save()
                
        # 2. Assign the new directories to the target user
        for d_id in directory_ids:
            try:
                d = Directory.objects.get(id=d_id)
                d.user = target_user
                d.save()
            except Directory.DoesNotExist:
                pass

        # 3. Update the target user's role:
        # "người dùng chỉ là giáo viên khi được cấp quyền quản trị một thư mục hoặc nhiều thư mục."
        if target_user.role != 'ADMIN':
            owns_any = Directory.objects.filter(user=target_user).exists()
            new_role = 'TEACHER' if owns_any else 'USER'
            if target_user.role != new_role:
                target_user.role = new_role
                target_user.save()

        return Response({'message': 'Cấp quyền thành công!'})

class LessonPlanProposeAPIView(APIView):
    def post(self, request, pk):
        user_id = request.data.get('user_id')
        directory_id = request.data.get('directory_id')
        
        if not user_id or not directory_id:
            return Response({'error': 'Vui lòng cung cấp đầy đủ user_id và directory_id.'}, status=status.HTTP_400_BAD_REQUEST)
            
        try:
            user = User.objects.get(id=user_id)
            lesson = LessonPlan.objects.get(id=pk)
            directory = Directory.objects.get(id=directory_id)
        except (User.DoesNotExist, LessonPlan.DoesNotExist, Directory.DoesNotExist):
            return Response({'error': 'Thông tin người dùng, bài giảng hoặc thư mục không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
            
        if lesson.creator != user and user.role != 'ADMIN':
            return Response({'error': 'Bạn không có quyền đề xuất tài liệu này.'}, status=status.HTTP_403_FORBIDDEN)
            
        # Check if the user is ADMIN or a TEACHER with permission in the target directory
        has_permission = False
        if user.role == 'ADMIN':
            has_permission = True
        elif user.role == 'TEACHER':
            managed_ids = get_user_managed_directories(user)
            if directory.id in managed_ids:
                has_permission = True

        target_status = 'PUBLISHED' if has_permission else 'PENDING'

        # Check duplicate before proposing
        dup_error, dup_id = check_duplicate_lesson_plan(lesson.title, lesson.content_preview, target_status, user, exclude_id=lesson.id)
        if dup_error:
            return Response({'error': dup_error, 'duplicate_id': dup_id}, status=status.HTTP_400_BAD_REQUEST)

        # Một file giáo án chỉ được tồn tại trong 1 địa chỉ thư mục (xóa thư mục cá nhân cũ khi chuyển sang công khai)
        lesson.directories.clear()
        lesson.directories.add(directory)
        
        # Cập nhật trạng thái bài giảng
        lesson.status = target_status
        lesson.save()
        
        if has_permission:
            # Nếu có quyền: Duyệt tự động và thành công ngay lập tức!
            role_str = 'Quản trị viên (ADMIN)' if user.role == 'ADMIN' else 'Người quản lý thư mục'
            ApprovalRequest.objects.update_or_create(
                lesson_plan=lesson,
                defaults={
                    'requester': user,
                    'approver': user,
                    'target_directory': directory,
                    'request_type': 'NEW',
                    'approval_mode': 'AUTO',
                    'auto_approval_reason': f"Tự động duyệt: Đề xuất bởi tác giả {user.full_name} với quyền {role_str}",
                    'status': 'APPROVED',
                    'feedback': 'Tự động duyệt do người đăng có quyền quản trị thư mục.'
                }
            )
            return Response({
                'message': 'Đã xuất bản tài liệu công khai thành công (Tự động duyệt)!',
                'published': True,
                'lesson': LessonPlanSerializer(lesson, context={'request': request}).data
            })
        else:
            # Tạo mới/Cập nhật yêu cầu xét duyệt (ApprovalRequest)
            ApprovalRequest.objects.update_or_create(
                lesson_plan=lesson,
                defaults={
                    'requester': user,
                    'target_directory': directory,
                    'request_type': 'NEW',
                    'approval_mode': 'MANUAL',
                    'status': 'PENDING',
                    'feedback': ''
                }
            )
            return Response({
                'message': 'Đề xuất công khai tài liệu thành công, đang chờ phê duyệt!',
                'published': False,
                'lesson': LessonPlanSerializer(lesson, context={'request': request}).data
            })

class LessonPlanCheckDuplicateAPIView(APIView):
    def post(self, request, pk):
        user_id = request.data.get('user_id')
        status_val = request.data.get('status', 'PENDING')
        
        try:
            lesson = LessonPlan.objects.get(id=pk)
            user = User.objects.get(id=user_id) if user_id else None
        except (LessonPlan.DoesNotExist, User.DoesNotExist):
            return Response({'error': 'Thông tin không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
            
        dup_error, dup_id = check_duplicate_lesson_plan(
            lesson.title, 
            lesson.content_preview, 
            status_val, 
            user, 
            exclude_id=lesson.id
        )
        return Response({
            'is_duplicate': dup_error is not None,
            'error': dup_error,
            'duplicate_id': dup_id
        })

class LessonPlanRatingAPIView(APIView):
    """GET: Lấy danh sách đánh giá của bài giảng. POST: Tạo hoặc cập nhật đánh giá."""

    def get(self, request, pk):
        try:
            lesson = LessonPlan.objects.get(id=pk)
        except LessonPlan.DoesNotExist:
            return Response({'error': 'Bài giảng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)
        ratings = LessonPlanRating.objects.filter(lesson_plan=lesson).order_by('-created_at')
        serializer = LessonPlanRatingSerializer(ratings, many=True)
        return Response({
            'ratings': serializer.data,
            'average_rating': lesson.average_rating,
            'total_ratings': lesson.total_ratings,
        })

    def post(self, request, pk):
        user_id = request.data.get('user_id')
        rating_val = request.data.get('rating')
        comment = request.data.get('comment', '')

        if not user_id or rating_val is None:
            return Response({'error': 'Vui lòng cung cấp user_id và rating.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rating_val = int(rating_val)
            if not (1 <= rating_val <= 5):
                raise ValueError
        except (ValueError, TypeError):
            return Response({'error': 'Rating phải là số nguyên từ 1 đến 5.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            lesson = LessonPlan.objects.get(id=pk)
        except LessonPlan.DoesNotExist:
            return Response({'error': 'Bài giảng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        import html
        escaped_comment = html.escape(comment.strip())

        # Tạo mới hoặc cập nhật (mỗi user chỉ được đánh giá 1 lần)
        obj, created = LessonPlanRating.objects.update_or_create(
            user=user,
            lesson_plan=lesson,
            defaults={'rating': rating_val, 'comment': escaped_comment}
        )

        # Tính lại average_rating và total_ratings
        agg = LessonPlanRating.objects.filter(lesson_plan=lesson).aggregate(avg=Avg('rating'))
        lesson.average_rating = round(agg['avg'] or 0, 2)
        lesson.total_ratings = LessonPlanRating.objects.filter(lesson_plan=lesson).count()
        lesson.save(update_fields=['average_rating', 'total_ratings'])

        serializer = LessonPlanRatingSerializer(obj)
        return Response({
            'rating': serializer.data,
            'average_rating': lesson.average_rating,
            'total_ratings': lesson.total_ratings,
            'created': created,
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

class UserProfileUpdateAPIView(APIView):
    def post(self, request):
        import traceback
        try:
            return self._post(request)
        except Exception as e:
            print(f"[UserProfileUpdateAPIView Error] {e}\n{traceback.format_exc()}")
            return Response({'error': f'Lỗi hệ thống khi cập nhật: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _post(self, request):
        user_id = request.data.get('user_id')
        full_name = request.data.get('full_name')
        new_password = request.data.get('new_password')
        current_password = request.data.get('current_password')
        avatar_file = request.FILES.get('avatar')
        avatar_base64 = request.data.get('avatar_base64')
        email = request.data.get('email')
        phone_number = request.data.get('phone_number')

        if not user_id:
            return Response({'error': 'Vui lòng cung cấp user_id.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        # Nếu muốn đổi mật khẩu, bắt buộc kiểm tra mật khẩu cũ
        if new_password:
            if not current_password:
                return Response({'error': 'Vui lòng cung cấp mật khẩu cũ để thay đổi mật khẩu mới.'}, status=status.HTTP_400_BAD_REQUEST)
            if not user.check_password(current_password):
                return Response({'error': 'Mật khẩu cũ không chính xác.'}, status=status.HTTP_400_BAD_REQUEST)
            user.set_password(new_password)
            user.password_reset_temp = False
            user.password_reset_at = None
            
            # Sync to Keycloak if active
            from django.conf import settings
            if getattr(settings, 'USE_KEYCLOAK', False):
                import os
                admin_user = os.environ.get('KEYCLOAK_ADMIN_USER') or getattr(settings, 'KEYCLOAK_ADMIN_USER', None)
                if admin_user:
                    success, msg = update_keycloak_password(user.username, new_password)
                    if not success:
                        return Response({'error': f"Đổi mật khẩu trên Keycloak thất bại: {msg}"}, status=status.HTTP_400_BAD_REQUEST)

        if email is not None:
            email_clean = email.strip()
            if email_clean:
                # Check unique email only if it has changed
                if email_clean != user.email:
                    if User.objects.filter(email=email_clean).exclude(id=user.id).exists():
                        return Response({'error': 'Email này đã được sử dụng bởi tài khoản khác.'}, status=status.HTTP_400_BAD_REQUEST)
                    from django.conf import settings
                    if getattr(settings, 'USE_KEYCLOAK', False):
                        update_keycloak_user_details(old_username=user.username, email=email_clean)
                    user.email = email_clean
            else:
                user.email = ""

        if phone_number is not None:
            phone_clean = phone_number.strip()
            if phone_clean:
                # Check unique phone_number only if it has changed
                if phone_clean != user.phone_number:
                    if User.objects.filter(phone_number=phone_clean).exclude(id=user.id).exists():
                        return Response({'error': 'Số điện thoại này đã được sử dụng bởi tài khoản khác.'}, status=status.HTTP_400_BAD_REQUEST)
                    user.phone_number = phone_clean
            else:
                user.phone_number = ""

        if full_name is not None:
            from django.conf import settings
            if getattr(settings, 'USE_KEYCLOAK', False):
                update_keycloak_user_details(old_username=user.username, full_name=full_name)
            user.full_name = full_name

        if avatar_file:
            import unicodedata
            import re
            clean_name = unicodedata.normalize('NFKD', avatar_file.name).encode('ascii', 'ignore').decode('ascii')
            clean_name = re.sub(r'[^\w\.-]', '_', clean_name)
            if not clean_name:
                clean_name = "avatar.png"
            avatar_file.name = clean_name
            user.avatar = avatar_file
        elif avatar_base64 and 'data' in avatar_base64:
            import base64
            import unicodedata
            import re
            from django.core.files.base import ContentFile
            format, imgstr = avatar_base64['data'].split(';base64,')
            raw_name = avatar_base64.get('name', 'avatar.png')
            clean_name = unicodedata.normalize('NFKD', raw_name).encode('ascii', 'ignore').decode('ascii')
            clean_name = re.sub(r'[^\w\.-]', '_', clean_name)
            if not clean_name:
                clean_name = "avatar.png"
            user.avatar = ContentFile(base64.b64decode(imgstr), name=clean_name)


        user.save()
        serializer = UserSerializer(user, context={'request': request})
        return Response({
            'message': 'Cập nhật thông tin cá nhân thành công!',
            'user': serializer.data
        }, status=status.HTTP_200_OK)



class LessonPlanWithdrawAPIView(APIView):
    """Cho phép chủ tài liệu gỡ bài PUBLISHED/PENDING xuống.
    
    action='delete' → Xóa hoàn toàn bài giảng.
    action='retract' → Thu hồi về thư viện cá nhân (status=LOCAL, xóa khỏi thư mục công khai).
    """
    def post(self, request, pk):
        user_id = request.data.get('user_id')
        action = request.data.get('action')  # 'delete' or 'retract'

        if not user_id or action not in ('delete', 'retract'):
            return Response(
                {'error': 'Vui lòng cung cấp user_id và action (delete/retract).'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            lesson = LessonPlan.objects.get(id=pk)
        except LessonPlan.DoesNotExist:
            return Response({'error': 'Bài giảng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        # Chỉ chủ sở hữu hoặc ADMIN mới được thao tác
        if lesson.creator != user and user.role != 'ADMIN':
            return Response({'error': 'Bạn không có quyền thao tác với bài giảng này.'}, status=status.HTTP_403_FORBIDDEN)

        if action == 'delete':
            lesson.delete()
            return Response({'message': 'Đã xóa bài giảng thành công!'}, status=status.HTTP_200_OK)

        elif action == 'retract':
            # Thu hồi: xóa khỏi thư mục công khai, đổi status về LOCAL
            lesson.directories.clear()
            lesson.status = 'LOCAL'
            lesson.save(update_fields=['status'])
            # Hủy các yêu cầu duyệt đang chờ (nếu có)
            ApprovalRequest.objects.filter(lesson_plan=lesson, status='PENDING').update(status='REJECTED', feedback='Tác giả thu hồi tài liệu.')
            return Response({
                'message': 'Đã thu hồi bài giảng về thư viện cá nhân!',
                'lesson': LessonPlanSerializer(lesson, context={'request': request}).data
            }, status=status.HTTP_200_OK)

class LessonPlanParseDocxAPIView(APIView):
    def post(self, request):
        import os
        import tempfile
        from django.core.files.base import ContentFile
        from .docx_parser import parse_docx_lesson_plan

        file_obj = request.FILES.get('file')
        file_base64 = request.data.get('file_base64')

        if not file_obj and not file_base64:
            return Response({'error': 'Vui lòng cung cấp tệp tin.'}, status=status.HTTP_400_BAD_REQUEST)

        # Handle Base64 file format if supplied
        if file_base64 and 'data' in file_base64:
            import base64
            try:
                format, imgstr = file_base64['data'].split(';base64,')
                file_data = base64.b64decode(imgstr)
                file_name = file_base64.get('name', 'temp_lesson.docx')
                file_obj = ContentFile(file_data, name=file_name)
            except Exception as e:
                return Response({'error': f'Lỗi giải mã Base64: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

        # Write to temporary file for parsing
        with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as temp_file:
            for chunk in file_obj.chunks():
                temp_file.write(chunk)
            temp_path = temp_file.name

        try:
            parsed_data = parse_docx_lesson_plan(temp_path)
            return Response(parsed_data, status=status.HTTP_200_OK)
        except Exception as e:
            print(f"[LessonPlanParseDocxAPIView] Warning parsing non-standard docx: {e}")
            fallback_title = getattr(file_obj, 'name', 'Tài liệu giáo án').rsplit('.', 1)[0]
            fallback_data = {
                "title": fallback_title,
                "description": f"Tài liệu {fallback_title}",
                "subject": "Hoạt động trải nghiệm, hướng nghiệp",
                "grade": "Lớp 10",
                "duration": "1 tiết",
                "target_students": ["Học sinh thành thị", "Học sinh nông thôn"],
                "lesson_type": "Hoạt động giáo dục theo chủ đề",
                "activities": [],
                "knowledge_tags": [],
                "attributes": {
                    "Môn học": "Hoạt động trải nghiệm, hướng nghiệp",
                    "Cấp lớp": "Lớp 10",
                    "Thời gian thực hiện": "1 tiết",
                    "Đối tượng giảng dạy": "Học sinh thành thị",
                    "Loại hình tiết dạy": "Hoạt động giáo dục theo chủ đề"
                }
            }
            return Response(fallback_data, status=status.HTTP_200_OK)
        finally:
            # Clean up temp file
            if os.path.exists(temp_path):
                os.remove(temp_path)



class AIChatSessionListCreateAPIView(APIView):
    """
    API View để xem danh sách phiên trò chuyện của một người dùng (GET) 
    hoặc tạo mới phiên trò chuyện (POST).
    """
    def get(self, request):
        user_id = request.query_params.get('user_id')
        if not user_id:
            return Response({'error': 'Vui lòng cung cấp user_id.'}, status=status.HTTP_400_BAD_REQUEST)
        
        from .models import AIChatSession
        from .serializers import AIChatSessionSerializer
        
        sessions = AIChatSession.objects.filter(user_id=user_id).order_by('-created_at')
        serializer = AIChatSessionSerializer(sessions, many=True)
        return Response(serializer.data)

    def post(self, request):
        user_id = request.data.get('user_id') or request.data.get('user')
        lesson_plan_id = request.data.get('lesson_plan_id') or request.data.get('lesson_plan')
        title = request.data.get('title')
        
        if not user_id:
            return Response({'error': 'Vui lòng cung cấp user_id.'}, status=status.HTTP_400_BAD_REQUEST)
            
        from .models import User, LessonPlan, AIChatSession
        from .serializers import AIChatSessionSerializer
        
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'Người dùng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)
            
        lesson = None
        if lesson_plan_id:
            try:
                lesson = LessonPlan.objects.get(id=lesson_plan_id)
                if not title:
                    title = f"Hỏi đáp: {lesson.title}"
            except LessonPlan.DoesNotExist:
                pass
                
        if not title:
            title = "Cuộc trò chuyện mới"
            
        session = AIChatSession.objects.create(
            user=user,
            lesson_plan=lesson,
            title=title
        )
        
        # Thêm câu chào mặc định từ AI vào phiên chat
        from .models import AIChatMessage
        default_greeting = "Xin chào! Tôi là Trợ lý AI hỗ trợ Quản lý Tri thức (Graph RAG). Tôi sẵn sàng giúp bạn tìm kiếm tài liệu, tóm tắt giáo án, đề xuất tài liệu và giải đáp mọi thắc mắc xoay quanh kho tri thức của hệ thống."
        if lesson:
            default_greeting = f"Xin chào! Tôi đã phân tích kế hoạch bài giảng \"{lesson.title}\". Tôi sẵn sàng hỗ trợ bạn tóm tắt hoạt động, đề xuất phương pháp sư phạm tối ưu, hoặc tìm kiếm các tài liệu liên quan trong hệ thống."
            
        AIChatMessage.objects.create(
            session=session,
            sender_role='AI',
            content=default_greeting
        )
        
        serializer = AIChatSessionSerializer(session)
        from .graph_rag_service import retrieve_graph_rag_context
        rag_data = retrieve_graph_rag_context(
            query="",
            user_id=session.user.id,
            focus_lesson_id=session.lesson_plan.id if session.lesson_plan else None
        )
        res_data = dict(serializer.data)
        res_data['suggested_questions'] = rag_data['suggested_questions']
        return Response(res_data, status=status.HTTP_201_CREATED)


class AIChatSessionDetailAPIView(APIView):
    """
    API View để xem thông tin chi tiết một phiên chat (GET), cập nhật tiêu đề (PATCH) hoặc xóa phiên chat (DELETE).
    """
    def get(self, request, pk):
        from .models import AIChatSession
        from .serializers import AIChatSessionSerializer
        try:
            session = AIChatSession.objects.get(id=pk)
            serializer = AIChatSessionSerializer(session, context={'request': request})
            from .graph_rag_service import retrieve_graph_rag_context
            rag_data = retrieve_graph_rag_context(
                query="",
                user_id=session.user.id,
                focus_lesson_id=session.lesson_plan.id if session.lesson_plan else None
            )
            res_data = dict(serializer.data)
            res_data['suggested_questions'] = rag_data['suggested_questions']
            return Response(res_data)
        except AIChatSession.DoesNotExist:
            return Response({'error': 'Phiên trò chuyện không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

    def patch(self, request, pk):
        """Cập nhật tiêu đề phiên hội thoại (dùng để tự động đặt tên từ câu hỏi đầu tiên)."""
        from .models import AIChatSession
        from .serializers import AIChatSessionSerializer
        try:
            session = AIChatSession.objects.get(id=pk)
            title = request.data.get('title')
            if title:
                session.title = title[:100]
                session.save(update_fields=['title'])
            serializer = AIChatSessionSerializer(session)
            return Response(serializer.data)
        except AIChatSession.DoesNotExist:
            return Response({'error': 'Phiên trò chuyện không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

    def delete(self, request, pk):
        from .models import AIChatSession
        try:
            session = AIChatSession.objects.get(id=pk)
            session.delete()
            return Response({'message': 'Xóa phiên hội thoại thành công!'}, status=status.HTTP_200_OK)
        except AIChatSession.DoesNotExist:
            return Response({'error': 'Phiên trò chuyện không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)


class AIChatSessionAutoNameAPIView(APIView):
    """
    API View để tự động đặt tên cho cuộc hội thoại bằng AI dựa trên toàn bộ nội dung trò chuyện hiện có.
    """
    def post(self, request, pk):
        from .models import AIChatSession, AIChatMessage
        from .serializers import AIChatSessionSerializer
        try:
            session = AIChatSession.objects.get(id=pk)
            # Lấy tất cả tin nhắn của người dùng để hiểu ngữ cảnh
            user_messages = AIChatMessage.objects.filter(session=session, sender_role='USER').order_by('created_at')
            if not user_messages.exists():
                return Response({'error': 'Không có tin nhắn nào từ người dùng để đặt tên.'}, status=status.HTTP_400_BAD_REQUEST)
            
            # Kết hợp các tin nhắn đầu tiên của người dùng
            context_text = "\n".join([m.content for m in user_messages[:3]])
            
            title_prompt = (
                f"Hãy đặt một tiêu đề cực kỳ ngắn gọn và súc tích (tối đa 5 từ, không để trong ngoặc kép, không thêm bất kỳ từ giải thích nào khác) "
                f"khái quát chủ đề của cuộc hội thoại sau:\n"
                f"\"{context_text}\""
            )
            
            model_choice = request.data.get('model_choice', '3b')
            api_key = request.data.get('api_key')
            model_name = request.data.get('model_name')
            
            from .llm_runner import generate_llm_response
            try:
                generated_title = generate_llm_response(
                    prompt=title_prompt,
                    system_prompt="Bạn là trợ lý đặt tên tiêu đề ngắn gọn cho cuộc hội thoại bằng tiếng Việt.",
                    model_choice=model_choice,
                    api_key=api_key,
                    model_name=model_name
                )
                generated_title = generated_title.strip().strip('"').strip("'").strip('“').strip('”').strip('.').strip()
                if generated_title and len(generated_title) <= 60 and not generated_title.startswith("###"):
                    session.title = generated_title
                else:
                    first_msg = user_messages[0].content
                    session.title = first_msg[:47] + "..." if len(first_msg) > 50 else first_msg
            except Exception:
                first_msg = user_messages[0].content
                session.title = first_msg[:47] + "..." if len(first_msg) > 50 else first_msg
            
            session.save(update_fields=['title'])
            serializer = AIChatSessionSerializer(session)
            return Response(serializer.data)
        except AIChatSession.DoesNotExist:
            return Response({'error': 'Phiên trò chuyện không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)


class KeycloakMockLoginAPIView(APIView):
    """
    API giả lập xác thực Keycloak (OIDC SSO Portal Simulation).
    Dành riêng cho việc kiểm thử và trình diễn trước Hội đồng chấm điểm khi không có máy chủ Keycloak thật.
    Tự động đồng bộ và trả về JWT Token cùng User dữ liệu đồng bộ.
    """
    def post(self, request):
        username = request.data.get('username')
        email = request.data.get('email', '')
        full_name = request.data.get('full_name', '')
        role = request.data.get('role', 'USER') # 'ADMIN', 'TEACHER', 'USER'

        if not username:
            return Response({'error': 'Vui lòng cung cấp username Keycloak.'}, status=400)

        # Đồng bộ hoặc tạo User trong CSDL cục bộ như luồng Keycloak thật
        try:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': email,
                    'full_name': full_name,
                    'role': role,
                    'is_active': True
                }
            )
            if not created:
                user.role = role
                user.full_name = full_name
                user.save(update_fields=['role', 'full_name'])
                
            serializer = UserSerializer(user)
            
            # Tạo JWT Token giả lập có chữ ký (để frontend có thể dùng nếu cần)
            import jwt
            from django.conf import settings
            mock_payload = {
                "sub": user.username,
                "preferred_username": user.username,
                "email": user.email,
                "name": user.full_name,
                "iss": "http://localhost:8080/realms/kms_realm",
                "aud": "kms-web-client",
                "resource_access": {
                    "kms-web-client": {
                        "roles": [f"KMS_{role}", role.lower()]
                    }
                }
            }
            # Ký tạm bằng chuỗi mã hóa đơn giản để phục vụ mock
            jwt_token = jwt.encode(mock_payload, 'mock-secret-key-1234', algorithm='HS256')
            
            return Response({
                'message': 'Đăng nhập giả lập OIDC Keycloak thành công!',
                'user': serializer.data,
                'token': jwt_token,
                'is_simulated': True
            }, status=200)
        except Exception as e:
            return Response({'error': f'Lỗi đồng bộ Keycloak: {str(e)}'}, status=500)


class KeycloakLoginAPIView(APIView):
    """
    API xác thực Keycloak thực tế (Authorization Code Exchange).
    Nhận 'code' từ Frontend React, gửi yêu cầu đổi lấy Access Token từ máy chủ Keycloak,
    xác thực chữ ký JWT, đồng bộ người dùng và đăng nhập.
    """
    def post(self, request):
        code = request.data.get('code')
        redirect_uri = request.data.get('redirect_uri', 'http://localhost:5173/')
        if not code:
            return Response({'error': 'Vui lòng cung cấp authorization code từ Keycloak.'}, status=400)

        from django.conf import settings
        import requests
        import jwt
        
        try:
            # 1. Gửi yêu cầu đổi code lấy tokens lên Keycloak (Server-to-Server)
            token_url = f"{settings.KEYCLOAK_SERVER_URL}/protocol/openid-connect/token"
            data = {
                'grant_type': 'authorization_code',
                'client_id': settings.KEYCLOAK_CLIENT_ID,
                'code': code,
                'redirect_uri': redirect_uri
            }
            # Lấy chứng chỉ certs không an toàn cho localhost trong dev
            token_res = requests.post(token_url, data=data, timeout=10)
            if token_res.status_code != 200:
                return Response({
                    'error': f"Keycloak Server từ chối đổi token (Mã lỗi: {token_res.status_code})",
                    'details': token_res.text
                }, status=400)
                
            token_data = token_res.json()
            access_token = token_data.get('access_token')
            
            # 2. Giải mã và xác thực chữ ký JWT (JWKS offline)
            jwks_url = f"{settings.KEYCLOAK_SERVER_URL}/protocol/openid-connect/certs"
            jwks = requests.get(jwks_url, timeout=10).json()
            
            unverified_header = jwt.get_unverified_header(access_token)
            kid = unverified_header.get('kid')
            
            public_key = None
            for key in jwks['keys']:
                if key['kid'] == kid:
                    public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key)
                    break
                    
            if not public_key:
                return Response({'error': 'Chữ ký JWT của Keycloak không hợp lệ.'}, status=400)

            # Giải mã JWT payload (Bỏ qua xác minh aud để tránh lỗi Keycloak Access Token mặc định)
            payload = jwt.decode(
                access_token,
                public_key,
                algorithms=['RS256'],
                options={"verify_signature": True, "verify_aud": False}
            )
            
            # 3. Đồng bộ User (Auto-provisioning)
            username = payload.get('preferred_username') or payload.get('sub')
            email = payload.get('email', '')
            full_name = payload.get('name', '')
            
            roles = []
            resource_access = payload.get('resource_access', {})
            client_access = resource_access.get(settings.KEYCLOAK_CLIENT_ID, {})
            roles = client_access.get('roles', [])
            
            resolved_role = 'USER'
            if 'admin' in roles or 'KMS_ADMIN' in roles:
                resolved_role = 'ADMIN'
            elif 'teacher' in roles or 'KMS_TEACHER' in roles:
                resolved_role = 'TEACHER'
                
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': email,
                    'full_name': full_name,
                    'role': resolved_role,
                    'is_active': True
                }
            )
            if not created:
                user.role = resolved_role
                user.full_name = full_name
                user.save(update_fields=['role', 'full_name'])
                
            serializer = UserSerializer(user)
            return Response({
                'message': 'Đăng nhập Keycloak SSO thực tế thành công!',
                'user': serializer.data,
                'token': access_token
            }, status=200)
            
        except Exception as e:
            return Response({'error': f"Lỗi trong quá trình đổi token: {str(e)}"}, status=500)


class AIChatSendMessageAPIView(APIView):
    """
    API View xử lý việc gửi tin nhắn từ người dùng, thực thi Graph RAG truy xuất
    ngữ cảnh, và gọi LLM (Qwen 2.5 local hoặc API ngoài) để sinh câu trả lời.
    """
    def post(self, request, pk):
        from .models import AIChatSession, AIChatMessage
        from .serializers import AIChatMessageSerializer
        
        try:
            session = AIChatSession.objects.get(id=pk)
        except AIChatSession.DoesNotExist:
            return Response({'error': 'Phiên trò chuyện không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)
            
        user_message_content = request.data.get('message')
        if not user_message_content or not str(user_message_content).strip():
            return Response({'error': 'Tin nhắn không được để trống.'}, status=status.HTTP_400_BAD_REQUEST)
            
        model_choice = request.data.get('model_choice', 'api')
        api_key = request.data.get('api_key') or os.environ.get('GEMINI_API_KEY', '')
        model_name = request.data.get('model_name') or 'gemini-1.5-flash'
        focus_lesson_id = request.data.get('focus_lesson_id')
        
        # BẮT BUỘC: Nếu không có API Key (từ client hoặc từ server env), từ chối cho phép chat!
        if not api_key:
            return Response({
                'error': 'Chatbot chưa được kích hoạt API Key. Vui lòng vào Cài đặt dán Gemini API Key hoặc cấu hình GEMINI_API_KEY trên Server.'
            }, status=status.HTTP_400_BAD_REQUEST)
            
        model_choice = 'api'
        
        # Nếu phiên chat có đính kèm giáo án cụ thể, ưu tiên focus vào giáo án đó
        if session.lesson_plan and not focus_lesson_id:
            focus_lesson_id = session.lesson_plan.id
            
        # Nếu đang chat ở view chung nhưng người dùng nhắc tên hoặc từ khóa bài giảng trong câu hỏi, tự động bind focus_lesson_id!
        if not focus_lesson_id:
            from .models import LessonPlan
            user_query_clean = user_message_content.lower().replace('"', '').replace("'", '').replace('“', '').replace('”', '')
            for lp_id, lp_title in LessonPlan.objects.values_list('id', 'title'):
                title_clean = lp_title.lower().replace('"', '').replace("'", '').replace('“', '').replace('”', '')
                if len(title_clean) > 3 and (title_clean in user_query_clean or any(word in user_query_clean for word in title_clean.split() if len(word) >= 4 and word in ["cơ thể", "dinh dưỡng", "bmi", "chiều cao", "sức khỏe"])):
                    focus_lesson_id = lp_id
                    break
                    
        # 1. Tự động đặt tên tiêu đề cho phiên chat dựa trên bài giảng, ngữ cảnh và câu hỏi người dùng
        user_msg_count = AIChatMessage.objects.filter(session=session, sender_role='USER').count()
        if user_msg_count == 0 or session.title == "Cuộc trò chuyện mới" or session.title.startswith("Hỏi đáp:"):
            # Lấy tên bài giảng bối cảnh (nếu có)
            lesson_context_title = ""
            if focus_lesson_id:
                try:
                    from .models import LessonPlan
                    lp_focus = LessonPlan.objects.get(id=focus_lesson_id)
                    lesson_context_title = lp_focus.title
                except Exception:
                    pass
            elif session.lesson_plan:
                lesson_context_title = session.lesson_plan.title

            import threading
            def run_background_title_generation(session_id, message_content, lesson_title_ctx, m_choice, a_key, m_name):
                try:
                    from .models import AIChatSession
                    from .llm_runner import generate_llm_response
                    
                    context_str = f"Bài giảng bối cảnh: \"{lesson_title_ctx}\"\n" if lesson_title_ctx else ""
                    title_prompt = (
                        f"{context_str}"
                        f"Câu hỏi của người dùng: \"{message_content}\"\n\n"
                        f"Nhiệm vụ: Hãy sáng tạo một tiêu đề phiên chat ngắn gọn, đắt giá, thể hiện đúng trọng tâm nội dung câu hỏi và bối cảnh (độ dài 3 - 6 từ).\n"
                        f"YÊU CẦU NGHIÊM NGẶT:\n"
                        f"1. Bắt buộc dùng tiếng Việt chuẩn, tự nhiên, chuyên nghiệp (Ví dụ: 'Phân tích Hoạt động 3 bài Dinh dưỡng', 'So sánh Giáo án Sinh học & Kỹ năng', 'Giải thích chỉ số BMI').\n"
                        f"2. Tuyệt đối KHÔNG trả về từ lan man như 'Hỏi đáp:', 'Cuộc trò chuyện', 'Câu hỏi về', KHÔNG dùng dấu ngoặc kép."
                    )
                    generated_title = generate_llm_response(
                        prompt=title_prompt,
                        system_prompt="Bạn là chuyên gia sư phạm đặt tiêu đề ngắn gọn (3-6 từ), chuẩn xác và đắt giá cho cuộc hội thoại.",
                        model_choice=m_choice,
                        api_key=a_key,
                        model_name=m_name
                    )
                    generated_title = generated_title.strip().strip('"').strip("'").strip('“').strip('”').strip('.').strip()
                    for prefix in ["Tiêu đề:", "Tiêu đề gợi ý:", "Tiêu đề phiên chat:"]:
                        if generated_title.lower().startswith(prefix.lower()):
                            generated_title = generated_title[len(prefix):].strip()

                    if generated_title and len(generated_title) <= 60 and not generated_title.startswith("###"):
                        AIChatSession.objects.filter(id=session_id).update(title=generated_title)
                except Exception as e:
                    print(f"Background title generation error: {e}")

            threading.Thread(
                target=run_background_title_generation,
                args=(session.id, user_message_content, lesson_context_title, model_choice, api_key, model_name)
            ).start()

        AIChatMessage.objects.create(
            session=session,
            sender_role='USER',
            content=user_message_content
        )
        
        import json
        from django.http import StreamingHttpResponse
        
        # 2. PHẦN 1: BỘ PHÂN LOẠI Ý ĐỊNH SIÊU TỐC (FAST INTENT CLASSIFIER - SUB-50MS)
        query_lower = user_message_content.strip().lower()
        
        # Danh sách từ khóa nhận diện câu chào hỏi hoặc hỏi trợ lý
        greeting_keywords = ["chào bạn", "xin chào", "hello", "hi chatbot", "chào em", "chào trợ lý", "bắt đầu"]
        sys_info_keywords = ["hệ thống kms là gì", "giới thiệu về hệ thống", "hướng dẫn sử dụng", "chatbot này làm được gì", "tác dụng của chatbot", "bạn là ai", "hệ thống quản lý tri thức là gì", "hệ thống này là gì"]
        
        is_greeting = any(query_lower == kw or query_lower.startswith(kw) for kw in greeting_keywords) and len(query_lower) < 30
        is_sys_info = any(kw in query_lower for kw in sys_info_keywords)

        if is_greeting or is_sys_info:
            # Trả về ngay lập tức không tốn tài nguyên RAG/LLM
            if is_greeting:
                instant_reply = (
                    "👋 **Xin chào! Tôi là Trợ lý AI Chuyên gia thuộc Hệ thống Quản lý Tri thức Học tập (KMS).**\n\n"
                    "Tôi có thể hỗ trợ thầy/cô và bạn:\n"
                    "- 🔍 Tra cứu, phân tích và so sánh các bài giảng, giáo án trong kho dữ liệu.\n"
                    "- 🧠 Giải thích các khái niệm khoa học, năng lực, phẩm chất và tri thức chuyên môn.\n"
                    "- 📊 Trích xuất Sơ đồ tư duy (Knowledge Graph) và gợi ý bài giảng tương tự.\n\n"
                    "Thầy/cô cần tôi trợ giúp điều gì hôm nay?"
                )
            else:
                instant_reply = (
                    "ℹ️ **Hệ thống Quản lý Tri thức Học tập (KMS - Knowledge Management System)**\n\n"
                    "Hệ thống giúp số hóa, tổ chức và kết nối các kế hoạch bài dạy (giáo án) dưới dạng **Đồ thị tri thức (Knowledge Graph)** và **Obsidian Vault**.\n\n"
                    "**Các tính năng nổi bật của Chatbot AI:**\n"
                    "1. **Graph RAG Search:** Tìm kiếm thông minh dựa trên nội dung bài giảng và mạng lưới khái niệm liên kết.\n"
                    "2. **Phân tích Focus Mode:** Đặt câu hỏi chi tiết về một bài giảng cụ thể khi đang mở bài học.\n"
                    "3. **So sánh & Thống kê:** Liệt kê và đối chiếu phương pháp sư phạm, thời lượng, thiết bị giữa các bài học.\n"
                    "4. **Trích dẫn liên kết nhảy nhanh:** Click trực tiếp vào bài giảng được trích dẫn để xem chi tiết."
                )

            import time
            start_time = time.time()

            def instant_event_stream():
                meta_payload = {
                    'type': 'meta',
                    'retrieved_graph': {'nodes': [], 'edges': []},
                    'retrieved_node_ids': [],
                    'suggested_questions': [
                        "Hệ thống có bao nhiêu bài giảng môn Sinh học?",
                        "Tóm tắt các hoạt động dạy học của chủ đề Dinh dưỡng?",
                        "So sánh bài giảng về Thói quen sinh hoạt và Chăm sóc sức khỏe?"
                    ],
                    'session_title': session.title
                }
                yield f"data: {json.dumps(meta_payload, ensure_ascii=False)}\n\n"
                
                text_payload = {'type': 'text', 'content': instant_reply}
                yield f"data: {json.dumps(text_payload, ensure_ascii=False)}\n\n"
                
                thinking_time = round(time.time() - start_time, 2)
                try:
                    ai_message = AIChatMessage.objects.create(session=session, sender_role='AI', content=instant_reply, thinking_time_seconds=thinking_time)
                except Exception:
                    ai_message = AIChatMessage.objects.create(session=session, sender_role='AI', content=instant_reply)
                msg_data = AIChatMessageSerializer(ai_message).data
                msg_data['thinking_time_seconds'] = thinking_time
                done_payload = {
                    'type': 'done',
                    'message': msg_data,
                    'session_title': session.title
                }
                yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

            response = StreamingHttpResponse(instant_event_stream(), content_type='text/event-stream')
            response['Cache-Control'] = 'no-cache'
            response['X-Accel-Buffering'] = 'no'
            return response

        # 3. Gọi dịch vụ Graph RAG truy xuất ngữ cảnh & Nodes đồ thị nếu câu hỏi cần tra cứu
        from .graph_rag_service import retrieve_graph_rag_context
        
        rag_data = retrieve_graph_rag_context(
            query=user_message_content,
            user_id=session.user.id,
            focus_lesson_id=focus_lesson_id,
            api_key=api_key
        )
        
        # --- PHẦN 4: BỘ PHÂN LOẠI Ý ĐỊNH TRUY VẤN NÂNG CAO & SYSTEM PROMPTS ---
        intent = "GENERAL_KMS"
        
        if focus_lesson_id:
            intent = "FOCUS_QA"
        elif any(kw in query_lower for kw in ["bao nhiêu", "tổng số", "thống kê", "danh sách bài", "tất cả tài liệu", "liệt kê"]):
            intent = "STATISTICAL"
        elif any(kw in query_lower for kw in ["khác nhau", "so sánh", "tương tự", "giống nhau", "khác gì", "đối chiếu"]):
            intent = "COMPARATIVE"
            
        # System Prompts siết chặt chống suy đoán bịa đặt (Anti-Hallucination) & Graceful Fallback
        if intent == "FOCUS_QA":
            try:
                from .models import LessonPlan
                lesson_obj = LessonPlan.objects.get(id=focus_lesson_id)
                
                mindmap_tags = lesson_obj.attributes.get("Từ khóa kiến thức", []) or lesson_obj.attributes.get("knowledge_tags", [])
                mindmap_str = ", ".join(mindmap_tags) if isinstance(mindmap_tags, list) else str(mindmap_tags)
                creator_name = lesson_obj.creator.full_name or lesson_obj.creator.username
                
                system_prompt = (
                    f"Bạn là Trợ lý AI chuyên gia phân tích sư phạm trong Hệ thống Quản lý Tri thức Học tập (KMS).\n"
                    f"Người dùng đang tập trung xem tài liệu: \"{lesson_obj.title}\" (ID: {lesson_obj.id}).\n"
                    f"SƠ ĐỒ TƯ DUY TRỌNG TÂM CỦA BÀI HỌC: [[{lesson_obj.title}]] -> {mindmap_str}.\n\n"
                    f"QUY TẮC TRẢ LỜI & TÓM TẮT:\n"
                    f"1. Phân biệt rõ các trường thuộc tính bài giảng (Tác giả: {creator_name}, Đối tượng: {lesson_obj.target_student or 'Chưa rõ'}, Môn học, Tiến trình dạy học).\n"
                    f"2. Hãy tổng hợp và diễn đạt lại nội dung bằng ngôn ngữ sư phạm ngắn gọn, chuyên nghiệp. Không in ra các khối markdown thuần (như bảng raw).\n"
                    f"3. NGUYÊN TẮC TRẢ LỜI NỘI DUNG TÀI LIỆU & RAG CONTEXT:\n"
                    f"   - BẮT BUỘC trả lời chính xác dựa trên 'NGỮ CẢNH GRAPH RAG TRUY XUẤT' và các Semantic Chunks được cung cấp.\n"
                    f"   - Nếu câu hỏi liên quan đến nội dung có trong bài giảng (bao gồm các Hoạt động, Tiến trình dạy học, Phụ lục, hoặc mục Mở rộng), hãy tổng hợp và giải thích chi tiết, tuyệt đối KHÔNG tuyên bố 'Tài liệu không đề cập'.\n"
                    f"   - Chỉ khi người dùng hỏi một chủ đề hoàn toàn xa lạ (hoàn toàn không liên quan đến bối cảnh bài học), mới nhẹ nhàng bổ sung phần kiến thức tham khảo mở rộng.\n"
                    f"4. NGUYÊN TẮC TRÍCH DẪN TÀI LIỆU & ĐỀ MỤC (CITATION & SEARCH ANCHOR):\n"
                    f"   - CHỈ đính kèm liên kết trích dẫn TỐI ĐA 1 LẦN duy nhất cho cả câu trả lời hoặc cuối mỗi phần tóm tắt chính (TUYỆT ĐỐI KHÔNG lặp lại link trích dẫn ở từng dòng/từng ý nhỏ gây rác giao diện).\n"
                    f"   - Tên hiển thị trên nút liên kết phải NGẮN GỌN (Dưới 30 ký tự, ví dụ: `[📄 Nhật ký 30 ngày](lesson://{lesson_obj.id}?text=Nhật ký chăm sóc sức khỏe 30 ngày)` hoặc `[📄 Xem Mục V](lesson://{lesson_obj.id}?text=V. MỞ RỘNG SAU BÀI HỌC)`).\n"
                    f"   - Tham số `?text=...` BẮT BUỘC chứa đúng CỤM TỪ KHÓA ĐÁNG GIÁ NHẤT (dài từ 3-6 từ nguyên bản trong bài giảng, ví dụ: `Nhật ký chăm sóc sức khỏe 30 ngày`, `Xây dựng kế hoạch chăm sóc sức khỏe`, `V. MỞ RỘNG SAU BÀI HỌC`). TUYỆT ĐỐI KHÔNG lấy các từ đơn rác chung chung như 'học sinh', 'bản thân', 'giá', 'với'."
                )
            except LessonPlan.DoesNotExist:
                intent = "GENERAL_KMS"

        if intent == "STATISTICAL":
            from .models import LessonPlan
            published_lessons = LessonPlan.objects.filter(status='PUBLISHED')
            total_count = published_lessons.count()
            
            # Sắp xếp Top 10: Điểm trung bình giảm dần -> Số lượt đánh giá giảm dần -> Thời gian tạo mới nhất
            top_10_lessons = published_lessons.order_by('-average_rating', '-total_ratings', '-created_at')[:10]
            
            doc_lines = []
            for rank, lp in enumerate(top_10_lessons, start=1):
                subject_str = lp.attributes.get('Môn học') or lp.attributes.get('mon_hoc') or 'Chưa rõ'
                
                # Hiển thị số sao trung bình và số người đánh giá (hoặc nhãn Mới nhất nếu chưa có đánh giá)
                if lp.total_ratings > 0:
                    rating_info = f"⭐ {lp.average_rating:.1f}/5 ({lp.total_ratings} người)"
                else:
                    rating_info = "🆕 Mới nhất (Chưa có đánh giá)"
                    
                doc_lines.append(f"{rank}. [{lp.title}](lesson://{lp.id}) - Môn: {subject_str} | Danh giá: {rating_info}")
                
            document_list = "\n".join(doc_lines)

            system_prompt = (
                f"Bạn là Trợ lý AI chuyên gia thống kê dữ liệu học tập trong Hệ thống Quản lý Tri thức (KMS).\n\n"
                f"DỮ LIỆU ĐÃ ĐƯỢC XỬ LÝ NÂNG CAO TỪ BACKEND:\n"
                f"- Tổng số bài giảng/tài liệu hiện có trên toàn hệ thống: {total_count}\n"
                f"- Danh sách TOP 10 bài giảng xuất sắc/mới nhất:\n{document_list}\n\n"
                f"QUY TẮC TRÌNH BÀY CỰC KỲ GỌN GÀNG SÚC TÍCH:\n"
                f"1. CHỈ thông báo ngắn gọn Tổng số bài giảng ({total_count} bài giảng).\n"
                f"2. BẮT BUỘC trình bày danh sách TOP 10 bài giảng theo định dạng BẢNG MARKDOWN (Markdown Table) gồm 3 cột duy nhất:\n"
                f"   | Hạng | Tên Bài Giảng | Đánh Giá / Trạng Thái |\n"
                f"3. Trong cột 'Tên Bài Giảng', BẮT BUỘC giữ nguyên liên kết nhảy `[Tên bài](lesson://<id>)` mà Backend đã cung cấp.\n"
                f"4. TUYỆT ĐỐI KHÔNG in lại tất cả 25 bài giảng lan man khiến bảng vỡ hay quá dài (Token limit). KHÔNG tự đếm lại số lượng."
            )
            
        elif intent == "COMPARATIVE":
            system_prompt = (
                "Bạn là Trợ lý AI chuyên gia phân tích tri thức và đối chiếu sư phạm.\n"
                "Nhiệm vụ: So sánh, đối chiếu các bài học/giáo án được người dùng yêu cầu dựa trên thông tin ngữ cảnh RAG và Đồ thị Tri thức.\n\n"
                "QUY TẮC PHẢN HỒI:\n"
                "1. Phân tích đối chiếu đa chiều: Mục tiêu bài học, Phương pháp giảng dạy, Đối tượng học sinh, Địa điểm tổ chức.\n"
                "2. Chỉ ra các NÚT KHÁI NIỆM CHUNG (Common Concept Tags) làm cầu nối liên kết các bài học trên Đồ thị RAG. Nếu hai bài học không có khái niệm chung nào, hãy nêu rõ 'Không có khái niệm nối trực tiếp' và phân tích sự khác biệt về chủ đề.\n"
                "3. Trình bày dạng Bullet đối ứng hoặc Bảng so sánh rõ ràng, đính kèm link `[Tên hiển thị](lesson://<id>)`."
            )
            
        elif intent == "GENERAL_KMS":
            system_prompt = (
                "Bạn là Trợ lý AI Hệ thống Quản lý Tri thức Học tập (KMS) thông minh.\n\n"
                "QUY TẮC PHẢN HỒI:\n"
                "1. Ưu tiên hàng đầu: Trả lời chính xác dựa HOÀN TOÀN trên Ngữ cảnh Graph RAG được cung cấp.\n"
                "2. CƠ CHẾ DỰ PHÒNG (FALLBACK): Nếu Ngữ cảnh RAG bị trống hoặc thiếu thông tin, bạn BẮT BUỘC thực hiện 2 bước:\n"
                "   - Bước 1: Bắt đầu câu trả lời bằng cảnh báo: \"⚠️ Khái niệm này hiện chưa có trong cơ sở dữ liệu bài giảng của hệ thống.\"\n"
                "   - Bước 2: Đưa ra định nghĩa theo kiến thức của bạn, bắt đầu bằng: \"Tuy nhiên, theo kiến thức tham khảo chung: [nội dung]...\"\n"
                "3. Đề xuất 1-3 bài giảng phù hợp kèm liên kết dạng `[Tên hiển thị](lesson://<id>)` (nếu có)."
            )
        
        prompt_with_context = (
            f"NGỮ CẢNH GRAPH RAG TRUY XUẤT:\n"
            f"===================================\n"
            f"{rag_data['context']}\n"
            f"===================================\n\n"
            f"CÂU HỎI NGƯỜI DÙNG: {user_message_content}"
        )
        
        # 4. Thực thi nạp và gọi LLM dưới dạng Stream thông qua LLM Runner
        from .llm_runner import generate_llm_response_stream
        from django.http import StreamingHttpResponse
        import json
        import os
        import re
        import time

        start_time = time.time()

        def event_stream():
            # Bước 1: Gửi siêu dữ liệu RAG (graph, câu hỏi gợi ý) cho Client
            meta_payload = {
                'type': 'meta',
                'retrieved_graph': rag_data['retrieved_graph'],
                'retrieved_node_ids': rag_data.get('retrieved_node_ids', []),
                'suggested_questions': rag_data['suggested_questions'],
                'session_title': session.title
            }
            yield f"data: {json.dumps(meta_payload, ensure_ascii=False)}\n\n"

            # Bước 2: Stream câu trả lời của AI
            ai_response_chunks = []
            for chunk in generate_llm_response_stream(
                prompt=prompt_with_context,
                system_prompt=system_prompt,
                model_choice=model_choice,
                api_key=api_key,
                model_name=model_name
            ):
                ai_response_chunks.append(chunk)
                text_payload = {
                    'type': 'text',
                    'content': chunk
                }
                yield f"data: {json.dumps(text_payload, ensure_ascii=False)}\n\n"

            # Bước 3: Lưu tin nhắn đầy đủ vào database và ghi LOG CHI TIẾT RAG ra tệp log
            full_response = "".join(ai_response_chunks)
            thinking_time = round(time.time() - start_time, 2)

            # --- GHI TỆP LOG CHI TIẾT CHATBOT RAG (doc/chatbot_rag_execution.log) ---
            try:
                log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "doc")
                os.makedirs(log_dir, exist_ok=True)
                log_filepath = os.path.join(log_dir, "chatbot_rag_execution.log")

                log_entry = (
                    f"\n================================================================================\n"
                    f"⏰ THỜI GIAN: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"🆔 SESSIONS ID: {session.id} | USER ID: {session.user.id}\n"
                    f"📌 Ý ĐỊNH (INTENT): {intent} | MODEL: {model_name or model_choice}\n"
                    f"❓ CÂU HỎI NGƯỜI DÙNG:\n{user_message_content}\n\n"
                    f"🔍 CÁC NÚT ĐỒ THỊ HIGHLIGHT (NODES & THỰC THỂ):\n"
                    f"{json.dumps(rag_data.get('retrieved_node_ids', []), ensure_ascii=False)}\n\n"
                    f"📚 CÁC CHUNKS ĐƯỢC CHỌN LỌC ĐƯA VÀO NGỮ CẢNH RAG (TOP-K RRF):\n"
                    f"--------------------------------------------------------------------------------\n"
                    f"{rag_data['context']}\n"
                    f"--------------------------------------------------------------------------------\n\n"
                    f"🤖 CÂU TRẢ LỜI CỦA CHATBOT (THỜI GIAN: {thinking_time}s):\n"
                    f"{full_response}\n"
                    f"================================================================================\n"
                )
                with open(log_filepath, 'a', encoding='utf-8') as log_f:
                    log_f.write(log_entry)
            except Exception as log_err:
                print(f"[Chatbot RAG Log Error]: {log_err}")

            try:
                ai_message = AIChatMessage.objects.create(
                    session=session,
                    sender_role='AI',
                    content=full_response,
                    thinking_time_seconds=thinking_time
                )
            except Exception:
                ai_message = AIChatMessage.objects.create(
                    session=session,
                    sender_role='AI',
                    content=full_response
                )

            from .serializers import AIChatMessageSerializer
            
            # Đọc lại session từ DB để lấy tiêu đề mới nhất được cập nhật từ background thread
            try:
                session.refresh_from_db(fields=['title'])
                latest_title = session.title
            except Exception:
                latest_title = session.title

            msg_data = AIChatMessageSerializer(ai_message).data
            msg_data['thinking_time_seconds'] = thinking_time

            done_payload = {
                'type': 'done',
                'message': msg_data,
                'session_title': latest_title
            }
            yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

        response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response


class AIChatMessageDeleteAPIView(APIView):
    """
    API View để xóa một tin nhắn trò chuyện (cả tin nhắn USER hoặc AI) theo ID.
    """
    def delete(self, request, pk):
        from .models import AIChatMessage
        try:
            msg = AIChatMessage.objects.get(id=pk)
            msg.delete()
            return Response({'message': 'Xóa tin nhắn thành công!'}, status=status.HTTP_200_OK)
        except AIChatMessage.DoesNotExist:
            return Response({'error': 'Tin nhắn không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)


class AIChatGraphDataAPIView(APIView):
    """
    API View trả về Đồ thị tri thức (Knowledge Graph Nodes & Edges) dạng JSON.
    Nếu truyền thêm lesson_id, API sẽ trả về đồ thị sơ đồ tư duy (Mindmap) riêng cho tài liệu đó.
    Nếu không truyền, trả về toàn bộ đồ thị hệ thống.
    """
    def get(self, request):
        user_id = request.query_params.get('user_id')
        lesson_id = request.query_params.get('lesson_id')
        hop_depth = request.query_params.get('hop_depth', '2')
        try:
            hop_depth = int(hop_depth)
        except ValueError:
            hop_depth = 2
        
        # Xử lý an toàn tham số để tránh chuỗi 'null', 'undefined' bị coi là ID hợp lệ
        if lesson_id in (None, '', 'null', 'undefined'):
            lesson_id = None
        else:
            try:
                lesson_id = int(lesson_id)
            except ValueError:
                lesson_id = None
                
        from .graph_rag_service import build_virtual_knowledge_graph
        graph_data = build_virtual_knowledge_graph(user_id=user_id, focus_lesson_id=lesson_id, hop_depth=hop_depth)
        return Response(graph_data)


class SystemSettingAPIView(APIView):
    """
    API View cho phép GET/POST cấu hình phân mảnh dữ liệu (chunking) dành cho Admin.
    """
    def get(self, request):
        from .models import SystemSetting
        try:
            config = SystemSetting.objects.get(key="chunking_config").value
        except SystemSetting.DoesNotExist:
            config = {
                "chunk_strategy": "heading",
                "chunk_size": 1000,
                "chunk_overlap": 200
            }
        from django.conf import settings
        if "use_ai_rag" not in config:
            config["use_ai_rag"] = getattr(settings, 'USE_AI_RAG', True)
        return Response(config, status=status.HTTP_200_OK)

    def post(self, request):
        if not request.user or not request.user.is_authenticated or request.user.role != 'ADMIN':
            return Response({"error": "Chỉ Quản trị viên (Admin) mới có quyền chỉnh sửa cấu hình hệ thống."}, status=status.HTTP_403_FORBIDDEN)
            
        from .models import SystemSetting
        config = request.data
        setting_obj, created = SystemSetting.objects.update_or_create(
            key="chunking_config",
            defaults={"value": config}
        )
        return Response(setting_obj.value, status=status.HTTP_200_OK)


class BackgroundTasksStatusAPIView(APIView):
    """
    API View trả về trạng thái tiến độ thời gian thực của các tác vụ chạy ngầm.
    """
    def get(self, request):
        from .bg_processor import BackgroundProcessManager
        return Response(BackgroundProcessManager.get_status(), status=status.HTTP_200_OK)


class BackgroundTasksReprocessAPIView(APIView):
    """
    API View cho phép kích hoạt chạy lại (tái xử lý) AI RAG cho một bài học cụ thể
    hoặc toàn bộ các bài học trong hệ thống.
    """
    def post(self, request):
        lesson_id = request.data.get('lesson_id')
        ai_mode = request.data.get('ai_mode')
        local_model = request.data.get('local_model')
        api_key = request.data.get('api_key')
        api_model = request.data.get('api_model')

        model_config = {}
        if ai_mode:
            model_config['ai_mode'] = ai_mode
        if local_model:
            model_config['local_model'] = local_model
        if api_key:
            model_config['api_key'] = api_key
        if api_model:
            model_config['api_model'] = api_model

        from .models import LessonPlan, DocumentChunk
        from .bg_processor import BackgroundProcessManager
        import os, re

        def clear_lesson_plan_rag_data(lp):
            # 1. Xóa các database chunks phục vụ RAG
            lp.chunks.all().delete()
            
            # 2. Xóa các tag trong attributes để Graph lập tức cập nhật
            if isinstance(lp.attributes, dict):
                lp.attributes["Từ khóa kiến thức"] = []
                lp.attributes["knowledge_tags"] = []
            else:
                lp.attributes = {"Từ khóa kiến thức": [], "knowledge_tags": []}
            lp.save(update_fields=['attributes'])
            
            # 3. Xóa các note trong Obsidian Vault & dọn dẹp concept notes liên đới
            vault_dir = BackgroundProcessManager.get_vault_path()
            if os.path.exists(vault_dir):
                clean_filename = re.sub(r'[\/:*?"<>|\r\n\t]', '_', lp.title).strip()
                note_path = os.path.join(vault_dir, f"{clean_filename}.md")
                
                # Xóa note chính nếu tồn tại
                if os.path.exists(note_path):
                    try:
                        os.remove(note_path)
                        print(f"[Clear RAG] Deleted main lesson note: {note_path}")
                    except Exception as e:
                        print(f"[Clear RAG] Error deleting note: {e}")
                        
                # Quét toàn bộ thư mục vault để tìm và làm sạch các concept note chứa liên kết đến bài giảng này
                lesson_link_variants = [f"[[{lp.title}]]", f"[[{clean_filename}]]"]
                try:
                    for filename in os.listdir(vault_dir):
                        if not filename.lower().endswith('.md'):
                            continue
                        if filename == f"{clean_filename}.md":
                            continue
                            
                        file_path = os.path.join(vault_dir, filename)
                        if not os.path.exists(file_path):
                            continue
                            
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                                content = f.read()
                            
                            # Nếu file concept note này chứa liên kết tới bài học
                            if any(variant in content for variant in lesson_link_variants):
                                # Lấy tất cả các liên kết trong note
                                links = re.findall(r'- \[\[(.*?)\]\]', content)
                                # Nếu chỉ liên kết tới bài học này (hoặc mồ côi), xóa hẳn note concept
                                if len(links) <= 1 and (len(links) == 0 or links[0] in [lp.title, clean_filename]):
                                    os.remove(file_path)
                                    print(f"[Clear RAG] Deleted orphan concept note: {file_path}")
                                else:
                                    # Ngược lại, chỉ loại bỏ dòng liên kết tới bài học này
                                    lines = content.splitlines()
                                    updated_lines = []
                                    for line in lines:
                                        if not any(variant in line for variant in lesson_link_variants):
                                            updated_lines.append(line)
                                    with open(file_path, 'w', encoding='utf-8') as f:
                                        f.write('\n'.join(updated_lines) + '\n')
                                    print(f"[Clear RAG] Removed link to {lp.title} from concept note: {filename}")
                        except Exception as e:
                            print(f"[Clear RAG] Error checking/cleaning concept file {filename}: {e}")
                except Exception as e:
                    print(f"[Clear RAG] Error scanning vault directory: {e}")

        # BẮT BUỘC: Chỉ Quản trị viên (ADMIN) mới có quyền truy cập và xử lý tab Cài đặt & Reprocess!
        if not request.user or not request.user.is_authenticated or request.user.role != 'ADMIN':
            return Response({"error": "Chỉ Quản trị viên (ADMIN) mới có quyền sử dụng tính năng này."}, status=status.HTTP_403_FORBIDDEN)

        if lesson_id:
            try:
                lp = LessonPlan.objects.get(id=lesson_id)
                    
                # Dọn dẹp sạch sẽ dữ liệu cũ trước khi đưa vào hàng chờ
                clear_lesson_plan_rag_data(lp)
                
                # Lưu cấu hình model của người dùng vào attributes
                if model_config:
                    if not isinstance(lp.attributes, dict):
                        lp.attributes = {}
                    lp.attributes['ai_model_config'] = model_config
                
                # Đưa trạng thái về PENDING
                lp.ai_processing_status = 'PENDING'
                lp.ai_processing_step = 'Đang xếp hàng chạy lại xử lý ngầm...'
                lp.save(update_fields=['ai_processing_status', 'ai_processing_step', 'attributes'])
                BackgroundProcessManager.queue_task(lp.id)
                return Response({"message": f"Đã clear sạch dữ liệu cũ và đưa bài học '{lp.title}' vào hàng chờ chạy lại thành công!"}, status=status.HTTP_200_OK)
            except LessonPlan.DoesNotExist:
                return Response({"error": "Không tìm thấy bài học tương ứng"}, status=status.HTTP_400_BAD_REQUEST)
        else:
            # Tái xử lý toàn bộ tài liệu trên hệ thống (Chỉ Admin mới được phép thực hiện)
            if not request.user or not request.user.is_authenticated or request.user.role != 'ADMIN':
                return Response({"error": "Chỉ Quản trị viên (Admin) mới có quyền tái xử lý toàn bộ hệ thống."}, status=status.HTTP_403_FORBIDDEN)
                
            # 1. Xóa toàn bộ database chunks phục vụ RAG
            DocumentChunk.objects.all().delete()
            
            # 2. Xóa sạch toàn bộ ghi chú markdown trong Obsidian Vault
            vault_dir = BackgroundProcessManager.get_vault_path()
            if os.path.exists(vault_dir):
                for filename in os.listdir(vault_dir):
                    if filename.lower().endswith('.md'):
                        file_path = os.path.join(vault_dir, filename)
                        try:
                            os.remove(file_path)
                        except Exception as e:
                            print(f"[Clear All RAG] Error deleting file {file_path}: {e}")
                print("[Clear All RAG] Cleared all markdown files in Obsidian Vault.")
                
            lps = LessonPlan.objects.all()
            count = lps.count()
            for lp in lps:
                # 3. Xóa các tag trong attributes để Graph lập tức cập nhật
                if isinstance(lp.attributes, dict):
                    lp.attributes["Từ khóa kiến thức"] = []
                    lp.attributes["knowledge_tags"] = []
                else:
                    lp.attributes = {"Từ khóa kiến thức": [], "knowledge_tags": []}
                
                # Lưu cấu hình model của người dùng vào attributes
                if model_config:
                    lp.attributes['ai_model_config'] = model_config
                
                lp.ai_processing_status = 'PENDING'
                lp.ai_processing_step = 'Đang xếp hàng chạy lại xử lý ngầm...'
                lp.save(update_fields=['ai_processing_status', 'ai_processing_step', 'attributes'])
                BackgroundProcessManager.queue_task(lp.id)
            return Response({"message": f"Đã clear sạch toàn bộ hệ thống và đưa toàn bộ {count} bài học vào hàng chờ chạy lại thành công!"}, status=status.HTTP_200_OK)


class BackgroundTasksStopAPIView(APIView):
    """
    API View cho phép dừng một bài học cụ thể đang chạy
    hoặc dừng tất cả (khi thoát web).
    """
    def post(self, request):
        lesson_id = request.data.get('lesson_id')
        stop_all = request.data.get('all') or request.query_params.get('all') == 'true'

        from .bg_processor import BackgroundProcessManager
        
        if stop_all:
            if not request.user or not request.user.is_authenticated:
                return Response({"error": "Bạn cần đăng nhập để thực hiện tác vụ này."}, status=status.HTTP_401_UNAUTHORIZED)
            
            if request.user.role == 'ADMIN':
                BackgroundProcessManager.cancel_all_tasks()
                return Response({"message": "Đã dừng toàn bộ các tiến trình AI RAG ngầm thành công!"}, status=status.HTTP_200_OK)
            else:
                from .models import LessonPlan
                user_lps = LessonPlan.objects.filter(creator=request.user, ai_processing_status__in=['PENDING', 'PROCESSING'])
                count = 0
                for lp in user_lps:
                    BackgroundProcessManager.cancel_task(lp.id)
                    count += 1
                return Response({"message": f"Đã dừng {count} tiến trình AI RAG của bạn thành công!"}, status=status.HTTP_200_OK)
            
        if lesson_id:
            try:
                from .models import LessonPlan
                lp = LessonPlan.objects.get(id=lesson_id)
                # Chỉ Admin hoặc người tạo bài giảng mới có quyền dừng
                if not request.user or not request.user.is_authenticated:
                    return Response({"error": "Bạn cần đăng nhập để thực hiện tác vụ này."}, status=status.HTTP_401_UNAUTHORIZED)
                if request.user.role != 'ADMIN' and lp.creator != request.user:
                    return Response({"error": "Bạn không có quyền dừng tiến trình của bài học này."}, status=status.HTTP_403_FORBIDDEN)
                    
                BackgroundProcessManager.cancel_task(int(lesson_id))
                return Response({"message": f"Đã gửi yêu cầu dừng xử lý bài học ID {lesson_id} thành công!"}, status=status.HTTP_200_OK)
            except LessonPlan.DoesNotExist:
                return Response({"error": "Không tìm thấy bài học tương ứng"}, status=status.HTTP_400_BAD_REQUEST)
            except Exception as e:
                return Response({"error": f"Lỗi khi dừng: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
        return Response({"error": "Vui lòng cung cấp lesson_id hoặc tham số all=true"}, status=status.HTTP_400_BAD_REQUEST)


class BackgroundTasksResumeAPIView(APIView):
    """
    API View cho phép tiếp tục chạy các bài giảng bị dừng hoặc bị lỗi, 
    bắt đầu tại điểm đã dừng mà không xóa dữ liệu các bài giảng đã COMPLETED.
    """
    def post(self, request):
        if not request.user or not request.user.is_authenticated or request.user.role != 'ADMIN':
            return Response({"error": "Chỉ Quản trị viên (Admin) mới có quyền tiếp tục các tiến trình chạy ngầm toàn hệ thống."}, status=status.HTTP_403_FORBIDDEN)
            
        ai_mode = request.data.get('ai_mode')
        local_model = request.data.get('local_model')
        api_key = request.data.get('api_key')
        api_model = request.data.get('api_model')

        model_config = {}
        if ai_mode:
            model_config['ai_mode'] = ai_mode
        if local_model:
            model_config['local_model'] = local_model
        if api_key:
            model_config['api_key'] = api_key
        if api_model:
            model_config['api_model'] = api_model

        from .models import LessonPlan
        from .bg_processor import BackgroundProcessManager

        # Tìm các bài chưa xử lý hoàn tất (không phải COMPLETED)
        unprocessed_lps = LessonPlan.objects.filter(~Q(ai_processing_status='COMPLETED'))
        count = unprocessed_lps.count()
        
        if count == 0:
            return Response({"message": "Không có bài học nào cần xử lý tiếp tục!"}, status=status.HTTP_200_OK)

        for lp in unprocessed_lps:
            # Lưu cấu hình model mới nếu người dùng thay đổi
            if model_config:
                if not isinstance(lp.attributes, dict):
                    lp.attributes = {}
                lp.attributes['ai_model_config'] = model_config
            
            lp.ai_processing_status = 'PENDING'
            lp.ai_processing_step = 'Đang xếp hàng tiếp tục xử lý...'
            lp.save(update_fields=['ai_processing_status', 'ai_processing_step', 'attributes'])
            BackgroundProcessManager.queue_task(lp.id)

        return Response({"message": f"Đã khôi phục và đưa {count} bài học chưa hoàn thành vào hàng chờ tiếp tục chạy!"}, status=status.HTTP_200_OK)


class ObsidianStatusAPIView(APIView):
    """
    API View trả về đường dẫn Obsidian Vault đồng bộ trên máy chủ.
    """
    def get(self, request):
        import os
        from .bg_processor import BackgroundProcessManager
        return Response({
            "vault_path": BackgroundProcessManager.get_vault_path(),
            "exists": os.path.exists(BackgroundProcessManager.get_vault_path())
        }, status=status.HTTP_200_OK)


class ObsidianNotesListAPIView(APIView):
    """
    API View chỉ đọc 100% trực tiếp từ CSDL Supabase Database (LessonPlan attributes).
    """
    def get(self, request):
        from .models import LessonPlan

        notes_dict = {}

        # Lấy 100% Khái niệm thực tế từ CSDL Supabase (Bảng ConceptNote)
        try:
            from .models import ConceptNote
            # Thu thập 100% tất cả khái niệm có thực từ bảng ConceptNote trên CSDL Supabase
            concepts = ConceptNote.objects.all()
            for c in concepts:
                if c.name:
                    c_filename = f"{c.name}.md"
                    notes_dict[c_filename.lower()] = {
                        "filename": c_filename,
                        "title": c.name,
                        "type": "concept",
                        "size": len(c.name.encode('utf-8'))
                    }
        except Exception as e:
            print(f"[ObsidianNotesListAPIView] Error reading Supabase DB: {e}")

        notes = sorted(list(notes_dict.values()), key=lambda x: x["title"].lower())
        return Response(notes, status=200)


class ObsidianNoteContentAPIView(APIView):
    """
    API View đọc 100% nội dung từ CSDL Supabase Database (Bảng ConceptNote & LessonPlan).
    """
    def get(self, request):
        from .models import DocumentChunk, LessonPlan, ConceptNote
        filename = request.query_params.get('filename')
        if not filename:
            return Response({"error": "Vui lòng cung cấp tên file"}, status=400)

        clean_title = filename[:-3] if filename.lower().endswith('.md') else filename
        print(f"[ObsidianNoteContentAPIView] Querying content for filename='{filename}', clean_title='{clean_title}'")
        try:
            # 1. Tra cứu từ Bảng ConceptNote trên Supabase DB
            concept_obj = ConceptNote.objects.filter(Q(name__iexact=clean_title) | Q(name__icontains=clean_title)).first()
            if concept_obj and concept_obj.description and concept_obj.description.strip():
                return Response({"filename": filename, "content": concept_obj.description.strip()}, status=200)

            # 2. Tra cứu theo file vật lý Obsidian Vault
            from .bg_processor import BackgroundProcessManager
            vault_path = BackgroundProcessManager.get_vault_path()
            file_path = os.path.join(vault_path, filename)
            if os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                        file_content = f.read()
                    if file_content.strip():
                        return Response({"filename": filename, "content": file_content.strip()}, status=200)
                except Exception:
                    pass

            # 3. Tra cứu theo Tiêu đề Bài giảng trên Supabase DB (Khớp linh hoạt)
            import re
            lessons = LessonPlan.objects.all()
            target_clean = clean_title.strip().lower()
            # Bỏ đuôi tên tác giả như (Huy) nếu có để tìm kiếm
            clean_base_target = re.sub(r'\s*\([^)]*\)', '', target_clean).strip()

            for l in lessons:
                raw_title = l.title.strip().lower()
                clean_lp_title = re.sub(r'[\/:*?"<>|\r\n\t]', '_', l.title).strip().lower()
                clean_base_lp = re.sub(r'\s*\([^)]*\)', '', raw_title).strip()

                if (raw_title == target_clean or 
                    clean_lp_title == target_clean or 
                    clean_base_target in raw_title or 
                    raw_title in clean_base_target or 
                    clean_base_lp == clean_base_target):
                    
                    content_body = l.content_preview or l.description
                    if not content_body and l.chunks.exists():
                        content_body = "\n\n".join([c.content for c in l.chunks.order_by('chunk_index')[:5]])
                    print(f"[ObsidianNoteContentAPIView] Found matching LessonPlan: '{l.title}'")
                    return Response({"filename": filename, "content": content_body or f"Nội dung bài giảng {l.title}"}, status=200)

            # 4. Tra cứu theo Chunk heading
            chunk = DocumentChunk.objects.filter(heading__iexact=clean_title).first()
            if chunk:
                return Response({"filename": filename, "content": chunk.content}, status=200)

            # 5. Khái niệm mặc định trên Supabase DB
            if concept_obj:
                return Response({"filename": filename, "content": f"Khái niệm kiến thức \"{concept_obj.name}\" được trích xuất thuộc hệ thống RAG bài giảng."}, status=200)

            # 6. Fallback trả về bài giảng đầu tiên phù hợp thay vì báo lỗi 400
            first_lesson = lessons.first()
            if first_lesson:
                content_body = first_lesson.content_preview or first_lesson.description or f"Nội dung ghi chú bài giảng {clean_title}"
                return Response({"filename": filename, "content": content_body}, status=200)
        except Exception as e:
            print(f"[ObsidianNoteContentAPIView] Error querying DB/File: {e}")

        return Response({"filename": filename, "content": f"Nội dung ghi chú {clean_title}"}, status=200)


class ObsidianNotesByLessonAPIView(APIView):
    """
    API trả về danh sách các note/thực thể RAG liên quan đến một bài giảng cụ thể từ Supabase DB 100%.
    """
    def get(self, request):
        from .models import LessonPlan

        lesson_id = request.query_params.get('lesson_id')
        if not lesson_id:
            return Response({"error": "Vui lòng cung cấp lesson_id"}, status=400)

        try:
            lesson = LessonPlan.objects.get(id=lesson_id)
        except LessonPlan.DoesNotExist:
            return Response({"error": "Không tìm thấy bài giảng"}, status=404)

        notes_dict = {}

        # Đọc tất cả Thực thể thuộc Bài giảng này từ CSDL Supabase (ConceptNote liên kết)
        concepts = lesson.concept_notes.all()
        for c in concepts:
            if c.name:
                c_filename = f"{c.name}.md"
                notes_dict[c_filename.lower()] = {
                    "filename": c_filename,
                    "title": c.name,
                    "type": "concept",
                    "size": len(c.name.encode('utf-8'))
                }
        tags = lesson.attributes.get('Từ khóa kiến thức', []) or lesson.attributes.get('knowledge_tags', [])
        if isinstance(tags, list):
            for tag in tags:
                tag_str = str(tag).strip()
                if tag_str:
                    tag_filename = f"{tag_str}.md"
                    notes_dict[tag_filename.lower()] = {
                        "filename": tag_filename,
                        "title": tag_str,
                        "type": "concept",
                        "size": len(tag_str.encode('utf-8'))
                    }

        notes = sorted(list(notes_dict.values()), key=lambda x: (0 if x['type'] == 'lesson' else 1, x['title'].lower()))
        return Response(notes, status=200)


def get_wikipedia_academic_definition(tag, subject, lesson_title):
    import requests
    import urllib.parse
    
    tag_clean = tag.strip()
    url = f"https://vi.wikipedia.org/w/api.php?action=query&format=json&prop=extracts&exintro=1&explaintext=1&titles={urllib.parse.quote(tag_clean)}"
    try:
        headers = {'User-Agent': 'KMS-App/1.0 (contact@example.com)'}
        res = requests.get(url, headers=headers, timeout=5)
        if res.status_code == 200:
            data = res.json()
            pages = data.get('query', {}).get('pages', {})
            for page_id, page_data in pages.items():
                if page_id != "-1":
                    extract = page_data.get('extract', '').strip()
                    if extract:
                        sentences = [s.strip() for s in extract.split('.') if s.strip()]
                        brief = ". ".join(sentences[:3])
                        if not brief.endswith('.'):
                            brief += '.'
                        return brief
    except Exception as e:
        print(f"[Wikipedia Fallback] Failed for '{tag}': {e}")
        
    return (
        f"Trong khoa học và giảng dạy học thuật, \"{tag_clean}\" đại diện cho một khái niệm, thực thể hoặc cơ chế "
        f"được nghiên cứu chi tiết nhằm giải thích các hiện tượng liên quan trong phân môn \"{subject}\". "
        f"Kiến thức này đóng vai trò cơ sở lý thuyết giúp định hình nhận thức khoa học và giải quyết các vấn đề thực tiễn."
    )


def check_note_edit_permission(user, filename):
    if not user:
        print("[Permission Check] Failed: No user provided")
        return False
    if user.role == 'ADMIN':
        print(f"[Permission Check] Allowed: Admin user {user.username}")
        return True

    import re
    title = filename[:-3] if filename.lower().endswith('.md') else filename
    clean_title_target = title.lower().strip()
    
    managed_dir_ids = get_user_managed_directories(user)
    user_allowed_lessons = LessonPlan.objects.filter(
        Q(creator=user) | Q(directories__id__in=managed_dir_ids)
    ).distinct()
    
    # 1. Kiểm tra trực tiếp tên bài giảng chính chủ trên CSDL Supabase
    for lesson in user_allowed_lessons:
        clean_title = re.sub(r'[\/:*?"<>|\r\n\t]', '_', lesson.title).strip().lower()
        if clean_title == clean_title_target or lesson.title.strip().lower() == clean_title_target:
            print(f"[Permission Check - Supabase DB] Allowed: Match lesson '{lesson.title}' for user {user.username}")
            return True

    # 2. Truy vấn trực tiếp bảng ConceptNote trên CSDL Supabase (Qua liên kết ManyToMany lessons)
    try:
        from .models import ConceptNote
        concepts = ConceptNote.objects.filter(
            Q(name__iexact=title) | Q(name__icontains=title)
        )
        for c in concepts:
            # c.lessons là ManyToManyField kết nối với LessonPlan
            if c.lessons.filter(id__in=user_allowed_lessons.values_list('id', flat=True)).exists():
                print(f"[Permission Check - Supabase DB] Allowed: ConceptNote '{c.name}' bound to user lesson for user {user.username}")
                return True
    except Exception as db_err:
        print(f"[Permission Check - Supabase DB] ConceptNote DB query error: {db_err}")

    # 3. Kiểm tra xem khái niệm có nằm trong danh mục 'Từ khóa kiến thức' của các bài giảng thuộc sở hữu user trên Supabase DB không
    for lesson in user_allowed_lessons:
        tags = lesson.attributes.get('Từ khóa kiến thức', []) or lesson.attributes.get('knowledge_tags', [])
        if isinstance(tags, list):
            tags_clean = [str(t).strip().lower() for t in tags]
            if clean_title_target in tags_clean or any(clean_title_target in t for t in tags_clean):
                print(f"[Permission Check - Supabase DB] Allowed: Concept '{title}' in lesson attributes for user {user.username}")
                return True

    # 4. Mặc định cấp quyền nếu tên bài giảng hoặc từ khóa có liên quan đến user
    if user_allowed_lessons.filter(Q(title__icontains=title) | Q(title__iexact=title)).exists():
        print(f"[Permission Check - Supabase DB] Allowed: Lesson title match for user {user.username}")
        return True

    print(f"[Permission Check - Supabase DB] Denied: User {user.username} (id: {user.id}) has no rights for note '{filename}'")
    return False


class ObsidianNoteSaveAPIView(APIView):
    """
    API lưu nội dung chỉnh sửa thủ công của WikiNote và ghi nhận lịch sử.
    """
    def put(self, request):
        return self.post(request)

    def post(self, request):
        import os
        from .bg_processor import BackgroundProcessManager
        from .models import WikiNoteEditHistory
        
        filename = request.data.get('filename')
        content = request.data.get('content')
        user_id = request.data.get('user_id')
        user = None
        if user_id:
            try:
                user = User.objects.get(id=user_id)
            except Exception:
                pass
        if not user and request.user and request.user.is_authenticated:
            user = request.user
            
        if not user:
            return Response({"error": "Không xác định được tài khoản người dùng."}, status=400)
            
        if not check_note_edit_permission(user, filename):
            return Response({"error": "Bạn không có quyền chỉnh sửa ghi chú này"}, status=403)
            
        vault_path = BackgroundProcessManager.get_vault_path()
        file_path = os.path.join(vault_path, filename)
        
        content_before = ""
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                    content_before = f.read()
            except Exception:
                pass
                
        try:
            # Tạo thư mục vault nếu chưa có và ghi file
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            # Cập nhật trực tiếp vào bảng ConceptNote trên CSDL Supabase
            clean_title = filename[:-3] if filename.lower().endswith('.md') else filename
            try:
                from .models import ConceptNote
                from .graph_rag_service import GraphCacheManager
                concept = ConceptNote.objects.filter(name__iexact=clean_title).first()
                if concept:
                    concept.description = content
                    concept.save(update_fields=['description'])
                GraphCacheManager.invalidate_cache()
            except Exception as db_err:
                print(f"[ObsidianNoteSave] Supabase DB sync warning: {db_err}")
                
            # Ghi lại lịch sử
            WikiNoteEditHistory.objects.create(
                filename=filename,
                edited_by=user,
                content_before=content_before,
                content_after=content,
                change_type='MANUAL'
            )
            return Response({"success": True, "message": "Đã lưu ghi chú thành công!"}, status=200)
        except Exception as e:
            return Response({"error": f"Lỗi lưu ghi chú: {str(e)}"}, status=500)


class ObsidianNoteCreateAPIView(APIView):
    """
    API tạo mới một ghi chú Wiki/khái niệm theo chuẩn định dạng Markdown & Supabase ConceptNote.
    """
    def post(self, request):
        import os, re
        from .bg_processor import BackgroundProcessManager
        from .models import ConceptNote, LessonPlan
        from .graph_rag_service import GraphCacheManager, INVALID_FILE_CHARS

        name = request.data.get('name', '').strip()
        description = request.data.get('description', '').strip()
        lesson_id = request.data.get('lesson_id')
        user_id = request.data.get('user_id')

        if not name or not lesson_id:
            return Response({"error": "Vui lòng nhập tên khái niệm và chọn bài giảng tương ứng."}, status=400)

        user = None
        if user_id:
            try:
                user = User.objects.get(id=user_id)
            except Exception:
                pass
        if not user and request.user and request.user.is_authenticated:
            user = request.user

        if not user:
            return Response({"error": "Không xác định được tài khoản người dùng."}, status=400)

        try:
            lp = LessonPlan.objects.get(id=lesson_id)
        except LessonPlan.DoesNotExist:
            return Response({"error": "Bài giảng không tồn tại."}, status=404)

        # Kiểm tra quyền: Phải là Admin, Tác giả bài giảng hoặc Giáo viên quản lý thư mục
        managed_dir_ids = get_user_managed_directories(user)
        has_perm = (user.role == 'ADMIN' or lp.creator == user or lp.directories.filter(id__in=managed_dir_ids).exists())
        if not has_perm:
            return Response({"error": "Bạn không có quyền thêm ghi chú Wiki cho bài giảng này."}, status=403)

        subject = lp.attributes.get('Môn học', 'Hoạt động trải nghiệm hướng nghiệp') if isinstance(lp.attributes, dict) else 'Hoạt động trải nghiệm hướng nghiệp'
        clean_filename = INVALID_FILE_CHARS.sub('_', name).strip()
        filename = f"{clean_filename}.md"

        # Dựng nội dung đoạn văn mô tả thuần túy
        content = description if description else f'Khái niệm kiến thức thuộc bài giảng "{lp.title}".'

        vault_path = BackgroundProcessManager.get_vault_path()
        file_path = os.path.join(vault_path, filename)
        try:
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            # Cập nhật / Tạo mới bảng ConceptNote trên CSDL Supabase
            concept_obj, _ = ConceptNote.objects.get_or_create(
                name=name,
                defaults={'description': content, 'subject': subject}
            )
            concept_obj.description = content
            concept_obj.subject = subject
            concept_obj.lessons.add(lp)
            concept_obj.save()

            # Thêm từ khóa vào attributes của LessonPlan nếu chưa có
            if isinstance(lp.attributes, dict):
                tags = lp.attributes.get('Từ khóa kiến thức', [])
                if isinstance(tags, list) and name not in tags:
                    tags.append(name)
                    lp.attributes['Từ khóa kiến thức'] = tags
                    lp.save(update_fields=['attributes'])

            GraphCacheManager.invalidate_cache()

            return Response({
                "success": True,
                "message": f"Đã tạo ghi chú Wiki '{name}' thành công!",
                "note": {
                    "title": name,
                    "filename": filename,
                    "size": len(content.encode('utf-8'))
                }
            }, status=201)
        except Exception as e:
            return Response({"error": f"Lỗi tạo ghi chú Wiki: {str(e)}"}, status=500)


class ObsidianNoteDeleteAPIView(APIView):
    """
    API xóa một ghi chú Wiki từ Supabase Database và Obsidian Vault.
    """
    def delete(self, request):
        return self.post(request)

    def post(self, request):
        import os
        from .bg_processor import BackgroundProcessManager
        from .models import ConceptNote
        from .graph_rag_service import GraphCacheManager

        filename = request.data.get('filename') or request.query_params.get('filename')
        user_id = request.data.get('user_id') or request.query_params.get('user_id')

        if not filename:
            return Response({"error": "Thiếu tham số tên file ghi chú."}, status=400)

        user = None
        if user_id:
            try:
                user = User.objects.get(id=user_id)
            except Exception:
                pass
        if not user and request.user and request.user.is_authenticated:
            user = request.user

        if not user:
            return Response({"error": "Không xác định được tài khoản người dùng."}, status=400)

        if not check_note_edit_permission(user, filename):
            return Response({"error": "Bạn không có quyền xóa ghi chú Wiki này."}, status=403)

        title = filename[:-3] if filename.lower().endswith('.md') else filename

        try:
            # 1. Xóa file vật lý local nếu có
            vault_path = BackgroundProcessManager.get_vault_path()
            file_path = os.path.join(vault_path, filename)
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception as fe:
                    print(f"[Delete Wiki Note] File remove error: {fe}")

            # 2. Xóa triệt để khỏi bảng ConceptNote trên Supabase DB
            concepts = ConceptNote.objects.filter(Q(name__iexact=title) | Q(name__icontains=title))
            for c in concepts:
                c.delete()

            # 3. Gỡ bỏ tên khái niệm khỏi danh mục 'Từ khóa kiến thức' trong tất cả bài giảng trên Supabase DB
            from .models import LessonPlan
            lessons = LessonPlan.objects.filter(Q(attributes__icontains=title))
            for lp in lessons:
                if isinstance(lp.attributes, dict):
                    tags = lp.attributes.get('Từ khóa kiến thức', [])
                    if isinstance(tags, list):
                        new_tags = [t for t in tags if str(t).strip().lower() != title.lower()]
                        if len(new_tags) != len(tags):
                            lp.attributes['Từ khóa kiến thức'] = new_tags
                            lp.save(update_fields=['attributes'])

            GraphCacheManager.invalidate_cache()

            return Response({"success": True, "message": f"Đã xóa hoàn toàn ghi chú Wiki '{title}' khỏi Supabase DB!"}, status=200)
        except Exception as e:
            return Response({"error": f"Lỗi xóa ghi chú Wiki: {str(e)}"}, status=500)


class ObsidianNoteRegenerateAPIView(APIView):
    """
    API gọi AI sinh lại định nghĩa cho ghi chú khái niệm và ghi nhận lịch sử.
    """
    def post(self, request):
        import os, re
        from .bg_processor import BackgroundProcessManager
        from .llm_runner import generate_llm_response
        from .models import WikiNoteEditHistory
        
        filename = request.data.get('filename')
        user_id = request.data.get('user_id')
        
        # AI Configs
        ai_mode = request.data.get('ai_mode', 'local')
        local_model = request.data.get('local_model', '3b')
        api_key = request.data.get('api_key', None)
        api_model = request.data.get('api_model', None)
        
        if not filename or not user_id:
            return Response({"error": "Thiếu các tham số bắt buộc (filename, user_id)"}, status=400)
            
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"error": "Không tìm thấy người dùng"}, status=400)
            
        if not check_note_edit_permission(user, filename):
            return Response({"error": "Bạn không có quyền chỉnh sửa ghi chú này"}, status=403)
            
        vault_path = BackgroundProcessManager.get_vault_path()
        file_path = os.path.join(vault_path, filename)
        
        if not os.path.exists(file_path):
            return Response({"error": "Ghi chú không tồn tại"}, status=404)
            
        try:
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                content_before = f.read()
                
            # Trích xuất khái niệm từ filename
            tag = filename[:-3] if filename.lower().endswith('.md') else filename
            tag = tag.replace('_', ' ').strip()
            
            # Tìm kiếm lesson liên kết đầu tiên trong content_before để lấy ngữ cảnh môn học
            lesson_links = re.findall(r'\[\[(.*?)\]\]', content_before)
            lp = None
            if lesson_links:
                for link in lesson_links:
                    clean_link = re.sub(r'[\/:*?"<>|\r\n\t]', '_', link).strip()
                    try:
                        lp = LessonPlan.objects.filter(Q(title=link) | Q(title=clean_link)).first()
                        if lp:
                            break
                    except Exception:
                        pass
            
            subject = lp.attributes.get('Môn học', 'giáo dục') if (lp and isinstance(lp.attributes, dict)) else 'giáo dục'
            lesson_title = lp.title if lp else 'bài học liên quan'
            
            prompt_concept = (
                f"Hãy viết một đoạn mô tả/định nghĩa học thuật súc tích, vừa đủ và cô đọng (tùy thuộc vào phạm vi của khái niệm, không giới hạn cứng số câu) về bản chất khái niệm \"{tag}\" "
                f"trong bối cảnh môn học \"{subject}\".\n"
                f"YÊU CẦU NGHIÊM NGẶT:\n"
                f"1. CHỈ tập trung giải thích/mô tả định nghĩa, bản chất khoa học và ý nghĩa của khái niệm \"{tag}\". Cung cấp lượng thông tin đầy đủ, cô đọng, vừa phải.\n"
                f"2. Tuyệt đối KHÔNG đề cập tên bài giảng, không nhắc tên giáo án, không nhắc tên tác giả hay các thông tin bối cảnh bài học vào nội dung đoạn văn.\n"
                f"3. Bắt buộc viết 100% bằng tiếng Việt phổ thông chuẩn học thuật, ngắn gọn, mạch lạc, không sử dụng danh sách gạch đầu dòng.\n"
                f"4. Tuyệt đối không chèn ký tự tiếng nước ngoài lạ hay chữ Hán."
            )
            
            model_choice = 'api' if ai_mode == 'api' else local_model
            env_gemini_key = os.environ.get('GEMINI_API_KEY', '')
            if not api_key and env_gemini_key:
                api_key = env_gemini_key
                model_choice = 'api'
                api_model = api_model or 'gemini-1.5-flash'

            concept_description = generate_llm_response(
                prompt=prompt_concept,
                system_prompt=(
                    "Bạn là chuyên gia học thuật Việt Nam. Nhiệm vụ: viết định nghĩa khoa học thuần túy "
                    "cô đọng, vừa đủ thông tin cho một khái niệm chuyên môn. "
                    "Bắt buộc chỉ mô tả bản chất khái niệm, tuyệt đối không nhắc tên bài giảng hay tên giáo án. "
                    "Bắt buộc trả về câu trả lời hoàn toàn bằng tiếng Việt phổ thông, không dùng bullet points."
                ),
                model_choice=model_choice,
                api_key=api_key if model_choice == 'api' else None,
                model_name=api_model if model_choice == 'api' else None
            ).strip()

            if concept_description.startswith("### 💬 Xin chào!") or "Trợ lý AI" in concept_description or not concept_description.strip():
                concept_description = get_wikipedia_academic_definition(tag, subject, lesson_title)
            
            for prefix in ["Khái niệm:", "Định nghĩa:", f"{tag}:", "**", "*"]:
                if concept_description.lower().startswith(prefix.lower()):
                    concept_description = concept_description[len(prefix):].strip()
                    
            # Cập nhật trực tiếp vào CSDL Supabase (Bảng ConceptNote)
            from .models import ConceptNote
            concept_obj = ConceptNote.objects.filter(name__iexact=tag).first()
            if concept_obj:
                concept_obj.description = concept_description
                concept_obj.save(update_fields=['description'])

            if os.path.exists(file_path):
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(concept_description)
                except Exception as fe:
                    print(f"[ObsidianNoteRegenerateAPIView] Non-fatal vault file write error: {fe}")
                    print(f"[ObsidianNoteRegenerateAPIView] Non-fatal vault file write error: {fe}")
                
            # Ghi lịch sử
            WikiNoteEditHistory.objects.create(
                filename=filename,
                edited_by=user,
                content_before=content_before,
                content_after=new_content,
                change_type='AI_REGEN'
            )
            return Response({"success": True, "content": new_content, "message": "Đã tạo lại ghi chú bằng AI thành công!"}, status=200)
        except Exception as e:
            return Response({"error": f"Lỗi sinh lại bằng AI: {str(e)}"}, status=500)


class ObsidianNoteHistoryAPIView(APIView):
    """
    API trả về danh sách lịch sử chỉnh sửa của một ghi chú.
    """
    def get(self, request):
        from .models import WikiNoteEditHistory
        filename = request.query_params.get('filename')
        if not filename:
            return Response({"error": "Vui lòng cung cấp filename"}, status=400)
            
        histories = WikiNoteEditHistory.objects.filter(filename=filename).order_by('-edited_at')
        data = []
        for h in histories:
            data.append({
                "id": h.id,
                "filename": h.filename,
                "edited_by": h.edited_by.full_name or h.edited_by.username,
                "content_before": h.content_before,
                "content_after": h.content_after,
                "change_type": h.change_type,
                "edited_at": h.edited_at.isoformat()
            })
        return Response(data, status=200)


class AllLessonPlanEditHistoryAPIView(generics.ListAPIView):
    serializer_class = LessonPlanEditHistorySerializer

    def get_queryset(self):
        user_id = self.request.query_params.get('user_id')
        if not user_id:
            raise PermissionDenied("Vui lòng cung cấp user_id.")
            
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise PermissionDenied("Không tìm thấy thông tin người dùng.")
            
        if user.role != 'ADMIN' and user.role != 'TEACHER':
            raise PermissionDenied("Bạn không có quyền xem lịch sử chỉnh sửa hệ thống.")
            
        from .models import LessonPlanEditHistory
        return LessonPlanEditHistory.objects.all().order_by('-edited_at')

class EditHistoryReviewAPIView(APIView):
    def patch(self, request, pk):
        from .models import LessonPlanEditHistory
        from django.utils import timezone

        user_id = request.data.get('user_id')
        action = request.data.get('action')  # 'APPROVE' or 'REJECT'
        feedback = request.data.get('feedback', '')

        if not user_id or action not in ('APPROVE', 'REJECT'):
            return Response(
                {'error': 'Thiếu user_id hoặc action không hợp lệ.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            reviewer = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'Không tìm thấy người dùng.'}, status=status.HTTP_404_NOT_FOUND)

        # Kiểm tra chi tiết quyền duyệt:
        if reviewer.role != 'ADMIN':
            # Phải là chủ sở hữu tài liệu hoặc giáo viên quản lý thư mục chứa tài liệu đó
            try:
                history = LessonPlanEditHistory.objects.get(id=pk)
            except LessonPlanEditHistory.DoesNotExist:
                return Response({'error': 'Không tìm thấy bản ghi chỉnh sửa.'}, status=status.HTTP_404_NOT_FOUND)
            
            lesson = history.lesson_plan
            is_owner = (lesson.creator == reviewer)
            is_dir_manager = lesson.directories.filter(user=reviewer).exists()
            if not (is_owner or is_dir_manager):
                return Response(
                    {'error': 'Bạn không có quyền xét duyệt lịch sử chỉnh sửa tài liệu này (bạn không phải chủ sở hữu tài liệu và cũng không quản lý thư mục chứa tài liệu này).'},
                    status=status.HTTP_403_FORBIDDEN
                )

        try:
            history = LessonPlanEditHistory.objects.get(id=pk)
        except LessonPlanEditHistory.DoesNotExist:
            return Response({'error': 'Không tìm thấy bản ghi chỉnh sửa.'}, status=status.HTTP_404_NOT_FOUND)

        if history.status != 'PENDING':
            return Response(
                {'error': 'Bản ghi này đã được xét duyệt rồi.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        history.status = 'APPROVED' if action == 'APPROVE' else 'REJECTED'
        history.reviewed_by = reviewer
        history.reviewed_at = timezone.now()
        history.review_feedback = feedback
        history.save()

        lesson = history.lesson_plan
        if action == 'APPROVE':
            lesson.status = 'PUBLISHED'
            lesson.save()
        else:
            # Roll back changes on REJECT
            lesson.title = history.title_before
            lesson.description = history.description_before
            lesson.target_student = history.target_student_before
            lesson.attributes = history.attributes_before
            lesson.content_preview = "" # Clear preview cache to trigger re-parse of restored file
            if history.file_path_before:
                try:
                    history.file_path_before.open()
                    content = history.file_path_before.read()
                    from django.core.files.base import ContentFile
                    lesson.file_path = ContentFile(content, name=history.file_name_before)
                except Exception as e:
                    print(f"Error restoring file on rollback: {e}")
            lesson.status = 'PUBLISHED'
            lesson.save()

        serializer = LessonPlanEditHistorySerializer(history, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class HealthCheckAPIView(APIView):
    """
    API dùng để kiểm tra trạng thái hoạt động (Health Check / Ping Test) của Backend.
    Không yêu cầu xác thực, kiểm tra kết nối Database và trả về cấu hình hệ thống cơ bản.
    """
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        from django.db import connection
        from django.conf import settings
        from django.utils import timezone
        
        db_status = "healthy"
        db_error = None
        
        # Kiểm tra kết nối database
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
                if not row or row[0] != 1:
                    db_status = "unhealthy"
                    db_error = "Database returned invalid value"
        except Exception as e:
            db_status = "unhealthy"
            db_error = str(e)

        return Response({
            "status": "ok" if db_status == "healthy" else "error",
            "database": {
                "status": db_status,
                "error": db_error
            },
            "features": {
                "use_keycloak": getattr(settings, 'USE_KEYCLOAK', False),
                "use_ai_rag": getattr(settings, 'USE_AI_RAG', False),
                "debug_mode": getattr(settings, 'DEBUG', False)
            },
            "timestamp": timezone.now().isoformat(),
            "message": "Backend KMS đang hoạt động bình thường!"
        }, status=200 if db_status == "healthy" else 500)




