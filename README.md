# 🌐 Co-op Hub Web Tracker

싱글 플레이 게임을 **친구와 함께 하는 Co-op 게임으로 바꿔 주는 프로젝트**를 추적하는 무료 정적 웹사이트입니다.
[`cranebeaker/coop-anything`](https://github.com/cranebeaker/coop-anything) 디렉터리의 **370종 이상 게임 · 약 600개 프로젝트**(매 6시간 자동 동기화)를 0~100점 코옵 준비도로 채점해 보여 주고, PC용 **Co-op Hub** 유틸리티로 자연스럽게 유입시킵니다.

- **서버비 0원** — GitHub Pages에 그대로 올리는 정적 사이트 (DB·API·백엔드 없음)
- **6시간마다 자동 갱신** — GitHub Actions 스카우트가 디렉터리 + 저장소 스타/최근 커밋 + 스팀 리뷰 수를 갱신
- **스팀 판매량 추정** — 게임별 스팀 리뷰 수로 추정 판매량(Boxleiter)을 계산해 배지로 보여 주고, 판매량·리뷰 순 정렬 지원
- **한/영 전환** — 기본 한국어, 우측 상단 버튼으로 English (선택은 브라우저에 저장)
- **공식 링크만 연결** — 실행 파일은 절대 직접 배포하지 않습니다
- **SaveTime 교차 안내** — 점수 기준 아래 얇은 안내 카드로 자매 앱 SaveTime(세이브 백업)을 소개합니다. 링크는 `assets/js/app.js`의 `PROMO.savetimeUrl` 상수만 채우면 열리고, 비어 있으면 링크 없이 문구만 보입니다
- **UI (2026-12-20)** — 네온 그라데이션·보라 포인트·이모지를 걷어내고 SteamDB / Modrinth / Linear 계열의 뉴트럴 다크 슬레이트 테마로 정리 (포인트 색 1개 `#4c8dff`)

미리보기 이미지는 워크스페이스의 `downloads/coophub_web_pc_top.png` · `coophub_web_pc_results.png` · `coophub_web_mobile_top.png` · `coophub_web_mobile_results.png` 등에 있습니다.

---

## 1. 폴더 구조

```
coop-hub-web/
├─ index.html                     # 한 페이지 (히어로 · KPI · 트래커 · 피드 · 안전 · 점수 기준)
├─ assets/
│  ├─ css/style.css               # 뉴트럴 다크-슬레이트 테마(포인트 1색), 반응형 (모바일 390px까지)
│  ├─ js/i18n.js                  # 한국어/영어 문구 사전
│  ├─ js/scoring.js               # 점수 등급·정렬·표시 로직
│  ├─ js/app.js                   # 데이터 로딩, 검색·필터, 카드, 상세/CTA 모달
│  └─ img/favicon.svg
├─ data/
│  ├─ directory.source.json       # 업스트림 원본 그대로 (cranebeaker/coop-anything)
│  ├─ directory.json              # 웹용 가공본 (점수·활동일·스팀 추정치 포함) ← 사이트가 읽는 파일
│  ├─ meta.json                   # KPI·분포·최근 활동 피드
│  ├─ changelog.json              # 스카우트가 남기는 변경 이력
│  ├─ github-cache.json           # 저장소 스타/마지막 커밋 캐시 (스카우트 산출물)
│  └─ steam-cache.json            # 게임별 스팀 AppID·리뷰 수·가격 캐시 (스카우트 산출물)
├─ scripts/
│  ├─ build_data.py               # 원본 → directory.json + meta.json
│  ├─ scout.py                    # 디렉터리 동기화 + GitHub API + 스팀 리뷰 갱신 + 변경 기록
│  ├─ fetch_steam_stats.py        # 스팀 AppID·리뷰·가격 수집 (스카우트가 6시간마다 호출)
│  ├─ steam_stats.py              # 이름 매칭 + 추정 판매량 계산 (네트워크 없음)
│  ├─ steam_overrides.json        # 검색으로 못 찾는 게임의 수동 AppID / 제외 목록
│  ├─ scoring.py                  # 점수 규칙 (Python)
│  └─ github_repos.py             # URL → owner/repo 추출
├─ tests/                         # pytest 단위 + Playwright 브라우저 테스트
└─ .github/workflows/
   └─ scout.yml                   # 6시간마다 스카우트 → 커밋 → Pages 리빌드 트리거
```

## 2. 로컬에서 보기

```bash
cd coop-hub-web
python -m http.server 8000
# 브라우저에서 http://localhost:8000
```

`index.html`을 파일로 직접 열면 `fetch()`가 막히므로 반드시 로컬 서버로 엽니다.

## 3. 데이터 다시 만들기

```bash
python scripts/build_data.py            # data/directory.source.json → directory.json, meta.json
python scripts/scout.py --offline       # 캐시만 반영해 재빌드
python scripts/scout.py --limit 50      # 실제 스카우트 (GITHUB_TOKEN 권장)

python scripts/fetch_steam_stats.py     # 스팀 리뷰·가격이 오래된 게임만 갱신
python scripts/fetch_steam_stats.py --missing-only --force   # 스팀 정보가 없는 게임만 채우기
python scripts/fetch_steam_stats.py --only "Halo"            # 한 게임만 확인
python scripts/fetch_steam_stats.py --dry-run                # 네트워크 없이 대상만 확인
```

`fetch_steam_stats.py`는 게임마다

1. 스팀 상점 검색 API로 **진짜 AppID**를 찾고(정확 일치 → 에디션 이름 제거 일치 → 접두 일치 순, 애매하면 매칭하지 않음),
2. 스팀 상점 앱 정보(`appdetails`의 `recommendations.total`·가격·무료 여부)를 먼저 시도하고, 리뷰 수가 없으면 스팀 공식 리뷰 API(`appreviews`), 그다음 SteamSpy가 공개하는 스팀 긍정/부정 리뷰 수를 폴백으로 씁니다(긍정률과 소유자 구간 보정도 SteamSpy를 보조 활용),
3. 실패하면 **직전 값을 그대로 둡니다**(`last_error`만 기록). 오래된 게임부터 `--max-age-hours`(기본 72시간)만큼씩 나눠 갱신하므로 6시간 스카우트가 조금씩 전체를 채웁니다.

검색으로 잘못 잡히는 게임(예: `Skyrim` → 스페셜 에디션, 리마스터만 있는 작품, 스팀에 없는 콘솔 독점작)은 `scripts/steam_overrides.json`에서 AppID를 고정하거나 `0`으로 제외합니다.

`scout.py`는

1. 업스트림 `data/directory.yaml`을 받아 **바뀐 경우에만** `directory.source.json`을 교체하고,
2. 디렉터리가 가리키는 GitHub 저장소의 **스타 수 · 마지막 푸시 · 아카이브 여부**를 GitHub REST API로 읽고,
3. 변화(스타 증감, 새 커밋, 아카이브, 저장소 소실, 신규/삭제/상태 변경 프로젝트)를 `changelog.json`에 남기고,
4. `directory.json` / `meta.json`을 다시 만듭니다.

API 예절: `X-RateLimit-Remaining`을 보고 **여유분을 남긴 채** 중단하고, `Retry-After`·`X-RateLimit-Reset`을 존중하며, 5xx는 지수 백오프로 재시도, 404는 `missing`으로 표시합니다. 한 번에 전부 긁지 않고 오래된 저장소부터(`--max-age-hours`, 기본 18시간) 조금씩 갱신하므로 토큰이 없어도 여러 번의 실행으로 전체가 채워집니다. 트래픽은 저장소당 1회 호출뿐입니다.

## 4. GitHub Pages 배포 (서버비 0원)

> **지금 이 저장소가 돌아가는 방식** — Public 저장소 `nixnox71/coop-hub-web`의 **Settings → Pages → Source: Deploy from a branch → `main` / `/ (root)`** 로 배포되어 있습니다. 즉 `main`에 푸시한 정적 파일이 그대로 사이트가 되고, `data/` 는 푸시 시점의 빌드 결과입니다(서버에서 다시 빌드하지 않음). `scout.yml`이 6시간마다 `data/`를 갱신·커밋하고 Pages 빌드를 트리거합니다.
> 별도 GitHub Actions 배포 워크플로를 추가해 운영할 경우 아래 절차를 따릅니다.

1. 새 저장소를 만들고 이 폴더의 내용을 그대로 올립니다 (`index.html`이 루트에 오도록).
2. **Settings → Pages → Build and deployment → Source: Deploy from a branch (`main` / `/ (root)`)** 를 선택합니다.
3. `main` 브랜치에 푸시하면 `https://<아이디>.github.io/<저장소>/` 로 바로 열립니다.
4. **Actions → Scout → Run workflow** 로 첫 스카우트를 한 번 돌리면 스타·최근 커밋·스팀 리뷰가 채워집니다.
   (워크플로는 `GITHUB_TOKEN`을 자동으로 쓰므로 별도 시크릿 설정이 필요 없습니다.)

브랜치 배포로 운영할 때의 데이터 갱신은 로컬에서 `scripts/scout.py` → `scripts/build_data.py` 를 돌리고 `data/` 를 커밋·푸시하면 됩니다.

> 저장소를 만들지 않고 로컬에서만 검증하려면 `python -m http.server`만으로 충분합니다.

## 5. 점수(0~100) 규칙

점수는 **"지금 친구와 바로 시작할 수 있는가"**를 나타냅니다. 상태가 점수 구간을 정하고, 그 안에서 세부 요소가 점수를 움직입니다.

| 상태 | 점수 구간 | 뜻 |
|---|---|---|
| 공식 코옵 (`official`) | 90–100 | 게임에 코옵이 기본 포함 |
| 플레이 가능 (`playable`) | 70–89 | 모드/패치로 끝까지 함께 플레이 가능 |
| 부분 지원 (`partial`) | 50–69 | 일부 모드·구간만, 또는 제약 있음 |
| 알파 (`alpha`) | 32–49 | 플레이 가능하지만 불안정 |
| 프로토타입 (`prototype`) | 18–31 | 실험 단계 |
| 중단 (`abandoned`) | 8–17 | 개발 중단 |
| 코옵 없음 (`none`) | 3–7 | 근거 없음 |
| 미확인 (`unknown`) | 0–2 | 정보 부족 |

세부 가중치: **QA 검증 30% · 공유 범위 30% · 최근 활동 20% · 오픈소스 10% · 정보 충실도 10%**.
최근 활동은 디렉터리의 마지막 활동과 GitHub 저장소의 마지막 푸시 중 더 최근 것을 사용합니다. 모르는 정보는 높게 잡지 않고 낮게 잡습니다.

## 6. 화면 기능

- **KPI 바**: 추적 프로젝트/게임 수, 바로 플레이 가능 수, 최근 7일·30일 활동, 마지막 갱신
- **검색**: 게임명·모드명·엔진·메모(공백으로 여러 단어 AND)
- **필터**: 상태 4구간 · 엔진(상위 28개 + 기타) · 오픈소스 여부 · 정렬(점수/추정 판매량/리뷰/최근 활동/이름)
- **스팀 배지**: 카드마다 `📦 ~추정 판매량`·`💬 리뷰 수`(리뷰 수 기반 추정치라는 안내는 목록 상단 한 줄 + 툴팁)
- **판매량 큰 빈집**: 칩 한 번으로 `중단·미지원 × 추정 판매량 순` — “사람은 많은데 코옵이 아직 없는 게임”을 바로 확인
- **카드**: 점수 링·바, 상태 배지, 엔진, 인원, 연결 방식, 최근 활동, GitHub 스타
- **상세 모달**: 점수 구성 5개 바, 공유 범위 5항목, **스팀 판매·리뷰(추정) 구역**, 프로젝트 정보, 원문 노트, 공식 링크·출처, "이 게임 원클릭 설치 (Co-op Hub PC)" 안내
- **PC CTA**: 히어로·배너·상세 모달에서 PC 유틸리티 소개 모달로 유입
- **최근 변경 피드**: 스카우트가 감지한 스타 변화·새 커밋·상태 변경
- **안전 안내**: 공식 링크만, 실행 파일 주의, 안티치트 주의, 백업 권장

## 7. 테스트

```bash
python -m pip install pytest pyyaml playwright
python -m pytest tests -q                     # 104개 (단위 + 브라우저)
python -m pytest tests/test_site_e2e.py -q    # 브라우저만
```

- `test_scoring.py` — 점수 구간·가중치·날짜 파싱·집계
- `test_build_data.py` — 빌드 산출물 형태, 문구 절단, 캐시 병합, 잘못된 원본 거부
- `test_steam_stats.py` — 스팀 이름 매칭, 추정 판매량 공식(연도/가격/무료/SteamSpy 상한), 캐시 유지·차단 규칙, 빌드 결합
- `test_scout.py` — 저장소 추출, YAML 파싱, 404/403/5xx 처리, 예산·선택 로직, 변경 이력
- `test_site_e2e.py` — 로컬 서버 + Playwright로 **데스크톱 1440×900 / 모바일 390×844**에서 검색·필터·한영 전환·상세 모달·CTA 모달·더 보기·**스팀 배지·판매량 정렬·빈집 칩**, JS 콘솔 에러 0건·가로 넘침 0건 확인

Playwright 브라우저가 없으면 `python -m playwright install chromium` 후 실행합니다.

## 8. 데이터 출처와 주의

- 데이터: [`4lwayz/portwatch-vi`](https://github.com/4lwayz/portwatch-vi)의 운영 방식을 참고해 제작했으며, 실제 카탈로그는 **cranebeaker/coop-anything**(MIT)에서 가져옵니다.
- **스팀 판매량은 추정치입니다.** 스팀은 게임별 판매량을 공개하지 않으므로, 공개 리뷰 수에 출시 연도·가격·무료 여부로 보정한 배수(Boxleiter, 대략 32~90배)를 곱해 계산합니다. 실제 판매량과 다를 수 있고, 리뷰 자체가 없는 게임은 `스팀 정보 없음`으로 표시합니다.
- 이 사이트는 비공식 팬 사이트로, 게임·상표·모드의 권리는 각 권리자에게 있습니다.
- 실행 파일을 직접 배포·미러링하지 않으며, 항상 제작자의 공식 배포처로만 연결합니다.
