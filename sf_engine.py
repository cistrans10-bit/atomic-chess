"""Wrapper around the Fairy-Stockfish UCI engine for atomic chess.

Regular Stockfish has no concept of chess variants; atomic chess support
comes from Fairy-Stockfish (https://github.com/fairy-stockfish/Fairy-Stockfish),
a UCI-compatible fork that adds variant play. python-chess automatically
tells the engine which variant is in use via `board.uci_variant`, so no
manual `setoption UCI_Variant` call is needed as long a chess.variant
board (e.g. AtomicBoard) is passed to `play`/`analyse`.
"""
from __future__ import annotations

import os
import chess
import chess.engine

ENGINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine_bin")
ENGINE_PATH = os.path.join(ENGINE_DIR, "fairy-stockfish-largeboard_x86-64-modern.exe")

# Use most of the machine's cores so even short time budgets search deep.
THREADS = max(1, (os.cpu_count() or 4) - 1)

# (skill_level, time_limit_seconds) presets. Skill Level ranges -20..20;
# Fairy-Stockfish maps it internally to weaker/stronger play (with some
# intentional randomness/blunders at low levels), separate from search time.
# Time limits are kept short so moves come back near-instantly.
STRENGTH_PRESETS = {
    "Beginner": dict(skill_level=0, time_limit=0.05),
    "Easy": dict(skill_level=5, time_limit=0.1),
    "Medium": dict(skill_level=10, time_limit=0.2),
    "Hard": dict(skill_level=16, time_limit=0.4),
    "Maximum": dict(skill_level=20, time_limit=0.8),
}


class FairyStockfishEngine:
    def __init__(self, path: str = ENGINE_PATH):
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Fairy-Stockfish binary not found at {path}. "
                "Run the setup step to download it into engine_bin/."
            )
        self._engine = chess.engine.SimpleEngine.popen_uci(path)
        self._engine.configure({"Threads": THREADS, "Hash": 64})

    def set_strength(self, skill_level: int):
        self._engine.configure({
            "UCI_LimitStrength": False,
            "Skill Level": skill_level,
        })

    def choose_move(self, board: chess.Board, time_limit: float = 1.5):
        result = self._engine.play(board, chess.engine.Limit(time=time_limit))
        return result.move, result.info.get("score"), result.info.get("nodes", 0)

    def quit(self):
        try:
            self._engine.quit()
        except Exception:
            pass
