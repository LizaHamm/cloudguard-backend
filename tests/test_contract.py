import unittest
import os
from fastapi.testclient import TestClient
from app.main import app, current_user

class ContractTests(unittest.TestCase):
    def setUp(self):
        os.environ["JWT_SECRET"]="x"*64
        self.client=TestClient(app)
    def tearDown(self):
        app.dependency_overrides.clear()
    def test_protected_route(self):
        self.assertEqual(self.client.get("/api/incidents").status_code,401)
    def test_invalid_body(self):
        app.dependency_overrides[current_user]=lambda:{"id":1,"role":"ADMIN"}
        r=self.client.post("/api/incidents",json={"title":" ","description":"x","priority":"LOW","service_id":1})
        self.assertEqual(r.status_code,422)
    def test_supervisor_cannot_create(self):
        app.dependency_overrides[current_user]=lambda:{"id":2,"role":"SUPERVISOR"}
        r=self.client.post("/api/incidents",json={"title":"Test","description":"x","priority":"LOW","service_id":1})
        self.assertEqual(r.status_code,403)
    def test_openapi(self):
        spec=self.client.get("/openapi.json").json()
        self.assertIn("/api/incidents",spec["paths"])
        self.assertIn("/api/incidents/{incident_id}/history",spec["paths"])
