from domain.pairings import decide_status


def test_threshold_is_twice_holdout_error_inclusive():
    mae = 0.2
    predicted_delta = 0.5

    accepted, mismatch = decide_status(0.5, predicted_delta, mae)
    assert accepted == "accepted" and mismatch == 0.0

    # Exactly twice the hold-out error is still inside the allowance.
    status, mismatch = decide_status(predicted_delta + 2 * mae, predicted_delta, mae)
    assert status == "accepted" and mismatch == 2 * mae

    # Anything beyond twice the hold-out error blocks signing.
    status, mismatch = decide_status(predicted_delta + 2 * mae + 1e-9, predicted_delta, mae)
    assert status == "rejected" and mismatch > 2 * mae


def test_back_minus_front_orientation():
    mae = 0.1
    # observed delta = reverse rise - front rise; sign matters only through the abs gap.
    status_pos, _ = decide_status(0.9, 0.8, mae)
    status_neg, _ = decide_status(0.7, 0.8, mae)
    assert status_pos == status_neg == "accepted"
