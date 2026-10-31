"""First-party image CAPTCHA and rate limits backed by existing MCH Redis."""
import base64
import hashlib
import hmac
import io
import random
import secrets

import redis
from fastapi import HTTPException, Request
from PIL import Image, ImageDraw, ImageFont
from app.core.config import settings

CAPTCHA_SECONDS = 180
ALPHABET = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'


def _cache():
    try:
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        return client
    except redis.RedisError as exc:
        # Fail closed: never bypass CAPTCHA when Redis is unavailable.
        raise HTTPException(status_code=503, detail='Login verification is temporarily unavailable') from exc


def _digest(challenge_id: str, answer: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f'{challenge_id}:{answer.upper()}'.encode(), hashlib.sha256).hexdigest()


def throttle(request: Request, category: str, identifier: str, *, limit: int, period: int) -> None:
    source = request.client.host if request.client else 'unknown'
    key_id = hashlib.sha256(f'{source}:{identifier.strip().lower()}'.encode()).hexdigest()
    key = f'mch:security:limit:{category}:{key_id}'
    client = _cache()
    try:
        value = client.incr(key)
        if value == 1:
            client.expire(key, period)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail='Login verification unavailable') from exc
    if value > limit:
        raise HTTPException(status_code=429, detail='Too many attempts. Please try later.')


def captcha_image() -> dict:
    client = _cache()
    token = secrets.token_urlsafe(24)
    answer = ''.join(secrets.choice(ALPHABET) for _ in range(5))
    image = Image.new('RGB', (210, 76), '#eef4fc')
    draw = ImageDraw.Draw(image)
    rng = random.SystemRandom()
    font = ImageFont.load_default(size=32)
    for _ in range(9):
        draw.line((rng.randrange(210), rng.randrange(76), rng.randrange(210), rng.randrange(76)),
                  fill=(rng.randrange(110, 200), rng.randrange(110, 200), rng.randrange(120, 215)), width=1)
    for idx, char in enumerate(answer):
        draw.text((15 + idx * 37, rng.randrange(14, 24)), char, font=font,
                  fill=(rng.randrange(20, 85), rng.randrange(30, 95), rng.randrange(75, 155)),
                  stroke_width=0)
    for _ in range(175):
        draw.point((rng.randrange(210), rng.randrange(76)), fill=(rng.randrange(100, 210),)*3)
    data = io.BytesIO()
    image.save(data, format='PNG')
    try:
        client.setex(f'mch:captcha:{token}', CAPTCHA_SECONDS, _digest(token, answer))
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail='Login verification unavailable') from exc
    return {'captcha_id': token, 'image': 'data:image/png;base64,' + base64.b64encode(data.getvalue()).decode(),
            'expires_in': CAPTCHA_SECONDS}


def verify_captcha(challenge_id: str, answer: str) -> bool:
    if not challenge_id or not answer or len(challenge_id) > 100 or len(answer) > 10:
        return False
    try:
        expected = _cache().getdel(f'mch:captcha:{challenge_id}')
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail='Login verification unavailable') from exc
    return bool(expected and hmac.compare_digest(expected.decode(), _digest(challenge_id, answer.strip())))


