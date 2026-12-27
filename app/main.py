
import os
from contextlib import asynccontextmanager
from pathlib import Path
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from .db import connect, actor
from .schemas import Login, CreateIncident, UpdateIncident, Priority, Status
from .security import issue_token, read_token, verify_password, secret
from .ml.reporting import get_ml_dashboard

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
PHASE = int(os.getenv("APP_PHASE", "2"))
if PHASE not in (1, 2):
    raise RuntimeError("APP_PHASE doit être 1 ou 2.")

@asynccontextmanager
async def lifespan(app):
    secret()
    yield

app = FastAPI(title="CloudGuard", version=f"TP{PHASE}", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, "Connexion requise", headers={"WWW-Authenticate":"Bearer"})
    try:
        user_id = read_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Session expirée ou invalide")
    with connect() as conn:
        user = conn.execute("SELECT id,name,email,role FROM app_user WHERE id=%s", (user_id,)).fetchone()

    # Seuls les comptes humains peuvent accéder à l'API.
    if not user or user["role"] not in {"ADMIN", "TECHNICIAN", "SUPERVISOR"}:
        raise HTTPException(401, "Compte inconnu ou non autorisé")

    return user

def tp2():
    if PHASE < 2:
        raise HTTPException(404, "Fonctionnalité disponible au TP2")

def check_role(user, roles):
    if user["role"] not in roles:
        raise HTTPException(403, "Action non autorisée")

def scope(user):
    if user["role"] == "TECHNICIAN":
        return "(i.created_by=%s OR i.assigned_to=%s)", [user["id"],user["id"]]
    return "TRUE", []

SELECT = """SELECT i.*, s.name AS service_name, creator.name AS creator_name, assignee.name AS assignee_name
FROM incident i JOIN service s ON i.service_id=s.id
JOIN app_user creator ON i.created_by=creator.id
LEFT JOIN app_user assignee ON i.assigned_to=assignee.id"""

def detail(conn, incident_id, user):
    clause, params = scope(user)
    row = conn.execute(SELECT + f" WHERE i.id=%s AND {clause}", [incident_id, *params]).fetchone()
    if not row:
        raise HTTPException(404, "Incident introuvable")
    return row

@app.get("/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
    except Exception:
        raise HTTPException(503, "Base de données indisponible")
    return {"status":"ok", "version":f"TP{PHASE}", "phase":PHASE, "database":"ok", "deployment": "CI-CD"}

@app.post("/api/auth/login")
def login(body: Login):
    with connect() as conn:
        user = conn.execute("SELECT id,name,email,role,password_hash FROM app_user WHERE email=%s", (body.email.lower(),)).fetchone()

    # Les identités techniques ML ne peuvent pas obtenir de JWT.
    if (
        not user
        or user["role"] not in {"ADMIN", "TECHNICIAN", "SUPERVISOR"}
        or not verify_password(body.password, user["password_hash"])
    ):
        raise HTTPException(401, "Identifiants invalides")

    return {"access_token":issue_token(user["id"]), "token_type":"bearer", "user":{k:v for k,v in user.items() if k!="password_hash"}}

@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return user

@app.get("/api/services")
def services(user=Depends(current_user)):
    with connect() as conn:
        return conn.execute("SELECT id,name,description FROM service ORDER BY name").fetchall()

@app.get("/api/incidents")
def incidents(status: Status | None=None, priority: Priority | None=None, service_id: int | None=Query(None,gt=0), limit: int=Query(50,ge=1,le=100), offset: int=Query(0,ge=0), user=Depends(current_user)):
    clause, params = scope(user)
    filters=[clause]
    for value,col in [(status,"status"),(priority,"priority"),(service_id,"service_id")]:
        if value is not None:
            filters.append(f"i.{col}=%s")
            params.append(value)
    with connect() as conn:
        return conn.execute(SELECT+" WHERE "+" AND ".join(filters)+" ORDER BY i.created_at DESC,i.id DESC LIMIT %s OFFSET %s", [*params,limit,offset]).fetchall()

@app.post("/api/incidents", status_code=201)
def create_incident(body: CreateIncident, user=Depends(current_user)):
    check_role(user, {"ADMIN","TECHNICIAN"})
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM service WHERE id=%s",(body.service_id,)).fetchone():
            raise HTTPException(422,"Service inconnu")
        actor(conn, user["id"])
        new = conn.execute("INSERT INTO incident(title,description,priority,service_id,created_by) VALUES (%s,%s,%s,%s,%s) RETURNING id",(body.title,body.description,body.priority,body.service_id,user["id"])).fetchone()
        return detail(conn,new["id"],user)

@app.get("/api/technicians", dependencies=[Depends(tp2)])
def technicians(user=Depends(current_user)):
    check_role(user,{"ADMIN"})
    with connect() as conn:
        return conn.execute("SELECT id,name FROM app_user WHERE role='TECHNICIAN' ORDER BY name").fetchall()

@app.get("/api/incidents/{incident_id}", dependencies=[Depends(tp2)])
def get_incident(incident_id: int,user=Depends(current_user)):
    with connect() as conn:
        return detail(conn,incident_id,user)

@app.patch("/api/incidents/{incident_id}", dependencies=[Depends(tp2)])
def update_incident(incident_id:int,body:UpdateIncident,user=Depends(current_user)):
    check_role(user,{"ADMIN","TECHNICIAN"})
    changes=body.model_dump(exclude_unset=True)
    with connect() as conn:
        # Verrou pour garantir la transition même avec plusieurs utilisateurs.
        row=conn.execute("SELECT * FROM incident WHERE id=%s FOR UPDATE",(incident_id,)).fetchone()
        if not row or (user["role"]=="TECHNICIAN" and user["id"] not in (row["assigned_to"],row["created_by"])):
            raise HTTPException(404,"Incident introuvable")
        if user["role"]=="TECHNICIAN" and (row["assigned_to"]!=user["id"] or set(changes)-{"status"}):
            raise HTTPException(403,"Un technicien ne modifie que le statut de ses incidents affectés")
        if "assigned_to" in changes and changes["assigned_to"] is not None:
            if not conn.execute("SELECT 1 FROM app_user WHERE id=%s AND role='TECHNICIAN'",(changes["assigned_to"],)).fetchone():
                raise HTTPException(422,"Technicien inconnu")
        new_status=changes.get("status",row["status"])
        if new_status!=row["status"] and (row["status"],new_status) not in {("OPEN","IN_PROGRESS"),("IN_PROGRESS","RESOLVED")}:
            raise HTTPException(409,"Transition de statut interdite")
        if new_status!="OPEN" and changes.get("assigned_to",row["assigned_to"]) is None:
            raise HTTPException(409,"Affecter un technicien avant de traiter l'incident")
        actor(conn,user["id"])
        # Clés issues du schéma Pydantic, jamais une colonne arbitraire envoyée par le client.
        columns={"priority":"priority","status":"status","assigned_to":"assigned_to"}
        sql=", ".join(columns[k]+"=%s" for k in changes)
        conn.execute(f"UPDATE incident SET {sql} WHERE id=%s",[*changes.values(),incident_id])
        return detail(conn,incident_id,user)

@app.get("/api/incidents/{incident_id}/history", dependencies=[Depends(tp2)])
def history(incident_id:int,user=Depends(current_user)):
    with connect() as conn:
        detail(conn,incident_id,user)
        return conn.execute("""SELECT h.*, u.name AS author FROM incident_history h JOIN app_user u ON h.changed_by=u.id WHERE h.incident_id=%s ORDER BY h.created_at,h.id""",(incident_id,)).fetchall()

@app.get("/api/stats", dependencies=[Depends(tp2)])
def stats(user=Depends(current_user)):
    check_role(user,{"ADMIN","SUPERVISOR"})
    with connect() as conn:
        # Snapshot commun pour des indicateurs cohérents pendant les modifications concurrentes.
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        by_status={k:0 for k in ("OPEN","IN_PROGRESS","RESOLVED")}
        by_priority={k:0 for k in ("LOW","MEDIUM","HIGH","CRITICAL")}
        by_status.update({x["status"]:x["total"] for x in conn.execute("SELECT * FROM v_status_counts")})
        by_priority.update({x["priority"]:x["total"] for x in conn.execute("SELECT * FROM v_priority_counts")})
        resolution=conn.execute("SELECT * FROM v_resolution").fetchone()
        critical=conn.execute(SELECT+" WHERE i.priority='CRITICAL' AND i.status<>'RESOLVED' ORDER BY i.created_at DESC,i.id DESC").fetchall()
        return {"total":resolution["total"],"resolved":resolution["resolved"],"mean_resolution_hours":resolution["mean_resolution_hours"],"by_status":by_status,"by_priority":by_priority,"by_service":conn.execute("SELECT * FROM v_service_counts ORDER BY total DESC,name").fetchall(),"critical_unresolved":critical}

frontend = os.getenv("FRONTEND_DIR", "").strip()
if frontend:
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")


# --------------------------------------------------
# Machine Learning API
# --------------------------------------------------

@app.get("/api/ml/stats", dependencies=[Depends(tp2)])
def ml_stats(user=Depends(current_user)):
    check_role(user, {"ADMIN", "SUPERVISOR"})

    with connect() as conn:
        conn.execute(
            "SET TRANSACTION ISOLATION LEVEL "
            "REPEATABLE READ, READ ONLY"
        )
        return get_ml_dashboard(conn)


@app.get("/api/ml/predictions", dependencies=[Depends(tp2)])
def ml_predictions(
    anomalies_only: bool = False,
    priority: Priority | None = None,
    is_synthetic: bool | None = None,
    service_id: int | None = Query(None, gt=0),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
):
    check_role(user, {"ADMIN", "SUPERVISOR"})

    filters = ["TRUE"]
    params = []

    if anomalies_only:
        filters.append("is_anomaly = TRUE")

    if priority is not None:
        filters.append("predicted_priority = %s")
        params.append(priority)

    if is_synthetic is not None:
        filters.append("is_synthetic = %s")
        params.append(is_synthetic)

    if service_id is not None:
        filters.append("service_id = %s")
        params.append(service_id)

    sql = (
        "SELECT * FROM public.v_ml_predictions_api "
        "WHERE " + " AND ".join(filters)
        + " ORDER BY predicted_at DESC, id DESC "
        "LIMIT %s OFFSET %s"
    )

    with connect() as conn:
        return conn.execute(
            sql,
            [*params, limit, offset],
        ).fetchall()


@app.get("/api/ml/incidents", dependencies=[Depends(tp2)])
def ml_incidents(
    priority: Priority | None = None,
    status: Status | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
):
    clause, params = scope(user)

    filters = [
        clause,
        "i.source = 'ML'",
    ]

    for value, column in [
        (priority, "priority"),
        (status, "status"),
    ]:
        if value is not None:
            filters.append(f"i.{column} = %s")
            params.append(value)

    sql = (
        SELECT
        + " WHERE "
        + " AND ".join(filters)
        + " ORDER BY i.created_at DESC, i.id DESC "
        "LIMIT %s OFFSET %s"
    )

    with connect() as conn:
        return conn.execute(
            sql,
            [*params, limit, offset],
        ).fetchall()


@app.get("/api/ml/technicians", dependencies=[Depends(tp2)])
def ml_technicians(
    service_id: int | None = Query(None, gt=0),
    user=Depends(current_user),
):
    check_role(user, {"ADMIN", "SUPERVISOR"})

    with connect() as conn:

        if service_id is not None:
            return conn.execute(
                """
                SELECT *
                FROM public.v_technician_service_stats
                WHERE service_id = %s
                ORDER BY technician_id
                """,
                (service_id,),
            ).fetchall()

        return conn.execute(
            """
            SELECT *
            FROM public.v_technician_stats
            ORDER BY technician_id
            """
        ).fetchall()


