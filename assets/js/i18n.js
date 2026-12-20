/* Co-op Hub Web Tracker - Korean / English copy.
   One flat key space; `data-i18n`, `data-i18n-html`, `data-i18n-placeholder`
   and `data-i18n-attr="aria-label:key"` all read from here. */
(function (global) {
  "use strict";

  const dict = {
    ko: {
      "lang.name": "한국어",
      "lang.switch": "English",
      "lang.label": "언어 전환",

      "meta.title": "Co-op Hub Web Tracker — 싱글게임 코옵 모드 현황",
      "meta.description":
        "싱글 플레이 게임을 친구와 함께 즐길 수 있게 만든 코옵 모드·패치 프로젝트를 한눈에. 플레이 가능 여부, 공유 범위, 최근 활동, 공식 링크까지 6시간마다 자동 갱신됩니다.",

      "nav.sections": "섹션 이동",
      "nav.tracker": "트래커",
      "nav.recent": "최근 변경",
      "nav.safety": "안전 안내",
      "nav.method": "점수 기준",
      "nav.pc": "PC 앱",
      "nav.menu": "메뉴",

      "brand.sub": "WEB TRACKER",
      "brand.free": "무료",

      "hero.eyebrow": "싱글게임을 친구와 함께",
      "hero.title": "친구랑 같이 할 수 있는 게임, <em>여기 다 있습니다.</em>",
      "hero.sub":
        "스팀 싱글게임을 코옵으로 바꿔 주는 모드·패치·에뮬레이터 프로젝트를 한 곳에서 추적합니다. 플레이 가능한지, 무엇이 공유되는지, 마지막으로 언제 손댔는지까지 정리했습니다.",
      "hero.cta": "플레이 가능한 게임 보기",
      "hero.cta2": "PC용 Co-op Hub",
      "hero.chip1": "서버비 0원 · 정적 사이트",
      "hero.chip2": "6시간마다 자동 갱신",
      "hero.chip3": "공식 링크만 연결",

      "kpi.projects": "추적 중인 프로젝트",
      "kpi.projects.sub": "게임 {games}종",
      "kpi.playable": "바로 플레이 가능",
      "kpi.playable.sub": "공식 코옵 + 완성된 모드",
      "kpi.active7": "최근 7일 활동",
      "kpi.active7.sub": "GitHub 푸시 · 디렉터리 갱신",
      "kpi.active30": "최근 30일 활동",
      "kpi.active30.sub": "전체의 {pct}%",
      "kpi.updated": "마지막 갱신",
      "kpi.updated.sub": "디렉터리 {date}",

      "pc.badge": "PC 유틸리티 · 출시 준비 중",
      "pc.title": "일일이 모드 찾고 압축 풀기, 이제 그만.",
      "pc.body":
        "PC용 Co-op Hub는 내 스팀 라이브러리를 읽어 설치된 게임 중 바로 코옵이 되는 것만 골라 주고, 원클릭 설치와 자동 백업·복원까지 처리합니다.",
      "pc.button": "Co-op Hub PC 미리 보기",
      "pc.note": "PC 앱도 웹 트래커도 무료로 열려 있습니다.",
      "pc.tag.steam": "Steam 라이브러리 연동",
      "pc.tag.langs": "8개 언어",
      "pc.tag.backup": "원본 자동 백업",
      "pc.release": "무료 배포 준비 중 · 세이브 백업은 SaveTime",

      "savetime.kicker": "세이브 백업",
      "savetime.title": "모드를 붙이기 전에, 세이브부터 백업하세요.",
      "savetime.body":
        "코옵 모드는 게임 파일을 바꿉니다. SaveTime은 세이브 폴더를 자동으로 백업하고, 문제가 생기면 한 번에 되돌립니다.",
      "savetime.cta": "SaveTime 보기",
      "savetime.note": "세이브 백업 앱 · 스팀 출시 준비 중",

      "toolbar.search": "게임명 · 모드명 · 엔진으로 검색",
      "toolbar.clear": "검색어 지우기",
      "toolbar.bucket": "상태",
      "toolbar.engine": "엔진",
      "toolbar.os": "오픈소스",
      "toolbar.os.all": "오픈소스 전체",
      "toolbar.os.yes": "오픈소스",
      "toolbar.os.partial": "일부 공개",
      "toolbar.os.no": "비공개",
      "toolbar.os.unknown": "미확인",
      "toolbar.sort": "정렬",
      "toolbar.sort.score": "점수 높은 순",
      "toolbar.sort.sales": "추정 판매량 많은 순",
      "toolbar.sort.reviews": "리뷰 많은 순",
      "toolbar.sort.recent": "최근 활동 순",
      "toolbar.sort.name": "이름 순",
      "toolbar.reset": "필터 초기화",
      "toolbar.results": "프로젝트 {n}개",
      "toolbar.filtered": "전체 {total}개 중 {n}개",
      "toolbar.engine.all": "모든 엔진",
      "toolbar.engine.other": "기타 엔진",
      "toolbar.more": "더 보기 ({n}개 남음)",
      "toolbar.empty.title": "조건에 맞는 프로젝트가 없습니다",
      "toolbar.empty.body": "검색어를 줄이거나 필터를 초기화해 보세요.",
      "toolbar.empty.reset": "필터 초기화",

      "bucket.all": "전체",
      "bucket.playable": "완성 · 플레이가능",
      "bucket.beta": "베타 · 부분",
      "bucket.early": "초기 · 알파",
      "bucket.stalled": "중단 · 미지원",

      "status.official": "공식 코옵",
      "status.playable": "플레이 가능",
      "status.partial": "부분 지원",
      "status.alpha": "알파",
      "status.prototype": "프로토타입",
      "status.abandoned": "중단",
      "status.none": "코옵 없음",
      "status.unknown": "미확인",

      "card.score": "점수",
      "card.players": "인원",
      "card.engine": "엔진",
      "card.networking": "연결",
      "card.activity": "최근 활동",
      "card.opensource": "오픈소스",
      "card.stars": "스타",
      "card.detail": "자세히",
      "card.unknown": "미확인",
      "card.multiple": "여러 게임",
      "card.more": "상세 보기",
      "toolbar.estimate": "추정 판매량은 스팀 공개 리뷰 수로 계산한 값입니다(Boxleiter 방식). 스팀은 실제 판매량을 공개하지 않습니다.",
      "toolbar.preset.untapped": "판매량 큰 빈집",
      "toolbar.preset.untappedTip": "추정 판매량은 많은데 아직 코옵이 비어 있는 게임",
      "steam.title": "스팀 판매 · 리뷰 (추정)",
      "steam.app": "스팀 앱",
      "steam.reviews": "총 리뷰",
      "steam.positive": "긍정 {pct}%",
      "steam.est": "추정 판매량",
      "steam.copies": "장",
      "steam.price": "현재 가격 (USD)",
      "steam.free": "무료",
      "steam.note": "리뷰 수 기반 추정치입니다. 실제 판매량이 아니며, 출시 연도·가격·무료 여부로 보정합니다.",
      "steam.updated": "스팀 데이터 {date}",
      "card.sales": "추정 판매량",
      "card.reviews": "리뷰",
      "card.salesTip": "리뷰 수에 연도·가격 보정 배수를 곱한 추정 판매량입니다. 스팀은 실제 판매량을 공개하지 않습니다.",
      "card.reviewsTip": "스팀 공개 리뷰 총 개수(긍정+부정)입니다.",
      "card.noSteamData": "스팀 정보 없음",

      "networking.steam-relay": "Steam 릴레이",
      "networking.direct-ip": "직접 IP",
      "networking.dedicated-server": "전용 서버",
      "networking.hosted-relay": "호스팅 릴레이",
      "networking.lan": "LAN",
      "networking.vpn-needed": "VPN 필요",
      "networking.unknown": "미확인",

      "kind.mod": "모드",
      "kind.gap": "빈틈 채우기",
      "kind.fork": "포크",
      "kind.framework": "프레임워크",
      "kind.decomp-port": "리컴파일 · 포팅",
      "kind.official": "공식",
      "kind.emulator-netplay": "에뮬레이터 넷플레이",

      "qa.verified-playthrough": "검증 완료",
      "qa.automated": "자동 테스트",
      "qa.community-reports": "커뮤니티 제보",
      "qa.none": "검증 없음",

      "result.coverage": "확인된 GitHub 저장소 {repos}개 · 스타 {stars}개",
      "time.now": "방금",
      "time.minutes": "{n}분 전",
      "time.hours": "{n}시간 전",
      "time.today": "오늘",
      "time.days": "{n}일 전",
      "time.weeks": "{n}주 전",
      "time.months": "{n}개월 전",
      "time.years": "{n}년 전",
      "time.never": "기록 없음",

      "modal.close": "닫기",
      "modal.eyebrow": "프로젝트 상세",
      "modal.score": "코옵 준비도",
      "modal.quality": "점수 구성",
      "quality.qa": "QA 검증",
      "quality.scope": "공유 범위",
      "quality.freshness": "최신 활동",
      "quality.open_source": "오픈소스",
      "quality.completeness": "정보 충실도",
      "modal.scope": "무엇이 공유되나요",
      "scope.players_visible": "플레이어 표시",
      "scope.story": "스토리",
      "scope.enemies": "적",
      "scope.world_state": "월드 상태",
      "scope.items": "아이템",
      "scope.yes": "공유",
      "scope.shared": "공유",
      "scope.partial": "부분",
      "scope.players_visible.yes": "서로 보임",
      "scope.no": "안 됨",
      "scope.unknown": "미확인",
      "scope.per-player": "개별",
      "modal.info": "프로젝트 정보",
      "modal.engine": "엔진",
      "modal.players": "지원 인원",
      "modal.networking": "네트워킹",
      "modal.kind": "종류",
      "modal.opensource": "오픈소스",
      "os.yes": "오픈소스",
      "os.partial": "일부 공개",
      "os.no": "비공개",
      "os.unknown": "미확인",
      "modal.qa": "QA 검증",
      "modal.activity": "최근 활동",
      "modal.checked": "디렉터리 확인일",
      "modal.repo": "GitHub 저장소",
      "modal.repoStars": "스타 {n}",
      "modal.repoArchived": "보관됨(읽기 전용)",
      "modal.repoMissing": "저장소를 찾을 수 없음",
      "modal.notes": "원문 노트",
      "modal.links": "공식 링크 · 출처",
      "modal.official": "공식",
      "modal.sources": "출처",
      "modal.install": "이 게임 원클릭 설치 (Co-op Hub PC)",
      "modal.installBody":
        "PC용 Co-op Hub가 설치된 스팀 게임을 찾아 모드를 내려받고, 원본을 백업한 뒤 한 번에 되돌릴 수 있게 관리합니다.",
      "modal.installStep1": "스팀 라이브러리에서 게임 자동 감지",
      "modal.installStep2": "모드 다운로드 + 원본 자동 백업",
      "modal.installStep3": "문제가 생기면 백업 복원 한 번",
      "modal.installCta": "PC 앱 살펴보기",
      "modal.installSave": "모드 설치 전 세이브 백업을 권장합니다 · SaveTime",
      "modal.notFound": "프로젝트 정보를 찾을 수 없습니다.",

      "recent.title": "최근 변경 피드",
      "recent.sub": "디렉터리와 GitHub 저장소에서 감지한 변화입니다.",
      "recent.github": "GitHub",
      "recent.activity": "최근 활동",
      "recent.directory": "디렉터리",
      "recent.stars": "스타 {delta}",
      "recent.push": "최근 업데이트",
      "recent.status": "상태 {from} → {to}",
      "recent.newProject": "신규 프로젝트",
      "recent.removed": "디렉터리에서 제외",
      "recent.archived": "저장소 보관됨",
      "recent.unarchived": "저장소 다시 공개",
      "recent.tracked": "저장소 추적 시작 · 스타 {stars}",
      "recent.gone": "저장소를 찾을 수 없음",
      "recent.back": "저장소 복구됨",
      "recent.empty": "아직 기록된 변경이 없습니다. 다음 스카우트에서 채워집니다.",

      "safety.title": "안전하게 이용하세요",
      "safety.body":
        "이 사이트는 프로젝트를 소개하고 공식 배포처로 연결할 뿐, 실행 파일을 직접 배포하지 않습니다.",
      "safety.p1": "모드는 항상 제작자의 공식 GitHub·ModDB·Steam 페이지에서 받으세요.",
      "safety.p2": "출처가 불분명한 실행 파일, 크랙, 비밀번호가 걸린 압축 파일은 받지 마세요.",
      "safety.p3": "온라인 게임은 안티치트에 걸릴 수 있습니다. 싱글 전용 모드인지 먼저 확인하세요.",
      "safety.p4": "설치 전 게임 폴더를 백업하면 되돌리기가 쉽습니다.",
      "safety.strip": "이 사이트는 실행 파일을 배포하지 않습니다. 모드는 항상 공식 배포처에서 받으세요.",
      "safety.more": "안전 수칙 보기",

      "method.title": "점수는 이렇게 매깁니다",
      "method.sub":
        "0점은 “코옵 근거 없음”, 100점은 “지금 바로 친구와 시작 가능”입니다. 상태가 점수의 범위를 정하고, 그 안에서 검증·공유 범위·최신성·공개 여부가 점수를 움직입니다.",
      "method.band": "상태 구간",
      "method.range": "점수",
      "method.weights": "세부 가중치",
      "method.note":
        "최근 활동은 디렉터리의 마지막 활동 표기와 GitHub 저장소의 마지막 푸시 중 더 최근 것을 씁니다. 확인된 정보가 없으면 낮게 잡습니다.",
      "method.w.qa": "QA 검증 30%",
      "method.w.scope": "공유 범위 30%",
      "method.w.fresh": "최근 활동 20%",
      "method.w.open": "오픈소스 10%",
      "method.w.info": "정보 충실도 10%",

      "footer.disclaimer":
        "Co-op Hub Web Tracker는 커뮤니티 프로젝트를 소개하는 비공식 팬 사이트입니다. 게임·상표·모드의 권리는 각 권리자에게 있습니다.",
      "footer.data": "데이터: cranebeaker/coop-anything (MIT)",
      "footer.built": "정적 사이트 · GitHub Pages · 서버비 0원",
      "footer.pc": "PC용 Co-op Hub",
      "footer.top": "맨 위로",

      "common.loading": "불러오는 중…",
      "common.error.title": "데이터를 불러오지 못했습니다",
      "common.error.body": "잠시 후 새로고침해 주세요. 문제가 계속되면 저장소 이슈로 알려주세요.",
      "common.retry": "다시 시도",
      "common.na": "—",
      "common.updated": "{date} 갱신",
      "common.count": "{n}개",
      "common.close": "닫기",
      "common.skip": "목록으로 건너뛰기",
      "common.srStats": "요약 지표"
    },

    en: {
      "lang.name": "English",
      "lang.switch": "한국어",
      "lang.label": "Switch language",

      "meta.title": "Co-op Hub Web Tracker — co-op mods for single-player games",
      "meta.description":
        "Community projects that turn single-player games into co-op nights, scored from groundwork to playable, with scope, last activity and official links. Rebuilt every 6 hours.",

      "nav.sections": "Sections",
      "nav.tracker": "Tracker",
      "nav.recent": "Recent",
      "nav.safety": "Safety",
      "nav.method": "Scoring",
      "nav.pc": "PC app",
      "nav.menu": "Menu",

      "brand.sub": "WEB TRACKER",
      "brand.free": "FREE",

      "hero.eyebrow": "Single-player games, two players",
      "hero.title": "Every game you can <em>actually play with a friend.</em>",
      "hero.sub":
        "Follow the mods, patches, recompilations and emulators that add co-op to Steam single-player games. Is it playable, what is shared, and when was it last touched — all in one place.",
      "hero.cta": "Show playable games",
      "hero.cta2": "Co-op Hub for PC",
      "hero.chip1": "Zero server cost · static site",
      "hero.chip2": "Auto-refreshed every 6 hours",
      "hero.chip3": "Official links only",

      "kpi.projects": "Projects tracked",
      "kpi.projects.sub": "{games} games",
      "kpi.playable": "Playable right now",
      "kpi.playable.sub": "Official co-op + finished mods",
      "kpi.active7": "Active in 7 days",
      "kpi.active7.sub": "GitHub pushes · directory updates",
      "kpi.active30": "Active in 30 days",
      "kpi.active30.sub": "{pct}% of the catalog",
      "kpi.updated": "Last refresh",
      "kpi.updated.sub": "Directory {date}",

      "pc.badge": "PC utility · in the works",
      "pc.title": "Stop hunting mods and unzipping files.",
      "pc.body":
        "Co-op Hub for PC reads your Steam library, shows only the installed games that have a co-op project, and handles one-click installs with automatic backups and restore.",
      "pc.button": "Preview Co-op Hub for PC",
      "pc.note": "Both the PC app and the web tracker are free.",
      "pc.tag.steam": "Steam library scan",
      "pc.tag.langs": "8 languages",
      "pc.tag.backup": "Automatic backups",
      "pc.release": "Free release in the works · save backups by SaveTime",

      "savetime.kicker": "Save backups",
      "savetime.title": "Back up your saves before a mod touches the game.",
      "savetime.body":
        "Co-op mods replace game files. SaveTime backs up your save folders automatically and restores them in one click if anything breaks.",
      "savetime.cta": "See SaveTime",
      "savetime.note": "Save backup app · coming to Steam",

      "toolbar.search": "Search game, mod or engine",
      "toolbar.clear": "Clear search",
      "toolbar.bucket": "Status",
      "toolbar.engine": "Engine",
      "toolbar.os": "Open source",
      "toolbar.os.all": "OS: Any",
      "toolbar.os.yes": "Open source",
      "toolbar.os.partial": "Partly open",
      "toolbar.os.no": "Closed",
      "toolbar.os.unknown": "Unknown",
      "toolbar.sort": "Sort",
      "toolbar.sort.score": "Highest score",
      "toolbar.sort.sales": "Most est. sales",
      "toolbar.sort.reviews": "Most reviewed",
      "toolbar.sort.recent": "Recently active",
      "toolbar.sort.name": "Name (A–Z)",
      "toolbar.reset": "Reset filters",
      "toolbar.results": "{n} projects",
      "toolbar.filtered": "{n} of {total}",
      "toolbar.engine.all": "All engines",
      "toolbar.engine.other": "Other engines",
      "toolbar.more": "Load more ({n} left)",
      "toolbar.empty.title": "No projects match",
      "toolbar.empty.body": "Try a shorter search or reset the filters.",
      "toolbar.empty.reset": "Reset filters",

      "bucket.all": "All",
      "bucket.playable": "Playable",
      "bucket.beta": "Beta · partial",
      "bucket.early": "Early · alpha",
      "bucket.stalled": "Stalled · none",

      "status.official": "Official co-op",
      "status.playable": "Playable",
      "status.partial": "Partial",
      "status.alpha": "Alpha",
      "status.prototype": "Prototype",
      "status.abandoned": "Abandoned",
      "status.none": "No co-op",
      "status.unknown": "Unknown",

      "card.score": "Score",
      "card.players": "Players",
      "card.engine": "Engine",
      "card.networking": "Connection",
      "card.activity": "Last activity",
      "card.opensource": "Open source",
      "card.stars": "stars",
      "card.detail": "Details",
      "card.unknown": "Unknown",
      "card.multiple": "Multi-game",
      "card.more": "Open details",
      "toolbar.estimate": "Estimated sales come from Steam's public review count (Boxleiter method). Steam never publishes actual sales.",
      "toolbar.preset.untapped": "Big & empty",
      "toolbar.preset.untappedTip": "High estimated sales with stalled or missing co-op support",
      "steam.title": "Steam sales & reviews (est.)",
      "steam.app": "Steam app",
      "steam.reviews": "Total reviews",
      "steam.positive": "{pct}% positive",
      "steam.est": "Est. copies sold",
      "steam.copies": "copies",
      "steam.price": "Current price (USD)",
      "steam.free": "Free",
      "steam.note": "An estimate from the review count, not actual sales. Adjusted for release year, price and free-to-play.",
      "steam.updated": "Steam data {date}",
      "card.sales": "Est. sales",
      "card.reviews": "Reviews",
      "card.salesTip": "Reviews multiplied by a year/price adjustment - an estimate, because Steam does not publish sales.",
      "card.reviewsTip": "Total public Steam reviews (positive + negative).",
      "card.noSteamData": "No Steam data",

      "networking.steam-relay": "Steam relay",
      "networking.direct-ip": "Direct IP",
      "networking.dedicated-server": "Dedicated server",
      "networking.hosted-relay": "Hosted relay",
      "networking.lan": "LAN",
      "networking.vpn-needed": "VPN needed",
      "networking.unknown": "Unknown",

      "kind.mod": "Mod",
      "kind.gap": "Gap filler",
      "kind.fork": "Fork",
      "kind.framework": "Framework",
      "kind.decomp-port": "Recomp / port",
      "kind.official": "Official",
      "kind.emulator-netplay": "Emulator netplay",

      "qa.verified-playthrough": "Verified playthrough",
      "qa.automated": "Automated tests",
      "qa.community-reports": "Community reports",
      "qa.none": "Unverified",

      "result.coverage": "{repos} GitHub repositories checked · {stars} stars",
      "time.now": "just now",
      "time.minutes": "{n}m ago",
      "time.hours": "{n}h ago",
      "time.today": "today",
      "time.days": "{n}d ago",
      "time.weeks": "{n}w ago",
      "time.months": "{n}mo ago",
      "time.years": "{n}y ago",
      "time.never": "No record",

      "modal.close": "Close",
      "modal.eyebrow": "Project details",
      "modal.score": "Co-op readiness",
      "modal.quality": "How the score is built",
      "quality.qa": "QA evidence",
      "quality.scope": "Shared state",
      "quality.freshness": "Freshness",
      "quality.open_source": "Open source",
      "quality.completeness": "Record quality",
      "modal.scope": "What is shared",
      "scope.players_visible": "Players visible",
      "scope.story": "Story",
      "scope.enemies": "Enemies",
      "scope.world_state": "World state",
      "scope.items": "Items",
      "scope.yes": "Shared",
      "scope.shared": "Shared",
      "scope.partial": "Partial",
      "scope.players_visible.yes": "Visible",
      "scope.no": "Not shared",
      "scope.unknown": "Unknown",
      "scope.per-player": "Per player",
      "modal.info": "Project facts",
      "modal.engine": "Engine",
      "modal.players": "Players",
      "modal.networking": "Networking",
      "modal.kind": "Kind",
      "modal.opensource": "Open source",
      "os.yes": "Open source",
      "os.partial": "Partly open",
      "os.no": "Closed",
      "os.unknown": "Unknown",
      "modal.qa": "QA",
      "modal.activity": "Last activity",
      "modal.checked": "Directory check",
      "modal.repo": "GitHub repository",
      "modal.repoStars": "{n} stars",
      "modal.repoArchived": "Archived (read-only)",
      "modal.repoMissing": "Repository not found",
      "modal.notes": "Original notes",
      "modal.links": "Official links · sources",
      "modal.official": "Official",
      "modal.sources": "Sources",
      "modal.install": "Install this in one click (Co-op Hub for PC)",
      "modal.installBody":
        "Co-op Hub for PC finds your installed Steam game, downloads the mod, backs up the originals and can undo everything in one click.",
      "modal.installStep1": "Detects the game in your Steam library",
      "modal.installStep2": "Downloads the mod, backs up the originals",
      "modal.installStep3": "One-click restore if anything breaks",
      "modal.installCta": "See the PC app",
      "modal.installSave": "We recommend backing up your saves first · SaveTime",
      "modal.notFound": "This project could not be found.",

      "recent.title": "Recent changes",
      "recent.sub": "What the directory and the GitHub repositories changed lately.",
      "recent.github": "GitHub",
      "recent.activity": "last activity",
      "recent.directory": "Directory",
      "recent.stars": "{delta} stars",
      "recent.push": "Latest update",
      "recent.status": "Status {from} → {to}",
      "recent.newProject": "New project",
      "recent.removed": "Removed from directory",
      "recent.archived": "Repository archived",
      "recent.unarchived": "Repository unarchived",
      "recent.tracked": "Now tracking · {stars} stars",
      "recent.gone": "Repository not found",
      "recent.back": "Repository is back",
      "recent.empty": "No changes recorded yet. The next scout fills this in.",

      "safety.title": "Stay safe",
      "safety.body":
        "This site only describes projects and links to their official homes. It never hosts or mirrors executables.",
      "safety.p1": "Always download from the author's GitHub, ModDB or Steam page.",
      "safety.p2": "Skip unknown executables, cracks and password-protected archives.",
      "safety.p3": "Online games may trip anti-cheat. Check that the mod is single-player only first.",
      "safety.p4": "Back up the game folder before installing so you can roll back.",
      "safety.strip": "This site never hosts executables. Always download mods from their official home.",
      "safety.more": "Read the safety notes",

      "method.title": "How the score works",
      "method.sub":
        "0 means “no co-op evidence”, 100 means “start a session tonight”. The status sets the band; inside it, QA, shared state, freshness and openness move the number.",
      "method.band": "Status band",
      "method.range": "Score",
      "method.weights": "Weights",
      "method.note":
        "Freshness uses whichever is newer: the directory's last-activity field or the repository's last push. Unknown facts score low, never high.",
      "method.w.qa": "QA evidence 30%",
      "method.w.scope": "Shared state 30%",
      "method.w.fresh": "Freshness 20%",
      "method.w.open": "Open source 10%",
      "method.w.info": "Record quality 10%",

      "footer.disclaimer":
        "Co-op Hub Web Tracker is an unofficial fan site cataloguing community projects. Games, trademarks and mods belong to their owners.",
      "footer.data": "Data: cranebeaker/coop-anything (MIT)",
      "footer.built": "Static site · GitHub Pages · zero server cost",
      "footer.pc": "Co-op Hub for PC",
      "footer.top": "Back to top",

      "common.loading": "Loading…",
      "common.error.title": "Could not load the data",
      "common.error.body": "Refresh in a moment. If it keeps failing, please open an issue in the repository.",
      "common.retry": "Try again",
      "common.na": "—",
      "common.updated": "Updated {date}",
      "common.count": "{n}",
      "common.close": "Close",
      "common.skip": "Skip to the list",
      "common.srStats": "Summary figures"
    }
  };

  const SUPPORTED = ["ko", "en"];
  let current = "ko";

  function detect() {
    try {
      const stored = localStorage.getItem("coophub.lang");
      if (stored && SUPPORTED.includes(stored)) return stored;
    } catch (error) {
      /* private mode */
    }
    // Korean is the product's default; visitors switch to English with the
    // toggle and their choice is remembered above.
    return "ko";
  }

  function setLang(lang) {
    current = SUPPORTED.includes(lang) ? lang : "ko";
    try {
      localStorage.setItem("coophub.lang", current);
    } catch (error) {
      /* ignore */
    }
    return current;
  }

  function t(key, vars) {
    const table = dict[current] || dict.ko;
    let text = table[key];
    if (text === undefined) text = (dict.ko[key] !== undefined ? dict.ko[key] : key);
    if (vars) {
      text = String(text).replace(/\{(\w+)\}/g, function (match, name) {
        return vars[name] !== undefined && vars[name] !== null ? String(vars[name]) : match;
      });
    }
    return text;
  }

  function apply(root) {
    const scope = root || document;
    scope.querySelectorAll("[data-i18n]").forEach(function (node) {
      node.textContent = t(node.getAttribute("data-i18n"));
    });
    scope.querySelectorAll("[data-i18n-html]").forEach(function (node) {
      node.innerHTML = t(node.getAttribute("data-i18n-html"));
    });
    scope.querySelectorAll("[data-i18n-placeholder]").forEach(function (node) {
      node.setAttribute("placeholder", t(node.getAttribute("data-i18n-placeholder")));
    });
    scope.querySelectorAll("[data-i18n-attr]").forEach(function (node) {
      node.getAttribute("data-i18n-attr").split(",").forEach(function (pair) {
        const bits = pair.split(":");
        if (bits.length === 2) node.setAttribute(bits[0].trim(), t(bits[1].trim()));
      });
    });
    document.documentElement.lang = current;
    document.title = t("meta.title");
    const description = document.querySelector('meta[name="description"]');
    if (description) description.setAttribute("content", t("meta.description"));
    const label = document.getElementById("lang-toggle");
    if (label) label.textContent = t("lang.switch");
  }

  global.CoopI18n = {
    dict: dict,
    supported: SUPPORTED,
    detect: detect,
    setLang: setLang,
    getLang: function () {
      return current;
    },
    t: t,
    apply: apply
  };
})(window);
