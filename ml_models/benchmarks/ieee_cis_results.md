**IEEE-CIS Fraud Detection (train_transaction.csv)**, 590,540 rows, test fraud rate 3.48%, chronological 70/15/15 (train+early-stop / calibration / test).

| Model | ROC-AUC | PR-AUC (x prevalence) | Precision | Recall | ECE raw → calibrated |
|---|---|---|---|---|---|
| Logistic regression (static) | 0.741 | 0.111 (3.2x) | 0.13 | 0.27 | 0.382 → 0.0046 |
| LightGBM (static) | 0.739 | 0.110 (3.2x) | 0.17 | 0.28 | 0.032 → 0.0036 |
| LightGBM + velocity features | 0.746 | 0.114 (3.3x) | 0.14 | 0.41 | 0.032 → 0.0039 |
| LightGBM + velocity + Vesta C*/D* features | 0.826 | 0.207 (5.9x) | 0.33 | 0.39 | 0.034 → 0.0111 |
