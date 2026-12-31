from .. import engine as e
from ..history import History


class SQLiteStore:
    def __init__(self, path=":memory:"):
        import sqlite3

        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        try:
            self._prepare(self.db)
        except Exception:
            self.close()
            raise

    def close(self):
        self.db.close()

    def _prepare(self, db):
        db.executescript("""
        CREATE TABLE IF NOT EXISTS games(
          id INTEGER PRIMARY KEY, model TEXT, enabled INTEGER, starter INTEGER,
          opening TEXT, winner INTEGER, remembered INTEGER DEFAULT 1,
          created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS turns(
          game INTEGER, ply INTEGER, side INTEGER, board TEXT, dice TEXT,
          choice INTEGER, move TEXT, next_roll TEXT, PRIMARY KEY(game,ply));
        CREATE TABLE IF NOT EXISTS calls(
          game INTEGER, ply INTEGER, kind TEXT, ms INTEGER, reply TEXT, valid INTEGER);
        """)
        h = History(self)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(games)")}
        if "match_id" not in columns:
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("ALTER TABLE games ADD COLUMN match_id INTEGER")
                db.execute(
                    "ALTER TABLE games ADD COLUMN length INTEGER NOT NULL DEFAULT 1"
                )
                db.execute(
                    "ALTER TABLE games ADD COLUMN points INTEGER NOT NULL DEFAULT 0"
                )
                db.execute("UPDATE games SET match_id=id")
                for game in db.execute(
                    "SELECT * FROM games WHERE winner IS NOT NULL"
                ).fetchall():
                    final = h.frames(game)[-1]
                    value = e.points(final["board"], game["winner"])
                    db.execute(
                        "UPDATE games SET points=? WHERE id=?", (value, game["id"])
                    )

        if "match_mode" not in columns:
            with db:
                db.execute(
                    "ALTER TABLE games ADD COLUMN match_mode TEXT NOT NULL "
                    "DEFAULT 'games' CHECK (match_mode IN ('games','points'))"
                )

    def latest(self, completed=False):
        clause = " WHERE winner IS NOT NULL" if completed else ""
        return self.db.execute(
            "SELECT * FROM games" + clause + " ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def create(
        self, model, enabled, starter, opening, length, match_id, *, match_mode="games"
    ):
        with self.db:
            row = self.db.execute(
                """INSERT INTO games(model,enabled,starter,opening,length,match_id,match_mode)
                                  VALUES(?,?,?,?,?,?,?)""",
                (model, enabled, starter, opening, length, match_id, match_mode),
            )
            if match_id is None:
                self.db.execute(
                    "UPDATE games SET match_id=id WHERE id=?", (row.lastrowid,)
                )
        return self.latest()

    def results(self, match_id=None):
        sql = "SELECT winner,points,enabled FROM games"
        if match_id is None:
            return self.db.execute(sql)
        return self.db.execute(sql + " WHERE match_id=?", (match_id,))

    def turns(self, game):
        return self.db.execute("SELECT * FROM turns WHERE game=? ORDER BY ply", (game,))

    def record(self, game, ply, side, board, dice, choice, move, next_roll, points):
        with self.db:
            self.db.execute(
                "INSERT INTO turns VALUES(?,?,?,?,?,?,?,?)",
                (game, ply, side, board, dice, choice, move, next_roll),
            )
            if points:
                self.db.execute(
                    "UPDATE games SET winner=?,points=? WHERE id=?",
                    (side, points, game),
                )

    def forget(self):
        with self.db:
            self.db.execute("UPDATE games SET remembered=0")

    def experience(self, model, limit):
        return self.db.execute(
            """SELECT board,dice,move,winner FROM turns JOIN games ON games.id=game
            WHERE side=-1 AND winner IS NOT NULL AND remembered AND model=?
            ORDER BY game DESC,ply DESC LIMIT ?""",
            (model, limit),
        )

    def log(self, game, ply, kind, ms, reply, valid):
        with self.db:
            self.db.execute(
                "INSERT INTO calls VALUES(?,?,?,?,?,?)",
                (game, ply, kind, ms, reply, valid),
            )

    def move_calls(self, game):
        return self.db.execute(
            "SELECT ms,valid FROM calls WHERE game=? AND kind='move'", (game,)
        )
