#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KARDS 彗星服 卡组代码跨版本转换器 (4.5.6 <-> 4.6.5)

原理
----
卡组代码里每 2 个字符是一个 importId（短码）。短码由客户端资产表
`/Game/Structs/deckCodeIDsTable2` 决定，表的内容是 (卡牌资产名 -> 短码)。
同一个卡牌资产名在两个版本里可能被分配了不同的短码，所以升级后老代码
会读成别的卡、或被客户端静默丢弃。

本工具用两版客户端 pak 里提取出的权威映射表做「资产名对齐」：
    旧码 --(旧表)--> 资产名 --(新表)--> 新码

数据文件（同目录 kards_data/）
    importId_456.json   4.5.6 客户端表:  asset_name -> code
    importId_465.json   4.6.5 客户端表:  asset_name -> code
    catalogue_465.json  官网官方卡表(用于取中文名/费用/阵营)
    diy_450.json        官网 DIY 卡表

用法
----
    python kards_deck_convert_v1.3.py "%%17|2L2Q...;...;ESEt;"
    python kards_deck_convert_v1.3.py --hq 但泽 "%%17|..."
    python kards_deck_convert_v1.3.py --reverse "%%17|...;...;37gW;"
    python kards_deck_convert_v1.3.py --file deck.txt
    python kards_deck_convert_v1.3.py --file deck.txt      # 整份卡组列表(带不带 %% 都行)

直接双击 exe 时是粘贴模式, 可以整份卡组列表粘进去:
    日本卡组 2 / Major power: Japan / Ally: Soviet / HQ: ... / 2x (1K) 光荣死亡 ...
    末行带 %%34|...;...;... 就用它转; 没有 %% 行就按卡名反推新代码。
    转完一个会问要不要再来一个, 直接粘下一份卡组即可, 输入 q / 空行退出。

v1.3 新增
    卡表标出稀有度与构筑上限: 标准 4 / 限定 3 / 特殊 2 / 精英 1, 超限单独提示
    换码明细说清「不改会读成哪张卡」, 便于确认纠正是对的
    交互模式可连续转多份卡组
"""

import argparse
import json
import os
import re
import sys
import unicodedata

# 打包成 exe 后数据被塞进临时解包目录, 所以优先认 sys._MEIPASS
if getattr(sys, "frozen", False):
    HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "kards_data")

# ---- 署名 / 防伪标识 ----
AUTHOR = "9527-L"
TOOL_NAME = "kards_deck_convert"
TOOL_VERSION = "1.3"
BUILD_DATE = "2026-12-12"


def _force_utf8_console():
    """exe 双击时控制台默认是 GBK(936), 生僻字会编码失败; 统一成 UTF-8。"""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stdin):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_force_utf8_console()

COUNTRIES = {
    "0": "Neutral", "1": "Germany", "2": "Britain", "3": "Japan",
    "4": "Soviet", "5": "USA", "6": "France", "7": "Italy",
    "8": "Poland", "9": "Finland", "a": "Anzac",
}
MULT = [1, 2, 3, 4]          # 4 个分组的倍数
DECK_SIZE = 39               # 标准张数(不含总部)

# 构筑上限: 稀有度决定同一张卡最多能带几张 (游戏规则)
RARITY_LIMIT = {"Standard": 4, "Limited": 3, "Special": 2, "Elite": 1}
RARITY_ZH = {"Standard": "标准", "Limited": "限定", "Special": "特殊", "Elite": "精英"}
VARIANT_SUFFIX = ("_old", "_bal")     # 影子卡后缀, 稀有度/名字都继承本体


def rarity_label(rarity):
    """Standard -> '标准 4'; 认不出的稀有度返回 None"""
    if rarity in RARITY_LIMIT:
        return f"{RARITY_ZH[rarity]} {RARITY_LIMIT[rarity]}"
    return None


def _dw(s):
    """字符串在等宽终端里的显示宽度(中文算 2)"""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s or "")


def _pad(s, width):
    return (s or "") + " " * max(0, width - _dw(s or ""))


def load_json(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        sys.exit(f"[错误] 缺少数据文件: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_name_table():
    """返回两个索引:
       by_key  : 资产名 -> (名字, 费用, 阵营, 稀有度)  —— DIY 表的 cardId 正好就是资产名
       by_code : 短码   -> (名字, 费用, 阵营, 稀有度)  —— 官网卡表按码对齐(可能过期, 只做兜底)
    """
    by_key, by_code = {}, {}
    # 4.6.5 新增卡的补名表(官网/旧本地化都没有), 优先级最高
    extra_path = os.path.join(DATA, "names_extra_465.json")
    if os.path.exists(extra_path):
        with open(extra_path, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if isinstance(v, dict):
                    by_key[k] = (v.get("name"), v.get("k"), v.get("f"), None)
                else:                       # 兼容旧格式(纯名字)
                    by_key[k] = (v, None, None, None)
    for fn in ("diy_450.json", "catalogue_465.json"):
        try:
            raw = load_json(fn)
        except SystemExit:
            continue
        cards = raw.get("cards", raw) if isinstance(raw, dict) else raw
        for c in cards:
            if not isinstance(c, dict):
                continue
            j = c.get("json") or {}
            title = j.get("title") or {}
            name = title.get("zh-Hans") or title.get("en-EN") or c.get("cardId")
            info = (name, j.get("kredits"), j.get("faction"), j.get("rarity"))
            cid, iid = c.get("cardId"), c.get("importId")
            # 官方卡的 cardId 是 13e_dragons 这种, 不是资产名; 但对得上就当补充
            if cid and cid not in by_key:
                by_key[cid] = info
            if iid and iid not in by_code:
                by_code[iid] = info
    return by_key, by_code


class Codec:
    def __init__(self, old_map, new_map):
        self.old = old_map      # asset_name -> code
        self.new = new_map
        self.old_code2key = {v: k for k, v in old_map.items()}
        self.new_key2code = dict(new_map)
        self.new_code2key = {v: k for k, v in new_map.items()}
        self.names_by_key, self.names_by_code = build_name_table()
        self._build_code_names()

    def _build_code_names(self):
        """建立两张「代码 -> (名, 费, 阵营, 稀有度)」表, 外加一张「名字 -> 代码」(用于反推)
           准绳是 pak 里的权威短码表; 官网表的码要先用「资产名后缀」验一遍才算数,
           因为官网表有十几张卡的码还停在旧版。
        """
        self.code2info_new, self.code2info_old = {}, {}
        # 资产名 -> 信息: 这是最可靠的一层, 码变了名字也不会变
        self.asset2info = {}
        # 官网码与 pak 表一致时才收录, 用来兜底那些只有官网数据的卡
        self.code2info_verified = {}
        best = {}
        # 1) 资产名已知的卡(DIY 为主): 代码直接来自 pak 表, 可信
        for key, info in self.names_by_key.items():
            self.asset2info.setdefault(key, info)
            code = self.new_key2code.get(key)
            if code:
                self.code2info_new.setdefault(code, info)
                nm = _norm_name(info[0])
                rank = (1 if key.endswith("_bal") else 0, 1 if key.endswith("_old") else 0)
                if nm and (nm not in best or rank < best[nm][0]):
                    best[nm] = (rank, code)
            ocode = self.old.get(key)
            if ocode:
                self.code2info_old.setdefault(ocode, info)
        self.name2code = {nm: v[1] for nm, v in best.items()}

        # 2) 官方卡: 官网表给码, 但必须能对上 pak 表里的同一个资产名
        try:
            cat = load_json("catalogue_465.json").get("cards", [])
        except SystemExit:
            cat = []
        suffix = {}
        for k in self.new_key2code:
            parts = k.split("_")
            for i in range(1, len(parts)):
                suffix.setdefault("_".join(parts[i:]), []).append(k)
        for c in cat:
            if not isinstance(c, dict):
                continue
            cid, iid = c.get("cardId"), c.get("importId")
            if not cid:
                continue
            j = c.get("json") or {}
            name = (j.get("title") or {}).get("zh-Hans")
            if not name:
                continue
            asset = None
            cands = suffix.get(cid, [])
            if len(cands) == 1:
                asset = cands[0]
            elif len(cands) > 1 and iid:
                for k in cands:                       # 多个同名尾段时, 用官网码挑
                    if self.new_key2code.get(k) == iid:
                        asset = k
                        break
            if asset is None and iid:
                a2 = self.new_code2key.get(iid)       # 官网码是对的, 只是资产名 slug 分叉
                if a2 and _slug_close(a2.split("_", 2)[-1], cid):
                    asset = a2
            if asset is None:
                continue
            code = self.new_key2code[asset]           # 码只认 pak 表, 官网表那条不用
            info = (name, j.get("kredits"), j.get("faction"), j.get("rarity"))
            self.code2info_new.setdefault(code, info)
            self.asset2info.setdefault(asset, info)
            if iid and iid == code:                  # 官网码与 pak 一致, 这条能信
                self.code2info_verified.setdefault(code, info)
            self.name2code.setdefault(_norm_name(name), code)

    def _variants(self, key):
        """资产名的等价候选: 本体 + 去掉 _old/_bal 后的本体"""
        if not key:
            return []
        out = [key]
        for suf in VARIANT_SUFFIX:
            if key.endswith(suf) and key[: -len(suf)] not in out:
                out.append(key[: -len(suf)])
        return out

    def info(self, code, table="new"):
        """按目标版本查这张卡的 (名字, 费用, 阵营, 稀有度)。

        顺序: 代码直查 -> pak 资产名 -> 影子卡剥离后缀 -> 官网已核实的码 -> 占位。
        不能直接拿官网码表兜底 —— 官网有十几张卡的 importId 还停在旧版,
        拿它兜底会把别的卡的名字贴上来 (旧版工具就吃过这个亏)。
        """
        d = self.code2info_old if table == "old" else self.code2info_new
        hit = d.get(code)
        if hit:
            return hit
        code2key = self.old_code2key if table == "old" else self.new_code2key
        for cand in self._variants(code2key.get(code)):
            got = self.asset2info.get(cand)
            if got:
                return got
        got = self.code2info_verified.get(code)
        if got:
            return got
        return self.names_by_code.get(code, (f"[{code}]", "?", "?", "?"))

    def would_read_as(self, code, reverse=False):
        """这段源版本的码, 原封不动丢进目标版本会被读成哪张卡"""
        return self.info(code, "old" if reverse else "new")

    # ---------- 卡组代码解析 ----------
    @staticmethod
    def parse(code):
        code = code.strip()
        if not code.startswith("%%"):
            raise ValueError("卡组代码必须以 %% 开头")
        parts = code[2:].split("|")
        if len(parts) < 2:
            raise ValueError("卡组代码缺少卡牌段")
        cc, body = parts[0], parts[1]
        hq = parts[2] if len(parts) > 2 else ""
        gold = ""
        if "~" in body:
            body, gold = body.split("~", 1)
        groups = body.split(";")
        groups += [""] * (4 - len(groups))
        return {"cc": cc, "groups": groups[:4], "gold": gold, "hq": hq}

    @staticmethod
    def build(cc, groups, gold="", hq=""):
        body = ";".join(groups)
        out = "%%" + cc + "|" + body
        if gold:
            out += "~" + gold
        if hq:
            out += "|" + hq
        return out

    # ---------- 转换 ----------
    def normalize_key(self, key):
        """_old 克隆: 新版若把同名卡转正, 用转正后的卡"""
        if key.endswith("_old"):
            base = key[:-4]
            if base in self.new_key2code:
                return base
        return key

    def convert(self, code, reverse=False):
        p = self.parse(code)
        src_code2key = self.new_code2key if reverse else self.old_code2key
        dst_key2code = self.old if reverse else self.new_key2code

        stats = {"unchanged": 0, "changed": [], "missing": [], "dropped": []}
        new_groups = []
        for gi, grp in enumerate(p["groups"]):
            out = []
            for i in range(0, len(grp) - 1, 2):
                c = grp[i:i + 2]
                key = src_code2key.get(c)
                if key is None:
                    stats["missing"].append(c)
                    out.append(c)          # 原样保留, 让用户看到
                    continue
                key2 = self.normalize_key(key) if not reverse else key
                noc = dst_key2code.get(key2)
                if noc is None:
                    stats["dropped"].append((c, key))
                    continue               # 目标版本没有这张卡 -> 丢弃
                if noc == c:
                    stats["unchanged"] += 1
                else:
                    stats["changed"].append((c, noc, key, gi + 1))
                out.append(noc)
            new_groups.append("".join(out))
        new_code = self.build(p["cc"], new_groups, p["gold"], p["hq"])
        return new_code, stats

    # ---------- 反向: 卡名列表 -> 卡组代码 ----------
    def build_from_list(self, main, ally, hq, items, reverse=False):
        """按卡名列表拼出 4.6.5 代码。
           返回 (code, 提示列表, 匹配不上的名字列表)
        """
        if reverse:
            return None, ["--reverse 只能转已有代码, 不能按卡名反推 4.5.6 代码"], \
                   [(n, nm) for n, nm, _ in items]
        fac_pref = {main, ally}
        notes, unresolved = [], []
        counts, order = {}, []
        for n, name, cost in items:
            code = self.name2code.get(_norm_name(name))
            if not code:
                unresolved.append((n, name))
                continue
            info = self.code2info_new.get(code) or (None, None, None)
            if cost is not None and info[1] is not None and info[1] != cost:
                notes.append(f"{name}: 列表写 {cost}K, 卡表是 {info[1]}K")
            if info[2] and info[2] not in fac_pref and info[2] != "Neutral":
                notes.append(f"{name}: 阵营是 {info[2]}, 不在 {main}/{ally} 里")
            if code not in counts:
                counts[code] = 0
                order.append(code)
            counts[code] += n
        groups = [""] * 4
        for code in order:
            n = counts[code]
            if n > 4:
                notes.append(f"{self.code2info_new.get(code, (code,))[0]} 共 {n} 张, 单组最多 4 张, 已截断")
                n = 4
            groups[n - 1] += code
        cc = (_FACTION_LOWER.get(main.strip().lower(), "?")
              + _FACTION_LOWER.get(ally.strip().lower(), "?"))
        return Codec.build(cc, groups), notes, unresolved

    # ---------- 渲染 ----------
    def describe(self, code, table="new"):
        p = self.parse(code)
        cc = p["cc"]
        main = COUNTRIES.get(cc[0], "?")
        ally = COUNTRIES.get(cc[1], "?")
        rows = []
        total = 0
        for gi, grp in enumerate(p["groups"]):
            for i in range(0, len(grp) - 1, 2):
                c = grp[i:i + 2]
                m = MULT[gi]
                total += m
                name, k, fac, rar = self.info(c, table)
                rows.append({"code": c, "n": m, "kredits": k, "faction": fac,
                             "rarity": rar, "name": name})
        return main, ally, rows, total


def sort_rows(rows):
    def kf(r):
        k = r["kredits"]
        return (k if isinstance(k, int) else 99, r["name"])
    return sorted(rows, key=kf)


def render(rows, main, ally, hq, show_codes=False, show_rarity=True):
    """卡表: 张数 (费用K) 卡名   稀有度 上限   [短码]   ! = 超限"""
    name_w = max([_dw(r["name"]) for r in rows] + [0])
    lab_w = 5                                  # "标准 4" 正好 5 格

    def line(r):
        k = r["kredits"]
        s = f"{r['n']}x ({k if isinstance(k, int) else '?'}K) {_pad(r['name'], name_w)}"
        if show_rarity:
            lab = rarity_label(r.get("rarity"))
            s += "  " + _pad(lab or "?", lab_w)
        if show_codes:
            s += f"  [{r['code']}]"
        lim = RARITY_LIMIT.get(r.get("rarity"))
        if lim and r["n"] > lim:
            s += "  !"
        return s.rstrip()

    lines = [f"Major power: {main}", f"Ally: {ally}"]
    if hq:
        lines.append(f"HQ: {hq}")
    for fac in (main, ally):
        sub = [r for r in rows if r["faction"] == fac]
        if not sub:
            continue
        lines.append(f"{fac}:")
        for r in sort_rows(sub):
            lines.append(line(r))
    other = [r for r in rows if r["faction"] not in (main, ally)]
    if other:
        lines.append("Other:")
        for r in sort_rows(other):
            lines.append(line(r))
    return "\n".join(lines)


def over_limit(rows):
    """超出构筑上限的卡: [(行, 上限)]"""
    out = []
    for r in rows:
        lim = RARITY_LIMIT.get(r.get("rarity"))
        if lim and r["n"] > lim:
            out.append((r, lim))
    return out


# ---------------- 输入: 整份卡组列表也能吃 ----------------

FACTION_TO_DIGIT = {v: k for k, v in COUNTRIES.items()}          # "Japan" -> "3"
_FACTION_LOWER = {k.lower(): v for k, v in FACTION_TO_DIGIT.items()}


def _lev(a, b):
    """编辑距离(短字符串够用)"""
    if a == b:
        return 0
    if not a or not b:
        return len(a) or len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _slug_close(a, b):
    """资产名尾段 和 官网 cardId 是不是同一张卡(容忍 on_the_ascend / on_the_ascent 这种拼写差)"""
    a = a.replace("_", "").lower()
    b = b.replace("_", "").lower()
    if a == b or a.startswith(b) or b.startswith(a):
        return True
    return len(a) >= 6 and len(b) >= 6 and _lev(a, b) <= 2


def _norm_name(s):
    """卡名归一化: 去空白/全角括号/尾部标点, 让不同来源的名字能对上"""
    if not s:
        return ""
    s = s.replace("（", "(").replace("）", ")").replace("×", "x").replace("\u3000", "")
    s = re.sub(r"\s+", "", s)
    s = s.strip(" ,.;:，。；：、").lower()
    return s


def extract_code(text):
    """从任意粘贴内容里揪出卡组代码。
       整份卡组列表贴进来也行 —— %% 那行一般就在最底下。
    """
    if not text:
        return None
    for raw in text.splitlines():
        s = raw.strip().strip('"').strip("'").strip()
        i = s.find("%%")
        if i < 0:
            continue
        cand = s[i:]
        for end in range(len(cand), 3, -1):          # 尾部可能粘了别的东西, 逐步截短
            piece = cand[:end].strip()
            if not piece.startswith("%%") or "|" not in piece:
                continue
            try:
                p = Codec.parse(piece)
            except ValueError:
                continue
            body = ";".join(p["groups"])
            if all(len(g) % 2 == 0 for g in body.split(";")):
                return piece
    return None


def parse_deck_list(text):
    """解析游戏导出的卡组列表, 返回 (main, ally, hq, [(张数, 名字, 费用)])"""
    main = ally = hq = ""
    items = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or "%%" in s:
            continue
        m = re.match(r"(?i)^major\s*power\s*[:：]\s*(.+)$", s)
        if m:
            main = m.group(1).strip()
            continue
        m = re.match(r"(?i)^ally\s*[:：]\s*(.+)$", s)
        if m:
            ally = m.group(1).strip()
            continue
        m = re.match(r"(?i)^hq\s*[:：]\s*(.+)$", s)
        if m:
            hq = m.group(1).strip()
            continue
        m = re.match(r"^(\d+)\s*[xX×]\s*[(（]\s*(\d+)\s*K\s*[)）]\s*(.+)$", s)
        if m:
            items.append((int(m.group(1)), m.group(3).strip(), int(m.group(2))))
            continue
        m = re.match(r"^(\d+)\s*[xX×]\s*(.+)$", s)
        if m:
            items.append((int(m.group(1)), m.group(2).strip(), None))
    return main, ally, hq, items


def _read_console_paste(idle=1.5, total=300.0):
    """Windows 控制台专用: 自己逐行读, 粘贴停下来 idle 秒就收工。

    不能用「空行 = 结束」判断 —— 游戏导出的卡表在总部下面本来就有一行空行,
    旧逻辑会在那儿直接截断, 只看到 Major power / Ally / HQ 三行表头,
    后面的卡表和 %% 代码全丢, 于是报「没读到卡组代码, 也没读到卡表」。
    """
    import msvcrt
    import time

    lines = []
    t0 = time.time()
    while time.time() - t0 < total:
        buf = []
        while True:                                  # 阻塞读一行, 回显自己来
            ch = msvcrt.getwch()
            if ch == "\x03":                         # Ctrl+C
                raise KeyboardInterrupt
            if ch == "\x1a":                         # Ctrl+Z = 结束输入
                print()
                return "\n".join(lines)
            if ch in ("\r", "\n"):
                print()
                break
            if ch == "\x08":                         # 退格
                if buf:
                    buf.pop()
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
                continue
            if ch in ("\x00", "\xe0"):               # 方向键之类的两字节功能键
                msvcrt.getwch()
                continue
            buf.append(ch)
            sys.stdout.write(ch)
            sys.stdout.flush()
        lines.append("".join(buf))
        if extract_code("\n".join(lines)):           # 已经拿到代码, 立刻开工
            return "\n".join(lines)
        deadline = time.time() + idle                # 空闲判定: 没新按键就收工
        while time.time() < deadline:
            if msvcrt.kbhit():
                break
            time.sleep(0.03)
        else:
            return "\n".join(lines)
    return "\n".join(lines)


def collect_stdin():
    """读整段输入。
       管道/重定向: 读到 EOF;
       交互控制台(Windows): 等到粘贴静默结束, 不依赖空行;
       其他系统: 退回到「空行结束」。
    """
    if not sys.stdin.isatty():
        return sys.stdin.read()
    if sys.platform == "win32":
        return _read_console_paste()
    lines = []
    while True:
        try:
            line = input()
        except (EOFError, KeyboardInterrupt):
            break
        if "%%" in line:
            lines.append(line)
            if extract_code("\n".join(lines)):
                break
            continue
        if not line.strip():
            # 表头后面常跟空行, 只有已经读到卡表行时才当结束
            if parse_deck_list("\n".join(lines))[3]:
                break
            continue
        lines.append(line)
    return "\n".join(lines)

def _retry_paste(text, fname):
    """一份输入啥也没认出来时, 给一次重粘机会"""
    got = [x for x in text.splitlines() if x.strip()]
    print()
    print(f"  !! 只读到 {len(got)} 行，里面既没有 %% 代码，也没认出卡表行。")
    if got:
        print(f"     读到的最后一行是：{got[-1][:40]}")
    if fname:
        print(f"     检查一下 {fname} 里的内容。")
        return text
    print("     再粘一次试试（直接回车 / Ctrl+Z 退出）。")
    again = collect_stdin()
    return again if (extract_code(again) or parse_deck_list(again)[3]) else text


def _handle(a, text, code):
    """处理一份输入并打印结果。返回 False 表示这份没转成。"""
    if not code:
        code = extract_code(text)

    old_map = load_json("importId_456.json")
    new_map = load_json("importId_465.json")
    c = Codec(old_map, new_map)

    build_notes, unresolved = [], []
    main_l, ally_l, hq_l, items = ("", "", "", [])
    if text:
        main_l, ally_l, hq_l, items = parse_deck_list(text)

    if code:
        try:
            new_code, stats = c.convert(code, reverse=a.reverse)
        except ValueError as e:
            print(f"[错误] {e}")
            print("       这行看起来不是卡组代码，形如 %%17|2L2Q...;...;ESEt;")
            return False
        if a.quiet:
            print(new_code)
            return True
        src = "4.6.5" if a.reverse else "4.5.6"
        dst = "4.5.6" if a.reverse else "4.6.5"
    else:
        if not items:
            print("[错误] 没读到卡组代码，也没认出卡表行（形如 2x (1K) 光荣死亡）")
            return False
        new_code, build_notes, unresolved = c.build_from_list(
            main_l, ally_l, hq_l, items, reverse=a.reverse)
        if not new_code:
            print("[错误] " + (build_notes[0] if build_notes else "无法按卡名反推代码"))
            return False
        stats = None
        if a.quiet:
            print(new_code)
            return True
        src = dst = "4.6.5" if not a.reverse else "4.5.6"

    # ---------- 输出 ----------
    table = "old" if a.reverse else "new"
    main_f, ally_f, rows, total = c.describe(new_code, table)
    if code:
        print(f"===== {src} -> {dst} =====")
        print(f"原代码: {code}")
        print(f"新代码: {new_code}")
    else:
        print(f"===== 按卡表补齐 {dst} 代码 =====")
        print(f"新代码: {new_code}")
        if main_l:
            tags = f"{main_l} / {ally_l}" + (f"   HQ {hq_l}" if hq_l else "")
            print(f"识别: {tags}")
        print(f"卡表 {len(items)} 条, 共 {sum(n for n, _, _ in items)} 张")
    print()
    print(render(rows, main_f, ally_f, a.hq or hq_l, a.codes))
    print()
    print(f"--- 校验: 共 {total} 张 (标准 {DECK_SIZE}, 不含总部) ---")
    if total != DECK_SIZE:
        print(f"!! 张数不是 {DECK_SIZE}, 差 {DECK_SIZE - total:+d} 张")

    over = over_limit(rows)
    if over:
        print()
        print(f"!! 稀有度超限 {len(over)} 处"
              "（构筑规则: 标准 4 / 限定 3 / 特殊 2 / 精英 1）")
        for r, lim in over:
            print(f"   {r['n']}x  {r['name']}   是{RARITY_ZH[r['rarity']]}卡，"
                  f"最多 {lim} 张，应减 {r['n'] - lim} 张")

    if code:
        print(f"未变 {stats['unchanged']} 张, 换码 {len(stats['changed'])} 张")
        if stats["changed"]:
            print("\n换码明细（旧码 -> 新码）：")
            pairs = []
            for old, new, key, g in stats["changed"]:
                name = c.info(new, table)[0]
                wrong = c.would_read_as(old, reverse=a.reverse)[0]
                pairs.append((old, new, name, wrong))
            w = max(_dw(x[2]) for x in pairs)
            for old, new, name, wrong in pairs:
                tail = "" if wrong == name else f"  <- 不改会读成: {wrong}"
                print(f"  {old} -> {new}   {_pad(name, w)}{tail}")
        if stats["dropped"]:
            print("\n目标版本已移除(需替换):")
            for old, key in stats["dropped"]:
                print(f"  {old}  {key}")
        if stats["missing"]:
            print("\n无法识别的旧码:")
            print("  " + " ".join(stats["missing"]))
    if build_notes:
        print("\n提示:")
        for s in build_notes:
            print("  " + s)
    if unresolved:
        print("\n卡表里这些名字在目标版本表里没对上(旧名或手误):")
        for n, name in unresolved:
            print(f"  {n}x {name}")

    # 方向自检: 短码是两版共用的一套字母, 喂错方向不会报错, 只会转出别国卡
    if code:
        stray = [r for r in rows if r["faction"] not in (main_f, ally_f, "Neutral", None)]
        if stray:
            hint = "去掉 --reverse" if a.reverse else "加上 --reverse"
            print(f"\n!! 疑似方向选错: {len(stray)} 张卡不属于 {main_f}/{ally_f} "
                  f"({', '.join(r['name'] for r in stray[:4])})")
            print(f"   如果这段代码本来就是 {'4.6.5' if a.reverse else '4.5.6'} 的, "
                  f"请试试 {hint} 再跑一次")

    print(f"\n—— {TOOL_NAME} v{TOOL_VERSION}  by {AUTHOR} ——")
    return True


def _interactive_inputs():
    """交互模式下反复产出输入; 用户回车 / q / Ctrl+Z 就结束。

    用生成器而不是在主流程里写 while+break: 主流程只负责 for-each,
    「读下一份 / 什么时候停」这些细节都收在这一个地方。
    """
    print("=" * 58)
    print("  KARDS 卡组代码跨版本转换   4.5.6 <-> 4.6.5")
    print(f"  v{TOOL_VERSION}   by {AUTHOR}")
    print("=" * 58)
    print()
    print("  把整份卡组列表直接粘进来（末行带 %% 的那份最好）。")
    print("  只粘代码那一行也行。粘完不用按回车，停一下就会自动开始。")
    print()
    n = 0
    while True:
        if n:
            print()
            print("  ── 继续: 直接粘下一份卡组   退出: 回车 ──")
            print()
        text = collect_stdin()
        core = text.strip()
        if not core or core.lower() in ("q", "quit", "exit"):
            return
        yield text
        n += 1


def _run():
    ap = argparse.ArgumentParser(description="KARDS 卡组代码跨版本转换 (4.5.6 <-> 4.6.5)")
    ap.add_argument("code", nargs="?", help="卡组代码")
    ap.add_argument("--file", help="从文本文件读取(自动找 %% 开头那行)")
    ap.add_argument("--reverse", action="store_true", help="4.6.5 -> 4.5.6")
    ap.add_argument("--hq", default="", help="总部名(可选)")
    ap.add_argument("--quiet", action="store_true", help="只输出最终代码")
    ap.add_argument("--codes", action="store_true", help="卡表里同时显示每张卡的短码")
    ap.add_argument("--stdin", action="store_true",
                    help="从标准输入读(给 .bat 双击用, 绕开 cmd 把 | 当管道)")
    ap.add_argument("--about", action="store_true", help="显示作者/版本信息")
    a = ap.parse_args()

    if a.about:
        print(f"{TOOL_NAME}  v{TOOL_VERSION}   build {BUILD_DATE}")
        print(f"author: {AUTHOR}")
        print("KARDS 卡组代码跨版本转换 4.5.6 <-> 4.6.5（彗星服）")
        print("卡表标注稀有度与构筑上限；换码明细说明不改会读成哪张卡")
        return

    code = a.code
    if code and not a.file and not a.stdin and os.path.isfile(code):
        # 把 .txt 拖到 exe 上: 参数是文件路径, 当成 --file
        a.file, code = code, None
        a.codes = True

    # ---- 单次模式: 给了代码 / 文件 / 管道, 处理完就结束 ----
    if a.file or a.stdin or code or not sys.stdin.isatty():
        text = ""
        if a.file:
            with open(a.file, encoding="utf-8", errors="replace") as f:
                text = f.read()
        elif not code:
            text = sys.stdin.read()
        if text and not code and not extract_code(text) and not parse_deck_list(text)[3]:
            text = _retry_paste(text, a.file)
        _handle(a, text, code)
        return

    # ---- 交互模式: 转完一份可以接着粘下一份 ----
    a.codes = True
    for text in _interactive_inputs():
        if not extract_code(text) and not parse_deck_list(text)[3]:
            text = _retry_paste(text, None)
        _handle(a, text, None)


def _pause():
    """结束时停住窗口。用控制台按键读, 避免粘贴残留的换行被当成「回车」直接关窗。"""
    if sys.platform == "win32" and sys.stdin.isatty():
        try:
            import msvcrt
            while msvcrt.kbhit():          # 吃掉粘贴剩下的换行/字符
                msvcrt.getwch()
            print("按任意键关闭窗口…")
            msvcrt.getwch()
            return
        except Exception:
            pass
    try:
        print()
        input("按回车关闭窗口…")
    except (EOFError, KeyboardInterrupt):
        pass


def main():
    """无参数(双击 exe)或拖入文件时进交互模式, 结束时停住窗口等按键。"""
    argv = sys.argv[1:]
    interactive = ((not argv) or (len(argv) == 1 and os.path.isfile(argv[0]))) \
        and sys.stdin.isatty()
    try:
        _run()
    finally:
        if interactive:
            _pause()


if __name__ == "__main__":
    main()
