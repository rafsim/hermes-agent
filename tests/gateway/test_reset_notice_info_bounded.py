"""/new must answer even when the session-info block's provider metadata lookup hangs.

The banner's model/provider/context block resolves context length (and may refresh
credentials) over the network once its caches expire; on a blackholed provider that took
10s+ per /new and left the control command looking dead. The block is cosmetic, so the
reply must not wait on it: a bounded lookup that degrades to no block.
"""

import threading

import pytest

from gateway.run import GatewayRunner


@pytest.fixture()
def runner():
    return GatewayRunner.__new__(GatewayRunner)


def _source():
    from gateway.config import Platform
    from gateway.session import SessionSource
    return SessionSource(platform=Platform.TELEGRAM, chat_id="123", user_id="u1")


@pytest.mark.asyncio
async def test_hung_metadata_lookup_does_not_block_reset_reply(runner, monkeypatch):
    release = threading.Event()

    def _hung_lookup(_source):
        release.wait(30)
        return "late info"

    monkeypatch.setattr(runner, "_reset_notice_session_info", _hung_lookup)
    monkeypatch.setattr("gateway.slash_commands_session._RESET_NOTICE_INFO_TIMEOUT_S", 0.05)
    try:
        info = await runner._bounded_reset_notice_session_info(_source())
    finally:
        release.set()
    assert info == ""


@pytest.mark.asyncio
async def test_fast_lookup_still_reports_session_info(runner, monkeypatch):
    monkeypatch.setattr(runner, "_reset_notice_session_info", lambda _source: "Model: m")
    assert await runner._bounded_reset_notice_session_info(_source()) == "Model: m"


@pytest.mark.asyncio
async def test_failing_lookup_degrades_to_no_block(runner, monkeypatch):
    def _boom(_source):
        raise RuntimeError("credential refresh failed")

    monkeypatch.setattr(runner, "_reset_notice_session_info", _boom)
    assert await runner._bounded_reset_notice_session_info(_source()) == ""
