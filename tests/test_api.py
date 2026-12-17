"""Recette réelle contre une base de TEST initialisée ; ajoute des incidents synthétiques."""
import os
import unittest
import httpx
from dotenv import load_dotenv
load_dotenv()
BASE=os.getenv("TEST_API_URL","http://127.0.0.1:8000")
@unittest.skipUnless(os.getenv("RUN_INTEGRATION")=="1","Activer RUN_INTEGRATION=1 sur environnement de test")
class IntegrationTests(unittest.TestCase):
    def login(self,email,key):
        r=httpx.post(BASE+"/api/auth/login",json={"email":email,"password":os.environ[key]})
        self.assertEqual(r.status_code,200,r.text)
        return {"Authorization":"Bearer "+r.json()["access_token"]}
    def test_workflow(self):
        self.assertEqual(httpx.get(BASE+"/api/incidents").status_code,401)
        self.assertEqual(httpx.post(BASE+"/api/auth/login",json={"email":"nobody@example.test","password":"wrong"}).status_code,401)
        a=self.login("admin@cloudguard.test","DEMO_ADMIN_PASSWORD")
        t=self.login("tech@cloudguard.test","DEMO_TECH_PASSWORD")
        s=self.login("supervisor@cloudguard.test","DEMO_SUP_PASSWORD")
        sid=httpx.get(BASE+"/api/services",headers=a).json()[0]["id"]
        bad=httpx.post(BASE+"/api/incidents",headers=a,json={"title":"","description":"x","priority":"LOW","service_id":sid})
        self.assertEqual(bad.status_code,422,bad.text)
        payload={"title":"Recette automatisée","description":"Incident synthétique","priority":"CRITICAL","service_id":sid}
        self.assertEqual(httpx.post(BASE+"/api/incidents",headers=s,json=payload).status_code,403)
        r=httpx.post(BASE+"/api/incidents",headers=a,json=payload)
        self.assertEqual(r.status_code,201,r.text)
        i=r.json()["id"]
        self.assertEqual(r.json()["status"],"OPEN")
        self.assertIn(i,[x["id"] for x in httpx.get(BASE+"/api/incidents",headers=a,params={"limit":100}).json()])
        if httpx.get(BASE+"/health").json()["phase"]==1:
            return
        path=BASE+f"/api/incidents/{i}"
        tech=httpx.get(BASE+"/api/auth/me",headers=t).json()["id"]
        before=httpx.get(BASE+"/api/stats",headers=s).json()
        self.assertEqual(httpx.patch(path,headers=s,json={"status":"RESOLVED"}).status_code,403)
        self.assertEqual(httpx.patch(path,headers=a,json={"status":"RESOLVED"}).status_code,409)
        self.assertEqual(httpx.patch(path,headers=a,json={"assigned_to":tech}).status_code,200)
        self.assertEqual(httpx.patch(path,headers=t,json={"priority":"LOW"}).status_code,403)
        self.assertEqual(httpx.patch(path,headers=t,json={"status":"IN_PROGRESS"}).status_code,200)
        r=httpx.patch(path,headers=t,json={"status":"RESOLVED"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertIsNotNone(r.json()["resolved_at"])
        history=httpx.get(path+"/history",headers=s).json()
        self.assertEqual([h["action"] for h in history],["CREATED","ASSIGNMENT_CHANGED","STATUS_CHANGED","STATUS_CHANGED"])
        self.assertEqual(history[-1]["before_value"],"IN_PROGRESS")
        self.assertEqual(history[-1]["after_value"],"RESOLVED")
        self.assertEqual(history[-1]["changed_by"],tech)
        after=httpx.get(BASE+"/api/stats",headers=s).json()
        self.assertEqual(after["by_status"]["RESOLVED"],before["by_status"]["RESOLVED"]+1)
        self.assertNotIn(i,[x["id"] for x in after["critical_unresolved"]])
    def test_donnees_de_demonstration(self):
        s=self.login("supervisor@cloudguard.test","DEMO_SUP_PASSWORD")
        if httpx.get(BASE+"/health").json()["phase"]==1:
            return
        stats=httpx.get(BASE+"/api/stats",headers=s).json()
        self.assertGreaterEqual(stats["total"],10)
        self.assertEqual(sum(stats["by_status"].values()),stats["total"])
        self.assertEqual(sum(stats["by_priority"].values()),stats["total"])
        self.assertEqual(sum(x["total"] for x in stats["by_service"]),stats["total"])
        self.assertGreater(float(stats["mean_resolution_hours"]),1)
if __name__=="__main__":
    unittest.main()
