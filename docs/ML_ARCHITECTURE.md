
# CloudGuard - Extension Machine Learning

## 1. Contexte et objectifs

CloudGuard est une application de gestion centralisée des incidents
informatiques.

L'extension Machine Learning a pour objectif de compléter la gestion
manuelle des incidents par une analyse automatique des logs techniques.

Les objectifs sont :

- Collecter et centraliser les logs techniques.
- Détecter automatiquement les anomalies.
- Estimer la priorité des incidents.
- Créer automatiquement des tickets.
- Recommander et affecter un technicien adapté.
- Exploiter les statistiques historiques des incidents.
- Éviter la création de tickets en double.
- Garantir la sécurité et la traçabilité des opérations.

## 2. Architecture cible

Le pipeline ML cible est organisé comme suit :

```mermaid
flowchart TD
    A[Logs Backend] --> D[Collecte et normalisation]
    B[Logs Nginx] --> D
    C[Logs PostgreSQL] --> D
    D --> E[PostgreSQL - system_log]
    E --> F[Extraction des caractéristiques]
    F --> G[Détection des anomalies]
    G --> H{Anomalie détectée}
    H -->|Non| I[Enregistrement de la prédiction]
    H -->|Oui| J[Estimation de la priorité]
    J --> K[Recommandation du technicien]
    K --> L[Enregistrement ML prediction]
    L --> M[Fonction sécurisée create_ml_incident]
    M --> N[Corrélation et déduplication]
    N --> O[Incident CloudGuard]
    O --> P[Historique et interface utilisateur]
```

Cette architecture représente la cible du projet.

La première phase concerne les fondations PostgreSQL, la sécurité,
la création des tickets et les tests automatisés.

Les composants de collecte, de préparation des données et
d'entraînement des modèles restent à développer.

## 3. Analyse de l'environnement existant

L'infrastructure CloudGuard repose notamment sur :

- FastAPI pour le backend.
- PostgreSQL 17 pour la persistance des données.
- Docker pour la conteneurisation.
- Kubernetes K3s pour le déploiement.
- GitHub Actions pour la CI/CD.
- Tailscale pour l'accès sécurisé à l'infrastructure.
- Nginx pour les échanges HTTP.

Les sources de logs identifiées sont :

- Backend FastAPI.
- Nginx.
- PostgreSQL.

Les extraits de logs observés contiennent notamment des requêtes
de vérification de disponibilité Kubernetes, des réponses HTTP
et des événements internes PostgreSQL.

Les données historiques disponibles sont insuffisantes pour
entraîner et évaluer un modèle ML fiable à ce stade.

## 4. Environnement de développement

Le développement ML est réalisé dans un environnement isolé :

- Branche Git : feature/ml-incident-detection.
- PostgreSQL 17 dans un conteneur Docker local.
- Base locale : cloudguard.
- Port PostgreSQL local : 15433.
- Python local : 3.10.
- Python cible CI/CD : 3.13.
- Environnement virtuel Python : .venv.

Cette isolation permet de tester les migrations sans modifier
la base PostgreSQL partagée par les membres de l'équipe.

Aucun mot de passe ni secret ne doit être versionné.

## 5. Extension du modèle de données

### 5.1. Table system_log

Cette table centralise les logs techniques.

Elle contient notamment :

- La source du log.
- La date de génération.
- Le niveau de sévérité.
- Le message.
- Le service associé.
- Le code HTTP.
- Le temps de réponse.
- Une empreinte unique.
- Un indicateur de donnée synthétique.

L'empreinte unique permet de prévenir les insertions en double.

### 5.2. Table ml_prediction

Cette table conserve les résultats des analyses ML.

Elle contient notamment :

- Le log associé.
- Le nom et la version du modèle.
- Le résultat de la détection d'anomalie.
- Le score d'anomalie.
- La priorité prédite.
- Le niveau de confiance éventuel.
- Le technicien recommandé.
- La fenêtre temporelle analysée.
- La clé de corrélation.
- L'incident éventuellement créé.

La conservation des prédictions permet d'assurer la traçabilité
des décisions automatiques.

### 5.3. Table technician_skill

Cette table associe les techniciens aux services métier.

Le niveau de compétence est compris entre 1 et 5.

Les contraintes PostgreSQL empêchent l'association d'un compte
qui ne possède pas le rôle TECHNICIAN.

### 5.4. Table ml_settings

Cette table contient la configuration de sécurité ML.

Par défaut :

    allow_synthetic_incidents = false

Les rôles applicatifs et ML ne peuvent pas modifier cette
configuration.

### 5.5. Extension de la table incident

Deux informations sont ajoutées :

- source : MANUAL ou ML.
- correlation_key : clé de corrélation des incidents ML.

Les incidents existants conservent la source MANUAL.

## 6. Migrations PostgreSQL

| Migration | Description |
|---|---|
| 08_ml_schema.sql | Création des tables et contraintes ML |
| 09_ml_indexes.sql | Indexation des nouvelles données |
| 10_ml_views.sql | Statistiques des techniciens |
| 11_ml_grants.sql | Permissions du rôle PostgreSQL ML |
| 12_ml_ticket_functions.sql | Identité applicative ML et permissions |
| 13_ml_deduplication.sql | Unicité des analyses ML |
| 14_ml_incident_correlation.sql | Corrélation des incidents |
| 16_ml_synthetic_guard.sql | Fonction finale sécurisée : création, corrélation, affectation et protection contre les tickets synthétiques |

Les migrations sont exécutées dans leur ordre numérique.

Les scripts historiques 01 à 05 sont conservés.

Les scripts 06 et 07 concernent le reporting et les benchmarks.

## 7. Statistiques des techniciens

Deux vues PostgreSQL sont disponibles :

- v_technician_stats
- v_technician_service_stats

Les statistiques comprennent notamment :

- Nombre total de tickets affectés.
- Nombre de tickets actifs.
- Nombre de tickets résolus.
- Proportion de tickets résolus.
- Durée moyenne de résolution.
- Compétence par service.

Ces indicateurs constituent une base pour le futur mécanisme
de recommandation des techniciens.

Les statistiques reposent actuellement sur les affectations
courantes des incidents.

La durée de résolution est calculée depuis la création du ticket.
Elle ne représente pas nécessairement le temps de travail réel
du technicien.

## 8. Sécurité

### 8.1. Séparation des rôles PostgreSQL

Trois rôles sont distingués :

- cloudguard_owner : administration du schéma.
- cloudguard_app : opérations applicatives autorisées.
- cloudguard_ml : collecte et traitement des données ML.

Le rôle cloudguard_ml ne dispose pas de droits directs
d'insertion ou de modification des incidents.

Il ne peut pas consulter les mots de passe des utilisateurs.

### 8.2. Identité technique applicative

Une identité technique est créée :

    ml@cloudguard.invalid

Cette identité possède le rôle SERVICE.

Elle permet d'identifier les opérations automatiques dans
l'historique des incidents.

Le backend interdit aux comptes SERVICE :

- L'authentification par mot de passe.
- L'accès aux routes protégées avec un JWT.

### 8.3. Création sécurisée des incidents

La fonction PostgreSQL :

    public.create_ml_incident(bigint, text, text)

constitue le point d'entrée autorisé pour la création
automatique des tickets.

Elle vérifie notamment :

- L'existence de la prédiction.
- La présence d'une anomalie.
- La présence d'une priorité.
- La validité du titre et de la description.
- L'identification du service.
- La présence d'une clé de corrélation.
- La validité du technicien recommandé.
- L'autorisation des données synthétiques.

La fonction utilise SECURITY DEFINER avec un search_path
restrictif et des permissions d'exécution limitées.

### 8.4. Traçabilité

Les triggers historiques de CloudGuard sont conservés.

Les opérations automatiques sont attribuées à l'identité
technique CloudGuard ML.

La création et l'affectation des incidents sont enregistrées
dans incident_history.

## 9. Prévention des doublons

Trois mécanismes complémentaires sont utilisés.

### 9.1. Déduplication des logs

Une empreinte unique empêche l'enregistrement répété
d'un même log identifié par cette empreinte.

### 9.2. Déduplication des prédictions

Une contrainte UNIQUE NULLS NOT DISTINCT empêche
la répétition d'une analyse identique pour :

- Un même log.
- Un même modèle.
- Une même version.
- Une même fenêtre temporelle.

### 9.3. Corrélation des incidents

Un index unique partiel empêche la coexistence de plusieurs
incidents ML actifs pour un même service et une même
clé de corrélation.

Lorsqu'un incident corrélé existe déjà, la nouvelle prédiction
est associée à cet incident.

Une nouvelle anomalie peut créer un nouveau ticket lorsque
l'incident précédent est résolu.

Les nouvelles prédictions ne modifient pas automatiquement
la priorité ou l'affectation d'un incident existant.

## 10. Gestion de la concurrence

La création des tickets utilise notamment :

- Des transactions PostgreSQL.
- Des verrouillages de lignes.
- Un index unique partiel.
- INSERT ON CONFLICT DO NOTHING.
- Une boucle de recherche ou de création.

Un test automatisé utilise deux connexions PostgreSQL
distinctes pour simuler deux créations concurrentes.

Résultat observé :

- Deux prédictions enregistrées.
- Un seul incident créé.
- Deux prédictions associées au même incident.
- Aucun doublon.

Ce comportement a été validé dans l'environnement local.

## 11. Protection des données synthétiques

Les logs synthétiques sont identifiés par is_synthetic.

La création de tickets à partir de ces logs est interdite
par défaut.

Seul le propriétaire de la base peut modifier la configuration.

Le test de concurrence active temporairement cette autorisation
dans une base de test dédiée.

Il restaure ensuite la configuration et supprime ses données.

Cette protection repose sur la fiabilité du marquage des logs.

Une interruption brutale du processus de test peut empêcher
la restauration automatique de la configuration.

Ce test ne doit jamais être exécuté sur la base partagée
ou sur une base de production.

## 12. Tests et validation

### 12.1. Tests automatisés locaux

| Catégorie | Nombre | Résultat |
|---|---:|---|
| Tests unitaires existants | 6 | Réussis |
| Tests de contrat API | 4 | Réussis |
| Tests de sécurité ML | 12 | Réussis |
| Test de concurrence ML | 1 | Réussi |
| Test d'intégration API | 1 | Réussi |
| Total | 24 | Réussis |

### 12.2. Compatibilité Linux et Python 3.13

Les dépendances de production et de test ont été installées
dans un conteneur Python 3.13.

Les 22 tests unitaires, de contrat et de sécurité ML ont réussi.

Temps observé : 4,44 secondes.

Un avertissement de dépréciation Starlette a été observé.
Il n'empêche pas l'exécution des tests.

### 12.3. Tests SQL manuels

Les vérifications portent notamment sur :

- Les contraintes d'intégrité.
- Les permissions PostgreSQL.
- La validation des techniciens.
- La création sécurisée des tickets.
- L'idempotence.
- La déduplication.
- La corrélation.
- La protection des données synthétiques.
- L'historisation des opérations.

### 12.4. Non-régression

Le cycle de vie manuel d'un incident reste fonctionnel :

    OPEN -> IN_PROGRESS -> RESOLVED

Les opérations d'affectation, de changement de statut,
d'historisation et de reporting ont été vérifiées.

## 13. Intégration CI/CD

Le job test du workflow GitHub Actions est adapté pour :

1. Générer des identifiants temporaires.
2. Démarrer PostgreSQL 17.
3. Installer les dépendances verrouillées.
4. Exécuter les tests unitaires et de sécurité.
5. Créer une base temporaire cloudguard_ci.
6. Initialiser les rôles PostgreSQL.
7. Appliquer les scripts historiques.
8. Initialiser les données de démonstration.
9. Appliquer les migrations ML.
10. Exécuter le test de concurrence.
11. Exécuter les tests d'intégration API.
12. Supprimer le conteneur temporaire.

Les dépendances de test sont séparées des dépendances
de production :

- requirements-test.txt
- requirements-test.lock

Les versions et empreintes SHA-256 sont verrouillées.

Les jobs OWASP, build, Docker, GHCR et déploiement Kubernetes
sont conservés.

L'exécution complète du workflow GitHub Actions modifié
reste à valider.

## 14. Modèles ML envisagés

### 14.1. Détection des anomalies

Isolation Forest est envisagé pour détecter les comportements
inhabituels à partir de caractéristiques extraites des logs.

Les caractéristiques candidates comprennent :

- Fréquence des erreurs.
- Proportion des réponses HTTP 5xx.
- Temps de réponse.
- Nombre de requêtes.
- Variations temporelles.
- Niveau de sévérité.

Une agrégation temporelle permettra notamment de distinguer
les comportements habituels des anomalies.

### 14.2. Classification de la priorité

Une approche supervisée utilisant TF-IDF et une régression
logistique est envisagée comme premier modèle de référence.

Les classes correspondent aux priorités CloudGuard :

- LOW
- MEDIUM
- HIGH
- CRITICAL

Cette approche nécessite des données annotées représentatives.

### 14.3. Recommandation des techniciens

Une première approche par score pondéré est envisagée.

Elle pourra exploiter :

- La compétence par service.
- La charge de travail actuelle.
- L'expérience historique.
- La durée de résolution.
- La proportion de tickets résolus.

Une approche supervisée pourra être étudiée lorsque
suffisamment de données historiques seront disponibles.

Ces choix restent à évaluer expérimentalement.

Aucun modèle ML n'a encore été entraîné ou validé.

## 15. État d'avancement

### Réalisé

- Analyse de l'infrastructure existante.
- Identification des sources de logs.
- Environnement PostgreSQL local isolé.
- Extension du schéma relationnel.
- Indexation et statistiques.
- Séparation des permissions.
- Sécurisation de l'authentification.
- Création automatique sécurisée des tickets à partir
  de prédictions enregistrées.
- Déduplication et corrélation.
- Gestion de la concurrence.
- Protection des données synthétiques.
- Tests automatisés locaux.
- Validation des dépendances sous Python 3.13.
- Adaptation du workflow CI/CD.

### À réaliser

- Validation du workflow GitHub Actions.
- Collecte automatisée des logs.
- Parsing et normalisation.
- Constitution des jeux de données.
- Extraction des caractéristiques.
- Entraînement des modèles.
- Évaluation des performances.
- Recommandation automatique des techniciens.
- Intégration du pipeline ML complet.
- Conteneurisation du composant ML.
- Déploiement Kubernetes.
- Intégration avec l'interface utilisateur.
- Supervision des performances du système ML.

## 16. Précautions de déploiement

Les migrations ont été validées dans une base locale dédiée.

Elles ne sont pas encore appliquées à la base partagée.

Avant tout déploiement, il est nécessaire de :

- Valider les modifications avec l'équipe.
- Sauvegarder la base existante.
- Vérifier les permissions des rôles PostgreSQL.
- Définir la procédure d'application des migrations.
- Vérifier la compatibilité avec le backend déployé.
- Prévoir une procédure de restauration.
- Valider les tests CI/CD.

Le déploiement automatique du backend ne garantit pas
à lui seul l'application des migrations PostgreSQL.

## 17. Conclusion

Cette première phase fournit les fondations nécessaires
à l'intégration du Machine Learning dans CloudGuard.

Elle garantit, dans les scénarios testés, la création sécurisée,
traçable et non redondante des incidents automatiques.

La prochaine phase sera consacrée à la collecte des logs,
à la préparation des données et au développement des modèles ML.

## 18. Validation finale CI/CD et SonarCloud

### Consolidation des migrations ML

Les versions intermédiaires de la fonction
`public.create_ml_incident` ont été consolidées avant
leur déploiement sur la base partagée.

- Migration 12 : identité applicative ML et permissions.
- Migration 15 : supprimée car devenue redondante.
- Migration 16 : définition unique de la fonction finale.

Toutes les protections fonctionnelles et de sécurité
sont conservées.

### Résultats de la validation

| Indicateur | Avant correction | Après correction |
|---|---:|---:|
| Duplication du nouveau code | 26,3 % | 0,0 % |
| Couverture du nouveau code | 100 % | 100 % |
| Quality Gate | FAILED | PASSED |

Résultats complémentaires :

- Aucun nouveau problème détecté par SonarCloud.
- Aucun Security Hotspot.
- Cinq contrôles GitHub réussis.
- Aucun conflit avec la branche main.
- Deux étapes ignorées conformément au workflow des PR.
- Pipeline CI/CD numéro 37 réussi en 2 min 05 s.
- Pull Request numéro 15.
- Commit de refactorisation : 68632a6.

Les seuils du Quality Gate et les contrôles de sécurité
n'ont pas été désactivés ni assouplis.

La couverture de 100 % concerne uniquement le nouveau
code mesuré par SonarCloud, et non l'ensemble du backend.

### État du déploiement

La validation CI/CD est terminée.

L'application des migrations sur la base PostgreSQL
partagée et le déploiement restent à coordonner avec
l'équipe avant la fusion dans main.

Les modèles de Machine Learning restent à développer.
