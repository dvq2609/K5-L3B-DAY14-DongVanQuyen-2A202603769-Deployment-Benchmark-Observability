"""
Kết nối Redis dùng chung cho rate limiter và cost guard.

Lưu ý: redis.from_url() khởi tạo lazy, không ping khi import nên app vẫn khởi động
được khi Redis chưa sẵn sàng.
"""
import redis

from app.config import settings

r = redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
)


def redis_healthy() -> bool:
    """Ping Redis cho GET /ready; trả về False nếu không kết nối được."""
    try:
        return bool(r.ping())
    except (redis.RedisError, OSError):
        return False
