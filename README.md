# KARDS 卡组代码跨版本转换器

**版本：v1.2** ｜ **作者：9527-L** ｜ **2026-12-12**

**[⬇ 下载 exe（免安装，无需 Python）](https://github.com/9527-Leu/KARDS-DeckCodeConverter/releases/download/v1.2/kards-deck-convert-9527L-v1.2.exe)** ｜ [全部版本](https://github.com/9527-Leu/KARDS-DeckCodeConverter/releases)

把 KARDS（彗星服）的卡组代码在 **4.5.6 ↔ 4.6.5** 两个版本之间互相转换，同时输出完整卡表（张数 / 费用 / 阵营 / 中文名）方便核对。

---

## 为什么需要它

卡组代码里每 **2 个字符**就是一张卡的短码（importId）。短码由客户端资产表 `deckCodeIDsTable2` 决定，而这张表的分配在版本升级时被重排过：

- 官方新卡（战火号召）插入后，**Comet DIY 卡的短码整体后移**；
- 少数官方卡也被重新分配（如 `EL → H7`、`Fg → GU`）。

结果就是：老卡组代码在新版本里会**读成别的卡**，或者被客户端**静默丢弃**。这个工具做的事是：

```
旧短码 --(4.5.6 表)--> 卡牌资产名 --(4.6.5 表)--> 新短码
```

按「卡牌身份」对齐，而不是按位置硬替换，所以卡不会被认错。

---

## 快速开始（不需要装 Python）

1. 双击 `kards-deck-convert-9527L-v1.2.exe`
2. 把游戏里导出的**整份卡组列表**直接粘进去（Ctrl+V）
3. **不用按回车** —— 停约 1.5 秒，程序自动开始

输出包含三部分：

- 转换后的新代码（可直接粘回游戏）
- 完整卡表：序号 / 张数 / 费用 / 阵营 / 中文名
- 换码明细：哪张卡从哪个码换到了哪个码

### 支持的三种输入

| 输入 | 处理方式 |
|---|---|
| 只有 `%%` 开头的代码行 | 直接按代码转换 |
| 整份卡组列表（末行带 `%%`） | 用那段代码转换，卡表用于核对 |
| 只有卡表、没有 `%%` | 按卡名反推生成 4.6.5 代码（张数不足会提示） |

卡表中间的空行、标题、`Major power:` 之类的行都不影响识别。

### 拖文件

把存着卡组列表（或只有代码那一行）的 `.txt` 拖到 exe 图标上即可。

---

## 命令行用法（装了 Python 的用户）

```bat
python kards_deck_convert_v1.2.py "%%17|2L2Q...;...;ESEt;"
python kards_deck_convert_v1.2.py --file deck.txt
python kards_deck_convert_v1.2.py --file deck.txt --codes
python kards_deck_convert_v1.2.py --reverse "%%17|...;...;37gW;"
python kards_deck_convert_v1.2.py --stdin
python kards_deck_convert_v1.2.py --about
```

| 参数 | 说明 |
|---|---|
| `--file <txt>` | 从文件读（整份卡表或只有代码行都可以） |
| `--stdin` | 从标准输入读，读到 EOF 或识别到合法代码即开始 |
| `--codes` | 额外输出逐张换码明细 |
| `--reverse` | 反向（4.6.5 → 4.5.6）；只能转已有代码，不支持卡表反推 |
| `--hq <总部>` | 补上总部（卡组代码本身不含总部） |
| `--quiet` | 只输出结果代码 |

Windows 下也可以直接双击 `convert-deck_v1.2.bat`，效果与 exe 相同（需要本机有 Python）。

---

## 卡组代码格式（备忘）

```
%%17|2L2Q343N3O3Y4zH7eYGUi0iaoTqltgu0vgwCwO;3dfVjijMmToPwI;37gW;
 │   │                                        │              │
 │   └ 卡牌段：用 ; 分成 4 组 = 分别 1/2/3/4 张，每 2 字符一张卡
 └ 国家码（17 = 德国主国 + 法国盟国）
```

- 国家码：`0` 中立、`1` 德国、`2` 英国、`3` 日本、`4` 苏联、`5` 美国、`6` 法国、`7` 意大利、`8` 波兰、`9` 芬兰、`a` 澳新
- 标准卡组 **39 张**（不含总部），张数不对会单独提示
- 闪卡在 `~` 之后，工具会原样保留

---

## 数据来源

`kards_data/` 里的映射表**不是**手工整理的，而是从客户端 pak 里提取的权威表：

| 文件 | 内容 |
|---|---|
| `importId_456.json` | 4.5.6 客户端 `deckCodeIDsTable2`：资产名 → 短码（2728 条） |
| `importId_465.json` | 4.6.5 客户端 `deckCodeIDsTable2`：资产名 → 短码（2975 条） |
| `catalogue_465.json` | 4.6.5 官方卡表（名称 / 费用 / 阵营） |
| `diy_450.json` | 4.5.0 官方 DIY 卡表 |
| `names_zh_465.json` | 从客户端 11 个 `DIY_Cards.locres` 解析出的中文名（512 条） |
| `names_extra_465.json` | 33 张新卡的补名（Daybreak / `_old` 克隆卡） |

> 官网静态 `catalogue.json` 的 importId 只到 4.5.0，且有 16 张已过期，**不能用于生成代码**；名字 → 卡的判定一律以 pak 表为准。

---

## 已知限制

- **只覆盖 4.5.6 和 4.6.5**。游戏再升级，需要重新提取 pak 表并重新打包。
- DIY 短码是**流水号**，服主每加一张卡后面的码就会整体后移。所以请用**对应版本**的表来转换。
- `_old` 是旧克隆卡、`_bal` 是影子卡：同名时工具会优先跳到转正后的卡，影子卡不影响卡组。
- 按卡名反推时，名字对不上的卡会在最后单列，**不会硬猜**。
- 反向转换（`--reverse`）得到的码在 4.5.6 里合法，但不保证与当年的原码逐字节相同。

---

## 目录结构

```
KARDS-DeckCodeConverter/
├─ kards-deck-convert-9527L-v1.2.exe     # 免安装，双击即用
├─ kards_deck_convert_v1.2.py            # 源码
├─ convert-deck_v1.2.bat                 # 有 Python 时的启动脚本
├─ 使用说明-9527L-v1.2.txt               # 面向普通用户的图文说明
├─ kards_data/                           # 从客户端 pak 提取的短码表与卡名表
└─ examples/
   ├─ 示例-v1.2-德国卡组2.txt
   └─ 示例-v1.2-日本卡组2.txt
```

## 自己重新打包 exe

```bat
pip install pyinstaller
pyinstaller --onefile --name kards-deck-convert-9527L-v1.2 ^
  --add-data "<绝对路径>\kards_data;kards_data" kards_deck_convert_v1.2.py
```

`--add-data` 必须写**绝对路径**，否则相对 spec 目录会找不到数据。

---

## 更新记录

- **v1.2**（2026-12-12）
  - 粘贴模式改为「静默约 1.5 秒自动开始」，不再靠空行判断结束 —— 修复卡表 `HQ:` 下方空行导致内容被截断的问题
  - 修复程序结束瞬间窗口闪关
  - 打包为单文件 exe，内嵌卡表，无需 Python
- **v1.1**
  - 支持整份卡组列表粘贴（自动抽取 `%%` 行）
  - 支持只有卡表时按卡名反推
  - 补齐 33 张新卡中文名，名字表改为以 pak 为准
  - 新增 `--reverse` 反向转换
- **v1.0**
  - 初版：4.5.6 → 4.6.5 短码对齐，输出卡表与换码明细

---

## 说明

本项目与 KARDS 官方、彗星服服主均无隶属关系，仅为个人在版本迁移中做的数据整理工具。卡表数据来自本地客户端文件，未内置任何游戏资源本体。

作者：**9527-L**

## 许可证

本项目采用 [MIT License](LICENSE)，可自由使用、修改、分发，保留版权声明即可。
