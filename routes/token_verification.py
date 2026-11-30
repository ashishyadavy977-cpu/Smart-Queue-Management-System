from secrets import token_urlsafe

from itsdangerous import BadSignature, URLSafeSerializer

from flask import current_app


def make_token_verification_reference(token_id, nonce=None):
    serializer = URLSafeSerializer(
        current_app.config["SECRET_KEY"],
        salt="smart-queue-token-verification-v1",
    )
    return serializer.dumps({
        "token_id": token_id,
        "nonce": nonce or token_urlsafe(24),
    })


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
    nonce = payload.get("nonce")
    if not isinstance(nonce, str) or not nonce:
        return None
    return token_id


def resolve_token_verification_payload(reference):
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
    nonce = payload.get("nonce")
    if isinstance(token_id, bool) or not isinstance(token_id, int) or token_id < 1:
        return None
    if not isinstance(nonce, str) or not nonce:
        return None
    return payload