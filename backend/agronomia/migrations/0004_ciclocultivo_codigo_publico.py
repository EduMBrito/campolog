"""
Adiciona CicloCultivo.codigo_publico em três passos: um AddField com
default=uuid4 e unique=True daria o mesmo UUID a todas as linhas existentes.
"""
import uuid

from django.db import migrations, models


def gerar_codigos(apps, schema_editor):
    CicloCultivo = apps.get_model("agronomia", "CicloCultivo")
    for ciclo in CicloCultivo.objects.filter(codigo_publico__isnull=True).only("id"):
        ciclo.codigo_publico = uuid.uuid4()
        ciclo.save(update_fields=["codigo_publico"])


class Migration(migrations.Migration):

    dependencies = [
        ("agronomia", "0003_refactor_related_names"),
    ]

    operations = [
        migrations.AddField(
            model_name="ciclocultivo",
            name="codigo_publico",
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.RunPython(gerar_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="ciclocultivo",
            name="codigo_publico",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
