"""
Password reset with a one-time code sent through Telegram.

Codes live only in Redis. They are stored as a keyed hash, expire
on their own, work once, and stop working after a few wrong guesses.
"""
import asyncio
import hashlib
import hmac
import logging
import secrets
from functools import lru_cache

import redis
import redis.asyncio as async_redis

from app.core.config.settings import get_settings
from app.core.exceptions.base import ApplicationException
from app.core.security.hashing import hash_password
from app.db.repositories.refresh_token_repository import (
    RefreshTokenRepository,
)
from app.db.repositories.user_repository import UserRepository
from app.providers.telegram.exceptions import TelegramError
from app.providers.telegram.lifecycle import TelegramLifecycle

logger = logging.getLogger(__name__)

settings = get_settings()

CODE_TTL_SECONDS = 10 * 60
MAX_ATTEMPTS = 5

RESEND_WAIT_SECONDS = 60
MAX_CODES_PER_HOUR = 5

# Shorter than the app's 10 second network timeout
SEND_TIMEOUT_SECONDS = 8

KEY_PREFIX = "photobomb:password_reset"

# Counts the attempt and checks the code in one step, so parallel
# requests can't get extra guesses or use the same code twice.
CHECK_CODE_SCRIPT = """
local saved = redis.call('HGET', KEYS[1], 'hash')
if not saved then
    return 0
end
if saved == ARGV[1] then
    redis.call('DEL', KEYS[1])
    return 1
end
if redis.call('HINCRBY', KEYS[1], 'attempts', 1) >= tonumber(ARGV[2]) then
    redis.call('DEL', KEYS[1])
end
return 0
"""


@lru_cache
def _redis_client() -> async_redis.Redis:
    return async_redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def _digest(value: str) -> str:
    return hmac.new(
        settings.jwt_secret.encode(),
        value.encode(),
        hashlib.sha256,
    ).hexdigest()


class PasswordResetService:

    def __init__(
        self,
        session,
    ):
        self.session = session
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.redis = _redis_client()

    async def send_code(
        self,
        email: str,
    ) -> None:
        """
        Send a code if the account exists. Callers get the same
        result either way, so this doesn't reveal valid emails.
        """
        email_key = _digest(email)

        try:
            await self._check_limits(email_key)

            user = await self.users.get_by_email(email)

            if user is None or not user.is_active:
                return

            code = f"{secrets.randbelow(1_000_000):06d}"
            code_key = self._code_key(email_key)

            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.delete(code_key)
                pipe.hset(
                    code_key,
                    mapping={
                        "hash": _digest(f"{user.id}:{code}"),
                        "attempts": 0,
                    },
                )
                pipe.expire(code_key, CODE_TTL_SECONDS)
                await pipe.execute()

            try:
                await self._send_to_telegram(code)

            except (TelegramError, TimeoutError) as exc:
                logger.exception(
                    "Could not send the password reset code"
                )

                # Let the user retry straight away
                await self.redis.delete(
                    code_key,
                    self._wait_key(email_key),
                )

                raise ApplicationException(
                    "Couldn't send the code through Telegram. Try again.",
                    503,
                ) from exc

        except redis.RedisError as exc:
            raise self._redis_unavailable() from exc

    async def reset_password(
        self,
        email: str,
        code: str,
        new_password: str,
    ) -> None:

        user = await self.users.get_by_email(email)

        if (
            user is None
            or not user.is_active
            or not await self._use_code(user, email, code)
        ):
            raise ApplicationException(
                "The code is wrong or has expired",
                400,
            )

        user.password_hash = hash_password(new_password)

        # Log out every device
        await self.refresh_tokens.revoke_all_for_user(user.id)

        await self.session.commit()

        logger.info("Password reset completed")

    async def _use_code(
        self,
        user,
        email: str,
        code: str,
    ) -> bool:
        try:
            return bool(
                await self.redis.eval(
                    CHECK_CODE_SCRIPT,
                    1,
                    self._code_key(_digest(email)),
                    _digest(f"{user.id}:{code}"),
                    MAX_ATTEMPTS,
                )
            )

        except redis.RedisError as exc:
            raise self._redis_unavailable() from exc

    async def _check_limits(
        self,
        email_key: str,
    ) -> None:

        allowed = await self.redis.set(
            self._wait_key(email_key),
            1,
            ex=RESEND_WAIT_SECONDS,
            nx=True,
        )

        if not allowed:
            raise ApplicationException(
                "Wait a minute before asking for another code",
                429,
            )

        hour_key = f"{KEY_PREFIX}:hour:{email_key}"

        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.set(hour_key, 0, ex=60 * 60, nx=True)
            pipe.incr(hour_key)
            _, count = await pipe.execute()

        if count > MAX_CODES_PER_HOUR:
            raise ApplicationException(
                "Too many codes requested. Try again in an hour.",
                429,
            )

    @staticmethod
    async def _send_to_telegram(
        code: str,
    ) -> None:

        text = (
            f"PhotoBomb password reset code: {code}\n\n"
            f"It expires in {CODE_TTL_SECONDS // 60} minutes. "
            "If you didn't ask for this, ignore it and don't "
            "share the code."
        )

        # Blocks while Telegram replies, so keep it off the event loop
        await asyncio.to_thread(
            TelegramLifecycle.instance()
            .transport.send_to_saved_messages,
            text,
            SEND_TIMEOUT_SECONDS,
        )

    @staticmethod
    def _code_key(email_key: str) -> str:
        return f"{KEY_PREFIX}:code:{email_key}"

    @staticmethod
    def _wait_key(email_key: str) -> str:
        return f"{KEY_PREFIX}:wait:{email_key}"

    @staticmethod
    def _redis_unavailable() -> ApplicationException:
        logger.exception(
            "Redis is unavailable for password reset"
        )

        return ApplicationException(
            "Password reset is unavailable. Check that Redis is running.",
            503,
        )
