"""鑰匙圈：同時存取不會撞、存失敗會重試；同一個頻道同時要憑證只換一次。"""
import json
import threading
import time

import keyring.errors
import pytest

from shorts_pilot import secrets
from shorts_pilot.publish import youtube


@pytest.fixture
def chain(monkeypatch):
    """照 macOS 的做法：先刪、再加，已經有同一筆就報錯。"""
    d = {}

    def put(s, k, v):
        d.pop(k, None)
        time.sleep(.01)
        if k in d:
            raise keyring.errors.PasswordSetError("-25299")
        d[k] = v
    monkeypatch.setattr(secrets.keyring, "set_password", put)
    monkeypatch.setattr(secrets.keyring, "get_password", lambda s, k: d.get(k))
    return d


def _together(fn, n=8):
    errs, out = [], []

    def run():
        try:
            out.append(fn())
        except Exception as e:
            errs.append(e)
    ts = [threading.Thread(target=run) for _ in range(n)]
    [t.start() for t in ts], [t.join() for t in ts]
    return out, errs


def test_writing_and_reading_at_the_same_time(chain):
    secrets.put("k", "v")

    def both():
        secrets.put("k", "v")
        return secrets.get("k")
    out, errs = _together(both)
    assert errs == [] and out == ["v"] * 8


def test_put_retries_then_gives_up(monkeypatch):
    monkeypatch.setattr(secrets.time, "sleep", lambda s: None)
    left = [2]

    def put(*a):
        left[0] -= 1
        if left[0] >= 0:
            raise keyring.errors.PasswordSetError("x")
    monkeypatch.setattr(secrets.keyring, "set_password", put)
    secrets.put("k", "v")
    left[0] = 99
    with pytest.raises(keyring.errors.PasswordSetError):
        secrets.put("k", "v")


def test_one_refresh_when_two_jobs_need_the_channel(chain, monkeypatch):
    import google.oauth2.credentials as g
    done = []

    class Creds:
        def __init__(self, info):
            self.info, self.valid = info, info["fresh"]

        @classmethod
        def from_authorized_user_info(cls, info, scopes):
            return cls(info)

        def refresh(self, req):
            done.append(1)
            self.info, self.valid = {"fresh": True}, True

        def to_json(self):
            return json.dumps(self.info)
    monkeypatch.setattr(g, "Credentials", Creds)
    chain[youtube._k_token("aibuilds")] = json.dumps({"fresh": False})
    out, errs = _together(lambda: youtube._creds("aibuilds").valid, 5)
    assert (errs, out, len(done)) == ([], [True] * 5, 1)
