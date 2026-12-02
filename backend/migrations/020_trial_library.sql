CREATE TABLE fired_trial_library (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ref text NOT NULL UNIQUE,
    lip_delta double precision NOT NULL,
    bow_mm double precision NOT NULL,
    width_delta double precision NOT NULL,
    shrink_pct double precision NOT NULL,
    chamfer_deg double precision NOT NULL,
    measured_rise double precision NOT NULL CHECK(measured_rise>=0)
);
