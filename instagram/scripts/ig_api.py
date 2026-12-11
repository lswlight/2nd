"""Instagram API 공통 도우미.

두 가지 토큰을 모두 받는다.
- 통합 로그인(Unified login) / 시스템 사용자 토큰: 보통 "EA" 로 시작, graph.facebook.com 사용, 만료 없음.
- Instagram 로그인 토큰: "IG" 로 시작, graph.instagram.com 사용, 60일마다 갱신.

표준 라이브러리만 쓴다. 토큰은 환경 변수 IG_ACCESS_TOKEN 에서만 읽고 로그에 찍지 않는다.
선택 환경 변수:
  IG_USER_ID     게시할 인스타 계정의 ID (비우면 자동으로 찾음)
  IG_USERNAME    계정이 여러 개 잡힐 때 고를 사용자 이름 (예: yswlight)
  IG_API_HOST    호스트를 직접 지정할 때 (예: https://graph.facebook.com)
  GRAPH_VERSION  예: v24.0 (비우면 기본 버전)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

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


def is_instagram_login(tok=None):
    """Instagram 로그인 방식 토큰이면 True (60일 갱신 필요)."""
    host = os.environ.get("IG_API_HOST", "").strip()
    if host:
        return "graph.instagram.com" in host
    return (tok or token()).startswith("IG")


def _host(tok):
    host = os.environ.get("IG_API_HOST", "").strip().rstrip("/")
    if host:
        return host
    return "https://graph.instagram.com" if is_instagram_login(tok) else "https://graph.facebook.com"


def _url(path, tok):
    path = path.lstrip("/")
    base = _host(tok)
    return f"{base}/{VERSION}/{path}" if VERSION else f"{base}/{path}"


def _scrub(text, tok):
    return text.replace(tok, "***") if tok else text


def call(method, path, params=None, tok=None, retries=2):
    """GET/POST 호출. 응답 JSON(dict)을 돌려준다. 실패하면 ApiError."""
    tok = tok or token()
    params = dict(params or {})
    params["access_token"] = tok
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(_url(path, tok) + "?" + data.decode(), method="GET")
    else:
        req = urllib.request.Request(_url(path, tok), data=data, method="POST")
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


def _try(path, params):
    try:
        return call("GET", path, params, retries=0)
    except ApiError as e:
        log(f"  (확인: {path} 에서 찾지 못함 - {str(e)[:200]})")
        return {}


def find_ig_accounts():
    """통합 로그인 토큰으로 연결된 인스타 계정 후보를 찾는다. [(id, username), ...]"""
    found = {}
    res = _try("me/assigned_instagram_accounts", {"fields": "id,username"})
    for a in res.get("data", []):
        if a.get("id"):
            found[a["id"]] = a.get("username")
    if not found:
        res = _try("me/accounts", {"fields": "instagram_business_account{id,username}"})
        for page in res.get("data", []):
            a = page.get("instagram_business_account") or {}
            if a.get("id"):
                found[a["id"]] = a.get("username")
    return list(found.items())


def me():
    """게시할 계정의 user_id, username."""
    tok = token()
    if is_instagram_login(tok):
        r = call("GET", "me", {"fields": "user_id,username,account_type"})
        return {"user_id": r.get("user_id") or r.get("id"), "username": r.get("username"),
                "account_type": r.get("account_type")}

    uid = os.environ.get("IG_USER_ID", "").strip()
    if not uid:
        want = os.environ.get("IG_USERNAME", "").strip().lstrip("@").lower()
        cands = find_ig_accounts()
        if want:
            cands = [c for c in cands if (c[1] or "").lower() == want] or cands
        if not cands:
            raise ApiError(
                "토큰으로 인스타 계정을 찾지 못했습니다. 토큰을 만들 때 Instagram 계정을 자산으로 "
                "선택했는지 확인하거나, 저장소 변수 IG_USER_ID 에 계정 ID를 넣어 주세요."
            )
        if len(cands) > 1:
            names = ", ".join(f"@{n} ({i})" for i, n in cands)
            raise ApiError(f"인스타 계정이 여러 개입니다: {names}. 저장소 변수 IG_USERNAME 을 정해 주세요.")
        uid = cands[0][0]
    info = call("GET", uid, {"fields": "username"})
    return {"user_id": uid, "username": info.get("username"), "account_type": "통합 로그인"}


def log(msg):
    print(msg, flush=True)


def fail(msg):
    print(f"::error::{msg}", flush=True)
    sys.exit(1)
