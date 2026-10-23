from .models import AuditLog


def client_ip(request):
    if request is None:
        return None
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    ip = fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")
    return ip or None


def log(action: str, *, organization=None, user=None, obj=None, data=None, request=None, actor: str = ""):
    """Записать действие в журнал."""
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    return AuditLog.objects.create(
        organization=organization,
        user=user,
        actor_label=actor or (str(user) if user else ""),
        action=action,
        object_type=obj.__class__.__name__ if obj is not None else "",
        object_id=str(getattr(obj, "pk", "") or ""),
        data=data or {},
        ip=client_ip(request),
    )
