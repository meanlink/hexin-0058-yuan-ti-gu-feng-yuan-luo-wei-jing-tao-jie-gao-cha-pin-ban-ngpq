from random import Random


def seed(conn):
    first = conn.execute("INSERT INTO stair_stations(label,seam_limit,fill_limit) VALUES ('YARD-03',1.2,3) "
                         "ON CONFLICT DO NOTHING RETURNING id").fetchone()
    if not first:
        return
    rng = Random(58)
    history = []
    for n in range(120):
        lip, bow, width = rng.uniform(.1,1.4), rng.uniform(.05,1.5), rng.uniform(0,3)
        rise = .35 + 1.4*lip + 1.15*bow + rng.uniform(-.08,.08)
        history.append((f"ARCH-JOINT-{n:03}",lip,bow,width,rng.uniform(3,10),rng.uniform(8,35),rise))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO clay_tiles(code,mold,lip_mm,width_mm,firing_class) VALUES (%s,%s,%s,%s,%s)",
                           [("CLAY-A","MOLD-15",1.1,18,"S2"),("CLAY-B","MOLD-15",1.8,18.2,"S2"),
                            ("CLAY-C","MOLD-18",1.7,18.1,"S2")])
        cursor.executemany("INSERT INTO fired_trial_library(ref,lip_delta,bow_mm,width_delta,shrink_pct,chamfer_deg,"
                           "measured_rise) VALUES (%s,%s,%s,%s,%s,%s,%s)", history)
