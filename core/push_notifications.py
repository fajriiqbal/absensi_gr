import json

from django.conf import settings
from pywebpush import WebPushException, webpush

from accounts.models import PushSubscription, UserGuru


def send_push_notification(users, title, body, url="/"):
    if not settings.WEB_PUSH_VAPID_PUBLIC_KEY or not settings.WEB_PUSH_VAPID_PRIVATE_KEY:
        return 0

    if isinstance(users, (int, str)):
        users = [users]
    if hasattr(users, "values_list"):
        users = UserGuru.objects.filter(pk__in=users)
    elif not hasattr(users, "__iter__"):
        users = [users]

    payload = json.dumps({
        "title": title,
        "body": body,
        "url": url,
    })
    sent = 0
    subscriptions = PushSubscription.objects.filter(user__in=users).select_related("user")
    expired_ids = []
    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=settings.WEB_PUSH_VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.WEB_PUSH_VAPID_SUBJECT},
                content_encoding="aes128gcm",
                ttl=60 * 60,
            )
            sent += 1
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in (404, 410):
                expired_ids.append(subscription.pk)
    if expired_ids:
        PushSubscription.objects.filter(pk__in=expired_ids).delete()
    return sent
