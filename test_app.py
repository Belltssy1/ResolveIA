"""Testes de aceitação isolados do banco e sem chamadas externas."""
import unittest, tempfile, os
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app

class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patch=patch.object(app,"DB",Path(self.tmp.name)/"test.db");self.patch.start()
        self.env=patch.dict(os.environ,{"GEMINI_API_KEY":"","DATABASE_URL":"","VERCEL":""});self.env.start()
        self.client=TestClient(app.app);self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None);self.env.stop();self.patch.stop();self.tmp.cleanup()
    def login(self,username,pw):
        c=TestClient(app.app);r=c.post("/api/login",json={"username":username,"password":pw})
        self.assertEqual(r.status_code,200,r.text);return c
    def users(self):
        a=self.login("admin","Admin@123")
        response=a.post("/api/users",json={"username":"limpeza","name":"Mariana de Teste","password":"Equipe@123","role":"funcionario"})
        self.assertEqual(response.status_code,201)
        return (self.login("morador","Morador@123"),self.login("funcionario","Equipe@123"),self.login("limpeza","Equipe@123"),a)
    def new(self,c,title="Vazamento na piscina",message="Há vazamento de água perto da piscina. Precisa de manutenção urgente."):
        r=c.post("/api/tickets",json={"title":title,"location":"Área comum","message":message})
        self.assertEqual(r.status_code,201,r.text);return r.json()
    def shift(self,c,sector):
        r=c.post("/api/shift/start",json={"sector":sector,"hours":8});self.assertEqual(r.status_code,200,r.text)
    def test_auth_and_permissions(self):
        self.assertEqual(self.client.get("/api/tickets").status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"username":"morador","password":"errada"}).status_code,401)
        r,f,l,a=self.users()
        self.assertEqual(r.get("/api/users").status_code,403)
        self.assertEqual(f.get("/api/report?day="+app.localday().isoformat()).status_code,403)
        self.assertEqual(f.post("/api/tickets",json={"title":"Teste","location":"Hall","message":"Teste de manutenção."}).status_code,403)
        self.assertEqual(a.post("/api/users",json={"username":"outro","name":"Outro Morador","password":"Senha@123","role":"morador","unit":"Bloco B"}).status_code,201)
        t=self.new(r)
        other=self.login("outro","Senha@123")
        self.assertEqual(other.get("/api/tickets").json()["tickets"],[])
        self.assertEqual(other.post("/api/tickets/"+str(t["id"])+"/self",json={"solved":True}).status_code,409)
    def test_area_claim_response_and_report(self):
        r,f,l,a=self.users();tid=self.new(r)["id"]
        self.assertEqual(f.get("/api/tickets").json()["queue"],0)
        self.shift(f,"Manutenção");self.shift(l,"Limpeza")
        self.assertEqual(f.get("/api/tickets").json()["queue"],1)
        self.assertEqual(l.get("/api/tickets").json()["queue"],0)
        self.assertEqual(l.post(f"/api/tickets/{tid}/claim").status_code,409)
        self.assertEqual(f.post(f"/api/tickets/{tid}/claim").status_code,200)
        self.assertEqual(f.post(f"/api/tickets/{tid}/claim").status_code,409)
        self.assertEqual(f.post(f"/api/tickets/{tid}/finish",json={"resolution":"Reparo fictício realizado.","reviewed":False}).status_code,400)
        self.assertEqual(f.post(f"/api/tickets/{tid}/finish",json={"resolution":"Reparo fictício realizado.","reviewed":True}).status_code,200)
        self.assertEqual(r.get("/api/tickets").json()["tickets"][0]["status"],"Resolvido")
        rep=a.get("/api/report?day="+app.localday().isoformat()).json()
        self.assertEqual(rep["totals"],{"opened":1,"accepted":1,"resolved":1,"self_resolved":0,"pending":0})
        self.assertIn("Re",a.get("/api/report/export?day="+app.localday().isoformat()).text)
        summary=a.post("/api/report/summary?day="+app.localday().isoformat()).json()
        self.assertIn("regras",summary["mode"].lower())
    def test_self_service_and_help(self):
        r,f,l,a=self.users();self.shift(f,"Administração")
        t=self.new(r,"Como acompanhar chamado?","Quero saber como acompanhar o status de um chamado.")
        self.assertEqual(t["status"],"Autoatendimento")
        self.assertIn("Meus chamados",t["suggestion"])
        self.assertEqual(f.get("/api/tickets").json()["queue"],0)
        self.assertEqual(r.post(f"/api/tickets/{t['id']}/self",json={"solved":True}).status_code,200)
        rep=a.get("/api/report?day="+app.localday().isoformat()).json()
        self.assertEqual(rep["totals"]["self_resolved"],1)
        t=self.new(r,"Como alterar o modo escuro?","Gostaria de saber como mudar a aparência.")
        self.assertEqual(r.post(f"/api/tickets/{t['id']}/self",json={"solved":False}).status_code,200)
        self.assertEqual(f.get("/api/tickets").json()["queue"],1)
        self.assertIn("Meus chamados",r.post("/api/help",json={"question":"Como acompanhar um chamado?"}).json()["answer"])
        self.assertIn("expediente",f.post("/api/help",json={"question":"Como iniciar meu expediente?"}).json()["answer"])
    def test_shift_release_and_admin_route(self):
        r,f,l,a=self.users();t=self.new(r);self.shift(f,"Manutenção")
        self.assertEqual(f.post("/api/tickets/"+str(t["id"])+"/claim").status_code,200)
        self.assertEqual(f.post("/api/shift/end").status_code,200)
        self.assertEqual(r.get("/api/tickets").json()["tickets"][0]["status"],"Aberto")
        self.assertEqual(a.patch(f"/api/tickets/{t['id']}/route",json={"sector":"Limpeza","priority":"Média","reason":"Revisão de teste."}).status_code,200)
        self.shift(l,"Limpeza");self.assertEqual(l.get("/api/tickets").json()["queue"],1)
    def test_ai_mock_and_emergency(self):
        r,f,l,a=self.users()
        raw={"sector":"Manutenção","priority":"Alta","summary":"Vazamento","suggestion":"Equipe verifica","self_topic":"tema"}
        with patch.object(app,"has_key",return_value=True),patch.object(app,"ask_json",return_value=(raw,"mock")):
            d=self.new(r)
            self.assertEqual(d["origin"],"Gemini");self.assertEqual(d["status"],"Aberto")
        t=self.new(r,"Como resolver vazamento de gás?","Cheiro de gás no corredor. Preciso de ajuda urgente.")
        self.assertNotEqual(t["status"],"Autoatendimento")
        t=self.new(r,"Como reparar o sistema hidráulico?","Como fazer um reparo no sistema hidráulico do condomínio?")
        self.assertNotEqual(t["status"],"Autoatendimento")
        with patch.object(app,"has_key",return_value=True),patch.object(app,"ask_json",side_effect=app.AIError("timeout")):
            t=self.new(r)
            self.assertIn("indisponível",t["origin"])
    def test_archive_past_day(self):
        r,f,l,a=self.users()
        t=self.new(r);d=app.localday()-timedelta(days=1)
        with app.db() as c:
            c.execute("UPDATE meta SET value=? WHERE key='first_day'",(d.isoformat(),))
            at=app.bounds(d)[0]
            c.execute("UPDATE tickets SET created=? WHERE id=?",(at,t["id"]))
            c.execute("UPDATE events SET at=? WHERE ticket_id=?",(at,t["id"]))
        app.maintenance()
        result=a.get("/api/report?day="+d.isoformat()).json()
        self.assertTrue(result["closed"]);self.assertEqual(result["totals"]["opened"],1)
        with app.db() as c:self.assertIsNotNone(c.execute("SELECT day FROM daily_reports WHERE day=?",(d.isoformat(),)).fetchone())
    def test_public_registration_approval(self):
        self.assertEqual(self.client.get("/cadastro").status_code,200)
        r=self.client.post("/api/register",json={"username":"novo_morador","name":"Novo Morador","password":"Senha@123","role":"morador","unit":"Bloco B 101"})
        self.assertEqual(r.status_code,201);self.assertTrue(r.json()["approved"])
        new=self.login("novo_morador","Senha@123");self.assertEqual(new.get("/api/me").json()["role"],"morador")
        self.assertEqual(self.client.post("/api/register",json={"username":"falsoadmin","name":"Falso Admin","password":"Senha@123","role":"administrador"}).status_code,400)
        r=self.client.post("/api/register",json={"username":"novo_func","name":"Novo Funcionario","password":"Senha@123","role":"funcionario"})
        self.assertEqual(r.status_code,201);self.assertFalse(r.json()["approved"]);uid=r.json()["id"]
        self.assertEqual(self.client.post("/api/login",json={"username":"novo_func","password":"Senha@123"}).status_code,403)
        self.assertEqual(new.post(f"/api/users/{uid}/approve").status_code,403)
        admin=self.login("admin","Admin@123")
        self.assertEqual(admin.post(f"/api/users/{uid}/approve").status_code,200)
        employee=self.login("novo_func","Senha@123")
        self.assertEqual(employee.get("/api/me").json()["role"],"funcionario")
        self.assertEqual(self.client.post("/api/register",json={"username":"novo_morador","name":"Nome","password":"Senha@123","role":"morador","unit":"Bloco B 101"}).status_code,409)
    def test_switch_sector_same_account(self):
        r=self.login("morador","Morador@123");f=self.login("funcionario","Equipe@123")
        maintenance=self.new(r)
        clean=self.new(r,"Limpeza do corredor","O corredor está sujo e precisa de limpeza.")
        self.shift(f,"Manutenção")
        before=f.get("/api/tickets").json()
        self.assertEqual([t["id"] for t in before["tickets"]],[maintenance["id"]])
        self.assertEqual(f.post("/api/tickets/"+str(maintenance["id"])+"/claim").status_code,200)
        result=f.post("/api/shift/change",json={"sector":"Limpeza"})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["shift_until"],before["user"]["shift_until"])
        after=f.get("/api/tickets").json()
        self.assertEqual([t["id"] for t in after["tickets"]],[clean["id"]])
        self.assertEqual(f.post("/api/tickets/"+str(maintenance["id"])+"/claim").status_code,409)
        self.assertEqual(next(t for t in r.get("/api/tickets").json()["tickets"] if t["id"]==maintenance["id"])["status"],"Aberto")
    def test_theme_and_static(self):
        html=self.client.get("/").text
        self.assertIn("themeSelect",html);self.assertIn("Resolve",html)
        self.assertEqual(self.client.get("/static/theme.js").status_code,200)
        self.assertEqual(self.client.get("/static/script.js").status_code,200)
if __name__=="__main__":unittest.main()
