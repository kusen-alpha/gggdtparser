#!/usr/bin/env python
# -*- coding:utf-8 -*-
# author: kusen
# email: 1194542196@qq.com
# date: 2023/3/24

import re
import functools
import logging
import calendar
import datetime

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python 3.8 without backports.zoneinfo
    try:
        from backports.zoneinfo import (
            ZoneInfo,
            ZoneInfoNotFoundError,
        )
    except ImportError:
        ZoneInfo = None
        ZoneInfoNotFoundError = ValueError

from gggdtparser.utils import s2dt
from . import dtconfigs


_FULLWIDTH_TRANSLATE = {
    chr(code): chr(code - 0xFEE0)
    for code in range(0xFF01, 0xFF5F)
}
_FULLWIDTH_TRANSLATE.update({
    '\u2212': '-',  # minus sign
    '\u2010': '-',  # hyphen
    '\u2011': '-',
    '\u2012': '-',
    '\u2013': '-',  # en dash
    '\u2014': '-',  # em dash
    '\u2015': '-',
    '\u3000': ' ',
})
_FULLWIDTH_TRANSLATE = str.maketrans(_FULLWIDTH_TRANSLATE)

_NO_TRANSLATION_TOKEN_REGEX = re.compile(
    r'(?i)(?<=\d)T(?=\d)|\b(?:am|pm)\b|\b(?:z|utc|gmt)\b')
_OFFSET_TEXT_REGEX = re.compile(
    r'[ \t]*(?P<zone>Z|UTC|GMT|[+-]\d{2}:?\d{2})(?=\s|[^\w]|$)',
    re.I)


def _timezone_from_text(zone_text):
    upper = zone_text.upper()
    if upper in ('Z', 'UTC', 'GMT'):
        return datetime.timezone.utc
    digits = zone_text[1:].replace(':', '')
    if len(digits) != 4:
        raise ValueError('时区偏移格式不正确: %s' % zone_text)
    hours = int(digits[:2])
    minutes = int(digits[2:])
    if hours > 23 or minutes > 59:
        raise ValueError('时区偏移超出范围: %s' % zone_text)
    sign = 1 if zone_text[0] == '+' else -1
    return datetime.timezone(
        sign * datetime.timedelta(hours=hours, minutes=minutes))


def _fraction_to_microseconds(fraction):
    if not fraction:
        return 0
    digits = fraction[:6]
    return int(digits) * 10 ** (6 - len(digits))


def _resolve_timezone(timezone):
    if isinstance(timezone, datetime.tzinfo):
        return timezone
    if isinstance(timezone, str):
        if '/' in timezone:
            if ZoneInfo is None:
                raise ValueError(
                    'IANA 时区解析需要 zoneinfo（Python 3.9+）'
                    '或 backports.zoneinfo 包')
            try:
                return ZoneInfo(timezone)
            except ZoneInfoNotFoundError:
                raise ValueError('未知的 IANA 时区: %s' % timezone)
        return _timezone_from_text(timezone)
    raise ValueError(
        'timezone 参数仅支持 tzinfo、IANA 时区名'
        '或时区偏移字符串，如 Asia/Shanghai、UTC、+08:00')


def _apply_datetime_timezone(dt, timezone):
    if timezone is None or timezone is False:
        return dt
    target = _resolve_timezone(timezone)
    if dt.tzinfo is not None:
        return dt.astimezone(target)
    return dt.replace(tzinfo=target)


def _detect_zone_text(text, span):
    match = _OFFSET_TEXT_REGEX.match(text, span[1])
    if not match:
        return None
    return match.group('zone')


def _apply_text_timezone(dt, text, span, timezone):
    if timezone is None:
        return dt
    zone_text = _detect_zone_text(text, span)
    if timezone is False:
        if zone_text is None:
            return dt
        return dt.replace(tzinfo=_timezone_from_text(zone_text))
    target = _resolve_timezone(timezone)
    if zone_text is not None:
        return dt.replace(
            tzinfo=_timezone_from_text(zone_text)).astimezone(target)
    if dt.tzinfo is not None:
        return dt.astimezone(target)
    return dt.replace(tzinfo=target)


class _TimeBoundsError(Exception):
    """解析结果越界，对外统一表现为解析失败（返回 None）。"""


def _check_datetime_bounds(dt, max_datetime, min_datetime):
    """边界校验，naive 与 aware 混用时按 UTC 比较。"""
    if max_datetime is None and min_datetime is None:
        return
    compare_dt = dt
    if dt.tzinfo is None:
        compare_dt = dt.replace(tzinfo=datetime.timezone.utc)
    if max_datetime is not None:
        compare_max = max_datetime
        if compare_max.tzinfo is None:
            compare_max = compare_max.replace(tzinfo=datetime.timezone.utc)
        if compare_dt > compare_max:
            raise _TimeBoundsError('解析时间超出最大时间')
    if min_datetime is not None:
        compare_min = min_datetime
        if compare_min.tzinfo is None:
            compare_min = compare_min.replace(tzinfo=datetime.timezone.utc)
        if compare_dt < compare_min:
            raise _TimeBoundsError('解析时间超出最小时间')


def _needs_language_translation(string_datetime):
    """纯数字/分隔符和 ISO 约定字符不需要多语言翻译。"""
    return bool(re.search(
        r'[^\x00-\x7F]|[A-Za-z]',
        _NO_TRANSLATION_TOKEN_REGEX.sub('', string_datetime)))


@functools.lru_cache(maxsize=4096)
def _translate_cached(string_datetime, langs):
    if not langs and not _needs_language_translation(string_datetime):
        return string_datetime
    if not langs:
        for _lang, sub_list in dtconfigs.get_all_lang_sub_translates():
            for sub in sub_list:
                string_datetime = sub[0].sub(sub[1], string_datetime)
        return string_datetime
    for lang in langs:
        _sub_translate = dtconfigs.get_lang_sub_translate(lang)
        for sub in _sub_translate:
            string_datetime = sub[0].sub(sub[1], string_datetime)
    for sub in dtconfigs.get_lang_sub_translate('default'):
        string_datetime = sub[0].sub(sub[1], string_datetime)
    return string_datetime


class StringDateTimeLanguageHandler(object):

    @classmethod
    def handle(cls, string_datetime, langs):
        """
        按语言顺序对文本做替换预处理（含 default 规则），结果带缓存。
        :param string_datetime: 原始时间文本
        :param langs: 已映射的规范语言模块名列表
        :return: 替换后的文本
        """
        return _translate_cached(string_datetime, tuple(langs or ()))


# 引擎认识的全部正则命名分组；语言模块的正则只能使用这些字段名。
SUPPORTED_GROUP_KEYS = frozenset((
    'Y', 'mgY', 'm', 'd', 'H', 'M', 'S', 'f',
    'sd', 'so', 'sy', 'sm', 'wday', 'wdir',
    'bY', 'bm', 'bd', 'bH', 'bM', 'bS', 'ba',
    'wY', 'wm', 'wd', 'wH', 'wM', 'wS', 'wa',
    'aY', 'am', 'ad', 'aH', 'aM', 'aS', 'aa',
    'apm', 'apm2', 'ts',
))


class StringDateTimeRegexParser(object):
    """基于正则命名分组抽取并解析时间文本的引擎。"""
    # 默认时间顺序
    DEFAULT_DATETIME_SEQ = ['year', 'month', 'day', 'hour', 'minute', 'second']

    @classmethod
    def parse(cls, string_datetime, regex_list=None, langs=None,
              result_accurately=True, extract_accurately=False,
              max_datetime=None, min_datetime=None, base_datetime=None,
              timezone=None):
        """
        通过正则对文本的时间进行抽取和解析
        :param string_datetime: 文本时间
        :param regex_list: 正则列表
        :param langs: 语言
        :param result_accurately: 是否遵循严格判断
        :param extract_accurately: 是否只进行精确抽取
        :param max_datetime: 最大时间，超过解析失败
        :param min_datetime: 最小时间，超过解析失败
        :param base_datetime: 相对时间计算的基准时间
        :param timezone: False 保留原文偏移；tzinfo/时区串则转换到目标时区
        :return:
        """
        if timezone is not None and timezone is not False:
            _resolve_timezone(timezone)
        if not isinstance(string_datetime, str):
            return None
        if not string_datetime:
            return
        string_datetime = cls.clear_string_datetime(string_datetime)
        if not langs:
            langs = []
        _langs = []
        for lang in langs:
            lang_lower = lang.lower()
            mapped_lang = dtconfigs.LANG_MAPPING.get(lang_lower)
            if mapped_lang is None and '-' in lang_lower:
                mapped_lang = dtconfigs.LANG_MAPPING.get(
                    lang_lower.split('-', 1)[0])
            if mapped_lang is None:
                logging.error("语言:%s设置有误" % lang)
                return
            _langs.append(mapped_lang)
        langs = _langs
        if not regex_list:
            regex_list = []
        if isinstance(regex_list, str):
            regex_list = [regex_list, ]
        string_datetime = StringDateTimeLanguageHandler.handle(
            string_datetime, langs)
        if regex_list:
            compiled_regex_list = []
            for regex in regex_list:
                try:
                    compiled_regex_list.append(re.compile(regex))
                except (re.error, TypeError, ValueError):
                    continue
            regex_list = compiled_regex_list
            result = cls.match_and_parse(
                string_datetime, regex_list, result_accurately,
                max_datetime, min_datetime, base_datetime, timezone)
            if result:
                return result
        regex_list = cls.get_default_regex_list(langs, extract_accurately)
        result = cls.match_and_parse(
            string_datetime, regex_list,
            result_accurately, max_datetime, min_datetime, base_datetime,
            timezone)
        if result:
            return result

    @classmethod
    def clear_string_datetime(cls, string_datetime):
        string_datetime = string_datetime.translate(_FULLWIDTH_TRANSLATE)
        for regex in dtconfigs.STRING_DATETIME_CLEAR_REGEX:
            string_datetime = regex.sub(' ', string_datetime)
        return string_datetime

    @classmethod
    def get_default_regex_list(cls, langs, extract_accurately):
        return cls._get_cached_default_regex_list(
            tuple(langs or ()), bool(extract_accurately))

    @staticmethod
    @functools.lru_cache(maxsize=128)
    def _get_cached_default_regex_list(langs, extract_accurately):
        regex_list = []
        if langs:
            regex_list.extend(
                dtconfigs.LANG_ACCURATE_REGEX_LIST.get('default') or [])
            for lang in langs:
                regex_list.extend(
                    dtconfigs.LANG_ACCURATE_REGEX_LIST.get(lang) or [])
            regex_list.extend(
                dtconfigs.LANG_FUZZY_REGEX_LIST.get('default') or [])
            if not extract_accurately:
                for lang in langs:
                    regex_list.extend(
                        dtconfigs.LANG_FUZZY_REGEX_LIST.get(lang) or [])
            return tuple(regex_list)
        for value in dtconfigs.LANG_ACCURATE_REGEX_LIST.values():
            regex_list.extend(value or [])
        if not extract_accurately:
            for value in dtconfigs.LANG_FUZZY_REGEX_LIST.values():
                regex_list.extend(value or [])
        return tuple(regex_list)

    @classmethod
    def match_and_parse(cls, string_datetime, regex_list,
                        result_accurately, max_datetime,
                        min_datetime, base_datetime, timezone=None):
        valid_results = []
        failed_spans = []
        full_date_failed = False
        full_date_failed_specificity = 0
        for index, regex in enumerate(regex_list):
            try:
                match_obj = regex.search(string_datetime)
            except (ValueError, re.error) as e:
                continue
            if not match_obj:
                continue
            group_dict = match_obj.groupdict()
            if group_dict:
                specificity = cls._group_specificity(group_dict)
                span = match_obj.span()
                if cls._is_blocked_by_failed(span, specificity, failed_spans):
                    continue
                try:
                    result = cls._parse_group_dict(
                        group_dict, result_accurately,
                        max_datetime, min_datetime,
                        base_datetime, timezone)
                except (_TimeBoundsError, ValueError, OverflowError):
                    failed_spans.append((span, specificity))
                    if cls._is_full_date_group(group_dict):
                        full_date_failed = True
                        full_date_failed_specificity = max(
                            full_date_failed_specificity, specificity)
                    continue
                if result is not None:
                    if timezone is not None:
                        result = _apply_text_timezone(
                            result, string_datetime, span, timezone)
                    valid_results.append(
                        (index, specificity, span, group_dict, result))
        if not valid_results:
            return None
        valid_results.sort(
            key=lambda item: cls._candidate_key(item))
        best_item = valid_results[-1]
        if full_date_failed and not cls._is_full_date_group(best_item[3]) \
                and best_item[1] <= full_date_failed_specificity:
            return None
        return best_item[4]

    @classmethod
    def _candidate_key(cls, item):
        index, specificity, span, group_dict, _ = item
        time_fields = sum(
            1 for key in ('H', 'M', 'S')
            if group_dict.get(key) not in (None, ''))
        year_fields = sum(
            1 for key in ('Y', 'mgY')
            if group_dict.get(key) not in (None, ''))
        return (specificity, time_fields, year_fields,
                span[1] - span[0], -index)

    @classmethod
    def _group_specificity(cls, group_dict):
        """统计匹配到的有效字段数量，用于在多个命中中选更精确的结果。"""
        keys = SUPPORTED_GROUP_KEYS - {'ts'}
        total = sum(1 for key in keys if group_dict.get(key) not in (None, ''))
        if group_dict.get('ts'):
            total = max(total, 7)
        return total

    @classmethod
    def _is_full_date_group(cls, group_dict):
        if all(group_dict.get(key) not in (None, '') for key in ('Y', 'm', 'd')):
            return True
        return all(group_dict.get(key) not in (None, '')
                   for key in ('mgY', 'm', 'd'))

    @classmethod
    def _is_blocked_by_failed(cls, span, specificity, failed_spans):
        """同区域已有更高精度匹配失败时，跳过更低精度的兼容。"""
        start, end = span
        for failed_span, failed_specificity in failed_spans:
            f_start, f_end = failed_span
            if not (start < f_end and end > f_start):
                continue
            if specificity < failed_specificity:
                return True
            if specificity == failed_specificity and (
                    end - start) < (f_end - f_start):
                return True
        return False

    _DELTA_FIELDS = (
        # (字段后缀, 偏移单位, 非年份字段命中时的缺省回填范围)
        ('Y', 'years', ()),
        ('m', 'months', ('year', 'month', 'day')),
        ('a', 'weeks', ('year', 'month', 'day')),
        ('d', 'days', ('year', 'month', 'day')),
        ('H', 'hours', ('year', 'month', 'day', 'hour')),
        ('M', 'minutes', ('year', 'month', 'day', 'hour', 'minute')),
        ('S', 'seconds',
         ('year', 'month', 'day', 'hour', 'minute', 'second')),
    )
    _DELTA_UNITS = ('years', 'months', 'days', 'hours', 'minutes', 'seconds')
    _SPECIAL_YEAR_DELTA = {'明年': 1, '去年': -1}
    _SPECIAL_MONTH_DELTA = {
        '下个月': 1, '下月': 1, '上个月': -1, '上月': -1,
    }
    _SPECIAL_DAY_DELTA = {
        '今天': 0, '昨天': -1, '前天': -2, '明天': 1, '后天': 2,
        '下周': 7, '下星期': 7, '上周': -7, '上星期': -7,
    }

    @classmethod
    def _empty_delta(cls):
        return dict.fromkeys(cls._DELTA_UNITS, 0)

    @classmethod
    def _merge_delta(cls, target, other):
        for unit, value in other.items():
            target[unit] += value

    @classmethod
    def _collect_relative_delta(cls, group_dict, use_now, relaxed):
        """把 b/w/a 三类相对偏移归一为带符号的 delta，并更新缺省回填配置。"""
        delta = cls._empty_delta()
        for prefix, sign in (('b', -1), ('w', -1), ('a', 1)):
            for field, unit, flags in cls._DELTA_FIELDS:
                amount = int(group_dict.get(prefix + field) or 0)
                if amount <= 0:
                    continue
                if unit == 'weeks':
                    delta['days'] += sign * amount * 7
                else:
                    delta[unit] += sign * amount
                if field == 'Y':
                    cls._set_use_now(use_now, year=True,
                                     month=relaxed, day=relaxed)
                else:
                    cls._set_use_now(
                        use_now, **{name: True for name in flags})
        return delta

    @classmethod
    def _collect_special_delta(cls, group_dict, use_now, now, relaxed):
        """把特殊词（今天/明天/周x 等）归一为带符号的 delta。"""
        delta = cls._empty_delta()
        special_year = group_dict.get('sy') or ''
        if special_year:
            delta['years'] += cls._SPECIAL_YEAR_DELTA.get(special_year, 0)
            cls._set_use_now(use_now, year=True, month=relaxed, day=relaxed)
        special_month = group_dict.get('sm') or ''
        if special_month:
            delta['months'] += cls._SPECIAL_MONTH_DELTA.get(special_month, 0)
            cls._set_use_now(use_now, year=True, month=True, day=True)
        special_day = group_dict.get('sd') or ''
        if special_day:
            delta['days'] += cls._SPECIAL_DAY_DELTA.get(special_day, 0)
            cls._set_use_now(use_now, year=True, month=True, day=True,
                             hour=relaxed, minute=relaxed, second=relaxed)
        weekday = group_dict.get('wday') or ''
        if weekday:
            shift = cls._weekday_shift(
                weekday, group_dict.get('wdir') or '', now)
            if shift is not None:
                delta['days'] += shift
                cls._set_use_now(use_now, year=True, month=True, day=True,
                                 hour=relaxed, minute=relaxed, second=relaxed)
        if (group_dict.get('so') or '') == '刚刚':
            delta['seconds'] -= 5
            cls._set_use_now(use_now, year=True, month=True, day=True,
                             hour=True, minute=True, second=True)
        return delta

    @staticmethod
    def _weekday_shift(weekday, weekday_dir, now):
        weekday_map = {
            '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6,
            '日': 7, '天': 7,
            '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7,
        }
        target = weekday_map.get(weekday)
        if not target:
            return None
        base = now.weekday() + 1
        if weekday_dir in ("下下", "下下个"):
            return 14 - base + target
        if weekday_dir in ("上上", "上上个"):
            return -(14 + ((base - target) % 7 or 7))
        if weekday_dir in ("下", "下个"):
            return 7 - base + target
        if weekday_dir in ("上", "上个"):
            shift = -((base - target) % 7 or 7)
            return shift - 7 if target < base else shift
        return target - base

    @classmethod
    def _initial_use_now(cls, raw_fields):
        """首个解析到的字段之前，缺失字段由 now 回填。"""
        use_now = dict.fromkeys(cls.DEFAULT_DATETIME_SEQ, False)
        for name in cls.DEFAULT_DATETIME_SEQ:
            if raw_fields[name]:
                break
            use_now[name] = True
        return use_now

    @classmethod
    def _parse_group_dict(cls, group_dict, result_accurately, max_datetime,
                          min_datetime, base_datetime, timezone=None):
        relaxed = not result_accurately
        now = base_datetime or datetime.datetime.now()
        timestamp = int(group_dict.get('ts') or 0)
        if timestamp:
            return cls._parse_timestamp(
                timestamp, max_datetime, min_datetime, timezone)
        raw = {
            'year': group_dict.get('Y'),
            'month': group_dict.get('m'),
            'day': group_dict.get('d'),
            'hour': group_dict.get('H'),
            'minute': group_dict.get('M'),
            'second': group_dict.get('S'),
        }
        if isinstance(raw['year'], str) and len(raw['year']) == 2:
            raw['year'] = '20' + raw['year']
        month_was_parsed = raw['month'] not in (None, '')
        day_was_parsed = raw['day'] not in (None, '')
        use_now = cls._initial_use_now(raw)
        delta = cls._collect_relative_delta(group_dict, use_now, relaxed)
        cls._merge_delta(
            delta, cls._collect_special_delta(group_dict, use_now, now, relaxed))
        # 民国时间
        if group_dict.get('mgY'):
            raw['year'] = 1911 + int(group_dict['mgY'])
            raw['month'] = raw['month'] or 1
        values = {
            name: cls._get_default_or_now(
                result_accurately, use_now[name], getattr(now, name),
                raw[name])
            for name in cls.DEFAULT_DATETIME_SEQ
        }
        if month_was_parsed and not values['month']:
            raise ValueError('month must be in 1..12')
        if day_was_parsed and not values['day']:
            raise ValueError('day must be in 1..31')
        values['month'] = values['month'] or 1
        values['day'] = values['day'] or 1
        # 上下午
        apm = (group_dict.get('apm') or group_dict.get('apm2') or '').lower()
        if apm == 'pm' and values['hour'] and values['hour'] < 12:
            values['hour'] += 12
        elif apm == 'am' and values['hour'] == 12:
            values['hour'] = 0
        parse_datetime = datetime.datetime(
            year=values['year'], month=values['month'], day=values['day'],
            hour=values['hour'], minute=values['minute'],
            second=values['second'],
            microsecond=_fraction_to_microseconds(group_dict.get('f')))
        parse_datetime = cls._apply_delta(parse_datetime, delta)
        _check_datetime_bounds(parse_datetime, max_datetime, min_datetime)
        return parse_datetime

    @classmethod
    def _parse_timestamp(cls, timestamp, max_datetime, min_datetime, timezone):
        if len(str(timestamp)) == 13:
            timestamp //= 1000
        if timezone is None or timezone is False:
            parse_datetime = datetime.datetime.fromtimestamp(timestamp)
        else:
            parse_datetime = datetime.datetime.fromtimestamp(
                timestamp, datetime.timezone.utc)
        _check_datetime_bounds(parse_datetime, max_datetime, min_datetime)
        return parse_datetime

    @classmethod
    def _apply_delta(cls, dt, delta):
        dt = cls._shift_years(dt, delta['years'])
        dt = cls._shift_months(dt, delta['months'])
        return dt + datetime.timedelta(
            days=delta['days'], hours=delta['hours'],
            minutes=delta['minutes'], seconds=delta['seconds'])

    @classmethod
    def _set_use_now(cls, use_now, year=False, month=False, day=False,
                     hour=False, minute=False, second=False):
        """整体覆盖缺省回填配置：未显式传入的字段重置为 False。"""
        use_now['year'] = year
        use_now['month'] = month
        use_now['day'] = day
        use_now['hour'] = hour
        use_now['minute'] = minute
        use_now['second'] = second

    @classmethod
    def _get_default_or_now(cls, result_accurately, use_now_enabled,
                            now_value, default_value):
        """未解析到字段时：允许回填用 now，严格模式按 0 处理。"""
        if default_value is None:
            if use_now_enabled or not result_accurately:
                return int(now_value)
            return 0
        return int(default_value)

    @classmethod
    def _shift_years(cls, dt, delta):
        if not delta:
            return dt
        target_year = dt.year + delta
        try:
            return dt.replace(year=target_year)
        except ValueError:
            return dt.replace(year=target_year, day=28)

    @classmethod
    def _shift_months(cls, dt, delta):
        if not delta:
            return dt
        total = dt.year * 12 + (dt.month - 1) + delta
        target_year, month_index = divmod(total, 12)
        target_month = month_index + 1
        try:
            return dt.replace(year=target_year, month=target_month)
        except ValueError:
            last_day = calendar.monthrange(target_year, target_month)[1]
            return dt.replace(year=target_year, month=target_month, day=last_day)

parse_by_regex = StringDateTimeRegexParser.parse


def parse_by_format(string_datetime, format_list=None, timezone=None):
    """
    按 strptime 模板严格解析时间文本。
    :param string_datetime: 字符串时间文本
    :param format_list: 模板或模板列表，按顺序尝试，全部失败返回 None
    :param timezone: None 不处理；False 保留原文偏移；tzinfo/时区串转换为目标时区
    :return: datetime.datetime 或 None
    """
    if not isinstance(string_datetime, str):
        return None
    if not format_list:
        format_list = []
    if isinstance(format_list, str):
        format_list = [format_list]
    result = s2dt(string_datetime, format_list)
    if result is None or timezone is None:
        return result
    return _apply_datetime_timezone(result, timezone)


def parse(string_datetime, format_list=None, regex_list=None,
          langs=None, result_accurately=True, extract_accurately=False,
          max_datetime=None, min_datetime=None, base_datetime=None,
          translate_func=None, timezone=None):
    """
    解析文本时间
    :param string_datetime: 字符串时间文本
    :param format_list: 时间解析模板列表，如%Y-%m-%d（严格匹配，不支持缺省回填）
    :param regex_list: 正则解析规则列表，统一为有名分组格式，参考dtconfigs.py
    :param langs: 语言列表，优先设置的语言进行翻译替换和解析
    :param result_accurately: True 时缺失字段按 0 处理（严格），
        False 时缺失字段用 base_datetime（或当前时间）回填
    :param extract_accurately: True 时只用精确正则，不纳入 FUZZY 正则
    :param max_datetime: 最大时间，越界视为解析失败
    :param min_datetime: 最小时间，越界视为解析失败
    :param base_datetime: 基准时间（相对时间计算与缺省回填）
    :param translate_func: 翻译函数
    :param timezone: None 不处理时区；False 保留原文偏移；
        tzinfo/时区名字符串则转换为目标时区
    :return: datetime.datetime；无法解析或超出边界时返回 None
    :raises ValueError: timezone 参数非法时
    """
    if not isinstance(string_datetime, str):
        return None
    if translate_func and callable(translate_func):
        string_datetime = translate_func(string_datetime)
    result = parse_by_format(string_datetime, format_list, timezone=timezone)
    if result:
        try:
            _check_datetime_bounds(result, max_datetime, min_datetime)
        except _TimeBoundsError:
            return None
        return result
    result = parse_by_regex(
        string_datetime, regex_list, langs, result_accurately,
        max_datetime=max_datetime, min_datetime=min_datetime,
        base_datetime=base_datetime,
        extract_accurately=extract_accurately, timezone=timezone)
    if result:
        return result


def check(dst_dt, check_dt):
    """
    校验解析结果是否符合预期。
    :param dst_dt: 解析得到的 datetime.datetime
    :param check_dt: 期望的 datetime.datetime，或 (start, end) 闭区间
    :return: bool
    """
    if isinstance(check_dt, datetime.datetime):
        return dst_dt == check_dt
    start_dt, end_dt = check_dt
    return start_dt <= dst_dt <= end_dt


if __name__ == '__main__':
    result1 = parse('2022年', format_list=['%Y年'])
    print(result1)
