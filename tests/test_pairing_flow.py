import pytest

from core.errors import DomainError

from harness import (FakeConn, add_front, fill_body, new_joint, run_pairing, survey_body,
                     surveys, pairings, filling, joints)

OPERATOR, ADMIN = 1, 2


def test_accepted_pairing_can_be_signed_and_carries_both_face_readings():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    front = add_front(conn, joint["id"], 2.1)

    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse", seam=0.75))
    pairing_id = reverse["pairing_id"]
    pending = pairings.active_for_joint(conn, joint["id"])
    assert pending["status"] == "pending"

    # A pending pairing blocks signing even if every original acceptance rule would pass.
    with pytest.raises(DomainError, match="still being checked"):
        filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)

    result = run_pairing(conn, pairing_id)
    assert result["status"] == "accepted"
    assert result["holdout_mae"] > 0
    assert abs(result["delta_mismatch"] -
               abs(result["observed_delta"] - result["predicted_delta"])) < 1e-12
    assert result["observed_delta"] == pytest.approx(1.82 - 2.1)
    assert len(result["drivers"]) >= 1

    # One fit produced both face estimates from the same coefficients/hold-out error.
    assert result["front_predicted_rise"] >= 0 and result["reverse_predicted_rise"] >= 0

    receipt = filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)
    assert receipt["pairing_id"] == pairing_id
    assert conn.tables["trial_joints"][0]["state"] == "filled"


def test_rejected_pairing_blocks_signing_until_remeasured_pair_passes():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse"))
    good = run_pairing(conn, reverse["pairing_id"])
    mae = good["holdout_mae"]

    # A fresh joint whose back-minus-front measured delta is far from the estimate.
    bad = FakeConn()
    bad_joint = new_joint(bad, needs_flip=True)
    add_front(bad, bad_joint["id"], 2.1)
    reverse2 = surveys.record(bad, bad_joint["id"], survey_body(1.82 + 5 * mae, face="reverse"))
    rejected = run_pairing(bad, reverse2["pairing_id"])
    assert rejected["status"] == "rejected"
    assert rejected["delta_mismatch"] > 2 * rejected["holdout_mae"]

    with pytest.raises(DomainError, match="exceeds twice the holdout"):
        filling.sign(bad, bad_joint["id"], fill_body(rejected["reverse_predicted_rise"]), ADMIN)

    # Retry with the original readings re-runs the same model without a new survey.
    before = len(bad.tables["joint_surveys"])
    retried = pairings.retry(bad, rejected["id"])
    assert len(bad.tables["joint_surveys"]) == before
    assert retried["status"] == "pending"
    again = run_pairing(bad, rejected["id"])
    assert again["status"] == "rejected"

    # Re-measuring only the failing face opens a new pairing; the old one is superseded.
    fixed = surveys.record(bad, bad_joint["id"], survey_body(1.82, face="reverse"))
    old = pairings.get(bad, rejected["id"])
    assert old["status"] == "superseded"
    passed = run_pairing(bad, fixed["pairing_id"])
    assert passed["status"] == "accepted"
    receipt = filling.sign(bad, bad_joint["id"], fill_body(1.82), ADMIN)
    assert receipt["pairing_id"] == fixed["pairing_id"]


def test_late_estimate_of_superseded_pairing_cannot_release_old_pair():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    first = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse"))
    first_id = first["pairing_id"]

    # A second reverse reading supersedes the first pairing before its job ran.
    second = surveys.record(conn, joint["id"], survey_body(1.9, face="reverse"))
    assert pairings.get(conn, first_id)["status"] == "superseded"
    assert pairings.active_for_joint(conn, joint["id"])["id"] == second["pairing_id"]

    # The stale job finally executes: it must not write any result or flip status.
    stale = run_pairing(conn, first_id)
    assert stale["status"] == "superseded"
    assert "note" in stale
    assert pairings.get(conn, first_id)["holdout_mae"] is None

    current = run_pairing(conn, second["pairing_id"])
    assert current["status"] in {"accepted", "rejected"}


def test_estimate_arriving_after_fill_cannot_release():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse"))
    pairing_id = reverse["pairing_id"]

    # The job is still queued when the joint reaches the filled state (out-of-band
    # race). When the estimate finally runs it must be neutralised, never released.
    conn.tables["trial_joints"][0]["state"] = "filled"
    with pytest.raises(DomainError, match="late estimate cannot release"):
        run_pairing(conn, pairing_id)
    assert pairings.get(conn, pairing_id)["status"] == "superseded"
    assert pairings.get(conn, pairing_id)["holdout_mae"] is None

    # Retrying an already-accepted pairing is itself refused.
    other = FakeConn()
    other_joint = new_joint(other, needs_flip=True)
    add_front(other, other_joint["id"], 2.1)
    rev = surveys.record(other, other_joint["id"], survey_body(1.82, face="reverse"))
    run_pairing(other, rev["pairing_id"])
    with pytest.raises(DomainError, match="accepted pairing does not need a retry"):
        pairings.retry(other, rev["pairing_id"])


def test_remeasuring_only_front_refreshes_the_pairing_with_latest_reverse():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse"))
    first = run_pairing(conn, reverse["pairing_id"])
    assert first["status"] in {"accepted", "rejected"}

    # Re-measure only the front; the existing reverse reading is reused unchanged.
    surveys_before = len(conn.tables["joint_surveys"])
    new_front = surveys.record(conn, joint["id"], survey_body(2.3, face="front", seam=1.6))
    assert new_front["pairing_id"] != first["id"]
    assert len(conn.tables["joint_surveys"]) == surveys_before + 1  # one new front, no new reverse
    refreshed = pairings.get(conn, new_front["pairing_id"])
    assert pairings.get(conn, first["id"])["status"] == "superseded"
    assert refreshed["front_survey_id"] == new_front["id"]
    assert refreshed["reverse_survey_id"] == reverse["id"]

    result = run_pairing(conn, new_front["pairing_id"])
    assert result["observed_delta"] == pytest.approx(1.82 - 2.3)
    if result["status"] == "accepted":
        receipt = filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)
        assert receipt["pairing_id"] == new_front["pairing_id"]


def test_failed_forecast_job_can_be_retried_with_original_readings():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse"))
    pairing_id = reverse["pairing_id"]
    job_id = pairings.get(conn, pairing_id)["job_id"]

    # Simulate the worker failing the estimate (e.g. archive temporarily short).
    conn.tables["jobs"] = [
        {**j, "status": "failed", "error": "Firing archive supplies fewer than 40 measured joints"}
        if j["id"] == job_id else j for j in conn.tables["jobs"]]

    # Signing is blocked and points at the retry path.
    with pytest.raises(DomainError, match="forecast failed; retry the original readings"):
        filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)

    # A still-queued pairing cannot be duplicated; only the failed one may re-run.
    queued = FakeConn()
    q_joint = new_joint(queued, needs_flip=True)
    add_front(queued, q_joint["id"], 2.1)
    q_rev = surveys.record(queued, q_joint["id"], survey_body(1.82, face="reverse"))
    with pytest.raises(DomainError, match="still queued"):
        pairings.retry(queued, q_rev["pairing_id"])

    # Retry enqueues a fresh job without registering any new survey.
    before = len(conn.tables["joint_surveys"])
    retried = pairings.retry(conn, pairing_id)
    assert len(conn.tables["joint_surveys"]) == before
    assert retried["status"] == "pending" and retried["job_id"] != job_id
    result = run_pairing(conn, pairing_id)
    assert result["status"] == "accepted"
    receipt = filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)
    assert receipt["pairing_id"] == pairing_id


def test_non_flip_joint_keeps_legacy_single_face_rules():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=False)
    out = surveys.record(conn, joint["id"], survey_body(2.0, face="front", seam=1.0))
    assert "pairing_id" not in out
    job = next(j for j in conn.tables["jobs"] if j["id"] == out["job_id"])
    detail = surveys.execute(conn, job["payload"]["survey_id"])
    assert detail["predicted_rise"] is not None and detail["holdout_mae"] > 0
    assert pairings.active_for_joint(conn, joint["id"]) is None

    receipt = filling.sign(conn, joint["id"], fill_body(2.0), ADMIN)
    assert receipt["pairing_id"] is None


def test_reverse_face_requires_a_front_that_needed_flip():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=False)
    with pytest.raises(DomainError, match="only for a front seam"):
        surveys.record(conn, joint["id"], survey_body(1.8, face="reverse"))


def test_original_acceptance_rules_still_enforced_on_flip_joint():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse", seam=0.75))
    run_pairing(conn, reverse["pairing_id"])

    # Filler must stay within 0.5 mm of the observed rise.
    with pytest.raises(DomainError, match="Filler must match"):
        filling.sign(conn, joint["id"], fill_body(1.82 + 0.9), ADMIN)
    # Gauge gap beyond the station allowance.
    with pytest.raises(DomainError, match="wider than the dry assembly"):
        filling.sign(conn, joint["id"], fill_body(1.82, gauge=1.5), ADMIN)


def test_joint_detail_reconciles_both_faces_and_receipt_pairing():
    conn = FakeConn()
    joint = new_joint(conn, needs_flip=True)
    front = add_front(conn, joint["id"], 2.1)
    reverse = surveys.record(conn, joint["id"], survey_body(1.82, face="reverse", seam=0.75))
    pairing = run_pairing(conn, reverse["pairing_id"])
    filling.sign(conn, joint["id"], fill_body(1.82), ADMIN)

    detail = joints.detail(conn, joint["id"])
    faces = {s["face"]: s for s in detail["surveys"]}
    assert set(faces) == {"front", "reverse"}
    assert faces["reverse"]["id"] == reverse["id"]
    assert detail["pairings"][0]["id"] == pairing["id"]
    assert detail["pairings"][0]["observed_delta"] == pytest.approx(1.82 - 2.1)
    assert detail["fill"]["pairing_id"] == pairing["id"]
    # The receipt carries the exact two-face readings and estimate the pairing used.
    assert detail["fill"]["front_survey_id"] == front["id"]
    assert detail["fill"]["reverse_survey_id"] == reverse["id"]
    assert detail["fill"]["holdout_mae"] == pairing["holdout_mae"]
    assert detail["fill"]["predicted_delta"] == pairing["predicted_delta"]
