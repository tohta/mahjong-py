#!/usr/bin/env python3
"""コマンドラインで遊べる四人打ちリーチ麻雀 (あなた vs CPU 3人)
Four-player riichi mahjong for the terminal (you vs. 3 CPU players).

    python3 mahjong.py            東風戦 / East round only
    python3 mahjong.py --hanchan  半荘戦 / East + South rounds
    python3 mahjong.py --english  English interface

牌の表記: 1m-9m=萬子  1p-9p=筒子  1s-9s=索子  東南西北白發中=字牌
"""

import argparse
import os
import random
import re
import sys
import time
import unicodedata

try:  # 矢印キーでの牌選択に使う (使えない環境では番号入力のみ)
    import select
    import termios
    import tty
except ImportError:
    termios = None
from functools import cache, lru_cache

WINDS = ["東", "南", "西", "北"]
HONORS = ["東", "南", "西", "北", "白", "發", "中"]
YAOCHU = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)
GREEN = (19, 20, 21, 23, 25, 32)
HONORS_EN = ["E ", "S ", "W ", "N ", "Wh", "Gr", "Rd"]
HONOR_NAMES_EN = ["East", "South", "West", "North", "White Dragon", "Green Dragon", "Red Dragon"]
USE_COLOR = True
LANG = "ja"


def L(ja, en):
    """表示言語に応じた文字列を返す"""
    return en if LANG == "en" else ja


def wind_name(t):
    return L(HONORS[t - 27], HONOR_NAMES_EN[t - 27])


YAKU_EN = {
    "立直": "Riichi",
    "ダブル立直": "Double Riichi",
    "一発": "Ippatsu",
    "門前清自摸和": "Menzen Tsumo",
    "海底摸月": "Haitei Raoyue",
    "河底撈魚": "Houtei Raoyui",
    "嶺上開花": "Rinshan Kaihou",
    "槍槓": "Chankan",
    "断幺九": "Tanyao",
    "平和": "Pinfu",
    "一盃口": "Iipeikou",
    "二盃口": "Ryanpeikou",
    "役牌": "Yakuhai",
    "場風": "Round Wind",
    "自風": "Seat Wind",
    "混全帯幺九": "Chanta",
    "純全帯幺九": "Junchan",
    "一気通貫": "Ittsu",
    "三色同順": "Sanshoku Doujun",
    "三色同刻": "Sanshoku Doukou",
    "対々和": "Toitoi",
    "三暗刻": "Sanankou",
    "三槓子": "Sankantsu",
    "小三元": "Shousangen",
    "混老頭": "Honroutou",
    "七対子": "Chiitoitsu",
    "混一色": "Honitsu",
    "清一色": "Chinitsu",
    "ドラ": "Dora",
    "裏ドラ": "Ura Dora",
    "天和": "Tenhou",
    "地和": "Chiihou",
    "字一色": "Tsuuiisou",
    "清老頭": "Chinroutou",
    "緑一色": "Ryuuiisou",
    "国士無双": "Kokushi Musou",
    "九蓮宝燈": "Chuuren Poutou",
    "四暗刻": "Suuankou",
    "大三元": "Daisangen",
    "大四喜": "Daisuushii",
    "小四喜": "Shousuushii",
    "四槓子": "Suukantsu",
    "役満": "Yakuman",
    "ダブル役満": "Double Yakuman",
    "トリプル役満": "Triple Yakuman",
    "数え役満": "Kazoe Yakuman",
    "三倍満": "Sanbaiman",
    "倍満": "Baiman",
    "跳満": "Haneman",
    "満貫": "Mangan",
}


def yaku_name(name):
    """役名 (内部は日本語) を表示言語に直す"""
    if LANG != "en" or not name:
        return name
    head, _, honor = name.partition(" ")
    en = YAKU_EN.get(head, head)
    return f"{en} ({HONOR_NAMES_EN[HONORS.index(honor)]})" if honor else en


# ───────────────────────── 牌 ─────────────────────────


def tname(t):
    if t < 27:
        return f"{t % 9 + 1}{'mps'[t // 9]}"
    return L(HONORS, HONORS_EN)[t - 27]


def tstr(t, mark=False):
    """表示用の牌 (どの牌も端末上で2桁幅)。色つきなら白地の牌として描く"""
    s = tname(t)
    if not USE_COLOR:
        return f"{s}*" if mark else s
    # 256色: 萬子=桃色地に赤、筒子=水色地に青、索子=黄緑地に緑、字牌=象牙色地
    # (リーチ宣言牌は橙色地)
    return tile_paint(t, s, mark)


def tile_paint(t, s, mark=False):
    """文字列 s を牌 t の色で塗る"""
    if not USE_COLOR:
        return s
    if t < 27:
        fg, bg = ((124, 224), (19, 153), (22, 193))[t // 9]
    else:
        fg, bg = {32: 22, 33: 124}.get(t, 16), 230
    return f"\033[1;38;5;{fg};48;5;{215 if mark else bg}m{s}{reset()}"


# --big-pai 用の牌の絵柄 (6桁×3行)。筒子は丸、索子は竹を数だけ並べる。
# どの牌でも中央に揃うよう、絵柄には全角文字 (2桁幅) を使う
_GRID = [
    ("   ", " # ", "   "),
    (" # ", "   ", " # "),
    (" # ", "   ", "# #"),
    ("# #", "   ", "# #"),
    ("# #", " # ", "# #"),
    ("###", "   ", "###"),
    (" # ", "###", "###"),
    ("###", "# #", "###"),
    ("###", "###", "###"),
]
_BIRD = ("  __  ", " (o > ", "  ^^  ")  # 一索の鳥


def tile_face(t):
    """大きい牌の絵柄3行 (各行6桁幅)"""
    n = t % 9
    if t < 9:
        return (f"  {L('一二三四五六七八九', '１２３４５６７８９')[n]}  ", "      ", "  萬  ")
    if t < 27:
        if t == 18:
            return _BIRD
        mark = "〇" if t < 18 else "｜"
        return tuple(r.replace("#", mark).replace(" ", "  ") for r in _GRID[n])
    corner = L(
        "      ", ("E     ", "S     ", "W     ", "N     ", "Wh    ", "Gr    ", "Rd    ")[t - 27]
    )
    return (corner, f"  {HONORS[t - 27]}  ", "      ")


def tiles_str(tiles):
    return " ".join(tstr(t) for t in tiles)


# ───────────────────────── 画面描画 ─────────────────────────

W = 70  # 枠の内側の幅 (--big-pai では 116)
BIG = False  # --big-pai: 手牌を大きい絵柄の牌で描く
GREEN_MAT = False  # --green-mat: 麻雀マット風の緑の背景
BASE = "\033[48;5;22;38;5;230m"  # 緑マットの地の色 (濃い緑に象牙色の文字)
# 緑の上で見づらい色の置き換え
GREEN_MAP = {
    "1;32": "1;38;5;155",
    "1;31": "1;38;5;217",
    "1;35": "1;38;5;219",
    "1;36": "1;38;5;159",
    "2": "38;5;151",
    "33": "38;5;220",
    "1;33": "1;38;5;226",
}
_print = print


def print(*args, end="\n", **kw):  # noqa: A001 (組み込みの print を包む)
    """緑マットのときは行末まで地の色で塗る"""
    s = " ".join(str(a) for a in args)
    if GREEN_MAT:
        s = BASE + s.replace("\n", "\033[K\n") + "\033[K"
    _print(s, end=end, **kw)


def reset():
    """色指定の終わり (緑マットでは地の色に戻す)"""
    return "\033[0m" + BASE if GREEN_MAT else "\033[0m"


FRAME = "33"  # 枠の色
_ANSI = re.compile(r"\033\[[0-9;]*m")


def col(code, s):
    if not USE_COLOR:
        return s
    if GREEN_MAT:
        code = GREEN_MAP.get(code, code)
    return f"\033[{code}m{s}{reset()}"


def wlen(s):
    """端末上の表示幅"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in _ANSI.sub("", s))


def pad(s, width, align="<"):
    n = max(0, width - wlen(s))
    if align == ">":
        return " " * n + s
    if align == "^":
        return " " * (n // 2) + s + " " * (n - n // 2)
    return s + " " * n


def lr(left, right, width=None):
    """左右に振り分けた1行"""
    if width is None:
        width = W - 2
    return left + " " * max(1, width - wlen(left) - wlen(right)) + right


def draw_box(rows, title=None, double=True):
    """枠つきで表示。rows の '-' は罫線、'=' は二重罫線"""
    tl, tr, bl, br, h, v = "╔╗╚╝═║" if double else "┌┐└┘─│"

    def f(x):
        return col(FRAME, x)

    if title:
        t = f" {title} "
        print(f(tl + h * 2) + col("1", t) + f(h * (W - 2 - wlen(t)) + tr))
    else:
        print(f(tl + h * W + tr))
    for r in rows:
        if r == "-":
            print(f(("╟" if double else "├") + "─" * W + ("╢" if double else "┤")))
        elif r == "=":
            print(f(("╠" if double else "╞") + "═" * W + ("╣" if double else "╡")))
        else:
            print(f(v) + " " + pad(r, W - 2) + " " + f(v))
    print(f(bl + h * W + br))


def big_tiles(tiles, gap_before_last=False, numbers=True, dora=(), sel=None):
    """牌を箱形に並べた行のリスト。dora に含まれる牌は枠を赤くし、上に「ドラ」と付ける。
    sel を渡すと、その番号の牌を選択中として1段持ち上げて描く"""
    tw = 6 if BIG else 2  # 牌の内側の幅
    blank = " " * (tw + 2)
    has_dora = any(t in dora for t in tiles)
    cols, num = [], ""
    for i, t in enumerate(tiles):
        g = "  " if gap_before_last and i == len(tiles) - 1 else ""
        chosen = i == sel
        c = "1;36" if chosen else "1;31" if t in dora else "0"
        lines = []
        if has_dora:
            lines.append(
                pad(col("1;97;41", L("ドラ", "DORA")), tw + 2, "^") if t in dora else blank
            )
        lines.append(col(c, "┌" + "─" * tw + "┐"))
        face = [tile_paint(t, r) for r in tile_face(t)] if BIG else [tstr(t)]
        lines += [col(c, "│") + f + col(c, "│") for f in face]
        lines.append(col(c, "└" + "─" * tw + "┘"))
        if sel is not None:
            lines = lines + [blank] if chosen else [blank] + lines
        cols.append((g, lines))
        num += g + col("1;30;43" if chosen else "1;33", f"{i + 1:^{tw + 2}}")
    rows = ["".join(g + ln[k] for g, ln in cols) for k in range(len(cols[0][1]))]
    return rows + ([num] if numbers else [])


def is_yaochu(t):
    return t >= 27 or t % 9 in (0, 8)


def dora_of(ind):
    if ind < 27:
        return ind // 9 * 9 + (ind % 9 + 1) % 9
    if ind < 31:
        return 27 + (ind - 27 + 1) % 4
    return 31 + (ind - 31 + 1) % 3


def parse_tile_code(s):
    s = s.strip().lower().replace("発", "發")
    if s in HONORS:
        return 27 + HONORS.index(s)
    en = {"e": 27, "s": 28, "w": 29, "n": 30, "wh": 31, "gr": 32, "rd": 33}
    if s in en:
        return en[s]
    if len(s) == 2 and s[0].isdigit() and s[1] in "mpsz":
        n = int(s[0])
        if s[1] == "z":
            return 26 + n if 1 <= n <= 7 else None
        return "mps".index(s[1]) * 9 + n - 1 if 1 <= n <= 9 else None
    return None


# ───────────────────────── 向聴数 ─────────────────────────


@cache
def _suit_opts(c):
    """数牌1色から取れる (面子数, 塔子数) の極大な組み合わせ"""
    i = next((k for k in range(9) if c[k]), None)
    if i is None:
        return ((0, 0),)
    res = set()
    lst = list(c)

    def sub(dec, dm, dt):
        for k in dec:
            lst[k] -= 1
        for m, t in _suit_opts(tuple(lst)):
            res.add((m + dm, t + dt))
        for k in dec:
            lst[k] += 1

    sub([i], 0, 0)
    if c[i] >= 2:
        sub([i, i], 0, 1)
    if c[i] >= 3:
        sub([i, i, i], 1, 0)
    if i <= 7 and c[i + 1]:
        sub([i, i + 1], 0, 1)
    if i <= 6 and c[i + 2]:
        sub([i, i + 2], 0, 1)
    if i <= 6 and c[i + 1] and c[i + 2]:
        sub([i, i + 1, i + 2], 1, 0)
    return tuple(x for x in res if not any(y != x and y[0] >= x[0] and y[1] >= x[1] for y in res))


def _shanten_regular(c, fixed):
    best = 8
    for p in [None] + [i for i in range(34) if c[i] >= 2]:
        lst = list(c)
        if p is not None:
            lst[p] -= 2
        hm = fixed + sum(1 for x in lst[27:] if x >= 3)
        ht = sum(1 for x in lst[27:] if x == 2)
        pair = 0 if p is None else 1
        for a in _suit_opts(tuple(lst[0:9])):
            for b in _suit_opts(tuple(lst[9:18])):
                for d in _suit_opts(tuple(lst[18:27])):
                    m = min(4, hm + a[0] + b[0] + d[0])
                    t = min(ht + a[1] + b[1] + d[1], 4 - m)
                    s = 8 - 2 * m - t - pair
                    if s < best:
                        best = s
    return best


@lru_cache(maxsize=1 << 18)
def _shanten(c, n_melds):
    s = _shanten_regular(c, n_melds)
    if n_melds == 0:
        pairs = sum(1 for x in c if x >= 2)
        kinds = sum(1 for x in c if x)
        s = min(s, 6 - pairs + max(0, 7 - kinds))
        yk = sum(1 for t in YAOCHU if c[t])
        yp = 1 if any(c[t] >= 2 for t in YAOCHU) else 0
        s = min(s, 13 - yk - yp)
    return s


def shanten(counts, n_melds=0):
    """向聴数 (-1=和了形, 0=聴牌)"""
    return _shanten(tuple(counts), n_melds)


def waits(counts, n_melds=0):
    """13枚(相当)の手牌の待ち牌"""
    res = []
    c = list(counts)
    for t in range(34):
        if c[t] < 4:
            c[t] += 1
            if shanten(c, n_melds) == -1:
                res.append(t)
            c[t] -= 1
    return res


# ───────────────────────── 和了判定・点数計算 ─────────────────────────


class Meld:
    """副露 kind: chi / pon / minkan / kakan / ankan  (chi の tile は最小の牌)"""

    def __init__(self, kind, tile):
        self.kind = kind
        self.tile = tile

    def tiles(self):
        if self.kind == "chi":
            return [self.tile, self.tile + 1, self.tile + 2]
        return [self.tile] * (3 if self.kind == "pon" else 4)

    def __str__(self):
        if self.kind == "ankan":
            back = col("44", "  ") if USE_COLOR else "##"
            return f"[{back}{tstr(self.tile)}{tstr(self.tile)}{back}]"
        return "[" + "".join(tstr(t) for t in self.tiles()) + "]"


def _sets(c, i):
    while i < 34 and c[i] == 0:
        i += 1
    if i == 34:
        return [[]]
    out = []
    if c[i] >= 3:
        c[i] -= 3
        out += [[("pon", i)] + r for r in _sets(c, i)]
        c[i] += 3
    if i < 27 and i % 9 <= 6 and c[i + 1] and c[i + 2]:
        for k in (i, i + 1, i + 2):
            c[k] -= 1
        out += [[("chi", i)] + r for r in _sets(c, i)]
        for k in (i, i + 1, i + 2):
            c[k] += 1
    return out


def decompose(counts):
    """門前部分を (雀頭, 面子リスト) に分解した全パターン"""
    res = set()
    c = list(counts)
    for p in range(34):
        if c[p] >= 2:
            c[p] -= 2
            for s in _sets(c, 0):
                res.add((p, tuple(sorted(s))))
            c[p] += 2
    return list(res)


def base_points(han, fu, yakuman=0):
    if yakuman:
        return 8000 * yakuman
    if han >= 13:
        return 8000
    if han >= 11:
        return 6000
    if han >= 8:
        return 4000
    if han >= 6:
        return 3000
    if han >= 5:
        return 2000
    return min(2000, fu * 2 ** (han + 2))


def limit_name(res):
    if res["yakuman"]:
        return ["", "役満", "ダブル役満", "トリプル役満"][min(res["yakuman"], 3)]
    han, base = res["han"], res["base"]
    if han >= 13:
        return "数え役満"
    if han >= 11:
        return "三倍満"
    if han >= 8:
        return "倍満"
    if han >= 6:
        return "跳満"
    if base >= 2000:
        return "満貫"
    return ""


def evaluate(counts, melds, win_tile, ctx):
    """和了役と点数を求める。counts は和了牌を含む門前部分。役なし/和了形でなければ None"""
    tsumo = ctx["tsumo"]
    seat, rnd = ctx["seat"], ctx["round"]
    allc = list(counts)
    for m in melds:
        for t in m.tiles():
            allc[t] += 1
    kinds = [t for t in range(34) if allc[t]]
    menzen = all(m.kind == "ankan" for m in melds)
    suits = {t // 9 for t in kinds if t < 27}
    has_honor = any(t >= 27 for t in kinds)
    dora_n = sum(allc[d] for d in ctx.get("dora", []))
    ura_n = sum(allc[d] for d in ctx.get("ura", []))

    common = []
    if ctx.get("riichi") == 2:
        common.append(("ダブル立直", 2))
    elif ctx.get("riichi"):
        common.append(("立直", 1))
    if ctx.get("ippatsu"):
        common.append(("一発", 1))
    if menzen and tsumo:
        common.append(("門前清自摸和", 1))
    if ctx.get("haitei"):
        common.append(("海底摸月" if tsumo else "河底撈魚", 1))
    if ctx.get("rinshan"):
        common.append(("嶺上開花", 1))
    if ctx.get("chankan"):
        common.append(("槍槓", 1))
    if not any(is_yaochu(t) for t in kinds):
        common.append(("断幺九", 1))
    if len(suits) == 1:
        if has_honor:
            common.append(("混一色", 3 if menzen else 2))
        else:
            common.append(("清一色", 6 if menzen else 5))

    ym_common = []
    if ctx.get("first") and tsumo:
        ym_common.append("天和" if ctx.get("dealer") else "地和")
    if not suits:
        ym_common.append("字一色")
    if all(t < 27 and t % 9 in (0, 8) for t in kinds):
        ym_common.append("清老頭")
    if all(t in GREEN for t in kinds):
        ym_common.append("緑一色")

    results = []

    def add(yaku, fu, ym):
        if ym:
            results.append(
                {
                    "yakuman": len(ym),
                    "yaku": [(n, 13) for n in ym],
                    "han": 13 * len(ym),
                    "fu": 0,
                    "base": 8000 * len(ym),
                }
            )
            return
        if not yaku:
            return
        yaku = list(yaku)
        if dora_n:
            yaku.append(("ドラ", dora_n))
        if ura_n:
            yaku.append(("裏ドラ", ura_n))
        han = sum(h for _, h in yaku)
        results.append(
            {"yakuman": 0, "yaku": yaku, "han": han, "fu": fu, "base": base_points(han, fu)}
        )

    if not melds:
        # 国士無双
        if all(counts[t] for t in YAOCHU) and sum(counts) == 14 and len(kinds) == 13:
            add([], 0, ym_common + ["国士無双"])
        # 九蓮宝燈
        if len(suits) == 1 and not has_honor:
            s = next(iter(suits)) * 9
            if counts[s] >= 3 and counts[s + 8] >= 3 and all(counts[s + k] for k in range(1, 8)):
                ym_common.append("九蓮宝燈")
        # 七対子
        if sum(1 for x in counts if x == 2) == 7:
            yaku = common + [("七対子", 2)]
            if all(is_yaochu(t) for t in kinds):
                yaku.append(("混老頭", 2))
            add(yaku, 25, ym_common)

    for pair, sets in decompose(counts):
        wopts = set()
        if pair == win_tile:
            wopts.add(("tanki", -1))
        for idx, (k, t) in enumerate(sets):
            if k == "pon" and t == win_tile:
                wopts.add(("shanpon", idx))
            elif k == "chi" and t <= win_tile <= t + 2:
                pos = win_tile - t
                if pos == 1:
                    wopts.add(("kanchan", idx))
                elif (pos == 0 and t % 9 == 6) or (pos == 2 and t % 9 == 0):
                    wopts.add(("penchan", idx))
                else:
                    wopts.add(("ryanmen", idx))
        for wait, widx in wopts:
            groups = []  # (kind, tile, 暗刻か)
            for idx, (k, t) in enumerate(sets):
                groups.append((k, t, not (wait == "shanpon" and idx == widx and not tsumo)))
            for m in melds:
                if m.kind == "chi":
                    groups.append(("chi", m.tile, False))
                elif m.kind == "pon":
                    groups.append(("pon", m.tile, False))
                else:
                    groups.append(("kan", m.tile, m.kind == "ankan"))
            chis = [t for k, t, _ in groups if k == "chi"]
            pons = [t for k, t, _ in groups if k != "chi"]
            anko = sum(1 for k, _, c in groups if k != "chi" and c)
            kans = sum(1 for k, _, _ in groups if k == "kan")

            ym = list(ym_common)
            if anko == 4:
                ym.append("四暗刻")
            if all(d in pons for d in (31, 32, 33)):
                ym.append("大三元")
            wp = sum(1 for t in pons if 27 <= t <= 30)
            if wp == 4:
                ym.append("大四喜")
            elif wp == 3 and 27 <= pair <= 30:
                ym.append("小四喜")
            if kans == 4:
                ym.append("四槓子")
            if ym:
                add([], 0, ym)
                continue

            yaku = list(common)
            yakuhai_pair = pair >= 31 or pair in (seat, rnd)
            pinfu = menzen and len(chis) == 4 and not yakuhai_pair and wait == "ryanmen"
            if pinfu:
                yaku.append(("平和", 1))
            if menzen:
                pk = sum(chis.count(t) // 2 for t in set(chis))
                if pk == 2:
                    yaku.append(("二盃口", 3))
                elif pk == 1:
                    yaku.append(("一盃口", 1))
            for t in pons:
                if t >= 31:
                    yaku.append((f"役牌 {HONORS[t - 27]}", 1))
                if t == rnd:
                    yaku.append((f"場風 {HONORS[t - 27]}", 1))
                if t == seat:
                    yaku.append((f"自風 {HONORS[t - 27]}", 1))
            if is_yaochu(pair) and all(
                (t % 9 in (0, 6)) if k == "chi" else is_yaochu(t) for k, t, _ in groups
            ):
                if chis:
                    if has_honor:
                        yaku.append(("混全帯幺九", 2 if menzen else 1))
                    else:
                        yaku.append(("純全帯幺九", 3 if menzen else 2))
                elif has_honor:
                    yaku.append(("混老頭", 2))
            if any(all(s * 9 + x in chis for x in (0, 3, 6)) for s in range(3)):
                yaku.append(("一気通貫", 2 if menzen else 1))
            if any(all(s * 9 + n in chis for s in range(3)) for n in range(7)):
                yaku.append(("三色同順", 2 if menzen else 1))
            if any(all(s * 9 + n in pons for s in range(3)) for n in range(9)):
                yaku.append(("三色同刻", 2))
            if not chis:
                yaku.append(("対々和", 2))
            if anko == 3:
                yaku.append(("三暗刻", 2))
            if kans == 3:
                yaku.append(("三槓子", 2))
            if sum(1 for t in pons if t >= 31) == 2 and pair >= 31:
                yaku.append(("小三元", 2))

            if pinfu:
                fu = 20 if tsumo else 30
            else:
                fu = 20
                for k, t, c in groups:
                    if k == "chi":
                        continue
                    f = 2 if k == "pon" else 8
                    if c:
                        f *= 2
                    if is_yaochu(t):
                        f *= 2
                    fu += f
                fu += 2 * ((pair >= 31) + (pair == seat) + (pair == rnd))
                if wait in ("kanchan", "penchan", "tanki"):
                    fu += 2
                if tsumo:
                    fu += 2
                elif menzen:
                    fu += 10
                if fu == 20:
                    fu = 30
                fu = -(-fu // 10) * 10
            add(yaku, fu, [])

    if not results:
        return None
    return max(results, key=lambda r: (r["base"], r["han"], r["fu"]))


# ───────────────────────── プレイヤー ─────────────────────────


class Player:
    def __init__(self, idx, name, human):
        self.idx = idx
        self.name = name
        self.human = human
        self.score = 25000
        self.new_round()

    def new_round(self):
        self.hand = []
        self.melds = []
        self.river = []  # [(牌, リーチ宣言牌か)]
        self.discarded = set()  # フリテン判定用 (鳴かれた牌も含む)
        self.n_discards = 0
        self.riichi = 0  # 0=なし 1=立直 2=ダブル立直
        self.ippatsu = False
        self.temp_furiten = False
        self.riichi_furiten = False
        self.drawn = None

    def counts(self):
        c = [0] * 34
        for t in self.hand:
            c[t] += 1
        return c

    @property
    def menzen(self):
        return all(m.kind == "ankan" for m in self.melds)


class Quit(Exception):
    pass


def fmt_prompt(prompt):
    """[t] のようなキー案内に色を付ける"""
    return re.sub(r"(?<!\033)\[([^\[\]\033]+)\]", lambda m: col("1;33", f"[{m.group(1)}]"), prompt)


def read_key(fd):
    """キーを1つ読む (端末は cbreak モードにしておくこと)"""
    b = os.read(fd, 1)
    if not b or b == b"\x04":
        raise Quit
    if b == b"\x1b":  # 矢印キーは ESC [ D / ESC [ C
        if select.select([fd], [], [], 0.05)[0] and os.read(fd, 1) in (b"[", b"O"):
            return {b"D": "LEFT", b"C": "RIGHT"}.get(os.read(fd, 1), "")
        return ""
    if b in (b"\r", b"\n"):
        return "ENTER"
    if b in (b"\x7f", b"\x08"):
        return "BACK"
    while True:  # UTF-8 の複数バイト文字 (東 など)
        try:
            return b.decode("utf-8")
        except UnicodeDecodeError:
            if len(b) >= 4:
                return ""
            b += os.read(fd, 1)


def read(prompt):
    prompt = fmt_prompt(prompt)
    if GREEN_MAT:
        prompt = BASE + prompt.replace("\n", "\033[K\n") + "\033[K"
    try:
        s = input(prompt).strip()
    except EOFError:
        print()
        raise Quit from None
    if s.lower() in ("q", "quit", "exit"):
        raise Quit
    return s


# ───────────────────────── ゲーム本体 ─────────────────────────


class Game:
    # デモ用の仕込み配牌: (テンパイ形13枚, 和了牌の候補)
    RIG_RATE = 0.12
    RIGGED_HANDS = [
        (list(YAOCHU), list(YAOCHU)),  # 国士無双十三面
        ([31] * 3 + [32] * 3 + [33] * 3 + [1, 2, 17, 17], [0, 3]),  # 大三元
        ([0] * 3 + [12] * 3 + [24] * 3 + [28] * 3 + [26], [26]),  # 四暗刻単騎
        ([19, 19, 20, 20, 21, 21, 23, 23, 23, 25, 25, 32, 32], [25, 32]),  # 緑一色
        ([27] * 3 + [28] * 3 + [29] * 3 + [30] * 2 + [13, 14], [12, 15]),  # 小四喜
        ([27] * 3 + [29] * 3 + [31] * 3 + [32] * 2 + [33] * 2, [32, 33]),  # 字一色
        (None, None),  # 九蓮宝燈
    ]
    REL = ["自分", "下家", "対面", "上家"]
    REL_EN = ["", "right", "across", "left"]

    def __init__(self, args):
        self.rng = random.Random(args.seed)
        self.demo = args.demo
        self.tsubame = args.tsubame_gaeshi and not args.demo
        self.auto = args.auto or args.demo
        if self.demo:
            names = L(
                ["タロウ", "ハナコ", "ジロウ", "サクラ"], ["Taro", "Hanako", "Jiro", "Sakura"]
            )
            self.players = [Player(i, names[i], False) for i in range(4)]
        else:
            self.players = [Player(0, L("あなた", "You"), not args.auto)] + [
                Player(i, f"CPU{i}", False) for i in (1, 2, 3)
            ]
        self.n_winds = 2 if args.hanchan else 1
        tty = sys.stdout.isatty()
        if self.demo:
            self.delay = (0.3 if args.fast else 0.9) if tty else 0
        else:
            self.delay = 0 if (args.auto or args.fast or not tty) else 0.5
        self.start_dealer = self.rng.randrange(4)
        self.round_wind = 0
        self.kyoku = 0
        self.honba = 0
        self.kyotaku = 0
        self.events = []
        self.clear = tty and (self.demo or not args.auto)

    # ── 補助 ──

    def log(self, msg):
        msg = msg.strip()
        self.events.append(msg)
        if self.demo:
            # デモでは1手ごとに卓全体を描き直す
            self.show_board()
            self.wait(1)
            return
        print(" " + col(FRAME, "▸") + " " + msg)
        if self.delay:
            sys.stdout.flush()
            time.sleep(self.delay)

    def wait(self, factor):
        """デモ用の待ち時間 (1手の間隔の factor 倍)"""
        if self.delay:
            sys.stdout.flush()
            time.sleep(self.delay * factor)

    def cls(self):
        if self.clear:
            print("\033[2J\033[H", end="")
        else:
            print()

    def pause(self):
        if not self.auto:
            read(L("\n[Enter] で次へ > ", "\n[Enter] to continue > "))

    def seat_wind(self, p):
        return 27 + (p.idx - self.dealer) % 4

    def label(self, p):
        w = self.seat_wind(p)
        return L(f"{p.name}({wind_name(w)}家)", f"{p.name} ({wind_name(w)})")

    def is_yakuhai(self, p, t):
        return t >= 31 or t == self.seat_wind(p) or t == 27 + self.round_wind

    def dora_inds(self):
        return self.dead[4 : 4 + self.n_dora]

    def dora_tiles(self):
        return [dora_of(t) for t in self.dora_inds()]

    def ura_tiles(self):
        return [dora_of(t) for t in self.dead[9 : 9 + self.n_dora]]

    def visible(self, p):
        """p から見えている牌の枚数"""
        c = p.counts()
        for q in self.players:
            for t, _ in q.river:
                c[t] += 1
            for m in q.melds:
                for t in m.tiles():
                    c[t] += 1
        for t in self.dora_inds():
            c[t] += 1
        return c

    # ── 表示 ──

    def wind_badge(self, p):
        w = L(HONORS, "ESWN")[self.seat_wind(p) - 27]
        if not USE_COLOR:
            return f"[{w}]"
        return col("1;97;41" if p.idx == self.dealer else "1;97;44", f" {w} ")

    def round_name(self):
        return L(
            f"{WINDS[self.round_wind]}{self.kyoku + 1}局 {self.honba}本場",
            f"{HONOR_NAMES_EN[self.round_wind]} {self.kyoku + 1}, {self.honba} honba",
        )

    def show_board(self, keep=False):
        if self.demo and self.clear:
            print("\033[H", end="")  # ちらつかないよう、消さずに上書きする
        else:
            self.cls()
        bar = col(FRAME, " │ ")
        rows = [
            col("1", self.round_name())
            + bar
            + L(f"供託 {self.kyotaku}本", f"Sticks {self.kyotaku}")
            + bar
            + L("残り ", "Wall ")
            + col("1", str(len(self.live)))
            + L("枚", "")
            + bar
            + L("ドラ表示 ", "Dora ind. ")
            + tiles_str(self.dora_inds())
        ]
        for i in (3, 2, 1, 0):
            p = self.players[i]
            rows.append("=" if i == 3 else "-")
            name = col("1;36", p.name) if i == 0 and not self.demo else col("1", p.name)
            rel = "" if self.demo else L(self.REL, self.REL_EN)[i]
            left = f"{self.wind_badge(p)} {name} {col('2', rel)}"
            if p.riichi:
                left += "  " + col("1;97;45", L(" リーチ ", " RIICHI "))
            rows.append(lr(left, col("1;33", f"{p.score:,}") + L(" 点", " pts")))
            if self.demo:
                rows.append(L("  手牌 ", "  Hand      ") + tiles_str(sorted(p.hand)))
            river = [tstr(t, r) for t, r in p.river]
            head = L("  河   ", "  Discards  ") if self.demo else L("  河  ", "  Discards  ")
            for k in range(0, max(1, len(river)), 12):
                rows.append((head if k == 0 else " " * wlen(head)) + " ".join(river[k : k + 12]))
            if p.melds:
                rows.append(L("  副露 ", "  Melds     ") + " ".join(str(m) for m in p.melds))
        draw_box(rows, title=L("麻 雀", "MAHJONG"))
        if self.demo:
            draw_box(self.events[-4:], title=L("直前の動き", "Recent moves"), double=False)
            print(
                col("2", L(" デモ対局中  Ctrl+C で終了", " Demo mode  press Ctrl+C to quit")),
                end="",
            )
            print("\033[K\033[J" if self.clear else "")
        elif self.events:
            draw_box(self.events[-8:], title=L("直前の動き", "Recent moves"), double=False)
            if not keep:
                self.events = []

    def hand_display(self, p):
        disp = sorted(p.hand)
        if p.drawn is not None:
            disp.remove(p.drawn)
            disp.append(p.drawn)
        return disp

    def show_hand(self, p, hint=False, sel=None):
        rows = big_tiles(
            self.hand_display(p),
            gap_before_last=p.drawn is not None,
            dora=self.dora_tiles(),
            sel=sel,
        )
        if hint:
            h = self.hint_rows(p)
            if h:
                rows += ["-"] + h
        title = L("あなたの手牌", "Your hand") + (
            L("  (右端がツモ牌)", "  (rightmost = drawn tile)") if p.drawn is not None else ""
        )
        draw_box(rows, title=title, double=False)

    def hint_rows(self, p):
        c = p.counts()
        nm = len(p.melds)
        vis = self.visible(p)
        best, tenpai = 9, []
        for t in sorted(set(p.hand)):
            c[t] -= 1
            sh = shanten(c, nm)
            best = min(best, sh)
            if sh == 0:
                w = waits(c, nm)
                tenpai.append((t, w, sum(4 - vis[x] for x in w)))
            c[t] += 1
        if best == 0:
            rows = [col("1;32", L("テンパイ", "Tenpai"))]
            for t, w, n in tenpai:
                rows.append(
                    L(
                        f"  {tstr(t)} 切り → 待ち {tiles_str(w)}  (残り{n}枚)",
                        f"  discard {tstr(t)} → wait {tiles_str(w)}  ({n} left)",
                    )
                )
            return rows
        if best > 0:
            return [
                L(
                    f"ヒント: {col('1;36', str(best))} 向聴",
                    f"Hint: {col('1;36', str(best))}-shanten",
                )
            ]
        return []

    # ── 配牌 ──

    def deal(self):
        tiles = [t for t in range(34) for _ in range(4)]
        rig = None  # 仕込み: (対象者, 配牌13枚, [(何回目のツモか, 牌), ...])
        if self.tsubame or (self.demo and self.rng.random() < self.RIG_RATE):
            hand, wins = self.rng.choice(self.RIGGED_HANDS)
            if hand is None:  # 九蓮宝燈 (色はランダム)
                s = self.rng.randrange(3) * 9
                hand = [s + n for n in (0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 8, 8)]
                wins = [s + n for n in range(9)]
            hand, win = list(hand), self.rng.choice(wins)
            for t in hand + [win]:
                tiles.remove(t)
            if self.tsubame:
                # 燕返し: あなたに役満一向聴の配牌を入れ、有効牌と和了牌をすぐ先のツモに置く
                while True:
                    x, junk = self.rng.choice(hand), self.rng.choice(tiles)
                    c = [0] * 34
                    for t in hand:
                        c[t] += 1
                    c[x] -= 1
                    tenpai_without_junk = shanten(c) <= 0
                    c[junk] += 1
                    if not tenpai_without_junk and shanten(c) == 1:
                        break
                tiles.remove(junk)
                hand[hand.index(x)] = junk
                k = self.rng.randint(0, 1)
                rig = (0, hand, [(k, x), (k + self.rng.randint(1, 2), win)])
            else:
                # デモ: 誰かに役満テンパイの配牌を入れ、数巡先のツモに和了牌を置く
                rig = (self.rng.randrange(4), hand, [(self.rng.randint(2, 7), win)])
        self.rng.shuffle(tiles)
        self.dead = tiles[:14]  # [0:4]嶺上牌 [4:9]ドラ表示 [9:14]裏ドラ表示
        self.live = tiles[14:]
        self.n_dora = 1
        self.n_kans = 0
        self.no_calls = True
        for p in self.players:
            p.new_round()
        for k in range(4):
            p = self.players[(self.dealer + k) % 4]
            if rig and p.idx == rig[0]:
                p.hand = sorted(rig[1])
            else:
                p.hand = sorted(self.live.pop() for _ in range(13))
        if rig:
            for k, t in rig[2]:  # k回目(0始まり)のツモ番に牌を置く。手前の牌から順に差し込む
                n = (rig[0] - self.dealer) % 4 + 4 * k
                self.live.insert(len(self.live) - n, t)

    # ── 和了 ──

    def evaluate_win(self, p, tile, tsumo, rinshan=False, chankan=False):
        c = p.counts()
        if not tsumo:
            c[tile] += 1
        ctx = {
            "tsumo": tsumo,
            "riichi": p.riichi,
            "ippatsu": p.ippatsu,
            "haitei": not self.live and not rinshan and not chankan,
            "rinshan": rinshan,
            "chankan": chankan,
            "seat": self.seat_wind(p),
            "round": 27 + self.round_wind,
            "first": tsumo and self.no_calls and p.n_discards == 0 and not rinshan,
            "dealer": p.idx == self.dealer,
            "dora": self.dora_tiles(),
            "ura": self.ura_tiles() if p.riichi else [],
        }
        return evaluate(c, p.melds, tile, ctx)

    def can_ron(self, q, tile, chankan=False):
        if q.temp_furiten or q.riichi_furiten:
            return None
        if any(w in q.discarded for w in waits(q.counts(), len(q.melds))):
            return None
        return self.evaluate_win(q, tile, False, chankan=chankan)

    def ask_ron(self, q, discarder, tile):
        if not q.human:
            return True
        self.show_board()
        self.show_hand(q)
        s = read(
            L(
                f" {self.label(discarder)} の {tstr(tile)} でロンできます。"
                f" [r]ロン  [Enter]見逃し > ",
                f" You can ron {tstr(tile)} from {self.label(discarder)}. [r]Ron  [Enter]Pass > ",
            )
        )
        return s.lower() in ("r", "y", "ron", "ロン")

    def check_ron(self, turn, tile, chankan=False):
        """他家のロンを上家取りで確認。(和了者, 結果) か None"""
        for k in (1, 2, 3):
            q = self.players[(turn + k) % 4]
            c = q.counts()
            c[tile] += 1
            if shanten(c, len(q.melds)) != -1:
                continue
            res = self.can_ron(q, tile, chankan)
            if res and self.ask_ron(q, self.players[turn], tile):
                return q, res
            q.temp_furiten = True
            if q.riichi:
                q.riichi_furiten = True
        return None

    def do_win(self, w, loser, tile, res):
        dealer_win = w.idx == self.dealer
        base = res["base"]

        def up(x):
            return -(-x // 100) * 100

        delta = [0] * 4
        if loser is not None:
            pay = up(base * (6 if dealer_win else 4)) + 300 * self.honba
            delta[loser.idx] -= pay
            delta[w.idx] += pay
            pts = L(f"{pay}点", f"{pay} pts")
        else:
            for q in self.players:
                if q is w:
                    continue
                pay = up(base * (2 if dealer_win or q.idx == self.dealer else 1)) + 100 * self.honba
                delta[q.idx] -= pay
                delta[w.idx] += pay
            if dealer_win:
                each = up(base * 2) + 100 * self.honba
                pts = L(f"{each}点オール", f"{each} pts all")
            else:
                lo, hi = up(base) + 100 * self.honba, up(base * 2) + 100 * self.honba
                pts = L(f"{lo}-{hi}点", f"{lo}/{hi} pts")
        delta[w.idx] += self.kyotaku * 1000
        self.kyotaku = 0

        hand = sorted(w.hand)
        if loser is None:
            hand.remove(tile)
        rows = [
            lr(
                col("1;33", L(f"{self.label(w)} の和了！", f"{self.label(w)} wins!")),
                "" if loser is None else L("放銃: ", "Dealt in: ") + self.label(loser),
            ),
            "-",
        ]
        tl = big_tiles(
            hand + [tile],
            gap_before_last=True,
            numbers=False,
            dora=self.dora_tiles() + (self.ura_tiles() if w.riichi else []),
        )
        rows += tl
        if w.melds:
            rows.append(L("副露 ", "Melds ") + " ".join(str(m) for m in w.melds))
        line = L("ドラ表示 ", "Dora ind. ") + tiles_str(self.dora_inds())
        if w.riichi:
            line += L("    裏ドラ表示 ", "    Ura ind. ") + tiles_str(
                self.dead[9 : 9 + self.n_dora]
            )
        rows += [line, "-"]
        for name, han in res["yaku"]:
            rows.append(
                "  "
                + pad(yaku_name(name), 26)
                + ("" if res["yakuman"] else col("1", f"{han:>2} " + L("翻", "han")))
            )
        rows.append("-")
        ln = yaku_name(limit_name(res))
        if res["yakuman"]:
            rows.append(lr(col("1;35", ln), col("1;33", pts)))
        else:
            rows.append(
                lr(
                    L(f"{res['fu']}符 {res['han']}翻  ", f"{res['fu']} fu {res['han']} han  ")
                    + col("1;35", ln),
                    col("1;33", pts),
                )
            )
        rows += ["="] + self.apply_delta(delta)
        if self.demo:
            if res["yakuman"]:
                self.yakuman_flash(res)
            self.cls()
        else:
            print()
        draw_box(rows, title=L("ツモ", "TSUMO") if loser is None else L("ロン", "RON"))
        self.wait(14 if res["yakuman"] else 8)
        return dealer_win

    def yakuman_flash(self, res):
        """デモ用: 役満の演出"""
        names = "  ".join(yaku_name(n) for n, _ in res["yaku"])
        big = L("役      満", "Y A K U M A N")
        for k in range(10 if self.delay else 1):
            c = ("1;33", "1;31", "1;35", "1;36")[k % 4]
            self.cls()
            print("\n" * 4)
            deco = col(c, ("◆ ◇ " if k % 2 else "◇ ◆ ") * 17)
            draw_box(
                [
                    deco,
                    "",
                    pad(col(c, big), W - 2, "^"),
                    "",
                    pad(col("1", names), W - 2, "^"),
                    "",
                    deco,
                ]
            )
            if self.delay:
                sys.stdout.flush()
                time.sleep(0.25)

    def apply_delta(self, delta):
        """点数を移動し、表示用の行を返す"""
        rows = []
        for p in self.players:
            p.score += delta[p.idx]
            d = delta[p.idx]
            ds = col("1;32" if d > 0 else "1;31", f"{d:+,}") if d else ""
            rows.append(
                f"{self.wind_badge(p)} {pad(p.name, 8)}"
                f"{pad(format(p.score, ','), 9, '>')}{L(' 点', ' pts')}  {ds}"
            )
        return rows

    def ryuukyoku(self):
        self.last_draw = True
        tenpai = [p for p in self.players if shanten(p.counts(), len(p.melds)) == 0]
        rows = []
        for p in self.players:
            head = f"{self.wind_badge(p)} {pad(p.name, 8)}"
            if p in tenpai:
                rows.append(
                    head
                    + col("1;32", L("テンパイ", "Tenpai"))
                    + L("  待ち ", "  wait ")
                    + tiles_str(waits(p.counts(), len(p.melds)))
                )
                rows.append(
                    "      " + tiles_str(sorted(p.hand)) + "".join(" " + str(m) for m in p.melds)
                )
            else:
                rows.append(head + col("2", L("ノーテン", "Noten")))
        delta = [0] * 4
        if 0 < len(tenpai) < 4:
            for p in self.players:
                if p in tenpai:
                    delta[p.idx] = 3000 // len(tenpai)
                else:
                    delta[p.idx] = -3000 // (4 - len(tenpai))
        rows += ["="] + self.apply_delta(delta)
        self.cls() if self.demo else print()
        draw_box(rows, title=L("流 局", "DRAW"))
        self.wait(6)
        return self.players[self.dealer] in tenpai

    # ── 手番の選択肢 ──

    def turn_options(self, p, drew, rinshan):
        c = p.counts()
        nm = len(p.melds)
        o = {"tsumo": None, "shape": False, "riichi": [], "ankan": [], "kakan": []}
        if not drew:
            return o
        if shanten(c, nm) == -1:
            o["shape"] = True
            o["tsumo"] = self.evaluate_win(p, p.drawn, True, rinshan=rinshan)
        if self.live and self.n_kans < 4:
            for t in sorted(set(p.hand)):
                if c[t] != 4:
                    continue
                if p.riichi:
                    # リーチ後の暗槓は待ちが変わらない場合のみ
                    if t != p.drawn:
                        continue
                    before = c[:]
                    before[t] -= 1
                    after = c[:]
                    after[t] = 0
                    if waits(before, nm) != waits(after, nm + 1):
                        continue
                o["ankan"].append(t)
            if not p.riichi:
                o["kakan"] = [m.tile for m in p.melds if m.kind == "pon" and c[m.tile]]
        if p.menzen and not p.riichi and p.score >= 1000 and len(self.live) >= 4:
            for t in sorted(set(p.hand)):
                c[t] -= 1
                if shanten(c, nm) == 0:
                    o["riichi"].append(t)
                c[t] += 1
        return o

    # ── 人間の操作 ──

    def pick_tile(self, p, s):
        """入力(番号 or 牌コード)を手牌の牌に変換"""
        disp = self.hand_display(p)
        if s.isdigit():
            i = int(s)
            return disp[i - 1] if 1 <= i <= len(disp) else None
        t = parse_tile_code(s)
        return t if t is not None and t in p.hand else None

    def read_select(self, p, menu, notes, sel):
        """矢印キーで牌を選びながら1行読む。(入力, 選択位置) を返し、Enter だけなら入力は None"""
        n = len(p.hand)
        buf = ""
        prompt = fmt_prompt(menu)
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd, termios.TCSANOW)  # 先行入力を捨てない
            redraw = True
            while True:
                if redraw:
                    self.show_board(keep=True)
                    self.show_hand(p, hint=True, sel=sel)
                    for x in notes:
                        print(x)
                    redraw = False
                print("\r" + prompt + buf + "\033[K", end="")
                sys.stdout.flush()
                k = read_key(fd)
                if k in ("LEFT", "RIGHT"):
                    sel = (sel + (1 if k == "RIGHT" else -1)) % n
                    redraw = True
                elif k == "ENTER":
                    print()
                    break
                elif k == "BACK":
                    buf = buf[:-1]
                elif k and k.isprintable():
                    buf += k
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        buf = buf.strip()
        if buf.lower() in ("q", "quit", "exit"):
            raise Quit
        return buf or None, sel

    def human_turn(self, p, drew, o):
        try:
            return self.human_turn_input(p, drew, o)
        finally:
            self.events = []

    def human_turn_input(self, p, drew, o):
        if p.riichi:
            self.show_board()
            self.show_hand(p)
            if o["tsumo"] and read(
                L(
                    " ツモ和了できます。 [t]ツモ  [Enter]見逃し > ",
                    " You can win by tsumo. [t]Tsumo  [Enter]Pass > ",
                )
            ).lower() in ("t", "y"):
                return ("tsumo",)
            if o["ankan"] and read(
                L(
                    f" {tstr(o['ankan'][0])} を暗槓しますか？ [k]カン  [Enter]しない > ",
                    f" Declare a closed kan of {tstr(o['ankan'][0])}? [k]Kan  [Enter]No > ",
                )
            ).lower() in ("k", "y"):
                return ("ankan", o["ankan"][0])
            self.log(
                L(" リーチ中 → ツモ切り ", " In riichi → discarding drawn tile ") + tstr(p.drawn)
            )
            return ("discard", p.drawn, False)
        # 矢印キーで選べるのは、画面を描き直せる端末で対話しているときだけ
        keys = bool(termios) and self.clear and sys.stdin.isatty()
        warn = []
        if o["shape"] and not o["tsumo"]:
            warn = [
                col(
                    "1;31",
                    L(
                        " ※ 和了形ですが役がないため和了できません",
                        " * Complete hand, but no yaku - you cannot win with it",
                    ),
                )
            ]
        kans = [("ankan", t) for t in o["ankan"]] + [("kakan", t) for t in o["kakan"]]
        if keys:
            menu = L(" [←→/番号]牌を選ぶ  [Enter]打牌", " [←→/#]Pick  [Enter]Discard")
        else:
            menu = L(" [番号]打牌", " [number]Discard")
            if p.drawn is not None:
                menu += L("  [Enter]ツモ切り", "  [Enter]Discard drawn")
        if o["tsumo"]:
            menu += L("  [t]ツモ", "  [t]Tsumo")
        if o["riichi"]:
            menu += L("  [r]リーチ", "  [r]Riichi")
        if kans:
            menu += L("  [k]カン", "  [k]Kan")
        menu += L("  [q]終了 > ", "  [q]Quit > ")
        if not keys:
            self.show_board()
            self.show_hand(p, hint=True)
            for x in warn:
                print(x)
        sel = len(p.hand) - 1  # 初期位置は右端 (ツモ牌)
        note = []

        def say(msg):
            """入力への注意書き (矢印キー操作中は描き直しの後に出す)"""
            if keys:
                note[:] = [msg]
            else:
                print(msg)

        while True:
            if keys:
                s, sel = self.read_select(p, menu, warn + note, sel)
                note = []
                if s is None:
                    return ("discard", self.hand_display(p)[sel], False)
            else:
                s = read(menu)
                if not s and p.drawn is not None:
                    return ("discard", p.drawn, False)
            cmd = s.lower()
            if cmd == "t" and o["tsumo"]:
                return ("tsumo",)
            if cmd.startswith("r") and o["riichi"]:
                rest = s[1:].strip()
                if not rest:
                    print(
                        L("   リーチ可能な打牌: ", "   Riichi discards: ") + tiles_str(o["riichi"])
                    )
                    rest = read(
                        L(
                            "   リーチ宣言牌 (番号 / Enterで取消) > ",
                            "   Tile to discard for riichi (number / Enter to cancel) > ",
                        )
                    )
                    if not rest:
                        continue
                t = self.pick_tile(p, rest)
                if t in o["riichi"]:
                    return ("discard", t, True)
                say(
                    L(
                        "   その牌ではリーチできません",
                        "   You cannot declare riichi with that tile",
                    )
                )
                continue
            if cmd == "k" and kans:
                if len(kans) == 1:
                    return kans[0]
                for i, (_, t) in enumerate(kans):
                    print(f"   {i + 1}: {tstr(t)}")
                r = read(
                    L(
                        "   どれをカンしますか (Enterで取消) > ",
                        "   Which kan? (Enter to cancel) > ",
                    )
                )
                if r.isdigit() and 1 <= int(r) <= len(kans):
                    return kans[int(r) - 1]
                continue
            t = self.pick_tile(p, s)
            if t is not None:
                return ("discard", t, False)
            say(L("   入力が正しくありません (例: 3 または 5p)", "   Invalid input (e.g. 3 or 5p)"))

    def human_call(self, q, discarder, d, can_pon, can_kan, chi_opts):
        self.show_board()
        self.show_hand(q)
        menu = L(
            f" {self.label(discarder)} の打牌 {tstr(d)} を鳴けます。",
            f" You can call {tstr(d)} from {self.label(discarder)}.",
        )
        if can_pon:
            menu += L(" [p]ポン", " [p]Pon")
        if can_kan:
            menu += L(" [k]カン", " [k]Kan")
        if chi_opts:
            menu += L(" [c]チー", " [c]Chi")
        menu += L(" [Enter]スルー > ", " [Enter]Pass > ")
        while True:
            s = read(menu).lower()
            if not s or s == "n":
                return None
            if s == "p" and can_pon:
                return ("pon", [d, d])
            if s == "k" and can_kan:
                return ("minkan", [d, d, d])
            if s == "c" and chi_opts:
                if len(chi_opts) == 1:
                    return ("chi", list(chi_opts[0]))
                for i, (a, b) in enumerate(chi_opts):
                    print(f"   {i + 1}: {tstr(a)} {tstr(b)}" + L(" で鳴く", ""))
                r = read(
                    L(
                        "   どの形でチーしますか (Enterで取消) > ",
                        "   Which tiles? (Enter to cancel) > ",
                    )
                )
                if r.isdigit() and 1 <= int(r) <= len(chi_opts):
                    return ("chi", list(chi_opts[int(r) - 1]))

    # ── CPU の思考 ──

    def keep_value(self, p, t):
        v = (1 if self.is_yakuhai(p, t) else 0) if t >= 27 else 1 + min(t % 9, 8 - t % 9)
        if t in self.dora_tiles():
            v += 3
        return v

    def cpu_choose_discard(self, p):
        c = p.counts()
        nm = len(p.melds)
        vis = self.visible(p)
        cands = []
        for t in set(p.hand):
            c[t] -= 1
            s = shanten(c, nm)
            uke = 0
            for x in range(34):
                if vis[x] < 4 and c[x] < 4:
                    c[x] += 1
                    if shanten(c, nm) < s:
                        uke += 4 - vis[x]
                    c[x] -= 1
            c[t] += 1
            cands.append((s, -uke, self.keep_value(p, t), t))
        best = min(cands)
        # 簡易ベタオリ: 他家リーチ時に手が遠ければ現物を切る
        threats = [q for q in self.players if q is not p and q.riichi]
        if threats and best[0] >= 2:
            safe = [x for x in cands if all(x[3] in q.discarded for q in threats)]
            if safe:
                return min(safe)[3]
        return best[3]

    def cpu_turn(self, p, drew, o):
        if o["tsumo"]:
            return ("tsumo",)
        if p.riichi:
            return ("discard", p.drawn, False)
        t = self.cpu_choose_discard(p)
        return ("discard", t, t in o["riichi"])

    def cpu_call(self, q, d, can_pon, chi_opts):
        nm = len(q.melds)
        cur = shanten(q.counts(), nm)
        c0 = q.counts()
        secure = any(m.kind != "chi" and self.is_yakuhai(q, m.tile) for m in q.melds) or any(
            c0[t] >= 3 and self.is_yakuhai(q, t) for t in range(27, 34)
        )

        def after(remove):
            c = q.counts()
            for t in remove:
                c[t] -= 1
            best = 9
            for t in range(34):
                if c[t]:
                    c[t] -= 1
                    best = min(best, _shanten_regular(tuple(c), nm + 1))
                    c[t] += 1
            return best

        best = None
        if can_pon and (secure or self.is_yakuhai(q, d)):
            s = after([d, d])
            if s < cur:
                best = (s, "pon", [d, d])
        if chi_opts and secure:
            for a, b in chi_opts:
                s = after([a, b])
                if s < cur and (best is None or s < best[0]):
                    best = (s, "chi", [a, b])
        return best[1:] if best else None

    # ── 鳴き ──

    def chi_options(self, q, d):
        if d >= 27:
            return []
        n = d % 9
        res = []
        for a, b in ((-2, -1), (-1, 1), (1, 2)):
            if n + a >= 0 and n + b <= 8 and d + a in q.hand and d + b in q.hand:
                res.append((d + a, d + b))
        return res

    def resolve_calls(self, turn, d):
        discarder = self.players[turn]
        ponner = None
        for k in (1, 2, 3):
            q = self.players[(turn + k) % 4]
            if not q.riichi and q.hand.count(d) >= 2:
                ponner = q
        nxt = self.players[(turn + 1) % 4]
        chi_opts = [] if nxt.riichi else self.chi_options(nxt, d)
        for q in ([ponner] if ponner else []) + ([nxt] if nxt is not ponner else []):
            can_pon = q is ponner
            can_kan = can_pon and q.hand.count(d) == 3 and self.n_kans < 4
            copts = chi_opts if q is nxt else []
            if not (can_pon or copts):
                continue
            if q.human:
                choice = self.human_call(q, discarder, d, can_pon, can_kan, copts)
            else:
                choice = self.cpu_call(q, d, can_pon, copts)
            if choice:
                return (q,) + tuple(choice)
        return None

    def after_call(self):
        self.no_calls = False
        for q in self.players:
            q.ippatsu = False

    def kan_common(self):
        self.n_kans += 1
        self.n_dora += 1
        if self.live:
            self.live.pop(0)
        self.log(L("新ドラ表示: ", "New dora indicator: ") + tiles_str(self.dora_inds()))

    # ── 1局 ──

    def play_round(self):
        """1局を進行。親が連荘するなら True"""
        self.deal()
        self.last_draw = False
        self.events = []
        self.cls() if self.demo else print()
        draw_box(
            [
                pad(
                    col("1", self.round_name())
                    + L("    親: ", "    Dealer: ")
                    + self.players[self.dealer].name,
                    W - 2,
                    "^",
                )
            ]
        )
        turn = self.dealer
        drew, rinshan = True, False
        while True:
            p = self.players[turn]
            if drew:
                tile = self.dead[self.n_kans - 1] if rinshan else self.live.pop()
                p.hand.append(tile)
                p.drawn = tile
            else:
                p.drawn = None
            o = self.turn_options(p, drew, rinshan)
            act = self.human_turn(p, drew, o) if p.human else self.cpu_turn(p, drew, o)

            if act[0] == "tsumo":
                return self.do_win(p, None, p.drawn, o["tsumo"])

            if act[0] in ("ankan", "kakan"):
                t = act[1]
                if act[0] == "ankan":
                    for _ in range(4):
                        p.hand.remove(t)
                    p.melds.append(Meld("ankan", t))
                    self.log(f" {self.label(p)}: {L('暗槓', 'closed kan')} {tstr(t)}")
                else:
                    p.hand.remove(t)
                    next(m for m in p.melds if m.kind == "pon" and m.tile == t).kind = "kakan"
                    self.log(f" {self.label(p)}: {L('加槓', 'added kan')} {tstr(t)}")
                    r = self.check_ron(turn, t, chankan=True)
                    if r:
                        return self.do_win(r[0], p, t, r[1])
                p.hand.sort()
                self.after_call()
                self.kan_common()
                drew, rinshan = True, True
                continue

            # 打牌
            _, d, declare = act
            tsumogiri = drew and d == p.drawn
            p.hand.remove(d)
            p.hand.sort()
            p.drawn = None
            if p.riichi:
                p.ippatsu = False
            else:
                p.temp_furiten = False
            if declare:
                p.riichi = 2 if (self.no_calls and p.n_discards == 0) else 1
                p.ippatsu = True
            p.n_discards += 1
            p.discarded.add(d)
            p.river.append((d, declare))
            if p.human:
                # 切った牌をすぐに手牌から消して並べ直す
                self.show_board()
                self.show_hand(p)
            self.log(
                f" {self.label(p)}: {L('リーチ！ ', 'Riichi! ') if declare else ''}"
                f"{L('打', 'discards')} {tstr(d)}"
                f"{L(' (ツモ切り)', ' (drawn tile)') if tsumogiri and not p.human else ''}"
            )

            r = self.check_ron(turn, d)
            if r:
                return self.do_win(r[0], p, d, r[1])
            if declare:
                p.score -= 1000
                self.kyotaku += 1
            if not self.live:
                return self.ryuukyoku()

            call = self.resolve_calls(turn, d)
            if call:
                q, kind, used = call
                p.river.pop()
                for t in used:
                    q.hand.remove(t)
                q.melds.append(Meld(kind, min(used + [d]) if kind == "chi" else d))
                self.after_call()
                name = {
                    "pon": L("ポン！", "Pon!"),
                    "chi": L("チー！", "Chi!"),
                    "minkan": L("カン！", "Kan!"),
                }[kind]
                self.log(f" {self.label(q)}: {name} {q.melds[-1]}")
                turn = q.idx
                if kind == "minkan":
                    self.kan_common()
                    drew, rinshan = True, True
                else:
                    drew, rinshan = False, False
                continue

            turn = (turn + 1) % 4
            drew, rinshan = True, False

    # ── 対局全体 ──

    @property
    def dealer(self):
        return (self.start_dealer + self.kyoku) % 4

    def run(self):
        while self.round_wind < self.n_winds:
            renchan = self.play_round()
            assert sum(p.score for p in self.players) + self.kyotaku * 1000 == 100000
            if any(p.score < 0 for p in self.players):
                print(
                    L(
                        "\n 持ち点がマイナスになったため終了します (トビ)",
                        "\n A player went below zero - the game ends (busted)",
                    )
                )
                break
            if renchan:
                self.honba += 1
            else:
                # 和了なら本場リセット、流局なら積む
                self.honba = self.honba + 1 if self.last_draw else 0
                self.kyoku += 1
                if self.kyoku == 4:
                    self.kyoku = 0
                    self.round_wind += 1
            if self.round_wind < self.n_winds:
                self.pause()
        self.show_final()

    def show_final(self):
        rank = sorted(self.players, key=lambda p: (-p.score, p.idx))
        rank[0].score += self.kyotaku * 1000
        rows = []
        for i, p in enumerate(rank):
            c = ("1;33", "1", "0", "2")[i]
            place = L(f"{i + 1}位", ("1st", "2nd", "3rd", "4th")[i])
            rows.append(
                col(
                    c,
                    f"  {place}   {pad(p.name, 8)}"
                    f"{pad(format(p.score, ','), 9, '>')}{L(' 点', ' pts')}",
                )
            )
        self.cls() if self.demo else print()
        draw_box(rows, title=L("終局  最終結果", "Final results"))
        self.wait(10)


def main():
    global USE_COLOR, LANG, BIG, W, GREEN_MAT
    ap = argparse.ArgumentParser(
        description="コマンドライン麻雀 (四人打ちリーチ麻雀) / Riichi mahjong for the terminal"
    )
    ap.add_argument("--english", "--en", action="store_true", help="英語で表示 / English interface")
    ap.add_argument(
        "--hanchan",
        action="store_true",
        help="半荘戦 (既定は東風戦) / play East + South rounds (default: East only)",
    )
    ap.add_argument("--seed", type=int, help="乱数シード / random seed")
    ap.add_argument(
        "--fast", action="store_true", help="CPUの打牌の間を空けない / no delay between CPU moves"
    )
    ap.add_argument("--no-color", action="store_true", help="色を使わない / disable colors")
    ap.add_argument(
        "--big-pai",
        action="store_true",
        help="手牌を大きい絵柄の牌で表示する (幅118桁以上) / "
        "draw your hand as large picture tiles (needs 118 columns)",
    )
    ap.add_argument(
        "--green-mat",
        action="store_true",
        help="麻雀マット風に背景を緑にする / green background like a mahjong mat",
    )
    ap.add_argument(
        "--demo",
        action="store_true",
        help="デモモード: 4人のCPUが延々と対局する (Ctrl+Cで終了) / "
        "demo mode: four CPU players play endlessly (Ctrl+C to quit)",
    )
    ap.add_argument("--tsubame-gaeshi", action="store_true", help=argparse.SUPPRESS)  # 裏オプション
    ap.add_argument(
        "--auto",
        action="store_true",
        help="全員CPUで自動対局 (観戦/テスト用) / all four seats played by the CPU",
    )
    args = ap.parse_args()
    USE_COLOR = not args.no_color and sys.stdout.isatty()
    LANG = "en" if args.english else "ja"
    GREEN_MAT = args.green_mat and USE_COLOR
    if GREEN_MAT:
        print("\033[2J\033[H", end="")
    if args.big_pai:
        BIG, W = True, 116

    print()
    draw_box(
        [
            pad(col("1;33", "麻   雀"), W - 2, "^"),
            pad(
                L("コマンドライン四人打ちリーチ麻雀", "Riichi Mahjong for the Terminal"), W - 2, "^"
            ),
            "-",
        ]
        + L(
            [
                "牌の表記  1m-9m 萬子 / 1p-9p 筒子 / 1s-9s 索子 / 東南西北白發中",
                "打牌      ← → で牌を選んで Enter (ツモ直後の Enter はツモ切り)",
                "          手牌の番号 (例: 3) や牌の名前 (例: 5p, 東) でも切れます",
                "その他    t=ツモ  r=リーチ  k=カン  p=ポン  c=チー  q=終了",
            ],
            [
                "Tiles    1m-9m characters / 1p-9p dots / 1s-9s bamboo",
                "         E S W N winds / Wh Gr Rd dragons (white, green, red)",
                "Discard  pick a tile with the left/right arrow keys and press Enter",
                "         (the tile you just drew is selected at first)",
                "         or type a tile number (e.g. 3) or name (e.g. 5p, E)",
                "Keys     t=tsumo  r=riichi  k=kan  p=pon  c=chi  q=quit",
            ],
        )
    )
    try:
        if args.demo:
            if USE_COLOR:
                print("\033[?25l", end="")  # カーソルを隠す
            while True:
                Game(args).run()
        Game(args).run()
    except Quit, KeyboardInterrupt:
        print(L("\n 対局を終了します。", "\n Game ended."))
    finally:
        if args.demo and USE_COLOR:
            _print("\033[?25h", end="")
        if GREEN_MAT:
            _print("\033[0m\033[K")


if __name__ == "__main__":
    main()
