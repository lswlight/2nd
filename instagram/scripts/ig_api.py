"""Instagram API (Instagram 로그인 방식) 공통 도우미.

표준 라이브러리만 쓴다. 토큰은 환경 변수 IG_ACCESS_TOKEN 에서만 읽고,
어떤 경우에도 화면(로그)에 찍지 않는다.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://graph.instagram.com"
# 비워 두면 앱 기본 버전을 쓴다. 특정 버전이 필요하면 GRAPH_VERSION=v24.0 처럼 지정.
VERSION = os.environ.get("GRAPH_VERSION", "").strip().strip("/")


class ApiError(Exception):
    pass


def token():
    t = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not t:
        raise ApiError(
            "IG_ACCESS_TOKEN 시크릿이 없습니다. 저장소 Settings > Secrets and variables > "
            "Actions 에 IG_ACCESS_TOKEN 을 저장했는지 확인하세요."
        )
    return t


def _url(path):
    path = path.lstrip("/")
    return f"{HOST}/{VERSION}/{path}" if VERSION else f"{HOST}/{path}"


def _scrub(text, tok):
    return text.replace(tok, "***") if tok else text


def call(method, path, params=None, tok=None, retries=2):
    """GET/POST 호출. 응답 JSON(dict)을 돌려준다. 실패하면 ApiError."""
    tok = tok or token()
    params = dict(params or {})
    params["access_token"] = tok
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(_url(path) + "?" + data.decode(), method="GET")
    else:
        req = urllib.request.Request(_url(path), data=data, method="POST")
    last = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            last = f"HTTP {e.code}: {_scrub(body, tok)[:800]}"
            # 4xx 는 다시 해도 같으므로 바로 멈춘다 (429 제외).
            if 400 <= e.code < 500 and e.code != 429:
                break
        except Exception as e:  # 네트워크 오류
            last = _scrub(str(e), tok)
        time.sleep(5 * (attempt + 1))
    raise ApiError(f"{method} {path} 실패 - {last}")


def me():
    """연결된 계정의 user_id, username."""
    return call("GET", "me", {"fields": "user_id,username,account_type"})


def log(msg):
    print(msg, flush=True)


def fail(msg):
    print(f"::error::{msg}", flush=True)
    sys.exit(1)
