from rest_framework.views import exception_handler as drf_handler


def exception_handler(exc, context):
    """Единый формат ошибок: {"detail": "...", "code": "...", "fields": {...}}."""
    response = drf_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and "detail" in data:
        detail = data["detail"]
        if isinstance(detail, list):
            detail = " ".join(str(x) for x in detail)
        code = data.get("code")
        if isinstance(code, list):
            code = code[0] if code else None
        out = {"detail": str(detail), "code": str(code) if code else getattr(data["detail"], "code", None)}
        fields = {k: v for k, v in data.items() if k not in {"detail", "code"}}
        if fields:
            out["fields"] = fields
    else:
        out = {"detail": "Проверьте поля формы", "code": "invalid", "fields": data}
    response.data = out
    return response
