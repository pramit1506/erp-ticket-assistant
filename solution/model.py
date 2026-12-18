import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

CACHE = Path("index/history.sqlite3")


def save(rows):
    CACHE.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(CACHE)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, payload TEXT)")
        db.execute("DELETE FROM tickets")
        db.executemany("INSERT INTO tickets VALUES (?, ?)",
                       [(r["ticket_id"], json.dumps(r, sort_keys=True)) for r in rows])


def read():
    with closing(sqlite3.connect(CACHE)) as db:
        return [json.loads(payload) for payload, in db.execute("SELECT payload FROM tickets ORDER BY id")]


class LocalModel:
    def __init__(self, documents):
        self.name = os.environ.get("TICKET_MODEL", "lsa")
        if self.name == "keyword":
            return
        if self.name != "lsa":
            raise ValueError("TICKET_MODEL must be lsa or keyword")
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.decomposition import TruncatedSVD
        from sklearn.preprocessing import Normalizer
        from sklearn.pipeline import make_pipeline
        from threadpoolctl import threadpool_limits
        self.pipeline = make_pipeline(
            TfidfVectorizer(stop_words="english", sublinear_tf=True),
            TruncatedSVD(n_components=min(48, len(documents)-1), random_state=42),
            Normalizer())
        with threadpool_limits(limits=1):
            self.vectors = self.pipeline.fit_transform(documents)

    def scores(self, text):
        if self.name == "keyword":
            return None
        query = self.pipeline.transform([text])[0]
        return (self.vectors @ query).clip(0, 1)
