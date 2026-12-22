"""Valida regras do modo nuvem com banco temporário SQLite (sem conexão externa)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app, storage

class CloudRules(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stack=[]
        for p in (
            patch.object(app,"DB",Path(self.tmp.name)/"cloud-test.db"),
            patch.dict(os.environ,{"VERCEL":"1","DATABASE_URL":"","ADMIN_PASSWORD":"SenhaFicticia123456!",
                "REGISTRATION_CODE":"convite-academico-123","CRON_SECRET":"cron-teste-123456789",
                "AI_DAILY_LIMIT":"1","GEMINI_API_KEY":"mock","GEMINI_MODEL":"gemini-test"}),
            patch.object(storage,"cloud",return_value=False),
        ):
            p.start();self.addCleanup(p.stop)
        self.client=TestClient(app.app,base_url="https://testserver")
        self.client.__enter__();self.addCleanup(self.client.__exit__,None,None,None)
    def test_cloud_bootstrap_registration_and_cookie(self):
        self.assertEqual(self.client.get("/api/public-config").json(),{"demo":False,"invitation_required":True})
        self.assertEqual(self.client.post("/api/login",json={"username":"morador","password":"Morador@123"}).status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"username":"admin","password":"Admin@123"}).status_code,401)
        r=self.client.post("/api/login",json={"username":"admin","password":"SenhaFicticia123456!"})
        self.assertEqual(r.status_code,200);self.assertIn("Secure",r.headers["set-cookie"])
        data={"username":"teste_morador","name":"Teste Morador","password":"Ficticia@123","role":"morador","unit":"A 101"}
        self.assertEqual(self.client.post("/api/register",json=data).status_code,403)
        data["invitation_code"]="convite-academico-123"
        self.assertEqual(self.client.post("/api/register",json=data,headers={"origin":"https://outro.example"}).status_code,403)
        self.assertEqual(self.client.post("/api/register",json=data,headers={"origin":"https://testserver"}).status_code,201)
        self.assertEqual(self.client.post("/api/register",json=data).status_code,409)
    def test_cron_and_quota(self):
        self.assertEqual(self.client.get("/api/cron/daily").status_code,401)
        self.assertEqual(self.client.get("/api/cron/daily",headers={"authorization":"Bearer cron-teste-123456789"}).status_code,200)
        with patch.object(app,"ask_json",return_value=({"summary":"Teste"},"mock")) as m:
            self.assertEqual(app.call_ai("teste",{}),({"summary":"Teste"},"mock"))
            with self.assertRaises(app.AIError):app.call_ai("teste",{})
            self.assertEqual(m.call_count,1)
    def test_cloud_refuses_sqlite_without_url(self):
        with patch.object(storage,"cloud",return_value=True):
            with self.assertRaises(RuntimeError):
                with storage.connection(Path(self.tmp.name)/"must-not-exist.db"):
                    pass

if __name__=="__main__":unittest.main()
