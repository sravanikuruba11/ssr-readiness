"""
Single shared slowapi Limiter instance used by both main.py and api/auth.py.

Centralising the limiter here means the in-memory storage is shared across
all routes, so resetting it in tests clears counters for every endpoint.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
