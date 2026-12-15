# CloudGuard backend

Python FastAPI + PostgreSQL. Le schéma SQL est sous `database/`, les routes et la sécurité sous `app/`, les tests sous `tests/`, les diagrammes sous `docs/` et la configuration de déploiement manuel sous `deploy/`.

Copier `.env.example` en `.env`, renseigner les valeurs, créer la base à partir des scripts 01 à 05, puis lancer `python -m database.seed --owner` et `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.

Phase 1 : `APP_PHASE=1`, routes TP1 uniquement. Phase 2 : `APP_PHASE=2`, toutes les fonctionnalités. Les triggers sont installés dès le départ et préservent toutes les données lors du passage au TP2. L'interface détecte automatiquement la phase.

Tests sans base : `python -m unittest tests.test_unit tests.test_contract -v`. Tests d'intégration : voir le guide, base de test exclusivement. Aucun compte ni secret dans Git.
