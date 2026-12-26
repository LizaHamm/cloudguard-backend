"""Ajoute un mois d'activité synthétique : 18 incidents datés, avec un historique cohérent.

À lancer avec le propriétaire de la base :  python -m database.seed_history --owner
Peut être relancé sans risque : si ces incidents existent déjà, rien n'est ajouté.
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from getpass import getpass

from app.db import connect

MARQUE = "Donnée synthétique : simulation d'un mois d'activité"
PANNES = [
    ("Temps de réponse trop élevé", "MEDIUM"),
    ("Erreurs 500 intermittentes", "HIGH"),
    ("Service injoignable", "CRITICAL"),
    ("Certificat bientôt expiré", "LOW"),
    ("Espace disque presque plein", "HIGH"),
    ("Données affichées en double", "LOW"),
]
# Durée de traitement en heures, selon la priorité : plus c'est grave, plus c'est rapide.
DUREES = {"CRITICAL": 2, "HIGH": 5, "MEDIUM": 12, "LOW": 30}


def ajouter_un_mois(conn) -> int:
    if conn.execute("SELECT 1 FROM incident WHERE description=%s LIMIT 1", (MARQUE,)).fetchone():
        return 0
    comptes = {u["role"]: u for u in conn.execute(
        "SELECT id,role FROM app_user WHERE email IN ('admin@cloudguard.test','tech@cloudguard.test')")}
    admin, tech = comptes["ADMIN"]["id"], comptes["TECHNICIAN"]["id"]
    services = conn.execute("SELECT id,name FROM service ORDER BY id").fetchall()
    maintenant = datetime.now(timezone.utc)

    # Les triggers datent tout à « maintenant ». On les coupe dans cette transaction seulement,
    # et on écrit nous-mêmes le même historique qu'eux, avec des dates passées.
    conn.execute("ALTER TABLE incident DISABLE TRIGGER USER")
    for n in range(18):
        titre, priorite = PANNES[n % 6]
        service = services[(n + n // 6) % len(services)]
        # Les plus anciens sont résolus ; parmi les récents, certains sont encore en cours ou ouverts.
        statut = "RESOLVED" if n < 12 else ("IN_PROGRESS", "OPEN")[n % 2]
        cree = maintenant - timedelta(days=30 - n * 1.6)
        affecte = cree + timedelta(minutes=10 + 5 * (n % 4))
        debut = affecte + timedelta(minutes=15)
        fin = cree + timedelta(hours=DUREES[priorite] + n % 3)
        evenements = [(cree, admin, "CREATED", None, "OPEN")]
        if statut != "OPEN":
            evenements.append((affecte, admin, "ASSIGNMENT_CHANGED", None, str(tech)))
            evenements.append((debut, tech, "STATUS_CHANGED", "OPEN", "IN_PROGRESS"))
        if statut == "RESOLVED":
            evenements.append((fin, tech, "STATUS_CHANGED", "IN_PROGRESS", "RESOLVED"))
        incident = conn.execute(
            """INSERT INTO incident(title,description,priority,status,service_id,created_by,assigned_to,
                                    created_at,updated_at,resolved_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (f"{service['name']} : {titre[0].lower()}{titre[1:]}", MARQUE, priorite, statut, service["id"], admin,
             None if statut == "OPEN" else tech, cree, evenements[-1][0], fin if statut == "RESOLVED" else None),
        ).fetchone()["id"]
        for date, auteur, action, avant, apres in evenements:
            conn.execute(
                """INSERT INTO incident_history(incident_id,changed_by,action,before_value,after_value,created_at)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (incident, auteur, action, avant, apres, date),
            )
    conn.execute("ALTER TABLE incident ENABLE TRIGGER USER")
    return 18


if __name__ == "__main__":
    if "--owner" in sys.argv:
        os.environ["DATABASE_URL"] = getpass("DSN PostgreSQL du propriétaire (masqué) : ")
    with connect() as connexion:
        total = ajouter_un_mois(connexion)
    print(f"{total} incidents ajoutés." if total else "Ces données sont déjà présentes : rien n'a été ajouté.")
