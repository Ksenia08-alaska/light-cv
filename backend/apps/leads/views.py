from django.db import transaction
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.recruiting.services import notify

from .models import Lead


class LeadThrottle(AnonRateThrottle):
    rate = "10/hour"


class LeadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lead
        fields = ["name", "company", "email", "team_size", "language"]


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LeadThrottle])
def create_lead(request):
    """Заявка «Запросить демо» с лендинга."""
    s = LeadSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    with transaction.atomic():
        lead = s.save()
        notify.platform_new_lead(lead)
    return Response({"ok": True}, status=status.HTTP_201_CREATED)
