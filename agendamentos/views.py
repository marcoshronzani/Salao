from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import AgendamentoForm, FiltroPeriodoForm, StatusAgendamentoForm
from .models import Agendamento, Servico
from .services import (
    atualizar_agendamento,
    calcular_metricas_negocio,
    criar_agendamento,
    listar_agendamentos,
)


def _is_htmx(request):
    # Detecta requisições HTMX para retornar apenas fragmentos HTML.
    return request.headers.get("HX-Request") == "true"


@login_required
def servicos(request):
    # Lista serviços disponíveis para administradores.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    servicos_queryset = Servico.objects.all().order_by("descricao")
    return render(request, "servicos.html", {"servicos": servicos_queryset})


@login_required
def novo_servico(request):
    # Cria novo serviço com validações básicas.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    if request.method == "GET":
        return render(request, "novo_servico.html")

    descricao = (request.POST.get("descricao") or "").strip()
    valor = (request.POST.get("valor") or "").replace(",", ".").strip()

    if not descricao or not valor:
        messages.error(request, "Preencher todos os campos")
        return redirect(reverse("novo_servico"))

    try:
        Servico.objects.create(descricao=descricao, valor=valor)
    except (ValueError, ValidationError):
        messages.error(request, "Erro ao criar o serviço")
        return redirect(reverse("novo_servico"))

    messages.success(request, "Serviço cadastrado")
    return redirect(reverse("servicos"))


@login_required
def editar_servico(request, id):
    # Atualiza dados de serviço existente.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    servico = get_object_or_404(Servico, id=id)
    if request.method == "GET":
        return render(request, "editar_servico.html", {"servico": servico})

    descricao = (request.POST.get("descricao") or "").strip()
    valor = (request.POST.get("valor") or "").replace(",", ".").strip()

    if not descricao or not valor:
        messages.error(request, "Preencher todos os campos")
        return redirect(reverse("editar_servico", kwargs={"id": id}))

    try:
        servico.descricao = descricao
        servico.valor = valor
        servico.save(update_fields=["descricao", "valor"])
    except (ValueError, ValidationError):
        messages.error(request, "Erro ao editar serviço")
        return redirect(reverse("editar_servico", kwargs={"id": id}))

    messages.success(request, "Edição realizada")
    return redirect(reverse("servicos"))


@login_required
def excluir_servicos(request, id):
    # Exclui serviço apenas para administradores.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    servico = get_object_or_404(Servico, id=id)
    servico.delete()
    messages.success(request, "Exclusão realizada")
    return redirect(reverse("servicos"))


@login_required
def agendamentos(request):
    # Lista agendamentos com filtro opcional por período e suporte HTMX.
    filtro_form = FiltroPeriodoForm(request.GET or None)
    data_inicio = None
    data_fim = None

    if filtro_form.is_valid():
        data_inicio = filtro_form.cleaned_data.get("data_inicio")
        data_fim = filtro_form.cleaned_data.get("data_fim")
    elif request.GET:
        messages.error(request, "Preencha as datas corretamente")

    lista_agendamentos = listar_agendamentos(request.user, data_inicio, data_fim)

    context = {
        "agendamentos": lista_agendamentos,
        "filtro_form": filtro_form,
    }
    if _is_htmx(request):
        return render(request, "partials/_agendamentos_list.html", context)

    return render(request, "agendamentos.html", context)


@login_required
def novo_agendamento(request):
    # Cria um novo agendamento para o usuário logado.
    if request.method == "GET":
        form = AgendamentoForm()
        return render(request, "novo_agendamento.html", {"form": form})

    form = AgendamentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Favor preencher os campos corretamente")
        return render(request, "novo_agendamento.html", {"form": form})

    try:
        criar_agendamento(
            usuario=request.user,
            data_agendamento=form.cleaned_data["data"],
            servicos=form.cleaned_data["servicos"],
        )
    except ValidationError as exc:
        form.add_error(None, exc.message)
        messages.error(request, exc.message)
        return render(request, "novo_agendamento.html", {"form": form})

    messages.success(request, "Agendamento cadastrado")
    return redirect(reverse("agendamentos"))


@login_required
def editar_agendamento(request, id):
    # Edita agendamento com validações de permissão e regra de negócio.
    agendamento = get_object_or_404(Agendamento.objects.prefetch_related("servico"), id=id)

    if not request.user.is_superuser and agendamento.usuario_id != request.user.id:
        messages.error(request, "Você não tem permissão para editar este agendamento")
        return redirect(reverse("agendamentos"))

    if request.method == "GET":
        form = AgendamentoForm(
            initial={
                "data": agendamento.data_agendamento.strftime("%Y-%m-%dT%H:%M"),
                "servicos": agendamento.servico.all(),
            }
        )
        return render(
            request,
            "editar_agendamento.html",
            {"agendamento": agendamento, "form": form},
        )

    form = AgendamentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Favor preencher os campos corretamente")
        return render(
            request,
            "editar_agendamento.html",
            {"agendamento": agendamento, "form": form},
        )

    try:
        atualizar_agendamento(
            agendamento=agendamento,
            data_agendamento=form.cleaned_data["data"],
            servicos=form.cleaned_data["servicos"],
            usuario_executor=request.user,
        )
    except ValidationError as exc:
        form.add_error(None, exc.message)
        messages.error(request, exc.message)
        return render(
            request,
            "editar_agendamento.html",
            {"agendamento": agendamento, "form": form},
        )

    messages.success(request, "Agendamento atualizado")
    return redirect(reverse("agendamentos"))


@login_required
def excluir_agendamento(request, id):
    # Exclui agendamento apenas para administradores.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    agendamento = get_object_or_404(Agendamento, id=id)
    agendamento.delete()
    messages.success(request, "Exclusão realizada")
    return redirect(reverse("agendamentos"))


@login_required
def aprovacao_agendamentos(request):
    # Permite ao administrador aprovar/recusar/finalizar agendamentos.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    if request.method == "POST":
        id_agendamento = request.POST.get("id_agendamento")
        agendamento = get_object_or_404(Agendamento, id=id_agendamento)

        form = StatusAgendamentoForm(request.POST)
        if form.is_valid():
            agendamento.status = form.cleaned_data["status"]
            agendamento.save(update_fields=["status"])
            messages.success(
                request,
                f"O agendamento de {agendamento.usuario.first_name} foi alterado.",
            )
        else:
            messages.error(request, "Status inválido.")

        return redirect(reverse("aprovacao_agendamentos"))

    lista_agendamentos = (
        Agendamento.objects.select_related("usuario")
        .prefetch_related("servico")
        .order_by("-data_agendamento")
    )
    return render(
        request,
        "aprovacao_agendamentos.html",
        {"agendamentos": lista_agendamentos},
    )


@login_required
def acompanhamento_negocio(request):
    # Exibe indicadores consolidados de faturamento e volume.
    if not request.user.is_superuser:
        messages.error(request, "Permitido apenas para administradores")
        return redirect(reverse("home"))

    filtro_form = FiltroPeriodoForm(request.GET or None)
    quantidade = None
    soma_valores = None

    if filtro_form.is_valid():
        data_inicio = filtro_form.cleaned_data.get("data_inicio")
        data_fim = filtro_form.cleaned_data.get("data_fim")
        if data_inicio and data_fim:
            metrica_periodo = calcular_metricas_negocio(data_inicio, data_fim)
            quantidade = metrica_periodo["quantidade"]
            soma_valores = metrica_periodo["soma_valores"]
    elif request.GET:
        messages.error(request, "Preencha as datas corretamente")

    total_finalizados = Agendamento.objects.filter(status=Agendamento.Status.FINALIZADO)
    totais = total_finalizados.aggregate(valor_total=Sum("servico__valor"))

    context = {
        "filtro_form": filtro_form,
        "quantidade": quantidade,
        "soma_valores": soma_valores,
        "quantidade_total": total_finalizados.count(),
        "valor_total": totais["valor_total"],
    }
    return render(request, "acompanhamento_negocio.html", context)
