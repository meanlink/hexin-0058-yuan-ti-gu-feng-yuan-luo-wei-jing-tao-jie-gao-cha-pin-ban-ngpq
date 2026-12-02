CREATE TABLE joint_fill_receipts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    joint_id bigint NOT NULL UNIQUE REFERENCES trial_joints(id),
    survey_id bigint NOT NULL,
    inspector_id bigint NOT NULL REFERENCES users(id),
    fill_mm double precision NOT NULL CHECK(fill_mm>=0),
    gauge_gap double precision NOT NULL CHECK(gauge_gap>=0),
    material text NOT NULL CHECK(material IN ('clay-slip','paper-shim')),
    FOREIGN KEY(survey_id,joint_id) REFERENCES joint_surveys(id,joint_id)
);
