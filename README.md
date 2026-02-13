# Baseball Lineup Generator

A desktop app for coaches to generate fair batting orders and defensive position assignments across multiple innings. Built for youth/rec leagues where managing substitutions, bench time, and position preferences matters.

## Features

- **Roster management** with player names, jersey numbers, and position abilities
- **Can Play** categories (Pitcher, Catcher, Infield, Outfield) and **Preferred** specific positions per player
- **9 or 10 fielders** (standard or with Rover)
- **Fair rotation algorithm** that distributes bench time evenly
- **Bench rule** option: no player sits out more than one inning in a row
- **Manual pitcher/catcher** assignment per inning with auto-fill for the rest
- **Batting order** options: all players bat (continuous) or only fielders
- **Color-coded** results: purple (P), orange (C), green (IF), blue (OF), red (Bench)
- **Print/Export** to a styled HTML lineup card
- **Auto-save roster** between sessions

## Requirements

- Python 3.8+
- Tkinter (included with standard Python installations)

No external dependencies required.

## Usage

```bash
python3 lineup_generator.py
```

### Workflow

1. **Enter Roster** - Add players, set jersey numbers, check off positions they can play and prefer
2. **Game Settings** - Choose innings, batting rule, bench rule, and whether to manually assign P/C
3. **Assign P/C** *(optional)* - Pick pitcher and catcher for each inning
4. **View Lineup** - See the generated batting order and position grid; regenerate, print, or start over

### Roster Persistence

Player data is automatically saved to `roster_save.json` when you proceed past Step 1. On next launch, the roster auto-fills from the last session.

## Project Structure

```
claude_lineup/
  lineup_generator.py   # Main application (single file)
  roster_save.json      # Auto-generated roster save data (gitignored)
  README.md
  .gitignore
```
