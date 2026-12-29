import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.auth import COOKIE, token_hash
import sqlite3

HEADERS={"X-Atlas-Request":"1"}
ADMIN={"username":"demo-admin","password":"AtlasDemoAdmin!2026"}
VIEWER={"username":"demo-viewer","password":"AtlasDemoViewer!2026"}

def sign_in(client, data=ADMIN):
    client.headers.update(HEADERS)
    assert client.post("/api/login",json=data).status_code==200

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "test.sqlite3"
        self.client = TestClient(create_app(self.path, seed=False, demo=True))
        self.client.__enter__()
        sign_in(self.client)
        self.data = {"tag":"it-test","name":"Test Laptop","category":"Laptop","status":"Available","location":"Aarhus HQ","serial":"SER1"}

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.temp.cleanup()

    def create(self, **overrides):
        return self.client.post("/api/assets", json=self.data | overrides)

    def test_create_and_get(self):
        result = self.create()
        self.assertEqual(result.status_code,201)
        asset = result.json()
        self.assertEqual(asset["tag"],"IT-TEST")
        self.assertEqual(self.client.get(f"/api/assets/{asset['id']}").json(),asset)

    def test_assignment_requires_assignee(self):
        self.assertEqual(self.create(status="Assigned").status_code,422)
        self.assertEqual(self.create(assignee="Person").status_code,422)
        self.assertEqual(self.create(status="Assigned",assignee="Person").status_code,201)

    def test_duplicate_tag_case_insensitive(self):
        self.assertEqual(self.create().status_code,201)
        self.assertEqual(self.create(tag="IT-TEST",serial="SER2").status_code,409)

    def test_duplicate_serial_case_insensitive(self):
        self.assertEqual(self.create().status_code,201)
        self.assertEqual(self.create(tag="IT-NEW",serial="ser1").status_code,409)

    def test_optional_blank_serial(self):
        self.assertEqual(self.create(serial="").status_code,201)
        self.assertEqual(self.create(serial="",tag="IT-NEW").status_code,201)

    def test_update_and_audit(self):
        asset_id=self.create().json()["id"]
        result=self.client.put(f"/api/assets/{asset_id}",json=self.data|{"status":"Assigned","assignee":"Emma"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["status"],"Assigned")
        logs=self.client.get("/api/activity").json()
        self.assertEqual([a["action"] for a in logs],["Updated","Created"])
        self.assertIn("Available to Assigned",logs[0]["detail"])
        self.assertEqual(logs[0]["actor"],"demo-admin")

    def test_delete_leaves_audit(self):
        asset_id=self.create().json()["id"]
        self.assertEqual(self.client.delete(f"/api/assets/{asset_id}").status_code,204)
        self.assertEqual(self.client.get(f"/api/assets/{asset_id}").status_code,404)
        self.assertEqual(self.client.get("/api/activity").json()[0]["action"],"Deleted")

    def test_search_and_filter(self):
        self.create()
        self.create(tag="IT-NEW",serial="SER2",name="Office Monitor",category="Monitor",status="Maintenance")
        self.assertEqual(len(self.client.get("/api/assets",params={"q":"test","category":"Laptop"}).json()),1)
        self.assertEqual(len(self.client.get("/api/assets",params={"status":"Maintenance"}).json()),1)
        self.assertEqual(self.client.get("/api/assets",params={"q":"%"}).json(),[])

    def test_noop_update(self):
        asset_id=self.create().json()["id"]
        self.assertEqual(self.client.put(f"/api/assets/{asset_id}",json=self.data).status_code,200)
        self.assertEqual(len(self.client.get("/api/activity").json()),1)

    def test_not_found_and_bad_inputs(self):
        self.assertEqual(self.client.get("/api/assets/999").status_code,404)
        self.assertEqual(self.client.delete("/api/assets/999").status_code,404)
        self.assertEqual(self.create(category="Unknown").status_code,422)
        self.assertEqual(self.create(purchase_date="not-a-date").status_code,422)
        self.assertEqual(self.create(tag="bad tag").status_code,422)

    def test_persistence(self):
        asset=self.create().json()
        with TestClient(create_app(self.path, seed=False, demo=True)) as another:
            sign_in(another)
            self.assertEqual(another.get(f"/api/assets/{asset['id']}").json(),asset)

    def test_seed_only_once(self):
        with TestClient(create_app(self.path, seed=True,demo=True)) as seeded:
            sign_in(seeded)
            assets=seeded.get("/api/assets").json()
            self.assertEqual(len(assets),12)
            seeded.delete(f"/api/assets/{assets[0]['id']}")
        with TestClient(create_app(self.path, seed=True,demo=True)) as again:
            sign_in(again)
            self.assertEqual(len(again.get("/api/assets").json()),11)

    def test_authentication_required(self):
        with TestClient(create_app(self.path,seed=False,demo=True)) as anon:
            self.assertEqual(anon.get("/api/assets").status_code,401)
            self.assertEqual(anon.get("/api/activity").status_code,401)
            self.assertEqual(anon.post("/api/assets",json=self.data,headers=HEADERS).status_code,401)

    def test_bad_password_and_unknown_user(self):
        self.assertEqual(self.client.post("/api/login",json={"username":"demo-admin","password":"incorrect"}).status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"username":"unknown","password":"incorrect"}).json(),{"detail":"Invalid username or password."})

    def test_viewer_can_read_not_write(self):
        asset_id=self.create().json()["id"]
        with TestClient(create_app(self.path,seed=False,demo=True)) as viewer:
            sign_in(viewer,VIEWER)
            self.assertEqual(viewer.get("/api/assets").status_code,200)
            self.assertEqual(viewer.get(f"/api/assets/{asset_id}").status_code,200)
            self.assertEqual(viewer.get("/api/activity").status_code,200)
            self.assertEqual(viewer.post("/api/assets",json=self.data|{"tag":"IT-NEW"}).status_code,403)
            self.assertEqual(viewer.put(f"/api/assets/{asset_id}",json=self.data).status_code,403)
            self.assertEqual(viewer.delete(f"/api/assets/{asset_id}").status_code,403)

    def test_session_cookie_hashed_and_revoked(self):
        result=self.client.post("/api/login",json=ADMIN)
        cookie=result.headers["set-cookie"]
        self.assertIn("HttpOnly",cookie)
        self.assertIn("SameSite=strict",cookie)
        token=self.client.cookies.get(COOKIE)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sessions WHERE token_hash=?",(token_hash(token),)).fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sessions WHERE token_hash=?",(token,)).fetchone()[0],0)
            self.assertNotEqual(conn.execute("SELECT password_hash FROM users WHERE username='demo-admin'").fetchone()[0],ADMIN["password"])
        self.assertEqual(self.client.post("/api/logout").status_code,204)
        self.assertEqual(self.client.get("/api/me").status_code,401)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sessions WHERE token_hash=?",(token_hash(token),)).fetchone()[0],0)

    def test_csrf_header_required(self):
        self.client.headers.pop("X-Atlas-Request")
        self.assertEqual(self.client.post("/api/login",json=ADMIN).status_code,403)
        self.assertEqual(self.client.post("/api/assets",json=self.data).status_code,403)
        self.assertEqual(self.client.post("/api/logout").status_code,403)

    def test_expired_session(self):
        token=self.client.cookies.get(COOKIE)
        with sqlite3.connect(self.path) as conn:
            conn.execute("UPDATE sessions SET expires_at=0 WHERE token_hash=?",(token_hash(token),))
        self.assertEqual(self.client.get("/api/me").status_code,401)

    def test_non_demo_mode_disables_demo_login(self):
        with TestClient(create_app(self.path,seed=False,demo=False)) as normal:
            normal.headers.update(HEADERS)
            self.assertEqual(normal.get("/api/config").json(),{"demo":False})
            self.assertEqual(normal.post("/api/login",json=ADMIN).status_code,401)

if __name__=="__main__":
    unittest.main()
