REGISTER = {"email": "api-auth@b.co", "password": "longenough1", "full_name": "API"}


async def _register_and_login(client) -> dict:
    reg = await client.post("/api/v1/auth/register", json=REGISTER)
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login", json={"email": REGISTER["email"], "password": REGISTER["password"]}
    )
    assert login.status_code == 200
    return login.json()


async def test_register_first_user_admin(client):
    resp = await client.post("/api/v1/auth/register", json=REGISTER)
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"
    assert "id" in resp.json()
    assert "hashed_password" not in resp.json()


async def test_register_duplicate_conflict(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    resp = await client.post("/api/v1/auth/register", json=REGISTER)
    assert resp.status_code == 409
    assert resp.json()["code"] == "already_exists"


async def test_register_validation_error(client):
    resp = await client.post("/api/v1/auth/register", json={"email": "bad", "password": "x"})
    assert resp.status_code == 422


async def test_login_ok_and_wrong_password(client):
    tokens = await _register_and_login(client)
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]
    bad = await client.post(
        "/api/v1/auth/login", json={"email": REGISTER["email"], "password": "wrongpassword"}
    )
    assert bad.status_code == 401


async def test_me_requires_and_accepts_token(client):
    anon = await client.get("/api/v1/auth/me")
    assert anon.status_code == 401

    tokens = await _register_and_login(client)
    hdr = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=hdr)
    assert me.status_code == 200
    assert me.json()["email"] == REGISTER["email"]


async def test_me_rejects_garbage_token(client):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert resp.status_code == 401


async def test_full_refresh_logout_flow(client):
    tokens = await _register_and_login(client)
    rt = tokens["refresh_token"]

    ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert ref.status_code == 200
    new_rt = ref.json()["refresh_token"]
    assert new_rt != rt

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert replay.status_code == 401

    out = await client.post("/api/v1/auth/logout", json={"refresh_token": new_rt})
    assert out.status_code == 204

    dead = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_rt})
    assert dead.status_code == 401
