"""Matching aiohttp request bodies.

aiohttp wraps every request body in an ``aiohttp.payload.Payload``. These tests
cover text, binary and streamed bodies, both when a mock checks the body and
when it does not, plus unmatched requests that go out to the network.
"""

import gzip
import json

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import pook
from tests.unit.fixtures import BINARY_FILE, BINARY_FILE_PATH

pytestmark = [pytest.mark.pook]


async def _chunks(data, size=4):
    """Async generator yielding ``data`` in pieces, as a streaming upload would."""
    for i in range(0, len(data), size):
        yield data[i : i + size]


# --- Text bodies ------------------------------------------------------------


async def test_form_data_matches_body(url_404):
    # aiohttp encodes the dict as foo=1.
    pook.post(url_404).body("foo=1").reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.post(url_404, data={"foo": 1}) as res:
            assert res.status == 200


# --- Binary bodies ----------------------------------------------------------


async def test_binary_upload_without_body_matcher(url_404):
    # A PUT to an object store; the mock does not care what was uploaded.
    pook.put(url_404).reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.put(url_404, data=BINARY_FILE) as res:
            assert res.status == 200


async def test_binary_upload_matches_body(url_404):
    pook.put(url_404).body(BINARY_FILE).reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.put(url_404, data=BINARY_FILE) as res:
            assert res.status == 200


async def test_file_object_upload_matches_body(url_404):
    # data=open(path, "rb") streams the file from disk.
    pook.put(url_404).body(BINARY_FILE).reply(200)
    async with aiohttp.ClientSession() as session:
        with open(BINARY_FILE_PATH, "rb") as f:
            async with session.put(url_404, data=f) as res:
                assert res.status == 200


async def test_gzip_compressed_json_matches_body(url_404):
    # A binary encoding of a structured body (same shape as protobuf, msgpack).
    payload = gzip.compress(json.dumps({"a": 1}).encode())
    pook.post(url_404).body(payload).reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.post(
            url_404, data=payload, headers={"Content-Encoding": "gzip"}
        ) as res:
            assert res.status == 200


async def test_multipart_form_with_binary_file(url_404):
    pook.post(url_404).reply(200)
    form = aiohttp.FormData()
    form.add_field("name", "nothing.bin")
    form.add_field("file", BINARY_FILE, filename="nothing.bin")
    async with aiohttp.ClientSession() as session:
        async with session.post(url_404, data=form) as res:
            assert res.status == 200


# --- Streamed bodies --------------------------------------------------------


async def test_streamed_upload_without_body_matcher(url_404):
    # Large uploads are streamed from an async generator instead of loaded whole.
    pook.put(url_404).reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.put(url_404, data=_chunks(b"backup data")) as res:
            assert res.status == 200


async def test_streamed_upload_matches_body(url_404):
    pook.put(url_404).body(b"backup data").reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.put(url_404, data=_chunks(b"backup data")) as res:
            assert res.status == 200


async def test_download_piped_into_upload(local_responder):
    # Fetch from one service and stream the bytes straight into another.
    src = local_responder + "/status/404/src"
    dst = local_responder + "/status/404/dst"
    pook.get(src).reply(200).body(BINARY_FILE)
    pook.put(dst).reply(201)

    async def relay(response):
        yield await response.read()

    async with aiohttp.ClientSession() as session:
        async with session.get(src) as download:
            async with session.put(dst, data=relay(download)) as upload:
                assert upload.status == 201


# --- Unmatched requests sent to the network ---------------------------------


@pytest.fixture
async def echo_url():
    """A real server that replies with the request body it received.

    The shared ``local_responder`` never reads request bodies, and it closes the
    connection before a streamed upload finishes.
    """

    async def echo(request):
        return web.Response(body=await request.read())

    app = web.Application()
    app.router.add_post("/echo", echo)
    async with TestServer(app) as server:
        yield str(server.make_url("/echo"))


@pytest.mark.pook(allow_pending_mocks=True)
@pytest.mark.parametrize(
    "make_body",
    [lambda: BINARY_FILE, lambda: _chunks(BINARY_FILE)],
    ids=["binary", "streamed"],
)
async def test_unmatched_upload_reaches_network(echo_url, make_body):
    # No mock for this URL, so the request goes to the real server unchanged.
    pook.enable_network()
    pook.get(echo_url + "/elsewhere").reply(200)
    async with aiohttp.ClientSession() as session:
        async with session.post(echo_url, data=make_body()) as res:
            assert res.status == 200
            assert await res.read() == BINARY_FILE
