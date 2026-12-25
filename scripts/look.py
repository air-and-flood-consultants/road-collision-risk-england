import argparse
import sqlite3
from pathlib import Path
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--raw", type=Path)
raw = ap.parse_args().raw
pd.set_option("display.width", 250, "display.max_columns", 60, "display.max_rows", 200)
c = sqlite3.connect(raw / "openroads.gpkg")
for name, sql in c.execute("select name, sql from sqlite_master where type='table' and name not like 'rtree%'"):
    print(name, "|", sql)
print(c.execute("select max(rowid) from road_link").fetchone())
print(pd.read_sql("select * from road_link limit 3", c).drop(columns=["geometry"], errors="ignore").T)
for k in ["road_classification", "road_function", "form_of_way", "road_structure", "primary_route", "trunk_road", "loop", "fictitious"]:
    try:
        print(pd.read_sql(f"select {k}, count(*) n, sum(length)/1000 km from road_link group by 1", c))
    except Exception as e:
        print(k, e)
