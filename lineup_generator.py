#!/usr/bin/env python3
"""Baseball Lineup Generator — Tkinter GUI app for generating fair batting orders
and defensive position assignments across multiple innings."""

import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass, field
import random
import json
import tempfile
import webbrowser
import os

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roster_save.json")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

POSITIONS_9 = ["P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"]
POSITIONS_10 = POSITIONS_9 + ["Rover"]

CAN_PLAY_CATEGORIES = ["Pitcher", "Catcher", "Infield", "Outfield"]
CAN_PLAY_MAP = {
    "Pitcher": ["P"],
    "Catcher": ["C"],
    "Infield": ["1B", "2B", "3B", "SS"],
    "Outfield": ["LF", "CF", "RF"],
}
CAN_PLAY_MAP_ROVER = {
    **CAN_PLAY_MAP,
    "Outfield": ["LF", "CF", "RF", "Rover"],
}

POSITION_COLORS = {
    "P": "#7B2D8E",       # purple
    "C": "#D2691E",       # orange
    "1B": "#2E7D32",      # green
    "2B": "#2E7D32",
    "3B": "#2E7D32",
    "SS": "#2E7D32",
    "LF": "#1565C0",      # blue
    "CF": "#1565C0",
    "RF": "#1565C0",
    "Rover": "#1565C0",
    "Bench": "#CC0000",   # red
}

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Player:
    name: str
    jersey: str
    can_play: set = field(default_factory=set)
    prefers: set = field(default_factory=set)

@dataclass
class GameSettings:
    innings: int = 6
    all_bat: bool = True          # True = everyone bats; False = only fielders bat
    bench_rule: bool = True       # No player benched 2+ innings in a row
    manual_pc: bool = False       # Manually assign pitcher/catcher each inning
    use_rover: bool = False       # 10 fielders (includes Rover)

# ---------------------------------------------------------------------------
# Lineup generation engine
# ---------------------------------------------------------------------------

class LineupEngine:
    def __init__(self, players, settings, pc_assignments=None):
        """
        players: list[Player]
        settings: GameSettings
        pc_assignments: dict[int, dict] e.g. {1: {"P": player_idx, "C": player_idx}, ...}
        """
        self.players = players
        self.settings = settings
        self.pc_assignments = pc_assignments or {}
        self.num_positions = 10 if settings.use_rover else 9
        self.positions = POSITIONS_10 if settings.use_rover else POSITIONS_9

    def generate(self):
        """Returns (batting_order, innings_assignments).
        batting_order: list of player indices (the fixed batting order)
        innings_assignments: dict[inning_num] -> dict[player_idx] -> position_str|"Bench"
        """
        n_players = len(self.players)
        n_innings = self.settings.innings
        n_pos = self.num_positions

        # Track bench counts per player for fairness
        bench_count = [0] * n_players
        # Track what each player was assigned last inning ("Bench" or a position)
        last_assignment = [""] * n_players

        innings_assignments = {}

        for inning in range(1, n_innings + 1):
            assignment = {}

            # --- Determine who MUST play (bench rule) ---
            must_play = set()
            if self.settings.bench_rule:
                for pi in range(n_players):
                    if last_assignment[pi] == "Bench":
                        must_play.add(pi)

            # --- Lock manual P/C ---
            locked = {}  # position -> player_idx
            locked_players = set()
            if self.settings.manual_pc and inning in self.pc_assignments:
                pc = self.pc_assignments[inning]
                if "P" in pc and pc["P"] is not None:
                    locked["P"] = pc["P"]
                    locked_players.add(pc["P"])
                if "C" in pc and pc["C"] is not None:
                    locked["C"] = pc["C"]
                    locked_players.add(pc["C"])

            # Apply locked assignments
            for pos, pi in locked.items():
                assignment[pi] = pos

            # --- Choose who fields this inning ---
            remaining_positions = [p for p in self.positions if p not in locked]
            available_players = [i for i in range(n_players) if i not in locked_players]

            # Players that must play get priority
            fielders = set(locked_players)
            must_play_remaining = must_play - locked_players

            # Add must-play players first
            for pi in must_play_remaining:
                if len(fielders) < n_pos:
                    fielders.add(pi)

            # Fill remaining field spots, preferring those with fewer bench innings
            candidates = [i for i in available_players if i not in fielders]
            candidates.sort(key=lambda i: (-bench_count[i], random.random()))
            for pi in candidates:
                if len(fielders) >= n_pos:
                    break
                fielders.add(pi)

            benched = [i for i in range(n_players) if i not in fielders]

            # --- Assign positions to fielders ---
            unassigned_fielders = [i for i in fielders if i not in locked_players]
            unassigned_positions = list(remaining_positions)

            # Try to give each player a preferred position first
            assigned_this_round = set()
            assigned_pos_this_round = set()

            # Pass 1: preferred positions
            random.shuffle(unassigned_fielders)
            # Sort so players with fewer preferred options go first (more constrained first)
            unassigned_fielders.sort(key=lambda i: len(self.players[i].prefers & set(unassigned_positions)))

            for pi in list(unassigned_fielders):
                prefs = self.players[pi].prefers & set(unassigned_positions) - assigned_pos_this_round
                if prefs:
                    pos = random.choice(list(prefs))
                    assignment[pi] = pos
                    assigned_this_round.add(pi)
                    assigned_pos_this_round.add(pos)

            # Pass 2: can-play positions for remaining
            still_unassigned = [i for i in unassigned_fielders if i not in assigned_this_round]
            still_open = [p for p in unassigned_positions if p not in assigned_pos_this_round]

            still_unassigned.sort(key=lambda i: len(self.players[i].can_play & set(still_open)))

            for pi in list(still_unassigned):
                options = [p for p in still_open if p in self.players[pi].can_play]
                if options:
                    pos = random.choice(options)
                    assignment[pi] = pos
                    still_open.remove(pos)
                else:
                    # Fallback: assign any open position
                    if still_open:
                        pos = still_open.pop(0)
                        assignment[pi] = pos

            # Anyone still without assignment gets an open spot
            for pi in unassigned_fielders:
                if pi not in assignment:
                    if still_open:
                        assignment[pi] = still_open.pop(0)
                    else:
                        assignment[pi] = "Bench"
                        benched.append(pi)

            # Bench assignments
            for pi in benched:
                if pi not in assignment:
                    assignment[pi] = "Bench"
                bench_count[pi] += 1

            # Update last assignment
            for pi in range(n_players):
                last_assignment[pi] = assignment.get(pi, "Bench")

            innings_assignments[inning] = assignment

        # --- Batting order ---
        batting_order = list(range(n_players))
        random.shuffle(batting_order)

        return batting_order, innings_assignments


# ---------------------------------------------------------------------------
# GUI Application
# ---------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Baseball Lineup Generator")
        self.geometry("1000x700")
        self.minsize(900, 600)

        self.players = []
        self.settings = GameSettings()
        self.pc_assignments = {}
        self.batting_order = []
        self.innings_data = {}

        # Container for frames
        self.container = ttk.Frame(self)
        self.container.pack(fill="both", expand=True)

        self.frames = {}
        self.current_frame = None
        self.show_frame("roster")

    def show_frame(self, name):
        if self.current_frame:
            self.current_frame.destroy()

        if name == "roster":
            frame = RosterFrame(self.container, self)
        elif name == "settings":
            frame = SettingsFrame(self.container, self)
        elif name == "pitcher_catcher":
            frame = PitcherCatcherFrame(self.container, self)
        elif name == "results":
            frame = ResultsFrame(self.container, self)
        else:
            return

        frame.pack(fill="both", expand=True)
        self.current_frame = frame


class RosterFrame(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app

        # Title
        title = ttk.Label(self, text="Step 1: Enter Roster", font=("Helvetica", 16, "bold"))
        title.pack(pady=(10, 5))

        # Fielder count toggle
        toggle_frame = ttk.Frame(self)
        toggle_frame.pack(pady=5)
        self.use_rover_var = tk.BooleanVar(value=self.app.settings.use_rover)
        ttk.Label(toggle_frame, text="Fielders:").pack(side="left", padx=5)
        ttk.Radiobutton(toggle_frame, text="9 (standard)", variable=self.use_rover_var,
                        value=False, command=self.rebuild_grid).pack(side="left", padx=5)
        ttk.Radiobutton(toggle_frame, text="10 (with Rover)", variable=self.use_rover_var,
                        value=True, command=self.rebuild_grid).pack(side="left", padx=5)

        # Scrollable area
        canvas_frame = ttk.Frame(self)
        canvas_frame.pack(fill="both", expand=True, padx=10)

        self.canvas = tk.Canvas(canvas_frame)
        v_scroll = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        v_scroll.pack(side="right", fill="y")
        h_scroll.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.grid_frame = ttk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")

        self.grid_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        # Player row data
        self.player_rows = []

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Add Player", command=self.add_player_row).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Remove Last", command=self.remove_last_row).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Next →", command=self.go_next).pack(side="left", padx=20)
        ttk.Button(btn_frame, text="Exit", command=self.app.destroy).pack(side="left", padx=5)

        self.build_grid(self._load_roster())

    def _load_roster(self):
        try:
            with open(SAVE_FILE, "r") as f:
                data = json.load(f)
            if data.get("use_rover") is not None:
                self.use_rover_var.set(data["use_rover"])
            return data.get("players")
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            return None

    def _save_roster(self):
        rows = self._get_saved()
        data = {
            "use_rover": self.use_rover_var.get(),
            "players": rows,
        }
        with open(SAVE_FILE, "w") as f:
            json.dump(data, f, indent=2)

    def get_positions(self):
        return POSITIONS_10 if self.use_rover_var.get() else POSITIONS_9

    def rebuild_grid(self):
        # Save current data
        saved = []
        for row in self.player_rows:
            saved.append({
                "name": row["name"].get(),
                "jersey": row["jersey"].get(),
                "can": {p: row["can"][p].get() for p in row["can"]},
                "pref": {p: row["pref"][p].get() for p in row["pref"]},
            })
        self.player_rows.clear()
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.build_grid(saved)

    def build_grid(self, saved_data=None):
        positions = self.get_positions()
        categories = CAN_PLAY_CATEGORIES

        # Header row
        col = 0
        ttk.Label(self.grid_frame, text="#", width=3, font=("Helvetica", 9, "bold")).grid(row=0, column=col, padx=1)
        col += 1
        ttk.Label(self.grid_frame, text="Name", width=14, font=("Helvetica", 9, "bold")).grid(row=0, column=col, padx=1)
        col += 1
        ttk.Label(self.grid_frame, text="Jersey", width=6, font=("Helvetica", 9, "bold")).grid(row=0, column=col, padx=1)
        col += 1

        # "Can Play" header group (4 categories)
        ttk.Label(self.grid_frame, text="— Can Play —", font=("Helvetica", 9, "bold")).grid(
            row=0, column=col, columnspan=len(categories), padx=1)
        for i, cat in enumerate(categories):
            ttk.Label(self.grid_frame, text=cat, width=7, font=("Helvetica", 8)).grid(row=1, column=col + i, padx=0)
        col += len(categories)

        # Separator column between Can Play and Prefers
        self.sep_col = col
        sep = ttk.Separator(self.grid_frame, orient="vertical")
        sep.grid(row=0, column=col, rowspan=200, sticky="ns", padx=6)
        col += 1

        # "Prefers" header group (specific positions)
        ttk.Label(self.grid_frame, text="— Prefers —", font=("Helvetica", 9, "bold")).grid(
            row=0, column=col, columnspan=len(positions), padx=1)
        for i, pos in enumerate(positions):
            ttk.Label(self.grid_frame, text=pos, width=5, font=("Helvetica", 8)).grid(row=1, column=col + i, padx=0)

        # Populate rows
        initial_count = len(saved_data) if saved_data else 12
        for i in range(initial_count):
            data = saved_data[i] if saved_data and i < len(saved_data) else None
            self.add_player_row(data)

    def add_player_row(self, data=None):
        positions = self.get_positions()
        categories = CAN_PLAY_CATEGORIES
        row_idx = len(self.player_rows) + 2  # +2 for two header rows
        col = 0

        # Row number
        ttk.Label(self.grid_frame, text=str(len(self.player_rows) + 1), width=3).grid(row=row_idx, column=col, padx=1)
        col += 1

        # Name
        name_var = tk.StringVar(value=data["name"] if data else "")
        name_entry = ttk.Entry(self.grid_frame, textvariable=name_var, width=14)
        name_entry.grid(row=row_idx, column=col, padx=1)
        col += 1

        # Jersey — bind Tab to jump to next row's Name
        jersey_var = tk.StringVar(value=data["jersey"] if data else "")
        jersey_entry = ttk.Entry(self.grid_frame, textvariable=jersey_var, width=6)
        jersey_entry.grid(row=row_idx, column=col, padx=1)
        # Store reference so previous row can target this name_entry
        if self.player_rows:
            prev_jersey = self.player_rows[-1].get("_jersey_widget")
            if prev_jersey:
                prev_jersey.bind("<Tab>", lambda e, target=name_entry: self._tab_to(target))
        col += 1

        # Can Play checkboxes (4 categories)
        can_vars = {}
        for cat in categories:
            var = tk.BooleanVar(value=data["can"].get(cat, False) if data else False)
            cb = ttk.Checkbutton(self.grid_frame, variable=var, takefocus=False)
            cb.grid(row=row_idx, column=col, padx=0)
            can_vars[cat] = var
            col += 1

        # Skip separator column
        col += 1

        # Prefers checkboxes (specific positions)
        pref_vars = {}
        for pos in positions:
            var = tk.BooleanVar(value=data["pref"].get(pos, False) if data else False)
            cb = ttk.Checkbutton(self.grid_frame, variable=var, takefocus=False)
            cb.grid(row=row_idx, column=col, padx=0)
            pref_vars[pos] = var
            col += 1

        self.player_rows.append({
            "name": name_var,
            "jersey": jersey_var,
            "can": can_vars,
            "pref": pref_vars,
            "_name_widget": name_entry,
            "_jersey_widget": jersey_entry,
        })

    def _tab_to(self, target_widget):
        target_widget.focus_set()
        return "break"

    def remove_last_row(self):
        if len(self.player_rows) > 1:
            self.player_rows.pop()
            self.rebuild_grid(self._get_saved())

    def _get_saved(self):
        saved = []
        for row in self.player_rows:
            saved.append({
                "name": row["name"].get(),
                "jersey": row["jersey"].get(),
                "can": {p: row["can"][p].get() for p in row["can"]},
                "pref": {p: row["pref"][p].get() for p in row["pref"]},
            })
        return saved

    def go_next(self):
        # Collect players
        players = []
        positions = self.get_positions()
        cat_map = CAN_PLAY_MAP_ROVER if self.use_rover_var.get() else CAN_PLAY_MAP
        for row in self.player_rows:
            name = row["name"].get().strip()
            if not name:
                continue
            jersey = row["jersey"].get().strip()
            # Expand categories into specific positions
            can_play = set()
            for cat in CAN_PLAY_CATEGORIES:
                if row["can"][cat].get():
                    can_play.update(cat_map[cat])
            prefers = {p for p in positions if row["pref"][p].get()}
            # Prefers must be subset of can_play
            prefers = prefers & can_play
            players.append(Player(name=name, jersey=jersey, can_play=can_play, prefers=prefers))

        if len(players) < (10 if self.use_rover_var.get() else 9):
            n_needed = 10 if self.use_rover_var.get() else 9
            messagebox.showwarning("Not Enough Players",
                                   f"You need at least {n_needed} players with names entered.")
            return

        self.app.players = players
        self.app.settings.use_rover = self.use_rover_var.get()
        self._save_roster()
        self.app.show_frame("settings")


class SettingsFrame(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app

        ttk.Label(self, text="Step 2: Game Settings", font=("Helvetica", 16, "bold")).pack(pady=(10, 15))

        form = ttk.Frame(self)
        form.pack(pady=10)

        # Innings
        ttk.Label(form, text="Number of innings:", font=("Helvetica", 12)).grid(row=0, column=0, sticky="w", pady=5, padx=10)
        self.innings_var = tk.IntVar(value=self.app.settings.innings)
        innings_spin = ttk.Spinbox(form, from_=1, to=9, textvariable=self.innings_var, width=5)
        innings_spin.grid(row=0, column=1, sticky="w", pady=5)

        # Batting rule
        ttk.Label(form, text="Batting rule:", font=("Helvetica", 12)).grid(row=1, column=0, sticky="w", pady=5, padx=10)
        self.bat_var = tk.StringVar(value="all")
        bat_frame = ttk.Frame(form)
        bat_frame.grid(row=1, column=1, sticky="w", pady=5)
        ttk.Radiobutton(bat_frame, text="All players bat (continuous order)",
                        variable=self.bat_var, value="all").pack(anchor="w")
        ttk.Radiobutton(bat_frame, text="Only fielders bat each inning",
                        variable=self.bat_var, value="fielders").pack(anchor="w")

        # Bench rule
        self.bench_var = tk.BooleanVar(value=self.app.settings.bench_rule)
        ttk.Checkbutton(form, text="No player sits on the bench more than 1 inning in a row",
                        variable=self.bench_var).grid(row=2, column=0, columnspan=2, sticky="w", pady=5, padx=10)

        # Manual P/C
        self.manual_pc_var = tk.BooleanVar(value=self.app.settings.manual_pc)
        ttk.Checkbutton(form, text="Manually assign Pitcher and Catcher each inning",
                        variable=self.manual_pc_var).grid(row=3, column=0, columnspan=2, sticky="w", pady=5, padx=10)

        # Navigation
        nav = ttk.Frame(self)
        nav.pack(pady=20)
        ttk.Button(nav, text="← Back", command=lambda: self.app.show_frame("roster")).pack(side="left", padx=10)
        ttk.Button(nav, text="Next →", command=self.go_next).pack(side="left", padx=10)
        ttk.Button(nav, text="Exit", command=self.app.destroy).pack(side="left", padx=10)

    def go_next(self):
        self.app.settings.innings = self.innings_var.get()
        self.app.settings.all_bat = (self.bat_var.get() == "all")
        self.app.settings.bench_rule = self.bench_var.get()
        self.app.settings.manual_pc = self.manual_pc_var.get()

        if self.app.settings.manual_pc:
            self.app.show_frame("pitcher_catcher")
        else:
            self.generate_and_show()

    def generate_and_show(self):
        engine = LineupEngine(self.app.players, self.app.settings, self.app.pc_assignments)
        self.app.batting_order, self.app.innings_data = engine.generate()
        self.app.show_frame("results")


class PitcherCatcherFrame(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app

        ttk.Label(self, text="Step 3: Assign Pitcher & Catcher", font=("Helvetica", 16, "bold")).pack(pady=(10, 15))

        desc = ttk.Label(self, text="Select the Pitcher and Catcher for each inning. Leave blank to auto-assign.",
                         font=("Helvetica", 10))
        desc.pack(pady=(0, 10))

        grid_frame = ttk.Frame(self)
        grid_frame.pack(pady=10)

        player_names = ["(Auto)"] + [f"#{p.jersey} {p.name}" for p in self.app.players]

        ttk.Label(grid_frame, text="Inning", font=("Helvetica", 10, "bold")).grid(row=0, column=0, padx=10, pady=3)
        ttk.Label(grid_frame, text="Pitcher", font=("Helvetica", 10, "bold")).grid(row=0, column=1, padx=10, pady=3)
        ttk.Label(grid_frame, text="Catcher", font=("Helvetica", 10, "bold")).grid(row=0, column=2, padx=10, pady=3)

        self.inning_rows = []
        for inning in range(1, self.app.settings.innings + 1):
            ttk.Label(grid_frame, text=str(inning), font=("Helvetica", 11)).grid(row=inning, column=0, padx=10, pady=3)
            p_var = tk.StringVar(value="(Auto)")
            p_combo = ttk.Combobox(grid_frame, textvariable=p_var, values=player_names, state="readonly", width=20)
            p_combo.grid(row=inning, column=1, padx=10, pady=3)

            c_var = tk.StringVar(value="(Auto)")
            c_combo = ttk.Combobox(grid_frame, textvariable=c_var, values=player_names, state="readonly", width=20)
            c_combo.grid(row=inning, column=2, padx=10, pady=3)

            self.inning_rows.append({"pitcher": p_var, "catcher": c_var})

        # Navigation
        nav = ttk.Frame(self)
        nav.pack(pady=20)
        ttk.Button(nav, text="← Back", command=lambda: self.app.show_frame("settings")).pack(side="left", padx=10)
        ttk.Button(nav, text="Generate Lineup →", command=self.go_next).pack(side="left", padx=10)
        ttk.Button(nav, text="Exit", command=self.app.destroy).pack(side="left", padx=10)

    def _name_to_index(self, val):
        if val == "(Auto)":
            return None
        for i, p in enumerate(self.app.players):
            label = f"#{p.jersey} {p.name}"
            if val == label:
                return i
        return None

    def go_next(self):
        pc = {}
        for inning_idx, row in enumerate(self.inning_rows):
            inning = inning_idx + 1
            p_idx = self._name_to_index(row["pitcher"].get())
            c_idx = self._name_to_index(row["catcher"].get())
            if p_idx is not None and c_idx is not None and p_idx == c_idx:
                messagebox.showwarning("Invalid Assignment",
                                       f"Inning {inning}: Same player can't be both Pitcher and Catcher.")
                return
            entry = {}
            if p_idx is not None:
                entry["P"] = p_idx
            if c_idx is not None:
                entry["C"] = c_idx
            if entry:
                pc[inning] = entry

        self.app.pc_assignments = pc
        engine = LineupEngine(self.app.players, self.app.settings, self.app.pc_assignments)
        self.app.batting_order, self.app.innings_data = engine.generate()
        self.app.show_frame("results")


class ResultsFrame(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app

        ttk.Label(self, text="Generated Lineup", font=("Helvetica", 16, "bold")).pack(pady=(10, 5))

        # Build table
        table_frame = ttk.Frame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)

        canvas = tk.Canvas(table_frame)
        v_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=canvas.yview)
        h_scroll = ttk.Scrollbar(table_frame, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        v_scroll.pack(side="right", fill="y")
        h_scroll.pack(side="bottom", fill="x")
        canvas.pack(side="left", fill="both", expand=True)

        inner = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        players = self.app.players
        order = self.app.batting_order
        data = self.app.innings_data
        n_innings = self.app.settings.innings

        # Headers
        ttk.Label(inner, text="Bat #", font=("Helvetica", 10, "bold"), width=6).grid(row=0, column=0, padx=2, pady=2)
        ttk.Label(inner, text="Player", font=("Helvetica", 10, "bold"), width=16).grid(row=0, column=1, padx=2, pady=2)
        ttk.Label(inner, text="Jersey", font=("Helvetica", 10, "bold"), width=6).grid(row=0, column=2, padx=2, pady=2)
        for inn in range(1, n_innings + 1):
            ttk.Label(inner, text=f"Inn {inn}", font=("Helvetica", 10, "bold"), width=7).grid(
                row=0, column=2 + inn, padx=2, pady=2)

        # Rows in batting order
        for bat_num, pi in enumerate(order, 1):
            p = players[pi]
            ttk.Label(inner, text=str(bat_num), width=6).grid(row=bat_num, column=0, padx=2, pady=1)
            ttk.Label(inner, text=p.name, width=16, anchor="w").grid(row=bat_num, column=1, padx=2, pady=1)
            ttk.Label(inner, text=p.jersey, width=6).grid(row=bat_num, column=2, padx=2, pady=1)

            for inn in range(1, n_innings + 1):
                pos = data[inn].get(pi, "Bench")
                fg = POSITION_COLORS.get(pos, "black")
                lbl = tk.Label(inner, text=pos, width=7, fg=fg, font=("Helvetica", 10, "bold"))
                lbl.grid(row=bat_num, column=2 + inn, padx=2, pady=1)

        # Buttons
        nav = ttk.Frame(self)
        nav.pack(pady=10)
        ttk.Button(nav, text="← Start Over", command=lambda: self.app.show_frame("roster")).pack(side="left", padx=10)
        ttk.Button(nav, text="Regenerate", command=self.regenerate).pack(side="left", padx=10)
        ttk.Button(nav, text="Print / Export", command=self.export_html).pack(side="left", padx=10)
        ttk.Button(nav, text="Exit", command=self.app.destroy).pack(side="left", padx=10)

    def regenerate(self):
        engine = LineupEngine(self.app.players, self.app.settings, self.app.pc_assignments)
        self.app.batting_order, self.app.innings_data = engine.generate()
        self.app.show_frame("results")

    def export_html(self):
        players = self.app.players
        order = self.app.batting_order
        data = self.app.innings_data
        n_innings = self.app.settings.innings

        html = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>Lineup Card</title>
<style>
  body { font-family: Arial, sans-serif; margin: 20px; }
  h1 { text-align: center; }
  table { border-collapse: collapse; margin: 0 auto; }
  th, td { border: 1px solid #333; padding: 6px 10px; text-align: center; }
  th { background: #2c3e50; color: white; }
  tr:nth-child(even) { background: #f2f2f2; }
  .pos-P { color: #7B2D8E; font-weight: bold; }
  .pos-C { color: #D2691E; font-weight: bold; }
  .pos-IF { color: #2E7D32; font-weight: bold; }
  .pos-OF { color: #1565C0; font-weight: bold; }
  .pos-Bench { color: #CC0000; font-weight: bold; }
  @media print { body { margin: 0; } }
</style>
</head><body>
<h1>Lineup Card</h1>
<table>
<tr><th>Bat #</th><th>Player</th><th>Jersey</th>"""

        for inn in range(1, n_innings + 1):
            html += f"<th>Inn {inn}</th>"
        html += "</tr>\n"

        for bat_num, pi in enumerate(order, 1):
            p = players[pi]
            html += f"<tr><td>{bat_num}</td><td>{p.name}</td><td>{p.jersey}</td>"
            for inn in range(1, n_innings + 1):
                pos = data[inn].get(pi, "Bench")
                if pos == "Bench":
                    cls = "pos-Bench"
                elif pos == "P":
                    cls = "pos-P"
                elif pos == "C":
                    cls = "pos-C"
                elif pos in ("1B", "2B", "3B", "SS"):
                    cls = "pos-IF"
                else:
                    cls = "pos-OF"
                html += f'<td class="{cls}">{pos}</td>'
            html += "</tr>\n"

        html += "</table></body></html>"

        tmp = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False)
        tmp.write(html)
        tmp.close()
        webbrowser.open("file://" + os.path.abspath(tmp.name))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = App()
    app.mainloop()
