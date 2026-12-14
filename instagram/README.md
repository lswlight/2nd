# 인스타그램 자동 게시 (@yswlight)

인스타그램 공식 API(통합 로그인 또는 Instagram 로그인, 페이스북 페이지 필요 없음)와 GitHub Actions로
게시물·릴스를 무료로 올리는 연결입니다.

## 구조

| 위치 | 하는 일 |
|---|---|
| `instagram/queue/<이름>/` | 올릴 게시물 하나 = 폴더 하나 |
| `instagram/posted/` | 올린 뒤 남는 기록(캡션, 게시물 주소). 미디어 파일은 용량을 아끼려고 지웁니다 |
| `.github/workflows/instagram-publish.yml` | 대기열에서 시각이 된 게시물을 올림. 수동 실행도 가능 (30분 예약 실행은 늦거나 건너뛸 수 있어 보조용) |
| `.github/workflows/instagram-timer.yml` | 대기열에 게시물이 들어오면 게시 시각까지 기다렸다가 '인스타 게시'를 바로 실행 (길면 5시간 30분씩 이어서 기다림) |
| `.github/workflows/instagram-token.yml` | 매주 월요일 연결 확인(Instagram 로그인 토큰이면 60일 연장). 수동 실행 `check` |

### 게시물 폴더

```
instagram/queue/2026-12-12_market/
  caption.txt      캡션 (2200자, 해시태그 30개 이하)
  publish_at.txt   2026-12-12 19:00   ← 한국 시간. 이 파일이 있어야만 올라갑니다
  video.mp4        영상 1개 → 릴스 (cover.jpg 를 넣으면 표지)
  1.jpg            사진 1장 → 사진 게시물, 2~10장 → 캐러셀
```

- `publish_at.txt` 가 없으면 초안이라 절대 올리지 않습니다.
- 사진은 JPEG만 됩니다(인스타그램 API 제한).
- 실패하면 폴더에 `last_error.txt` 가 생기고 `publish_at.txt` 는 지워져 다시 시도하지 않습니다.
- 인스타그램은 미디어를 공개 주소에서 가져가므로, 올리는 순간 GitHub Pages에
  추측하기 어려운 주소로 잠깐 공개합니다. 이 저장소가 공개 저장소라 대기열 파일도 공개된다는 점만 알아 두세요.

## 처음 한 번만 할 일 (휴대폰 브라우저)

토큰은 비밀번호와 같습니다. **채팅창이나 다른 곳에 붙여 넣지 말고 GitHub 시크릿에만 저장하세요.**

1. **프로페셔널 계정 확인**: 인스타 앱 > 프로필 > ☰ > 설정 및 활동 > 계정 유형 및 도구 >
   프로페셔널 계정으로 전환 > 크리에이터. 이미 크리에이터·비즈니스 계정이면 건너뜁니다. 계정은 공개여야 합니다.
2. **Meta 개발자 앱 만들기**: developers.facebook.com > 내 앱 > 앱 만들기 > 사용 사례 "Instagram에서 메시지 및 콘텐츠 관리".
   새 앱은 "Instagram 로그인 API"를 쓸 수 없고 **통합 로그인(Unified login)** 만 됩니다. 비즈니스 포트폴리오를 만들어 앱에 연결합니다.
3. **만료 없는 토큰(시스템 사용자 토큰) 받기**: 통합 로그인 토큰은 만료가 없어 60일 갱신이 필요 없습니다.
   - 권한: `instagram_basic`, `instagram_content_publish` (게시에 필요한 최소)
   - 자산: Instagram 계정 @yswlight 를 꼭 선택
   - 받는 방법은 두 가지입니다. ① 비즈니스 설정 > 사용자 > 시스템 사용자에서 시스템 사용자를 만들고, 앱과
     Instagram 계정을 자산으로 지정한 뒤 "새 토큰 생성"(만료: 안 함). ② 앱 대시보드 "API setup with Unified login"에서
     구성을 만든 뒤 로그인 URL로 로그인해 받은 코드를 토큰으로 교환.
4. **토큰 저장**: github.com/lswlight/2nd > Settings > Secrets and variables > Actions >
   New repository secret > Name `IG_ACCESS_TOKEN`, Secret 칸에 붙여 넣고 저장.
5. **(Instagram 로그인 토큰일 때만)** 자동 연장용 GitHub 토큰 `GH_SECRETS_TOKEN`. 통합 로그인 토큰이면 건너뜁니다.
   필요할 때: github.com/settings/personal-access-tokens/new > Fine-grained token > `lswlight/2nd` 만 >
   Secrets: Read and write > 4번과 같은 곳에 `GH_SECRETS_TOKEN` 으로 저장.
6. **GitHub Pages 켜기**: lswlight/2nd > Settings > Pages > Build and deployment > Source: **GitHub Actions**.
7. **연결 확인**: lswlight/2nd > Actions > "인스타 연결 확인·토큰 갱신" > Run workflow > mode `check` > Run.
   로그에 `연결 성공: @yswlight` 가 보이면 끝입니다.
   계정을 못 찾는다고 나오면 Settings > Secrets and variables > Actions > Variables 탭에
   `IG_USER_ID`(인스타 계정 ID)를 넣고 다시 실행합니다.

## 알아 둘 점

- 통합 로그인 토큰은 만료가 없습니다. 매주 월요일 연결만 확인합니다.
  (예전 Instagram 로그인 토큰을 쓰면 60일짜리라 매주 자동으로 연장합니다.)
- API로 올릴 수 있는 게시물은 24시간에 100개(캐러셀은 1개로 계산)입니다.
- 앱은 개발 모드 그대로 본인 계정에 올릴 수 있습니다(본인 계정만 쓰면 앱 검토가 필요 없음).
  혹시 올린 게시물이 다른 사람에게 안 보이면 앱을 Live 모드로 바꾸고, 개인정보처리방침 주소에
  `https://github.com/lswlight/2nd/blob/main/instagram/PRIVACY.md` 를 넣으면 됩니다.
