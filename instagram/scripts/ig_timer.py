"""대기열에서 가장 먼저 올릴 게시물과 기다릴 시간을 계산한다 (GitHub Actions 출력 형식).

GitHub 의 예약 실행(cron)은 늦거나 건너뛸 수 있어서, 이 스크립트로 게시 시각까지
기다렸다가 게시 워크플로를 직접 실행한다. 한 번에 최대 MAX_WAIT 초만 기다리고,
더 남았으면 다시 자신을 실행한다.
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ig_publish import KST, parse_time  # noqa: E402

MAX_WAIT = 5 * 3600 + 30 * 60  # 5시간 30분 (작업 한 번의 제한은 6시간)


def main(queue="instagram/queue"):
    now = dt.datetime.now(KST)
    best = None
    for folder in sorted(p for p in Path(queue).iterdir() if p.is_dir()):
        at = folder / "publish_at.txt"
        if not at.exists() or (folder / "last_error.txt").exists():
            continue
        try:
            when = parse_time(at.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if best is None or when < best[1]:
            best = (folder.name, when)
    if best is None:
        print("folder=")
        return
    wait = max(0, int((best[1] - now).total_seconds()))
    due = wait <= MAX_WAIT
    print(f"folder={best[0]}")
    print(f"wait={min(wait, MAX_WAIT)}")
    print(f"due={'true' if due else 'false'}")
    print(f"when={best[1].isoformat()}", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:])
