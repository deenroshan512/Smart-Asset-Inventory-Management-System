"""Keep Asset.status in sync whenever repair tickets change."""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.assets.models import Asset

from .models import RepairTicket


@receiver(pre_save, sender=RepairTicket)
def remember_previous_asset(sender, instance, **kwargs):
    instance._previous_asset_id = (
        RepairTicket.objects.filter(pk=instance.pk).values_list("asset_id", flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=RepairTicket)
@receiver(post_delete, sender=RepairTicket)
def sync_asset_status(sender, instance, **kwargs):
    asset_ids = {instance.asset_id, getattr(instance, "_previous_asset_id", None)} - {None}
    for asset in Asset.objects.filter(pk__in=asset_ids):
        asset.refresh_status()
