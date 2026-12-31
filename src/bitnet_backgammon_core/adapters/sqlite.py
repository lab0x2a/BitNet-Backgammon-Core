import json
from .. import engine as e
from ..history import History


class SQLiteStore:
    supports_learning = True
    supports_training = True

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
        CREATE INDEX IF NOT EXISTS black_dice ON turns(dice,game,ply) WHERE side=-1;
        CREATE INDEX IF NOT EXISTS white_training_calls ON calls(game,ply)
          WHERE kind='self_play_white' AND valid=1;
        CREATE TABLE IF NOT EXISTS retrievals(
          game INTEGER, ply INTEGER, used INTEGER NOT NULL, PRIMARY KEY(game,ply));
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

        if "training_enabled" not in columns:
            db.execute(
                "ALTER TABLE games ADD COLUMN training_enabled INTEGER NOT NULL DEFAULT 0 CHECK(training_enabled IN (0,1))"
            )

    def withdraw_training(self):
        with self.db:
            self.db.execute(
                "UPDATE games SET training_enabled=0 WHERE training_enabled=1"
            )

    def training_games(self, model):
        return self.db.execute(
            """SELECT * FROM games WHERE model=? AND training_enabled=1
                                  AND winner IN (-1,1) ORDER BY id""",
            (model,),
        )

    def training_turns(self, game):
        return self.db.execute(
            """SELECT t.*, EXISTS(
            SELECT 1 FROM calls c WHERE c.game=t.game AND c.ply=t.ply
            AND c.kind='self_play_white' AND c.valid=1) AS self_play_white
            FROM turns t WHERE game=? ORDER BY ply""",
            (game,),
        )

    def latest(self, completed=False):
        clause = " WHERE winner IS NOT NULL" if completed else ""
        return self.db.execute(
            "SELECT * FROM games" + clause + " ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def create(
        self,
        model,
        enabled,
        starter,
        opening,
        length,
        match_id,
        *,
        match_mode="games",
        training_enabled=False,
    ):
        if type(training_enabled) is not bool:
            raise TypeError("training_enabled must be a boolean")
        with self.db:
            row = self.db.execute(
                """INSERT INTO games(model,enabled,starter,opening,length,match_id,match_mode,training_enabled)
                                  VALUES(?,?,?,?,?,?,?,?)""",
                (
                    model,
                    enabled,
                    starter,
                    opening,
                    length,
                    match_id,
                    match_mode,
                    training_enabled,
                ),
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

    def record(
        self,
        game,
        ply,
        side,
        board,
        dice,
        choice,
        move,
        next_roll,
        points,
        *,
        memory_used=None,
    ):
        with self.db:
            self.db.execute(
                """INSERT INTO turns(game,ply,side,board,dice,choice,move,next_roll)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (game, ply, side, board, dice, choice, move, next_roll),
            )
            if memory_used is not None:
                self.db.execute(
                    "INSERT INTO retrievals VALUES(?,?,?)", (game, ply, memory_used)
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

    def outcomes(self, model, dice):
        # Group repeated observations before comparing board distances.
        return self.db.execute(
            """SELECT board,move,sum(winner=-1) AS wins,sum(winner=1) AS losses,
                      sum(-winner*points) AS net
               FROM turns JOIN games ON games.id=game
               WHERE side=-1 AND dice IN (?,?) AND move!='[]'
                 AND model=? AND winner IS NOT NULL AND remembered
               GROUP BY board,move
               ORDER BY max(game) DESC,max(ply) DESC,board,move""",
            (json.dumps(dice), json.dumps(dice[::-1]), model),
        )

    def learning_results(self, model):
        return self.db.execute(
            """SELECT id,enabled,winner,points,remembered,
                      count(t.ply) AS positions,count(r.used) AS lookups,
                      coalesce(sum(r.used),0) AS hits
               FROM games LEFT JOIN turns t ON t.game=id AND t.side=-1 AND t.move!='[]'
               LEFT JOIN retrievals r ON r.game=t.game AND r.ply=t.ply
               WHERE model=? AND winner IS NOT NULL
               GROUP BY id ORDER BY id DESC""",
            (model,),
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
