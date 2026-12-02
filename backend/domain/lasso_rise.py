from sklearn.linear_model import Lasso
from sklearn.metrics import mean_absolute_error
from sklearn.preprocessing import StandardScaler

FEATURES = ("lip_delta", "bow_mm", "width_delta", "shrink_pct", "chamfer_deg")


def vector(row):
    return [row[name] for name in FEATURES]


def fit(rows):
    train = [r for r in rows if r["id"] % 5]
    test = [r for r in rows if not r["id"] % 5]
    scaler = StandardScaler().fit([vector(r) for r in train])
    estimator = Lasso(alpha=.16, max_iter=5000).fit(scaler.transform([vector(r) for r in train]),
                                                   [r["measured_rise"] for r in train])
    mae = float(mean_absolute_error([r["measured_rise"] for r in test],
                                    estimator.predict(scaler.transform([vector(r) for r in test]))))
    return estimator, scaler, mae


def predict(estimator, scaler, current):
    return max(0, float(estimator.predict(scaler.transform([vector(current)]))[0]))


def drivers(estimator, scaler):
    return [(feature, float(coef / spread)) for feature, coef, spread in
            zip(FEATURES, estimator.coef_, scaler.scale_, strict=True) if abs(coef) > 1e-6]


def estimate(rows, current):
    estimator, scaler, score = fit(rows)
    value = predict(estimator, scaler, current)
    selected = drivers(estimator, scaler)
    return value, score, selected
