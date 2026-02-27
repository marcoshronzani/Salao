from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .forms import AgendamentoForm
from .models import Agendamento, Servico
from .services import atualizar_agendamento, criar_agendamento


class AgendamentoFormTests(TestCase):
    # Garante que o formulário aceite dados válidos no formato da UI.
    def test_form_valido(self):
        servico = Servico.objects.create(descricao="Corte", valor=50)
        form = AgendamentoForm(
            data={
                "data": "2026-03-10T10:30",
                "servicos": [servico.id],
            }
        )
        self.assertTrue(form.is_valid())


class AgendamentoServicesTests(TestCase):
    # Valida regras principais da camada de negócio de agendamentos.
    def setUp(self):
        self.cliente = User.objects.create_user(
            username="cliente@example.com",
            password="senha123",
            first_name="Cliente",
        )
        self.admin = User.objects.create_superuser(
            username="admin@example.com",
            email="admin@example.com",
            password="senha123",
        )
        self.servico = Servico.objects.create(descricao="Escova", valor=80)

    def test_criar_agendamento(self):
        agendamento = criar_agendamento(
            usuario=self.cliente,
            data_agendamento=datetime(2026, 3, 10, 9, 0),
            servicos=[self.servico],
        )
        self.assertEqual(agendamento.usuario, self.cliente)
        self.assertEqual(agendamento.servico.count(), 1)

    def test_bloqueia_agendamento_em_dia_diferente_na_mesma_semana(self):
        criar_agendamento(
            usuario=self.cliente,
            data_agendamento=datetime(2026, 3, 10, 9, 0),
            servicos=[self.servico],
        )
        with self.assertRaises(ValidationError):
            criar_agendamento(
                usuario=self.cliente,
                data_agendamento=datetime(2026, 3, 12, 9, 0),
                servicos=[self.servico],
            )

    def test_bloqueia_edicao_com_menos_de_dois_dias_para_cliente(self):
        agendamento = Agendamento.objects.create(
            usuario=self.cliente,
            data_agendamento=datetime.now() + timedelta(days=1),
        )
        agendamento.servico.add(self.servico)

        with self.assertRaises(ValidationError):
            atualizar_agendamento(
                agendamento=agendamento,
                data_agendamento=datetime.now() + timedelta(days=1, hours=2),
                servicos=[self.servico],
                usuario_executor=self.cliente,
            )

    def test_admin_pode_editar_sem_janela_minima(self):
        agendamento = Agendamento.objects.create(
            usuario=self.cliente,
            data_agendamento=datetime.now() + timedelta(days=1),
        )
        agendamento.servico.add(self.servico)

        atualizado = atualizar_agendamento(
            agendamento=agendamento,
            data_agendamento=datetime.now() + timedelta(days=1, hours=2),
            servicos=[self.servico],
            usuario_executor=self.admin,
        )
        self.assertIsNotNone(atualizado.id)


class AgendamentoViewsTests(TestCase):
    # Testa comportamento de permissão e criação via view.
    def setUp(self):
        self.cliente = User.objects.create_user(
            username="cliente2@example.com",
            password="senha123",
            first_name="Cliente2",
        )
        self.outro_cliente = User.objects.create_user(
            username="outro@example.com",
            password="senha123",
            first_name="Outro",
        )
        self.servico = Servico.objects.create(descricao="Coloração", valor=120)

    def test_cliente_nao_pode_excluir_agendamento(self):
        agendamento = Agendamento.objects.create(
            usuario=self.outro_cliente, data_agendamento=datetime(2026, 3, 10, 9, 0)
        )
        agendamento.servico.add(self.servico)

        self.client.login(username=self.cliente.username, password="senha123")
        response = self.client.get(reverse("excluir_agendamento", args=[agendamento.id]))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Agendamento.objects.filter(id=agendamento.id).exists())

    def test_admin_pode_excluir_agendamento(self):
        admin = User.objects.create_superuser(
            username="admin2@example.com",
            email="admin2@example.com",
            password="senha123",
        )
        agendamento = Agendamento.objects.create(
            usuario=self.outro_cliente, data_agendamento=datetime(2026, 3, 10, 9, 0)
        )
        agendamento.servico.add(self.servico)

        self.client.login(username=admin.username, password="senha123")
        response = self.client.get(reverse("excluir_agendamento", args=[agendamento.id]))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Agendamento.objects.filter(id=agendamento.id).exists())

    def test_criar_agendamento_via_post(self):
        self.client.login(username=self.cliente.username, password="senha123")
        response = self.client.post(
            reverse("novo_agendamento"),
            data={"data": "2026-03-10T10:00", "servicos": [self.servico.id]},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Agendamento.objects.filter(usuario=self.cliente).count(), 1)
