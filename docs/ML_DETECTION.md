# CloudGuard — Pipeline de détection d'anomalies

## 1. Objectif

Détecter automatiquement les comportements anormaux dans les logs de l'infrastructure CloudGuard afin d'identifier les incidents potentiellement invisibles et de préparer leur prise en charge.

## 2. Sources de données

- Backend FastAPI
- Reverse proxy Nginx
- PostgreSQL
- Healthchecks Kubernetes

Les formats de logs ont été étudiés sur l'infrastructure CloudGuard. L'entraînement et les évaluations présentés dans ce document reposent exclusivement sur des données synthétiques.

## 3. Architecture du pipeline

Collecte des logs → Parsing → Normalisation → Agrégation temporelle → Feature Engineering → Isolation Forest → Politique de décision.

La collecte PostgreSQL utilise un rôle dédié avec des permissions limitées. Les fingerprints SHA-256 permettent d'éviter l'insertion répétée des mêmes logs.

## 4. Dataset initial

- 10 000 logs synthétiques.
- 8 500 logs normaux.
- 1 500 logs anormaux.
- Graine aléatoire : 42.
- Période : du 1er au 7 décembre 2026.
- 4 612 fenêtres temporelles.
- 14 variables explicatives.

Les scénarios comprennent le fonctionnement normal, les healthchecks, les erreurs HTTP, les latences élevées, la saturation PostgreSQL et l'indisponibilité de services.

## 5. Feature Engineering

Les logs sont agrégés par service, provenance synthétique ou réelle et fenêtres temporelles de cinq minutes.

Les variables utilisées sont :

- log_count
- error_count
- error_rate
- warning_rate
- critical_count
- http_4xx_rate
- http_5xx_rate
- latency_mean
- latency_max
- latency_p95
- latency_available_rate
- healthcheck_count
- healthcheck_failure_rate
- postgresql_error_rate

Les labels ne sont pas inclus dans les variables d'entrée du modèle.

## 6. Séparation des données

La séparation est chronologique afin de limiter les risques de fuite de données.

| Ensemble | Fenêtres | Normales | Anormales |
|---|---:|---:|---:|
| Train | 3213 | 3133 | 80 |
| Validation | 697 | 680 | 17 |
| Test | 702 | 684 | 18 |

Les épisodes anormaux communs à plusieurs ensembles sont exclus.

## 7. Modèle de détection

Isolation Forest version 1.0.0.

Configuration :

- 200 estimateurs.
- random_state = 42.
- max_samples = auto.
- contamination = auto.
- Entraînement sur les 3133 fenêtres normales du jeu d'entraînement.

Le score d'anomalie correspond à l'opposé du score retourné par score_samples. Un score élevé indique un comportement plus atypique.

## 8. Résultats initiaux

| Métrique | Validation | Test |
|---|---:|---:|
| Accuracy | 0.9828 | 0.9843 |
| Precision | 0.7273 | 0.7059 |
| Recall | 0.4706 | 0.6667 |
| F1-score | 0.5714 | 0.6857 |
| ROC-AUC | 0.9846 | 0.9859 |
| Average Precision | 0.6000 | 0.6171 |

Le seuil initial a été sélectionné sur le jeu de validation en maximisant le F1-score.

## 9. Optimisation du seuil

545 seuils ont été évalués exclusivement sur le jeu de validation.

Les stratégies comparées sont la maximisation du F1-score, du F2-score, la recherche d'un rappel supérieur ou égal à 90 %, la limitation du taux de faux positifs à 2 % et le seuil par défaut de Scikit-learn.

Aucune stratégie ne satisfait simultanément les deux objectifs de rappel et de taux de faux positifs.

## 10. Politique de décision V2

La politique V2 conserve le modèle Isolation Forest initial et introduit deux seuils :

- Seuil de suspicion : 0.5931171659759085.
- Seuil d'anomalie forte : 0.6755495742086055.

Trois décisions sont possibles :

- NORMAL : score inférieur au seuil de suspicion.
- SUSPECT : score supérieur ou égal au seuil de suspicion et inférieur au seuil d'anomalie forte.
- ANOMALY : score supérieur ou égal au seuil d'anomalie forte.

Une anomalie forte constitue un candidat à la création d'un ticket et non une confirmation automatique d'incident.

## 11. Évaluation indépendante

Un second dataset synthétique a été généré avec une graine différente (2027) et une période postérieure au dataset initial.

- 10 000 nouveaux logs.
- 4 653 fenêtres temporelles.
- 4 528 fenêtres normales.
- 125 fenêtres anormales.
- Aucun fingerprint commun avec le dataset initial.
- Aucun réentraînement du modèle.
- Aucune modification des seuils.

### Résultats

| Métrique | V1 | V2 surveillance |
|---|---:|---:|
| Accuracy | 0.9862 | 0.9617 |
| Precision | 0.8144 | 0.4083 |
| Recall | 0.6320 | 0.9440 |
| F1-score | 0.7117 | 0.5700 |
| ROC-AUC | 0.9887 | 0.9887 |
| Average Precision | 0.7125 | 0.7125 |
| False Positive Rate | 0.0040 | 0.0378 |

La surveillance V2 détecte 118 fenêtres anormales sur 125, contre 79 pour le seuil V1.

La politique à deux seuils améliore la sensibilité de la surveillance tout en distinguant les anomalies fortement suspectées.

## 12. Tests automatisés

100 tests unitaires ont été exécutés avec succès en 7,41 secondes sous Python 3.10.

| Module | Tests réussis |
|---|---:|
| Parser | 17 |
| Collecteur | 8 |
| Feature Engineering | 17 |
| Politique de décision | 15 |
| Séparation des données | 14 |
| Isolation Forest | 15 |
| Optimisation du seuil | 14 |

Un test supplémentaire d'intégration PostgreSQL a également été validé sur la base locale dédiée au développement ML.

## 13. Reproductibilité

Depuis la racine du dépôt, après installation des dépendances applicatives, ML et de test :

```bash
python -m scripts.generate_ml_data
python -m scripts.prepare_ml_data
python -m scripts.build_ml_features
python -m scripts.split_ml_data
python -m scripts.train_anomaly_detector
python -m scripts.plot_anomaly_results
python -m scripts.optimize_anomaly_threshold
python -m scripts.save_detection_policy
python -m scripts.generate_ml_holdout
python -m scripts.prepare_ml_holdout
python -m scripts.evaluate_detection_policy
python -m scripts.plot_holdout_results
```

Les datasets, modèles entraînés et graphiques sont générés localement et exclus du versionnement Git.

## 14. Limites

Les performances mesurées concernent exclusivement des données synthétiques.

Les deux datasets utilisent les mêmes familles de scénarios. L'évaluation indépendante ne démontre donc pas une généralisation à des pannes réelles inconnues.

Le générateur représente insuffisamment certains comportements normaux PostgreSQL et les échecs de healthchecks.

Les métriques sont calculées par fenêtre temporelle et non par incident métier.

Le taux de faux positifs du seuil de surveillance dépasse l'objectif expérimental de 2 %.

Les seuils devront être réévalués sur des données réelles représentatives avant toute activation en production.

## 15. Sécurité et déploiement

La création automatique des tickets reste désactivée.

Les modèles Joblib doivent provenir exclusivement d'une source de confiance.

Aucune donnée synthétique ne doit générer de ticket sur la base partagée sans autorisation explicite.

L'intégration du pipeline ML à Docker, Kubernetes et à la CI/CD reste à réaliser.

## 16. Prochaines étapes

- Classification automatique des priorités.
- Recommandation des techniciens.
- Corrélation des anomalies.
- Intégration de la création sécurisée des tickets.
- Validation de bout en bout.
- Industrialisation et surveillance du pipeline ML.