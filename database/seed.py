"""Exécuter depuis backend avec DATABASE_URL du propriétaire, uniquement pour les démonstrations."""
import os
import sys
from getpass import getpass
from dotenv import load_dotenv
from app.db import connect, actor
from app.security import hash_password
from database.seed_history import ajouter_un_mois
load_dotenv()
ACCOUNTS = [
    ("Administratrice démo","admin@cloudguard.test","ADMIN","DEMO_ADMIN_PASSWORD"),
    ("Technicien démo","tech@cloudguard.test","TECHNICIAN","DEMO_TECH_PASSWORD"),
    ("Superviseur démo","supervisor@cloudguard.test","SUPERVISOR","DEMO_SUP_PASSWORD"),
]
def main():
    if "--owner" in sys.argv:
        os.environ["DATABASE_URL"] = getpass("DSN PostgreSQL du propriétaire (masqué) : ")
    for _,_,_,key in ACCOUNTS:
        if not os.getenv(key):
            os.environ[key] = getpass(key + " (masqué) : ")
        if len(os.getenv(key,""))<12:
            raise SystemExit(f"{key}: fournir un mot de passe de démonstration d'au moins 12 caractères.")
    with connect() as conn:
        for name,email,role,key in ACCOUNTS:
            conn.execute("INSERT INTO app_user(name,email,role,password_hash) VALUES (%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING",(name,email,role,hash_password(os.environ[key])))
        for name,desc in [("Paiement","API de paiement"),("Réservation","Plateforme de réservation"),("Logistique","Suivi des livraisons")]:
            conn.execute("INSERT INTO service(name,description) VALUES (%s,%s) ON CONFLICT(name) DO NOTHING",(name,desc))
        admin=conn.execute("SELECT id FROM app_user WHERE email='admin@cloudguard.test'").fetchone()["id"]
        tech=conn.execute("SELECT id FROM app_user WHERE email='tech@cloudguard.test'").fetchone()["id"]
        services=conn.execute("SELECT id FROM service ORDER BY id").fetchall()
        if conn.execute("SELECT count(*) AS n FROM incident").fetchone()["n"]==0:
            actor(conn,admin)
            for j,(title,priority) in enumerate([("API paiement indisponible","CRITICAL"),("Erreur de réservation","HIGH"),("Lenteur suivi colis","MEDIUM"),("Page de suivi incorrecte","LOW"),("Transaction retardée","HIGH"),("Notification non reçue","LOW")]):
                row=conn.execute("INSERT INTO incident(title,description,priority,service_id,created_by) VALUES (%s,%s,%s,%s,%s) RETURNING id",(title,"Donnée synthétique pour la recette",priority,services[j%len(services)]["id"],admin)).fetchone()
                if os.getenv("APP_PHASE", "2")=="2" and j%3!=0:
                    conn.execute("UPDATE incident SET assigned_to=%s WHERE id=%s",(tech,row["id"]))
                    conn.execute("UPDATE incident SET status='IN_PROGRESS' WHERE id=%s",(row["id"],))
                    if j%3==2:
                        conn.execute("UPDATE incident SET status='RESOLVED' WHERE id=%s",(row["id"],))
        if os.getenv("APP_PHASE", "2")=="2":
            ajouter_un_mois(conn)
        print("Comptes et données synthétiques disponibles. Aucun mot de passe affiché.")
if __name__=="__main__":
    main()
