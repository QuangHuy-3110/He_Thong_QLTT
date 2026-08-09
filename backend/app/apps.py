from django.apps import AppConfig
import sys

class AppConfig(AppConfig):
    name = 'app'

    def ready(self):
        # Tự động quét và chạy ngầm các bài giảng chưa hoàn thành khi server khởi động
        if 'runserver' in sys.argv:
            import os
            if os.environ.get('RUN_MAIN') == 'true':
                # Tự động thực thi migration cho cơ sở dữ liệu nếu có thay đổi cột mới
                try:
                    from django.core.management import call_command
                    call_command('migrate', interactive=False, verbosity=0)
                except Exception as mig_err:
                    print(f"[AppConfig] Auto migrate notice: {mig_err}")
                    # Direct SQL fallback cho các cột mới của app_approvalrequest
                    from django.db import connection
                    cols_sql = [
                        "ALTER TABLE app_approvalrequest ADD COLUMN request_type varchar(20) DEFAULT 'NEW';",
                        "ALTER TABLE app_approvalrequest ADD COLUMN approval_mode varchar(20) DEFAULT 'MANUAL';",
                        "ALTER TABLE app_approvalrequest ADD COLUMN auto_approval_reason varchar(255) NULL;",
                        "ALTER TABLE app_approvalrequest ADD COLUMN updated_at timestamp NULL;"
                    ]
                    for sql in cols_sql:
                        try:
                            with connection.cursor() as cursor:
                                cursor.execute(sql)
                        except Exception:
                            pass

                try:
                    from .bg_processor import BackgroundProcessManager
                    BackgroundProcessManager.ensure_worker_running()
                except Exception as e:
                    print(f"Lỗi khi khởi tạo background worker thread: {e}")

