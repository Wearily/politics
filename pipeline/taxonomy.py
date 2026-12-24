"""Load data/axes.yaml into the topic, axis and issue group tables."""

import json
from pathlib import Path

import psycopg
import yaml

AXES_FILE = Path(__file__).resolve().parent.parent / "data" / "axes.yaml"


def load_taxonomy(conn: psycopg.Connection) -> dict:
    data = yaml.safe_load(AXES_FILE.read_text())
    version = data["version"]
    n_axes = 0
    for t_pos, topic in enumerate(data["topics"]):
        conn.execute(
            "insert into topic (id, name, position) values (%s, %s, %s) "
            "on conflict (id) do update set name = excluded.name, position = excluded.position",
            (topic["id"], topic["name"], t_pos),
        )
        for a_pos, axis in enumerate(topic["axes"]):
            conn.execute(
                "insert into axis (id, topic_id, name, pole_a, pole_b, anchors, version, position, levels, tags) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set topic_id = excluded.topic_id, name = excluded.name, "
                "pole_a = excluded.pole_a, pole_b = excluded.pole_b, anchors = excluded.anchors, "
                "version = excluded.version, position = excluded.position, "
                "levels = excluded.levels, tags = excluded.tags",
                (axis["id"], topic["id"], axis["name"], axis["a"], axis["b"],
                 json.dumps(axis["anchors"]), version, a_pos,
                 axis.get("levels", ["federal", "state"]), axis.get("tags", [])),
            )
            n_axes += 1
    groups = data.get("groups", [])
    conn.execute("delete from issue_group")          # wholly described by the file
    for g_pos, group in enumerate(groups):
        conn.execute("insert into issue_group (id, name, position) values (%s, %s, %s)",
                     (group["id"], group["name"], g_pos))
        for position, axis_id in enumerate(group["axes"]):
            conn.execute("insert into issue_group_axis (group_id, axis_id, position) values (%s, %s, %s)",
                         (group["id"], axis_id, position))
    conn.commit()
    return {"topics": len(data["topics"]), "axes": n_axes, "groups": len(groups), "version": version}
