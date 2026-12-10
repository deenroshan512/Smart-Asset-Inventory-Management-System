from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render

from apps.assets.models import Asset
from apps.assignments.models import Assignment
from apps.inventory.models import InventoryItem
from apps.maintenance.models import RepairTicket

from .forms import RepairTicketForm


@login_required
def dashboard(request):
    user = request.user
    context = {
        "my_assignments": Assignment.objects.active().filter(employee=user).select_related("asset"),
        "my_tickets": RepairTicket.objects.filter(reported_by=user).select_related("asset")[:10],
    }

    if user.is_technician or user.is_admin:
        context["technician_tickets"] = (
            RepairTicket.objects.active().filter(assigned_technician=user).select_related("asset")
        )

    if user.is_admin:
        status_counts = dict(Asset.objects.values_list("status").annotate(n=Count("id")))
        context.update(
            {
                "total_assets": sum(status_counts.values()),
                "asset_status_counts": [
                    (label, status_counts.get(value, 0)) for value, label in Asset.Status.choices
                ],
                "inventory_items": InventoryItem.objects.count(),
                "low_stock_items": InventoryItem.objects.low_stock().order_by("quantity")[:10],
                "low_stock_count": InventoryItem.objects.low_stock().count(),
                "open_tickets": RepairTicket.objects.active().count(),
                "active_assignments": Assignment.objects.active().count(),
                "recent_tickets": RepairTicket.objects.select_related("asset", "assigned_technician")[:8],
            }
        )
    return render(request, "core/dashboard.html", context)


@login_required
def raise_ticket(request):
    form = RepairTicketForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        ticket = form.save(commit=False)
        ticket.reported_by = request.user
        ticket.save()
        messages.success(request, f"Ticket {ticket.ticket_number} raised for {ticket.asset}.")
        return redirect("core:dashboard")
    return render(request, "core/ticket_form.html", {"form": form})
