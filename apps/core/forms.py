from django import forms

from apps.assets.models import Asset
from apps.maintenance.models import RepairTicket


class RepairTicketForm(forms.ModelForm):
    class Meta:
        model = RepairTicket
        fields = ("asset", "issue", "description", "priority")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        assets = Asset.objects.exclude(status__in=Asset.MANUAL_STATUSES)
        if not user.is_admin:
            # Employees can only raise tickets for assets they currently hold.
            assets = assets.filter(assignments__employee=user, assignments__date_returned__isnull=True)
        self.fields["asset"].queryset = assets.distinct()
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-select" if isinstance(field.widget, forms.Select) else "form-control")
