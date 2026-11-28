# 🌐 Co-op Hub Web Tracker

싱글 플레이 게임을 **친구와 함께 하는 Co-op 게임으로 바꿔 주는 프로젝트**를 추적하는 무료 정적 웹사이트입니다.
[`cranebeaker/coop-anything`](https://github.com/cranebeaker/coop-anything) 디렉터리의 **369개 게임 · 587개 프로젝트**를 0~100점 코옵 준비도로 채점해 보여 주고, PC용 **Co-op Hub** 유틸리티로 자연스럽게 유입시킵니다.

- **서버비 0원** — GitHub Pages에 그대로 올리는 정적 사이트 (DB·API·백엔드 없음)
- **6시간마다 자동 갱신** — GitHub Actions 스카우트가 디렉터리 + 저장소 스타/최근 커밋을 갱신
- **한/영 전환** — 기본 한국어, 우측 상단 버튼으로 English (선택은 브라우저에 저장)
- **공식 링크만 연결** — 실행 파일은 절대 직접 배포하지 않습니다

미리보기 이미지는 워크스페이스의 `downloads/coophub-web-preview-desktop.png`(데스크톱), `downloads/coophub-web-preview-mobile.png`(모바일)에 있습니다.

---

## 1. 폴더 구조

```
coop-hub-web/
├─ index.html                     # 한 페이지 (히어로 · KPI · 트래커 · 피드 · 안전 · 점수 기준)
├─ assets/
│  ├─ css/style.css               # 다크 게이밍 테마, 반응형 (모바일 390px까지)
│  ├─ js/i18n.js                  # 한국어/영어 문구 사전
│  ├─ js/scoring.js               # 점수 등급·정렬·표시 로직
│  ├─ js/app.js                   # 데이터 로딩, 검색·필터, 카드, 상세/CTA 모달
│  └─ img/favicon.svg
├─ data/
│  ├─ directory.source.json       # 업스트림 원본 그대로 (cranebeaker/coop-anything)
│  ├─ directory.json              # 웹용 가공본 (점수·활동일 포함) ← 사이트가 읽는 파일
│  ├─ meta.json                   # KPI·분포·최근 활동 피드
│  ├─ changelog.json              # 스카우트가 남기는 변경 이력
│  └─ github-cache.json           # 저장소 스타/마지막 커밋 캐시 (스카우트 산출물)
├─ scripts/
│  ├─ build_data.py               # 원본 → directory.json + meta.json
│  ├─ scout.py                    # 디렉터리 동기화 + GitHub API 갱신 + 변경 기록
│  ├─ scoring.py                  # 점수 규칙 (Python)
│  └─ github_repos.py             # URL → owner/repo 추출
├─ tests/                         # pytest 단위 + Playwright 브라우저 테스트
└─ .github/workflows/
   ├─ scout.yml                   # 6시간마다 스카우트 → 커밋 → 배포
   └─ deploy.yml                  # GitHub Pages 배포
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
```

`scout.py`는

1. 업스트림 `data/directory.yaml`을 받아 **바뀐 경우에만** `directory.source.json`을 교체하고,
2. 디렉터리가 가리키는 GitHub 저장소의 **스타 수 · 마지막 푸시 · 아카이브 여부**를 GitHub REST API로 읽고,
3. 변화(스타 증감, 새 커밋, 아카이브, 저장소 소실, 신규/삭제/상태 변경 프로젝트)를 `changelog.json`에 남기고,
4. `directory.json` / `meta.json`을 다시 만듭니다.

API 예절: `X-RateLimit-Remaining`을 보고 **여유분을 남긴 채** 중단하고, `Retry-After`·`X-RateLimit-Reset`을 존중하며, 5xx는 지수 백오프로 재시도, 404는 `missing`으로 표시합니다. 한 번에 전부 긁지 않고 오래된 저장소부터(`--max-age-hours`, 기본 18시간) 조금씩 갱신하므로 토큰이 없어도 여러 번의 실행으로 전체가 채워집니다. 트래픽은 저장소당 1회 호출뿐입니다.

## 4. GitHub Pages 배포 (서버비 0원)

> **지금 이 저장소가 돌아가는 방식** — Public 저장소 `nixnox71/coop-hub-web`의 **Settings → Pages → Source: Deploy from a branch → `main` / `/ (root)`** 로 배포되어 있습니다. 즉 `main`에 푸시한 정적 파일이 그대로 사이트가 되고, `data/` 는 푸시 시점의 빌드 결과입니다(서버에서 다시 빌드하지 않음).
> 아래 2~4번은 `deploy.yml`·`scout.yml` 이 저장소에 들어 있는 경우(Actions 배포)의 절차입니다.

1. 새 저장소를 만들고 이 폴더의 내용을 그대로 올립니다 (`index.html`이 루트에 오도록).
2. **Settings → Pages → Build and deployment → Source: GitHub Actions** 선택.
3. `main` 브랜치에 푸시하면 `deploy.yml`이 자동 배포합니다. `https://<아이디>.github.io/<저장소>/` 로 열립니다.
4. **Actions → Scout → Run workflow** 로 첫 스카우트를 한 번 돌리면 스타·최근 커밋이 채워집니다.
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
- **필터**: 상태 4구간 · 엔진(상위 28개 + 기타) · 오픈소스 여부 · 정렬(점수/최근 활동/이름)
- **카드**: 점수 링·바, 상태 배지, 엔진, 인원, 연결 방식, 최근 활동, GitHub 스타
- **상세 모달**: 점수 구성 5개 바, 공유 범위 5항목, 프로젝트 정보, 원문 노트, 공식 링크·출처, "이 게임 원클릭 설치 (Co-op Hub PC)" 안내
- **PC CTA**: 히어로·배너·상세 모달에서 PC 유틸리티 소개 모달로 유입
- **최근 변경 피드**: 스카우트가 감지한 스타 변화·새 커밋·상태 변경
- **안전 안내**: 공식 링크만, 실행 파일 주의, 안티치트 주의, 백업 권장

## 7. 테스트

```bash
python -m pip install pytest pyyaml playwright
python -m pytest tests -q                     # 76개 (단위 + 브라우저)
python -m pytest tests/test_site_e2e.py -q    # 브라우저만
```

- `test_scoring.py` — 점수 구간·가중치·날짜 파싱·집계
- `test_build_data.py` — 빌드 산출물 형태, 문구 절단, 캐시 병합, 잘못된 원본 거부
- `test_scout.py` — 저장소 추출, YAML 파싱, 404/403/5xx 처리, 예산·선택 로직, 변경 이력
- `test_site_e2e.py` — 로컬 서버 + Playwright로 **데스크톱 1440×900 / 모바일 390×844**에서 검색·필터·한영 전환·상세 모달·CTA 모달·더 보기, JS 콘솔 에러 0건·가로 넘침 0건 확인

Playwright 브라우저가 없으면 `python -m playwright install chromium` 후 실행합니다.

## 8. 데이터 출처와 주의

- 데이터: [`4lwayz/portwatch-vi`](https://github.com/4lwayz/portwatch-vi)의 운영 방식을 참고해 제작했으며, 실제 카탈로그는 **cranebeaker/coop-anything**(MIT)에서 가져옵니다.
- 이 사이트는 비공식 팬 사이트로, 게임·상표·모드의 권리는 각 권리자에게 있습니다.
- 실행 파일을 직접 배포·미러링하지 않으며, 항상 제작자의 공식 배포처로만 연결합니다.
