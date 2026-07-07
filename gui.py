"""Tkinter GUI for Atomic Chess, backed by python-chess's AtomicBoard
for rules and the local `engine` module for the AI opponent."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import chess
import chess.variant

from sf_engine import FairyStockfishEngine, STRENGTH_PRESETS

LIGHT = "#eef0d0"
DARK = "#7a9459"
SELECT = "#f6f676"
MOVE_DOT = "#3a3a3a"
LAST_MOVE = "#c9d97a"
CHECK_SQ = "#e06060"
EXPLOSION = "#ff3b3b"

SQUARE = 78
BOARD_PIXELS = SQUARE * 8
DRAG_THRESHOLD_PX = 6
HOVER_FILL = "#ffffff"

UNICODE_PIECES = {
    (chess.PAWN, chess.WHITE): "♙",
    (chess.KNIGHT, chess.WHITE): "♘",
    (chess.BISHOP, chess.WHITE): "♗",
    (chess.ROOK, chess.WHITE): "♖",
    (chess.QUEEN, chess.WHITE): "♕",
    (chess.KING, chess.WHITE): "♔",
    (chess.PAWN, chess.BLACK): "♟",
    (chess.KNIGHT, chess.BLACK): "♞",
    (chess.BISHOP, chess.BLACK): "♝",
    (chess.ROOK, chess.BLACK): "♜",
    (chess.QUEEN, chess.BLACK): "♛",
    (chess.KING, chess.BLACK): "♚",
}

DIFFICULTIES = STRENGTH_PRESETS


class PromotionDialog(tk.Toplevel):
    def __init__(self, parent, color):
        super().__init__(parent)
        self.title("Promote pawn")
        self.resizable(False, False)
        self.result = chess.QUEEN
        self.grab_set()
        tk.Label(self, text="Choose promotion piece:").pack(padx=10, pady=6)
        frame = tk.Frame(self)
        frame.pack(padx=10, pady=6)
        choices = [
            (chess.QUEEN, "Queen"), (chess.ROOK, "Rook"),
            (chess.BISHOP, "Bishop"), (chess.KNIGHT, "Knight"),
        ]
        for piece_type, name in choices:
            glyph = UNICODE_PIECES[(piece_type, color)]
            btn = tk.Button(frame, text=f"{glyph} {name}", font=("Segoe UI Symbol", 16),
                             width=10, command=lambda p=piece_type: self._choose(p))
            btn.pack(side=tk.LEFT, padx=4)
        self.protocol("WM_DELETE_WINDOW", lambda: self._choose(chess.QUEEN))

    def _choose(self, piece_type):
        self.result = piece_type
        self.destroy()


class AtomicChessGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Atomic Chess")
        self.root.resizable(False, False)

        self.board = chess.variant.AtomicBoard()
        self.engine = FairyStockfishEngine()
        self.selected_square = None
        self.legal_targets = []
        self.flipped = False
        self.last_move = None
        self.engine_thread = None
        self.move_queue: "queue.Queue" = queue.Queue()
        self.thinking = False
        self.game_mode = tk.StringVar(value="Human vs Engine (You: White)")
        self.difficulty = tk.StringVar(value="Medium")

        # Drag-and-drop state.
        self._press_square = None
        self._press_pos = (0, 0)
        self._draggable = False
        self._did_drag = False
        self._drag_targets = []
        self._drag_item = None
        self._hover_rect = None

        self._build_layout()
        self.redraw()
        self._poll_queue()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        self.engine.quit()
        self.root.destroy()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_layout(self):
        main = tk.Frame(self.root)
        main.pack(padx=10, pady=10)

        left = tk.Frame(main)
        left.grid(row=0, column=0, sticky="n")

        self.canvas = tk.Canvas(left, width=BOARD_PIXELS, height=BOARD_PIXELS,
                                 highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        self.status_var = tk.StringVar(value="White to move")
        tk.Label(left, textvariable=self.status_var, font=("Segoe UI", 12, "bold")) \
            .pack(pady=(8, 0), anchor="w")

        right = tk.Frame(main)
        right.grid(row=0, column=1, sticky="n", padx=(16, 0))

        tk.Label(right, text="Mode", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        mode_box = ttk.Combobox(right, textvariable=self.game_mode, state="readonly", width=28,
                                 values=[
                                     "Human vs Engine (You: White)",
                                     "Human vs Engine (You: Black)",
                                     "Human vs Human",
                                     "Engine vs Engine",
                                 ])
        mode_box.pack(anchor="w", pady=(0, 8))
        mode_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        tk.Label(right, text="Engine strength", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        diff_box = ttk.Combobox(right, textvariable=self.difficulty, state="readonly", width=28,
                                 values=list(DIFFICULTIES.keys()))
        diff_box.pack(anchor="w", pady=(0, 8))

        btns = tk.Frame(right)
        btns.pack(anchor="w", pady=(4, 8))
        tk.Button(btns, text="New Game", width=12, command=self.new_game).grid(row=0, column=0, padx=2, pady=2)
        tk.Button(btns, text="Undo", width=12, command=self.undo).grid(row=0, column=1, padx=2, pady=2)
        tk.Button(btns, text="Flip Board", width=12, command=self.flip_board).grid(row=1, column=0, padx=2, pady=2)
        tk.Button(btns, text="Force Move", width=12, command=self.force_engine_move).grid(row=1, column=1, padx=2, pady=2)

        tk.Label(right, text="Moves", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        list_frame = tk.Frame(right)
        list_frame.pack(anchor="w")
        self.move_list = tk.Listbox(list_frame, width=32, height=22, font=("Consolas", 10))
        scroll = tk.Scrollbar(list_frame, command=self.move_list.yview)
        self.move_list.config(yscrollcommand=scroll.set)
        self.move_list.pack(side=tk.LEFT, fill=tk.Y)
        scroll.pack(side=tk.LEFT, fill=tk.Y)

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------
    def _square_to_xy(self, square):
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        col = file if not self.flipped else 7 - file
        row = 7 - rank if not self.flipped else rank
        return col, row

    def _xy_to_square(self, col, row):
        file = col if not self.flipped else 7 - col
        rank = 7 - row if not self.flipped else row
        return chess.square(file, rank)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def redraw(self, exploded_squares=None, hide_square=None):
        self.canvas.delete("all")
        king_in_check_sq = None
        if self.board.is_check():
            king_in_check_sq = self.board.king(self.board.turn)

        for square in chess.SQUARES:
            col, row = self._square_to_xy(square)
            x0, y0 = col * SQUARE, row * SQUARE
            x1, y1 = x0 + SQUARE, y0 + SQUARE
            color = LIGHT if (chess.square_file(square) + chess.square_rank(square)) % 2 == 0 else DARK

            self.canvas.create_rectangle(x0, y0, x1, y1, fill=color, outline=color)

            if self.last_move and square in (self.last_move.from_square, self.last_move.to_square):
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=LAST_MOVE, outline=LAST_MOVE, stipple="gray50")
            if square == self.selected_square:
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=SELECT, outline=SELECT, stipple="gray50")
            if square == king_in_check_sq:
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=CHECK_SQ, outline=CHECK_SQ, stipple="gray50")
            if exploded_squares and square in exploded_squares:
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=EXPLOSION, outline=EXPLOSION, stipple="gray25")

            piece = self.board.piece_at(square)
            if piece is not None and square != hide_square:
                glyph = UNICODE_PIECES[(piece.piece_type, piece.color)]
                self.canvas.create_text(x0 + SQUARE / 2, y0 + SQUARE / 2, text=glyph,
                                         font=("Segoe UI Symbol", int(SQUARE * 0.62)),
                                         fill="black" if piece.color == chess.WHITE else "#202020")

            if square in self.legal_targets:
                cx, cy = x0 + SQUARE / 2, y0 + SQUARE / 2
                r = SQUARE * 0.14 if self.board.piece_at(square) is None else SQUARE * 0.46
                if self.board.piece_at(square) is None:
                    self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=MOVE_DOT, outline="")
                else:
                    self.canvas.create_oval(x0 + 4, y0 + 4, x1 - 4, y1 - 4, outline=MOVE_DOT, width=4)

        # File/rank labels
        for i in range(8):
            file_char = chr(ord('a') + (i if not self.flipped else 7 - i))
            rank_char = str(8 - i if not self.flipped else i + 1)
            self.canvas.create_text(i * SQUARE + 6, BOARD_PIXELS - 8, text=file_char,
                                     anchor="sw", font=("Segoe UI", 8), fill="#555555")
            self.canvas.create_text(BOARD_PIXELS - 8, i * SQUARE + 6, text=rank_char,
                                     anchor="ne", font=("Segoe UI", 8), fill="#555555")

        self._update_status()

    def _update_status(self):
        outcome = self.board.outcome(claim_draw=True)
        if outcome is not None:
            if outcome.winner is None:
                msg = f"Game over: draw ({outcome.termination.name})"
            else:
                winner = "White" if outcome.winner == chess.WHITE else "Black"
                msg = f"Game over: {winner} wins ({outcome.termination.name})"
        else:
            turn = "White" if self.board.turn == chess.WHITE else "Black"
            msg = f"{turn} to move"
            if self.board.is_check():
                msg += " - CHECK"
            if self.thinking:
                msg += "  (engine thinking...)"
        self.status_var.set(msg)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _human_turn(self) -> bool:
        mode = self.game_mode.get()
        if mode == "Human vs Human":
            return True
        if mode == "Engine vs Engine":
            return False
        if mode == "Human vs Engine (You: White)":
            return self.board.turn == chess.WHITE
        if mode == "Human vs Engine (You: Black)":
            return self.board.turn == chess.BLACK
        return True

    def _square_under(self, x, y):
        col, row = x // SQUARE, y // SQUARE
        if not (0 <= col < 8 and 0 <= row < 8):
            return None
        return self._xy_to_square(col, row)

    def _on_press(self, event):
        self._press_square = None
        self._draggable = False
        self._did_drag = False
        if self.thinking or self.board.is_game_over() or not self._human_turn():
            return

        square = self._square_under(event.x, event.y)
        if square is None:
            return
        self._press_square = square
        self._press_pos = (event.x, event.y)

        piece = self.board.piece_at(square)
        if piece is not None and piece.color == self.board.turn:
            self._draggable = True
            self._drag_targets = [m.to_square for m in self.board.legal_moves
                                   if m.from_square == square]

    def _on_motion(self, event):
        if not self._draggable:
            return
        if not self._did_drag:
            dx = event.x - self._press_pos[0]
            dy = event.y - self._press_pos[1]
            if dx * dx + dy * dy < DRAG_THRESHOLD_PX ** 2:
                return
            self._start_drag(event)
        else:
            self._update_drag(event)

    def _start_drag(self, event):
        self._did_drag = True
        self.selected_square = self._press_square
        self.legal_targets = self._drag_targets
        self.redraw(hide_square=self._press_square)

        piece = self.board.piece_at(self._press_square)
        glyph = UNICODE_PIECES[(piece.piece_type, piece.color)]
        self._hover_rect = self.canvas.create_rectangle(
            0, 0, SQUARE, SQUARE, fill=HOVER_FILL, outline="", stipple="gray25")
        self._drag_item = self.canvas.create_text(
            event.x, event.y, text=glyph, font=("Segoe UI Symbol", int(SQUARE * 0.68)),
            fill="black" if piece.color == chess.WHITE else "#202020")
        self._update_drag(event)

    def _update_drag(self, event):
        square = self._square_under(event.x, event.y)
        if square is not None:
            col, row = self._square_to_xy(square)
            x0, y0 = col * SQUARE, row * SQUARE
            self.canvas.coords(self._hover_rect, x0, y0, x0 + SQUARE, y0 + SQUARE)
            self.canvas.itemconfigure(self._hover_rect, state="normal")
        else:
            self.canvas.itemconfigure(self._hover_rect, state="hidden")
        self.canvas.coords(self._drag_item, event.x, event.y)
        self.canvas.tag_raise(self._drag_item)

    def _on_release(self, event):
        if self._press_square is None:
            return

        if self._did_drag:
            if self._hover_rect is not None:
                self.canvas.delete(self._hover_rect)
                self._hover_rect = None
            if self._drag_item is not None:
                self.canvas.delete(self._drag_item)
                self._drag_item = None

            dest = self._square_under(event.x, event.y)
            moved = False
            if dest is not None and dest != self._press_square:
                move = self._build_move(self._press_square, dest)
                if move is not None:
                    self.selected_square = None
                    self.legal_targets = []
                    self.make_move(move)
                    moved = True
            if not moved:
                # Snap back: keep the piece selected so a follow-up click
                # can still complete the move.
                self.selected_square = self._press_square
                self.legal_targets = self._drag_targets
                self.redraw()
        else:
            self._handle_click(self._press_square)

        self._press_square = None
        self._draggable = False
        self._did_drag = False

    def _handle_click(self, square):
        if self.selected_square is None:
            piece = self.board.piece_at(square)
            if piece is not None and piece.color == self.board.turn:
                self.selected_square = square
                self.legal_targets = [m.to_square for m in self.board.legal_moves
                                       if m.from_square == square]
                self.redraw()
            return

        if square == self.selected_square:
            self.selected_square = None
            self.legal_targets = []
            self.redraw()
            return

        move = self._build_move(self.selected_square, square)
        if move is None:
            piece = self.board.piece_at(square)
            if piece is not None and piece.color == self.board.turn:
                self.selected_square = square
                self.legal_targets = [m.to_square for m in self.board.legal_moves
                                       if m.from_square == square]
                self.redraw()
            else:
                self.selected_square = None
                self.legal_targets = []
                self.redraw()
            return

        self.selected_square = None
        self.legal_targets = []
        self.make_move(move)

    def _build_move(self, from_sq, to_sq):
        candidates = [m for m in self.board.legal_moves
                      if m.from_square == from_sq and m.to_square == to_sq]
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]
        # Multiple candidates only happens with promotion choices.
        piece = self.board.piece_at(from_sq)
        dialog = PromotionDialog(self.root, piece.color)
        self.root.wait_window(dialog)
        for m in candidates:
            if m.promotion == dialog.result:
                return m
        return candidates[0]

    # ------------------------------------------------------------------
    # Move application
    # ------------------------------------------------------------------
    def make_move(self, move: chess.Move):
        before = {sq: self.board.piece_at(sq) for sq in chess.SQUARES if self.board.piece_at(sq)}
        san = self.board.san(move)
        self.board.push(move)
        after = {sq: self.board.piece_at(sq) for sq in chess.SQUARES if self.board.piece_at(sq)}
        exploded = [sq for sq in before if sq not in after and sq != move.from_square]

        self.last_move = move
        self._append_san(san)
        self.redraw(exploded_squares=exploded if exploded else None)

        if exploded:
            self.root.after(260, lambda: self.redraw())

        if self.board.is_game_over():
            self._announce_game_over()
            return

        self.root.after(30, self._maybe_engine_move)

    def _append_san(self, san):
        # Called right after board.push(), so len(move_stack) is the ply
        # number of the move just made (1-indexed). Odd plies are White's.
        ply = len(self.board.move_stack)
        move_number = (ply + 1) // 2
        if ply % 2 == 1:
            self.move_list.insert(tk.END, f"{move_number}. {san}")
        else:
            last = self.move_list.get(tk.END)
            self.move_list.delete(tk.END)
            self.move_list.insert(tk.END, f"{last}   {san}")
        self.move_list.see(tk.END)

    def _announce_game_over(self):
        outcome = self.board.outcome(claim_draw=True)
        if outcome.winner is None:
            text = f"Draw by {outcome.termination.name.replace('_', ' ').lower()}."
        else:
            winner = "White" if outcome.winner == chess.WHITE else "Black"
            text = f"{winner} wins by {outcome.termination.name.replace('_', ' ').lower()}!"
        self._update_status()
        messagebox.showinfo("Game Over", text)

    # ------------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------------
    def _maybe_engine_move(self):
        if self.board.is_game_over() or self._human_turn():
            return
        self.force_engine_move()

    def force_engine_move(self):
        if self.thinking or self.board.is_game_over():
            return
        self.thinking = True
        self._update_status()
        params = DIFFICULTIES[self.difficulty.get()]
        board_copy = self.board.copy()

        def worker():
            self.engine.set_strength(params["skill_level"])
            result = self.engine.choose_move(board_copy, time_limit=params["time_limit"])
            self.move_queue.put(result)

        self.engine_thread = threading.Thread(target=worker, daemon=True)
        self.engine_thread.start()

    def _poll_queue(self):
        try:
            result = self.move_queue.get_nowait()
        except queue.Empty:
            result = None
        if result is not None:
            self.thinking = False
            move, score, nodes = result
            if move is not None and not self.board.is_game_over():
                self.make_move(move)
            self._update_status()
        self.root.after(80, self._poll_queue)

    # ------------------------------------------------------------------
    # Controls
    # ------------------------------------------------------------------
    def new_game(self):
        self.board = chess.variant.AtomicBoard()
        self.selected_square = None
        self.legal_targets = []
        self.last_move = None
        self.thinking = False
        self._press_square = None
        self._draggable = False
        self._did_drag = False
        if self._drag_item is not None:
            self.canvas.delete(self._drag_item)
            self._drag_item = None
        if self._hover_rect is not None:
            self.canvas.delete(self._hover_rect)
            self._hover_rect = None
        self.move_list.delete(0, tk.END)
        self.redraw()
        if self.game_mode.get() == "Human vs Engine (You: Black)" or self.game_mode.get() == "Engine vs Engine":
            self.root.after(30, self._maybe_engine_move)

    def undo(self):
        if self.thinking:
            return
        mode = self.game_mode.get()
        plies = 1
        if mode.startswith("Human vs Engine"):
            plies = 2 if len(self.board.move_stack) >= 2 else len(self.board.move_stack)
        for _ in range(plies):
            if self.board.move_stack:
                self.board.pop()
                if self.move_list.size() > 0:
                    last = self.move_list.get(tk.END)
                    if "   " in last:
                        self.move_list.delete(tk.END)
                        self.move_list.insert(tk.END, last.split("   ")[0])
                    else:
                        self.move_list.delete(tk.END)
        self.selected_square = None
        self.legal_targets = []
        self.last_move = self.board.peek() if self.board.move_stack else None
        self.redraw()

    def flip_board(self):
        self.flipped = not self.flipped
        self.redraw()


def run():
    root = tk.Tk()
    AtomicChessGUI(root)
    root.mainloop()


if __name__ == "__main__":
    run()
