"""员工登录用户名的生成。

替代原先 app/routes/userInfo.py 里 175 行硬编码的 chinese_to_pinyin() —— 那个字典
里 '王'、'李' 等键重复出现 6 次以上，未收录的字被静默丢弃（append('')），于是
'欧阳诺一' 这类名字可能生成出空串或纯数字的用户名。

pypinyin 是可选依赖：装了就生成拼音用户名，没装则退化成 emp{id}，不会因为缺包
导致整个服务起不来。
"""

import re
from typing import Callable

NON_ASCII_WORD_RE = re.compile(r"[^a-z0-9]")

try:
    from pypinyin import Style, lazy_pinyin

    HAS_PYPINYIN = True
except ImportError:  # pragma: no cover - 取决于部署环境是否装了 pypinyin
    HAS_PYPINYIN = False


def to_pinyin_username(name: str) -> str:
    """把姓名转成小写无声调拼音，非中文字符按原样保留（去掉符号）。

    没装 pypinyin 时只保留其中的 ASCII 字母数字，中文名会得到空串，由
    build_unique_username() 兜底成 emp{id}。

    >>> to_pinyin_username("Li Ming")
    'liming'
    """
    if not name:
        return ""
    if HAS_PYPINYIN:
        syllables = lazy_pinyin(name.strip(), style=Style.NORMAL, errors=lambda chars: chars)
        raw = "".join(syllables)
    else:
        raw = name.strip()
    return NON_ASCII_WORD_RE.sub("", raw.lower())


def build_unique_username(name: str, fallback_seed: int, exists: Callable[[str], bool]) -> str:
    """生成一个库里不存在的用户名。

    Args:
        name: 员工姓名
        fallback_seed: 拼音转换结果为空时的兜底种子（用员工 id）
        exists: 判断用户名是否已被占用

    原实现遇到重名会静默跳过建账号，却照样在响应里返回 username 和初始密码，
    等于告诉调用方账号建好了。这里改成加数字后缀直到不冲突。
    """
    base = to_pinyin_username(name)
    if not base or base.isdigit():
        base = f"emp{fallback_seed}"
    base = base[:40]  # 留出后缀空间，users.username 是 varchar(50)

    if not exists(base):
        return base

    for suffix in range(1, 1000):
        candidate = f"{base}{suffix}"
        if not exists(candidate):
            return candidate

    # 理论上到不了这里；真到了就用 id 兜底，它天然唯一
    return f"emp{fallback_seed}"
