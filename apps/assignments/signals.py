"""Keep Asset.status in sync whenever assignments change."""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.assets.models import Asset

from .models import Assignment


@receiver(pre_save, sender=Assignment)
def remember_previous_asset(sender, instance, **kwargs):
    instance._previous_asset_id = (
        Assignment.objects.filter(pk=instance.pk).values_list("asset_id", flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=Assignment)
@receiver(post_delete, sender=Assignment)
def sync_asset_status(sender, instance, **kwargs):
    asset_ids = {instance.asset_id, getattr(instance, "_previous_asset_id", None)} - {None}
    for asset in Asset.objects.filter(pk__in=asset_ids):
        asset.refresh_status()
