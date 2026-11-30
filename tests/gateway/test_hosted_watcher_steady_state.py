"""The 1 s hosted-room watcher must be a no-op once every service is prepared.

``_hosted_room_worker_watcher`` calls ``ensure_hosted_service`` every second for the gateway's
lifetime. Entering the owning profile's scope builds its secret scope from disk (``.env``,
external sources, managed env) on the event loop; done for every served profile on every tick,
the steady state spent a large share of the loop's time on file I/O while there was nothing to
prepare (live: SIGUSR2 stack samples of a 14-profile gateway). Only preparation needs the scope.
"""

import contextlib
from types import SimpleNamespace

import pytest

from gateway import session_hosted_service as shs


def _counting_scope(entered):
    @contextlib.contextmanager
    def scope(_authority, **_):
        entered.append(_authority)
        yield
    return scope


@pytest.mark.asyncio
async def test_prepared_service_is_not_rescoped_every_tick(monkeypatch):
    entered = []
    monkeypatch.setattr(shs, "owner_scope", _counting_scope(entered))
    service = SimpleNamespace(_transport_installed=True)
    authority = SimpleNamespace(hosted_room_service=service)

    for _ in range(3):
        await shs._ensure_hosted_service(SimpleNamespace(), authority)

    assert entered == []


@pytest.mark.asyncio
async def test_missing_transport_is_still_installed_inside_owner_scope(monkeypatch):
    entered, installed = [], []
    monkeypatch.setattr(shs, "owner_scope", _counting_scope(entered))
    monkeypatch.setattr("gateway.session_hosted_transport.install_hosted_transport",
                        lambda server, authority, loop, attest: installed.append((len(entered), authority)))
    service = SimpleNamespace(_transport_installed=False, attest=object())
    authority = SimpleNamespace(hosted_room_service=service)

    await shs._ensure_hosted_service(SimpleNamespace(session_control_server=object()), authority)

    assert installed == [(1, authority)]
    assert service._transport_installed is True
