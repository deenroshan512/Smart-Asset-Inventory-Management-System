from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.db.models.functions import ExtractYear
from django.shortcuts import redirect, render

from apps.assets.models import Asset
from apps.assignments.models import Assignment
from apps.inventory.models import InventoryItem
from apps.maintenance.models import RepairTicket

from .charts import bar_rows, choice_counts
from .forms import RepairTicketForm


@login_required
def dashboard(request):
    user = request.user
    my_tickets = RepairTicket.objects.filter(reported_by=user)
    context = {
        "my_assignments": Assignment.objects.active().filter(employee=user).select_related("asset"),
        "my_tickets": my_tickets.select_related("asset")[:10],
        "my_ticket_chart": choice_counts(my_tickets, "status", RepairTicket.Status.choices),
    }

    if user.is_technician or user.is_admin:
        queue = RepairTicket.objects.active().filter(assigned_technician=user)
        context["technician_tickets"] = queue.select_related("asset")
        # Priority is ordered, so keep Low -> Critical order rather than sorting by count.
        context["queue_priority_chart"] = choice_counts(queue, "priority", RepairTicket.Priority.choices)

    if user.is_admin:
        asset_status_chart = choice_counts(Asset.objects.all(), "status", Asset.Status.choices)
        purchases_by_year = (
            Asset.objects.annotate(year=ExtractYear("purchase_date"))
            .values_list("year")
            .annotate(n=Count("pk"))
            .order_by("year")
        )
        context.update(
            {
                "total_assets": asset_status_chart["total"],
                "asset_status_chart": asset_status_chart,
                "asset_type_chart": choice_counts(Asset.objects.all(), "asset_type", Asset.AssetType.choices, sort=True),
                "ticket_status_chart": choice_counts(RepairTicket.objects.all(), "status", RepairTicket.Status.choices),
                "purchase_year_chart": bar_rows((str(year), n) for year, n in purchases_by_year),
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
