# ⚔️ 삼국의 서막 — Render 배포 체크리스트 (초간단)

서버 주소: `https://samguk-bot-1.onrender.com`
카카오 스킬 URL: `https://samguk-bot-1.onrender.com/webhook`
웹 지도: `https://samguk-bot-1.onrender.com/지도`

저장소에 올릴 파일:
`app.py` · `requirements.txt` · `Procfile` · `DEPLOY.md`(이 파일, 안 올려도 됨)
+ `static/` 폴더(무기 5종×20강 `static/weapons/cheongryong|jangpal|bangcheon|cheolcheok|samcheom/01.jpg~20.jpg`(+`00.jpg`), 영지 15장 `static/territories/*.jpg`)

> `static/` 폴더는 저장소 루트(`app.py` 옆)에 그대로 올라가야 `/img/sword.png` · `/img/territory/<영지>.png`가 실사 이미지를 합성합니다. 폴더가 없으면 자동으로 기존 벡터 이미지로 대체됩니다.

---

## 1단계 — GitHub에 파일 올리기 (폰 브라우저로 가능)

1. GitHub → 저장소 `samguk-bot-1` (또는 쓰고 있는 저장소) → **`Add file` → `Upload files`**
2. `app.py`, `requirements.txt`, `Procfile` 세 개를 한 번에 올리기
   - 이미 있는 파일은 같은 이름으로 덮어쓰기 됩니다.
3. 아래로 스크롤 → **`Commit changes`**

> 💡 저장소 루트에 `app.py`가 있어야 합니다. 폴더 `samguk-bot/app.py` 안에 넣지 마세요!

---

## 2단계 — Render 자동 재배포 확인

1. Render 대시보드 → 서비스 `samguk-bot-1` 클릭
2. GitHub에 커밋하면 자동으로 새 배포가 시작됩니다. (안 되면 **Manual Deploy → Deploy latest commit**)
3. 상단 상태가 **`Live`**가 될 때까지 기다리기 (1~3분)

---

## 3단계 — Render Environment(환경 변수) — 선택

**Render → 서비스 → Environment → Add Environment Variable**

| Key | Value | 설명 |
| --- | --- | --- |
| `UPSTASH_REDIS_REST_URL` | `https://xxx.upstash.io` | **영구 저장(무료)** — 아래 ‘무료 영구 저장’ 참고 |
| `UPSTASH_REDIS_REST_TOKEN` | (Upstash에서 복사) | **비밀 토큰!** 캡처·공유·커밋 금지. Render 환경변수에만 넣기 |
| `UPSTASH_DB_KEY` | (비워 두기) | 선택. 비우면 기본값 `samguk:db:v1` |
| `PUBLIC_BASE_URL` | `https://samguk-bot-1.onrender.com` | 넣으면 이미지·지도 링크가 확실히 잡힘 (비어 있어도 자동 생성) |
| `SWORD_IMAGE_URL` | (비워 두기) | 넣으면 내가 만든 대표 검 이미지로 고정 |
| `MAP_IMAGE_URL` | (비워 두기) | 넣으면 내 지도 배너 이미지로 고정 |
| `IMG_TER_UPSEONGGUNG` 등 15개 | (비워 두기) | 넣으면 해당 영지 이미지만 내 이미지로 교체 |

### 무료 영구 저장 — Upstash Redis ($0/월, 카드 등록 불필요)

Render 무료 플랜은 재배포·재시작마다 `game_save.json`이 지워집니다. Upstash 무료 Redis에 저장하면 그 문제를 해결합니다. (무료 한도: 250MB · 월 500K 커맨드 · 10GB 전송 · DB 1개 — 이 서버는 요청마다 SET 1회 수준이라 충분)

1. `https://upstash.com` → **Sign Up** (Google/GitHub/이메일. 카드 등록 없음)
2. Console → **Redis** → **Create Database** → 이름 예 `samguk`, 리전은 한국에서 가까운 **ap-northeast-1 (Tokyo)** → 무료(Free) 플랜 확인 → **Create**
3. 생성된 DB 화면의 **REST API** 섹션(또는 `.env` 탭)에서 두 값을 복사:
   - `UPSTASH_REDIS_REST_URL` → `https://<무작위>.upstash.io`
   - `UPSTASH_REDIS_REST_TOKEN` → 긴 문자열 (비밀번호처럼 다루기)
4. Render → 서비스 `samguk-bot-1` → **Environment** → 위 두 변수를 **Name 그대로** 추가 → **Save Changes** (자동 재배포)
5. 배포가 `Live`가 된 뒤 폰 브라우저로 `https://samguk-bot-1.onrender.com/health` 열어 아래가 보이면 끝:

```json
"storage_backend": "upstash",
"storage_ok": true,
"storage_loaded": true,
"storage_error": null,
"players": 0
```

- `players`는 Upstash에 저장된 유저 수입니다. 친구가 한 번 사용했거나 이전 데이터가 있으면 그 수가 그대로 보여야 합니다(재시작 후에도!).
- 두 변수가 하나도 없거나 하나만 있으면 예전처럼 `game_save.json` 저장(`"storage_backend": "file"`)으로 자동 동작합니다.
- 일시적 장애 시: `storage_ok: false` + `storage_error` (`load_error:HTTP500` · `save_error:URLError` 등)로 표시되며, **장애 중에는 원격에 덮어쓰지 않고** 로컬 파일에 안전 저장됩니다. 장애가 끝나면 자동으로 다시 연결됩니다.
- 토큰·URL은 `/health`나 오류 문구에 절대 나오지 않습니다.


- **비워 두면 서버가 직접 `static/` 실사 이미지 + Pillow 합성 PNG로 보여 줍니다.** (Pillow 내장 이미지 서버)
- 새 15개 영지 (산 5 · 일반영지 8 · 궁 2)와 환경 변수 키:
  `IMG_TER_TAEHANGSAN`(태항산·산) `IMG_TER_MUREUNGSAN`(무릉산·산) `IMG_TER_GEOMGAKSAN`(검각산·산)
  `IMG_TER_WANGOKSAN`(왕옥산·산) `IMG_TER_HOEGYESAN`(회계산·산)
  `IMG_TER_HYEONGJU`(형주) `IMG_TER_IKJU`(익주) `IMG_TER_YEONAM`(여남) `IMG_TER_NAMYANG`(남양)
  `IMG_TER_GANGHA`(강하) `IMG_TER_JANGAN`(장안) `IMG_TER_SUCHUN`(수춘) `IMG_TER_BUKPYEONG`(북평)
  `IMG_TER_NAKYANGGUNG`(낙양궁·궁) `IMG_TER_UPSEONGGUNG`(업성궁·궁)
- 보급로: 위 15개 영지를 모두 잇는 20개 노선 (예: 장안↔낙양궁, 낙양궁↔남양, 형주↔강하, 수춘↔회계산 …)
- 구버전 `game_save.json`의 옛 영지 이름(업성·낙양·성도·태산·함곡관·적벽산·허창·건업·강릉·서량)은 자동으로 새 영지 이름으로 이전됩니다.

---

## 4단계 — 카카오 오픈빌더(챗봇 관리자센터) 확인

1. **스킬(웹훅)** URL이 정확히 `https://samguk-bot-1.onrender.com/webhook` 인지 확인 → 저장
2. **시나리오 → 블록**에서 자주 쓰는 명령어에 `스킬 데이터 사용`이 켜져 있는지 확인
   - `튜토리얼` `내정보` `검강화` `검판매` `진급` `모병` `영지목록` `영지점령` `영지강화` `보급` `보급로` `약탈` `출석` `의뢰` `토벌` `방지권` `전쟁` `미션` `확률표` `랭킹` `/지도`
   - **폴백 블록**도 `스킬 데이터 사용`으로 연결해 두면 어떤 말을 넣어도 안내가 나옵니다.
3. **봇 테스트**에서 순서대로 확인:
   - `튜토리얼` → 3개 말풍선으로 군사 브리핑이 나오면 성공
   - `보급` → "기본 500만 골드" 문구 확인 (보급 기본은 500만 그대로)
   - `출석` → 1일차 1,000만 골드 + 연속 출석일수 확인
   - `의뢰` → `[의뢰소]` 5종 의뢰 게시판(도적토벌·인질구출·기지 정찰·식량 조달·첩보)이 1,000자 안에 나오면 성공, `의뢰 1` 로 수주
   - `토벌` → 초급/중급/상급 보스와 내 승률·보상 확인
   - `방지권` → 보유 장수·자동 보호 기준(+18강~)·최초 파괴 방어 보유 확인
   - `검강화` → 카드(검 이미지 + 무기 설명 + 방지권/최초 방어 한 줄) 확인
   - `/지도` → 카드의 **지도 열기** 버튼을 눌러 웹 지도 확인
   - `확률표` → +19→+20 이 `5% / 75% / 20%` 인지 확인
4. 확인 후 **배포하기**를 눌러 카카오톡 채널에 반영

---

## 5단계 — 브라우저로 서버 상태 점검
아래 주소를 폰 브라우저에서 열어 보세요.

| 주소 | 정상이면 |
| --- | --- |
| `/` | `Samguk Bot Server is running!` |
| `/health` | `{"status":"ok", "storage_backend":"upstash", "storage_ok":true, "storage_loaded":true, "storage_error":null, "players":N, ...}` JSON |
| `/지도` | 15개 영지 카드 + 위·촉·오 세력 현황 |
| `/img/map.png` | 천하 지도 PNG |
| `/img/sword.png?tier=1&weapon=청룡언월도&lv=5` | 무기 PNG |
| `/img/territory/형주.png?lv=3` | 영지 PNG |
| `/territory-img/형주.svg` | 영지 SVG |

---

## 🆕 v1.1.0 수급처 확장 (2026-12-27)

기존 확률표(+19→+20 5/75/20)·+0 초기화·판매가·전쟁·보급(500만) 규칙은 그대로이며, 기존 Upstash `samguk:db:v1` 플레이어 기록은 자동으로 새 필드가 채워집니다(손실 없음).

| 명령 | 규칙 |
| --- | --- |
| `출석` (`/출석`, `출석체크`) | 하루 1회(KST 자정). 연속 1일 1,000만 → 6일 2,500만 → 7일 이상 3,000만, 7일마다 +5,000만 보너스 |
| `의뢰` (`의뢰소`, `/의뢰`, `순찰`) · `의뢰 1`~`의뢰 5` | `[의뢰소]` 5종 게시판. 하루 총 3회·각 의뢰 하루 1회. 출정 병력 필요(병력 소모 없음). 성공 시 900만~4,500만 + 영지 1곳당 +10%(최대 +100%), 실패 시 위로금 20%(최소 200만)·피해 없음 |
| `최초 파괴 방어` | 모든 주군(기존 유저 포함)에게 생애 1회 무료. `검강화` '파괴' 판정 시 단계 유지. 파괴방지권보다 먼저 소모 |
| `토벌` (`보스`, `던전`) · `토벌 초급/중급/상급` | 하루 1회. 초급(15M/티켓 60%·연속 무득 보정) · 중급(25M/티켓 1장 확정) · 상급(40M/티켓 1장 확정+35% 추가 1장). 패배 시 위로금(5M/6M/8M)·피해 없음 |
| `방지권` (`방지권 10/15/18/19/끔`) | 파괴방지권 보유량 조회·자동 보호 기준 설정(기본 +18강~). 기준 이상 '파괴' 판정 시 1장 자동 소모 → 단계 유지 |

- 읽기 전용 명령(내정보·확률표·랭킹·의뢰소 게시판·토벌 메뉴 등)은 DB가 바뀌지 않으면 Upstash SET을 생략합니다.
- 새 기본 퀵리플라이(10개): `내정보` `검강화` `출석` `의뢰` `토벌` `방지권` `보급` `약탈` `영지목록` `/지도`

---

## ⚠️ 꼭 알아 둘 점

1. **Procfile은 `--workers 1 --threads 4` 고정** — `game_save.json`을 스레드 락 + 원자적 저장으로 지키기 위해서입니다. workers를 2 이상으로 늘리면 동시 저장 시 데이터가 유실될 수 있습니다.
2. **무료 플랜은 디스크가 영속적이지 않습니다.** 재배포·재시작 시 `game_save.json`이 초기화됩니다. → 위 **Upstash Redis 무료 DB** 두 변수(`UPSTASH_REDIS_REST_URL`·`UPSTASH_REDIS_REST_TOKEN`)를 넣으면 데이터가 영구 보존됩니다. (로컬 파일은 백업/장애용으로 계속 저장됩니다)
3. **무료 인스턴스는 15분쯤 놀면 잠듭니다.** 첫 메시지가 50초 정도 늦게 올 수 있고, 이후엔 빨라집니다. (계속 깨워 두려면 UptimeRobot 같은 무료 모니터로 5분마다 `/health`를 찔러 주면 됩니다.)
4. **한글 폰트**: Render에 한글 폰트가 없으면 서버가 첫 이미지 요청 때 NanumGothic을 자동으로 내려받아(`/tmp`) PNG에 한글을 그립니다. 다운로드가 실패해도 이미지가 깨지지 않도록 영문(로마자) 라벨로 안전하게 그립니다. (SVG는 폰트와 무관하게 한글이 정상 표시됩니다.)
5. **기존 세이브가 구버전 형식이어도** 서버가 자동으로 필드를 보충합니다.
6. `SWORD_IMAGE_URL`·`MAP_IMAGE_URL`을 넣는 경우 반드시 `https://` 로 시작하는 공개 이미지 링크여야 합니다. (아니면 카드 대신 텍스트로 안전하게 대체됩니다.)
