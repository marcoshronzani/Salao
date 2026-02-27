from django import forms

from .models import Agendamento, Servico


class FiltroPeriodoForm(forms.Form):
    data_inicio = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    data_fim = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        data_inicio = cleaned_data.get("data_inicio")
        data_fim = cleaned_data.get("data_fim")

        if data_inicio and data_fim and data_inicio > data_fim:
            raise forms.ValidationError(
                "A data de início não pode ser maior que a data final."
            )

        return cleaned_data


class AgendamentoForm(forms.Form):
    data = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local", "class": "form-control"},
        ),
    )
    servicos = forms.ModelMultipleChoiceField(
        queryset=Servico.objects.all(),
        widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 8}),
        error_messages={"required": "Selecione ao menos um serviço."},
    )


class StatusAgendamentoForm(forms.Form):
    status = forms.ChoiceField(
        choices=Agendamento.Status.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class ServicoForm(forms.ModelForm):
    class Meta:
        model = Servico
        fields = ["descricao", "valor"]
        widgets = {
            "descricao": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Digite a descrição"}
            ),
            "valor": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
        }
