import hashlib
import math
import time

from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    return request.META.get("REMOTE_ADDR", "") if request else ""


def _key(email, ip):
    return "login-fail:" + hashlib.sha256(f"{email}|{ip}".encode()).hexdigest()


def locked_seconds(email, ip):
    data = cache.get(_key(email, ip))
    if not data:
        return 0
    remaining = data.get("locked_until", 0) - time.time()
    return max(0, math.ceil(remaining))


def register_failure(email, ip):
    key = _key(email, ip)
    data = cache.get(key) or {"count": 0, "locked_until": 0}
    data["count"] += 1
    if data["count"] >= settings.LOGIN_MAX_ATTEMPTS:
        data["locked_until"] = time.time() + settings.LOGIN_LOCK_SECONDS
    cache.set(key, data, settings.LOGIN_LOCK_SECONDS)


def clear(email, ip):
    cache.delete(_key(email, ip))
