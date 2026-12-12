from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('admin_dashboard', '0012_admininvitation'),
    ]

    operations = [
        migrations.AlterField(
            model_name='aboutpage',
            name='hero_eyebrow',
            field=models.CharField(default='SAFALOOM', max_length=80),
        ),
        migrations.AlterField(
            model_name='aboutpage',
            name='who_title',
            field=models.CharField(default='WHO IS SAFALOOM?', max_length=160),
        ),
        migrations.AlterField(
            model_name='aboutpage',
            name='aesthetic_title',
            field=models.CharField(default='THE SAFALOOM AESTHETIC', max_length=160),
        ),
        migrations.AlterField(
            model_name='aboutpage',
            name='why_title',
            field=models.CharField(default='WHY SAFALOOM?', max_length=160),
        ),
        migrations.AlterField(
            model_name='aboutpage',
            name='profile_title',
            field=models.CharField(default='SAFALOOM AT A GLANCE', max_length=160),
        ),
        migrations.AlterField(
            model_name='contactpage',
            name='hero_eyebrow',
            field=models.CharField(default='CONTACT SAFALOOM', max_length=80),
        ),
        migrations.AlterField(
            model_name='contactpage',
            name='image_alt',
            field=models.CharField(default='SAFALOOM Contact', max_length=255),
        ),
    ]
