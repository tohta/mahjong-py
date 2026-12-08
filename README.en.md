# Command-Line Mahjong

[日本語](README.md)

Four-player riichi mahjong for the terminal. You play against three CPU opponents.
It uses only the Python 3 standard library and lives in a single file, `mahjong.py`.

## Requirements

- Python 3.14 or later (3.15 is used for development)
- A terminal with 256-color support, at least 72 columns wide

## How to play

```
python3 mahjong.py --english            # East round only
python3 mahjong.py --english --hanchan  # East + South rounds
python3 mahjong.py                      # Japanese interface
```

If you have [uv](https://docs.astral.sh/uv/) installed, you can run it inside a managed virtual environment:

```
uv sync                       # create the virtual environment and install deps
uv run mahjong.py --english   # East round only
```

### Options

| Option | Description |
|---|---|
| `--english`, `--en` | English interface (the default is Japanese) |
| `--hanchan` | Play East and South rounds (the default is the East round only) |
| `--fast` | No delay between CPU moves |
| `--seed N` | Set the random seed (replays the same deals) |
| `--no-color` | Disable colors |
| `--big-pai` | Draw your hand as large picture tiles (needs a terminal at least 118 columns wide) |
| `--green-mat` | Green background, like a mahjong mat |
| `--demo` | Demo mode: four CPU players play endlessly (Ctrl+C to quit) |
| `--auto` | Let the CPU play all four seats once, with no delays (for testing) |

### Tile notation

| Notation | Tiles |
|---|---|
| `1m`–`9m` | Characters (manzu) |
| `1p`–`9p` | Dots (pinzu) |
| `1s`–`9s` | Bamboo (souzu) |
| `E` `S` `W` `N` | East, South, West and North winds |
| `Wh` `Gr` `Rd` | White, green and red dragons |

Honor tiles can also be typed as `1z`–`7z`.

### Controls

On your turn:

| Input | Action |
|---|---|
| `←` `→` to pick a tile, then Enter | Discard the picked tile (it is drawn raised by one row) |
| Enter alone | Discard the tile you just drew (it is picked at first) |
| A number (e.g. `3`) or a tile name (e.g. `5p`, `E`), then Enter | Discard that tile |
| `t` | Win by tsumo |
| `r` | Declare riichi |
| `k` | Declare a kan (closed or added) |
| `q` | Quit |

When another player discards:

| Input | Action |
|---|---|
| `r` | Ron |
| `p` | Pon |
| `c` | Chi |
| `k` | Kan (open) |
| Enter alone | Pass |

Only the actions that are currently available appear in the menu.
Arrow-key selection works in macOS and Linux terminals; elsewhere only typed input is available.
Dora tiles in your hand are marked with a `DORA` label above the tile.
On your turn the game shows your shanten number as a hint, and when you are tenpai it shows which
discard leaves which waits.

## Rules

- Each player starts with 25,000 points. A game is the East round, or East and South rounds.
  The game ends early if a player drops below zero.
- Riichi, pon, chi, and closed, added and open kans are supported.
- Open tanyao is allowed.
- Dora, ura dora and kan dora are used (kan dora are revealed immediately). There are no red fives.
- Fu are counted. Limit hands: mangan, haneman, baiman, sanbaiman, kazoe yakuman and yakuman
  (multiple yakuman stack).
- Furiten is enforced (own discards, same-turn, and after passing a win in riichi).
- An exhaustive draw pays noten penalties, and the dealer stays on if tenpai.
- If several players can ron the same discard, only the one closest in turn order wins.

### Supported yaku

- 1 han: Riichi, Ippatsu, Menzen Tsumo, Tanyao, Pinfu, Iipeikou, Yakuhai, Haitei, Houtei,
  Rinshan Kaihou, Chankan
- 2 han: Double Riichi, Chiitoitsu, Toitoi, Sanankou, Sankantsu, Sanshoku Doukou, Shousangen,
  Honroutou, Sanshoku Doujun, Ittsu, Chanta
- 3 han or more: Ryanpeikou, Junchan, Honitsu, Chinitsu
- Yakuman: Kokushi Musou, Suuankou, Daisangen, Tsuuiisou, Chinroutou, Ryuuiisou, Shousuushii,
  Daisuushii, Chuuren Poutou, Suukantsu, Tenhou, Chiihou

### Not supported

- Red fives
- Double and triple ron
- Abortive draws (nine terminals, four winds, and so on)
- Nagashi mangan
- The ban on swap-calling (kuikae)
- Ron on a closed kan with Kokushi Musou
- Extra West round, and the dealer ending the game by winning the last hand

## Demo mode

```
python3 mahjong.py --demo --english
```

Like a screensaver, four CPU players keep playing on their own. The spectator view shows every
player's hand, and the table is redrawn after each move. When a game ends a new one starts, and it
runs until you press Ctrl+C. To keep things exciting, the deal is occasionally stacked so that a
yakuman hand shows up. Add `--fast` to speed it up. A window at least 35 lines tall is recommended.

## About the CPU

The CPU chooses discards by shanten number and the number of useful tiles. It declares riichi
whenever it is tenpai and calls pon on value tiles. When an opponent is in riichi and its own hand
is far from ready, it discards tiles that are safe against that player. The CPU never declares a kan.

## Development

Dependencies are managed with [uv](https://docs.astral.sh/uv/). Formatting and linting are done
with [ruff](https://docs.astral.sh/ruff/), and [pre-commit](https://pre-commit.com/) runs them
automatically before each commit.

```
uv sync                       # install dev dependencies too
uv run pre-commit install     # register the pre-commit hook
uv run ruff format .          # format
uv run ruff check . --fix     # lint and autofix
```

## License

[MIT License](LICENSE) © 2026 tohta
