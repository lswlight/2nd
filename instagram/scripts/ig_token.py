"""연결 확인과 장기 토큰 갱신.

  python ig_token.py check     연결된 계정과 게시 한도만 확인 (아무것도 바꾸지 않음)
  python ig_token.py refresh   Instagram 로그인 토큰이면 60일 연장 (통합 로그인 토큰은 만료가 없어 확인만). 새 토큰 글자가 달라지면 GITHUB_ENV 로 넘겨
                               다음 단계에서 시크릿을 바꾼다.

장기 토큰은 발급 후 24시간이 지나야 갱신할 수 있고, 60일 안에 갱신하지 않으면 만료된다.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ig_api  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))


def check():
    account = ig_api.me()
    user_id = account.get("user_id") or account.get("id")
    ig_api.log(f"연결 성공: @{account.get('username')} (계정 유형: {account.get('account_type', '?')})")
    try:
        limit = ig_api.call("GET", f"{user_id}/content_publishing_limit", {"fields": "quota_usage,config"})
        ig_api.log(f"게시 한도: {json.dumps(limit.get('data', limit), ensure_ascii=False)}")
    except ig_api.ApiError as e:
        print(f"::warning::게시 한도를 읽지 못했습니다. 게시 권한(instagram_business_content_publish)을 확인하세요. {e}")
    return account


def refresh(state_file):
    old = ig_api.token()
    check()
    Path(state_file).parent.mkdir(parents=True, exist_ok=True)
    if not ig_api.is_instagram_login(old):
        # 통합 로그인(시스템 사용자) 토큰은 만료가 없어 갱신하지 않는다.
        ig_api.log("통합 로그인 토큰이라 만료가 없습니다. 갱신하지 않고 연결만 확인했습니다.")
        Path(state_file).write_text(
            f"마지막 연결 확인: {dt.datetime.now(KST):%Y-%m-%d %H:%M} KST (만료 없는 토큰)\n",
            encoding="utf-8",
        )
        return
    res = ig_api.call(
        "GET", "refresh_access_token", {"grant_type": "ig_refresh_token"}, tok=old
    )
    new = res.get("access_token", "")
    days = int(res.get("expires_in", 0)) // 86400
    if not new:
        ig_api.fail("갱신 응답에 토큰이 없습니다.")
    print(f"::add-mask::{new}", flush=True)
    ig_api.log(f"토큰 갱신 완료: 앞으로 약 {days}일 사용 가능")
    changed = new != old
    env = os.environ.get("GITHUB_ENV")
    if changed and env:
        with open(env, "a", encoding="utf-8") as f:
            f.write(f"NEW_IG_TOKEN={new}\n")
    ig_api.log("새 토큰 글자가 바뀌었습니다. 시크릿을 새 값으로 바꿉니다." if changed else "토큰 글자는 그대로입니다.")
    Path(state_file).parent.mkdir(parents=True, exist_ok=True)
    Path(state_file).write_text(
        f"마지막 토큰 갱신: {dt.datetime.now(KST):%Y-%m-%d %H:%M} KST, 남은 기간 약 {days}일\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    try:
        if len(sys.argv) >= 2 and sys.argv[1] == "check":
            check()
        elif len(sys.argv) == 3 and sys.argv[1] == "refresh":
            refresh(sys.argv[2])
        else:
            print(__doc__)
            sys.exit(2)
    except ig_api.ApiError as e:
        ig_api.fail(str(e))
