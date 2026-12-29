"""Test the /mongo blueprint routes."""
# NOTE: modified subset of dservercore/tests/dataset_routes.py

import json

import pytest

from . import compare_nested

from . import (
    grumpy_token,
    sleepy_token,
    dopey_token,
    noone_token,
)

def test_mongo_query_route(tmp_app_with_data):  # NOQA
    headers = dict(Authorization="Bearer " + grumpy_token)

    # first, just repeat all tests from test_dataset_search_route
    # without any raw query specified, query should behave equivalenty
    # to search.
    query = {}  # Everything.
    r = tmp_app_with_data.post(
        "/mongo/query",
        headers=headers,
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    assert len(json.loads(r.data.decode("utf-8"))) == 3

    r = tmp_app_with_data.post(
        "/mongo/query",
        headers=dict(Authorization="Bearer " + sleepy_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    assert len(json.loads(r.data.decode("utf-8"))) == 0

    r = tmp_app_with_data.post(
        "/mongo/query",
        headers=dict(Authorization="Bearer " + dopey_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 401

    r = tmp_app_with_data.post(
        "/mongo/query",
        headers=dict(Authorization="Bearer " + noone_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 401

    # try some direct mongo
    query = {
        'query': {
            'base_uri': 's3://snow-white',
            'readme.descripton': {'$regex': 'from queen'},
        }
    }
    r = tmp_app_with_data.post(
        "/mongo/query",
        headers=headers,
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    assert len(json.loads(r.data.decode("utf-8"))) == 2


def test_mongo_aggregate_route(tmp_app_with_data_and_relaxed_security):  # NOQA
    headers = dict(Authorization="Bearer " + grumpy_token)

    # first, just repeat all tests from test_dataset_search_route
    # without any aggregation specified, aggregate should behave equivalenty
    # to search.
    query = {}  # Everything.
    r = tmp_app_with_data_and_relaxed_security.post(
        "/mongo/aggregate",
        headers=headers,
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    assert len(json.loads(r.data.decode("utf-8"))) == 3

    r = tmp_app_with_data_and_relaxed_security.post(
        "/mongo/aggregate",
        headers=dict(Authorization="Bearer " + sleepy_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    assert len(json.loads(r.data.decode("utf-8"))) == 0

    r = tmp_app_with_data_and_relaxed_security.post(
        "/mongo/aggregate",
        headers=dict(Authorization="Bearer " + dopey_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 401

    r = tmp_app_with_data_and_relaxed_security.post(
        "/mongo/aggregate",
        headers=dict(Authorization="Bearer " + noone_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 401

    # try some direct aggregation
    query = {
        'aggregation': [
            {
                '$sort': {'base_uri': 1}
            }, {
                '$group':  {
                    '_id': '$name',
                    'count': {'$sum': 1},
                    'available_at': {'$push': '$base_uri'}
                }
            }, {
                '$project': {
                    'name': '$_id',
                    'count': True,
                    'available_at': True,
                    '_id': False,
                }
            }, {
                '$sort': {'name': 1}
            }
        ]
    }
    r = tmp_app_with_data_and_relaxed_security.post(
        "/mongo/aggregate",
        headers=headers,
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    expected_response = [
        {
            'available_at': ['s3://mr-men', 's3://snow-white'],
            'count': 2,
            'name': 'bad-apples'
        }, {
            'available_at': ['s3://snow-white'],
            'count': 1,
            'name': 'oranges'
        }
    ]
    response = json.loads(r.data.decode("utf-8"))
    assert compare_nested(response, expected_response)


def _insert_datasets_in_reverse(names):
    """Insert minimal datasets such that '_id' order is the reverse of insertion."""
    from bson import ObjectId
    from dserver_direct_mongo_plugin import DirectMongoExtension

    collection = DirectMongoExtension.collection
    collection.delete_many({})
    ids = sorted(ObjectId() for _ in names)
    collection.insert_many([
        {"_id": id_, "base_uri": "s3://snow-white", "name": name, "type": "dataset"}
        for id_, name in reversed(list(zip(ids, names)))
    ])
    return collection


def _get_page(client, route, query, page, page_size=2):
    r = client.post(
        "{}?page={}&page_size={}".format(route, page, page_size),
        headers=dict(Authorization="Bearer " + grumpy_token),
        data=json.dumps(query),
        content_type="application/json"
    )
    assert r.status_code == 200
    return json.loads(r.data.decode("utf-8"))


# Neither insertion order nor alphabetical order.
NAMES = ["c", "a", "f", "b", "e", "d"]


@pytest.mark.parametrize("route, query", [
    ("/mongo/query", {"query": {"name": {"$gte": "a"}}}),
    ("/mongo/aggregate", {"aggregation": [{"$match": {"name": {"$gte": "a"}}}]}),
])
def test_pages_are_consistent(tmp_app_with_data_and_relaxed_security, route, query):  # NOQA
    """Pages must not overlap, even if mongo picks another plan in between."""
    collection = _insert_datasets_in_reverse(NAMES)

    names = [ds["name"] for ds in _get_page(
        tmp_app_with_data_and_relaxed_security, route, query, 1)]

    # From here on, mongo may look up datasets in the order of the index.
    collection.create_index("name")

    for page in (2, 3):
        names.extend(ds["name"] for ds in _get_page(
            tmp_app_with_data_and_relaxed_security, route, query, page))

    assert names == NAMES


def test_aggregate_ties_and_groups_are_ordered(tmp_app_with_data_and_relaxed_security):  # NOQA
    _insert_datasets_in_reverse(NAMES)

    def names(*stages):
        return [ds["name"] for ds in _get_page(
            tmp_app_with_data_and_relaxed_security,
            "/mongo/aggregate", {"aggregation": list(stages)}, 1, page_size=10)]

    # All datasets have the same type.
    assert names({"$sort": {"type": 1}}) == NAMES
    # The order the user asks for takes precedence.
    assert names({"$sort": {"name": -1}}) == sorted(NAMES, reverse=True)

    group = {"$group": {"_id": {"name": "$name", "type": "$type"}}}
    set_name = {"$set": {"name": "$_id.name"}}
    assert names(group, set_name) == sorted(NAMES)
    # A part of a compound '_id' may be combined with the '_id' itself.
    assert names(group, {"$sort": {"_id.type": 1}}, set_name) == sorted(NAMES)
    assert names({"$sortByCount": "$name"}, {"$set": {"name": "$_id"}}) == sorted(NAMES)
