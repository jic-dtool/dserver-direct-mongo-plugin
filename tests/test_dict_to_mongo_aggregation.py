"""Test the _dict_to_mongo_aggregation helper function."""

import copy

import pytest
from flask import Flask


@pytest.fixture(autouse=True)
def app_context():
    """The helper logs to the current app."""
    with Flask(__name__).app_context():
        yield


def _aggregation(*stages):
    from dserver_direct_mongo_plugin.utils import _dict_to_mongo_aggregation
    return _dict_to_mongo_aggregation(
        {"base_uris": ["s3://snow-white"], "aggregation": list(stages)})


HEAD = [{"$match": {"base_uri": "s3://snow-white"}}, {"$sort": {"_id": 1}}]
TAIL = [{"$unset": "_id"}]


def test_no_aggregation():
    """Permission-derived match comes first, then the default order."""
    assert _aggregation() == HEAD + TAIL


def test_order_preserving_stages_are_untouched():
    stages = [{"$match": {"name": "oranges"}}, {"$project": {"name": 1}}, {"$limit": 2}]
    assert _aggregation(*stages) == HEAD + stages + TAIL


def test_sort_gets_id_as_last_key():
    sort = _aggregation({"$sort": {"name": -1, "base_uri": 1}})[2]["$sort"]
    # dicts compare equal regardless of key order, but mongo respects it
    assert list(sort.items()) == [("name", -1), ("base_uri", 1), ("_id", 1)]


def test_explicit_id_sort_is_kept():
    sort = _aggregation({"$sort": {"_id": -1, "name": 1}})[2]["$sort"]
    assert list(sort.items()) == [("_id", -1), ("name", 1)]


def test_group_output_is_sorted():
    group = {"$group": {"_id": "$name"}}
    limit = {"$limit": 1}
    assert _aggregation(group, limit) == HEAD + [group, {"$sort": {"_id": 1}}, limit] + TAIL


def test_sort_by_count_keeps_descending_count():
    stages = _aggregation({"$sortByCount": "$name"})
    assert list(stages[3]["$sort"].items()) == [("count", -1), ("_id", 1)]


def test_user_stages_are_not_modified():
    stages = [{"$sort": {"name": 1}}, {"$group": {"_id": "$name"}}]
    original = copy.deepcopy(stages)
    _aggregation(*stages)
    assert stages == original


def test_malformed_stages_are_left_to_mongo():
    assert _aggregation("nonsense", {"$sort": "name"}) == HEAD + ["nonsense", {"$sort": "name"}] + TAIL
