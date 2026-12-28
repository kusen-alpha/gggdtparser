# -*- coding: utf-8 -*-

import importlib

from gggdtparser import dtconfigs
from gggdtparser.dtparser import SUPPORTED_GROUP_KEYS


def _regex_group_names(regex_map):
    names = set()
    for regex_list in regex_map.values():
        for pattern in regex_list:
            names.update(pattern.groupindex)
    return names


def test_language_regex_groups_use_supported_vocabulary():
    names = _regex_group_names(dtconfigs.LANG_ACCURATE_REGEX_LIST)
    names |= _regex_group_names(dtconfigs.LANG_FUZZY_REGEX_LIST)
    assert names <= SUPPORTED_GROUP_KEYS


def test_language_mapping_targets_existing_modules():
    for target in set(dtconfigs.LANG_MAPPING.values()):
        module = importlib.import_module('gggdtparser.langs.' + target)
        assert module.__name__.endswith('.' + target)


def test_legacy_language_aliases_remain_compatible():
    assert dtconfigs.LANG_MAPPING['swe'] == 'pt'
    assert dtconfigs.LANG_MAPPING['_id'] == 'id'
