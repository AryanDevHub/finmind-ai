**IEEE-CIS Fraud Detection (train_transaction.csv)**, 590,540 rows, test fraud rate 3.48%, chronological 70/15/15 (train+early-stop / calibration / test).

| Model | best_iter | ROC-AUC | PR-AUC (x prev) | R@1%FPR | R@5%FPR | P / R / F1 | Alerts/1k | Brier raw→cal | ECE raw→cal |
|---|---|---|---|---|---|---|---|---|---|
| Logistic regression (static) | N/A | 0.7413 | 0.1111 (3.2x) | 0.069 | 0.245 | 0.13 / 0.27 / 0.18 | 72.3 | 0.1938→0.0322 | 0.382→0.0046 |
| LightGBM (static, fmo=True, spw) | 117 | 0.7510 | 0.1274 (3.7x) | 0.089 | 0.286 | 0.18 / 0.28 / 0.22 | 54.8 | 0.1666→0.0321 | 0.328→0.0044 |
| LightGBM + velocity (fmo=True, spw) | 112 | 0.7650 | 0.1341 (3.9x) | 0.090 | 0.309 | 0.18 / 0.32 / 0.23 | 62.7 | 0.1616→0.0319 | 0.318→0.0033 |
| LightGBM + velocity + Vesta C*/D* (fmo=True, ap, spw) | 287 | 0.8688 | 0.4618 (13.3x) | 0.397 | 0.562 | 0.47 / 0.44 / 0.45 | 33.1 | 0.0767→0.0239 | 0.159→0.0038 |
| LightGBM + velocity + Vesta C*/D* (fmo=True, logloss, unweighted) | 305 | 0.8754 | 0.4732 (13.6x) | 0.403 | 0.586 | 0.50 / 0.45 / 0.47 | 31.5 | 0.0237→0.0239 | 0.005→0.0045 |
