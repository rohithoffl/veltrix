"""Gym colour schemes: chosen at onboarding, changeable by Veltrix and the owner, visible before sign-in."""
from .conftest import auth


def test_default_scheme_is_veltrix(client, gym):
    assert client.get(f"/auth/gym/{gym.code}").json()["theme"] == {"key": "veltrix", "a": None, "b": None}
    assert client.get("/auth/me", headers=auth(gym.owner)).json()["gym"]["theme"]["key"] == "veltrix"


def test_scheme_chosen_at_onboarding(client, platform_token):
    r = client.post("/platform/gyms", headers=auth(platform_token), json={
        "code": "oceangym", "name": "Ocean Gym", "owner_name": "O", "owner_email": "o@ocean.in",
        "owner_password": "owner-pass-1", "theme": "ocean"})
    assert r.status_code == 201, r.text
    assert client.get("/auth/gym/oceangym").json()["theme"]["key"] == "ocean"
    gyms = client.get("/platform/gyms", headers=auth(platform_token)).json()
    assert next(g for g in gyms if g["code"] == "oceangym")["theme"] == "ocean"


def test_custom_scheme_needs_two_valid_colours(client, gym, platform_token):
    bad = client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"theme": "custom", "theme_a": "#12345"})
    assert bad.status_code == 422
    assert client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"theme": "neon"}).status_code == 422
    ok = client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token),
                      json={"theme": "custom", "theme_a": "#FF7A45", "theme_b": "#3D7BFF"})
    assert ok.status_code == 200
    assert client.get(f"/auth/gym/{gym.code}").json()["theme"] == {"key": "custom", "a": "#ff7a45", "b": "#3d7bff"}


def test_owner_can_change_scheme_but_not_trainer(client, gym):
    assert client.put("/gym/theme", headers=auth(gym.trainer), json={"theme": "forest"}).status_code == 403
    r = client.put("/gym/theme", headers=auth(gym.owner), json={"theme": "forest"})
    assert r.json() == {"key": "forest", "a": None, "b": None}
    m = gym.join()
    assert client.get("/auth/me", headers=auth(m["token"])).json()["gym"]["theme"]["key"] == "forest"
