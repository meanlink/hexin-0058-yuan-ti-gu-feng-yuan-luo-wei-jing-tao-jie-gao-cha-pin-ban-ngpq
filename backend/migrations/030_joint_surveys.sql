CREATE TABLE trial_joints (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    station_id bigint NOT NULL REFERENCES stair_stations(id),
    low_tile bigint NOT NULL REFERENCES clay_tiles(id),
    high_tile bigint NOT NULL REFERENCES clay_tiles(id),
    assembler_id bigint NOT NULL REFERENCES users(id),
    needs_flip boolean NOT NULL DEFAULT false,
    state text NOT NULL DEFAULT 'trial' CHECK(state IN ('trial','filled')),
    CHECK(low_tile<>high_tile),
    UNIQUE(station_id,low_tile,high_tile)
);
CREATE TABLE joint_surveys (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    joint_id bigint NOT NULL REFERENCES trial_joints(id),
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    face text NOT NULL CHECK(face IN ('front','reverse')),
    seam_offset double precision NOT NULL CHECK(seam_offset>=0),
    observed_rise double precision NOT NULL CHECK(observed_rise>=0),
    bow_mm double precision NOT NULL CHECK(bow_mm>=0),
    shrink_pct double precision NOT NULL CHECK(shrink_pct>=0),
    chamfer_deg double precision NOT NULL CHECK(chamfer_deg>=0),
    predicted_rise double precision CHECK(predicted_rise>=0),
    holdout_mae double precision CHECK(holdout_mae>=0),
    UNIQUE(id,joint_id)
);
CREATE TABLE rise_drivers (
    survey_id bigint NOT NULL REFERENCES joint_surveys(id),
    feature text NOT NULL,
    coefficient double precision NOT NULL,
    PRIMARY KEY(survey_id,feature)
);
