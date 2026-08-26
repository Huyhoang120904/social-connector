import uuid

from app.models.user import UserRole

OTHER = {"email": "other@b.co", "password": "longenough1"}


async def _tokens(client, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={"email": email, "password": "longenough1"})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "longenough1"})
    return resp.json()


async def _admin_headers(client) -> dict:
    # First registered user is admin per bootstrap rule.
    return {"Authorization": f"Bearer {(await _tokens(client, 'admin@b.co'))['access_token']}"}


async def _user_headers(client) -> dict:
    return {"Authorization": f"Bearer {(await _tokens(client, OTHER['email']))['access_token']}"}


async def test_list_users_admin_only(client):
    admin = await _admin_headers(client)
    await _tokens(client, OTHER["email"])  # ensure non-admin exists
    resp = await client.get("/api/v1/users", headers=admin)
    assert resp.status_code == 200
    emails = [u["email"] for u in resp.json()]
    assert "admin@b.co" in emails and OTHER["email"] in emails


async def test_list_users_forbidden_for_user(client):
    await _admin_headers(client)  # admin exists
    user = await _user_headers(client)
    resp = await client.get("/api/v1/users", headers=user)
    assert resp.status_code == 403
    assert resp.json()["code"] == "permission_denied"


async def test_admin_creates_user_with_role(client):
    admin = await _admin_headers(client)
    resp = await client.post(
        "/api/v1/users",
        headers=admin,
        json={"email": "made@b.co", "password": "longenough1", "role": "admin"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"


async def test_get_user_by_id_authenticated(client):
    user = await _user_headers(client)
    me = await client.get("/api/v1/auth/me", headers=user)
    uid = me.json()["id"]
    resp = await client.get(f"/api/v1/users/{uid}", headers=user)
    assert resp.status_code == 200
    assert resp.json()["id"] == uid


async def test_patch_self_allowed_other_denied(client):
    admin = await _admin_headers(client)
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    admin_id = (await client.get("/api/v1/auth/me", headers=admin)).json()["id"]

    ok = await client.patch(
        f"/api/v1/users/{uid}", headers=user, json={"full_name": "Me Updated"}
    )
    assert ok.status_code == 200 and ok.json()["full_name"] == "Me Updated"

    denied = await client.patch(
        f"/api/v1/users/{admin_id}", headers=user, json={"full_name": "Hax"}
    )
    assert denied.status_code == 403

    admin_patch = await client.patch(
        f"/api/v1/users/{uid}", headers=admin, json={"full_name": "By Admin"}
    )
    assert admin_patch.status_code == 200


async def test_patch_password_rehash(client):
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    resp = await client.patch(f"/api/v1/users/{uid}", headers=user, json={"password": "changed123"})
    assert resp.status_code == 200
    relogin = await client.post(
        "/api/v1/auth/login", json={"email": OTHER["email"], "password": "changed123"}
    )
    assert relogin.status_code == 200


async def test_delete_admin_only(client):
    await _admin_headers(client)
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@b.co", "password": "longenough1"},
    )
    admin = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    forbidden = await client.delete(f"/api/v1/users/{uid}", headers=user)
    assert forbidden.status_code == 403

    ok = await client.delete(f"/api/v1/users/{uuid.uuid4()}", headers=admin)
    assert ok.status_code == 404

    deleted = await client.delete(f"/api/v1/users/{uid}", headers=admin)
    assert deleted.status_code == 204
    gone = await client.get(f"/api/v1/users/{uid}", headers=admin)
    assert gone.status_code == 404


def test_role_values_documented():
    assert {r.value for r in UserRole} == {"user", "admin"}
