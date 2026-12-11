import os
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from unittest.mock import patch
from uuid import UUID

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


# Keep this value identical across test modules because backend.service reads it once at import.
TEST_SECRET = "InfoByte-test-JWT-secret-not-for-production-2026"
TEST_ENV = {
    "JWT_SECRET": TEST_SECRET,
    "DATABASE_URL": "postgresql+psycopg://unused@127.0.0.1:1/InfoByte",
    "COOKIE_SECURE": "0",
}
with patch.dict(os.environ, TEST_ENV):
    from backend.database import get_db
    from backend.main import app
    from backend.models import AuthSession, Base, User
    from backend.service import token_key


COOKIE = "infobyte_session"


class SessionApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, TEST_ENV))
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine, tables=[User.__table__, AuthSession.__table__])

        def test_db():
            with Session(self.engine) as db:
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: test_db}))
        self.client = self.enterContext(TestClient(app, base_url="https://testserver"))
        self.credentials = {"email": "reader@example.com", "password": secrets.token_urlsafe(16)}
        registered = self.client.post("/api/users", json={**self.credentials, "full_name": "Test Reader"})
        self.assertEqual(registered.status_code, 201)
        self.profile = registered.json()

    def login(self, remember=False):
        response = self.client.post("/api/sessions", json={**self.credentials, "remember": remember})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), self.profile)
        return SimpleCookie(response.headers["set-cookie"])[COOKIE]

    def assert_unauthorized(self, token=None):
        headers = {} if token is None else {"Cookie": f"{COOKIE}={token}"}
        response = self.client.get("/api/me", headers=headers)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Аккаунтқа кіріңіз."})

    def store_active_session(self, token):
        # A matching hash and future database expiry isolate JWT validation from revocation.
        with Session(self.engine) as db:
            db.add(AuthSession(token_hash=token_key(token), user_id=UUID(self.profile["id"]),
                               expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
            db.commit()

    def test_login_profile_cookie_flags_and_durations(self):
        self.assertEqual(set(self.profile), {"id", "email", "full_name", "phone"})
        for remember, seconds in ((False, 8 * 3600), (True, 7 * 86400)):
            with self.subTest(remember=remember), patch.dict(os.environ, {"COOKIE_SECURE": str(int(remember))}):
                cookie = self.login(remember)
                self.assertTrue(cookie["httponly"])
                self.assertEqual(cookie["samesite"].lower(), "strict")
                self.assertEqual(cookie["path"], "/")
                self.assertEqual(bool(cookie["secure"]), remember)
                self.assertEqual(cookie["max-age"], str(seconds) if remember else "")

                claims = jwt.decode(cookie.value, TEST_SECRET, algorithms=["HS256"])
                self.assertEqual(claims["sub"], self.profile["id"])
                self.assertIsInstance(claims["jti"], str)
                self.assertTrue(claims["jti"])
                self.assertEqual(claims["exp"] - claims["iat"], seconds)
                with Session(self.engine) as db:
                    session = db.get(AuthSession, token_key(cookie.value))
                    self.assertEqual(str(session.user_id), claims["sub"])
                    self.assertEqual(int(session.expires_at.replace(tzinfo=timezone.utc).timestamp()), claims["exp"])
                me = self.client.get("/api/me")
                self.assertEqual(me.status_code, 200)
                self.assertEqual(me.json(), self.profile)

    def test_missing_cookie_and_wrong_password(self):
        self.assert_unauthorized()
        response = self.client.post("/api/sessions", json={**self.credentials, "password": "wrong-password"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Пошта немесе құпиясөз қате."})
        self.assertNotIn(COOKIE, response.cookies)

    def test_invalid_jwts_even_with_active_database_records(self):
        token = self.login().value
        claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
        signed_data, signature = token.rsplit(".", 1)
        tampered = signed_data + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
        cases = {
            "tampered signature": tampered,
            "expired JWT": jwt.encode(
                {**claims, "iat": claims["iat"] - 3600, "exp": claims["iat"] - 1},
                TEST_SECRET,
                algorithm="HS256",
            ),
            "legacy opaque cookie": secrets.token_urlsafe(32),
            "other algorithm": jwt.encode(claims, TEST_SECRET, algorithm="HS384"),
        }
        for claim in ("sub", "iat", "exp", "jti"):
            incomplete = claims.copy()
            del incomplete[claim]
            cases[f"missing {claim}"] = jwt.encode(incomplete, TEST_SECRET, algorithm="HS256")
        for case, invalid in cases.items():
            with self.subTest(case=case):
                self.store_active_session(invalid)
                self.assert_unauthorized(invalid)

    def test_session_owner_must_match_subject(self):
        other = self.client.post("/api/users", json={**self.credentials, "email": "other@example.com",
                                                     "full_name": "Another Reader"})
        self.assertEqual(other.status_code, 201)
        token = self.login().value
        with Session(self.engine) as db:
            db.get(AuthSession, token_key(token)).user_id = UUID(other.json()["id"])
            db.commit()
        self.assert_unauthorized(token)

    def test_database_expiry_is_enforced_for_a_valid_jwt(self):
        token = self.login().value
        with Session(self.engine) as db:
            db.get(AuthSession, token_key(token)).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        self.assert_unauthorized(token)

    def test_logout_revokes_only_the_current_session(self):
        other = self.login().value
        current = self.login().value
        ids = [jwt.decode(token, TEST_SECRET, algorithms=["HS256"])["jti"] for token in (other, current)]
        self.assertNotEqual(*ids)
        response = self.client.delete("/api/sessions/current")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(SimpleCookie(response.headers["set-cookie"])[COOKIE]["max-age"], "0")
        self.assertNotIn(COOKIE, self.client.cookies)
        self.assert_unauthorized(current)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuthSession, token_key(current)))
        still_signed_in = self.client.get("/api/me", headers={"Cookie": f"{COOKIE}={other}"})
        self.assertEqual(still_signed_in.status_code, 200)
        self.assertEqual(still_signed_in.json(), self.profile)
