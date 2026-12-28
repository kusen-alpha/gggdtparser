# -*- coding: utf-8 -*-

import datetime

import pytest

from gggdtparser import parse


dt = datetime.datetime
BASE = dt(2026, 9, 18, 15, 4, 5)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2022-02-02 09:38 pm", dt(2022, 2, 2, 21, 38)),
        ("2022-02-02 09:38 PM", dt(2022, 2, 2, 21, 38)),
        ("2022-02-02 12:30 am", dt(2022, 2, 2, 0, 30)),
        ("2022-02-02 12:30 AM", dt(2022, 2, 2, 0, 30)),
        ("2022-02-02 09:38:15 pm", dt(2022, 2, 2, 21, 38, 15)),
        ("2022-02-02 09:38:15 PM", dt(2022, 2, 2, 21, 38, 15)),
        ("2022-02-02 12:30:15 AM", dt(2022, 2, 2, 0, 30, 15)),
        ("2022-02-02 09:38:15.5 PM", dt(2022, 2, 2, 21, 38, 15, 500000)),
        ("09:38:15 pm", dt(2026, 9, 18, 21, 38, 15)),
        ("09:38:15 PM", dt(2026, 9, 18, 21, 38, 15)),
        ("09:38 PM", dt(2026, 9, 18, 21, 38)),
    ],
)
def test_ampm_case_insensitive_and_with_seconds(text, expected):
    assert parse(text, base_datetime=BASE) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2022年2月2日 下午9:38", dt(2022, 2, 2, 21, 38)),
        ("2022年2月2日 下午9:38:15", dt(2022, 2, 2, 21, 38, 15)),
        ("2022年2月2日 上午9:38", dt(2022, 2, 2, 9, 38)),
        ("2022年2月2日下午3时30分", dt(2022, 2, 2, 15, 30)),
    ],
)
@pytest.mark.parametrize("langs", [None, ["zh"]])
def test_chinese_ampm_default_langs(text, expected, langs):
    assert parse(text, base_datetime=BASE, langs=langs) == expected
