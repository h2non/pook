import pytest
import requests

import pook

pytestmark = [pytest.mark.pook]


def test_requests_get():
    body = {"error": "not found"}
    pook.get("http://foo.com").reply(404).json(body)

    res = requests.get("http://foo.com")
    assert res.status_code == 404
    assert res.headers == {"Content-Type": "application/json"}
    assert res.json() == body


def test_requests_match_url():
    body = {"foo": "bar"}
    pook.get("http://foo.com").reply(200).json(body)

    res = requests.get("http://foo.com")
    assert res.status_code == 200
    assert res.headers == {"Content-Type": "application/json"}
    assert res.json() == body


def test_requests_match_query_params():
    body = {"foo": "bar"}
    (pook.get("http://foo.com").params({"foo": "bar"}).reply(200).json(body))

    res = requests.get("http://foo.com", params={"foo": "bar"})
    assert res.status_code == 200
    assert res.headers == {"Content-Type": "application/json"}
    assert res.json() == body


def test_requests_match_json_subset():
    url = "http://example.invalid/items"
    pook.post(url).json({"id": 42}, subset=True).reply(201)

    response = requests.post(url, json={"id": 42, "created_on": "today"})
    assert response.status_code == 201
    assert pook.isdone()
