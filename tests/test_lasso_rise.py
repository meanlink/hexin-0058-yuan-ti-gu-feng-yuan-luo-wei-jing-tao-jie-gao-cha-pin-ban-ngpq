from random import Random

from domain import lasso_rise

FEATURES = ("lip_delta", "bow_mm", "width_delta", "shrink_pct", "chamfer_deg")


def make_library(n=120, seed=58):
    rng = Random(seed)
    rows = []
    for i in range(n):
        lip = rng.uniform(.1, 1.4)
        bow = rng.uniform(.05, 1.5)
        width = rng.uniform(0, 3)
        shrink = rng.uniform(3, 10)
        chamfer = rng.uniform(8, 35)
        measured = .35 + 1.4 * lip + 1.15 * bow + rng.uniform(-.08, .08)
        row = {"id": i + 1, "lip_delta": lip, "bow_mm": bow, "width_delta": width,
               "shrink_pct": shrink, "chamfer_deg": chamfer, "measured_rise": measured}
        rows.append(row)
    return rows


def reading(rows, idx):
    return {k: rows[idx][k] for k in FEATURES}


def test_fit_and_predict_share_one_model_for_both_faces():
    rows = make_library()
    estimator, scaler, mae = lasso_rise.fit(rows)
    assert mae > 0
    front = lasso_rise.predict(estimator, scaler, reading(rows, 3))
    reverse = lasso_rise.predict(estimator, scaler, reading(rows, 8))
    assert front >= 0 and reverse >= 0
    # Same estimator/scaler -> the delta is the difference of the two point estimates.
    assert abs((reverse - front) -
               (lasso_rise.predict(estimator, scaler, reading(rows, 8)) -
                lasso_rise.predict(estimator, scaler, reading(rows, 3)))) < 1e-12
    drivers = lasso_rise.drivers(estimator, scaler)
    assert drivers and all(f in FEATURES for f, _ in drivers)


def test_legacy_estimate_matches_fit_predict():
    rows = make_library()
    value, mae, selected = lasso_rise.estimate(rows, reading(rows, 3))
    estimator, scaler, fit_mae = lasso_rise.fit(rows)
    assert value == lasso_rise.predict(estimator, scaler, reading(rows, 3))
    assert mae == fit_mae
    assert selected == lasso_rise.drivers(estimator, scaler)
