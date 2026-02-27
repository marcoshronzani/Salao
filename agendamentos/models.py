from django.db import models
from django.contrib.auth.models import User


class Servico(models.Model):
    descricao = models.CharField(max_length=150)
    valor = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return self.descricao


class Agendamento(models.Model):
    class Status(models.TextChoices):
        AGUARDANDO = "AG", "Aguardando Aprovação"
        APROVADO = "AP", "Aprovado"
        RECUSADO = "RC", "Recusado"
        FINALIZADO = "FN", "Finalizado"

    choices_status = Status.choices

    usuario = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
    )
    data_agendamento = models.DateTimeField()
    servico = models.ManyToManyField(Servico)
    status = models.CharField(
        max_length=2, choices=choices_status, default=Status.AGUARDANDO
    )

    class Meta:
        indexes = [
            models.Index(fields=["data_agendamento"]),
            models.Index(fields=["status"]),
            models.Index(fields=["usuario"]),
        ]

    def __str__(self):
        return f"Agendamento: {self.data_agendamento}"
