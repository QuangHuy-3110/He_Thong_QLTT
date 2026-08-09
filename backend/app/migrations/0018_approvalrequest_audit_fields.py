# Generated manually for ApprovalRequest audit fields

from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('app', '0017_enable_rls_conceptnote'),
    ]

    operations = [
        migrations.AddField(
            model_name='approvalrequest',
            name='request_type',
            field=models.CharField(choices=[('NEW', 'Đăng lần đầu'), ('EDIT', 'Chỉnh sửa cần duyệt lại')], default='NEW', max_length=20),
        ),
        migrations.AddField(
            model_name='approvalrequest',
            name='approval_mode',
            field=models.CharField(choices=[('MANUAL', 'Xét duyệt thủ công'), ('AUTO', 'Tự động duyệt')], default='MANUAL', max_length=20),
        ),
        migrations.AddField(
            model_name='approvalrequest',
            name='auto_approval_reason',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='approvalrequest',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
    ]
