# Diagrammes CloudGuard (Mermaid, rendu GitHub)

## 1. MCD conceptuel
Les associations sont orientées avec les cardinalités minimales et maximales : une ligne d'historique est liée à exactement un incident et un utilisateur ; l'affectation est facultative à la création.

```mermaid
erDiagram
 USER ||--o{ INCIDENT : "déclare"
 USER o|--o{ INCIDENT : "est affecté à"
 SERVICE ||--o{ INCIDENT : "concerne"
 INCIDENT ||--o{ INCIDENT_HISTORY : "possède"
 USER ||--o{ INCIDENT_HISTORY : "renseigne"
 USER { string nom
 string email
 string role
 string mot_de_passe_hache }
 SERVICE { string nom
 string description }
 INCIDENT { string titre
 string description
 string priorite
 string statut
 datetime creation
 datetime mise_a_jour
 datetime resolution }
 INCIDENT_HISTORY { string action
 string avant
 string apres
 datetime date }
```

## 2. MLD relationnel
USER est appelé app_user en SQL pour éviter le mot réservé USER. PK = clé primaire, FK = clé étrangère, UK = unique.

```mermaid
erDiagram
 app_user ||--o{ incident : created_by
 app_user o|--o{ incident : assigned_to
 service ||--o{ incident : service_id
 incident ||--o{ incident_history : incident_id
 app_user ||--o{ incident_history : changed_by
 app_user {
 bigint id PK
 varchar name
 varchar email UK
 varchar role
 text password_hash
 }
 service {
 bigint id PK
 varchar name UK
 text description
 }
 incident {
 bigint id PK
 varchar title
 text description
 varchar priority
 varchar status
 bigint service_id FK
 bigint created_by FK
 bigint assigned_to FK
 timestamptz created_at
 timestamptz updated_at
 timestamptz resolved_at
 }
 incident_history {
 bigint id PK
 bigint incident_id FK
 bigint changed_by FK
 varchar action
 text before_value
 text after_value
 timestamptz created_at
 }
```

## 3. Cas d'utilisation (représentation Mermaid)
Pour une notation UML stricte avec acteurs et ellipses, la source PlantUML est également fournie.

```mermaid
flowchart LR
 A[Admin]
 T[Technicien]
 S[Superviseur]
 subgraph CG[CloudGuard]
 L([Se connecter])
 V([Consulter et filtrer])
 C([Créer incident])
 F([Affecter technicien])
 P([Modifier priorité])
 U([Modifier statut])
 H([Consulter historique])
 K([Consulter indicateurs])
 end
 A --> L & V & C & F & P & U & H & K
 T --> L & V & C & U & H
 S --> L & V & H & K
```

## 4. Architecture et composants
Le frontend ne se connecte jamais directement à PostgreSQL. FastAPI valide le jeton et les permissions, puis exécute des requêtes paramétrées. Les triggers écrivent l'historique atomiquement.

```mermaid
flowchart LR
 U[Utilisateur navigateur] -->|HTTP local / HTTPS privé| N[Nginx sur VM]
 N -->|Fichiers statiques| F[Frontend HTML CSS JS]
 N -->|API REST JSON| B[FastAPI]
 B --> Auth[security.py : JWT / PBKDF2]
 B --> V[schemas.py : validation]
 B --> D[db.py : transactions]
 D -->|TCP 5432 loopback| P[(PostgreSQL)]
 P --> H[Triggers / historique]
 P --> K[Vues KPI]
```

En TP1 FastAPI sert directement le dossier frontend via FRONTEND_DIR. En TP2 Nginx sert les fichiers et transmet uniquement /api/ et /health.

## 5. Classes métier / modèles
Les entités sont des concepts SQL, pas des classes ORM (pas d'ORM dans cette implémentation). Les classes Pydantic et fonctions API sont réellement présentes dans le code.

```mermaid
classDiagram
 class AppUser {
 +int id
 +str name
 +str email
 +str role
 +str password_hash
 }
 class Service {
 +int id
 +str name
 +str description
 }
 class Incident {
 +int id
 +str title
 +str description
 +str priority
 +str status
 +datetime created_at
 +datetime updated_at
 +datetime resolved_at
 }
 class IncidentHistory {
 +int id
 +str action
 +str before_value
 +str after_value
 +datetime created_at
 }
 class CreateIncident {
 +str title
 +str description
 +str priority
 +int service_id
 }
 class UpdateIncident {
 +str priority
 +str status
 +int assigned_to
 +valid()
 }
 AppUser "1" --> "0..*" Incident : déclarant
 AppUser "0..1" --> "0..*" Incident : affectation
 Service "1" --> "0..*" Incident
 Incident "1" --> "0..*" IncidentHistory
 AppUser "1" --> "0..*" IncidentHistory : auteur
 CreateIncident ..> Incident : création
 UpdateIncident ..> Incident : modification
```

## 6. Séquence création (TP1)

```mermaid
sequenceDiagram
 actor U as Utilisateur
 participant F as Frontend
 participant A as API FastAPI
 participant D as PostgreSQL
 U->>F: Remplir formulaire
 F->>A: POST /api/incidents + JWT
 A->>A: Authentification, rôle et validation
 alt Données ou droits invalides
 A-->>F: 401/403/422
 else Requête valide
 A->>D: BEGIN, set_config(actor), INSERT
 D->>D: Trigger CREATED, statut OPEN
 D-->>A: COMMIT, incident enregistré
 A-->>F: 201 Created
 F->>A: GET /api/incidents
 A-->>F: Liste mise à jour
 end
```

## 7. Séquence modification TP2

```mermaid
sequenceDiagram
 actor T as Technicien affecté
 participant F as Frontend
 participant A as API
 participant D as PostgreSQL
 T->>F: Sélectionner RESOLVED
 F->>A: PATCH /api/incidents/id avec JWT
 A->>D: SELECT FOR UPDATE
 A->>A: Contrôler rôle, affectation et transition
 A->>D: Définir actor puis UPDATE
 D->>D: BEFORE date_resolution puis AFTER historique
 D-->>A: COMMIT
 A-->>F: Incident actualisé
 F->>A: GET /api/incidents/id/history
 A-->>F: Auteur, action, avant, après, date
```

## 8. Séquence statistiques

```mermaid
sequenceDiagram
 actor S as Superviseur
 participant F as Frontend
 participant A as API
 participant D as PostgreSQL
 S->>F: Ouvrir dashboard
 F->>A: GET /api/stats + JWT
 A->>A: Vérifier rôle
 A->>D: Transaction lecture seule snapshot
 D-->>A: Agrégats des vues + critiques ouverts
 A-->>F: JSON des indicateurs
 F-->>S: Compteurs et graphiques
```

## 9. Déploiement manuel sur VM

```mermaid
flowchart TB
 Dev[PC équipe] -->|Git push / Pull Request| GitHub[2 dépôts privés GitHub]
 GitHub -->|git clone / pull en lecture seule| VM
 User[Navigateur] -->|Tunnel SSH / HTTPS Tailscale| VM
 subgraph VM[VM Ubuntu - réseau cloud]
 Nginx[Nginx 127.0.0.1:8080] --> Uvicorn[systemd FastAPI :8000]
 Nginx --> Static[Fichiers frontend /var/www/cloudguard]
 Uvicorn --> DB[(PostgreSQL 127.0.0.1:5432)]
 DB --> Disk[(Disque persistant VM)]
 end
```

Le port SSH 22 est limité aux IP d'administration ; aucun port applicatif ni PostgreSQL n'est public. Pas encore de conteneur/cluster/pipeline : ils appartiennent aux TP3–5 et devront être ajoutés aux diagrammes finaux.
