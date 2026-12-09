from django.contrib.auth.models import Group
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .accounts import record_group_name
from .models import Students, Teachers


@receiver(post_delete, sender=Students)
@receiver(post_delete, sender=Teachers)
def remove_record_account_link(sender, instance, using, **kwargs):
    Group.objects.using(using).filter(name=record_group_name(instance)).delete()
