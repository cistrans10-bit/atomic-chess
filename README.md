# Atomic Chess

A full atomic chess implementation with a Tkinter GUI, powered by the real
**Fairy-Stockfish** engine for atomic-chess move search.

Regular Stockfish has no variant support at all — atomic, crazyhouse, and
other variants only exist in
[Fairy-Stockfish](https://github.com/fairy-stockfish/Fairy-Stockfish), a
UCI-compatible fork. This project bundles a prebuilt Fairy-Stockfish 14
Windows binary in `engine_bin/` and drives it over UCI via `python-chess`
(`sf_engine.py`). Board rules/legality (explosions, king-capture
restrictions, atomic win/checkmate conditions) are handled by
`python-chess`'s `AtomicBoard`; `python-chess` automatically tells the
engine which variant is active based on the board type, so no manual UCI
setup is required.

## Setup

```
pip install -r requirements.txt
python main.py
```

The Fairy-Stockfish binary is already included at
`engine_bin/fairy-stockfish-largeboard_x86-64-modern.exe`. If your CPU is
older and the binary fails to launch, re-download a compatible build
(`fairy-stockfish_x86-64.exe`, no `-modern`/`-bmi2`, for maximum
compatibility) from the
[Fairy-Stockfish releases page](https://github.com/fairy-stockfish/Fairy-Stockfish/releases)
and update `ENGINE_PATH` in `sf_engine.py`.

## Playing

- Click a piece to select it (legal destinations are highlighted), click a
  destination square to move. Promotion prompts for a piece choice.
- **Mode**: Human vs Engine (either color), Human vs Human, or Engine vs Engine.
- **Engine strength**: Beginner / Easy / Medium / Hard / Maximum — maps to
  Fairy-Stockfish's `Skill Level` UCI option plus search time per move.
- **New Game / Undo / Flip Board / Force Move** buttons in the side panel.
- Squares that lose a piece to an explosion flash red briefly after a capture.
