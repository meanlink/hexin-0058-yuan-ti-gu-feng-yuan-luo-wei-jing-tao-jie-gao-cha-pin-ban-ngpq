CREATE TABLE rise_pairings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    joint_id bigint NOT NULL REFERENCES trial_joints(id),
    front_survey_id bigint NOT NULL,
    reverse_survey_id bigint NOT NULL,
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    status text NOT NULL CHECK(status IN ('pending','accepted','rejected','superseded')),
    holdout_mae double precision CHECK(holdout_mae IS NULL OR holdout_mae>=0),
    front_predicted_rise double precision,
    reverse_predicted_rise double precision,
    observed_delta double precision,
    predicted_delta double precision,
    delta_mismatch double precision CHECK(delta_mismatch IS NULL OR delta_mismatch>=0),
    drivers jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    checked_at timestamptz,
    FOREIGN KEY(front_survey_id,joint_id) REFERENCES joint_surveys(id,joint_id),
    FOREIGN KEY(reverse_survey_id,joint_id) REFERENCES joint_surveys(id,joint_id),
    UNIQUE(joint_id, front_survey_id, reverse_survey_id)
);
CREATE INDEX rise_pairings_joint ON rise_pairings(joint_id, id);
ALTER TABLE joint_fill_receipts ADD COLUMN pairing_id bigint REFERENCES rise_pairings(id);
