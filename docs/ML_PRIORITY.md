
# CloudGuard - Priority classification

## Objective

Predict incident severity after anomaly detection:
LOW, MEDIUM, HIGH or CRITICAL.

## Dataset

Synthetic logs aggregated into five-minute windows.
The highest anomaly priority is retained per window.

- Training: 80 windows
- Validation: 17 windows
- Test: 18 windows
- Independent synthetic holdout: 125 windows
- Input features: 14
- Chronological separation: enabled

## Model selection

Four classifiers were compared on the validation dataset.

| Model | Accuracy | Macro F1 |
|---|---:|---:|
| DummyClassifier | 0.0588 | 0.0278 |
| LogisticRegression | 1.0000 | 1.0000 |
| RandomForest | 0.9412 | 0.8667 |
| GradientBoosting | 0.8824 | 0.8058 |

Logistic Regression was selected using validation metrics.

## Final evaluation

| Dataset | Accuracy | Macro F1 | Critical recall |
|---|---:|---:|---:|
| Validation | 1.0000 | 1.0000 | 1.0000 |
| Test | 0.9444 | 0.9511 | 0.7500 |
| Holdout | 1.0000 | 1.0000 | 1.0000 |

One critical window was underestimated as HIGH on the test set.

## Combined pipeline

Isolation Forest detects abnormal windows.
Logistic Regression predicts their priority.
The decision engine determines the proposed action.

- NORMAL: NO_ACTION
- SUSPECT: MANUAL_REVIEW
- ANOMALY with confidence below 0.80: MANUAL_REVIEW
- ANOMALY with confidence at least 0.80: TICKET_CANDIDATE

## End-to-end results

- Total windows: 4653
- Actual anomalies: 125
- Detected anomalies: 118
- Missed anomalies: 7
- False alerts: 171
- Correct anomaly priorities: 118
- End-to-end priority recall: 94.40%
- End-to-end critical recall: 92.59%
- Manual review: 200 windows
- Ticket candidates: 89
- False ticket candidates: 11
- Ticket candidate precision: 87.64%
- Actual tickets created: 0

## Validation

185 ML unit tests passed.
Combined predictions remained identical after
centralizing the decision engine.

## Reproduction

Run from the repository root:

    python -m scripts.prepare_priority_data
    python -m scripts.train_priority_classifier
    python -m scripts.evaluate_priority_classifier
    python -m scripts.analyze_priority_confidence
    python -m scripts.evaluate_combined_pipeline
    python -m scripts.plot_priority_results

The anomaly detection datasets and model artifacts
must already be available.

## Limitations

All model evaluations use synthetic data.
The independent holdout uses the same scenario families.
Classification probabilities are not calibrated.
The 0.80 confidence threshold is provisional.
Two critical windows were missed end-to-end.
Automatic ticket creation remains disabled.
Production validation has not been performed.

