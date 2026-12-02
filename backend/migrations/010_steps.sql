CREATE TABLE stair_stations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label text NOT NULL UNIQUE,
    seam_limit double precision NOT NULL CHECK(seam_limit>0),
    fill_limit double precision NOT NULL CHECK(fill_limit>0)
);
CREATE TABLE clay_tiles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    mold text NOT NULL,
    lip_mm double precision NOT NULL CHECK(lip_mm>0),
    width_mm double precision NOT NULL CHECK(width_mm>0),
    firing_class text NOT NULL
);
