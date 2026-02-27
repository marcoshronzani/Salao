from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from .models import Agendamento


def _normalize_periodo(data_inicio: date, data_fim: date) -> tuple[datetime, datetime]:
    # Converte datas de filtro para um intervalo fechado no dia.
    inicio = datetime.combine(data_inicio, time.min)
    fim = datetime.combine(data_fim, time.max)
    return inicio, fim


def listar_agendamentos(usuario, data_inicio=None, data_fim=None):
    # Lista agendamentos por perfil do usuário e filtro opcional de período.
    queryset = Agendamento.objects.prefetch_related("servico").select_related("usuario")

    if not usuario.is_superuser:
        queryset = queryset.filter(usuario=usuario)

    if data_inicio and data_fim:
        inicio, fim = _normalize_periodo(data_inicio, data_fim)
        queryset = queryset.filter(data_agendamento__range=[inicio, fim])

    return queryset.order_by("-data_agendamento")


def validar_regra_semana(usuario, data_agendamento: datetime, excluir_id=None):
    # Garante no máximo um dia de agendamento por semana para o cliente.
    semana = data_agendamento.isocalendar().week
    ano = data_agendamento.year

    conflitos = Agendamento.objects.filter(
        usuario=usuario,
        data_agendamento__week=semana,
        data_agendamento__year=ano,
    )

    if excluir_id:
        conflitos = conflitos.exclude(id=excluir_id)

    agendamento_na_semana = conflitos.first()
    if (
        agendamento_na_semana
        and agendamento_na_semana.data_agendamento.date() != data_agendamento.date()
    ):
        raise ValidationError(
            f"Você já possui agendamento na data {agendamento_na_semana.data_agendamento:%d/%m/%Y %H:%M}. "
            "Faça o novo agendamento para a mesma data."
        )


def validar_janela_edicao(agendamento, usuario, agora=None):
    # Bloqueia edição com menos de 2 dias de antecedência para cliente.
    if usuario.is_superuser:
        return

    agora = agora or datetime.now()
    data_limite = agendamento.data_agendamento - timedelta(days=2)
    if agora > data_limite:
        raise ValidationError(
            "Não é possível alterar o agendamento com menos de 2 dias de antecedência."
        )


@transaction.atomic
def criar_agendamento(usuario, data_agendamento: datetime, servicos):
    # Cria agendamento com serviços em transação única.
    validar_regra_semana(usuario, data_agendamento)
    agendamento = Agendamento.objects.create(
        data_agendamento=data_agendamento, usuario=usuario
    )
    agendamento.servico.set(servicos)
    return agendamento


@transaction.atomic
def atualizar_agendamento(
    agendamento, data_agendamento: datetime, servicos, usuario_executor
):
    # Atualiza data/serviços aplicando regra de permissão e negócio.
    if not usuario_executor.is_superuser and agendamento.usuario_id != usuario_executor.id:
        raise ValidationError("Você não tem permissão para editar este agendamento.")

    validar_janela_edicao(agendamento, usuario_executor)
    validar_regra_semana(agendamento.usuario, data_agendamento, excluir_id=agendamento.id)

    agendamento.data_agendamento = data_agendamento
    agendamento.save(update_fields=["data_agendamento"])
    agendamento.servico.set(servicos)
    return agendamento


def calcular_metricas_negocio(data_inicio=None, data_fim=None):
    # Consolida quantidade e faturamento de agendamentos finalizados.
    queryset = Agendamento.objects.filter(status=Agendamento.Status.FINALIZADO)

    if data_inicio and data_fim:
        inicio, fim = _normalize_periodo(data_inicio, data_fim)
        queryset = queryset.filter(data_agendamento__range=[inicio, fim])

    return {
        "quantidade": queryset.count(),
        "soma_valores": queryset.aggregate(soma=Sum("servico__valor"))["soma"],
    }
