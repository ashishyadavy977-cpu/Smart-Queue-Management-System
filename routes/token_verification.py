from itsdangerous import BadSignature, URLSafeSerializer

from flask import current_app


def make_token_verification_reference(token_id):
    serializer = URLSafeSerializer(
        current_app.config["SECRET_KEY"],
        salt="smart-queue-token-verification-v1",
    )
    return serializer.dumps({"token_id": token_id})


def resolve_token_verification_reference(reference):
    serializer = URLSafeSerializer(
        current_app.config["SECRET_KEY"],
        salt="smart-queue-token-verification-v1",
    )
    try:
        payload = serializer.loads(reference)
    except (BadSignature, TypeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None
    token_id = payload.get("token_id")
    if isinstance(token_id, bool) or not isinstance(token_id, int) or token_id < 1:
        return None
    return token_id