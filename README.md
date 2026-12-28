# gggdtparser

全称 **General General General DateTime Parser**（通用时间解析器）。

从包含噪音的字符串文本中抽取并解析时间，支持多语言、语义时间、相对时间、时间范围与时区处理。

- 内置 93 个语言模块及常见语言代码别名
- 抽取与解析一体化，可忽略文本中的非时间内容
- 支持相对时间、星期/日期表达、民国纪年、ISO 周与序数日、表格伊斯兰历
- 支持模板、自定义正则与翻译函数扩展
- 支持时区偏移保留与目标时区转换

## 目录

- [安装](#安装)
- [快速开始](#快速开始)
- [参数说明](#参数说明)
- [常见场景](#常见场景)
- [正则字段](#正则字段)
- [支持语言](#支持语言)
- [限制与说明](#限制与说明)
- [开发与测试](#开发与测试)
- [许可](#许可)

## 安装

```bash
pip install gggdtparser
```

按 IANA 名称解析时区（如 `Asia/Shanghai`）需要 `zoneinfo`。Python 3.9+ 已内置；Windows 或旧版本环境安装时区扩展：

```bash
pip install "gggdtparser[tz]"
```

## 快速开始

```python
import datetime
import gggdtparser

text = "发布于：2022/02/02 02:02:02，来源：示例站点"
result = gggdtparser.parse(text)
print(result)  # 2022-02-02 02:02:02

matched = gggdtparser.check(
    dst_dt=result,
    check_dt=datetime.datetime(2022, 2, 2, 2, 2, 2),
)
print(matched)  # True
```

## 参数说明

`gggdtparser.parse(string_datetime, ...)` 的可用参数：

| 参数 | 默认值 | 说明 |
|:---|:---|:---|
| `string_datetime` | 必填 | 待解析文本；非字符串返回 `None` |
| `format_list` | `None` | 模板或模板列表，按 `strptime` 语法严格匹配，依次尝试 |
| `regex_list` | `None` | 自定义正则或正则列表，需使用命名分组，见[正则字段](#正则字段) |
| `langs` | `None` | 语言代码列表，如 `["en", "zh"]`；省略时启用全部语言规则 |
| `result_accurately` | `True` | 严格模式；`False` 时缺失字段由 `base_datetime` 回填 |
| `extract_accurately` | `False` | `True` 时仅使用精确正则，不加载模糊正则 |
| `max_datetime` | `None` | 最大时间；超出视为解析失败 |
| `min_datetime` | `None` | 最小时间；超出视为解析失败 |
| `base_datetime` | `None` | 相对时间与缺省回填的基准，默认为当前本地时间 |
| `translate_func` | `None` | 解析前执行的文本转换函数 |
| `timezone` | `None` | 时区处理方式，见[时区处理](#时区处理) |

返回值与错误约定：

- 成功返回 `datetime.datetime`；无法解析或超出时间边界返回 `None`
- `timezone` 参数非法时抛出 `ValueError`
- 严格模式下未解析到的字段按零值补齐（月、日缺省为 1）

## 常见场景

### 语义时间与相对时间

```python
import datetime
import gggdtparser

base = datetime.datetime(2024, 5, 10, 12, 0, 0)

gggdtparser.parse("3天前", base_datetime=base)
# 2024-05-07 00:00:00
gggdtparser.parse("今天 08:30", base_datetime=base)
# 2024-05-10 08:30:00
gggdtparser.parse("下周三", base_datetime=base)
# 2024-05-15 00:00:00
gggdtparser.parse("il y a 26 minutes", langs=["fr"], base_datetime=base)
# 2024-05-10 11:34:00
gggdtparser.parse("23分鐘前", langs=["zht"], base_datetime=base)
# 2024-05-10 11:37:00
```

### 多语言与噪音抽取

```python
import gggdtparser

gggdtparser.parse("Hoje Macau - 4 Abr 2023", langs=["pt"])
# 2023-04-04 00:00:00
gggdtparser.parse("31 март 2023", langs=["ru"])
# 2023-03-31 00:00:00
gggdtparser.parse("31 de marzo de 2023", langs=["es"])
# 2023-03-31 00:00:00
```

省略 `langs` 时解析器会尝试全部语言规则；指定语言可减少歧义并降低解析开销。

### 模板解析

```python
import gggdtparser

gggdtparser.parse("2023-02-20", format_list=["%Y-%m-%d"])
# 2023-02-20 00:00:00
```

### 自定义正则

```python
import gggdtparser

gggdtparser.parse(
    "2023-02-20",
    regex_list=[r"(?P<Y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})"],
)
# 2023-02-20 00:00:00
```

自定义正则按原样编译，如需忽略大小写可在正则中添加内联标记，如 `(?i)`。

### 自定义翻译

```python
import datetime
import gggdtparser

base = datetime.datetime(2024, 5, 10, 12, 0, 0)

gggdtparser.parse(
    "昨儿 10:30",
    translate_func=lambda text: text.replace("昨儿", "昨天"),
    base_datetime=base,
)
# 2024-05-09 10:30:00
```

`translate_func` 在模板解析与正则解析之前执行，用于预处理尚未内置的本地表达。

### 时间范围

```python
import datetime
from gggdtparser import parse_frame

parse_frame("2022年10月1日至2023年10月1日")
# (datetime.datetime(2022, 10, 1, 0, 0), datetime.datetime(2023, 10, 1, 0, 0))

parse_frame("2022年10月1日 - 2023年10月1日")
# (datetime.datetime(2022, 10, 1, 0, 0), datetime.datetime(2023, 10, 1, 0, 0))

base = datetime.datetime(2024, 5, 10, 12, 0, 0)
parse_frame(
    "10个月",
    regex_list=(None, [r"(?P<am>\d+)\s*(个)?月"]),
    base_datetime=base,
)
# (datetime.datetime(2024, 5, 10, 12, 0), datetime.datetime(2025, 3, 10, 0, 0))
```

内置分隔符依次尝试：`至`、`到`、`—`、`–`、`~`、`～`、`-`（连字符按两侧空白切分），也可通过 `seps` 指定。`langs`、`timezone` 会透传给起止时间解析。文本无法按分隔符切分时，若提供 `base_datetime`，将以它作为起始时间，并将整段文本解析为结束时间。

### 时区处理

`timezone` 支持三种取值：

- `None`（默认）：不处理时区，返回不带时区的挂钟时间
- `False`：保留文本中的时区偏移，返回带 `tzinfo` 的时间
- 目标时区：`tzinfo` 对象、IANA 名称（如 `Asia/Shanghai`）或偏移字符串（如 `+08:00`），将结果转换到目标时区

```python
import datetime
import gggdtparser

gggdtparser.parse("2022-02-02T02:02:02+08:00", timezone=False)
# 2022-02-02 02:02:02+08:00

gggdtparser.parse(
    "2022-02-02T02:02:02+08:00",
    timezone=datetime.timezone.utc,
)
# 2022-02-01 18:02:02+00:00
```

`parse_by_format` 同样支持 `timezone`，Unix 时间戳按 UTC 绝对时刻转换：

```python
import datetime
import gggdtparser

gggdtparser.parse("1700000000", timezone=datetime.timezone.utc)
# 2023-11-14 22:13:20+00:00
```

RFC822 日期与带小数秒的 ISO 时间可保留原文偏移，小数秒按微秒精度保留：

```python
import gggdtparser

gggdtparser.parse("Wed, 02 Feb 2022 14:30:20 +0530", timezone=False)
# 2022-02-02 14:30:20+05:30
gggdtparser.parse("2022-02-02T02:02:02.123+08:00", timezone=False)
# 2022-02-02 02:02:02.123000+08:00
```

### 边界与结果校验

```python
import datetime
import gggdtparser

gggdtparser.parse(
    "2022-02-02",
    max_datetime=datetime.datetime(2022, 1, 1),
)
# None

gggdtparser.check(
    dst_dt=datetime.datetime(2022, 2, 2),
    check_dt=(
        datetime.datetime(2022, 2, 1),
        datetime.datetime(2022, 2, 3),
    ),
)
# True
```

`check` 的 `check_dt` 支持单个 `datetime`（相等判断）或 `(start, end)` 闭区间。`max_datetime`、`min_datetime` 与结果比较时，naive 与 aware 混用按 UTC 处理。

## 正则字段

`regex_list` 与语言模块中的正则通过命名分组表达时间字段：

### 基础字段

| 分组 | 含义 | 示例 |
|:---|:---|:---|
| `Y` | 年 | `(?P<Y>\d{4})` |
| `mgY` | 民国年 | `(?P<mgY>\d+)` |
| `m` | 月 | `(?P<m>\d{1,2})` |
| `d` | 日 | `(?P<d>\d{1,2})` |
| `H` | 时 | `(?P<H>\d{1,2})` |
| `M` | 分 | `(?P<M>\d{1,2})` |
| `S` | 秒 | `(?P<S>\d{1,2})` |
| `f` | 秒的小数部分 | `(?P<f>\d{1,6})` |
| `apm` / `apm2` | 上午/下午标记 | `(?P<apm>am\|pm)` |
| `ts` | Unix 时间戳（10 位秒或 13 位毫秒） | `(?P<ts>\d{10})` |

### 相对偏移

| 分组 | 含义 | 示例 |
|:---|:---|:---|
| `bY` | N 年前 | `(?P<bY>\d+)\s*年\s*前` |
| `bm` | N 月前 | `(?P<bm>\d+)\s*月\s*前` |
| `ba` | N 周前 | `(?P<ba>\d+)\s*周\s*前` |
| `bd` | N 天前 | `(?P<bd>\d+)\s*天\s*前` |
| `bH` | N 小时前 | `(?P<bH>\d+)\s*小时\s*前` |
| `bM` | N 分钟前 | `(?P<bM>\d+)\s*分钟\s*前` |
| `bS` | N 秒前 | `(?P<bS>\d+)\s*秒\s*前` |
| `wY` | N 年内 | `(?P<wY>\d+)\s*年\s*内` |
| `wm` | N 月内 | `(?P<wm>\d+)\s*月\s*内` |
| `wa` | N 周内 | `(?P<wa>\d+)\s*周\s*内` |
| `wd` | N 天内 | `(?P<wd>\d+)\s*天\s*内` |
| `wH` | N 小时内 | `(?P<wH>\d+)\s*小时\s*内` |
| `wM` | N 分钟内 | `(?P<wM>\d+)\s*分钟\s*内` |
| `wS` | N 秒内 | `(?P<wS>\d+)\s*秒\s*内` |
| `aY` | N 年后 | `(?P<aY>\d+)\s*年\s*后` |
| `am` | N 月后 | `(?P<am>\d+)\s*月\s*后` |
| `aa` | N 周后 | `(?P<aa>\d+)\s*周\s*后` |
| `ad` | N 天后 | `(?P<ad>\d+)\s*天\s*后` |
| `aH` | N 小时后 | `(?P<aH>\d+)\s*小时\s*后` |
| `aM` | N 分钟后 | `(?P<aM>\d+)\s*分钟\s*后` |
| `aS` | N 秒后 | `(?P<aS>\d+)\s*秒\s*后` |

`b*` 与 `w*` 向过去平移，`a*` 向未来平移；同一文本中的多个相对偏移按各自方向累加。

### 特殊词与星期

| 分组 | 含义 | 示例 |
|:---|:---|:---|
| `sy` | 明年、去年 | `(?P<sy>明年\|去年)` |
| `sm` | 下个月、下月、上个月、上月 | `(?P<sm>下个月)` |
| `sd` | 今天、昨天、前天、明天、后天、下周、下星期、上周、上星期 | `(?P<sd>昨天)` |
| `so` | 刚刚 | `(?P<so>刚刚)` |
| `wday` | 星期值：一至日、天或 1-7 | `(?P<wday>[一二三四五六日天])` |
| `wdir` | 星期方向：上、下、上上、下下 | `(?P<wdir>上\|下)` |

## 支持语言

内置 93 个语言模块，位于 `gggdtparser/langs/`。语言代码与模块的映射见 `gggdtparser/dtconfigs.py` 的 `LANG_MAPPING`，例如：

- `pt`、`por` → `pt`
- `fr`、`fra` → `fra`
- `sv` → `sv_se`
- `zh-cn`、`zh-hans` → `zh`
- `zh-tw`、`zh-hant` → `zht`

各语言支持的格式样例见 [dtformat.md](dtformat.md)。新增语言模块时提供 `SUB_TRANSLATE`、`ACCURATE_REGEX_LIST`、`FUZZY_REGEX_LIST` 中的任意组合，并在 `LANG_MAPPING` 注册；正则分组名需在 `SUPPORTED_GROUP_KEYS` 范围内，`tests/test_config_contract.py` 会校验该契约。

## 限制与说明

- 默认返回不带时区的 `datetime`，仅当显式设置 `timezone` 时才携带 `tzinfo`
- 相对时间与缺省回填依赖 `base_datetime`，未提供时使用当前本地时间
- IANA 时区名称依赖 `zoneinfo`；Python 3.8 需要安装 `backports.zoneinfo`
- 歧义文本的候选结果按匹配字段数、时间字段数、年份字段数、匹配跨度与规则顺序择优；可通过 `langs`、`format_list`、`regex_list` 限定解析范围

## 开发与测试

```bash
pip install -r requirements-dev.txt
pytest
```

测试按关注点组织：`tests/test_standard.py`、`tests/test_relative.py`、`tests/test_timezone.py`、`tests/test_frame.py` 覆盖核心能力，`tests/test_global_*.py` 按语言组覆盖多语言场景，`tests/test_config_contract.py` 校验语言注册与正则字段契约。

## 许可

MIT License，见 [LICENSE](LICENSE)。
