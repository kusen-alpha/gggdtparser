#!/usr/bin/env python
# -*- coding:utf-8 -*-
# author: kusen
# email: 1194542196@qq.com
# date: 2023/11/23


__all__ = ['parse']

import re

from . import dtparser

SEPS = (
    '至',
    '到',
    '—',
    '–',
    '~',
    '～',
    '-',
)


def _parse(s, sep, start_format_list, end_format_list, start_regex_list,
           end_regex_list, base_datetime, langs=None, timezone=None):
    start, end = None, None
    parts = s.split(sep)
    if len(parts) != 2 and sep == '-':
        dashed_parts = re.split(r'\s+-\s+', s)
        if len(dashed_parts) == 2:
            parts = dashed_parts
    if len(parts) != 2:
        if base_datetime:
            start = base_datetime
            end = dtparser.parse(
                s, end_format_list, end_regex_list,
                base_datetime=base_datetime, langs=langs, timezone=timezone)
        return start, end
    left, right = parts
    if left:
        start = dtparser.parse(
            left, start_format_list, start_regex_list,
            base_datetime=base_datetime, langs=langs, timezone=timezone)
    elif base_datetime:
        start = base_datetime
    if right:
        end = dtparser.parse(
            right, end_format_list, end_regex_list,
            base_datetime=base_datetime, langs=langs, timezone=timezone)
    return start, end


def parse(s, seps=None, format_list=None, regex_list=None,
          base_datetime=None, langs=None, timezone=None):
    """
    解析时间范围，返回 (start, end)。

    :param s: 待解析文本，如 "2022年10月1日至2023年10月1日"
    :param seps: 自定义范围分隔符，依次尝试；未命中时再尝试内置分隔符
    :param format_list: (start_formats, end_formats) 起止时间模板
    :param regex_list: (start_regexes, end_regexes) 起止时间正则
    :param base_datetime: 起始时间缺省值；文本无法切分时作为 start，
        并把整段文本解析为 end
    :param langs: 语言列表，透传给单条时间解析
    :param timezone: None 不处理；False 保留原文偏移；tzinfo/时区串转换为目标时区
    :return: (start, end)，任一侧无法解析时为 None
    """
    if not isinstance(s, str) or not s:
        return None, None
    if not seps:
        seps = []
    if format_list:
        try:
            start_format_list, end_format_list = format_list
        except (TypeError, ValueError):
            start_format_list = end_format_list = None
    else:
        start_format_list = end_format_list = None

    if regex_list:
        try:
            start_regex_list, end_regex_list = regex_list
        except (TypeError, ValueError):
            if isinstance(regex_list, (tuple, list)) and len(regex_list) == 1:
                start_regex_list = end_regex_list = regex_list[0]
            else:
                start_regex_list = end_regex_list = None
    else:
        start_regex_list = end_regex_list = None
    for sep in seps:
        start, end = _parse(
            s, sep, start_format_list, end_format_list,
            start_regex_list, end_regex_list, base_datetime,
            langs=langs, timezone=timezone)
        if any([start, end]):
            return start, end
    for sep in SEPS:
        start, end = _parse(
            s, sep, start_format_list, end_format_list,
            start_regex_list, end_regex_list, base_datetime,
            langs=langs, timezone=timezone)
        if start and end:
            return start, end
    return None, None


if __name__ == '__main__':
    print(parse('2022年10月1日至2023年10月1日',))
