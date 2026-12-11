"""인스타그램 대기열 게시 스크립트.

대기열 구조 (게시물 하나 = 폴더 하나):

  instagram/queue/<이름>/
    caption.txt      캡션 (선택, 2200자 이하, 해시태그 30개 이하)
    publish_at.txt   게시 시각, 예: 2026-12-12 19:00  (한국 시간). 이 파일이 없으면 초안이라 올리지 않는다.
    video.mp4        영상 1개면 릴스
    cover.jpg        릴스 표지 (선택)
    1.jpg 2.jpg ...  사진 1장이면 사진 게시물, 2~10장이면 캐러셀 (파일 이름 순서)
    options.json     선택: {"share_to_feed": true, "thumb_offset": 1000}

명령:
  python ig_publish.py stage   <queue_dir> <site_dir> <manifest>   올릴 게시물을 골라 미디어를 사이트 폴더에 복사
  python ig_publish.py publish <queue_dir> <posted_dir> <manifest> <base_url>
"""
import datetime as dt
import json
import os
import secrets
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ig_api  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
VIDEO_EXT = {".mp4", ".mov"}
IMAGE_EXT = {".jpg", ".jpeg"}
CAPTION_MAX = 2200
HASHTAG_MAX = 30


def parse_time(text):
    text = text.strip().splitlines()[0].strip() if text.strip() else ""
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"publish_at.txt 형식을 읽을 수 없습니다: {text!r} (예: 2026-12-12 19:00)")
    return when if when.tzinfo else when.replace(tzinfo=KST)


def describe(folder: Path):
    """폴더를 읽어 게시물 종류와 파일 목록을 돌려준다."""
    files = sorted(p for p in folder.iterdir() if p.is_file())
    videos = [p for p in files if p.suffix.lower() in VIDEO_EXT]
    images = [p for p in files if p.suffix.lower() in IMAGE_EXT and p.stem.lower() != "cover"]
    cover = next((p for p in files if p.stem.lower() == "cover" and p.suffix.lower() in IMAGE_EXT), None)
    others = [p for p in files if p.suffix.lower() in {".png", ".webp", ".heic", ".gif"}]
    if others:
        raise ValueError(f"JPEG만 올릴 수 있습니다. 바꿔 주세요: {', '.join(p.name for p in others)}")
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip() if (folder / "caption.txt").exists() else ""
    if len(caption) > CAPTION_MAX:
        raise ValueError(f"캡션이 {len(caption)}자입니다. {CAPTION_MAX}자 이하로 줄여 주세요.")
    if caption.count("#") > HASHTAG_MAX:
        raise ValueError(f"해시태그가 {HASHTAG_MAX}개를 넘습니다.")
    options = json.loads((folder / "options.json").read_text(encoding="utf-8")) if (folder / "options.json").exists() else {}
    if videos and images:
        raise ValueError("영상과 사진을 한 게시물에 섞을 수 없습니다 (사진 캐러셀만 지원).")
    if len(videos) > 1:
        raise ValueError("릴스는 영상 1개만 넣어 주세요.")
    if videos:
        kind, media = "REELS", videos
    elif len(images) == 1:
        kind, media = "IMAGE", images
    elif 2 <= len(images) <= 10:
        kind, media = "CAROUSEL", images
    elif not images:
        raise ValueError("올릴 사진(.jpg)이나 영상(.mp4)이 없습니다.")
    else:
        raise ValueError("캐러셀은 사진 10장까지입니다.")
    return {"kind": kind, "media": media, "cover": cover, "caption": caption, "options": options}


def due_folders(queue: Path, force: str):
    now = dt.datetime.now(KST)
    out = []
    for folder in sorted(p for p in queue.iterdir() if p.is_dir()):
        if force:
            if folder.name == force:
                out.append(folder)
            continue
        at = folder / "publish_at.txt"
        if not at.exists():
            continue  # 초안
        try:
            when = parse_time(at.read_text(encoding="utf-8"))
        except ValueError as e:
            record_error(folder, str(e))
            continue
        if when <= now:
            out.append(folder)
    if force and not out:
        ig_api.fail(f"대기열에 '{force}' 폴더가 없습니다.")
    return out


def record_error(folder: Path, msg: str):
    """실패한 게시물은 다시 시도되지 않도록 publish_at.txt 를 지우고 이유를 남긴다."""
    (folder / "last_error.txt").write_text(
        f"{dt.datetime.now(KST):%Y-%m-%d %H:%M} KST\n{msg}\n", encoding="utf-8"
    )
    at = folder / "publish_at.txt"
    if at.exists():
        at.unlink()
    print(f"::warning::{folder.name}: {msg}", flush=True)


def _output(count):
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"count={count}\n")


def stage(queue_dir, site_dir, manifest_path):
    queue, site = Path(queue_dir), Path(site_dir)
    force = os.environ.get("FORCE_FOLDER", "").strip()
    if not os.environ.get("IG_ACCESS_TOKEN", "").strip():
        print("::warning::IG_ACCESS_TOKEN 시크릿이 아직 없어 게시하지 않습니다.", flush=True)
        Path(manifest_path).write_text("[]", encoding="utf-8")
        _output(0)
        return
    site.mkdir(parents=True, exist_ok=True)
    (site / "index.html").write_text("<!doctype html><title>media</title>", encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    manifest = []
    for folder in due_folders(queue, force):
        try:
            info = describe(folder)
        except ValueError as e:
            record_error(folder, str(e))
            continue
        # 추측하기 어려운 경로로 복사한다.
        slot = secrets.token_hex(8)
        dest = site / "m" / slot
        dest.mkdir(parents=True)
        files = info["media"] + ([info["cover"]] if info["cover"] else [])
        for p in files:
            shutil.copy2(p, dest / p.name)
        manifest.append({"folder": folder.name, "slot": slot})
        ig_api.log(f"게시 예정: {folder.name} ({info['kind']}, 파일 {len(info['media'])}개)")
    Path(manifest_path).write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    _output(len(manifest))
    ig_api.log(f"올릴 게시물 {len(manifest)}개")


def wait_public(url, timeout=300):
    """GitHub Pages 에 파일이 실제로 열리는지 확인한다."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(10)
    raise ig_api.ApiError(f"공개 주소가 열리지 않습니다: {url}")


def wait_container(cid, timeout):
    end = time.time() + timeout
    status = "?"
    while time.time() < end:
        res = ig_api.call("GET", cid, {"fields": "status_code,status"})
        status = res.get("status_code", "?")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise ig_api.ApiError(f"미디어 처리 실패 ({status}): {res.get('status', '')}")
        time.sleep(15)
    raise ig_api.ApiError(f"미디어 처리가 시간 안에 끝나지 않았습니다 (마지막 상태 {status})")


def publish_one(user_id, info, base):
    def url_of(p):
        return f"{base}/{p.name}"

    for p in info["media"] + ([info["cover"]] if info["cover"] else []):
        wait_public(url_of(p))

    caption = info["caption"]
    opts = info["options"]
    if info["kind"] == "REELS":
        params = {"media_type": "REELS", "video_url": url_of(info["media"][0]), "caption": caption}
        if info["cover"]:
            params["cover_url"] = url_of(info["cover"])
        if "share_to_feed" in opts:
            params["share_to_feed"] = "true" if opts["share_to_feed"] else "false"
        if "thumb_offset" in opts:
            params["thumb_offset"] = str(int(opts["thumb_offset"]))
        cid = ig_api.call("POST", f"{user_id}/media", params)["id"]
        wait_container(cid, timeout=900)
    elif info["kind"] == "IMAGE":
        cid = ig_api.call("POST", f"{user_id}/media", {"image_url": url_of(info["media"][0]), "caption": caption})["id"]
        wait_container(cid, timeout=300)
    else:
        children = []
        for p in info["media"]:
            child = ig_api.call("POST", f"{user_id}/media", {"image_url": url_of(p), "is_carousel_item": "true"})["id"]
            wait_container(child, timeout=300)
            children.append(child)
        cid = ig_api.call(
            "POST", f"{user_id}/media", {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption}
        )["id"]
        wait_container(cid, timeout=300)

    media_id = ig_api.call("POST", f"{user_id}/media_publish", {"creation_id": cid})["id"]
    detail = {}
    try:
        detail = ig_api.call("GET", media_id, {"fields": "permalink,timestamp"})
    except ig_api.ApiError:
        pass
    return {"media_id": media_id, "permalink": detail.get("permalink"), "timestamp": detail.get("timestamp")}


def publish(queue_dir, posted_dir, manifest_path, base_url):
    queue, posted = Path(queue_dir), Path(posted_dir)
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if not manifest:
        ig_api.log("올릴 게시물이 없습니다.")
        return
    account = ig_api.me()
    user_id = account.get("user_id") or account.get("id")
    ig_api.log(f"연결된 계정: @{account.get('username')}")
    limit = ig_api.call("GET", f"{user_id}/content_publishing_limit", {"fields": "quota_usage,config"})
    ig_api.log(f"최근 24시간 게시 사용량: {json.dumps(limit.get('data', limit), ensure_ascii=False)}")

    failures = 0
    for item in manifest:
        folder = queue / item["folder"]
        base = f"{base_url.rstrip('/')}/m/{item['slot']}"
        try:
            info = describe(folder)
            result = publish_one(user_id, info, base)
        except (ig_api.ApiError, ValueError, KeyError) as e:
            failures += 1
            record_error(folder, str(e))
            continue
        # 게시 완료: 미디어 파일은 지우고(저장소 용량 절약) 기록만 남긴다.
        result["account"] = account.get("username")
        result["kind"] = info["kind"]
        stamp = dt.datetime.now(KST).strftime("%Y-%m-%d_%H%M")
        dest = posted / f"{stamp}_{folder.name}"
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("caption.txt", "options.json"):
            if (folder / name).exists():
                shutil.copy2(folder / name, dest / name)
        (dest / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        shutil.rmtree(folder)
        ig_api.log(f"게시 완료: {item['folder']} -> {result.get('permalink') or result['media_id']}")
    if failures:
        ig_api.fail(f"{failures}개 게시물이 실패했습니다. 각 폴더의 last_error.txt 를 확인하세요.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "stage" and len(sys.argv) == 5:
        stage(*sys.argv[2:5])
    elif cmd == "publish" and len(sys.argv) == 6:
        try:
            publish(*sys.argv[2:6])
        except ig_api.ApiError as e:
            ig_api.fail(str(e))
    else:
        print(__doc__)
        sys.exit(2)
