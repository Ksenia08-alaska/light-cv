from rest_framework import serializers

from apps.recruiting.models import DEFAULT_WEIGHTS, Campaign, CustomQuestion, Role
from apps.recruiting.services.scoring import TARGET_LEVELS

TRAIT_KEYS = {"social", "cooperation", "organization", "stability", "openness"}


def _clean_list(v):
    if not isinstance(v, list):
        raise serializers.ValidationError("Ожидается список")
    out = []
    for x in v:
        s = str(x).strip()[:80]
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s)
    return out[:30]


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "title", "description", "seats", "level", "employer_note", "required_skills", "nice_skills",
                  "criteria", "profile_targets", "success_criteria", "criteria_confirmed", "order"]

    def validate_required_skills(self, v):
        return _clean_list(v)

    def validate_nice_skills(self, v):
        return _clean_list(v)

    def validate_seats(self, v):
        if not 1 <= v <= 100:
            raise serializers.ValidationError("От 1 до 100")
        return v

    def validate_profile_targets(self, v):
        if not isinstance(v, dict):
            raise serializers.ValidationError("Ожидается объект")
        return {k: lvl for k, lvl in v.items() if k in TRAIT_KEYS and lvl in TARGET_LEVELS}

    def validate_criteria(self, v):
        if not isinstance(v, list):
            raise serializers.ValidationError("Ожидается список")
        out = []
        for c in v[:15]:
            if not isinstance(c, dict) or not str(c.get("name", "")).strip():
                continue
            out.append({"name": str(c["name"])[:120], "weight": max(0, min(100, int(c.get("weight") or 0))), "description": str(c.get("description", ""))[:400]})
        return out


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomQuestion
        fields = ["id", "role", "kind", "component", "text", "options", "rubric", "order", "hidden"]

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", "choice"))
        if kind == CustomQuestion.Kind.CHOICE:
            opts = attrs.get("options", getattr(self.instance, "options", []))
            clean = []
            for o in opts or []:
                if isinstance(o, dict) and str(o.get("text", "")).strip():
                    clean.append({"text": str(o["text"])[:300], "score": max(0, min(3, int(o.get("score") or 0)))})
            if len(clean) < 2:
                raise serializers.ValidationError({"options": ["Нужно минимум 2 варианта"]})
            if not any(o["score"] > 0 for o in clean):
                raise serializers.ValidationError({"options": ["Хотя бы один вариант должен давать баллы"]})
            attrs["options"] = clean
        return attrs


class CampaignSerializer(serializers.ModelSerializer):
    roles = RoleSerializer(many=True, read_only=True)
    questions = QuestionSerializer(many=True, read_only=True)
    weights = serializers.JSONField(required=False)
    counts = serializers.SerializerMethodField()
    is_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = Campaign
        fields = ["id", "kind", "title", "description", "status", "public_token", "deadline", "language", "weights",
                  "strict_mode", "ai_policy", "collect_telegram", "collect_instagram", "require_cv", "include_cognitive",
                  "include_profile", "include_open", "version", "notify_emails", "response_time", "created_at", "published_at", "closed_at",
                  "roles", "questions", "counts", "is_open"]
        read_only_fields = ["status", "public_token", "version", "created_at", "published_at", "closed_at"]

    def get_counts(self, obj):
        apps = obj.applications.all()
        return {"started": apps.count(), "submitted": apps.filter(status="submitted").count(),
                "analyzed": apps.filter(credit_state__in=["charged", "free", "legacy"]).count(),
                "queued": apps.filter(credit_state="queued").count(),
                "charged": apps.filter(credit_state="charged").count()}

    def to_representation(self, obj):
        from apps.billing.service import budget

        data = super().to_representation(obj)
        data["weights"] = obj.get_weights()
        b = budget(obj)
        data["budget"] = {k: b[k] for k in ("limit", "used", "reserved", "remaining", "queued", "auto_renew")}
        return data

    def validate_weights(self, v):
        if not isinstance(v, dict):
            raise serializers.ValidationError("Ожидается объект")
        w = {k: max(0, min(100, int(v.get(k, DEFAULT_WEIGHTS[k])))) for k in DEFAULT_WEIGHTS}
        if sum(w.values()) != 100:
            raise serializers.ValidationError("Сумма весов должна быть 100")
        return w

    def validate_notify_emails(self, v):
        emails = [e.strip() for e in (v or "").split(",") if e.strip()]
        for e in emails:
            serializers.EmailField().run_validation(e)
        return ", ".join(emails)
