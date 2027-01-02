#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
⚔️ 삼국의 서막 — 카카오 i 오픈빌더(i OpenBuilder v2.0)용 삼국지 전략 RPG 챗봇 서버
===============================================================================
단일 파일 완성본 (Flask + Pillow + JSON 파일 저장, 선택: Upstash Redis REST 영구 저장)
- Render 배포: `gunicorn app:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT`
- 영구 저장(무료 $0/월): 환경 변수 `UPSTASH_REDIS_REST_URL` · `UPSTASH_REDIS_REST_TOKEN` 이 둘 다 있으면
  Upstash Redis에 저장(`storage_backend="upstash"`), 없으면 기존 로컬 `game_save.json`(`"file"`).
  /health 의 `storage_backend` · `storage_ok` · `storage_loaded` · `storage_error` 로 상태 확인(토큰·URL 비노출).
- 카카오 스킬 URL: https://<서비스주소>.onrender.com/webhook
- 웹 지도:       https://<서비스주소>.onrender.com/지도
- 웹 거래소:     https://<서비스주소>.onrender.com/거래소  (카카오톡 '군령 <비밀번호>'로 입장)
- 이미지 서버:   /img/map.png · /img/sword.png · /img/territory/<영지>.png · /img/scene/<씬>.jpg
                /territory-img/<영지>.svg · /map-banner.svg

[은우님이 직접 확정한 규칙 — 절대 임의로 바꾸지 말 것]
1. 실패 시 단계 하락 없음 — 결과는 '성공 / 유지 / 파괴' 3가지뿐.
   파괴 시 +0강 초기화. 단, 2티어 신병기는 1티어로 강등되지 않고 2티어 +0강 유지.
2. +19 → +20 : 성공 5% / 유지 75% / 파괴 20%  (아래 ENHANCE_TABLE[19])
   +0 → +1 ~ +18 → +19 : 성공 100% → 10% (5%p씩 매끄럽게 감소, 전 구간 표기)
   +10 → +11 부터 파괴를 서서히 도입 → +18 → +19 : 10% / 72% / 18%
3. 경제
   - 보급: 기본 500만 골드 + 보유 영지 보너스, 하루 3회 (KST 자정 리셋)
   - 약탈: 하루 3회 (KST 자정 리셋) + 삼국지 보급로 선택/랜덤
   - 검 강화 비용: 0→1강 35만 골드부터 매끄럽게 증가, +19→+20강 정확히 400만 골드 상한 (v1.3.2 A안·만 원 단위 반올림)
   - 검 판매가: 완만히 증가하다 20강에서 2억 골드(200,000,000 G)
   - 모병: 10명당 500만 골드
   - 영지 강화: 최대 +10강, 1회 1,000만 골드 고정
   - 영지 점령: 산 < 일반영지 < 궁 위계 (등급별 비용 + 최소 병력 조건)
4. 2티어 진급: 1티어 +20강에서 '진급' → 2티어 신병기 +0강 (2티어는 강등 없음)
5. 유저 간 전쟁: 2일에 3회(48시간 창) · 승리: 상대 영지(또는 무주지) + 1억 골드
   패배: 보유 영지 1개 상실 + 보유 검 파괴 · 전투력은 전쟁 승패에 반영하지 않으며 일정.
   다른 유저가 없으면 가짜 유저를 만들지 않고 안내 + '연습전'으로 분리.
6. 3국(위·촉·오) 미션 점수: 영지 강화 +10 / 약탈 성공 +15 / 20강 달성 +50 / 전쟁 승리 +100
7. 유저 이름: 삼국지풍 랜덤 이름 자동 배정 (수만 가지 조합, 게임 내 중복 없음)
   모든 요청은 threading.Lock 안에서 처리하고, 저장은 원자적(tmp → os.replace).
8. 튜토리얼: '주군, …' 충복(신하) 어조. 무기 설명 100개(5종 × 1~20강), 중복 없음.
9. [v1.1.0 수급처 확장 — 2026-12-27] 기존 확률표·판매가·전쟁·보급 규칙은 그대로.
   - 출석(하루 1회 · 연속 1일 1,000만 → 7일+ 3,000만 · 7일마다 +5,000만)
   - 의뢰/순찰(하루 3회 · 800만~2,000만 · 영지 1곳당 +10% 최대 +100%)
   - 최초 파괴 방어(생애 1회 무료 · 기존 유저 포함 기본 보유) + 토벌(하루 1회 · 초급/중급/상급 · 파괴방지권 드롭 · 패배 시 피해 없음)
   - 방지권(자동 보호 기준 +10/+15/+18/+19강·끔 · '파괴' 판정 시 기준 이상이면 1장 소모하고 단계 유지)
10. [v1.1.1 파방 수동 전환 — 2026-12-27] 은우님 지시 "파방 원할 때 쓰게". 파괴 방어는 기본 '파방: 수동 (파방강화)'.
   - 기본(protect_mode == "off")에서 일반 '검강화'는 최초 파괴 방어·파괴방지권을 절대 자동 소모하지 않는다.
   - '파방강화'(원할 때만 1회) — 수단 확인 후 '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 소모, 단계 유지 (성공·유지 시 미소모).
   - '파방 켬'/'방지권 18' 등으로 명시적으로 자동 보호를 켠 경우에만 일반 '검강화'에서도 자동 보호.
   - 기존 v1.1.0 플레이어는 1회성 마이그레이션(protect_manual_v111)으로 protect_mode="off" 전환 (다른 필드 무손실).
11. [v1.2.0 군량·현철 이중 화폐 — 2026-12-27] 은우님 지시 "아 그리고 형주처럼 풍부한 땅에 군량 많이 나오게".
   - 군량: '둔전'(하루 3회·0 G · 기본 30~60석 + 보유 영지별 식량 보너스, 상한 +100석 · 15% 풍년 ×1.5)
     · 영지 식량 보너스 — 곡창 대지(형주·익주·강하) +15 / 도읍·궁(낙양궁·업성궁) +12 / 비옥한 평야(여남·남양·수춘·장안·북평) +10 / 산악 지대(태항산·무릉산·검각산·왕옥산·회계산) +3
     · '군량' 사용처(4종) — 군량 병력(20석→병력+10) / 군량 의뢰(60석→오늘 의뢰 +1회, 최대 2회 추가) / 군량 토벌(100석→오늘 토벌 +1회, 최대 1회 추가) / 군량 환전(40석→1,000만 G)
   - 현철·용린석: '채굴'(하루 3회·0 G · 현철 2~5개 + 산악 영지 보유 시 +1 · 25% 용린석 +1)
     · '대장간' 제작(3종) — 철강화(현철 5개→0 G 강화, '철파방강화'는 파방 보호) / 파방제작(현철 8+용린석 2→파괴방지권 1장) / 숫돌(현철 4→다음 강화 1회 성공률 +3.0%p, 유지 확률에서 차감·파괴 확률 불변)
   - 기존 확률표(ENHANCE_TABLE)·판매가·보급·출석·의뢰·토벌·전쟁·영지 규칙은 일절 변경 없음. 숫돌 없으면 기존과 완전 동일.
12. [v1.3.0 씬 아트워크·튜토리얼 개편 — 2026-12-27] 은우님 지시 "필요한 이미지 네가 다 생성해줘 그리고 네가 다 넣어줘" · "튜토리얼도 잘 수정해서 넣여줘".
   - static/scenes/*.jpg 15장(800×400 JPEG, v1.6.0 명장 공방 4장 포함) → /img/scene/<name>.jpg (SCENE_ASSETS 화이트리스트, max-age=86400, 그 외 404).
   - 각 명령 응답은 basicCard(씬 아트워크+짧은 설명 ≤200자) + 본문 simpleText(≤1,000자 × 최대 2개) = outputs ≤ 3. https 베이스 없으면 카드 없이 simpleText 폴백(2461 방지).
   - '튜토리얼'은 tutorial.jpg 카드 + [1/2]·[2/2] 말풍선 2개(각 950자 이내)로 전면 개편. 게임 규칙·확률·수치·세이브 스키마 변경 없음.
13. [v1.3.1 주간 영지 초기화 — 2026-12-27] 은우님 선택 "🔄 영지 점령 + 주간 점수 둘 다 매주 월요일 00시 초기화 (다음 주 1/4부터)".
   - 주간 점수 초기화(기존)에 더해, 2027-W01(2027-01-04 월) 00:00 KST부터 매주 월요일 00:00 KST에 보유 영지(territories)도 초기화.
   - 2027-01-04 전(2026-W52·2026-W53)에는 영지를 절대 초기화하지 않음. 무기·등급·골드·병력·군량·현철·용린석·숫돌·파괴방지권·최초 파괴 방어 등 다른 자산은 일절 보존.
14. [v1.3.2 강화 비용 곡선 A안 — 2026-12-27] 은우님 선택 "📈 A안: 35만 시작 → +15 240만 → +20 딱 400만 (기대 52.2억)".
   - 검 강화 비용만 변경: 35만 × (400만/35만)^(lv/19) → 만 원 단위 반올림, 0→1 35만 … +10→+11 126만 … +15→+16 240만 … +18→+19 352만 → +19→+20 정확히 400만 (1.22 거듭제곱으로 13강부터 400만에 조기 상한되던 문제 수정).
   - 그 외 전부 불변: TERRITORY_UPGRADE_COST 1,000만 고정, ENHANCE_TABLE·SELL_PRICES·SUPPLY_BASE_GOLD·주간 영지 초기화(2027-W01)·씬 10종·무기 105장·영지 15곳.
15. [v1.4.0 전국옥새 이스터에그 쟁탈전 + 영지쟁탈 — 2026-12-28] 은우님 지시.
   - 옥새: db["imperial_seal"]에 첫 1회만 랜덤 보유자 지정(재시작·재배포에도 절대 재추첨 없음). 초기 보유자·보유자에게만 최초 1회 "옥새를 보유중입니다." 비공개 고지(1회 표시 후 소멸, 내정보·/health·/지도·랭킹·튜토리얼·대장간에 절대 노출 없음).
   - 대장간 '낡은 지도'(골드 2,000만 + 용린석 2개 → mystery_maps) → '지도 펼치기'로 붉은 인장의 흔적(은닉 영지+주인)을 비공개 확인(여전히 '옥새'라 부르지 않음) → '흔적 추적'으로 쟁탈전.
   - 쟁탈 승리: 보유자 골드의 10%(최대 1,000만 G) 탈취 + 새 보유자 영지 중 무작위 자동 은닉 · 패배: 손실 0 · 15분 재시도 대기(군량 30석 즉시 추적) · 방어 성공마다 다음 침입자 승률 +5%p(최대 +30%p, 빼앗기면 초기화) · 탈취 직후 10분 결계.
   - 주간 결산: refresh_weeks에서 매주 월요일 00:00 KST(첫 지급 2026-W53→2027-W01) 보유자에게 파괴방지권 10장 + 3억 골드를 영지 초기화보다 먼저·정확히 1회 지급(사전에 어디에도 보상 문구를 노출하지 않음).
   - 영지쟁탈: 점령된 적국 영지 1곳 공성 — 하루 3회 · 참전비 1,000만 G · 최소 병력 10명 · 승리 시 영지 획득(+Lv 유지, 주간 점수 +20) + 1시간 재쟁탈 보호 · 패배 시 참전비만 소모(검·영지·병력 손실 없음). 승률은 전투력 비율 25~85%에서 수비 영지 (Lv-1)×3%p 차감 후 20~80%로 클램프. 기존 '전쟁'은 100% 불변.
16. [v1.4.1 영지쟁탈 같은 세력 허용 — 2026-12-29] 은우님 지시 "삼국의 서막 같은 세력도 쟁탈 가능하게 만들어".
   - 영지쟁탈 목록·공성 대상에서 '같은 세력 제외' 조건 삭제 — 본인 영지(own uid == uid)만 제외하고 다른 주군의 점령 영지 전체(같은 세력 포함)를 쟁탈할 수 있다.
   - 그 외 모든 수치·규칙 불변: 하루 3회 · 참전비 1,000만 G · 최소 병력 10명 · (Lv-1)×3%p 차감 · 최종 20~80% · 승리 +Lv 유지·주간 +20·1시간 보호 · 패배 시 참전비만 소모 · 옥새 소문 없는 재배치 · 기존 '전쟁' 100% 불변.
17. [v1.5.0 웹 거래소 — 2026-12-29] 은우님 지시 "웹 베이스로 유저들이 특정 거래 몇가지를 서로 할 수 있게", "군령치고 비밀번호 적는거야", "다 반대로 가능하다", "최대 10퍼 할인 가능 판매자가", "알림은 한번만".
   - 입장: 카카오톡 '군령 <비밀번호>'(4~20자·공백 불가·PBKDF2-HMAC-SHA256 120,000회 + 16바이트 소금 해시만 저장, 평문 절대 미저장) → /거래소 에서 이름 + 군령 비밀번호.
   - 거래 조건 5종 모두 양방향(팔기/사기): ① 용린석 1개 ↔ 1,000만 골드 ② 현철 10개 ↔ 1,000만 골드 ③ 군량 10석 ↔ 500만 골드 ④ 파괴방지권 1장 ↔ 1,000만 골드(반복 파괴방지권만, 최초 파괴 방어 불가) ⑤ 현철 5개 ↔ 군량 10석(물물교환·할인 없음).
   - 에스크로: 제안 생성 시 제안자의 지급 자산을 즉시 보관(사기 방향이면 골드 100% 보관) · 수락 시 이전, 거절·취소·24시간 만료 시 전액 반환.
   - 판매자 할인 0~10%(정수, 골드 거래 ①~④만): 팔기 제안은 제안자가 생성 시 선택 · 사기 제안은 판매자(받는 쪽)가 수락 시 선택하고 차액을 제안자에게 즉시 반환. 수수료 0%.
   - 알림은 1회만: 거래 알림을 trade_notices에 넣고 다음 카카오톡 명령 때 1회 표시 후 즉시 삭제.
   - DB 최상위 키 trade_secret(32바이트 랜덤 hex, 세션 서명) · trade_offers(리스트)는 플레이어가 아니며 모든 플레이어 순회에서 제외.
   - 기존 게임 규칙·확률·수치·기존 플레이어 12명의 기존 필드는 100% 불변.
18. [v1.5.1 이름 입력 간편화 + 거래소 일러스트 — 2026-12-29] 은우님 지시 "•필요 없이 그냥 이름만쓰게", "그리고 이미지도 예쁘게 넣어".
   - /거래소 로그인: 가운뎃점(· / • / ㆍ / ・) 없이 이름 입력 가능 — ① 정확 일치 ② 구분자·공백 제거 압축형 유일 일치 ③ 구분자 앞 짧은 이름 유일 일치 순(2명 이상 겹치면 추측하지 않고 401). 실패 횟수 제한 키도 압축형 공유. DB의 기존 이름 값은 일절 변경 없음.
   - 신규 랜덤 이름은 가운뎃점 없이 '성+이름'만 사용. /거래소 로그인·카카오톡 '거래소'·'군령' 안내에 '가운뎃점 없이 이름만 입력 가능' 문구 추가.
   - static/scenes/trade.jpg(800×400) 히어로 배너 + static/trade/{gold,food,iron,dragon_stone,protect_ticket}.jpg(256×256) 아이콘 5종 → /img/scene/trade.jpg · /img/trade/<name>.jpg(화이트리스트, max-age=86400, 외 404).
   - /거래소 로그인·대시보드에 히어로 배너·잔고 아이콘·조건 카드·아이콘↔아이콘 제안 카드·할인 pill 적용. 카카오톡 '거래소'·'군령' 응답은 trade 씬 basicCard + simpleText.
19. [v1.6.0 명장 공방 — 2026-12-29] 은우님 선택 "혼자 즐길 수도 있는 거" · "🔥 명장 공방" · "💬 카톡 명령어 (채팅 버튼으로 턴제 온도·타격 진행)".
   - '공방'·'제작'·'공방 도감'·'제작 <1~8>'·'공방 풀무/조절/강타/정밀/식히기/포기'·담금질 '찬물/기름/소금물'만의 솔로 턴제 제작. 기존 대장간('대장간'·'철강화'·'파방제작'·'숫돌')과 완전 별개이며 '제작' 단독 입력은 이제 명장 공방 입구다.
   - 장인 등급 Lv.1~Lv.6 명장(숙련 XP 80/200/380/600/900) · 도안 8종(7 현철 장궁·8 칠성 보검은 현철 1개 즉시 차감·환불 없음) · 품질 등급 하품/양품/상품/명품/전설.
   - 납품 대금 = round((등급 기본×도안 배율)/1만)×1만, 하루 5,000만 G 한도(KST 자정 초기화) · 도감 최초 완성 +100만·첫 전설 +500만 G는 한도와 별도로 도안당 1회 · 숙련 XP(하품 10~전설 65, 현철 도안 +15).
   - ~15% 화로 돌풍(+60℃/-45℃/품질 +4) · 턴마다 화로 냉각 -20~35℃ · 내구/턴 소진 시 품질 35 이하 강제 하품 · 기본 대금: 하품 500,000 / 양품 1,200,000 / 상품 2,000,000 / 명품 3,500,000 / 전설 6,000,000.
   - 씬 아트워크 4종 추가(workshop · workshop_forge · workshop_quench · workshop_legend, 800×400 JPEG) → 씬 15종. 기존 12명 플레이어 자산·영지·거래·옥새 데이터 불변.
20. [v1.7.0 병종 분배·삼각상성 — 2026-12-30] 은우님 지시 "야 모병을 하고 창병 방패병 궁수로 직접 분배하게 해줘 이미 있는 병사들은 다 창병으로 바꿔주고" · 선택 "🔄 삼각상성만 (기본 전투력은 동일 10점, 유저 쟁탈·전쟁 상성만 적용)".
   - 병력은 창병(troops_spear)·방패병(troops_shield)·궁수(troops_archer)·미배치(troops_reserve) 4칸으로 나뉘고 troops = 4칸 합계(sync_troops_total). 모병·군량 병력으로 새로 모은 병사는 '미배치'로 들어온다.
   - '병력'(별칭 병종·편성·병력현황) 현황 · '창병/방패병/궁수 <수|전부>'(별칭 배치/분배 접두·<병종>배치) 분배 · '병력 재배치'(무료, 전부 미배치로 반환).
   - 1회성 마이그레이션(troops_migrated_v170): 기존 병력은 손실 없이 전부 창병으로 전환. 새 플레이어는 4칸 0 · 플래그 True.
   - 삼각상성(창병 > 방패병 > 궁수 > 창병): 배치 병력 비율만으로 net ∈ [-1, 1] → 승률 보정 ±10.0%p(소수 1자리). 미배치 병력은 상성 제외. calc_power는 병종 무관 병사당 10점 그대로.
   - 적용: 영지쟁탈(요새 차감 후 가산, 최종 20~80% 클램프) · 유저 전쟁(war_win_chance + 보정, 10~90% 클램프) · 비밀 옥새 쟁탈(피로도 보정에 합산 후 95% 상한). 토벌·의뢰·약탈·연습전·영지점령은 병종 상성 미적용.
21. [v2.5.1 거래소·공방 현철/용린석 마무리 + 1회성 정산 보상 — 2027-01-02] 은우님 지시 "1 2번 다 정리" · "피해자 보상" · "현철 군량 용린석 골드".
   - /거래소: 활성 거래 조건은 4재화 기반 2종(군량 10석 ↔ 500만 골드 · 파괴방지권 1장 ↔ 1,000만 골드)만 유지 — 잔고 칩·조건 선택·안내에서 현철·용린석 제거, 신규 현철/용린석 제안은 HTTP 400으로 차단.
   - 명장 공방 도안 7(현철 장궁)·8(칠성 보검) 재료를 현철 1개 → 군량 20석/40석으로 교체.
   - 1회성 부팅 정산 보상(duel_ranking_state.legacy_material_comp_version == "2027-01-02-v1"): 대기 중인 구버전 현철/용린석 거래 제안을 먼저 취소·에스크로 전액 반환한 뒤,
     모든 플레이어의 현철 1개 → 군량 2석 · 용린석 1개 → 골드 1,000만(구 거래소 ⑤·① 시세)으로 자동 환산. 환산 후 iron/dragon_stone = 0(키 보존·재지급 없음).
   - 기존 데이터(골드·군량·파괴방지권·장군·병력·주간 점수·영지·옥새·reset_version "2027-01-01-v1")는 100% 보존.
22. [v2.6.0 🐴 명마 10필 · 모병 하루 5회 제한 — 2027-01-02] 은우님 지시 "명마는 버프 주게해줘", "복잡하니까 버프 한개씩만", "하루 10회로 하자", "군량 30석", "하루 모병 제한 넣어줘" → "하루 5회".
   - 🐴 명마 10필(천하명마 3% 적토마 / 일품 명마 15% 적로·절영·조황비전·야조옥사자 / 준마 32% 오추마·백룡구·서량 준마 / 전마 50% 강동 적마·북방 철갑마) — 1필당 버프 1개.
   - '명마'(마구간·말·내 명마·명마목록) · '명마 소환'(군량 30석 · 하루 10회 · KST 자정 초기화) · '명마 장착 <이름|번호>'(말 장착·명마 선택·탑승).
   - 중복 소환 = 자동 돌파(+1~+5돌 · +5돌 중복은 군량 10석 환급) · 첫 명마 자동 장착 · 전용 유화 카드 10장(static/horses/<key>.jpg → /img/horse/<key>.jpg 화이트리스트).
   - ⚔️ 모병 하루 5회 제한(10명 1묶음 = 1회 · KST 자정 리셋 · '군량 병력'은 별도) · 천하비무는 손대지 않음.
   - 기존 플레이어 데이터 100% 보존(새 필드 horses·active_horse·horse_date·horse_count·draft_date·draft_count만 추가).
23. [v2.7.0 보유 장군 전체 중첩 · 2티어 +20강 자동 초기화(환생) 제거 — 2027-01-02] 은우님 확정 "같아 가능하게 하자" → "📚 3. 보유 장군 전체 중첩 (칸 지정 없이 뽑은 장군 전부 20%씩 자동 합산 · 제일 심플!)" · 2티어 +20강 자동 초기화 없애.
   - 👑 대표 장군(active_general)은 기존 계산 100% 그대로 — 레벨·돌파·전속 병기 공명(+15%)·관우 검 강화(+35%)·고유 스킬(fx)·치명타 전부 대표 장군만 적용.
   - 🎴 나머지 보유 장군 전부(reserve)는 각 '등급 기본값 × 레벨(1+0.05×(Lv-1)) × 돌파(1+0.12×돌)'의 20%(GENERAL_RESERVE_STACK_RATE=0.20)를 자동 합산 — 공명·관우 검 강화·고유 스킬·치명타·atk_pct/def_pct는 대표 장군 전용(중첩 제외).
   - 반영: general_power_bonus(→ calc_power·general_troop_equiv·general_matchup_bonus) · duel_player_stats(hp/atk/def/power/troop_equiv) · general_battle_line '(보유 중첩 +N명 +X)' · '장군' 보유 중첩 한 줄 · '내정보' 대표 장군 줄 '(+중첩 N명)' · '장군 소환'·/전장 소환 '보유 중첩 20% 자동 합산!' 안내.
   - ⚔️ 2티어 +20강 달성 시 자동 초기화(환생) 삭제 — 검이 초기화되지 않고 2티어 +20강 그대로 유지(enhance_20 주간 점수는 그대로 지급). 원할 때만 직접 '환생'을 입력하면 장군 소환권 +1장 + 1티어 +0강 환생(_cmd_rebirth·_grant_tier2_ascension 유지).
   - ⚔️ 모병 한도 랭킹 차등 — 은우님 지시 "랭킹 4위까지 모병 5회 나머지 10회". 천하 랭킹('랭킹' 전투력 순) 1~4위(DAILY_DRAFT_TOP_RANK) 하루 5회(DAILY_DRAFT_LIMIT_TOP) · 5위 이하 하루 10회(DAILY_DRAFT_LIMIT_CATCHUP).
     player_power_rank(db, player)·draft_daily_limit(db, player)가 실시간 순위로 계산(5위→4위 상승 시 남은 0/5회 차단 · 4위→5위 하락 시 즉시 추가 개방 · draft_count/date는 그대로) — 반영: '모병'·'병력'·'군량'·'랭킹'·튜토리얼.
   - 📋 국가업무 — 은우님 지시 "국가업무라고 오늘 할일 표시하는 명령어도 추가". '국가업무'(업무·할일·오늘할일·일일업무·숙제) — 오늘 살아 있는 일일 항목 7종(출석·둔전·모병·명마 소환·영지쟁탈·천하비무 유저 대결·연습 수련+여포 파방) 남은 횟수 체크리스트(읽기 전용 · 상태 변경 없음 · KST 자정 리셋 기준).
   - 📜 튜토리얼 카테고리형 재정리 — 은우님 지시 "튜토리얼 명령어 똑바로 정리 잘 정리해줘". 살아 있는 명령어만 7카테고리(기본·검 강화·안전·군량병력·장군명마·영지비무·웹/명장 공방)로 1말풍선(10줄 · 1,000자 이내). 삭제 기능 미노출.
   - ❓ FALLBACK_TEXT — 은우님 지시 "이상한 거 쳤을 때 주군 정해지지 않은 군령입니다만 표시" → 정확히 "주군, 정해지지 않은 군령입니다." 한 줄만.
   - 기존 데이터 100% 보존 · 새 최상위 DB 키 없음 · normalize_player 변경 없음.
24. [v2.8.0 👑 천자 하사 · 영지 점령 보상 3종 — 2027-01-02] 은우님 확정 원문 "시대적 배경에 맞게" → "👑 천자 하사 ('하사' 청원 → 매일 밤 천자가 1명 택해 황은 1억 G · 나머지 노자 500만 G!)" → "출석만 누르면 천자 하사 자동 청원!".
   - 👑 천자 하사 — 청원 등록은 오직 '출석' 성공 순간 자동 1장(청원 죽간 번호 #001~#999 · 영지 보너스 없음 — 전원 공정 1장!) · '하사'·천자하사·하사청원·하사확인·하사결과·황은·오늘하사는 현황 조회 전용(필수 명령어 0개 · 오늘 출석 후 미등록 기존 유저만 1회 소급 청원) · 매일 자정(KST) 지난 날짜 청원 제후 중 천자가 1명을 택해 황은 1억 G + 나머지 청원 제후 전원에게 노자 500만 G · 다음 날 첫 명령 때 개인 알림 1회 + 천하 속보('기록') 1줄 · db[royal_grant_state](NON_PLAYER_DB_KEYS) 멱등 자동 정산(정산 끝난 날짜는 pop → DB 비대화 0) · 사용자 노출 문구에 현대적 도박 용어 0건.
   - 💰 출석에 영지 세금 자동 합산: _cmd_attendance가 supply_bonus(player)(territory_supply_value 합계)를 출석 골드에 그대로 더하고 '· 🚩 영지 세금 (N곳): +X' 1줄 표시(0곳이면 0G 안내 1줄) · 조황비전 +25%는 기존처럼 출석 기본 골드에만.
   - 🏆 월요일 초기화 정산 대박: refresh_weeks의 주간 영지 초기화(territories.clear()) '직전'에 초기화 전 보유 영지 기준으로 1회 정산 — 산 1,000만 / 일반영지 2,000만 / 궁 5,000만 G + 강화 1강당 +200만/300만/500만 G · 파괴방지권 영지 2곳당 1장(최대 5장) · duel_ranking_state.territory_weekly_settled_week 로 멱등(재지급 0) · 개인 알림 + 천하 속보 1줄.
   - ⚒️ 검 강화비 할인 + 판매가 UP: 영지 1곳당 강화비 -2% · 판매가 +2% (최대 20% — 10곳에서 캡) · territory_econ_rate·effective_enhance_cost·effective_sell_price · 검강화 실제 차감·확률표·검판매(강동 적마와 합연산)에 반영.
   - 📋 국가업무 7종 → 8종(천자 하사 추가 · 미완료 시 퀵리플라이에 '하사' 포함) · 📜 튜토리얼 📋 기본 줄에 하사 추가 · /health royal_grant_entries_today·royal_grant_last_settled_date(읽기 전용 집계).
   - 기존 DB 마커 2종(reset_version 2027-01-01-v1 · legacy_material_comp_version 2027-01-02-v1)과 모든 유저 기록 100% 보존 · 삭제 기능(의뢰소·토벌·적벽·보급·채굴·대장간·약탈·전쟁·병종 분배·현철·용린석) 부활 0 · 옥새 미노출 유지.

25. [v2.8.1 📜 튜토리얼 교체 — 2027-01-02] 은우님 직접 작성 원문으로 튜토리얼 교체.
   - 📜 build_tutorial_bubbles() — 1️⃣~3️⃣ / 4️⃣~6️⃣ 2말풍선(카드 1 + 말풍선 2 = outputs 3 · 각 1,000자 이내 · https 없으면 말풍선 2). 원문 그대로, 오타·사실 불일치만 최소 보정('사용됩니다.' · '6️⃣' · '천하 제패' · '1~4위' = DAILY_DRAFT_TOP_RANK 4) · '• [천하비무] 업뎃중' 유지 · 복권/천하복권/제비/추첨/옥새 0건.
   - 기존 기능·명령어·DB·마커 2종·v2.8.0 천자 하사·영지 정산·경제 버프 100% 무변경 · /전장 푸터 v2.8.1.

26. [v2.9.0 ⏳ 녹봉(시간 적립형 골드) — 2027-01-02] 시간당 +200만 G 자동 적립 · 최대 12시간(2,400만 G) · 1시간 단위 정산.
   - '녹봉'·'녹봉수령'·'봉록'·'급료'·'녹봉확인' — 읽기/수령 통합 1단어 명령(_cmd_stipend). 1시간 미만은 차감 없이 남은 분만 안내.
   - 정산: hours = min(12, elapsed // 3600) · gold = hours × 200만 G 통째 지급 · 12시간 미만이면 나머지 분·초를 보존해 stipend_at = now - (elapsed % 3600) · 12시간 만충이면 stipend_at = now.
   - player["stipend_at"] (신규 유저는 생성 시 now로 초기화 · 기존 유저는 처음 '녹봉'을 친 순간부터 적립 시작 — 소급 지급 없음 · normalize_player 변경 없음 · 새 DB 최상위 키 없음).
   - /health stipend_per_hour·stipend_max_hours 상수만 추가(개인정보 0) · 기존 명령어·DB·마커 2종·v2.8.x 100% 보존 · /전장 푸터 v2.9.0.

27. [v2.9.1 ⚔️ 영지쟁탈 하루 5회 + 승리 상금 2,000만 G — 2027-01-02] 은우님 선택 카드 확정.
   - DAILY_CONTEST_LIMIT 3 → 5 (contest_daily_limit: 기본 5회 · 적토마 +1회 = 6회 · 적토마 +3돌 이상 +2회 = 7회).
   - CONTEST_WIN_GOLD = 20_000_000 — 영지쟁탈 승리 시 참전비 1,000만 G 차감 후 승리 상금 +2,000만 G 지급(순익 +1,000만 G · 수비자 골드 차감 없음 · 패배 시 상금 없음).
   - 사용자 노출 문구 갱신: 확률표 푸터 '※ 영지쟁탈 하루 5회 …' · 영지쟁탈 목록 '승리: … + 상금 2,000만 골드 + 3국 점수 +20' · 승리 카드 '승리 상금 +2,000만 골드 (순익 +1,000만 골드)'.
   - /health contest_daily_limit·contest_win_gold 상수만 추가(개인정보 0) · 기존 기능·DB·마커 2종·튜토리얼(692/554자)·국가업무 7종·녹봉·천자 하사·주간 정산 100% 보존 · /전장 푸터 v2.9.1.

28. [v2.10.0 ⛰️ 영지 등급별 고유 버프 3종 · 🏆 주간 개인 순위 결산 · 🏴 주간 3국 세력 승리 보상 · 🚫 천하비무 보상 3종 OFF — 2027-01-02] 은우님 확정 3안.
   - ⛰️ 산 — '파방제작' 군량 -10석 (최대 3곳 -30석 → 최저 70석, TERRITORY_SAN_TICKET_DISCOUNT=10 · territory_rank_counts · effective_ticket_food_cost) · '군량' 메뉴·부족 안내·완료 문구에 산 영지 할인 1줄.
   - 🏘️ 일반영지 — '녹봉' 시간당 +50만 G (최대 3곳 +150만 G → 시간당 최대 350만 G, 12시간 최대 4,200만 G · TERRITORY_NORMAL_STIPEND_BONUS=500_000 · effective_stipend_per_hour) · 응답에 '(일반영지 +N만/h 포함)' 동적 표기.
   - 🏰 궁 — '검강화'·'파방강화' 성공률 +3%p (최대 2곳 +6%p · TERRITORY_PALACE_ENHANCE_BONUS=3.0 · territory_palace_enhance_bonus · effective_enhance_rates) · 유지 확률에서 먼저 차감(부족하면 파괴에서, +0~+9강 파괴 0% 불변 · 합계 100.0%) · 결과 문구에 '(궁 +3%p)' 표시.
   - 🏆 주간 개인 순위 결산 — 기존 영지별 지급 제거, 영지 1곳+ 주군을 [영지 수 → 병력 → 검 강화(티어→강화) → 이름] 순으로 정렬해 TERRITORY_WEEKLY_RANK_REWARDS(1위 5억+파방10+군량250 / 2위 3억+7+150 / 3위 2억+5+100 / 4~5위 1억+3+50 / 6위+ 3,000만+1) 지급 · territory_weekly_settled_week 멱등 유지.
   - 🏴 주간 3국 세력 결산 신설(_settle_faction_weekly_if_needed · duel_ranking_state.faction_weekly_settled_week 멱등 · 초기화 직전) — 세력 주간 점수 합 → 총 영지 → 총 전투력 → 고정 순서(위·촉·오) · 1위 2억+파방5+군량100 / 2위 1억+2+50 / 3위 3,000만+1 · week_score>0 소속 주군 전원에게 지급(개인 순위 보상과 중복 가능) · 점수 합 0인 주차는 지급 0.
   - 🚫 천하비무 보상 3종 OFF(DUEL_REWARDS_ENABLED=False) — 시즌 순위 보상(1~5위·참가상)·관직 승급 즉시 보상·연습 수련(AI·여포 파방 포함) 골드/군량/파방 전부 0 · 대결·Elo·관직·배지·승급 연출은 그대로 · UI에 '보상 없음 (업데이트 준비 중)' 표시 · '여포 파방' 문구 정리.
   - 기존 DB·마커 2종·튜토리얼(692/554자)·내정보·출석·녹봉·천자 하사·영지쟁탈 5회/+2,000만 G·옥새 비밀 주간 결산 100% 보존 · 금지어 0건 · /전장 푸터 v2.10.0.

29. [v2.10.1 🔥 검판매가 전체 2배 — 2027-01-02] 은우님 확정 선택 "🔥 2. 전체 판매가 2배! (1T +20강 4억 · 2T +20강 10억 · 강화해서 파는 맛 폭발!)".
   - SELL_PRICES 전체 ×2 — 1티어 20강 2억 → 4억 골드 (1강 30만→60만 … 19강 4,500만→9,000만) · TIER2_SELL_MULT ×2.5 유지 → 2티어 20강 5억 → 10억 골드.
   - 사용자 노출 문구 갱신: '검판매'로 2억 → 4억(_cmd_enhance +20 안내 카드) · '검판매'로 5억 → 10억(2티어 +20 달성) · '검판매'(2억 골드) → (4억 골드)(_cmd_promote 거절 안내) · '2티어 판매가: 20강 5억 → 10억' · 확률표 푸터 '19강 4,500만 → 20강 2억' → '19강 9,000만 → 20강 4억' · sell_price docstring.
   - 영지 판매가 버프(+2%/곳, 최대 +20%)·강동 적마(+8~18%) 합연산 공식 그대로 (풀버프 +38% → 1T +20강 5억 5,200만 G · 2T +20강 13억 8,000만 G).
   - /health sell_price_t1_max(400000000) 상수만 추가(개인정보 0) · 기존 DB·마커 2종·튜토리얼(692/554자)·내정보·출석·녹봉·천자 하사·영지쟁탈 5회/+2,000만 G·주간 개인 순위·3국 결산·천하비무 보상 OFF·검판매 무관 2억/5억 문구 100% 보존 · 금지어 0건 · /전장 푸터 v2.10.1.

[명시 없는 세부 수치는 전부 "기본값(조정 가능)"입니다 — 코드에 DEFAULT 표시]
"""

from __future__ import annotations

import base64
import copy
import datetime
from decimal import Decimal, ROUND_HALF_UP
import glob
import hashlib
import hmac
import html as html_lib
import io
import json
import math
import os
import random
import secrets
import tempfile
import threading
import time
import urllib.parse
from collections import deque
from urllib.request import Request, urlopen

from flask import Flask, Response, jsonify, redirect, render_template_string, request, send_file

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

    PIL_AVAILABLE = True
except Exception:  # Pillow 미설치 시에도 서버는 뜨도록 (이미지는 SVG 폴백)
    PIL_AVAILABLE = False

# ──────────────────────────────────────────────────────────────────────────────
# 0. 앱 설정 · 환경 변수
# ──────────────────────────────────────────────────────────────────────────────
APP_VERSION = "2.10.1"
# [v1.3.1] 주간 영지 점령 초기화 시작 주차 — 2027-01-04(월) 00:00 KST(2027-W01)부터 매주 월요일 초기화
TERRITORY_RESET_START_WEEK = "2027-W01"
SAVE_FILE = os.environ.get("SAVE_FILE_PATH", "game_save.json").strip() or "game_save.json"

# [v1.3.0] 씬 아트워크 — static/scenes/<file> (800×400 JPEG, 카카오 basicCard 썸네일 2:1)
SCENE_ASSETS = {
    "attendance": "attendance.jpg",
    "commission": "commission.jpg",
    "raid_easy": "raid_easy.jpg",
    "raid_mid": "raid_mid.jpg",
    "raid_hard": "raid_hard.jpg",
    "farm": "farm.jpg",
    "mine": "mine.jpg",
    "forge": "forge.jpg",
    "war": "war.jpg",
    "tutorial": "tutorial.jpg",
    "trade": "trade.jpg",
    "workshop": "workshop.jpg",
    "workshop_forge": "workshop_forge.jpg",
    "workshop_quench": "workshop_quench.jpg",
    "workshop_legend": "workshop_legend.jpg",
    "fire_attack": "fire_attack.jpg",
    "general_summon": "general_summon.jpg",
    "duel": "duel.jpg",
}
# [v2.2.0] 천하비무 무대 배경 4종 — static/scenes/duel_*.jpg (800×400 JPEG) · SCENE_ASSETS 와 별도 화이트리스트(/img/scene)
DUEL_STAGE_ASSETS = {
    "duel_yellow": "duel_yellow.jpg",
    "duel_hulao": "duel_hulao.jpg",
    "duel_redcliff": "duel_redcliff.jpg",
    "duel_imperial": "duel_imperial.jpg",
}
SCENE_CARDS = {
    "attendance": {
        "title": "📅 일일 출석 — 군자금 하사",
        "description": "황금빛 아침 햇살이 비치는 궁궐 정원 — 주군께 오늘의 출석 보상을 하사합니다.",
    },
    "commission": {
        "title": "📜 [의뢰소] — 천하 의뢰 게시판",
        "description": "저녁노을 물든 성시의 게시판에 새 의뢰서가 걸렸습니다. 출정 병력을 확인하고 수주하십시오.",
    },
    "raid_easy": {
        "title": "🏹 토벌 초급 — 황건적 장각 잔당",
        "description": "노란 수건을 두른 반군이 횃불을 들고 언덕을 오릅니다. 승리하면 파괴방지권을 노리십시오.",
    },
    "raid_mid": {
        "title": "🏹 토벌 중급 — 동탁의 철갑군",
        "description": "불타는 성문에서 흑철 기병이 쏟아져 나옵니다. 승리 시 파괴방지권 1장이 확정 지급됩니다.",
    },
    "raid_hard": {
        "title": "🏹 토벌 상급 — 여포의 비장군",
        "description": "붉은 천둥폭풍 아래 적토마와 방천화극의 여포 — 최대 2장의 파괴방지권이 걸려 있습니다.",
    },
    "farm": {
        "title": "🌾 둔전 — 군량 수확",
        "description": "아침 햇살 아래 황금빛 벼 이삭이 물결칩니다. 군량으로 병력을 모으고 장군을 훈련하십시오.",
    },
    "mine": {
        "title": "⛏️ 채굴 — 산악 광산",
        "description": "등불이 밝힌 깊은 갱도, 푸른 용린석과 금빛 광맥이 반짝입니다. 현철과 용린석을 캐내십시오.",
    },
    "forge": {
        "title": "🛡️ 파방제작 — 파괴방지권",
        "description": "용광로 불빛 아래 벼려지는 창날 — 파방제작으로 파괴방지권을 만들고, 낡은 지도에 깃든 비밀을 살피십시오.",
    },
    "war": {
        "title": "⚔️ 영지쟁탈 — 천하 공성",
        "description": "불화살이 쏟아지는 황혼의 평원 — 영지쟁탈로 이웃 주군의 성을 빼앗으십시오.",
    },
    "tutorial": {
        "title": "📜 삼국의 서막 입문 안내",
        "description": "검강화·영지 쟁탈·명장 공방까지\n골드와 군량으로 성장하는 삼국지 RPG!",
    },
    "trade": {
        "title": "🏪 웹 거래소 — 삼국의 서막",
        "description": "달빛 아래 등불이 밝혀진 성시의 야시장 — 골드·군량·파괴방지권을 주군끼리 거래하십시오.",
    },
    "workshop": {
        "title": "🔨 명장 공방 — 천하제일 대장공방",
        "description": "노을 깃든 장인의 공방 — 화로와 모루, 벽에 걸린 망치가 명품을 기다립니다. 턴제로 온도·조합을 맞춰 납품하십시오.",
    },
    "workshop_forge": {
        "title": "🔥 명장 공방 — 불리는 검",
        "description": "모루 위 백열한 검신을 망치로 두드립니다. 적정 온도에서 강타·정밀을 맞혀 품질을 높이십시오.",
    },
    "workshop_quench": {
        "title": "💧 명장 공방 — 담금질",
        "description": "붉게 달군 검을 담금통 위에 올렸습니다. 장인의 안내를 살펴 알맞은 담금질 재료를 고르십시오.",
    },
    "workshop_legend": {
        "title": "✨ 명장 공방 — 명품 탄생",
        "description": "붉은 비단 위에 빛나는 걸작 — 오늘의 납품이 도감에 새겨집니다.",
    },
    "fire_attack": {
        "title": "🔥 적벽 화계 — 붉은 달과 불타는 수군",
        "description": "붉은 달이 뜬 밤, 쇠사슬로 묶인 적 함선을 불화살이 뒤덮습니다. 2턴 전술로 파괴방지권을 노리십시오.",
    },
    "general_summon": {
        "title": "👑 명장 소환 — 황금빛 천 강림",
        "description": "어두운 제단에 황금빛 기둥이 내려앉습니다. 장군 소환권으로 천하의 명장을 부르십시오.",
    },
    "duel": {
        "title": "⚔️ 천하비무 — 달빛 아래 검무",
        "description": "달빛 아래 두 장수가 청과 홍의 검기를 맞부딪칩니다. 강격·방비·속격의 수읽기로 승부하십시오.",
    },
}
RAID_TIER_SCENES = {"초급": "raid_easy", "중급": "raid_mid", "상급": "raid_hard"}
KST = datetime.timezone(datetime.timedelta(hours=9))

# 기본 한국어 폰트 후보 (Render/Linux/Colab/macOS/Windows 공통 탐색)
KOREAN_FONT_CANDIDATES = [
    os.environ.get("KOREAN_FONT_PATH", "").strip(),
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgun.ttf",
]
KOREAN_FONT_GLOBS = [
    "/usr/share/fonts/**/*CJK*kr*.ttf",
    "/usr/share/fonts/**/*CJK*kr*.otf",
    "/usr/share/fonts/**/*Nanum*Gothic*.ttf",
    "/usr/share/fonts/**/wqy-zenhei.ttc",
    "/usr/share/fonts/**/UnDotum.ttf",
    "/usr/share/fonts/**/*NotoSansCJK*Regular*",
]
LATIN_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
# 한글 폰트가 전혀 없는 Render 무료 인스턴스에서도 PNG 한글이 깨지지 않게 1회 자동 내려받기 (실패해도 안전 폴백)
DEFAULT_KOREAN_FONT_URL = (
    "https://raw.githubusercontent.com/google/fonts/main/ofl/nanumgothic/NanumGothic-Regular.ttf"
)
FONT_DOWNLOAD_TIMEOUT = 4

app = Flask(__name__)
app.json.ensure_ascii = False

# ──────────────────────────────────────────────────────────────────────────────
# 1. 게임 상수 (원문 회수 스펙 반영)
# ──────────────────────────────────────────────────────────────────────────────
FACTIONS = ["위(魏)", "촉(蜀)", "오(吳)"]
FACTION_COLORS = {"위(魏)": "#2563eb", "촉(蜀)": "#16a34a", "오(吳)": "#dc2626"}

# 영지 위계: 산 < 일반영지 < 궁
RANK_ORDER = {"산": 1, "일반영지": 2, "궁": 3}

# 최종 15개 영지 — 은우님이 보내 주신 실제 영지 풍경 15장(산 5 < 일반영지 8 < 궁 2) 기준
TERRITORIES = [
    {"name": "태항산", "rank": "산", "color": "#64748b", "roman": "TAEHANGSAN", "img": "taehangsan", "env_key": "IMG_TER_TAEHANGSAN"},
    {"name": "무릉산", "rank": "산", "color": "#0f766e", "roman": "MUREUNGSAN", "img": "mureungsan", "env_key": "IMG_TER_MUREUNGSAN"},
    {"name": "검각산", "rank": "산", "color": "#7c2d12", "roman": "GEOMGAKSAN", "img": "geomgaksan", "env_key": "IMG_TER_GEOMGAKSAN"},
    {"name": "왕옥산", "rank": "산", "color": "#334155", "roman": "WANGOKSAN", "img": "wangoksan", "env_key": "IMG_TER_WANGOKSAN"},
    {"name": "회계산", "rank": "산", "color": "#3f6212", "roman": "HOEGYESAN", "img": "hoegyesan", "env_key": "IMG_TER_HOEGYESAN"},
    {"name": "형주", "rank": "일반영지", "color": "#0891b2", "roman": "HYEONGJU", "img": "hyeongju", "env_key": "IMG_TER_HYEONGJU"},
    {"name": "익주", "rank": "일반영지", "color": "#16a34a", "roman": "IKJU", "img": "ikju", "env_key": "IMG_TER_IKJU"},
    {"name": "여남", "rank": "일반영지", "color": "#65a30d", "roman": "YEONAM", "img": "yeonam", "env_key": "IMG_TER_YEONAM"},
    {"name": "남양", "rank": "일반영지", "color": "#9333ea", "roman": "NAMYANG", "img": "namyang", "env_key": "IMG_TER_NAMYANG"},
    {"name": "강하", "rank": "일반영지", "color": "#0284c7", "roman": "GANGHA", "img": "gangha", "env_key": "IMG_TER_GANGHA"},
    {"name": "장안", "rank": "일반영지", "color": "#d97706", "roman": "JANGAN", "img": "jangan", "env_key": "IMG_TER_JANGAN"},
    {"name": "수춘", "rank": "일반영지", "color": "#4f46e5", "roman": "SUCHUN", "img": "suchun", "env_key": "IMG_TER_SUCHUN"},
    {"name": "북평", "rank": "일반영지", "color": "#b45309", "roman": "BUKPYEONG", "img": "bukpyeong", "env_key": "IMG_TER_BUKPYEONG"},
    {"name": "낙양궁", "rank": "궁", "color": "#e11d48", "roman": "NAKYANGGUNG", "img": "nakyanggung", "env_key": "IMG_TER_NAKYANGGUNG"},
    {"name": "업성궁", "rank": "궁", "color": "#2563eb", "roman": "UPSEONGGUNG", "img": "upseonggung", "env_key": "IMG_TER_UPSEONGGUNG"},
]
TERRITORY_MAP = {t["name"]: t for t in TERRITORIES}
TERRITORY_NAMES = [t["name"] for t in TERRITORIES]

# 구버전 game_save.json 호환: 이전 15영지 이름 → 새 15영지 이름 (2026-12-26 실제 영지 사진 기준)
LEGACY_TERRITORY_ALIASES = {
    "업성": "업성궁",
    "낙양": "낙양궁",
    "성도": "익주",
    "태산": "태항산",
    "함곡관": "검각산",
    "적벽산": "강하",
    "허창": "여남",
    "건업": "수춘",
    "강릉": "형주",
    "서량": "장안",
}

# 영지 점령 조건 (DEFAULT — 턴 27·28·40 기준 기본값, 조정 가능)
TERRITORY_CAPTURE_COST = {"산": 10_000_000, "일반영지": 30_000_000, "궁": 80_000_000}
TERRITORY_CAPTURE_TROOPS = {"산": 20, "일반영지": 40, "궁": 100}

# 영지 강화: 최대 +10강, 1회 1,000만 골드 "고정" (은우님 직접 확정 — 지수식 금지!)
TERRITORY_MAX_LEVEL = 10
TERRITORY_UPGRADE_COST = 10_000_000

# 영지 보급 보너스 (DEFAULT — 기본값: 등급별 기본 + 강화 1단계당 증가)
TERRITORY_SUPPLY_BASE = {"산": 1_000_000, "일반영지": 2_000_000, "궁": 4_000_000}
TERRITORY_SUPPLY_STEP = {"산": 300_000, "일반영지": 500_000, "궁": 1_000_000}

# [v2.10.0] 🏆 주간 개인 순위 결산 — 영지 초기화 직전 1회 지급 (영지 1곳 이상 보유 주군 순위별 · 기존 영지별 지급 대체)
TERRITORY_WEEKLY_RANK_REWARDS = (
    {"rank": 1, "gold": 500_000_000, "tickets": 10, "food": 250},
    {"rank": 2, "gold": 300_000_000, "tickets": 7, "food": 150},
    {"rank": 3, "gold": 200_000_000, "tickets": 5, "food": 100},
    {"rank": 4, "gold": 100_000_000, "tickets": 3, "food": 50},   # 4~5위
    {"rank": 6, "gold": 30_000_000, "tickets": 1, "food": 0},     # 6위 이하(영지 1곳+)
)
# [v2.10.0] 🏴 주간 3국 세력 승리 보상 — week_score > 0 소속 주군 전원에게 지급 (개인 순위 보상과 중복 가능)
FACTION_WEEKLY_RANK_REWARDS = (
    {"rank": 1, "gold": 200_000_000, "tickets": 5, "food": 100},
    {"rank": 2, "gold": 100_000_000, "tickets": 2, "food": 50},
    {"rank": 3, "gold": 30_000_000, "tickets": 1, "food": 0},
)
# [v2.10.0] ⛰️ 영지 등급별 고유 버프 3종 (기존 영지 혜택·경제 버프는 그대로 유지)
TERRITORY_SAN_TICKET_DISCOUNT = 10            # 산 1곳당 '파방제작' 군량 -10석 (최대 3곳 -30석 → 최저 70석)
TERRITORY_SAN_TICKET_MAX_COUNT = 3
TERRITORY_SAN_TICKET_FLOOR = 70               # 파방제작 군량 최저치
TERRITORY_NORMAL_STIPEND_BONUS = 500_000      # 일반영지 1곳당 '녹봉' 시간당 +50만 G (최대 3곳 +150만 G/h)
TERRITORY_NORMAL_STIPEND_MAX_COUNT = 3
TERRITORY_PALACE_ENHANCE_BONUS = 3.0          # 궁 1곳당 '검강화' 성공률 +3%p (최대 2곳 +6%p)
TERRITORY_PALACE_MAX_COUNT = 2
# [v2.8.0] ⚒️ 영지 경제 버프 — 영지 1곳당 검 강화비 -2% · 판매가 +2% (최대 20% = 영지 10곳에서 캡)
TERRITORY_ENHANCE_DISCOUNT_STEP = 0.02
TERRITORY_SELL_BONUS_STEP = 0.02
TERRITORY_ECON_BUFF_CAP = 0.20

# 삼국지 보급로 연결망 (실제 15개 영지 기준, 20개 노선 — 지리 기반, 전 노드 BFS 연결)
SUPPLY_ROUTES = [
    {"id": 1, "a": "장안", "b": "낙양궁"},
    {"id": 2, "a": "낙양궁", "b": "업성궁"},
    {"id": 3, "a": "낙양궁", "b": "남양"},
    {"id": 4, "a": "남양", "b": "여남"},
    {"id": 5, "a": "여남", "b": "수춘"},
    {"id": 6, "a": "남양", "b": "형주"},
    {"id": 7, "a": "형주", "b": "강하"},
    {"id": 8, "a": "강하", "b": "무릉산"},
    {"id": 9, "a": "무릉산", "b": "익주"},
    {"id": 10, "a": "익주", "b": "검각산"},
    {"id": 11, "a": "검각산", "b": "장안"},
    {"id": 12, "a": "업성궁", "b": "북평"},
    {"id": 13, "a": "업성궁", "b": "태항산"},
    {"id": 14, "a": "태항산", "b": "낙양궁"},
    {"id": 15, "a": "태항산", "b": "왕옥산"},
    {"id": 16, "a": "왕옥산", "b": "낙양궁"},
    {"id": 17, "a": "수춘", "b": "회계산"},
    {"id": 18, "a": "강하", "b": "회계산"},
    {"id": 19, "a": "형주", "b": "무릉산"},
    {"id": 20, "a": "북평", "b": "태항산"},
]
SUPPLY_ROUTE_MAP = {r["id"]: r for r in SUPPLY_ROUTES}
RANK_ROUTE_WEIGHT = {"산": 1, "일반영지": 2, "궁": 3}
# 약탈 보상 (DEFAULT): 800만 + 등급가중치 합 × 100만 → 1,000만 ~ 1,300만 골드
PILLAGE_ROUTE_BASE = 8_000_000
PILLAGE_ROUTE_RANK_BONUS = 1_000_000
PILLAGE_SUCCESS_RATE = 85.0  # DEFAULT (%)
PILLAGE_FAIL_PENALTY = 2_000_000  # DEFAULT

# 보급 / 약탈 일일 제한 — KST 자정 리셋
SUPPLY_BASE_GOLD = 5_000_000  # 은우님 확정: 기본 보급 500만 골드 (변경 금지)
DAILY_SUPPLY_LIMIT = 3  # 은우님 확정: 하루 3회
DAILY_PILLAGE_LIMIT = 3  # 은우님 확정: 하루 3회

# 모병 — 은우님 확정: 10명당 500만 골드
TROOP_BATCH = 10
TROOP_BATCH_COST = 5_000_000

# [v1.7.0] 병종 분배 — 창병 · 방패병 · 궁수 + 미배치 예비 병력
TROOP_CLASS_ORDER = ("창병", "방패병", "궁수")
TROOP_CLASS_FIELDS = {"창병": "troops_spear", "방패병": "troops_shield", "궁수": "troops_archer"}
TROOP_CLASS_KEYS = ("troops_spear", "troops_shield", "troops_archer", "troops_reserve")
TROOP_RESERVE_LABEL = "미배치"
TROOP_MIGRATION_FLAG = "troops_migrated_v170"
TROOP_MATCHUP_MAX_PCT = 10.0  # 삼각상성(전투력 동일 10점 · 상성만) 최대 보정 ±10.0%p
# 상성 행렬 [내 병종][상대 병종]: 창병(0) > 방패병(1) > 궁수(2) > 창병(0)
TROOP_COUNTER_MATRIX = (
    (0, 1, -1),
    (-1, 0, 1),
    (1, -1, 0),
)
TROOP_ASSIGN_WORDS = ("전부", "모두", "올인", "다")

# 유저 간 전쟁 — 2일에 3회 (48시간 롤링 창), KST 표시
WAR_WINDOW_SECONDS = 48 * 3600
WAR_MAX_PER_WINDOW = 3
WAR_WIN_GOLD = 100_000_000  # 은우님 확정: 승리 +1억 골드

# 3국 미션 점수 (턴 57 원문 기준)
MISSION_POINTS = {
    "territory_upgrade": 10,
    "pillage": 15,
    "enhance_20": 50,
    "war_win": 100,
}
MISSION_TABLE = [
    ("영지 강화 성공", "territory_upgrade", 10),
    ("약탈 성공", "pillage", 15),
    ("20강 검 달성", "enhance_20", 50),
    ("대규모 전쟁 승리", "war_win", 100),
]

# ── v1.1.0 골드 수급처 확장 — 전부 KST 자정 리셋 · 기존 확률/판매가/전쟁 규칙 불변 ──
# 1) 출석: 하루 1회 — 1일 1,000만 / 2일 1,300만 / 3일 1,600만 / 4일 1,900만 / 5일 2,200만 / 6일 2,500만 / 7일 이상 3,000만
#    7일마다(7·14·21…) 연속 달성 보너스 +5,000만 골드
ATTENDANCE_BASE_GOLD = 10_000_000
ATTENDANCE_STEP_GOLD = 3_000_000
ATTENDANCE_CAP_STREAK = 7
ATTENDANCE_CAP_GOLD = 30_000_000
ATTENDANCE_MILESTONE_EVERY = 7
ATTENDANCE_MILESTONE_BONUS = 50_000_000

# 2) 의뢰소(별칭: 순찰): 하루 총 3회 · 각 의뢰 하루 1회 — [의뢰소] 5종 게시판 (성공 시 보상 + 영지 1곳당 +10%, 최대 +100%)
#    보상 비율 30:50:70:80:150 × 300,000 = 900만 / 1,500만 / 2,100만 / 2,400만 / 4,500만 G
#    실패해도 병력·무기·영지 피해 없음 (위로금 = 기본 보상의 20%, 최소 200만 G)
DAILY_PATROL_LIMIT = 3
PATROL_TERRITORY_BONUS_STEP = 10   # 영지 1곳당 +10%p
PATROL_TERRITORY_BONUS_CAP = 100   # 최대 +100%
COMMISSION_CONSOLATION_RATE = 20   # 실패 위로금 = 기본 보상의 20%
COMMISSION_CONSOLATION_MIN = 2_000_000
COMMISSIONS = [
    {
        "id": 1, "name": "도적토벌", "rank": "A", "reward": 24_000_000, "deadline": "2일",
        "troops": 3, "condition": "없음", "success_rate": 75.0,
        "success_line": "주군, 산적 소굴을 소탕하고 노획품을 챙겨 돌아왔습니다. 도적 떼가 다시는 이 길을 넘보지 못하겠습니다.",
        "fail_line": "주군, 도적들이 산길로 흩어져 소탕에 실패했습니다. 그러나 병력 손실은 없사옵니다.",
    },
    {
        "id": 2, "name": "인질구출", "rank": "B+", "reward": 15_000_000, "deadline": "1일",
        "troops": 2, "condition": "인질에게 피해가 없어야 함", "success_rate": 85.0,
        "success_line": "주군, 인질 전원 무사 구출! 단 한 명의 상처도 없습니다.",
        "fail_line": "주군, 인질에게 피해가 가지 않도록 조심하다 구출에 실패했습니다. 병력은 무사합니다.",
    },
    {
        "id": 3, "name": "기지 정찰", "rank": "A-", "reward": 21_000_000, "deadline": "5일",
        "troops": 4, "condition": "기지의 구조 파악", "success_rate": 80.0,
        "success_line": "주군, 기지의 구조를 낱낱이 파악해 지도를 완성했습니다.",
        "fail_line": "주군, 순찰대에 발각되어 정찰에 실패했습니다. 병력 손실은 없사옵니다.",
    },
    {
        "id": 4, "name": "식량 조달", "rank": "D+", "reward": 9_000_000, "deadline": "6일",
        "troops": 2, "condition": "없음", "success_rate": 95.0,
        "success_line": "주군, 곡식을 가득 실은 수레를 무사히 들여왔습니다.",
        "fail_line": "주군, 장마로 수레가 길에 막혀 조달에 실패했습니다. 병력 손실은 없사옵니다.",
    },
    {
        "id": 5, "name": "첩보", "rank": "A+", "reward": 45_000_000, "deadline": "14일",
        "troops": 1, "condition": "들키지 않고 잠입", "success_rate": 60.0,
        "success_line": "주군, 들키지 않고 잠입해 기밀을 입수했습니다!",
        "fail_line": "주군, 미행에 발각되어 첩보에 실패했습니다. 병력 손실은 없사옵니다.",
    },
]
COMMISSION_MAP = {c["id"]: c for c in COMMISSIONS}

# 3) 토벌: 하루 1회 — 3개 보스, 파괴방지권의 주요 획득처 (패배해도 무기·영지 피해 없음)
#    승률 = clamp(chance_base + calc_power × chance_per_power, chance_min, chance_max) %
DAILY_RAID_LIMIT = 1
RAID_TICKET_DROP_RATE = 60.0       # 초급 승리 시 파괴방지권 1장 드롭 확률 (%)
RAID_TOP_EXTRA_TICKET_RATE = 35.0  # 상급 승리 시 추가 +1장 확률 (%)
RAID_TIERS = {
    "초급": {
        "name": "황건적 장각 잔당",
        "recommend": "신규 · +0~+9강",
        "win_gold": 15_000_000,
        "lose_gold": 5_000_000,
        "chance_base": 65.0, "chance_per_power": 0.03, "chance_min": 55.0, "chance_max": 90.0,
    },
    "중급": {
        "name": "동탁의 철갑군",
        "recommend": "+10~+15강 · 병력 20+",
        "win_gold": 25_000_000,
        "lose_gold": 6_000_000,
        "chance_base": 35.0, "chance_per_power": 0.08, "chance_min": 30.0, "chance_max": 85.0,
    },
    "상급": {
        "name": "여포의 비장군",
        "recommend": "+16강+ · 병력 50+",
        "win_gold": 40_000_000,
        "lose_gold": 8_000_000,
        "chance_base": 20.0, "chance_per_power": 0.045, "chance_min": 20.0, "chance_max": 75.0,
    },
}
RAID_TIER_ORDER = ["초급", "중급", "상급"]

# 4) 최초 파괴 방어(생애 1회 무료 · 기본 보유) + 파괴방지권(토벌 보상 · 반복 사용)
#    [v1.1.1] 기본은 '파방: 수동 (파방강화)' — protect_mode == "off".
#    - 일반 '검강화'는 기본(off)에서 어떤 방어 수단도 자동 소모하지 않는다 (은우님: "파방 원할 때 쓰게").
#    - '파방강화'(use_protection=True) — 수단(최초 파괴 방어 또는 파괴방지권) 확인 후 '파괴' 판정 시
#      ① first_destroy_shield가 True면 먼저 소모 → 단계 유지, ② 아니면 protect_tickets 1장 소모 → 단계 유지.
#    - 플레이어가 '파방 켬'/'방지권 18' 등으로 자동 보호를 명시적으로 켠 경우(protect_mode != off)에만
#      일반 '검강화'에서도 ① first_destroy_shield → ② 기준(+10/+15/+18/+19강, all=+10강~) 이상이면 ticket 1장 소모 → 단계 유지.
#    - 어느 경우에도 ENHANCE_TABLE 과 resolve_enhance(lv) 는 절대 변경하지 않는다.
PROTECT_MODES = ("off", "10", "15", "18", "19", "all")
PROTECT_DEFAULT_MODE = "off"
PROTECT_MANUAL_FLAG = "protect_manual_v111"  # v1.1.0 → v1.1.1 1회성 마이그레이션 플래그

# 5) [v1.2.0] 군량(둔전) · 현철(채굴·대장간) 이중 화폐 — 은우님 지시 "형주처럼 풍부한 땅에 군량 많이 나오게"
#    · 기존 골드 규칙(확률표·판매가·보급·출석·의뢰·토벌·전쟁·영지)은 일절 변경하지 않는다.
FOOD_FARM_DAILY_LIMIT = 3
FOOD_FARM_BASE_MIN = 30
FOOD_FARM_BASE_MAX = 60
FOOD_FARM_BOUNTY_RATE = 15.0      # 풍년(대풍) 확률 %
FOOD_FARM_BOUNTY_MULT = 1.5
FOOD_TERRITORY_BONUS_CAP = 100    # 영지 식량 보너스 상한 (전 영지 합 134석 → 상한 100석)
TERRITORY_FOOD_BONUS_FALLBACK = 5
# 영지별 군량(둔전) 보너스 — 실제 15개 영지 이름과 1:1:
#   곡창 대지 +15 (형주·익주·강하) / 도읍·궁 +12 (낙양궁·업성궁) / 비옥한 평야 +10 (여남·남양·수춘·장안·북평) / 산악 지대 +3 (5산)
TERRITORY_FOOD_BONUS = {
    "형주": 15, "익주": 15, "강하": 15,
    "낙양궁": 12, "업성궁": 12,
    "여남": 10, "남양": 10, "수춘": 10, "장안": 10, "북평": 10,
    "태항산": 3, "무릉산": 3, "검각산": 3, "왕옥산": 3, "회계산": 3,
}
FOOD_TROOP_COST = 20
FOOD_TROOP_GAIN = 10
FOOD_COMMISSION_COST = 60
FOOD_COMMISSION_EXTRA_MAX = 2     # '군량 의뢰'로 늘릴 수 있는 일일 의뢰 횟수 상한
FOOD_RAID_COST = 100
FOOD_RAID_EXTRA_MAX = 1           # '군량 토벌'로 늘릴 수 있는 일일 토벌 횟수 상한
FOOD_EXCHANGE_COST = 40
FOOD_EXCHANGE_GOLD = 10_000_000

MINE_DAILY_LIMIT = 3
MINE_IRON_MIN = 2
MINE_IRON_MAX = 5
MINE_MOUNTAIN_BONUS = 1           # 산(rank == "산") 영지 1곳 이상 보유 시 현철 +1
MINE_DRAGON_STONE_RATE = 25.0     # 용린석 1개 획득 확률 %
MINE_LOCATIONS = ["태항산", "무릉산", "검각산", "왕옥산", "회계산"]
IRON_ENHANCE_COST = 5             # 철강화 — 현철 5개 · 0 G
IRON_TICKET_COST = 8              # (legacy v1.2.0 상수 — v2.5.0부터 미사용, 데이터 호환용)
TICKET_DRAGON_STONE_COST = 2       # (legacy)
TICKET_FOOD_COST = 100             # [v2.5.0] 파방제작 — 군량 100석 → 파괴방지권 1장 (0 G)
WHETSTONE_IRON_COST = 4           # 숫돌 — 현철 4개 → 다음 강화 1회 성공률 +3.0%p
WHETSTONE_BONUS = 3.0

# [v1.6.0] 명장 공방 — 솔로 턴제 제작 미니게임 (대장간과 완전 별개 · 장인 등급·도감·일일 납품 한도)
WORKSHOP_DAILY_GOLD_CAP = 50_000_000        # 하루 납품 수익 상한 (5,000만 G · KST 자정 초기화)
WORKSHOP_LEVEL_MIN_XP = (0, 80, 200, 380, 600, 900)  # Lv.1~Lv.6(명장) 최소 숙련 XP
WORKSHOP_MAX_LEVEL = len(WORKSHOP_LEVEL_MIN_XP)
WORKSHOP_FIRST_CRAFT_BONUS = 1_000_000      # 도감 최초 완성 보너스 (일일 한도와 별도 · 도안당 1회)
WORKSHOP_FIRST_LEGEND_BONUS = 5_000_000     # 도감 첫 전설 보너스 (일일 한도와 별도 · 도안당 1회)
WORKSHOP_IRON_XP_BONUS = 15                 # [v2.5.1] 7·8 특별 도안(군량 재료) 완성 시 추가 XP (상수명은 호환 유지)
WORKSHOP_HAHPUM_QUALITY_CAP = 35            # 내구/턴 소진 강제 하품 품질 상한
WORKSHOP_GUST_RATE = 0.15                   # ~15% 화로 돌풍 이벤트
WORKSHOP_START_TEMP = 600
WORKSHOP_TEMP_MIN = 400
WORKSHOP_TEMP_MAX = 1150
WORKSHOP_QUENCH_CHOICES = ("찬물", "기름", "소금물")
# 품질 구간 → (등급, 품질 상한, 기본 대금, 기본 숙련 XP)
WORKSHOP_GRADES = (
    ("하품", 39, 500_000, 10),
    ("양품", 59, 1_200_000, 20),
    ("상품", 79, 2_000_000, 30),
    ("명품", 94, 3_500_000, 45),
    ("전설", 100, 6_000_000, 65),
)
WORKSHOP_GRADE_ICONS = {"하품": "🪨", "양품": "🔹", "상품": "🔸", "명품": "💎", "전설": "🌟"}
# 도안 8종 — 은우님 확정 수치. hint 는 정답 라벨 없이 재료를 연상시키는 장인의 안내(찬물/기름/소금물)
WORKSHOP_BLUEPRINTS = [
    {"id": 1, "name": "청동 단도", "req_level": 1, "cost_food": 0, "temp_min": 680, "temp_max": 760,
     "target_progress": 100, "quench": "찬물", "max_turns": 12, "mult": 1.0, "legend_bonus": 0,
     "hint": "우물에서 막 길어 올린 얼음처럼 찬 샘물이 푸른 김을 내뿜습니다."},
    {"id": 2, "name": "철제 창끝", "req_level": 1, "cost_food": 0, "temp_min": 720, "temp_max": 800,
     "target_progress": 105, "quench": "기름", "max_turns": 12, "mult": 1.0, "legend_bonus": 0,
     "hint": "참기름을 가득 채운 나무 통이 매끄러운 윤기를 흘립니다."},
    {"id": 3, "name": "철갑 투구", "req_level": 2, "cost_food": 0, "temp_min": 750, "temp_max": 820,
     "target_progress": 115, "quench": "소금물", "max_turns": 13, "mult": 1.15, "legend_bonus": 0,
     "hint": "굵은 천일염을 녹여 만든 간수가 든 큰 독이 소금 결정으로 반짝입니다."},
    {"id": 4, "name": "백은 방패", "req_level": 3, "cost_food": 0, "temp_min": 780, "temp_max": 850,
     "target_progress": 125, "quench": "찬물", "max_turns": 13, "mult": 1.25, "legend_bonus": 0,
     "hint": "깊은 산골 우물에서 길어 올린 차가운 물동이가 서늘한 기운을 풍깁니다."},
    {"id": 5, "name": "쌍룡 장검", "req_level": 4, "cost_food": 0, "temp_min": 820, "temp_max": 880,
     "target_progress": 135, "quench": "기름", "max_turns": 14, "mult": 1.40, "legend_bonus": 0,
     "hint": "아마씨 기름을 데워 둔 항아리에서 고소한 기름 내음이 번집니다."},
    {"id": 6, "name": "청동 보정", "req_level": 5, "cost_food": 0, "temp_min": 840, "temp_max": 900,
     "target_progress": 140, "quench": "소금물", "max_turns": 14, "mult": 1.55, "legend_bonus": 0,
     "hint": "소금을 가득 녹인 짠 독이 표면에 하얀 소금막을 띄웁니다."},
    {"id": 7, "name": "현철 장궁", "req_level": 1, "cost_food": 20, "temp_min": 860, "temp_max": 920,
     "target_progress": 145, "quench": "기름", "max_turns": 14, "mult": 1.80, "legend_bonus": 8,
     "hint": "들기름을 붓고 불에 데워 둔 기름 항아리가 윤기 있게 번쩍입니다."},
    {"id": 8, "name": "칠성 보검", "req_level": 3, "cost_food": 40, "temp_min": 900, "temp_max": 950,
     "target_progress": 155, "quench": "찬물", "max_turns": 15, "mult": 2.10, "legend_bonus": 10,
     "hint": "한겨울 얼음을 띄운 냉수가 담긴 통이 하얗게 김이 서립니다."},
]
WORKSHOP_BLUEPRINT_MAP = {bp["id"]: bp for bp in WORKSHOP_BLUEPRINTS}
WORKSHOP_ACTION_ALIASES = {
    "풀무": "풀무",
    "조절": "조절", "불조절": "조절",
    "강타": "강타",
    "정밀": "정밀", "정밀타": "정밀",
    "식히기": "식히기",
}
WORKSHOP_BARE_FORGE = {"풀무", "불조절", "강타", "정밀타", "정밀", "식히기"}
WORKSHOP_BARE_QUENCH = {"찬물", "기름", "소금물"}

# [v1.4.0] 전국옥새(傳國玉璽) 이스터에그 쟁탈전 — 비밀 글로벌 상태(db["imperial_seal"])
IMPERIAL_SEAL_KEY = "imperial_seal"
TERRITORY_SHIELDS_KEY = "territory_shields"  # [v1.4.0] 영지쟁탈 후 1시간 재쟁탈 보호
# [v1.5.0] 웹 거래소(/거래소) — 최상위 메타 키와 거래 상수
TRADE_SECRET_KEY = "trade_secret"
TRADE_OFFERS_KEY = "trade_offers"
DUEL_RANKING_STATE_KEY = "duel_ranking_state"  # [v1.8.0] 천하비무 시즌 결산 기록 (플레이어 아님)
PVP_ROOMS_KEY = "pvp_rooms"  # [v1.8.4] ⚡ 실시간 유저 대결 방 (플레이어 아님)
# [v2.8.0] 👑 천자 하사 — 하루 1회 무료 청원 1장(전원 공정 · 영지 보너스 없음) · 매일 자정 천자가 1명 택해 황은 1억 G + 나머지 노자 500만 G
ROYAL_GRANT_STATE_KEY = "royal_grant_state"
ROYAL_GRANT_FIRST_PRIZE = 100_000_000      # 황은 — 천자가 택한 1명
ROYAL_GRANT_PART_PRIZE = 5_000_000         # 노자 — 나머지 청원 제후 전원
ROYAL_GRANT_TICKET_MIN = 1                 # 청원 죽간 번호 '001'~'999' (당일 청원 제후끼리 중복 없음)
ROYAL_GRANT_TICKET_MAX = 999
ROYAL_GRANT_SETTLED_KEEP = 14              # settled_dates 최근 보관 수 (DB 비대화 방지)
# 사용자 노출 명칭(명령·문구·국가업무·튜토리얼·기록·알림 — 현대적 도박 용어 0건)
ROYAL_GRANT_CMD_LABEL = "하사"             # 대표 명령·퀵리플라이·국가업무·튜토리얼에 쓰는 이름
ROYAL_GRANT_BRAND = "천자 하사"            # 응답 제목·안내 문구에 쓰는 이름
ROYAL_GRANT_ALIASES = (ROYAL_GRANT_CMD_LABEL, "천자하사", "하사청원", "하사확인", "하사결과", "황은", "오늘하사")
ROYAL_GRANT_ALIASES = tuple(dict.fromkeys("".join(a.split()) for a in ROYAL_GRANT_ALIASES if a))
# [v2.9.0] ⏳ 녹봉 — 시간 적립형 골드 수급 (시간당 +200만 G · 최대 12시간 = 2,400만 G · 1시간 단위 정산, 나머지 초 보존)
STIPEND_GOLD_PER_HOUR = 2_000_000
STIPEND_MAX_HOURS = 12
STIPEND_INTERVAL_SEC = 3600
STIPEND_MAX_GOLD = STIPEND_GOLD_PER_HOUR * STIPEND_MAX_HOURS
STIPEND_ALIASES = tuple(dict.fromkeys("".join(a.split()) for a in ("녹봉", "녹봉수령", "봉록", "급료", "녹봉확인") if a))
NON_PLAYER_DB_KEYS = (IMPERIAL_SEAL_KEY, TERRITORY_SHIELDS_KEY, TRADE_SECRET_KEY, TRADE_OFFERS_KEY, DUEL_RANKING_STATE_KEY, PVP_ROOMS_KEY, ROYAL_GRANT_STATE_KEY)
TRADE_CONDITIONS = {
    "3": {"id": "3", "item_type": "food", "item_amount": 10, "pay_type": "gold", "pay_amount": 5_000_000, "is_gold": True,
          "label": "군량 10석 ↔ 500만 골드"},
    "4": {"id": "4", "item_type": "protect_tickets", "item_amount": 1, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "파괴방지권 1장 ↔ 1,000만 골드"},
}
TRADE_CONDITION_ORDER = ("3", "4")
# [v2.5.1] 구버전(현철·용린석) 거래 조건 — 신규 제안은 차단하고, 이미 열린 대기 제안의 표시·취소·정산 호환용으로만 남긴다.
TRADE_LEGACY_CONDITIONS = {
    "1": {"id": "1", "item_type": "dragon_stone", "item_amount": 1, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "용린석 1개 ↔ 1,000만 골드"},
    "2": {"id": "2", "item_type": "iron", "item_amount": 10, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "현철 10개 ↔ 1,000만 골드"},
    "5": {"id": "5", "item_type": "iron", "item_amount": 5, "pay_type": "food", "pay_amount": 10, "is_gold": False,
          "label": "현철 5개 ↔ 군량 10석"},
}
TRADE_DEPRECATED_CONDITION_IDS = ("1", "2", "5")
TRADE_DEPRECATED_ASSETS = ("iron", "dragon_stone")
TRADE_DEPRECATED_MSG = "간소화 업데이트로 현철·용린석 거래는 종료되었습니다."
# [v2.5.1] 1회성 간소화 정산 보상 — 구 거래소 시세(현철 5↔군량 10 · 용린석 1↔1,000만 G)
LEGACY_MATERIAL_COMP_VERSION = "2027-01-02-v1"
LEGACY_IRON_TO_FOOD = 2                 # 현철 1개 → 군량 2석
LEGACY_DRAGON_STONE_TO_GOLD = 10_000_000  # 용린석 1개 → 골드 1,000만
TRADE_ASSET_FIELDS = ("gold", "dragon_stone", "iron", "food", "protect_tickets")
TRADE_ASSET_LABELS = {"gold": "골드", "dragon_stone": "용린석", "iron": "현철", "food": "군량", "protect_tickets": "파괴방지권"}
# [v1.5.1] 거래소 아이콘 화이트리스트 — static/trade/<name>.jpg (256×256, 글자 없는 일러스트)
TRADE_ICONS = {"gold", "food", "iron", "dragon_stone", "protect_ticket"}
TRADE_ASSET_ICON_KEYS = {
    "gold": "gold", "food": "food", "iron": "iron",
    "dragon_stone": "dragon_stone", "protect_tickets": "protect_ticket",
}
TRADE_ASSET_UNITS = {"gold": "", "dragon_stone": "개", "iron": "개", "food": "석", "protect_tickets": "장"}
TRADE_MAX_PENDING_OUT = 5          # 1인당 동시 대기(보낸) 제안 한도
TRADE_EXPIRE_SECONDS = 86400       # 24시간 후 자동 만료 · 보관 자산 반환
TRADE_MAX_DISCOUNT = 10            # 판매자 골드 할인 0~10% (정수)
TRADE_KEPT_SETTLED = 100           # 정산 완료 제안 보관 상한 (대기 제안은 전부 보관)
TRADE_STATUS_LABELS = {
    "pending": "⏳ 대기 중", "accepted": "✅ 성립", "rejected": "❌ 거절", "canceled": "↩️ 취소", "expired": "⌛ 만료",
}
GUNRYEONG_MIN_LEN = 4
GUNRYEONG_MAX_LEN = 20
GUNRYEONG_PBKDF2_ITER = 120_000
TRADE_PATH = "/거래소"
TRADE_COOKIE_NAME = "samguk_trade"
TRADE_COOKIE_MAX_AGE = 30 * 86400
TRADE_LOGIN_MAX_FAILS = 8
TRADE_LOGIN_WINDOW = 600
SEAL_MAP_GOLD_COST = 20_000_000    # [v2.5.0] 낡은 지도 제작 — 골드 2,000만 + 군량 40석
SEAL_MAP_STONE_COST = 2            # (legacy v1.4.0 상수 — 미사용, 데이터 호환용)
SEAL_MAP_FOOD_COST = 40            # [v2.5.0] 낡은 지도 제작 — 군량 40석
SEAL_MOVE_COOLDOWN = 6 * 3600      # 보유자 은닉 이동 쿨타임 6시간 (첫 은닉은 대기 없음)
SEAL_SHIELD_SECONDS = 600          # 빼앗긴 직후 10분 결계
SEAL_RETRY_COOLDOWN = 15 * 60      # 패배 후 15분 재시도 대기
SEAL_RETRY_FOOD_COST = 30          # '군량 추적' 즉시 재시도 — 군량 30석
SEAL_STEAL_RATE = 0.10             # 탈취: 보유자 골드의 10%
SEAL_STEAL_CAP = 10_000_000        # 최대 1,000만 G
SEAL_WEEK_TICKETS = 10             # 일요일 결산 보상 — 파괴방지권 10장
SEAL_WEEK_GOLD = 300_000_000       # + 3억 골드
SEAL_FATIGUE_STEP = 5              # 방어 성공 1회당 다음 침입자 승률 +5%p
SEAL_FATIGUE_CAP = 30              # 최대 +30%p
SEAL_CHANCE_MIN = 20.0             # 기본 승률(전투력 비율) 20% ~ 85%
SEAL_CHANCE_MAX = 85.0
SEAL_CHANCE_TOTAL_CAP = 95.0       # 피로도 보정 포함 최종 상한 95%

# [v1.4.0] 영지쟁탈 — 점령된 타 주군 영지 공성 (v1.4.1부터 같은 세력 포함)
DAILY_CONTEST_LIMIT = 5            # [v2.9.1] 하루 3회 → 5회 (적토마 +1/+2회는 contest_daily_limit이 자동 가산)
CONTEST_ENTRY_COST = 10_000_000    # 참전비 1,000만 G (시도 시 차감)
CONTEST_MIN_TROOPS = 10            # 최소 병력 10명 (소모 없음)
CONTEST_SHIELD_SECONDS = 3600      # 쟁탈로 주인이 바뀐 영지 1시간 재쟁탈 보호
CONTEST_BASE_MIN = 25.0            # 전투력 비율 기본 승률 25% ~ 85%
CONTEST_BASE_MAX = 85.0
CONTEST_FORTIFY_PER_LEVEL = 3.0    # 수비 영지 (Lv-1)×3%p 차감
CONTEST_FINAL_MIN = 20.0           # 최종 승률 20% ~ 80%
CONTEST_FINAL_MAX = 80.0
CONTEST_WIN_WEEK_SCORE = 20        # 승리 시 주간 3국 점수 +20
CONTEST_WIN_GOLD = 20_000_000      # [v2.9.1] 승리 상금 +2,000만 G (참전비 1,000만 차감 후 순익 +1,000만 · 수비자 골드 차감 없음)

# ── [v2.6.0] ⚔️ 모병 일일 한도 · 🐴 명마 10필 (1필 1버프 · 소환 군량 30석 · 하루 10회) ──
DAILY_DRAFT_LIMIT = 5              # [v2.7.0] 호환용 기본값(랭킹 1~4위 한도) — 실제 한도 계산은 반드시 draft_daily_limit(db, player)
DAILY_DRAFT_TOP_RANK = 4           # [v2.7.0] 천하 랭킹('랭킹' 전투력 순) 1~4위
DAILY_DRAFT_LIMIT_TOP = 5          # [v2.7.0] 랭킹 1~4위 — 하루 모병 5회
DAILY_DRAFT_LIMIT_CATCHUP = 10     # [v2.7.0] 랭킹 5위 이하 — 하루 모병 10회 (추격 보너스)
HORSE_SUMMON_FOOD_COST = 30        # 명마 소환 1회 — 군량 30석
HORSE_SUMMON_DAILY_LIMIT = 10      # 명마 소환 하루 10회 (KST 자정 초기화)
HORSE_MAX_BREAKTHROUGH = 5         # 중복 소환 = 자동 돌파 (+1~+5돌)
HORSE_DUP_REFUND_FOOD = 10         # +5돌 중복 소환 시 군량 10석 환급
HORSE_GRADE_ORDER = ("천하명마", "일품 명마", "준마", "전마")
HORSE_GRADE_RATES = {"천하명마": 3.0, "일품 명마": 15.0, "준마": 32.0, "전마": 50.0}
HORSE_GRADE_ICONS = {"천하명마": "🔥", "일품 명마": "🌟", "준마": "⚡", "전마": "🐎"}
HORSE_ORDER = ("적토마", "적로", "절영", "조황비전", "야조옥사자", "오추마", "백룡구", "서량 준마", "강동 적마", "북방 철갑마")
HORSES = {
    "적토마": {"key": "chitu", "grade": "천하명마", "lore": "여포가 타던 천하제일의 붉은 준마 — 그 기세가 영지쟁탈의 횟수를 늘린다.",
             "scale": "+3돌 이상 +2회 (최대 +2회)"},
    "적로": {"key": "dilu", "grade": "일품 명마", "lore": "익주의 명마 — 단계를 단숨에 뛰어넘어 유비를 구했다.",
            "scale": "+1돌당 +2%p · 상한 25%"},
    "절영": {"key": "jueying", "grade": "일품 명마", "lore": "조조의 애마 '그림자처럼 빠른 말' — 완 전투에서 주인을 태우고 탈출했다.",
            "scale": "+1돌당 +5%p · 상한 75%"},
    "조황비전": {"key": "zhua", "grade": "일품 명마", "lore": "허도 개선식에서 빛난 황금 갈기의 천마.",
              "scale": "+1돌당 +5%p · 상한 +50%"},
    "야조옥사자": {"key": "yezhao", "grade": "일품 명마", "lore": "장판파 혈로 — 어둠을 밝히는 옥빛 사자 같은 준마.",
               "scale": "+1돌당 -3%p · 상한 -30%"},
    "오추마": {"key": "wuzhui", "grade": "준마", "lore": "초패왕 항우의 기백 — 천하를 호령한 흑마.",
            "scale": "+1돌당 +1명 · 상한 +7명"},
    "백룡구": {"key": "bailong", "grade": "준마", "lore": "백마의종의 기습 — 용처럼 날렵한 은빛 준마.",
             "scale": "+1돌당 +1%p · 상한 +9%p"},
    "서량 준마": {"key": "xiliang", "grade": "준마", "lore": "서량의 보급로를 지키는 든든한 변경마.",
              "scale": "+3돌 이상 +2회 (최대 +2회)"},
    "강동 적마": {"key": "jiangdong", "grade": "전마", "lore": "강동 상인의 거래길을 누비는 밤붉은 준마.",
              "scale": "+1돌당 +2%p · 상한 +18%"},
    "북방 철갑마": {"key": "ironhorse", "grade": "전마", "lore": "북방 성벽을 지키는 철갑의 수호마.",
               "scale": "+1돌당 -1%p · 상한 -10%p"},
}
HORSE_ART_KEYS = {h["key"]: f"{h['key']}.jpg" for h in HORSES.values()}  # /img/horse/<key>.jpg 화이트리스트

# ──────────────────────────────────────────────────────────────────────────────
# [v1.8.0] 👑 명장 22인 · 4등급 · ⚔️ 사선 일기토 · 🔥 적벽 화계 · 일기토 3주 시즌 랭킹
# ──────────────────────────────────────────────────────────────────────────────
GENERAL_GRADES = ["천하무쌍", "일품 명장", "절세 맹장", "선봉 무장"]
GENERAL_GACHA_RATES = {"천하무쌍": 5, "일품 명장": 12, "절세 맹장": 28, "선봉 무장": 55}
# 등급별 기본 능력 — 전투력은 calc_power 1:1 기준(병사 1명 = 10 전투력)에 맞춘 체감 병력 보너스
#   [v1.9.0] 체감 2배 상향 — 천하무쌍 +500명분 / 일품 명장 +300명분 / 절세 맹장 +200명분 / 선봉 무장 +120명분
#   (가장 낮은 선봉 무장 Lv.1 +0돌도 2티어 +20강 검 기여 atk 580 / def 203 / hp 986 을 웃돈다)
GENERAL_GRADE_INFO = {
    "천하무쌍": {"color": "#fbbf24", "power": 5000, "hp": 3900, "atk": 1100, "def": 390, "icon": "👑"},
    "일품 명장": {"color": "#a855f7", "power": 3000, "hp": 3100, "atk": 860, "def": 310, "icon": "💜"},
    "절세 맹장": {"color": "#38bdf8", "power": 2000, "hp": 2600, "atk": 720, "def": 260, "icon": "💠"},
    "선봉 무장": {"color": "#94a3b8", "power": 1200, "hp": 2200, "atk": 620, "def": 220, "icon": "🗡"},
}
GENERAL_GRADE_ORDER = ["천하무쌍", "일품 명장", "절세 맹장", "선봉 무장"]
GENERAL_STAR_MAX = 5
GENERAL_STAR_BONUS = 0.12          # 중복 돌파(+1~+5돌) 1돌당 능력치·전투력 +12%
GENERAL_LEVEL_MAX = 20
GENERAL_LEVEL_BONUS = 0.05         # 장군 훈련 Lv.1→20 · 레벨당 +5%
GENERAL_RESONANCE_MULT = 1.15      # 전속 병기 공명 — 장군 전투력 +15%
GENERAL_RESONANCE_CRIT = 10.0      # 전속 병기 공명 — 일기토 치명타 +10%p
GENERAL_DUPLICATE_MAX_GOLD = 15_000_000   # +5돌 장군 중복 소환 보상
GENERAL_TRAIN_FOOD_COST = 20       # 장군 훈련 — 군량 20석 → +100 XP
GENERAL_TRAIN_GOLD_COST = 5_000_000  # 장군 훈련 골드 — 500만 G → +100 XP
GENERAL_TRAIN_XP = 100
GENERAL_TRAIN_GOLD_DISCOUNT_PCT = 20  # '장군 훈련 골드'는 같은 XP를 500만 G로 (기본 훈련 골드 효율)
GENERAL_MAX_LEVEL_GOLD = 12_000_000
GENERAL_RESERVE_STACK_RATE = 0.20  # [v2.7.0] 보유 장군 전체 중첩 — 대표 외 보유 장군 각 '등급 기본 × 레벨 × 돌파'의 20% 자동 합산
TIER2_ASCEND_TICKET = 1            # [v2.7.0] 2티어 +20강 달성 후 직접 '환생' 입력 시에만 장군 소환권 1장 + 1티어 +0강 초기화

# 명장 22인 — 등급·세력·칭호·전속 병기·전용 스킬(효과 수치는 duel/전투력에 실제 반영)
GENERALS = {
    # ── 천하무쌍 (1명) ──
    "여포": {
        "grade": "천하무쌍", "faction": "군웅", "title": "천하무쌍의 무신", "favored": "방천화극",
        "skill": "천하무쌍격", "skill_desc": "기본 공격 +28%, 강격 파쇄 +20%, 수련 골드 +25%",
        "fx": {"basic_atk_pct": 28, "heavy_break_pct": 20, "train_gold_pct": 25},
    },
    # ── 일품 명장 (7명) ──
    "조운": {
        "grade": "일품 명장", "faction": "촉", "title": "오호대장군 · 상산 조자룡", "favored": "철척사모",
        "skill": "단기구주", "skill_desc": "회피 +18%p, 속격 피해 +30%, 치명타 +8%p",
        "fx": {"dodge_pct": 18, "quick_pct": 30, "crit_pct": 8},
    },
    "관우": {
        "grade": "일품 명장", "faction": "촉", "title": "오호대장군", "favored": "청룡언월도",
        "skill": "청룡언월참", "skill_desc": "검 강화 전투력 +35%, 치명타 +12%p",
        "fx": {"sword_power_pct": 35, "crit_pct": 12},
    },
    "장비": {
        "grade": "일품 명장", "faction": "촉", "title": "오호대장군", "favored": "장팔사모",
        "skill": "장팔의 포효", "skill_desc": "HP 45% 이하 시 검 공격력 ×1.55",
        "fx": {"low_hp_atk_mult": 1.55, "low_hp_atk_threshold": 45},
    },
    "마초": {
        "grade": "일품 명장", "faction": "촉", "title": "오호대장군", "favored": "방천화극",
        "skill": "서량철기돌격", "skill_desc": "방어 22% 무시, 영지쟁탈 보정",
        "fx": {"ignore_def_pct": 22, "contest_bonus": 2.0},
    },
    "조조": {
        "grade": "일품 명장", "faction": "위", "title": "위의 패왕", "favored": "청룡언월도",
        "skill": "난세의 간웅", "skill_desc": "적 방어 20% 무시, 시작 검기 +1, 영지쟁탈 보너스",
        "fx": {"ignore_def_pct": 20, "start_qi": 1, "contest_bonus": 2.0, "war_bonus": 2.0},
    },
    "장료": {
        "grade": "일품 명장", "faction": "위", "title": "조조 측근", "favored": "청룡언월도",
        "skill": "합비야습", "skill_desc": "첫 합 강타 ×1.6, 적 스킬 억제",
        "fx": {"first_clash_mult": 1.6, "suppress_enemy": 1},
    },
    "주유": {
        "grade": "일품 명장", "faction": "오", "title": "적벽의 도독", "favored": "삼첨도",
        "skill": "적벽화검", "skill_desc": "적 방어 50% 무시 + 화상 추가 피해",
        "fx": {"ignore_def_pct": 50, "burn_pct": 8},
    },
    # ── 절세 맹장 (8명) ──
    "황충": {
        "grade": "절세 맹장", "faction": "촉", "title": "오호대장군", "favored": "삼첨도",
        "skill": "백발백중 노강격", "skill_desc": "치명타 피해 +40%",
        "fx": {"crit_dmg_pct": 40},
    },
    "손권": {
        "grade": "절세 맹장", "faction": "오", "title": "오의 주공", "favored": "삼첨도",
        "skill": "자염의 군령", "skill_desc": "받는 피해 -12%, 필살기 계수 +20%, 시작 검기 +1",
        "fx": {"dmg_taken_pct": 12, "ult_coeff_pct": 20, "start_qi": 1},
    },
    "하후돈": {
        "grade": "절세 맹장", "faction": "위", "title": "조조 측근", "favored": "철척사모",
        "skill": "발아담청참", "skill_desc": "받는 피해 -15%, 방비 반격 +30%",
        "fx": {"dmg_taken_pct": 15, "guard_counter_pct": 30},
    },
    "허저": {
        "grade": "절세 맹장", "faction": "위", "title": "조조 측근", "favored": "방천화극",
        "skill": "호치의 난타", "skill_desc": "강격 피해 +30%, 격돌 우세",
        "fx": {"heavy_pct": 30, "clash_bonus": 15},
    },
    "전위": {
        "grade": "절세 맹장", "faction": "위", "title": "조조 측근", "favored": "장팔사모",
        "skill": "고래의 쌍극", "skill_desc": "HP 50% 이하 피해 -25%, 반격 확률 35%",
        "fx": {"low_hp_dmg_taken_pct": 25, "low_hp_dmg_threshold": 50, "counter_chance": 35},
    },
    "순욱": {
        "grade": "절세 맹장", "faction": "위", "title": "조조 측근", "favored": "삼첨도",
        "skill": "왕좌지재", "skill_desc": "방어 +15%, 방비 시 검기 +1 추가",
        "fx": {"def_pct": 15, "guard_extra_qi": 1},
    },
    "감녕": {
        "grade": "절세 맹장", "faction": "오", "title": "금령의 해적", "favored": "청룡언월도",
        "skill": "금령야습", "skill_desc": "치명타 +16%p, 선공 기세",
        "fx": {"crit_pct": 16, "first_strike": 1},
    },
    "태사자": {
        "grade": "절세 맹장", "faction": "오", "title": "오의 쌍벽", "favored": "삼첨도",
        "skill": "쌍극연격", "skill_desc": "30% 확률 2연타",
        "fx": {"double_hit_chance": 30},
    },
    # ── 선봉 무장 (6명) ──
    "조인": {
        "grade": "선봉 무장", "faction": "위", "title": "조조 측근", "favored": "장팔사모",
        "skill": "철벽 수성", "skill_desc": "방어 +18%, 수비 보정",
        "fx": {"def_pct": 18, "defense_bonus": 2.0},
    },
    "서황": {
        "grade": "선봉 무장", "faction": "위", "title": "조조 측근", "favored": "장팔사모",
        "skill": "정연한 군율", "skill_desc": "안정적 검 공격 +10%",
        "fx": {"atk_pct": 10},
    },
    "장합": {
        "grade": "선봉 무장", "faction": "위", "title": "조조 측근", "favored": "철척사모",
        "skill": "유연한 진법", "skill_desc": "받는 피해 -8%, 치명타 피해 -30%",
        "fx": {"dmg_taken_pct": 8, "crit_dmg_taken_pct": 30},
    },
    "위연": {
        "grade": "선봉 무장", "faction": "촉", "title": "반골의 기습", "favored": "방천화극",
        "skill": "반골의 기습", "skill_desc": "속격 피해 +18%, 치명타 +8%p",
        "fx": {"quick_pct": 18, "crit_pct": 8},
    },
    "황개": {
        "grade": "선봉 무장", "faction": "오", "title": "오의 노장", "favored": "방천화극",
        "skill": "고육의 불꽃", "skill_desc": "HP 50% 이하 방어 +20%, 회피 +10%p",
        "fx": {"low_hp_def_pct": 20, "low_hp_def_threshold": 50, "dodge_pct": 10},
    },
    "주태": {
        "grade": "선봉 무장", "faction": "오", "title": "불굴의 호신", "favored": "청룡언월도",
        "skill": "불굴의 상흔", "skill_desc": "치명타 생존, HP 35% 이하 피해 -25%",
        "fx": {"crit_survive": 1, "low_hp_dmg_taken_pct": 25, "low_hp_dmg_threshold": 35},
    },
}
# ── ⚔️ 사선 일기토 ──
DAILY_DUEL_LIMIT = 10              # [v1.8.2] 하루 10회 — 유저 간 대결(PvP) 전용 (KST 자정 리셋 · 시즌 랭킹 점수·출전 반영)
DUEL_AI_DAILY_LIMIT = 20           # [v1.8.2] 연습 수련(초급/중급/상급/여포) 하루 20회 — PvP 10회와 별도 집계 · 시즌 랭킹 점수·출전 미반영
DUEL_AI_DAILY_TICKET_CAP = 3      # [v1.9.1] 연습 수련 여포 보스 파괴방지권 하루 최대 3장 (KST 자정 리셋 · 첫 승 1장 확정 + 이후 35% 추가)
DUEL_QI_MAX = 3
DUEL_BASE_CRIT = 10.0
DUEL_CRIT_MULT = 1.6
DUEL_ULT_MULT = 2.6
DUEL_TELEGRAPH_RATE = 72.0          # 적 예고 동작이 실제로 나올 확률 (%)
DUEL_MOVES = ("강격", "방비", "속격")
DUEL_MOVE_DAMAGE = {"강격": 1.45, "방비": 0.0, "속격": 0.95}
DUEL_CLASH_CHIP = 0.35              # 칼날 격돌 시 승자가 밀어내는 칩 대미지 계수
DUEL_GUARD_REDUCE = 0.40            # 방비 시 받는 피해 ×0.40 (-60%)
DUEL_GUARD_BREAK = 1.50             # 강격이 방비를 부술 때 ×1.50
DUEL_COUNTER_MULT = 0.80            # 방비 반격 / 속격 피격 계수
DUEL_AI_TIERS = {
    "초급": {
        "name": "황건 장보", "general": "", "hp": 900, "atk": 70, "def": 30, "sword": 5, "desc": "황건적의 하급 두목",
        "win_gold": 2_500_000, "win_xp": 50, "lose_gold": 800_000, "lose_xp": 20, "win_score": 10, "lose_score": 3,
    },
    "중급": {
        "name": "서량 화웅", "general": "", "hp": 1250, "atk": 95, "def": 45, "sword": 10, "desc": "서량의 맹장",
        "win_gold": 5_000_000, "win_xp": 90, "lose_gold": 1_200_000, "lose_xp": 30, "win_score": 20, "lose_score": 5,
    },
    "상급": {
        "name": "동패왕 손책", "general": "", "hp": 1650, "atk": 120, "def": 60, "sword": 15, "desc": "강동의 작은 패왕",
        "win_gold": 8_000_000, "win_xp": 140, "win_iron": 2, "lose_gold": 1_500_000, "lose_xp": 40, "win_score": 35, "lose_score": 8,
    },
    "여포": {
        "name": "여포", "general": "여포", "general_level": 10, "general_stars": 2,
        "hp": 2400, "atk": 150, "def": 75, "sword": 20, "desc": "천하무쌍의 보스",
        "win_gold": 12_000_000, "win_xp": 200, "win_iron": 3, "win_ticket": 1, "boss_ticket_rate": 35.0,
        "lose_gold": 2_500_000, "lose_xp": 60, "win_score": 60, "lose_score": 12,
    },
}
DUEL_AI_ORDER = ["초급", "중급", "상급", "여포"]
DUEL_PVP_WIN_GOLD = 3_500_000
DUEL_PVP_LOSE_GOLD = 1_000_000
DUEL_PVP_WIN_XP = 60
DUEL_PVP_LOSE_XP = 25
DUEL_PVP_WIN_WEEK_SCORE = 8          # 기존 주간 3국 점수(영지·국가 랭킹)
DUEL_PVP_WIN_SCORE = 50             # 별도 일기토 시즌 점수
DUEL_PVP_WIN_STREAK_BONUS = 10      # 연승 1당 +10 (최대 +30)
DUEL_PVP_WIN_STREAK_CAP = 30
DUEL_PVP_LOSE_SCORE = 10
DUEL_FRAME_CACHE_MAX = 120

# ── [v1.8.4] ⚡ 실시간 유저 대결 방 (pvp_rooms) — 방 코드 4자리 · 30초 턴제 수 선택 · 양쪽 제출 시 합 판정 ──
PVP_ROOM_CODE_LEN = 4
PVP_ROOM_CODE_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
PVP_ROOM_TURN_SECONDS = 30            # 한 합 선택 제한 시간
PVP_ROOM_WAIT_TTL = 15 * 60           # waiting 방 15분 지나면 자동 삭제
PVP_ROOM_IDLE_TTL = 10 * 60           # active 방 10분 유휴 → 만료
PVP_ROOM_FINISHED_TTL = 2 * 3600      # finished/cancelled 방 2시간 뒤 삭제
PVP_ROOM_MAX_ROUNDS = 30              # 30합 무승부 판정 상한
PVP_ROOM_TIMEOUT_FORFEIT = 3          # 3연속 시간 초과 → 자동 기권 (AFK 대결도 반드시 끝난다)
PVP_ROOM_MAX_OPEN_LIST = 20
PVP_ROOM_MOVES = ("강격", "방비", "속격", "필살기")
DUEL_MOVE_BEATS = {"강격": "방비", "방비": "속격", "속격": "강격"}  # 강격 > 방비 > 속격 > 강격

# ── 일기토 3주 시즌 랭킹 (영지·국가 주간 점수와 완전 별개) ──
DUEL_SEASON_ANCHOR_DATE = "2026-12-28"   # 기준 월요일 00:00 KST
DUEL_SEASON_DAYS = 21                     # 3주(21일) 시즌제
DUEL_RANKING_STATE_KEY = "duel_ranking_state"
# ── [v2.2.1] 2027-01-01 1회성 천하비무(전장) 기록 초기화 — 부팅 시 정확히 1회 · 멱등 · 다른 기록 전부 보존 ──
ARENA_RESET_VERSION = "2027-01-01-v1"
ARENA_RESET_DEFAULT_SEASON = "S1"  # 마커 기록 시점의 천하비무 시즌 키 (기본값·폴백 전용)
ARENA_RESET_PLAYER_FIELDS = (
    "duel_date", "duel_count", "duel_ai_daily_date", "duel_ai_daily_count",
    "duel_wins", "duel_losses", "duel_streak", "duel_session",
    "duel_boss_ticket_date", "duel_boss_tickets_today",
    "duel_season_score", "duel_season_plays", "duel_reward_notices",
)
# 이 스키마 흔적이 전혀 없는 아주 오래된(천하비무 이전) DB는 초기화할 전장 기록 자체가 없으므로 건드리지 않는다.
ARENA_RESET_FOOTPRINT_KEYS = ARENA_RESET_PLAYER_FIELDS + ("duel_season_key",)
# [v2.10.0] 🚫 천하비무 보상 3종 전부 OFF — 대결·Elo·관직·배지·연습 전투 자체는 그대로 유지
DUEL_REWARDS_ENABLED = False
DUEL_NO_REWARD_TEXT = "보상 없음 (업데이트 준비 중)"
DUEL_RANK_REWARD_TABLE = (
    {"rank": 1, "title": "천하제일 무장", "tickets": 0, "gold": 0, "food": 0},
    {"rank": 2, "title": "천하아성", "tickets": 0, "gold": 0, "food": 0},
    {"rank": 3, "title": "만인지적", "tickets": 0, "gold": 0, "food": 0},
    {"rank": 4, "title": "용맹 맹장", "tickets": 0, "gold": 0, "food": 0},   # 4~5위
    {"rank": 6, "title": "참가상", "tickets": 0, "gold": 0, "food": 0},      # 6위 이하(출전 3회 이상)
)
# ── [v2.3.0] 🏆 장수 관직·Elo 순위제 대개편 ─────────────────────────────────────────
#   · 유저 간 대결(PvP · 스냅샷 도전 + 실시간 pvp_rooms)만 반영. 연습 수련은 절대 건드리지 않는다.
#   · duel_rating(시작 1000, 하한 600) · 7단계 관직 · 시즌 1회 승급 보상 · 장수별 최강자전
DUEL_RATING_START = 1000
DUEL_RATING_FLOOR = 600
DUEL_RATING_K = 36                 # Elo K
DUEL_WIN_DELTA_MIN = 6             # 승리 기본 델타 하한
DUEL_WIN_DELTA_MAX = 34            # 승리 기본 델타 상한
DUEL_LOSS_DELTA_MIN = -24          # 패배 기본 델타 하한(가장 아픈 패배)
DUEL_LOSS_DELTA_MAX = -4           # 패배 기본 델타 상한(가장 가벼운 패배)
DUEL_FORFEIT_PENALTY_CAP = -8      # 포기 패배 최소 -8점 (min(delta, -8) · 하한 600 유지)
DUEL_STREAK_SPARK_STEP = 3         # 승리 연승 스파크: streak_before×3
DUEL_STREAK_SPARK_CAP = 9          # 최대 +9 (4연승부터)
DUEL_UNDERDOG_STEP = 3             # 하극상(등급 격차 1단계당 +3)
DUEL_UNDERDOG_CAP = 12             # 최대 +12 (무명 도객 > 천하무쌍)
DUEL_UPSET_GAP = 100               # 레이팅 100+ 아래가 이기면 하극상
DUEL_GENERAL_RATING_START = 1000   # 장수별 최강자전 장수 Elo 시작값
DUEL_GENERAL_RATING_FLOOR = 600
DUEL_GENERAL_K = 32                # 장수별 Elo K
DUEL_PARTICIPATION_MIN_PLAYS = 3   # 6위 이하 참가상 최소 출전 수 (AFK 1패 파밍 차단)
DUEL_GRADE_RANKS = {"무명": 0, "선봉 무장": 1, "절세 맹장": 2, "일품 명장": 3, "천하무쌍": 4}
DUEL_NO_GENERAL_KEY = "무명 도객"
# 7단계 관직 사다리 — 높은 등급부터 검사한다. min_rating 이상이면 해당 관직.
DUEL_RANK_TIERS = (
    {"key": "cheonha", "title": "천하무쌍", "icon": "👑", "color": "#fbbf24", "min_rating": 1800,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "daejanggun", "title": "대장군", "icon": "🔥", "color": "#f97316", "min_rating": 1600,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "sabang", "title": "사방장군", "icon": "🟣", "color": "#a855f7", "min_rating": 1450,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "jinbuk", "title": "진북장군", "icon": "💠", "color": "#38bdf8", "min_rating": 1300,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "jungnang", "title": "중랑장", "icon": "⚔️", "color": "#22c55e", "min_rating": 1150,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "gyowi", "title": "교위", "icon": "🛡", "color": "#94a3b8", "min_rating": 1000,
     "tickets": 0, "gold": 0, "food": 0},
    {"key": "hyangyong", "title": "향용", "icon": "🪵", "color": "#64748b", "min_rating": 0,
     "tickets": 0, "gold": 0, "food": 0},
)
DUEL_RANK_TIER_MAP = {t["key"]: t for t in DUEL_RANK_TIERS}

# ── [v2.4.0] 천하제패 에디션 — 실시간 천하 속보(feed) · 현상금(연승 저지) · 숙적/설욕 · 초상화 얼굴 포커스 ──
ARENA_FEED_MAX = 25              # [v2.4.0] 천하 속보(feed) 최대 보관 — duel_ranking_state["feed"] (새 최상위 키 없음)
DUEL_RECENT_MAX = 5              # [v2.4.0] 최근 5전 전적 (duel_recent) — 기록 명령 표시용
DUEL_H2H_MAX_RIVALS = 20         # [v2.4.0] 상대전적 H2H 최대 보관 인원(내부 기록용)

# ── 🔥 적벽 화계 — 2턴 삼국지 전술 (파괴방지권 획득) ──
FIRE_FREE_DAILY_LIMIT = 3
FIRE_EXTRA_DAILY_LIMIT = 2
FIRE_EXTRA_FOOD_COST = 40
FIRE_WIN_GOLD = 3_000_000
FIRE_CONSOLATION_GOLD = 1_000_000
FIRE_WIN_TICKETS = 1
FIRE_WINDS = ("동남풍", "서북풍", "무풍")
FIRE_TERRAINS = ("장강 수상", "협곡", "갈대 평야")
FIRE_FORMATIONS = ("연환선", "밀집진", "산개진")
FIRE_T1_MOVES = ("연환계", "위장퇴각", "기우제")
FIRE_T2_MOVES = ("화공", "수공", "매복")

# 검 강화 확률표 — 성공 / 유지 / 파괴 (합계 100.0)
#   * +0→+1 ~ +18→+19: 성공 100%에서 10%까지 5%p씩 매끄럽게 감소
#   * +10→+11 부터 파괴를 서서히 도입 (2% → 20%)
#   * +18→+19: 10% / 72% / 18%  ·  +19→+20: 5% / 75% / 20%  ← 은우님 직접 확정
#   * 실패 시 "단계 하락" 없음 — 결과는 성공 / 유지 / 파괴 3가지뿐
ENHANCE_TABLE = {
    0: (100.0, 0.0, 0.0),
    1: (95.0, 5.0, 0.0),
    2: (90.0, 10.0, 0.0),
    3: (85.0, 15.0, 0.0),
    4: (80.0, 20.0, 0.0),
    5: (75.0, 25.0, 0.0),
    6: (70.0, 30.0, 0.0),
    7: (65.0, 35.0, 0.0),
    8: (60.0, 40.0, 0.0),
    9: (55.0, 45.0, 0.0),
    10: (50.0, 48.0, 2.0),
    11: (45.0, 51.0, 4.0),
    12: (40.0, 54.0, 6.0),
    13: (35.0, 57.0, 8.0),
    14: (30.0, 60.0, 10.0),
    15: (25.0, 63.0, 12.0),
    16: (20.0, 66.0, 14.0),
    17: (15.0, 69.0, 16.0),
    18: (10.0, 72.0, 18.0),
    19: (5.0, 75.0, 20.0),
}
MAX_ENHANCE_LEVEL = 20

# 검 강화 비용 — 은우님 확정(v1.3.2 A안): 35만 시작 → +15 240만 → +20 정확히 400만, 최대 400만 골드 상한
# 기하 곡선 비율을 상한/시작값에서 역산해 +19→+20강이 정확히 400만에 닿도록 함 (이전 1.22는 13강부터 상한에 붙어 일찍 평탄화)
ENHANCE_COST_BASE = 350_000
ENHANCE_COST_CAP = 4_000_000
ENHANCE_COST_RATE = (ENHANCE_COST_CAP / ENHANCE_COST_BASE) ** (1 / (MAX_ENHANCE_LEVEL - 1))  # ≈ 1.1368 (+19→+20 정확히 400만)

# 검 판매가 (1티어) — [v2.10.1] 🔥 전체 2배: 19강까지 완만히 증가 → 20강 4억 골드 (은우님 확정: 전체 판매가 2배)
SELL_PRICES = {
    0: 0,
    1: 600_000,
    2: 1_200_000,
    3: 2_000_000,
    4: 3_000_000,
    5: 4_400_000,
    6: 6_000_000,
    7: 8_000_000,
    8: 10_400_000,
    9: 13_200_000,
    10: 16_400_000,
    11: 20_000_000,
    12: 24_000_000,
    13: 29_000_000,
    14: 35_000_000,
    15: 42_000_000,
    16: 50_000_000,
    17: 60_000_000,
    18: 72_000_000,
    19: 90_000_000,
    20: 400_000_000,  # 4억 골드 (v2.10.1 전체 2배 · 2티어 ×2.5 = 10억)
}

# 무기 5종 (턴 109·152·153 — 사용자 이미지 기준 최종 5종)
WEAPONS_T1 = ["청룡언월도", "장팔사모", "방천화극", "철척사모", "삼첨도"]
WEAPON_COLORS = {
    "청룡언월도": "#22d3ee",
    "장팔사모": "#a855f7",
    "방천화극": "#ef4444",
    "철척사모": "#f97316",
    "삼첨도": "#eab308",
}
WEAPON_ROMAN = {
    "청룡언월도": "CHEONGNYONG EONWOLDO",
    "장팔사모": "JANGPAL SAMO",
    "방천화극": "BANGCHEON HWAGEUK",
    "철척사모": "CHEOLCHEOK SAMO",
    "삼첨도": "SAMCHEOMDO",
}
# 2티어 신병기 (DEFAULT — 원문에 확정 명칭이 없어 자연스럽게 설계한 기본값, 조정 가능)
TIER2_WEAPON_MAP = {
    "청룡언월도": "청룡신월도",
    "장팔사모": "흑룡장팔사모",
    "방천화극": "염제방천화극",
    "철척사모": "뇌정철척사모",
    "삼첨도": "태양삼첨도",
}
TIER2_ROMAN = {
    "청룡신월도": "CHEONGNYONG SINWOLDO",
    "흑룡장팔사모": "HEUKRYONG JANGPALSAMO",
    "염제방천화극": "YEOMJE BANGCHEON",
    "뇌정철척사모": "NOEJEONG CHEOLCHEOK",
    "태양삼첨도": "TAEYANG SAMCHEOMDO",
}
TIER2_SELL_MULT = 2.5  # DEFAULT — [v2.10.1] 20강 4억 × 2.5 = 10억 골드 (턴 39·41 제안치 기준)
# [v1.8.0] 무기 계열별 전용 무기 스킬 — 1티어 원형 기준 키, 2티어 신병기(TIER2_WEAPON_MAP)는 강화 효과를 물려받는다
#   은우님 지시: "장군만 스킬있다" → 장군이 없어도(무명 도객) 검마다 고유 스킬이 천하비무에서 발동한다.
WEAPON_SKILLS = {
    "청룡언월도": {
        "skill": "청룡 파천참", "color": "#22d3ee",
        "desc": "강격이 적 방어 15% 무시 (2티어: 치명타 피해 +20%p)",
        "t2_desc": "강격이 적 방어 15% 무시 · 치명타 피해 +20%p",
        "ignore_def_pct": 15, "t2_crit_dmg_pct": 20,
    },
    "장팔사모": {
        "skill": "흑사 연환돌", "color": "#a855f7",
        "desc": "속격 명중 시 25% 확률로 꿰뚫는 추가 타격 (+30% 피해)",
        "t2_desc": "속격 명중 시 35% 확률로 꿰뚫는 추가 타격 (+30% 피해)",
        "proc_pct": 25, "t2_proc_pct": 35, "extra_pct": 30,
    },
    "방천화극": {
        "skill": "화극 파쇄격", "color": "#ef4444",
        "desc": "칼날 격돌 위력 +15% · 방비 파쇄 시 화염 추가 피해 +45",
        "t2_desc": "칼날 격돌 위력 +15% · 방비 파쇄 시 화염 추가 피해 +85",
        "clash_pct": 15, "flame_bonus": 45, "t2_flame_bonus": 85,
    },
    "철척사모": {
        "skill": "뇌정 반격파", "color": "#f97316",
        "desc": "방비 반격 피해 +35% · 30% 확률로 검기 +1",
        "t2_desc": "방비 반격 피해 +35% · 45% 확률로 검기 +1",
        "counter_pct": 35, "qi_proc_pct": 30, "t2_qi_proc_pct": 45,
    },
    "삼첨도": {
        "skill": "태양 삼연광", "color": "#eab308",
        "desc": "20% 확률로 이번 합 적 회피 봉쇄 · 필살기 피해 +15%",
        "t2_desc": "30% 확률로 이번 합 적 회피 봉쇄 · 필살기 피해 +25%",
        "seal_proc_pct": 20, "t2_seal_proc_pct": 30, "ult_pct": 15, "t2_ult_pct": 25,
    },
}
TIER2_TO_T1_WEAPON = {v: k for k, v in TIER2_WEAPON_MAP.items()}
# [v1.8.0] "검 강화에 따라 힘 다르게" — 천하비무 검 기여도(강화 단계·티어별) 및 무기 스킬 위력 단계
DUEL_SWORD_ATK_PER_LV = 12
DUEL_SWORD_ATK_PER_LV_T2 = 18
DUEL_SWORD_DEF_PER_LV = 4
DUEL_SWORD_DEF_PER_LV_T2 = 6
DUEL_SWORD_HP_PER_LV = 18
DUEL_SWORD_HP_PER_LV_T2 = 28
DUEL_SWORD_CRIT_PER_LV = 0.5
DUEL_SWORD_CRIT_PER_LV_T2 = 0.7
DUEL_SWORD_T2_BLADE_MULT = 1.45
# (최소 강화단계, 배지명, 배수) — +0~+4 일반 / +5~+9 연마 / +10~+14 명검 / +15~+19 신검 / +20 극의
WEAPON_SKILL_MILESTONES = (
    (0, "일반", 1.0),
    (5, "연마", 1.25),
    (10, "명검", 1.60),
    (15, "신검", 2.05),
    (20, "극의", 2.60),
)
WEAPON_SKILL_T2_EXTRA_MULT = 0.25
WEAPON_SKILL_POTENCY_CAP = 75.0   # 발동 확률·방어 무시 %p 상한


def weapon_skill_scale(level: int, tier: int = 1):
    """(배수, 배지명) — 강화 단계별 무기 스킬 위력 배수. 2티어는 +0.25 추가.
    +0~+4 일반 ×1.0 · +5~+9 연마 ×1.25 · +10~+14 명검 ×1.60 · +15~+19 신검 ×2.05 · +20 극의 ×2.60."""
    lv = max(0, min(MAX_ENHANCE_LEVEL, _safe_int(level, 0)))
    name, mult = WEAPON_SKILL_MILESTONES[0][1], WEAPON_SKILL_MILESTONES[0][2]
    for min_lv, nm, m in WEAPON_SKILL_MILESTONES:
        if lv >= min_lv:
            name, mult = nm, m
    if _safe_int(tier, 1) >= 2:
        mult = mult + WEAPON_SKILL_T2_EXTRA_MULT
    return round(mult, 2), name
PROMOTE_COST = 0  # DEFAULT — 진급 수수료 0원 (턴 39의 2,000만 제안은 사용자 미확정)
START_GOLD = 5_000_000  # 시작 자금 (턴 157: 보급 1회 수준)


# 무기 설명 100개 — 5종 × 1~20강, 중복 없음, "장군님, 이 검은 … 입니다." 형식 (턴 109)
WEAPON_LORE = {
    "청룡언월도": {
        1: "장군님, 이 검은 붉은 녹이 듬성듬성 피어오른 거친 외날의 +1강 청룡언월도입니다.",
        2: "장군님, 이 검은 녹 자국이 자루 끝까지 번져 첫 손질이 절실한 +2강 청룡언월도입니다.",
        3: "장군님, 이 검은 세월의 녹이 두텁게 앉았으나 칼등의 윤곽이 살아나기 시작한 +3강 청룡언월도입니다.",
        4: "장군님, 이 검은 녹이 벗겨지며 날카로운 칼끝의 기세가 슬며시 드러나는 +4강 청룡언월도입니다.",
        5: "장군님, 이 검은 짙은 회색 강철 본연의 단단한 빛을 띠기 시작한 +5강 청룡언월도입니다.",
        6: "장군님, 이 검은 투박한 무쇠 결이 살아나며 베는 맛이 실려 가는 +6강 청룡언월도입니다.",
        7: "장군님, 이 검은 검푸른 무쇠 빛깔이 감돌며 날 선 면모가 또렷해진 +7강 청룡언월도입니다.",
        8: "장군님, 이 검은 거친 잡티가 가라앉고 묵직한 중량이 손에 감기는 +8강 청룡언월도입니다.",
        9: "장군님, 이 검은 어둡고 차분한 강철 광택이 흐르며 기세가 한층 가다듬어진 +9강 청룡언월도입니다.",
        10: "장군님, 이 검은 날 끝에 푸른 기운이 처음으로 맴돌기 시작한 +10강 청룡언월도입니다.",
        11: "장군님, 이 검은 칼등에 푸른 실가닥 같은 기맥이 어리기 시작한 +11강 청룡언월도입니다.",
        12: "장군님, 이 검은 푸른 기운이 날을 따라 흐르며 서늘한 바람을 일으키는 +12강 청룡언월도입니다.",
        13: "장군님, 이 검은 자루에 청룡의 비늘이 옅게 새겨지기 시작한 +13강 청룡언월도입니다.",
        14: "장군님, 이 검은 용의 눈처럼 푸른 광채가 칼머리에 맺히는 +14강 청룡언월도입니다.",
        15: "장군님, 이 검은 용문(龍紋)이 칼날 전체를 감싸며 위엄이 서려 있는 +15강 청룡언월도입니다.",
        16: "장군님, 이 검은 푸른 아지랑이가 칼을 감싸 쥐는 손까지 시리게 하는 +16강 청룡언월도입니다.",
        17: "장군님, 이 검은 푸른 번개가 칼날을 타고 튀어 오르는 +17강 청룡언월도입니다.",
        18: "장군님, 이 검은 하늘을 가르는 청룡의 포효가 칼에서 울려 퍼지는 +18강 청룡언월도입니다.",
        19: "장군님, 이 검은 뇌운을 몰고 오는 푸른 용의 기세가 날카롭게 타오르는 +19강 청룡언월도입니다.",
        20: "장군님, 이 검은 푸른 번개와 함께 청룡 용신이 강림한 천하제일의 +20강 청룡언월도입니다.",
    },
    "장팔사모": {
        1: "장군님, 이 검은 붉은 녹이 얼룩진 거친 창끝을 지닌 +1강 장팔사모입니다.",
        2: "장군님, 이 검은 창날 양쪽에 녹이 두껍게 끼어 손질이 필요한 +2강 장팔사모입니다.",
        3: "장군님, 이 검은 녹이 군데군데 떨어지며 창끝의 뾰족함이 드러나는 +3강 장팔사모입니다.",
        4: "장군님, 이 검은 붉은 녹이 가시고 어두운 철빛이 처음 모습을 보이는 +4강 장팔사모입니다.",
        5: "장군님, 이 검은 묵직한 흑철 창대의 결이 살아나기 시작한 +5강 장팔사모입니다.",
        6: "장군님, 이 검은 어두운 무쇠 특유의 단단한 광택이 도는 +6강 장팔사모입니다.",
        7: "장군님, 이 검은 창끝에 미묘한 자줏빛 기운이 어리기 시작한 +7강 장팔사모입니다.",
        8: "장군님, 이 검은 뱀처럼 굽이치는 창날 라인이 선명해진 +8강 장팔사모입니다.",
        9: "장군님, 이 검은 어두운 철 창신의 기세가 훈련된 손에서 완연해진 +9강 장팔사모입니다.",
        10: "장군님, 이 검은 보랏빛 기운이 창끝을 감돌기 시작한 +10강 장팔사모입니다.",
        11: "장군님, 이 검은 자줏빛 실기가 창날을 따라 흐느적거리는 +11강 장팔사모입니다.",
        12: "장군님, 이 검은 보라빛 안개가 창을 휘두를 때마다 잔상을 남기는 +12강 장팔사모입니다.",
        13: "장군님, 이 검은 창대에 뱀 비늘 무늬가 옅게 감기기 시작한 +13강 장팔사모입니다.",
        14: "장군님, 이 검은 뱀의 혀처럼 갈라진 자줏빛 창끝이 번뜩이는 +14강 장팔사모입니다.",
        15: "장군님, 이 검은 용이 창을 휘감은 듯한 보랏빛 기운이 짙게 서린 +15강 장팔사모입니다.",
        16: "장군님, 이 검은 보라빛 번개가 창날에 잔가지를 치며 튀는 +16강 장팔사모입니다.",
        17: "장군님, 이 검은 천둥이 창대를 타고 낮게 울리는 +17강 장팔사모입니다.",
        18: "장군님, 이 검은 자줏빛 뇌전이 창끝에 둥글게 모여드는 +18강 장팔사모입니다.",
        19: "장군님, 이 검은 보라색 폭풍을 부르는 사룡의 위세가 하늘을 찌르는 +19강 장팔사모입니다.",
        20: "장군님, 이 검은 보랏빛 번개와 함께 사룡 용신이 현현한 최강의 +20강 장팔사모입니다.",
    },
    "방천화극": {
        1: "장군님, 이 검은 녹슨 도끼날에 창끝이 달린 +1강 방천화극입니다.",
        2: "장군님, 이 검은 녹이 도끼날 가장자리를 덮어 베임이 무딘 +2강 방천화극입니다.",
        3: "장군님, 이 검은 녹이 벗겨지며 도끼날의 무게감이 드러나는 +3강 방천화극입니다.",
        4: "장군님, 이 검은 묵직한 강철 도끼날의 본색이 살아나는 +4강 방천화극입니다.",
        5: "장군님, 이 검은 무쇠 창대와 도끼날이 단단하게 맞물린 +5강 방천화극입니다.",
        6: "장군님, 이 검은 철의 결이 고르게 다스려지며 묵직함이 손맛으로 전해지는 +6강 방천화극입니다.",
        7: "장군님, 이 검은 붉은 기운이 도끼날 위로 피어오르기 시작한 +7강 방천화극입니다.",
        8: "장군님, 이 검은 날붙이 끝마다 붉은 열기가 아른거리는 +8강 방천화극입니다.",
        9: "장군님, 이 검은 묵직한 강철 일체형 창극의 위용이 완성된 +9강 방천화극입니다.",
        10: "장군님, 이 검은 붉은 기운이 화살처럼 창끝에 모여드는 +10강 방천화극입니다.",
        11: "장군님, 이 검은 도끼날을 감싼 붉은 아지랑이가 불꽃의 싹을 틔우는 +11강 방천화극입니다.",
        12: "장군님, 이 검은 휘두를 때마다 붉은 불티가 사방으로 흩어지는 +12강 방천화극입니다.",
        13: "장군님, 이 검은 도끼날 안쪽에 불꽃 무늬가 선명하게 새겨진 +13강 방천화극입니다.",
        14: "장군님, 이 검은 화염 소용돌이가 창날을 중심으로 뱅뱅 도는 +14강 방천화극입니다.",
        15: "장군님, 이 검은 붉은 화염이 도끼날 전체를 휘감아 열기를 뿜는 +15강 방천화극입니다.",
        16: "장군님, 이 검은 금빛 갑편이 창대에 둘러지며 불꽃 기세가 높아진 +16강 방천화극입니다.",
        17: "장군님, 이 검은 도끼날에서 뿜어 나온 불길이 하늘로 솟구치는 +17강 방천화극입니다.",
        18: "장군님, 이 검은 금갑을 두른 불꽃 기운이 창극을 감싼 +18강 방천화극입니다.",
        19: "장군님, 이 검은 불꽃 용신의 기세가 도끼날에 응어리진 +19강 방천화극입니다.",
        20: "장군님, 이 검은 금갑과 불꽃을 두른 용신이 깃든 최상위 +20강 방천화극입니다.",
    },
    "철척사모": {
        1: "장군님, 이 검은 녹슨 가시창의 끝이 들쭉날쭉한 +1강 철척사모입니다.",
        2: "장군님, 이 검은 녹이 가시 사이사이에 끼어 거칠게 삐져나온 +2강 철척사모입니다.",
        3: "장군님, 이 검은 녹이 부분부분 떨어지며 가시의 뾰족함이 드러나는 +3강 철척사모입니다.",
        4: "장군님, 이 검은 거친 녹이 걷히고 어두운 철의 가시가 모습을 드러낸 +4강 철척사모입니다.",
        5: "장군님, 이 검은 흑철 창신의 무게가 손목에 묵직하게 전해지는 +5강 철척사모입니다.",
        6: "장군님, 이 검은 흑철 가시마다 푸른 금속광이 스치는 +6강 철척사모입니다.",
        7: "장군님, 이 검은 주황빛 기운이 창끝 가시에 옅게 어리기 시작한 +7강 철척사모입니다.",
        8: "장군님, 이 검은 가시 사이로 따뜻한 불기운이 희미하게 감도는 +8강 철척사모입니다.",
        9: "장군님, 이 검은 흑철 창신의 위용이 완전히 자리 잡은 +9강 철척사모입니다.",
        10: "장군님, 이 검은 주황빛 불꽃이 창끝 가시에 첫 불씨를 밝힌 +10강 철척사모입니다.",
        11: "장군님, 이 검은 창대를 따라 주황빛 불꽃 실이 타오르는 +11강 철척사모입니다.",
        12: "장군님, 이 검은 가시에서 뿜는 불티가 어둠 속에 별처럼 흩어지는 +12강 철척사모입니다.",
        13: "장군님, 이 검은 창대에 불꽃 비늘이 옅게 감기기 시작한 +13강 철척사모입니다.",
        14: "장군님, 이 검은 주황빛 불꽃 용이 창을 휘감아 도는 +14강 철척사모입니다.",
        15: "장군님, 이 검은 불꽃 용의 비늘이 창대 전체를 뒤덮은 +15강 철척사모입니다.",
        16: "장군님, 이 검은 작열하는 열기가 가시마다 검붉게 달아오르는 +16강 철척사모입니다.",
        17: "장군님, 이 검은 불꽃 용이 창끝에서 허공으로 몸을 솟구는 +17강 철척사모입니다.",
        18: "장군님, 이 검은 작열하는 화염이 창신을 휘감아 폭풍을 만드는 +18강 철척사모입니다.",
        19: "장군님, 이 검은 화룡의 불길이 창끝에 응집되어 타오르는 +19강 철척사모입니다.",
        20: "장군님, 이 검은 작열하는 화룡이 현현한 불멸의 +20강 철척사모입니다.",
    },
    "삼첨도": {
        1: "장군님, 이 검은 녹슨 세 갈래 창끝의 +1강 삼첨도입니다.",
        2: "장군님, 이 검은 녹이 세 갈래 창날에 고루 끼어 빛이 무딘 +2강 삼첨도입니다.",
        3: "장군님, 이 검은 녹이 벗겨지며 세 갈래의 날렵한 선이 드러나는 +3강 삼첨도입니다.",
        4: "장군님, 이 검은 짙은 철빛 창날이 세 갈래로 번뜩이기 시작한 +4강 삼첨도입니다.",
        5: "장군님, 이 검은 창대와 세 갈래 날이 단단하게 물려진 +5강 삼첨도입니다.",
        6: "장군님, 이 검은 짙은 철창의 서늘한 기운이 손끝까지 전해지는 +6강 삼첨도입니다.",
        7: "장군님, 이 검은 세 갈래 창끝에 황금빛 기운이 옅게 감돌기 시작한 +7강 삼첨도입니다.",
        8: "장군님, 이 검은 창살 사이로 금빛 메아리가 희미하게 일렁이는 +8강 삼첨도입니다.",
        9: "장군님, 이 검은 짙은 철창의 균형이 완벽하게 잡힌 +9강 삼첨도입니다.",
        10: "장군님, 이 검은 황금빛 기운이 세 갈래 창끝을 감싸기 시작한 +10강 삼첨도입니다.",
        11: "장군님, 이 검은 창대를 따라 금빛 실가닥이 흐르는 +11강 삼첨도입니다.",
        12: "장군님, 이 검은 찌를 때마다 황금빛 잔상이 세 갈래로 번지는 +12강 삼첨도입니다.",
        13: "장군님, 이 검은 창대에 금룡의 비늘이 옅게 감기기 시작한 +13강 삼첨도입니다.",
        14: "장군님, 이 검은 황금빛 금룡이 창을 휘감아 빛을 뿜는 +14강 삼첨도입니다.",
        15: "장군님, 이 검은 금룡의 비늘이 창 전체를 찬란하게 덮은 +15강 삼첨도입니다.",
        16: "장군님, 이 검은 황금빛 광채가 세 갈래 창끝에서 폭발하듯 퍼지는 +16강 삼첨도입니다.",
        17: "장군님, 이 검은 금빛 용의 울음소리가 창끝에서 은은하게 퍼져 나가는 +17강 삼첨도입니다.",
        18: "장군님, 이 검은 찬란한 황금빛 기운이 하늘을 물들일 듯 솟구치는 +18강 삼첨도입니다.",
        19: "장군님, 이 검은 금룡의 위엄이 세 갈래 창끝에 응집된 +19강 삼첨도입니다.",
        20: "장군님, 이 검은 찬란한 황금빛 용신이 강림한 최고의 +20강 삼첨도입니다.",
    },
}

# 2티어 신병기 설명 (DEFAULT — 100개 목록에는 포함되지 않는 2티어 전용 보너스 문구)
TIER2_LORE = {
    1: "장군님, 이 신병기 {w}은(는) 갓 제련되어 푸른 기운이 서린 +1강 신병기입니다.",
    2: "장군님, 이 신병기 {w}은(는) 창대의 이음새가 단단히 조여진 +2강 신병기입니다.",
    3: "장군님, 이 신병기 {w}은(는) 날 끝의 서리가 또렷이 벼려진 +3강 신병기입니다.",
    4: "장군님, 이 신병기 {w}은(는) 신철의 검푸른 광택이 도는 +4강 신병기입니다.",
    5: "장군님, 이 신병기 {w}은(는) 은은한 신기가 깃들기 시작한 +5강 신병기입니다.",
    6: "장군님, 이 신병기 {w}은(는) 날을 따라 푸른 전류가 흐르는 +6강 신병기입니다.",
    7: "장군님, 이 신병기 {w}은(는) 휘두를 때마다 잔상이 길게 남는 +7강 신병기입니다.",
    8: "장군님, 이 신병기 {w}은(는) 천둥의 낌새가 감도는 +8강 신병기입니다.",
    9: "장군님, 이 신병기 {w}은(는) 신철의 기세가 한껏 벌어진 +9강 신병기입니다.",
    10: "장군님, 이 신병기 {w}은(는) 날 위로 푸른 번개가 잔가지를 치는 +10강 신병기입니다.",
    11: "장군님, 이 신병기 {w}은(는) 창대를 감싼 신기가 열기를 뿜는 +11강 신병기입니다.",
    12: "장군님, 이 신병기 {w}은(는) 하늘의 기운이 깃들어 번뜩이는 +12강 신병기입니다.",
    13: "장군님, 이 신병기 {w}은(는) 용의 비늘이 창대에 새겨진 +13강 신병기입니다.",
    14: "장군님, 이 신병기 {w}은(는) 번개가 창끝에 둥글게 모여드는 +14강 신병기입니다.",
    15: "장군님, 이 신병기 {w}은(는) 하늘을 울리는 우레가 깃든 +15강 신병기입니다.",
    16: "장군님, 이 신병기 {w}은(는) 폭풍을 부르는 신기가 창을 감싼 +16강 신병기입니다.",
    17: "장군님, 이 신병기 {w}은(는) 뇌운이 창대를 타고 솟구치는 +17강 신병기입니다.",
    18: "장군님, 이 신병기 {w}은(는) 용의 포효가 천지를 흔드는 +18강 신병기입니다.",
    19: "장군님, 이 신병기 {w}은(는) 용신의 위엄이 창끝에 응집된 +19강 신병기입니다.",
    20: "장군님, 이 신병기 {w}은(는) 하늘의 용신이 깃들어 전장을 호령하는 +20강 신병기입니다.",
}
LORE_ZERO = "장군님, 이 검은 아직 손을 대지 않은 초심의 한 자루입니다."

# 유저 랜덤 이름 재료 — 성 × 이름 × 호 조합 (수만 가지, 게임 내 중복 없음)
SURNAMES = list(dict.fromkeys([
    "조", "유", "관", "장", "여", "마", "황", "제갈", "사마", "손",
    "주", "육", "하후", "하", "왕", "이", "곽", "전", "허", "정",
    "위", "방", "태", "감", "능", "악", "우", "서", "진", "맹",
    "문", "공", "양", "학", "당", "화", "노",
]))
GIVEN_NAMES = list(dict.fromkeys([
    "운", "비", "우", "익", "덕", "수", "유", "양", "초", "충",
    "포", "료", "합", "황", "개", "윤", "격", "위", "연", "혁",
    "회", "패", "국", "융", "태", "사", "자", "의", "환", "웅",
    "숙", "항", "책", "건", "녕", "평", "원", "직", "도", "봉",
    "대", "진", "담", "숭", "응", "염", "호", "겸", "성", "룡",
    "절", "명", "신", "상", "흠", "온", "규", "증", "달", "강",
    "제", "만", "찬", "묵", "력", "발", "표", "술", "무", "기",
]))
TITLES = ["청룡", "백호", "현무", "주작", "비룡", "적토", "절영", "대원",
          "강동", "형주", "중원", "천하", "영웅", "호걸", "황건", "용장"]


def name_pool_size():
    """가능한 랜덤 이름 조합 수 (성 × 이름)"""
    return len(SURNAMES) * len(GIVEN_NAMES)


# ──────────────────────────────────────────────────────────────────────────────
# 2. 공통 유틸 (시간 · 랜덤 · 저장소)
# ──────────────────────────────────────────────────────────────────────────────
_rng = random.random  # 테스트에서 고정 가능한 난수원 (0.0 이상 1.0 미만)


def now_ts() -> int:
    """현재 시각 (unix 초). 테스트에서 자유롭게 교체 가능."""
    return int(time.time())


def kst_now(ts: int | None = None) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(now_ts() if ts is None else ts, KST)


def kst_date_str(ts: int) -> str:
    return kst_now(ts).strftime("%Y-%m-%d")


def today_kst(ts: int | None = None) -> str:
    """오늘 날짜 (KST, YYYY-MM-DD) — 출석·의뢰·토벌 일일 리셋 기준."""
    return kst_date_str(now_ts() if ts is None else ts)


def yesterday_kst(ts: int | None = None) -> str:
    """어제 날짜 (KST, YYYY-MM-DD) — 연속 출석 판정용."""
    base = now_ts() if ts is None else ts
    return (kst_now(base) - datetime.timedelta(days=1)).strftime("%Y-%m-%d")


def kst_week_key(ts: int) -> str:
    y, w, _ = kst_now(ts).isocalendar()
    return f"{y}-W{w:02d}"


# ── [v1.8.0] 천하비무 3주(21일) 시즌 — 기준 월요일 2026-12-28 00:00 KST, 21일마다 월요일 00:00 KST 롤오버 ──
def kst_duel_season_info(ts: int):
    """(season_key, season_num, start_kst_str, end_kst_str, remaining_sec).
    S1: 2026-12-28 ~ 2027-01-18 00:00 KST / S2: 2027-01-18 ~ 2027-02-08 / S3: 2027-02-08 ~ 2027-03-01 ..."""
    day = kst_now(ts).date()
    anchor = datetime.date.fromisoformat(DUEL_SEASON_ANCHOR_DATE)
    days_since = (day - anchor).days
    idx = 0 if days_since < 0 else days_since // DUEL_SEASON_DAYS
    num = idx + 1
    start_date = anchor + datetime.timedelta(days=DUEL_SEASON_DAYS * idx)
    end_date = start_date + datetime.timedelta(days=DUEL_SEASON_DAYS)
    start_dt = datetime.datetime(start_date.year, start_date.month, start_date.day, tzinfo=KST)
    end_dt = datetime.datetime(end_date.year, end_date.month, end_date.day, tzinfo=KST)
    remaining = max(0, int(end_dt.timestamp()) - int(ts))
    return (
        f"S{num}",
        num,
        start_dt.strftime("%Y-%m-%d"),
        end_dt.strftime("%Y-%m-%d %H:%M KST"),
        remaining,
    )


def duel_rank_reward(rank: int) -> dict:
    """순위별 천하비무 시즌 랭킹 보상 — 1/2/3/4~5/6+ (파괴방지권 + 골드 + 군량)."""
    rank = int(rank)
    if rank <= 3:
        return DUEL_RANK_REWARD_TABLE[rank - 1]
    if rank <= 5:
        return DUEL_RANK_REWARD_TABLE[3]
    return DUEL_RANK_REWARD_TABLE[4]


# ── [v2.3.0] 🏆 장수 관직·Elo 랭킹제 도우미 ──────────────────────────────────────────

def _duel_gold_short(amount) -> str:
    """관직 보상용 짧은 골드 표기: 200,000,000 → '2억 G', 60,000,000 → '6,000만 G'."""
    amt = _safe_int(amount, 0)
    if amt <= 0:
        return ""
    return fmt_gold(amt).replace(" 골드", " G")


def duel_tier_reward_text(tier: dict) -> str:
    """관직 승급 보상 한 줄 — '파괴방지권 2장 + 6,000만 G + 군량 50석' (없으면 '')."""
    if not isinstance(tier, dict):
        return ""
    parts = []
    if int(tier.get("tickets", 0) or 0) > 0:
        parts.append(f"파괴방지권 {int(tier['tickets'])}장")
    if int(tier.get("gold", 0) or 0) > 0:
        parts.append(_duel_gold_short(tier["gold"]))
    if int(tier.get("food", 0) or 0) > 0:
        parts.append(f"군량 {int(tier['food'])}석")
    return " + ".join(parts)


def duel_tier_for_rating(rating) -> dict:
    """레이팅 → 7단계 관직 (높은 등급부터 검사)."""
    r = _safe_int(rating, DUEL_RATING_START)
    for t in DUEL_RANK_TIERS:
        if r >= t["min_rating"]:
            return t
    return DUEL_RANK_TIERS[-1]


def duel_tier_public(rating, placed: bool = True, claimed=None) -> dict:
    """UI/JSON용 관직 배지 — 미배치면 '미배치' 배지와 첫 관직(교위)까지 안내."""
    claimed_keys = [str(x) for x in (claimed or []) if isinstance(x, str)] if isinstance(claimed, (list, tuple, set)) else []
    r = max(DUEL_RATING_FLOOR, _safe_int(rating, DUEL_RATING_START))
    idx = len(DUEL_RANK_TIERS) - 1
    for i, t in enumerate(DUEL_RANK_TIERS):
        if r >= t["min_rating"]:
            idx = i
            break
    cur = DUEL_RANK_TIERS[idx]
    nxt = DUEL_RANK_TIERS[idx - 1] if idx > 0 else None
    out = {
        "key": cur["key"], "title": cur["title"], "icon": cur["icon"], "color": cur["color"],
        "min_rating": cur["min_rating"], "reward_text": duel_tier_reward_text(cur),
        "next_key": nxt["key"] if nxt else "", "next_title": nxt["title"] if nxt else "",
        "next_icon": nxt["icon"] if nxt else "", "next_threshold": nxt["min_rating"] if nxt else None,
        "gap": max(0, nxt["min_rating"] - r) if nxt else 0,
        "claimed": cur["key"] in claimed_keys,
        "placed": True,
    }
    if not placed:
        out.update({
            "key": "unranked", "title": "미배치", "icon": "⚔️", "color": "#94a3b8",
            "min_rating": 0, "reward_text": "", "claimed": False, "placed": False,
            "next_key": "gyowi", "next_title": "교위", "next_icon": "🛡", "next_threshold": DUEL_RATING_START,
            "gap": 0,
        })
    return out


def _duel_grade_rank(grade) -> int:
    """장수 등급 서열 — 무명 0 / 선봉 무장 1 / 절세 맹장 2 / 일품 명장 3 / 천하무쌍 4."""
    return DUEL_GRADE_RANKS.get(str(grade or "").strip(), 0)


def _duel_player_grade(player: dict) -> str:
    """플레이어의 대표 장군 등급 — 없으면 '무명'."""
    gname = active_general_name(player) if isinstance(player, dict) else ""
    if gname:
        g = str((GENERALS.get(gname) or {}).get("grade") or "")
        if g in DUEL_GRADE_RANKS:
            return g
    return "무명"


def _duel_general_key(player: dict) -> str:
    """장수별 최강자전 키 — 대표 장군 이름 또는 '무명 도객'."""
    gname = active_general_name(player) if isinstance(player, dict) else ""
    return gname or DUEL_NO_GENERAL_KEY


def _duel_rating_of(player: dict) -> int:
    """현재 장수 관직 레이팅 — v2.3.0 이전 세이브도 안전하게 환산(기존 필드 삭제 없음).
    플랫 점수(duel_season_score)만 있던 기존 유저: 1000 + min(200, score // 4)."""
    if not isinstance(player, dict):
        return DUEL_RATING_START
    raw = player.get("duel_rating")
    if isinstance(raw, bool):
        raw = None
    if isinstance(raw, (int, float)):
        return max(DUEL_RATING_FLOOR, int(raw))
    if isinstance(raw, str) and raw.strip():
        return max(DUEL_RATING_FLOOR, _safe_int(raw, DUEL_RATING_START))
    plays = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    score = max(0, _safe_int(player.get("duel_season_score", 0), 0))
    if plays > 0:
        return DUEL_RATING_START + (min(200, score // 4) if score > 0 else 0)
    return DUEL_RATING_START


def _duel_peak_of(player: dict, rating=None) -> int:
    """시즌 최고 레이팅 — 없으면 현재 레이팅."""
    cur = _duel_rating_of(player) if rating is None else _safe_int(rating, DUEL_RATING_START)
    raw = player.get("duel_peak_rating") if isinstance(player, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        return cur
    return max(cur, _safe_int(raw, cur))


def calc_duel_rating_delta(my_rating, opp_rating, my_grade, opp_grade, won, streak_before=0) -> dict:
    """[v2.3.0] 장수 관직 Elo 델타 — 결정적 순수 함수.
    expected = 1 / (1 + 10^((opp - my)/400)), K = 36.
    승리: round(K*(1-expected)) 6..34 + 연승 스파크(연승 전 1→+3, 2→+6, 3+→+9) + 하극상(등급 격차×3, 최대 +12)
    패배: round(K*(0-expected)) -24..-4 (보너스 없음)
    is_upset: 승리 && (상대 등급이 더 높음 || 상대 레이팅 >= 내 레이팅 + 100).
    실제 적용(new_rating = max(600, my + total))과 floor 반영은 _duel_apply_ranked_result에서 한다."""
    my_r = max(DUEL_RATING_FLOOR, _safe_int(my_rating, DUEL_RATING_START))
    opp_r = max(DUEL_RATING_FLOOR, _safe_int(opp_rating, DUEL_RATING_START))
    sb = max(0, _safe_int(streak_before, 0))
    my_gr = _duel_grade_rank(my_grade)
    opp_gr = _duel_grade_rank(opp_grade)
    expected = 1.0 / (1.0 + 10.0 ** ((opp_r - my_r) / 400.0))
    win = bool(won)
    if win:
        base = int(round(DUEL_RATING_K * (1.0 - expected)))
        base = max(DUEL_WIN_DELTA_MIN, min(DUEL_WIN_DELTA_MAX, base))
    else:
        base = int(round(DUEL_RATING_K * (0.0 - expected)))
        base = max(DUEL_LOSS_DELTA_MIN, min(DUEL_LOSS_DELTA_MAX, base))
    streak_bonus = min(DUEL_STREAK_SPARK_CAP, sb * DUEL_STREAK_SPARK_STEP) if (win and sb >= 1) else 0
    grade_gap = max(0, opp_gr - my_gr)
    underdog_bonus = min(DUEL_UNDERDOG_CAP, grade_gap * DUEL_UNDERDOG_STEP) if (win and grade_gap > 0) else 0
    is_upset = bool(win and (opp_gr > my_gr or opp_r >= my_r + DUEL_UPSET_GAP))
    return {
        "expected": round(expected, 4), "base": base, "streak_bonus": streak_bonus,
        "underdog_bonus": underdog_bonus, "total_delta": base + streak_bonus + underdog_bonus,
        "is_upset": is_upset, "grade_gap": grade_gap, "my_grade_rank": my_gr, "opp_grade_rank": opp_gr,
        "my_rating": my_r, "opp_rating": opp_r, "won": win,
    }


def _general_stat_of(player: dict, gkey: str) -> dict:
    """장수별 기록 읽기(변형 없음) — 없으면 기본값(장수 Elo 1000)."""
    gs = player.get("general_duel_stats") if isinstance(player, dict) else None
    ent = gs.get(gkey) if isinstance(gs, dict) else None
    ent = ent if isinstance(ent, dict) else {}
    rating = max(DUEL_GENERAL_RATING_FLOOR, _safe_int(ent.get("rating", DUEL_GENERAL_RATING_START), DUEL_GENERAL_RATING_START))
    return {
        "wins": max(0, _safe_int(ent.get("wins", 0), 0)),
        "losses": max(0, _safe_int(ent.get("losses", 0), 0)),
        "rating": rating,
        "streak": max(0, _safe_int(ent.get("streak", 0), 0)),
        "best_streak": max(0, _safe_int(ent.get("best_streak", 0), 0)),
        "upsets": max(0, _safe_int(ent.get("upsets", 0), 0)),
    }


def _duel_general_rating_delta(my_rating, opp_rating, won) -> int:
    """장수별 최강자전 — 간소화 Elo(K=32), 상대 대표 장수의 장수 레이팅 기준."""
    my_r = max(DUEL_GENERAL_RATING_FLOOR, _safe_int(my_rating, DUEL_GENERAL_RATING_START))
    opp_r = max(DUEL_GENERAL_RATING_FLOOR, _safe_int(opp_rating, DUEL_GENERAL_RATING_START))
    exp = 1.0 / (1.0 + 10.0 ** ((opp_r - my_r) / 400.0))
    return int(round(DUEL_GENERAL_K * ((1.0 if won else 0.0) - exp)))


def _duel_opponent_snapshot(opp: dict, uid: str = "") -> dict:
    """대결 상대의 사전 스냅샷 — Elo 계산에 필요한 공개 정보만(비밀 없음).
    [v2.4.0] 속보용 이름·장수도 함께 박는다."""
    if not isinstance(opp, dict):
        opp = {}
    gkey = _duel_general_key(opp) if opp else DUEL_NO_GENERAL_KEY
    return {
        "opp_uid": str(uid or ""),
        "opp_name": str(opp.get("name") or "적") if opp else "적",
        "opp_rating": _duel_rating_of(opp) if opp else DUEL_RATING_START,
        "opp_grade": _duel_player_grade(opp) if opp else "무명",
        "opp_general_key": gkey,
        "opp_general_name": gkey,
        "opp_general_rating": _general_stat_of(opp, gkey)["rating"] if opp else DUEL_GENERAL_RATING_START,
        "opp_streak": max(0, _safe_int(opp.get("duel_streak", 0), 0)) if opp else 0,
    }


# ── [v2.4.0] 천하 속보(feed) · 최근 5전 · 상대전적 · 초상화 포커스 도우미 ──

def _arena_feed_state(db: dict, now: int):
    """duel_ranking_state 를 읽기 전용으로 안전하게 꺼낸다(없으면 None)."""
    if not isinstance(db, dict):
        return None
    st = db.get(DUEL_RANKING_STATE_KEY)
    return st if isinstance(st, dict) else None


def _arena_feed_push(db: dict, ftype: str, text: str, now: int) -> dict:
    """천하 속보 1줄을 db[duel_ranking_state]["feed"] 앞에 넣고 최신 ARENA_FEED_MAX(25)개만 남긴다.
    새 최상위 DB 키를 만들지 않으며 비밀 정보는 담지 않는다."""
    st = _duel_ranking_state(db, now)
    feed = st.get("feed") if isinstance(st.get("feed"), list) else []
    feed = [x for x in feed if isinstance(x, dict)]
    item = {"ts": int(now), "type": str(ftype or "news"), "text": str(text or "")[:140]}
    feed.insert(0, item)
    st["feed"] = feed[:ARENA_FEED_MAX]
    return item


def _arena_feed_read(db: dict, limit: int = 10) -> list:
    """'기록' 명령 표시용 천하 속보 읽기 — DB를 변형하지 않는다."""
    st = _arena_feed_state(db, None)
    feed = st.get("feed") if isinstance(st, dict) and isinstance(st.get("feed"), list) else []
    out = []
    for it in feed:
        if not isinstance(it, dict):
            continue
        text = it.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        out.append({"ts": max(0, _safe_int(it.get("ts", 0), 0)), "type": str(it.get("type") or "news"),
                    "text": text[:140]})
        if len(out) >= max(1, int(limit)):
            break
    return out


def _duel_db_uid(db: dict, player: dict) -> str:
    """db 안에서 이 player 객체의 uid — 객체 동일성 기준(없으면 '')."""
    if not isinstance(db, dict) or not isinstance(player, dict):
        return ""
    for uid, p in player_items(db):
        if p is player:
            return str(uid)
    return ""


def _duel_general_champion_uid(db: dict, gkey: str):
    """해당 장수(gkey) 최강자전 1위 uid — 없으면 None."""
    if not isinstance(db, dict) or not gkey:
        return None
    try:
        for c in _duel_general_champions(db):
            if c.get("general") == gkey:
                return str(c.get("uid") or "")
    except Exception:
        return None
    return None


def _duel_general_sprite(gname: str) -> str:
    """장수 이름(또는 '무명 도객') → 스프라이트 키."""
    n = str(gname or "").strip()
    if n in GENERALS:
        return _general_sprite_key(n, str(GENERALS[n].get("faction", "") or ""), "")
    return _general_sprite_key("", "", DUEL_NO_GENERAL_KEY)


def _duel_ctx_fallback(session: dict) -> dict:
    """구세션 호환 상대 스냅샷 — 적장 등급·기본 1000점·현재 연승 0."""
    s = session if isinstance(session, dict) else {}
    en = s.get("enemy_stats") or {}
    grade = str(en.get("grade") or "")
    gkey = str(en.get("general") or DUEL_NO_GENERAL_KEY)
    return {"opp_uid": str(s.get("opp_uid") or ""), "opp_name": str(s.get("opp_name") or "적"),
            "opp_rating": DUEL_RATING_START, "opp_grade": grade if grade in DUEL_GRADE_RANKS else "무명",
            "opp_general_key": gkey, "opp_general_name": gkey,
            "opp_general_rating": DUEL_GENERAL_RATING_START, "opp_streak": 0}


def _duel_feed_from_result(db: dict, player: dict, name: str, won: bool, m: dict, now: int) -> list:
    """랭킹 PvP 1판 → 천하 속보 줄 생성(관직 승급 · 하극상 · 최강자 교체 · 3연승+) — '기록' 명령으로 표시."""
    if not isinstance(db, dict):
        return []
    added = []

    def push(ftype, text):
        added.append(_arena_feed_push(db, ftype, text, now))

    for pr in (m.get("promotions") or []):
        if isinstance(pr, dict) and pr.get("title"):
            push("promotion", f"👑 {name}, [{pr['title']}] 승급!")
    if not won:
        return added
    if m.get("is_upset"):
        ob = int(m.get("underdog_bonus") or 0)
        og = str(m.get("opp_grade") or "무명")
        og_name = str(m.get("opp_general") or DUEL_NO_GENERAL_KEY)
        tail = f"하극상 +{ob}" if ob > 0 else "하극상!"
        push("upset", f"⚡ {name}, [{og}] {og_name} 격파! {tail}")
    prev_champ = m.get("prev_champ_uid")
    new_champ = m.get("new_champ_uid")
    if new_champ and new_champ != prev_champ and new_champ == _duel_db_uid(db, player):
        gk = str(m.get("gkey") or DUEL_NO_GENERAL_KEY)
        push("champion", f"🏆 새 [{gk}] 최강자 탄생 — {name}!")
    sa = max(0, _safe_int(m.get("streak_after", 0), 0))
    if sa >= 3:
        push("streak", f"🔥 {name}, {sa}연승 질주!")
    return added


def _duel_apply_ranked_result(player: dict, opp_ctx: dict, won: bool, now: int,
                              forfeit: bool = False, draw: bool = False,
                              notify: bool = False, db: dict | None = None) -> dict:
    """[v2.3.0 → v2.4.0] 랭킹 PvP 1판 정산 — 관직 Elo + 시즌 1회 승급 보상 + 장수별 기록
    + [v2.4.0] 최근 5전(duel_recent) · 상대전적(duel_h2h) · 천하 속보(feed)를 조용히 기록('기록' 명령 표시용).
    Elo 가산은 기본·연승·하극상 세 가지뿐(간결). db 가 주어지면 duel_ranking_state["feed"] 에 속보를 남긴다. 연습 수련에서는 절대 호출하지 않는다."""
    _duel_season_reset_check(player, now)
    my_before = _duel_rating_of(player)
    my_peak_before = _duel_peak_of(player, my_before)
    my_grade = _duel_player_grade(player)
    player_name = str(player.get("name") or "무명")
    opp_ctx = opp_ctx if isinstance(opp_ctx, dict) else {}
    opp_uid = str(opp_ctx.get("opp_uid") or "")
    opp_name = str(opp_ctx.get("opp_name") or "적")
    opp_rating = max(DUEL_RATING_FLOOR, _safe_int(opp_ctx.get("opp_rating", DUEL_RATING_START), DUEL_RATING_START))
    opp_grade = str(opp_ctx.get("opp_grade") or "무명")
    opp_gkey = str(opp_ctx.get("opp_general_key") or DUEL_NO_GENERAL_KEY)
    opp_general_name = str(opp_ctx.get("opp_general_name") or opp_gkey or DUEL_NO_GENERAL_KEY)
    h2h_raw = player.get("duel_h2h") if isinstance(player.get("duel_h2h"), dict) else {}
    streak_before = max(0, _safe_int(player.get("duel_streak", 0), 0))
    info = calc_duel_rating_delta(my_before, opp_rating, my_grade, opp_grade, won, streak_before)
    base = int(info["base"])
    streak_bonus = int(info["streak_bonus"]) if won else 0
    underdog_bonus = int(info["underdog_bonus"]) if won else 0
    is_upset = bool(info["is_upset"]) if won else False
    if draw:
        base = 0; streak_bonus = 0; underdog_bonus = 0
        is_upset = False
    if forfeit and not won:
        base = min(base, DUEL_FORFEIT_PENALTY_CAP)  # 포기 패배는 최소 -8점(더 아프게 계산된 경우 그대로)
    total = base + streak_bonus + underdog_bonus
    new_rating = max(DUEL_RATING_FLOOR, my_before + total)
    actual_delta = new_rating - my_before
    tier_before = duel_tier_for_rating(my_before)
    tier_after = duel_tier_for_rating(new_rating)
    player["duel_rating"] = new_rating
    player["duel_peak_rating"] = max(my_peak_before, new_rating)
    player["duel_season_score"] = new_rating  # 시즌 점수 = 관직 레이팅 미러
    claimed = player.get("duel_claimed_ranks")
    claimed = [str(x) for x in claimed if isinstance(x, str)] if isinstance(claimed, list) else []
    promotions = []
    if new_rating > my_before:
        crossed = [t for t in DUEL_RANK_TIERS if t["min_rating"] <= new_rating and t["key"] not in claimed]
        for t in reversed(crossed):  # 낮은 관직부터 차례로
            claimed.append(t["key"])
            rtext = duel_tier_reward_text(t) if DUEL_REWARDS_ENABLED else ""
            if rtext:
                player["protect_tickets"] = max(0, _safe_int(player.get("protect_tickets", 0), 0)) + int(t.get("tickets", 0) or 0)
                player["gold"] = _safe_int(player.get("gold", 0), 0) + int(t.get("gold", 0) or 0)
                player["food"] = max(0, _safe_int(player.get("food", 0), 0)) + int(t.get("food", 0) or 0)
            # [v2.10.0] 보상 OFF여도 관직 승급 자체(기록·배지·연출)는 그대로 유지한다
            promotions.append({
                "key": t["key"], "title": t["title"], "icon": t["icon"], "color": t["color"],
                "min_rating": t["min_rating"],
                "tickets": int(t.get("tickets", 0) or 0) if rtext else 0,
                "gold": int(t.get("gold", 0) or 0) if rtext else 0,
                "food": int(t.get("food", 0) or 0) if rtext else 0,
                "reward_text": rtext or DUEL_NO_REWARD_TEXT,
            })
    player["duel_claimed_ranks"] = claimed
    if won:
        player["duel_streak"] = streak_before + 1
        if is_upset:
            player["duel_upsets"] = max(0, _safe_int(player.get("duel_upsets", 0), 0)) + 1
    else:
        player["duel_streak"] = 0
    # ── 장수별 최강자전 기록 (간소화 Elo K=32 · 하한 600) ──
    gkey = _duel_general_key(player)
    prev_champ_uid = _duel_general_champion_uid(db, gkey) if db is not None else None
    opp_gen_rating = max(DUEL_GENERAL_RATING_FLOOR,
                         _safe_int(opp_ctx.get("opp_general_rating", DUEL_GENERAL_RATING_START), DUEL_GENERAL_RATING_START))
    gs = player.get("general_duel_stats")
    if not isinstance(gs, dict):
        gs = {}
        player["general_duel_stats"] = gs
    ent = _general_stat_of(player, gkey)
    g_before = ent["rating"]
    if draw:
        g_delta = 0
    else:
        g_delta = _duel_general_rating_delta(g_before, opp_gen_rating, won)
    g_after = max(DUEL_GENERAL_RATING_FLOOR, g_before + g_delta)
    g_delta = g_after - g_before
    if won:
        ent["wins"] += 1
        ent["streak"] += 1
        ent["best_streak"] = max(ent["best_streak"], ent["streak"])
        if is_upset:
            ent["upsets"] += 1
    else:
        ent["losses"] += 1
        ent["streak"] = 0
    ent["rating"] = g_after
    gs[gkey] = ent
    new_champ_uid = _duel_general_champion_uid(db, gkey) if (db is not None and not draw) else None
    # ── [v2.4.0] 최근 5전 — 상대 이름·장수·승패·델타·태그·시각 (최신이 앞, 최대 5개) ──
    opp_sprite = _duel_general_sprite(opp_general_name)
    recent_prev = player.get("duel_recent") if isinstance(player.get("duel_recent"), list) else []
    recent = [x for x in recent_prev if isinstance(x, dict)]
    recent.insert(0, {
        "opp_uid": opp_uid, "opp_name": opp_name[:40], "opp_general": opp_general_name[:40],
        "opp_grade": opp_grade[:20], "opp_sprite": opp_sprite,
        "won": bool(won), "draw": bool(draw), "delta": int(actual_delta),
        "is_upset": bool(is_upset), "ts": int(now),
    })
    player["duel_recent"] = recent[:DUEL_RECENT_MAX]
    # ── [v2.4.0] 상대전적 H2H (opp_uid → {w, l}) — 최대 20명, 최근 상대를 뒤로 재정렬 ──
    h2h_map = {}
    for _k, _v in (h2h_raw.items() if isinstance(h2h_raw, dict) else []):
        if isinstance(_k, str) and isinstance(_v, dict):
            h2h_map[_k] = {"w": max(0, _safe_int(_v.get("w", 0), 0)), "l": max(0, _safe_int(_v.get("l", 0), 0))}
    if opp_uid and not draw:
        _cur = h2h_map.pop(opp_uid, {"w": 0, "l": 0})
        if won:
            _cur["w"] = int(_cur["w"]) + 1
        else:
            _cur["l"] = int(_cur["l"]) + 1
        h2h_map[opp_uid] = _cur
        while len(h2h_map) > DUEL_H2H_MAX_RIVALS:
            h2h_map.pop(next(iter(h2h_map)))
    player["duel_h2h"] = h2h_map
    # ── [v2.4.0] 천하 속보 — db 가 있을 때만(랭킹 PvP · 비밀 정보 0) ──
    if db is not None and not draw:
        _duel_feed_from_result(db, player, player_name, won, {
            "opp_general": opp_general_name, "opp_grade": opp_grade,
            "underdog_bonus": underdog_bonus, "is_upset": is_upset,
            "promotions": promotions, "gkey": gkey,
            "prev_champ_uid": prev_champ_uid, "new_champ_uid": new_champ_uid,
            "streak_after": int(player.get("duel_streak", 0) or 0), "forfeit": bool(forfeit),
        }, now)
    notice_lines = [
        f"🎖 관직 승급! {pr['icon']} {pr['title']} — {pr['reward_text']} 하사!" if DUEL_REWARDS_ENABLED
        else f"🎖 관직 승급! {pr['icon']} {pr['title']} — {DUEL_NO_REWARD_TEXT}"
        for pr in promotions
    ]
    if notify and notice_lines:
        dn = player.get("duel_reward_notices")
        if not isinstance(dn, list):
            dn = []
        dn.extend(notice_lines)
        player["duel_reward_notices"] = dn
    return {
        "before": my_before, "after": new_rating, "delta": actual_delta,
        "base": base, "streak_bonus": streak_bonus, "underdog_bonus": underdog_bonus,
        "expected": info["expected"], "opp_rating": opp_rating, "opp_grade": opp_grade,
        "is_upset": is_upset, "grade_gap": info["grade_gap"], "forfeit": bool(forfeit), "draw": bool(draw),
        "tier_before": tier_before["title"], "tier_before_icon": tier_before["icon"],
        "tier_after": tier_after["title"], "tier_after_icon": tier_after["icon"], "tier_after_color": tier_after["color"],
        "promoted": bool(promotions), "promotions": promotions,
        "tier": duel_tier_public(new_rating, True, claimed), "peak": player["duel_peak_rating"],
        "general": {
            "name": gkey, "rating_before": g_before, "rating": g_after, "delta": g_delta,
            "wins": ent["wins"], "losses": ent["losses"], "streak": ent["streak"],
            "best_streak": ent["best_streak"], "upsets": ent["upsets"],
        },
        "general_key": gkey, "opp_general_key": opp_gkey,
    }



def _duel_general_champions(db: dict) -> list:
    """[v2.3.0] 장수별 최강자전 — 이번 시즌 랭킹 PvP 1판 이상 기록된 장수(무명 도객 포함)별 1위.
    정렬: (-장수 레이팅, -승리, -하극상, 이름)."""
    best = {}
    for uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        gs = p.get("general_duel_stats")
        if not isinstance(gs, dict):
            continue
        for gkey, ent in gs.items():
            if not isinstance(gkey, str) or not isinstance(ent, dict):
                continue
            if gkey != DUEL_NO_GENERAL_KEY and gkey not in GENERALS:
                continue
            st = _general_stat_of(p, gkey)
            matches = st["wins"] + st["losses"]
            if matches <= 0:
                continue
            pname = str(p.get("name", "무명"))
            sort_key = (-st["rating"], -st["wins"], -st["upsets"], pname)
            prev = best.get(gkey)
            if prev is None or sort_key < prev[0]:
                best[gkey] = (sort_key, {
                    "general": gkey, "uid": str(uid), "name": pname, "faction": str(p.get("faction", "")),
                    "rating": st["rating"], "wins": st["wins"], "losses": st["losses"], "matches": matches,
                    "upsets": st["upsets"], "best_streak": st["best_streak"], "streak": st["streak"],
                })
    rows = []
    for gkey, (_sk, c) in best.items():
        if gkey in GENERALS:
            grade = GENERALS[gkey]["grade"]
            color = GENERAL_GRADE_INFO[grade]["color"]
            icon = GENERAL_GRADE_INFO[grade]["icon"]
            sprite = _general_sprite_key(gkey, GENERALS[gkey].get("faction", ""), "")
        else:
            grade, color, icon = "무명", "#94a3b8", "🗡"
            sprite = _general_sprite_key("", "", DUEL_NO_GENERAL_KEY)
        plays = int(c["matches"])
        rows.append({
            "general": gkey, "grade": grade, "grade_color": color, "grade_icon": icon, "color": color,
            "sprite": sprite, "sprite_url": f"/img/sprite/{sprite}.webp",
            "uid": c["uid"], "name": c["name"], "faction": c["faction"], "rating": c["rating"],
            "wins": c["wins"], "losses": c["losses"], "matches": plays,
            "win_rate": round(c["wins"] * 100.0 / plays, 1) if plays else 0.0,
            "upsets": c["upsets"], "best_streak": c["best_streak"], "streak": c["streak"],
        })
    rows.sort(key=lambda r: (-r["rating"], -r["wins"], -r["upsets"], r["general"]))
    return rows


def fmt_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}초"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}분"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}시간 {minutes}분" if minutes else f"{hours}시간"
    days, hours = divmod(hours, 24)
    return f"{days}일 {hours}시간" if hours else f"{days}일"


def fmt_gold(amount) -> str:
    """만/억 단위 한국어 표기: 5,000,000 → '500만 골드', 200,000,000 → '2억 골드'"""
    amount = int(round(float(amount)))
    sign = "-" if amount < 0 else ""
    a = abs(amount)
    if a >= 100_000_000:
        eok = a // 100_000_000
        rem_man = (a % 100_000_000) // 10_000
        rest = a % 10_000
        if rem_man == 0 and rest == 0:
            return f"{sign}{eok:,}억 골드"
        if rest == 0:
            return f"{sign}{eok:,}억 {rem_man:,}만 골드"
        return f"{sign}{eok:,}억 {rem_man:,}만 {rest:,} 골드"
    if a >= 10_000:
        man = a // 10_000
        rest = a % 10_000
        if rest == 0:
            return f"{sign}{man:,}만 골드"
        return f"{sign}{man:,}만 {rest:,} 골드"
    return f"{sign}{a:,} 골드"


def fmt_gold_full(amount) -> str:
    """정확한 숫자 + 만/억 표기: '4,000,000금 (400만 골드)'"""
    amount = int(round(float(amount)))
    short = fmt_gold(amount)
    if short == f"{amount:,} 골드":
        return short
    return f"{amount:,}금 ({short})"


def fmt_man_short(amount: int) -> str:
    """확률표용 축약 비용: 350,000 → '35만', 427,000 → '42.7만'"""
    val = amount / 10_000
    s = f"{val:.1f}".rstrip("0").rstrip(".")
    return f"{s}만"


DB_LOCK = threading.RLock()  # 동시 요청 데이터 유실 방지 (Procfile workers=1 + threads=4)

# ── 영구 저장소: Upstash Redis REST (무료 $0/월) — 추가 패키지 없이 urllib.request만 사용 ──
# 환경 변수 두 개가 모두 설정돼 있으면 Upstash가 원본 저장소, 없으면 기존 로컬 파일 저장 그대로.
#   UPSTASH_REDIS_REST_URL   예: https://xxx.upstash.io  (끝 '/' 자동 제거)
#   UPSTASH_REDIS_REST_TOKEN (절대 로그·에러·/health·커밋·보고서에 노출 금지!)
#   UPSTASH_DB_KEY           선택, 기본값 "samguk:db:v1"
# 구조: gunicorn --workers 1 --threads 4 → 프로세스 1개 안에서 DB_LOCK으로 직렬화,
#       첫 요청(또는 /health)에서 Redis GET 1회로 읽어 _db_cache에 보관(이후 GET 없음),
#       변경 시에만 SET 1회. 일시적 장애로 GET이 실패하면 기존 데이터를 빈 DB로 덮어쓰지 않는다.
UPSTASH_DEFAULT_KEY = "samguk:db:v1"
UPSTASH_TIMEOUT = 5.0
_db_cache: "dict | None" = None      # 마지막으로 정상 로드/저장된 DB 스냅샷 (upstash 모드)
_loaded_from_remote = False          # 원격(Upstash)에서 정상 로드 완료 여부
_last_load_failed = False            # 마지막 원격 GET 실패 여부 → True면 원격 SET 금지
_last_storage_error: "str | None" = None  # 짧은 에러 코드만 (토큰·URL 절대 금지)
_arena_reset_version_live: "str | None" = None  # [v2.2.1] 마지막으로 로드된 DB의 duel_ranking_state.reset_version
_arena_reset_applied_on_boot = False            # [v2.2.1] 이번 프로세스(부팅)에서 1회성 초기화가 실제로 실행됐는지
_legacy_comp_version_live: "str | None" = None  # [v2.5.1] 마지막으로 로드된 DB의 duel_ranking_state.legacy_material_comp_version
_legacy_comp_applied_on_boot = False            # [v2.5.1] 이번 프로세스(부팅)에서 1회성 현철·용린석 정산 보상이 실행됐는지


def _upstash_settings():
    """(url, token, key) — 환경 변수는 매 호출 시 읽어 테스트·재설정이 쉽도록 한다."""
    url = (os.environ.get("UPSTASH_REDIS_REST_URL") or "").strip().rstrip("/")
    token = (os.environ.get("UPSTASH_REDIS_REST_TOKEN") or "").strip()
    key = (os.environ.get("UPSTASH_DB_KEY") or "").strip() or UPSTASH_DEFAULT_KEY
    return url, token, key


def storage_backend() -> str:
    """URL·TOKEN이 모두 있으면 'upstash', 아니면 기존 로컬 파일 'file'."""
    url, token, _ = _upstash_settings()
    return "upstash" if (url and token) else "file"


def reset_storage_state() -> None:
    """인메모리 캐시·오류 상태 초기화 (테스트의 '재시작' 시뮬레이션용)."""
    global _db_cache, _loaded_from_remote, _last_load_failed, _last_storage_error
    global _arena_reset_version_live, _arena_reset_applied_on_boot
    global _legacy_comp_version_live, _legacy_comp_applied_on_boot
    with DB_LOCK:
        _db_cache = None
        _loaded_from_remote = False
        _last_load_failed = False
        _last_storage_error = None
        _arena_reset_version_live = None
        _arena_reset_applied_on_boot = False
        _legacy_comp_version_live = None
        _legacy_comp_applied_on_boot = False


def _storage_error_code(exc: BaseException) -> str:
    """예외에서 토큰·URL을 절대 담지 않는 짧은 코드만 추출 (예: HTTP500, URLError, TimeoutError)."""
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return f"HTTP{code}"
    name = type(exc).__name__ or "Error"
    return name[:40]


def _upstash_command(command: list, url: str, token: str):
    """Upstash Redis REST: POST {url} body=[명령...] → 응답 JSON의 result 반환. 실패 시 예외."""
    body = json.dumps(command, ensure_ascii=False).encode("utf-8")
    req = Request(
        url,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=UPSTASH_TIMEOUT) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if isinstance(payload, dict) and payload.get("error"):
        raise RuntimeError("redis_error")
    if not isinstance(payload, dict):
        raise ValueError("bad_payload")
    return payload.get("result")


def _load_local_file() -> dict:
    """로컬 SAVE_FILE 읽기 (기존 파일 저장 방식·장애 폴백 공용)."""
    if not os.path.exists(SAVE_FILE):
        return {}
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _atomic_write_json(path: str, data) -> None:
    """원자적 저장: 같은 폴더의 tmp 파일에 쓰고 flush/fsync 후 os.replace"""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".game_save_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _arena_reset_marker(db) -> "str | None":
    """[v2.2.1] DB의 1회성 전장 초기화 마커(duel_ranking_state.reset_version). 없으면 None."""
    if not isinstance(db, dict):
        return None
    st = db.get(DUEL_RANKING_STATE_KEY)
    if isinstance(st, dict):
        rv = st.get("reset_version")
        if isinstance(rv, str) and rv:
            return rv
    return None


def _stamp_arena_reset_marker(db) -> None:
    """[v2.2.1] 정상 저장 시 마커가 없으면 현재 기준선을 새긴다.
    운영 중 마커 없는 '기존' DB는 부팅 후 첫 load_db에서 마이그레이션이 먼저 실행되므로
    이 함수 때문에 초기화를 건너뛰는 일은 없다. 신규 생성 DB(부팅 후 첫 요청에서 만들어진 DB)가
    다음 로드 때 1회성 초기화 대상으로 오인되는 것을 막는다."""
    if not isinstance(db, dict) or not db:
        return
    st = db.get(DUEL_RANKING_STATE_KEY)
    if isinstance(st, dict) and not (isinstance(st.get("reset_version"), str) and st.get("reset_version")):
        st["reset_version"] = ARENA_RESET_VERSION


def _legacy_comp_marker(db) -> "str | None":
    """[v2.5.1] DB의 1회성 현철·용린석 정산 보상 마커(duel_ranking_state.legacy_material_comp_version). 없으면 None."""
    if not isinstance(db, dict):
        return None
    st = db.get(DUEL_RANKING_STATE_KEY)
    if isinstance(st, dict):
        cv = st.get("legacy_material_comp_version")
        if isinstance(cv, str) and cv:
            return cv
    return None


def _stamp_legacy_comp_marker(db) -> None:
    """[v2.5.1] 정상 저장 시 정산 보상 마커가 없으면 현재 기준선을 새긴다.
    부팅 로드의 _apply_one_time_legacy_material_comp 가 먼저 실행되므로 이 함수 때문에 보상을 건너뛰는 일은 없다.
    신규 생성 DB(부팅 후 첫 요청에서 만들어진 DB)가 다음 부팅에서 보상 대상으로 오인되는 것을 막는다.
    duel_ranking_state 가 아예 없는 아주 오래된 DB 라면 새로 만들어 천하비무 초기화 마커도 함께 새긴다."""
    if not isinstance(db, dict) or not db:
        return
    st = db.get(DUEL_RANKING_STATE_KEY)
    if not isinstance(st, dict):
        st = {"last_settled_season": kst_duel_season_info(now_ts())[0], "last_results": [], "feed": []}
        db[DUEL_RANKING_STATE_KEY] = st
    if not (isinstance(st.get("reset_version"), str) and st.get("reset_version")):
        st["reset_version"] = ARENA_RESET_VERSION
    if not (isinstance(st.get("legacy_material_comp_version"), str) and st.get("legacy_material_comp_version")):
        st["legacy_material_comp_version"] = LEGACY_MATERIAL_COMP_VERSION


def _load_db_impl() -> dict:
    """DB 로드 구현부 — 공개 load_db() 가 여기에 pvp_rooms 기본값 {} 를 보장한다.
    - file 모드: 기존처럼 매번 SAVE_FILE을 읽는다(동작 변화 없음).
    - upstash 모드: 첫 호출에 GET 1회 → _db_cache 보관(이후 요청은 GET 없이 캐시 복사본).
      GET이 일시적으로 실패하면 기존 데이터를 빈 DB로 덮어쓰지 않고 직전 캐시(또는 로컬 파일)를
      반환하며, _last_load_failed=True 로 표시해 이후 save_db가 원격 SET을 건너뛰게 한다.
    - [v2.2.1] 원격 GET 성공 직후(또는 file 모드 로드 직후) DB_LOCK 안에서 1회성 전장 기록 초기화를
      원자적으로 실행하고, 실행됐다면 즉시 같은 SET 경로로 영속화한다.
    - [v2.5.1] 같은 자리에서 1회성 현철·용린석 정산 보상도 원자적으로 실행·영속화한다(마커가 있으면 재실행 0).
    """
    url, token, key = _upstash_settings()
    global _db_cache, _loaded_from_remote, _last_load_failed, _last_storage_error
    global _arena_reset_version_live, _arena_reset_applied_on_boot
    global _legacy_comp_version_live, _legacy_comp_applied_on_boot
    if not (url and token):
        with DB_LOCK:
            db = _load_local_file()
            arena_done = _apply_one_time_arena_reset(db)
            if arena_done:
                _arena_reset_applied_on_boot = True
            comp_done = _apply_one_time_legacy_material_comp(db, now_ts())
            if comp_done:
                _legacy_comp_applied_on_boot = True
            if arena_done or comp_done:
                try:
                    _atomic_write_json(SAVE_FILE, db)
                except Exception:
                    pass
            _arena_reset_version_live = _arena_reset_marker(db)
            _legacy_comp_version_live = _legacy_comp_marker(db)
            return db

    with DB_LOCK:
        if _loaded_from_remote and not _last_load_failed and isinstance(_db_cache, dict):
            return copy.deepcopy(_db_cache)
        try:
            result = _upstash_command(["GET", key], url, token)
            if result is None:
                db: dict = {}
            elif isinstance(result, str):
                parsed = json.loads(result) if result.strip() else {}
                if not isinstance(parsed, dict):
                    raise ValueError("bad_payload")
                db = parsed
            elif isinstance(result, dict):
                db = result
            else:
                raise ValueError("bad_payload")
        except Exception as exc:
            _last_load_failed = True
            _last_storage_error = f"load_error:{_storage_error_code(exc)}"
            if isinstance(_db_cache, dict):
                return copy.deepcopy(_db_cache)
            return _load_local_file()
        _db_cache = db
        _loaded_from_remote = True
        _last_load_failed = False
        _last_storage_error = None
        arena_done = _apply_one_time_arena_reset(db)
        if arena_done:
            _arena_reset_applied_on_boot = True
        comp_done = _apply_one_time_legacy_material_comp(db, now_ts())
        if comp_done:
            _legacy_comp_applied_on_boot = True
        if arena_done or comp_done:
            try:
                _atomic_write_json(SAVE_FILE, db)
            except Exception:
                pass
            try:
                _upstash_command(["SET", key, json.dumps(db, ensure_ascii=False)], url, token)
            except Exception as exc:
                # 원격 영속화 실패 — 성공한 척하지 않고 짧은 에러 코드만 남긴다(토큰·URL 금지)
                _last_storage_error = f"arena_reset_save_error:{_storage_error_code(exc)}"
        _arena_reset_version_live = _arena_reset_marker(db)
        _legacy_comp_version_live = _legacy_comp_marker(db)
        return copy.deepcopy(db)


def load_db() -> dict:
    """DB 로드 — [v1.8.4] 비플레이어 키 pvp_rooms 기본값 {} 를 항상 보장(플레이어 수 불변).
    ※ 완전히 빈 DB(세이브 파일 없음)는 기존 계약대로 {} 그대로 돌려준다."""
    db = _load_db_impl()
    if db and not isinstance(db.get(PVP_ROOMS_KEY), dict):
        db[PVP_ROOMS_KEY] = {}
    return db


def save_db(db: dict) -> None:
    """원자적 저장 (호출자가 DB_LOCK을 잡고 있을 수 있으므로 RLock).
    - file 모드: 기존처럼 로컬 SAVE_FILE 원자적 저장만.
    - upstash 모드: ① _db_cache 갱신 ② 로컬 SAVE_FILE에도 원자적 저장(백업/폴백)
      ③ _last_load_failed가 아니면 원격 SET 1회. 원격 실패해도 서버는 죽지 않는다.
    """
    url, token, key = _upstash_settings()
    with DB_LOCK:
        _stamp_arena_reset_marker(db)
        _stamp_legacy_comp_marker(db)
        if not (url and token):
            _atomic_write_json(SAVE_FILE, db)
            return

        global _db_cache, _loaded_from_remote, _last_storage_error
        _db_cache = copy.deepcopy(db)
        try:
            _atomic_write_json(SAVE_FILE, db)
        except Exception as exc:
            if _last_load_failed:
                # 원격 SET도 건너뛰는 상태라면 로컬 저장 실패를 반드시 드러낸다
                _last_storage_error = f"save_error:local_{_storage_error_code(exc)}"
        if _last_load_failed:
            # 원격 로드가 실패한 상태 → 빈/오래된 DB로 원격을 덮어쓰는 사고 방지 (SET 생략)
            return
        try:
            _upstash_command(["SET", key, json.dumps(db, ensure_ascii=False)], url, token)
        except Exception as exc:
            _last_storage_error = f"save_error:{_storage_error_code(exc)}"
            return
        _last_storage_error = None
        _loaded_from_remote = True


# ──────────────────────────────────────────────────────────────────────────────
# 3. 플레이어 · 랜덤 이름
# ──────────────────────────────────────────────────────────────────────────────
def _random_name_candidate() -> str:
    """[v1.5.1] 가운뎃점(·) 없는 깔끔한 성+이름 — 예: '왕항', '조운'."""
    return random.choice(SURNAMES) + random.choice(GIVEN_NAMES)


def generate_unique_name(existing_names) -> str:
    existing = set(existing_names or ())
    for _ in range(500):
        cand = _random_name_candidate()
        if cand not in existing:
            return cand
    for i in range(1, 50_000):
        cand = f"{_random_name_candidate()}{i}"
        if cand not in existing:
            return cand
    return f"무명장수{random.randint(100000, 999999)}"


def new_player(name: str, now: int) -> dict:
    return {
        "name": name,
        "faction": random.choice(FACTIONS),
        "gold": START_GOLD,
        "troops": 0,
        "tier": 1,
        "weapon": random.choice(WEAPONS_T1),
        "enhance_level": 0,
        "territories": {},
        "supply_date": "",
        "supply_count": 0,
        "pillage_date": "",
        "pillage_count": 0,
        "war_times": [],
        "week_key": kst_week_key(now),
        "week_score": 0,
        "territory_week_key": kst_week_key(now),  # [v1.3.1] 마지막 주간 영지 초기화 기준 주차
        "created_at": now,
        # v1.1.0 수급처 확장 필드 (기존 세이브에는 normalize_player가 setdefault로 채움)
        "attendance_last_date": "",
        "attendance_streak": 0,
        "attendance_total": 0,
        "patrol_date": "",
        "patrol_count": 0,
        "commission_done_ids": [],
        "first_destroy_shield": True,
        "protect_tickets": 0,
        "protect_mode": PROTECT_DEFAULT_MODE,
        "protect_manual_v111": True,  # v1.1.1 신규 플레이어: 마이그레이션 불필요
        "raid_date": "",
        "raid_count": 0,
        "raid_pity": 0,
        # v1.2.0 군량(둔전)·현철(채굴·대장간) 필드 (기존 세이브에는 normalize_player가 setdefault로 채움)
        "food": 0,
        "farm_date": "",
        "farm_count": 0,
        "food_extra_commission_date": "",
        "food_extra_commission_used": 0,
        "food_extra_raid_date": "",
        "food_extra_raid_used": 0,
        "iron": 0,
        "dragon_stone": 0,
        "mine_date": "",
        "mine_count": 0,
        "whetstone_bonus": 0.0,
        # v1.4.0 전국옥새 이스터에그 · 영지쟁탈 필드 (기존 세이브에는 normalize_player가 setdefault로 채움)
        "mystery_maps": 0,
        "seal_initial_notice": False,
        "seal_reward_notice": False,
        "seal_lost_notice": None,
        "seal_defend_notice": False,
        "contest_date": "",
        "contest_count": 0,
        # v1.5.0 웹 거래소 — 군령 해시(평문 미저장) · 1회 거래 알림
        "gunryeong_hash": "",
        "gunryeong_salt": "",
        "trade_notices": [],
        # v1.6.0 명장 공방 — 장인 숙련·도감·일일 납품 한도·진행 중 세션
        "craft_xp": 0,
        "craft_date": "",
        "craft_gold_today": 0,
        "craft_count": 0,
        "craft_legend_count": 0,
        "craft_codex": {},
        "workshop_session": None,
        # v1.7.0 병종 분배 — 창병·방패병·궁수·미배치 (신규 플레이어: 전부 0 · 마이그레이션 불필요)
        "troops_spear": 0,
        "troops_shield": 0,
        "troops_archer": 0,
        "troops_reserve": 0,
        TROOP_MIGRATION_FLAG: True,
        # v1.8.0 명장 22인 · 2티어 환생 · 천하비무 · 적벽 화계 · 천하비무 3주 시즌 랭킹
        "general_tickets": 0,
        "tier2_ascensions": 0,
        "generals": {},
        "active_general": "",
        "duel_date": "",
        "duel_count": 0,
        "duel_ai_daily_date": "",
        "duel_ai_daily_count": 0,
        "duel_wins": 0,
        "duel_losses": 0,
        "duel_streak": 0,
        "duel_session": None,
        "duel_boss_ticket_date": "",
        "duel_boss_tickets_today": 0,
        "fire_date": "",
        "fire_count": 0,
        "fire_extra_used": 0,
        "fire_solved": 0,
        "fire_session": None,
        "duel_season_key": kst_duel_season_info(now)[0],
        "duel_season_score": 0,
        "duel_season_plays": 0,
        "duel_reward_notices": [],
        # [v2.3.0] 장수 관직 Elo 순위제 — 시작 1000점 · 7단계 관직 · 시즌 1회 승급 보상 · 장수별 기록
        "duel_rating": DUEL_RATING_START,
        "duel_peak_rating": DUEL_RATING_START,
        "duel_claimed_ranks": [],
        "duel_upsets": 0,
        "general_duel_stats": {},
        # [v2.4.0] 최근 5전 · 상대전적(숙적) — 랭킹 PvP 전용
        "duel_recent": [],
        "duel_h2h": {},
        # [v2.6.0] 🐴 명마 · ⚔️ 모병 일일 한도
        "horses": {},
        "active_horse": "",
        "horse_date": "",
        "horse_count": 0,
        "draft_date": "",
        "draft_count": 0,
        # [v2.9.0] ⏳ 녹봉 — 적립 기준 시각(유닉스 초). 신규 유저는 생성 시점부터 적립 시작
        "stipend_at": now,
    }


def _safe_int(value, default: int = 0) -> int:
    """세이브 손상 값에도 절대 예외 없이 정수로 변환 (bool·숫자문자열 포함)."""
    try:
        if isinstance(value, bool):
            return int(value)
        return int(float(value)) if isinstance(value, float) else int(value)
    except Exception:
        return default


def _safe_float(value, default: float = 0.0) -> float:
    """세이브 손상 값에도 절대 예외 없이 유한 실수로 변환 (NaN/Inf 방어)."""
    try:
        v = float(value)
        if v != v or v in (float("inf"), float("-inf")):
            return default
        return v
    except Exception:
        return default


def normalize_player(p: dict, now: int) -> dict:
    """구버전(턴 171 Gemini 코드) 세이브와도 호환되도록 필드를 채움"""
    if not isinstance(p, dict):
        return new_player("무명장수", now)
    p.setdefault("name", "무명장수")
    p.setdefault("faction", random.choice(FACTIONS))
    p.setdefault("gold", START_GOLD)
    p.setdefault("troops", 0)
    p.setdefault("tier", 1)
    if "weapon" not in p:
        p["weapon"] = random.choice(WEAPONS_T1)
    p.setdefault("enhance_level", 0)
    p["enhance_level"] = max(0, min(MAX_ENHANCE_LEVEL, int(p.get("enhance_level", 0) or 0)))
    ters = p.get("territories", {})

    def _migrate_territories(items):
        """구버전 영지 이름을 새 15영지 이름으로 매핑(중복 매핑 시 강화단계는 더 높은 쪽 유지)"""
        out: dict = {}
        for raw_name, raw_lv in items:
            t_name = LEGACY_TERRITORY_ALIASES.get(str(raw_name), str(raw_name))
            if t_name not in TERRITORY_MAP:
                continue
            try:
                lv = max(1, int(raw_lv))
            except Exception:
                lv = 1
            out[t_name] = max(out.get(t_name, 0), lv)
        return out

    if isinstance(ters, list):  # 구버전: [영지명, ...]
        p["territories"] = _migrate_territories((n, 1) for n in ters)
    elif not isinstance(ters, dict):
        p["territories"] = {}
    else:
        p["territories"] = _migrate_territories(ters.items())
    p.setdefault("supply_date", "")
    p.setdefault("supply_count", 0)
    p.setdefault("pillage_date", "")
    p.setdefault("pillage_count", 0)
    if not isinstance(p.get("war_times"), list):
        p["war_times"] = []
    # [v1.3.1] 주간 영지 초기화 기준 주차 — 기존(v1.3.0) 플레이어에게는 '현재 주차'가 아니라
    # 마지막 주간 키(없으면 2026-W52)를 채워, 2027-W01 첫 요청 때 영지가 정확히 1회 초기화되게 한다.
    if not p.get("territory_week_key"):
        p["territory_week_key"] = str(p.get("week_key") or "2026-W52")
    p.setdefault("week_key", kst_week_key(now))
    p.setdefault("week_score", 0)
    p.setdefault("created_at", now)
    # ── v1.1.0 수급처 확장 필드 (구버전 세이브 호환: 전부 setdefault, 기존 필드 절대 삭제 안 함) ──
    p.setdefault("attendance_last_date", "")
    p.setdefault("attendance_streak", 0)
    p.setdefault("attendance_total", 0)
    p.setdefault("patrol_date", "")
    p.setdefault("patrol_count", 0)
    done_ids = p.get("commission_done_ids")
    if not isinstance(done_ids, list):
        done_ids = []
    p["commission_done_ids"] = [int(x) for x in done_ids if str(x).isdigit()]
    p.setdefault("first_destroy_shield", True)  # 생애 1회 무료 파괴 방어 — 기존 유저도 기본 보유!
    try:
        p["protect_tickets"] = max(0, int(p.get("protect_tickets", 0) or 0))
    except Exception:
        p["protect_tickets"] = 0
    # [v1.1.1] 1회성 마이그레이션 — v1.1.0에서 기본값 "18"로 저장된 기존 플레이어를 '파방 수동(off)'으로 전환.
    #   protect_tickets · first_destroy_shield · 골드 · 검 · 영지 등 다른 필드는 절대 건드리지 않는다.
    #   protect_manual_v111 이 True가 된 뒤부터는 플레이어의 선택(파방 켬/18 등)이 그대로 유지된다.
    if not bool(p.get(PROTECT_MANUAL_FLAG, False)):
        p["protect_mode"] = "off"
        p[PROTECT_MANUAL_FLAG] = True
    else:
        mode = str(p.get("protect_mode", PROTECT_DEFAULT_MODE) or PROTECT_DEFAULT_MODE)
        p["protect_mode"] = mode if mode in PROTECT_MODES else PROTECT_DEFAULT_MODE
        p[PROTECT_MANUAL_FLAG] = True
    p.setdefault("raid_date", "")
    p.setdefault("raid_count", 0)
    p.setdefault("raid_pity", 0)
    # ── v1.2.0 군량(둔전)·현철(채굴·대장간) 필드 — 구버전 세이브 호환: 기본값 채움 + 안전한 형 변환 (기존 필드 절대 삭제 안 함) ──
    p["food"] = max(0, _safe_int(p.get("food", 0), 0))
    for _s_key in ("farm_date", "food_extra_commission_date", "food_extra_raid_date", "mine_date"):
        if not isinstance(p.get(_s_key), str):
            p[_s_key] = ""
    p["farm_count"] = max(0, _safe_int(p.get("farm_count", 0), 0))
    p["food_extra_commission_used"] = max(0, min(FOOD_COMMISSION_EXTRA_MAX, _safe_int(p.get("food_extra_commission_used", 0), 0)))
    p["food_extra_raid_used"] = max(0, min(FOOD_RAID_EXTRA_MAX, _safe_int(p.get("food_extra_raid_used", 0), 0)))
    p["iron"] = max(0, _safe_int(p.get("iron", 0), 0))
    p["dragon_stone"] = max(0, _safe_int(p.get("dragon_stone", 0), 0))
    p["mine_count"] = max(0, _safe_int(p.get("mine_count", 0), 0))
    p["whetstone_bonus"] = WHETSTONE_BONUS if _safe_float(p.get("whetstone_bonus", 0.0), 0.0) > 0 else 0.0
    # ── v1.4.0 전국옥새 · 영지쟁탈 필드 — 기존 세이브 호환: 기본값만 채움(기존 값 보존) ──
    p["mystery_maps"] = max(0, _safe_int(p.get("mystery_maps", 0), 0))
    p.setdefault("seal_initial_notice", False)
    p.setdefault("seal_reward_notice", False)
    p.setdefault("seal_lost_notice", None)
    p.setdefault("seal_defend_notice", False)
    if not isinstance(p.get("contest_date"), str):
        p["contest_date"] = ""
    p["contest_count"] = max(0, _safe_int(p.get("contest_count", 0), 0))
    # ── v1.5.0 웹 거래소 — 군령 해시·소금 · 거래 알림 (기본값만 채움, 기존 필드 불변) ──
    if not isinstance(p.get("gunryeong_hash"), str):
        p["gunryeong_hash"] = ""
    if not isinstance(p.get("gunryeong_salt"), str):
        p["gunryeong_salt"] = ""
    if not isinstance(p.get("trade_notices"), list):
        p["trade_notices"] = []
    # ── v1.6.0 명장 공방 — 기본값만 채움(기존 필드·다른 유저 자산 절대 불변) ──
    p["craft_xp"] = max(0, _safe_int(p.get("craft_xp", 0), 0))
    if not isinstance(p.get("craft_date"), str):
        p["craft_date"] = ""
    p["craft_gold_today"] = max(0, _safe_int(p.get("craft_gold_today", 0), 0))
    p["craft_count"] = max(0, _safe_int(p.get("craft_count", 0), 0))
    p["craft_legend_count"] = max(0, _safe_int(p.get("craft_legend_count", 0), 0))
    if not isinstance(p.get("craft_codex"), dict):
        p["craft_codex"] = {}
    if not isinstance(p.get("workshop_session"), dict):
        p["workshop_session"] = None
    # ── v1.7.0 병종 분배(창병·방패병·궁수·미배치) — 1회성 무손실 마이그레이션 ──
    for _tk in TROOP_CLASS_KEYS:
        p[_tk] = max(0, _safe_int(p.get(_tk, 0), 0))
    if not bool(p.get(TROOP_MIGRATION_FLAG, False)):
        # 기존 플레이어: 총 병력 전부를 창병으로 (한 명도 손실 없음)
        p["troops_spear"] = max(0, _safe_int(p.get("troops", 0), 0))
        p["troops_shield"] = 0
        p["troops_archer"] = 0
        p["troops_reserve"] = 0
        p[TROOP_MIGRATION_FLAG] = True
    else:
        p[TROOP_MIGRATION_FLAG] = True
        _breakdown = p["troops_spear"] + p["troops_shield"] + p["troops_archer"] + p["troops_reserve"]
        _stored_total = max(0, _safe_int(p.get("troops", 0), 0))
        if _breakdown != _stored_total:
            # 병종 칸과 총 병력이 어긋난 예외 상태(구버전·직접 수정) — 총 병력 불변 원칙으로 창병에 흡수
            p["troops_spear"] = _stored_total
            p["troops_shield"] = 0
            p["troops_archer"] = 0
            p["troops_reserve"] = 0
    sync_troops_total(p)
    # ── v1.8.0 명장 · 2티어 환생 · 천하비무 · 적벽 화계 · 천하비무 3주 시즌 랭킹 (기본값만 채움 · 기존 필드 불변) ──
    p["general_tickets"] = max(0, _safe_int(p.get("general_tickets", 0), 0))
    p["tier2_ascensions"] = max(0, _safe_int(p.get("tier2_ascensions", 0), 0))
    _gens = p.get("generals")
    if not isinstance(_gens, dict):
        _gens = {}
    _clean_gens = {}
    for _gname, _gstate in _gens.items():
        if _gname not in GENERALS or not isinstance(_gstate, dict):
            continue
        _clean_gens[_gname] = {
            "stars": max(0, min(GENERAL_STAR_MAX, _safe_int(_gstate.get("stars", 0), 0))),
            "level": max(1, min(GENERAL_LEVEL_MAX, _safe_int(_gstate.get("level", 1), 1))),
            "xp": max(0, _safe_int(_gstate.get("xp", 0), 0)),
        }
    p["generals"] = _clean_gens
    _ag = p.get("active_general")
    if not isinstance(_ag, str) or _ag not in _clean_gens:
        p["active_general"] = ""
    for _dk in ("duel_date", "duel_ai_daily_date", "duel_boss_ticket_date", "fire_date"):
        if not isinstance(p.get(_dk), str):
            p[_dk] = ""
    for _ik in ("duel_count", "duel_ai_daily_count", "duel_wins", "duel_losses", "duel_streak", "fire_count", "fire_extra_used", "fire_solved"):
        p[_ik] = max(0, _safe_int(p.get(_ik, 0), 0))
    # [v1.9.1] 연습 수련 여포 파괴방지권 오늘 획득 수 (0~3장 · 없으면 0 → _duel_boss_tickets_today가 v1.9.0 세이브 호환 처리)
    p["duel_boss_tickets_today"] = max(0, min(DUEL_AI_DAILY_TICKET_CAP, _safe_int(p.get("duel_boss_tickets_today", 0), 0)))
    p["fire_extra_used"] = min(FIRE_EXTRA_DAILY_LIMIT, p["fire_extra_used"])
    if not isinstance(p.get("duel_session"), dict):
        p["duel_session"] = None
    if not isinstance(p.get("fire_session"), dict):
        p["fire_session"] = None
    _cur_season = kst_duel_season_info(now)[0]
    if not isinstance(p.get("duel_season_key"), str) or not p.get("duel_season_key"):
        p["duel_season_key"] = _cur_season
    elif p["duel_season_key"] != _cur_season:
        # 시즌이 바뀌었으면(결산은 refresh_weeks의 _settle_duel_season이 먼저 지급) 개인 점수·관직을 새 시즌으로 초기화
        p["duel_season_key"] = _cur_season
        p["duel_season_score"] = 0
        p["duel_season_plays"] = 0
        p["duel_streak"] = 0
        p["duel_rating"] = DUEL_RATING_START
        p["duel_peak_rating"] = DUEL_RATING_START
        p["duel_claimed_ranks"] = []
        p["duel_upsets"] = 0
        p["general_duel_stats"] = {}
        p["duel_recent"] = []
        p["duel_h2h"] = {}
    p["duel_season_score"] = max(0, _safe_int(p.get("duel_season_score", 0), 0))
    p["duel_season_plays"] = max(0, _safe_int(p.get("duel_season_plays", 0), 0))
    # ── [v2.3.0] 장수 관직 Elo 순위제 필드 — 누적·비파괴 마이그레이션 ──
    _dr_raw = p.get("duel_rating")
    _has_dr = isinstance(_dr_raw, (int, float)) and not isinstance(_dr_raw, bool)
    if not _has_dr:
        _plays_m = max(0, _safe_int(p.get("duel_season_plays", 0), 0))
        _score_m = max(0, _safe_int(p.get("duel_season_score", 0), 0))
        if _plays_m > 0:
            p["duel_rating"] = DUEL_RATING_START + (min(200, _score_m // 4) if _score_m > 0 else 0)
        else:
            p["duel_rating"] = DUEL_RATING_START
    else:
        p["duel_rating"] = max(DUEL_RATING_FLOOR, int(_dr_raw))
    _pk_raw = p.get("duel_peak_rating")
    if isinstance(_pk_raw, (int, float)) and not isinstance(_pk_raw, bool):
        p["duel_peak_rating"] = max(p["duel_rating"], int(_pk_raw))
    else:
        p["duel_peak_rating"] = p["duel_rating"]
    _cr_raw = p.get("duel_claimed_ranks")
    p["duel_claimed_ranks"] = [str(x) for x in _cr_raw if isinstance(x, str)] if isinstance(_cr_raw, list) else []
    p["duel_upsets"] = max(0, _safe_int(p.get("duel_upsets", 0), 0))
    _gds_raw = p.get("general_duel_stats")
    _gds_clean = {}
    if isinstance(_gds_raw, dict):
        for _gk, _gv in _gds_raw.items():
            if not isinstance(_gk, str) or not isinstance(_gv, dict):
                continue
            _gds_clean[_gk] = {
                "wins": max(0, _safe_int(_gv.get("wins", 0), 0)),
                "losses": max(0, _safe_int(_gv.get("losses", 0), 0)),
                "rating": max(DUEL_GENERAL_RATING_FLOOR, _safe_int(_gv.get("rating", DUEL_GENERAL_RATING_START), DUEL_GENERAL_RATING_START)),
                "streak": max(0, _safe_int(_gv.get("streak", 0), 0)),
                "best_streak": max(0, _safe_int(_gv.get("best_streak", 0), 0)),
                "upsets": max(0, _safe_int(_gv.get("upsets", 0), 0)),
            }
    p["general_duel_stats"] = _gds_clean
    # ── [v2.4.0] 최근 5전(duel_recent) · 상대전적(duel_h2h) — 비파괴 정규화 (기존 값 보존 · 상한 적용) ──
    _rec_raw = p.get("duel_recent")
    _rec_clean = []
    if isinstance(_rec_raw, list):
        for _it in _rec_raw:
            if not isinstance(_it, dict):
                continue
            _rec_clean.append({
                "opp_uid": str(_it.get("opp_uid") or ""),
                "opp_name": str(_it.get("opp_name") or "적")[:40],
                "opp_general": str(_it.get("opp_general") or DUEL_NO_GENERAL_KEY)[:40],
                "opp_grade": str(_it.get("opp_grade") or "무명")[:20],
                "opp_sprite": str(_it.get("opp_sprite") or "wanderer")[:30],
                "won": bool(_it.get("won")),
                "draw": bool(_it.get("draw")),
                "delta": _safe_int(_it.get("delta", 0), 0),
                "is_upset": bool(_it.get("is_upset")),
                "is_bounty": bool(_it.get("is_bounty")),
                "is_revenge": bool(_it.get("is_revenge")),
                "bounty_bonus": max(0, _safe_int(_it.get("bounty_bonus", 0), 0)),
                "revenge_bonus": max(0, _safe_int(_it.get("revenge_bonus", 0), 0)),
                "ts": max(0, _safe_int(_it.get("ts", 0), 0)),
            })
            if len(_rec_clean) >= DUEL_RECENT_MAX:
                break
    p["duel_recent"] = _rec_clean
    _h2h_raw = p.get("duel_h2h")
    _h2h_clean = {}
    if isinstance(_h2h_raw, dict):
        for _ok, _ov in _h2h_raw.items():
            if not isinstance(_ok, str) or not isinstance(_ov, dict):
                continue
            _h2h_clean[_ok] = {"w": max(0, _safe_int(_ov.get("w", 0), 0)),
                               "l": max(0, _safe_int(_ov.get("l", 0), 0))}
    if len(_h2h_clean) > DUEL_H2H_MAX_RIVALS:
        _h2h_clean = dict(list(_h2h_clean.items())[-DUEL_H2H_MAX_RIVALS:])
    p["duel_h2h"] = _h2h_clean
    # duel_season_score 는 관직 레이팅 미러(미배치 = 0). v2.3.0 이전 플랫 점수는 새 레이팅으로 흡수된다.
    p["duel_season_score"] = p["duel_rating"] if p["duel_season_plays"] > 0 else 0
    if not isinstance(p.get("duel_reward_notices"), list):
        p["duel_reward_notices"] = []
    # ── [v2.6.0] 🐴 명마 · ⚔️ 모병 일일 한도 — 비파괴 기본값(기존 필드·자산 절대 불변) ──
    _h_raw = p.get("horses")
    _clean_horses = {}
    if isinstance(_h_raw, dict):
        for _hn, _hv in _h_raw.items():
            if _hn not in HORSES:
                continue
            _hlv = _hv.get("lv", 0) if isinstance(_hv, dict) else 0
            _clean_horses[_hn] = {"lv": max(0, min(HORSE_MAX_BREAKTHROUGH, _safe_int(_hlv, 0)))}
    p["horses"] = _clean_horses
    if not isinstance(p.get("active_horse"), str) or p.get("active_horse") not in _clean_horses:
        # 보유 명마가 있는데 장착이 비어 있으면 첫 명마를 자동 장착
        p["active_horse"] = next((n for n in HORSE_ORDER if n in _clean_horses), "")
    if not isinstance(p.get("horse_date"), str):
        p["horse_date"] = ""
    p["horse_count"] = max(0, _safe_int(p.get("horse_count", 0), 0))
    if not isinstance(p.get("draft_date"), str):
        p["draft_date"] = ""
    p["draft_count"] = max(0, _safe_int(p.get("draft_count", 0), 0))
    for obsolete in ("sword_index", "mission_count", "last_supply", "last_war", "last_pillage"):
        p.pop(obsolete, None)
    return p


def _is_player_entry(key, value) -> bool:
    """db의 최상위 비밀/메타 키(imperial_seal·territory_shields)를 플레이어로 오인하지 않는다."""
    return key not in NON_PLAYER_DB_KEYS and isinstance(value, dict)


def player_items(db: dict):
    """(uid, player) 목록 — 비밀 메타 키 제외."""
    return [(k, v) for k, v in db.items() if _is_player_entry(k, v)]


def player_values(db: dict):
    return [v for _k, v in player_items(db)]


def player_count(db: dict) -> int:
    return len(player_items(db))


def get_or_create_player(db: dict, uid: str, now: int) -> dict:
    if uid not in db or not isinstance(db.get(uid), dict):
        existing = [p.get("name") for p in player_values(db)]
        db[uid] = new_player(generate_unique_name(existing), now)
    return normalize_player(db[uid], now)


def _duel_ranking_state(db: dict, now: int) -> dict:
    """db["duel_ranking_state"] — 천하비무 시즌 결산 기록. 처음 보는 기존 DB라면 현재 시즌으로 초기화(소급 결산 금지).
    [v2.2.1] reset_version 마커가 있으면 그대로 보존한다(기존 dict를 제자리에서 갱신)."""
    cur_key = kst_duel_season_info(now)[0]
    st = db.get(DUEL_RANKING_STATE_KEY)
    if not isinstance(st, dict):
        st = {"last_settled_season": cur_key, "last_results": []}
        db[DUEL_RANKING_STATE_KEY] = st
    if not isinstance(st.get("last_settled_season"), str) or not st.get("last_settled_season"):
        st["last_settled_season"] = cur_key
    if not isinstance(st.get("last_results"), list):
        st["last_results"] = []
    if not isinstance(st.get("feed"), list):  # [v2.4.0] 실시간 천하 속보 — duel_ranking_state 안에 보관(새 최상위 키 없음)
        st["feed"] = []
    return st


def _arena_reset_has_footprint(db: dict) -> bool:
    """[v2.2.1] DB에 천하비무 스키마 흔적이 조금이라도 있는지.
    아주 오래된(천하비무 이전) DB는 초기화할 전장 기록이 없으므로 마이그레이션을 건너뛴다."""
    if DUEL_RANKING_STATE_KEY in db or PVP_ROOMS_KEY in db:
        return True
    for uid, p in db.items():
        if uid in NON_PLAYER_DB_KEYS or not isinstance(p, dict):
            continue
        if any(k in p for k in ARENA_RESET_FOOTPRINT_KEYS):
            return True
    return False


def _apply_one_time_arena_reset(db: dict) -> bool:
    """[v2.2.1] 2027-01-01 1회성 천하비무(전장) 기록 초기화 — 멱등 · 무손실.
    - 천하비무 관련 플레이어 필드와 pvp_rooms, 시즌 결산 last_results 만 비운다.
    - 주간 점수(week_score/week_key), 무기·강화·티어·골드·군량·현철·용린석·파괴방지권·명장·
      명장권·화계(fire_*)·영지·imperial_seal·territory_shields·trade_secret·trade_offers 는
      절대 건드리지 않는다.
    - duel_ranking_state.reset_version == ARENA_RESET_VERSION 이면 두 번 다시 실행되지 않는다.
    - 반환: 이번 호출에서 실제로 초기화를 수행했으면 True.
    """
    if not db or not isinstance(db, dict):
        return False
    rs = db.get(DUEL_RANKING_STATE_KEY)
    if isinstance(rs, dict) and rs.get("reset_version") == ARENA_RESET_VERSION:
        return False  # 이미 1회 실행됨 — 단일 실행 락
    if not _arena_reset_has_footprint(db):
        return False  # 천하비무 이전의 고대 DB — 초기화할 전장 기록 자체가 없다

    player_defaults = {
        "duel_date": "",
        "duel_count": 0,
        "duel_ai_daily_date": "",
        "duel_ai_daily_count": 0,
        "duel_wins": 0,
        "duel_losses": 0,
        "duel_streak": 0,
        "duel_session": None,
        "duel_boss_ticket_date": "",
        "duel_boss_tickets_today": 0,
        "duel_season_score": 0,
        "duel_season_plays": 0,
        # [v2.3.0] 관직 Elo 필드도 함께 기준선으로(이 초기화는 마커 없는 구 DB에만 1회 실행)
        "duel_rating": DUEL_RATING_START,
        "duel_peak_rating": DUEL_RATING_START,
        "duel_claimed_ranks": [],
        "duel_upsets": 0,
        "general_duel_stats": {},
        "duel_recent": [],
        "duel_h2h": {},
    }
    for uid, p in db.items():
        if uid in NON_PLAYER_DB_KEYS or not isinstance(p, dict):
            continue
        for fk, fv in player_defaults.items():
            p[fk] = fv
        p["duel_reward_notices"] = []
        # duel_season_key 는 보존하되 비어 있으면 기준 시즌(S1)으로 채운다
        if not isinstance(p.get("duel_season_key"), str) or not p.get("duel_season_key"):
            p["duel_season_key"] = ARENA_RESET_DEFAULT_SEASON

    st = rs if isinstance(rs, dict) else {}
    last_settled = st.get("last_settled_season")
    if not isinstance(last_settled, str) or not last_settled:
        last_settled = ARENA_RESET_DEFAULT_SEASON
    new_st = dict(st)
    new_st["last_settled_season"] = last_settled  # 소급 시즌 결산 보상 방지 위해 보존
    new_st["last_results"] = []
    new_st["feed"] = []
    new_st["reset_version"] = ARENA_RESET_VERSION
    db[DUEL_RANKING_STATE_KEY] = new_st
    db[PVP_ROOMS_KEY] = {}
    return True


def _trade_offer_is_legacy_deprecated(offer: dict) -> bool:
    """[v2.5.1] 현철·용린석(구버전 조건 1·2·5 또는 iron/dragon_stone 자산)을 쓰는 거래 제안인지."""
    if not isinstance(offer, dict):
        return False
    if str(offer.get("cond_id") or "") in TRADE_DEPRECATED_CONDITION_IDS:
        return True
    for k in ("give_type", "want_type", "escrow_type", "item_type", "pay_type"):
        if str(offer.get(k) or "") in TRADE_DEPRECATED_ASSETS:
            return True
    return False


def _apply_one_time_legacy_material_comp(db: dict, now: int | None = None) -> bool:
    """[v2.5.1] 2027-01-02 1회성 간소화 정산 보상 — 멱등 · 무손실.
    - 마커 duel_ranking_state.legacy_material_comp_version == "2027-01-02-v1" 이면 두 번 다시 실행하지 않는다.
    - 먼저 현철·용린석(구버전 조건) 대기 중 거래 제안을 전부 취소하고 에스크로(골드·군량·현철·용린석)를 제안자에게 전액 반환한다.
    - 그 다음 모든 플레이어의 현철 1개 → 군량 2석 · 용린석 1개 → 골드 1,000만으로 자동 환산하고 iron/dragon_stone = 0 (키는 보존).
    - 골드·군량 외 다른 필드(파괴방지권·장군·병력·주간 점수·영지·옥새·장비·reset_version)는 절대 건드리지 않는다.
    - 환산/정리를 실제로 하나라도 수행했으면 True.
    """
    if not db or not isinstance(db, dict):
        return False
    if _legacy_comp_marker(db) == LEGACY_MATERIAL_COMP_VERSION:
        return False  # 이미 1회 실행됨 — 단일 실행 락
    now = now_ts() if now is None else int(now)
    changed = False
    offers_refunded = 0

    # 1) 구버전 대기 제안 먼저 취소·에스크로 전액 반환 (환산보다 먼저 — 보관 자산 손실 0)
    offers = db.get(TRADE_OFFERS_KEY)
    if isinstance(offers, list):
        for offer in offers:
            if not isinstance(offer, dict) or offer.get("status") != "pending":
                continue
            if not _trade_offer_is_legacy_deprecated(offer):
                continue
            _refund_trade_escrow(db, offer)
            offer["status"] = "canceled"
            offer["settled_at"] = now
            offers_refunded += 1
            changed = True
            proposer = _get_player_by_uid(db, offer.get("from_uid", ""))
            if proposer is not None:
                _add_trade_notice(
                    proposer,
                    "↩️ [간소화 업데이트] 구버전 거래 제안(현철·용린석)이 자동 취소되어 보관하셨던 자산이 전액 반환되었습니다.",
                )
        if offers_refunded:
            _prune_trade_offers(db)

    # 2) 플레이어 현철·용린석 → 군량·골드 1회 환산
    players_compensated = 0
    iron_total = 0
    food_granted = 0
    ds_total = 0
    gold_granted = 0
    for _uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        iron = max(0, _safe_int(p.get("iron", 0), 0))
        ds = max(0, _safe_int(p.get("dragon_stone", 0), 0))
        if iron <= 0 and ds <= 0:
            continue
        gain_food = iron * LEGACY_IRON_TO_FOOD
        gain_gold = ds * LEGACY_DRAGON_STONE_TO_GOLD
        if gain_food > 0:
            p["food"] = max(0, _safe_int(p.get("food", 0), 0)) + gain_food
        if gain_gold > 0:
            p["gold"] = max(0, _safe_int(p.get("gold", 0), 0)) + gain_gold
        p["iron"] = 0
        p["dragon_stone"] = 0
        parts = []
        if iron > 0:
            parts.append(f"현철 {iron:,}개 → 군량 +{gain_food:,}석")
        if ds > 0:
            parts.append(f"용린석 {ds:,}개 → +{gain_gold:,}골드")
        _add_trade_notice(
            p,
            "🎁 [간소화 업데이트 정산 보상] 보유 " + " / ".join(parts) + " 자동 환산되었습니다.",
        )
        players_compensated += 1
        iron_total += iron
        food_granted += gain_food
        ds_total += ds
        gold_granted += gain_gold
        changed = True

    if not changed:
        return False  # 환산할 자산도, 정리할 구버전 제안도 없음 — 마커를 새기지 않고 지나간다

    # 3) 마커·집계 요약 영속화 (reset_version 등 기존 duel_ranking_state 필드는 그대로)
    st = _duel_ranking_state(db, now)
    st["legacy_material_comp_version"] = LEGACY_MATERIAL_COMP_VERSION
    st["legacy_material_comp_summary"] = {
        "players_compensated": players_compensated,
        "iron_converted": iron_total,
        "food_granted": food_granted,
        "dragon_stone_converted": ds_total,
        "gold_granted": gold_granted,
        "legacy_offers_refunded": offers_refunded,
        "applied_at_kst": kst_now(now).strftime("%Y-%m-%d %H:%M:%S"),
    }
    return True


def _duel_ranked_rows(db: dict) -> list:
    """[v2.3.0] 천하비무 관직 순위 — 이번 시즌 유저 대결(PvP) 출전 1회 이상(plays > 0)만.
    정렬: (-관직 레이팅, -하극상, -승리, 이름). score 는 duel_rating 미러(하위 호환)."""
    rows = []
    for uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        plays = max(0, _safe_int(p.get("duel_season_plays", 0), 0))
        if plays <= 0:
            continue
        rating = _duel_rating_of(p)
        wins = max(0, _safe_int(p.get("duel_wins", 0), 0))
        losses = max(0, _safe_int(p.get("duel_losses", 0), 0))
        _decided = wins + losses
        upsets = max(0, _safe_int(p.get("duel_upsets", 0), 0))
        gname = active_general_name(p)
        gkey = gname or DUEL_NO_GENERAL_KEY
        sprite = _general_sprite_key(gname, str(GENERALS[gname].get("faction", "")) if gname in GENERALS else "", "")
        claimed = p.get("duel_claimed_ranks") if isinstance(p.get("duel_claimed_ranks"), list) else []
        rows.append({
            "uid": uid,
            "player": p,
            "name": str(p.get("name", "무명")),
            "faction": str(p.get("faction", "")),
            "rating": rating,
            "peak_rating": _duel_peak_of(p, rating),
            "tier": duel_tier_public(rating, True, claimed),
            "score": rating,
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins * 100.0 / _decided, 1) if _decided else 0.0,
            "plays": plays,
            "streak": max(0, _safe_int(p.get("duel_streak", 0), 0)),
            "upsets": upsets,
            "general_name": gname or "",
            "general_label": _general_label(p, gname) if gname else DUEL_NO_GENERAL_KEY,
            "general_grade": _duel_player_grade(p),
            "general_sprite": sprite,
        })
    rows.sort(key=lambda r: (-r["rating"], -r["upsets"], -r["wins"], r["name"]))
    return rows


def _settle_duel_season(db: dict, now: int) -> bool:
    """천하비무 3주 시즌 결산 — 시즌이 바뀐 첫 요청 때 1회만 보상 지급 후 새 시즌으로 초기화(멱등).
    [v2.3.0] 6위 이하 참가상은 유저 대결 출전 3회 이상만 지급(1패 AFK 파밍 방지) · 1~5위는 랭킹 순위대로 지급.
    새 시즌: duel_rating 1000 · peak 1000 · claimed/upsets/general_duel_stats 초기화 · reset_version 보존."""
    cur_key = kst_duel_season_info(now)[0]
    st = _duel_ranking_state(db, now)
    _keep_reset_version = st.get("reset_version")  # [v2.2.1] 시즌 결산이 1회성 초기화 마커를 지우지 않게 보존
    last = str(st.get("last_settled_season") or cur_key)
    if cur_key <= last:
        return False
    rows = _duel_ranked_rows(db)
    results = []
    for rank, row in enumerate(rows, 1):
        p = row["player"]
        rw = duel_rank_reward(rank)
        eligible = (rank <= 5) or (row["plays"] >= DUEL_PARTICIPATION_MIN_PLAYS)
        if not DUEL_REWARDS_ENABLED:
            # [v2.10.0] 🚫 천하비무 보상 OFF — 보상 지급·보상 알림 없이 시즌 롤오버만 수행
            reward_text = DUEL_NO_REWARD_TEXT
        elif eligible:
            p["protect_tickets"] = max(0, _safe_int(p.get("protect_tickets", 0), 0)) + rw["tickets"]
            p["gold"] = _safe_int(p.get("gold", 0), 0) + rw["gold"]
            p["food"] = max(0, _safe_int(p.get("food", 0), 0)) + rw["food"]
            notice = (
                f"🏆 천하비무 시즌 {last} 결산 — {rank}위 {row['tier']['icon']} {row['tier']['title']} ({row['rating']}점 · {rw['title']}) 보상: "
                f"파괴방지권 {rw['tickets']}장 + {fmt_gold_full(rw['gold'])} + 군량 {rw['food']}석 하사!"
            )
            dn = p.get("duel_reward_notices")
            if not isinstance(dn, list):
                dn = []
            dn.append(notice)
            p["duel_reward_notices"] = dn
            reward_text = f"파괴방지권 {rw['tickets']}장 + {fmt_gold(rw['gold'])} + 군량 {rw['food']}석"
        else:
            reward_text = f"출전 {row['plays']}회 — 참가상 조건(출전 {DUEL_PARTICIPATION_MIN_PLAYS}회) 미달"
        if rank <= 10:
            results.append({
                "uid": row["uid"],
                "name": row["name"],
                "faction": row["faction"],
                "rank": rank,
                "score": row["rating"],
                "rating": row["rating"],
                "peak_rating": row["peak_rating"],
                "tier_title": row["tier"]["title"],
                "tier_icon": row["tier"]["icon"],
                "tier_color": row["tier"]["color"],
                "general": row["general_label"],
                "general_grade": row["general_grade"],
                "general_sprite": row["general_sprite"],
                "wins": row["wins"],
                "losses": row["losses"],
                "upsets": row["upsets"],
                "plays": row["plays"],
                "eligible": bool(eligible),
                "reward_text": reward_text,
            })
    st["last_results"] = results
    st["last_settled_season"] = cur_key
    if _keep_reset_version is not None:
        st["reset_version"] = _keep_reset_version
    for p in player_values(db):
        if not isinstance(p, dict):
            continue
        p["duel_season_key"] = cur_key
        p["duel_season_score"] = 0
        p["duel_season_plays"] = 0
        p["duel_streak"] = 0
        p["duel_rating"] = DUEL_RATING_START
        p["duel_peak_rating"] = DUEL_RATING_START
        p["duel_claimed_ranks"] = []
        p["duel_upsets"] = 0
        p["general_duel_stats"] = {}
        p["duel_recent"] = []
        p["duel_h2h"] = {}
    return True


def refresh_weeks(db: dict, now: int) -> bool:
    """주가 바뀐(KST 월요일 기준) 주군의 주간 3국 점수를 0으로 초기화.
    [v1.3.1] TERRITORY_RESET_START_WEEK(2027-W01, 2027-01-04 월)부터는 그 주에 처음 진입할 때
    보유 영지(territories)도 함께 초기화한다. 그 전 주차에는 영지를 그대로 보존하고
    territory_week_key만 현재 주차로 맞춘다. 실제로 하나라도 바뀌면 True 반환(저장 필요 여부).
    [v1.4.0] 옥새 주간 결산 — 주가 넘어가면 '영지 초기화보다 먼저' 일요일 밤까지 지켜낸 보유자에게
    파괴방지권 10장 + 3억 골드를 정확히 1회 지급한다(보유자가 접속하지 않아도 전역 지급).
    보유자가 영지를 모두 잃었으면 은닉처를 조용히 재배치하고 location_version을 올린다."""
    wk = kst_week_key(now)
    changed = False
    # ── ⓞ [v1.8.0] 천하비무 3주 시즌 결산 (기존 주간 점수·영지 초기화와 완전 별개 — 21일마다 1회) ──
    if _settle_duel_season(db, now):
        changed = True
    # ── [v2.8.0] 👑 천자 하사 자정 정산 — 지난 날짜 청원분 1회 지급(멱등) ──
    if _settle_royal_grant_if_needed(db, now):
        changed = True
    had_seal = isinstance(db.get(IMPERIAL_SEAL_KEY), dict)
    seal = ensure_imperial_seal(db, now)
    if seal is not None and not had_seal:
        changed = True  # 첫 1회 랜덤 보유자 지정 (이후 절대 재추첨 없음)
    # ── ① 옥새 주간 결산 (영지 초기화보다 먼저 — 일요일 밤까지 지켜낸 보유자 기준) ──
    if seal is not None and wk > str(seal.get("last_reward_week") or ""):
        _grant_seal_weekly_reward(db, seal, wk)
        changed = True
    territory_reset_on = wk >= TERRITORY_RESET_START_WEEK
    # ── ①-b [v2.10.0] 🏴 주간 3국 세력 결산 — week_score=0·영지 초기화 '직전' 점수·영지·전투력 기준 (정확히 1회 · 멱등) ──
    if territory_reset_on and _settle_faction_weekly_if_needed(db, wk, now):
        changed = True
    # ── ①-c [v2.10.0] 🏆 주간 개인 순위 결산 — 주간 영지 초기화(territories.clear()) '직전'에
    #     초기화 전 보유 영지 기준으로 1회 정산 (새 주차 첫 진입 때 정확히 1회 · 멱등) ──
    if territory_reset_on and _settle_territory_weekly_if_needed(db, wk, now):
        changed = True
    # ── ② 주간 점수 · (2027-W01부터) 영지 점령 초기화 ──
    for p in player_values(db):
        if p.get("week_key") != wk:
            p["week_key"] = wk
            p["week_score"] = 0
            changed = True
        twk = p.get("territory_week_key") or "2026-W52"
        if twk != wk:
            if territory_reset_on and p.get("territories"):
                p["territories"] = {}
            p["territory_week_key"] = wk
            changed = True
    # ── ③ 영지 초기화 등으로 은닉처가 사라졌으면 조용히 재배치 (소문 없음) ──
    if seal is not None and _seal_relocate_if_needed(db, seal):
        changed = True
    return changed


def add_week_score(player: dict, key: str, now: int) -> int:
    pts = MISSION_POINTS.get(key, 0)
    if player.get("week_key") != kst_week_key(now):
        player["week_key"] = kst_week_key(now)
        player["week_score"] = 0
    player["week_score"] = int(player.get("week_score", 0)) + pts
    return pts


def add_week_score_for(db: dict, name: str, key: str, now: int) -> int:
    """이름으로 플레이어를 찾아 점수 부여 (랭킹·테스트 편의)"""
    for p in player_values(db):
        if p.get("name") == name:
            return add_week_score(p, key, now)
    return 0


# ──────────────────────────────────────────────────────────────────────────────
# 4. 게임 규칙 함수 (검 · 영지 · 보급 · 약탈 · 전쟁 · 전투력)
# ──────────────────────────────────────────────────────────────────────────────
def enhance_cost(level: int) -> int:
    """현재 level(+0강=0)에서 다음 단계로 갈 때의 비용. 만 원 단위 반올림, +19→+20강 정확히 400만 골드."""
    level = max(0, int(level))
    if level >= MAX_ENHANCE_LEVEL - 1:
        return ENHANCE_COST_CAP
    raw = ENHANCE_COST_BASE * (ENHANCE_COST_RATE ** level)
    rounded = int(round(raw, -4))
    return max(ENHANCE_COST_BASE, min(ENHANCE_COST_CAP, rounded))


def enhance_rates(level: int):
    """(성공%, 유지%, 파괴%) — 실패 하락 없음"""
    return ENHANCE_TABLE[max(0, min(MAX_ENHANCE_LEVEL - 1, int(level)))]


def resolve_enhance(level: int, roll: float | None = None):
    """roll: 0 이상 100 미만. 반환: 'success' | 'keep' | 'destroy'"""
    if roll is None:
        roll = _rng() * 100.0
    success, keep, _destroy = enhance_rates(level)
    if roll < success:
        return "success"
    if roll < success + keep:
        return "keep"
    return "destroy"


def sell_price(tier: int, level: int) -> int:
    """검 판매가: [v2.10.1] 1티어 20강 4억 골드, 2티어는 ×2.5(기본값 → 20강 10억)"""
    level = int(level)
    if level <= 0:
        return 0
    base = SELL_PRICES.get(min(level, MAX_ENHANCE_LEVEL), 0)
    if int(tier) >= 2:
        return int(base * TIER2_SELL_MULT)
    return base


def weapon_skill_info(weapon_name: str = "", tier: int = 1) -> dict:
    """[v1.8.0] 무기 계열별 전용 스킬 정보 — 1티어 원형/2티어 신병기 모두 해석. {base, skill_name, color, desc, is_t2}."""
    name = str(weapon_name or "")
    is_t2 = False
    base = name
    if name in TIER2_TO_T1_WEAPON:
        base = TIER2_TO_T1_WEAPON[name]
        is_t2 = True
    if _safe_int(tier, 1) >= 2:
        is_t2 = True
    sk = WEAPON_SKILLS.get(base)
    if not sk:
        return {"base": "", "skill_name": "", "color": "#94a3b8", "desc": "", "is_t2": is_t2}
    return {
        "base": base,
        "skill_name": sk["skill"],
        "color": sk["color"],
        "desc": sk["t2_desc"] if is_t2 else sk["desc"],
        "is_t2": is_t2,
    }


def player_weapon_skill(player: dict) -> dict:
    """플레이어 현재 검의 무기 스킬 정보 + 강화 단계 위력 배지 + 전속 병기 공명 여부."""
    tier = int(player.get("tier", 1) or 1)
    info = weapon_skill_info(_weapon_name(player), tier)
    scale, badge = weapon_skill_scale(int(player.get("enhance_level", 0) or 0), tier)
    info["scale"] = scale
    info["badge"] = badge
    info["scale_label"] = f"[{badge} ×{scale:g}]" if info.get("skill_name") else ""
    gname = active_general_name(player)
    info["resonance"] = bool(gname and weapon_resonates(player, gname))
    return info


def general_effects(gen_name: str) -> dict:
    if not gen_name:
        return {}
    return GENERALS.get(gen_name, {}).get("fx", {}) or {}


def active_general_name(player: dict) -> str:
    """장착 중인 대표 장군 이름 — 보유하지 않았거나 잘못된 값이면 ""."""
    ag = player.get("active_general") if isinstance(player, dict) else ""
    gens = player.get("generals") if isinstance(player, dict) else None
    if isinstance(ag, str) and ag in GENERALS and isinstance(gens, dict) and ag in gens:
        return ag
    return ""


def weapon_resonates(player: dict, gen_name: str) -> bool:
    """전속 병기 공명 — 장군이 아끼는 병기(1티어 원형 또는 2티어 신병기)를 장착 중인가."""
    g = GENERALS.get(gen_name or "")
    if not g:
        return False
    fav = g.get("favored", "")
    w = _weapon_name(player or {})
    if int((player or {}).get("tier", 1) or 1) >= 2:
        return w == TIER2_WEAPON_MAP.get(fav)
    return w == fav


def general_reserve_names(player: dict) -> list:
    """[v2.7.0] 보유 중첩 장군 — 대표 장군을 제외한 나머지 보유 장군(명장 22인에 있는 이름만).
    대표 장군이 없으면(장군 0명·잘못된 active_general) 빈 목록 → 기존 전투력·천하비무 100% 보존."""
    if not isinstance(player, dict):
        return []
    ag = active_general_name(player)
    if not ag:
        return []
    gens = player.get("generals") or {}
    if not isinstance(gens, dict):
        return []
    return [gname for gname in gens if gname in GENERALS and gname != ag]


def general_reserve_count(player: dict) -> int:
    """[v2.7.0] 보유 중첩 장군 수 (대표 장군 제외 · 대표가 없으면 0)."""
    return len(general_reserve_names(player))


def _general_owned_mult(st) -> float:
    """장군 개인 배수 — 레벨(1+0.05×(Lv-1)) × 돌파(1+0.12×돌). 공명·고유 스킬 제외."""
    st = st if isinstance(st, dict) else {}
    stars = max(0, min(GENERAL_STAR_MAX, _safe_int(st.get("stars", 0), 0)))
    level = max(1, min(GENERAL_LEVEL_MAX, _safe_int(st.get("level", 1), 1)))
    return (1.0 + (level - 1) * GENERAL_LEVEL_BONUS) * (1.0 + stars * GENERAL_STAR_BONUS)


def general_reserve_power_bonus(player: dict) -> int:
    """[v2.7.0] 보유 중첩 장군 전투력 — 대표 외 보유 장군 각 '등급 기본 × 레벨 × 돌파'의 20%.
    공명·관우 검 강화(+35%)·고유 스킬은 대표 장군 전용(중첩 제외, 중복 폭주 방지).
    대표 장군이 없으면 0(기존과 동일) · 부동소수 합산 후 1회 반올림."""
    names = general_reserve_names(player)
    if not names:
        return 0
    gens = player.get("generals") or {}
    total = 0.0
    for gname in names:
        info = GENERAL_GRADE_INFO[GENERALS[gname]["grade"]]
        total += info["power"] * _general_owned_mult(gens.get(gname)) * GENERAL_RESERVE_STACK_RATE
    return int(round(total))


def general_reserve_troop_equiv(player: dict) -> int:
    """[v2.7.0] 보유 중첩 장군 체감 병력 — calc_power 기준 1명 = 10 전투력. 중첩이 없으면 0."""
    bonus = general_reserve_power_bonus(player)
    return int(round(bonus / 10.0)) if bonus > 0 else 0


def general_reserve_duel_bonus(player: dict) -> dict:
    """[v2.7.0] 천하비무 보유 중첩 보정 — 대표 외 보유 장군 각 등급 hp/atk/def × 레벨 × 돌파의 20% (부동소수 합산).
    atk_pct/def_pct 버프·공명·치명타·고유 스킬·1회성 효과는 대표 장군 전용(중첩 제외). 대표 장군이 없으면 0."""
    out = {"hp": 0.0, "atk": 0.0, "def": 0.0}
    names = general_reserve_names(player)
    if not names:
        return out
    gens = player.get("generals") or {}
    for gname in names:
        info = GENERAL_GRADE_INFO[GENERALS[gname]["grade"]]
        mult = _general_owned_mult(gens.get(gname)) * GENERAL_RESERVE_STACK_RATE
        out["hp"] += info["hp"] * mult
        out["atk"] += info["atk"] * mult
        out["def"] += info["def"] * mult
    return out


def general_power_bonus(player: dict) -> int:
    """전투력 보너스 — 대표 장군이 없으면 0(기존 13명 전투력 100% 보존).
    [v2.7.0] 대표 장군 100%: 등급 기본(천하무쌍 5000 / 일품 3000 / 절세 2000 / 선봉 1200) × 레벨(1+0.05×(Lv-1))
      × 돌파(1+0.12×돌) × 공명(×1.15) × 관우 검 강화(+35%) + 나머지 보유 장군 각 20%(general_reserve_power_bonus).
    1명(대표만)이면 기존과 100% 동일."""
    gname = active_general_name(player)
    if not gname:
        return 0
    st = (player.get("generals") or {}).get(gname) or {}
    info = GENERAL_GRADE_INFO[GENERALS[gname]["grade"]]
    stars, level, _xp = _general_owned_stats(player, gname)
    mult = (1.0 + (level - 1) * GENERAL_LEVEL_BONUS) * (1.0 + stars * GENERAL_STAR_BONUS)
    if weapon_resonates(player, gname):
        mult *= GENERAL_RESONANCE_MULT
    fx = general_effects(gname)
    if fx.get("sword_power_pct"):
        mult *= 1.0 + float(fx["sword_power_pct"]) / 100.0
    return int(round(info["power"] * mult)) + general_reserve_power_bonus(player)


def general_troop_equiv(player: dict) -> int:
    """체감 병력 환산 — calc_power 기준 1명 = 10 전투력에 정확히 1:1 대응. 장군 없으면 0."""
    bonus = general_power_bonus(player)
    return int(round(bonus / 10.0)) if bonus > 0 else 0


def general_matchup_bonus(attacker: dict, defender: dict, mode: str = "contest") -> float:
    """장군 대결 보정(%p, ±15.0 상한) — 양측 모두 대표 장군이 없으면 0.0(기존 규칙 100% 동일).
    [v1.9.0] 전투력 차이 비율 ×30(±15%p, 병종 삼각상성 ±10%p보다 무겁게 체감) + 지휘 스킬(영지쟁탈/전쟁 +2%p, 조인 수비 보정 -2%p)."""
    ag = active_general_name(attacker)
    dg = active_general_name(defender)
    if not ag and not dg:
        return 0.0
    ap = general_power_bonus(attacker)
    dp = general_power_bonus(defender)
    total = ap + dp
    base = ((ap - dp) / total * 30.0) if total > 0 else 0.0
    afx = general_effects(ag)
    dfx = general_effects(dg)
    extra = float(afx.get(mode + "_bonus", 0.0) or 0.0) - float(dfx.get("defense_bonus", 0.0) or 0.0)
    return round(max(-15.0, min(15.0, base + extra)), 1)


def general_battle_line(player: dict, label: str = "대표 장군") -> str:
    """전쟁·영지쟁탈 출력용 장군 체감 한 줄 — 대표 장군이 없으면 빈 문자열."""
    gname = active_general_name(player)
    if not gname:
        return ""
    st = (player.get("generals") or {}).get(gname) or {}
    g = GENERALS[gname]
    bonus = general_power_bonus(player)
    equiv = general_troop_equiv(player)
    lv = _safe_int(st.get("level", 1), 1)
    stars = _safe_int(st.get("stars", 0), 0)
    res = " ⭐공명" if weapon_resonates(player, gname) else ""
    line = f"• {label} [{g['grade']}] {gname} Lv.{lv} +{stars}돌{res} — 전투력 +{bonus:,} (병력 +{equiv}명 체감!)"
    rcount = general_reserve_count(player)
    if rcount > 0:
        # [v2.7.0] 보유 중첩 장군 1명 이상일 때만 덧붙임 (0명이면 기존 문자열 100% 동일)
        line += f" (보유 중첩 +{rcount}명 +{general_reserve_power_bonus(player):,})"
    return line


def calc_power(player: dict) -> int:
    """전투력 — 난수 없이 항상 일정(턴 57: 전투력 일정 유지, 전쟁 승패에는 미반영).
    [v1.8.0] 대표 장군이 있으면 장군 전투력 보너스를 더해 체감 병력이 늘어난 것처럼 느껴진다 (없으면 0 → 기존과 동일)."""
    sword_bonus = int(player.get("enhance_level", 0) or 0) * (15 if int(player.get("tier", 1) or 1) == 1 else 25)
    terr_bonus = sum(int(lv) * 25 for lv in (player.get("territories") or {}).values())
    gen_bonus = general_power_bonus(player)
    return int(player.get("troops", 0) or 0) * 10 + sword_bonus + terr_bonus + gen_bonus


def war_win_chance(attacker_troops: int, defender_troops: int) -> float:
    """
    전쟁 승률 (DEFAULT — 전투력·강화·티어·영지강화 일절 미반영).
    오직 양측 '출병 병력'만으로 결정: 동률 50%, 최대 20%~80% 범위.
    """
    a = max(0, int(attacker_troops))
    d = max(0, int(defender_troops))
    total = a + d
    if total <= 0:
        return 0.5
    diff = (a - d) / total
    return round(max(0.2, min(0.8, 0.5 + diff * 0.3)), 4)


# ── [v1.7.0] 병종 분배·삼각상성 헬퍼 ─────────────────────────────────────────
def sync_troops_total(player: dict) -> int:
    """창병+방패병+궁수+미배치 합을 총병력(player['troops'])으로 동기화 (음수 불가)."""
    total = 0
    for key in TROOP_CLASS_KEYS:
        v = max(0, _safe_int(player.get(key, 0), 0))
        player[key] = v
        total += v
    player["troops"] = total
    return total


def _has_troop_class_fields(player: dict) -> bool:
    return any(k in player for k in TROOP_CLASS_KEYS)


def troop_counts(player: dict) -> dict:
    """{'창병','방패병','궁수','미배치'} 개수. v1.7.0 이전 형식(병종 칸 없음)은 모두 창병으로 간주."""
    if not _has_troop_class_fields(player):
        return {"창병": max(0, _safe_int(player.get("troops", 0), 0)), "방패병": 0, "궁수": 0, TROOP_RESERVE_LABEL: 0}
    out = {cls: max(0, _safe_int(player.get(field, 0), 0)) for cls, field in TROOP_CLASS_FIELDS.items()}
    out[TROOP_RESERVE_LABEL] = max(0, _safe_int(player.get("troops_reserve", 0), 0))
    return out


def deployed_troops(player: dict) -> int:
    c = troop_counts(player)
    return c["창병"] + c["방패병"] + c["궁수"]


def primary_troop_class(player: dict):
    """배치 병력 최다 병종 (동률이면 창병 → 방패병 → 궁수 순). 배치 병력이 없으면 None."""
    c = troop_counts(player)
    best, best_n = None, 0
    for cls in TROOP_CLASS_ORDER:
        if c[cls] > best_n:
            best, best_n = cls, c[cls]
    return best


def troop_breakdown_text(player: dict) -> str:
    c = troop_counts(player)
    return f"창병 {c['창병']:,} · 방패병 {c['방패병']:,} · 궁수 {c['궁수']:,} · {TROOP_RESERVE_LABEL} {c[TROOP_RESERVE_LABEL]:,}"


def troop_matchup_bonus_pct(attacker: dict, defender: dict) -> float:
    """[v2.5.0] 병종 분배·삼각상성 제거 — 상성 보정은 항상 0.0%p.
    저장된 troops_spear/shield/archer/reserve 칸은 지우지 않고 그대로 보존만 한다."""
    return 0.0


def troop_matchup_line(attacker: dict, defender: dict) -> str:
    """[v2.5.0] 병종 상성 문구 제거 — 항상 빈 문자열."""
    return ""


def war_attempts_used(player: dict, now: int) -> int:
    """최근 48시간 안의 전쟁 출전 기록만 남기고 개수 반환 (2일에 3회)"""
    times = [int(t) for t in player.get("war_times", []) if isinstance(t, (int, float))]
    times = [t for t in times if now - t < WAR_WINDOW_SECONDS]
    player["war_times"] = times
    return len(times)


def war_remaining(player: dict, now: int):
    """(남은 횟수, 다음 충전 시각 or None)"""
    used = war_attempts_used(player, now)
    remaining = max(0, WAR_MAX_PER_WINDOW - used)
    next_ts = None
    if remaining == 0 and player.get("war_times"):
        next_ts = min(player["war_times"]) + WAR_WINDOW_SECONDS
    return remaining, next_ts


def territory_supply_value(name: str, level: int) -> int:
    ter = TERRITORY_MAP.get(name)
    if not ter:
        return 0
    rank = ter["rank"]
    lv = max(1, int(level))
    return TERRITORY_SUPPLY_BASE[rank] + TERRITORY_SUPPLY_STEP[rank] * (lv - 1)


def supply_bonus(player: dict) -> int:
    return sum(territory_supply_value(n, lv) for n, lv in player.get("territories", {}).items())


# ── [v2.10.0] 🏆 주간 개인 순위 결산 · ⛰️🏘️🏰 영지 등급별 고유 버프 헬퍼 ──
def territory_weekly_rank_reward(rank: int) -> dict:
    """[v2.10.0] 주간 영지 개인 순위 보상 — 1/2/3/4~5/6위 이하."""
    try:
        r = int(rank)
    except Exception:
        r = 6
    if r <= 3:
        return TERRITORY_WEEKLY_RANK_REWARDS[r - 1]
    if r <= 5:
        return TERRITORY_WEEKLY_RANK_REWARDS[3]
    return TERRITORY_WEEKLY_RANK_REWARDS[4]


def faction_weekly_rank_reward(rank: int) -> dict:
    """[v2.10.0] 주간 3국 세력 순위 보상 — 1/2/3위."""
    try:
        r = int(rank)
    except Exception:
        r = 3
    r = max(1, min(len(FACTION_WEEKLY_RANK_REWARDS), r))
    return FACTION_WEEKLY_RANK_REWARDS[r - 1]


def territory_rank_counts(player) -> dict:
    """[v2.10.0] 보유 영지의 등급별 개수 — {"산": n, "일반영지": n, "궁": n} 알 수 없는 이름은 무시."""
    out = {"산": 0, "일반영지": 0, "궁": 0}
    ters = player.get("territories") if isinstance(player, dict) else None
    if isinstance(ters, dict):
        for name in ters:
            rank = (TERRITORY_MAP.get(name) or {}).get("rank")
            if rank in out:
                out[rank] += 1
    return out


def effective_ticket_food_cost(player) -> int:
    """[v2.10.0] ⛰️ 산 영지 할인이 적용된 '파방제작' 군량 — 산 1곳당 -10석 (최대 3곳 -30석 → 최저 70석)."""
    san = min(TERRITORY_SAN_TICKET_MAX_COUNT, territory_rank_counts(player)["산"])
    return max(TICKET_FOOD_COST - san * TERRITORY_SAN_TICKET_DISCOUNT, TERRITORY_SAN_TICKET_FLOOR)


def effective_stipend_per_hour(player) -> int:
    """[v2.10.0] 🏘️ 일반영지 할증이 적용된 '녹봉' 시간당 골드 — 일반영지 1곳당 +50만 G (최대 3곳 +150만 G/h)."""
    normal = min(TERRITORY_NORMAL_STIPEND_MAX_COUNT, territory_rank_counts(player)["일반영지"])
    return STIPEND_GOLD_PER_HOUR + normal * TERRITORY_NORMAL_STIPEND_BONUS


def territory_palace_enhance_bonus(player) -> float:
    """[v2.10.0] 🏰 궁 영지 '검강화' 성공률 보너스 %p — 궁 1곳당 +3.0%p (최대 2곳 +6.0%p)."""
    palace = min(TERRITORY_PALACE_MAX_COUNT, territory_rank_counts(player)["궁"])
    return float(palace) * TERRITORY_PALACE_ENHANCE_BONUS


def territory_econ_rate(player) -> float:
    """[v2.8.0] ⚒️ 영지 경제 버프 — 영지 1곳당 +2%, 최대 20%(영지 10곳에서 캡). 강화비 할인·판매가 보너스 공용."""
    ters = player.get("territories") if isinstance(player, dict) else None
    n = len(ters) if isinstance(ters, dict) else 0
    return min(TERRITORY_ECON_BUFF_CAP, n * TERRITORY_ENHANCE_DISCOUNT_STEP)


def territory_econ_pct(player) -> int:
    """[v2.8.0] 영지 경제 버프 % 정수 (0~20)."""
    return int(round(territory_econ_rate(player) * 100.0))


def effective_enhance_cost(player, base_cost) -> int:
    """[v2.8.0] ⚒️ 영지 할인이 적용된 실제 검 강화 비용 — base_cost × (1 - 영지 버프), 최소 1(0이면 0)."""
    base_cost = max(0, _safe_int(base_cost, 0))
    if base_cost <= 0:
        return 0
    rate = territory_econ_rate(player)
    if rate <= 0:
        return base_cost
    return max(1, int(round(base_cost * (1.0 - rate))))


def effective_sell_price(player, base_price) -> int:
    """[v2.8.0] ⚒️ 영지 보너스가 적용된 판매가 — base_price × (1 + 영지 버프)."""
    base_price = max(0, _safe_int(base_price, 0))
    if base_price <= 0:
        return 0
    rate = territory_econ_rate(player)
    if rate <= 0:
        return base_price
    return int(round(base_price * (1.0 + rate)))


# ── v1.1.0 수급처 확장 헬퍼 (출석 · 의뢰 · 최초 파괴 방어/파괴방지권 · 토벌) ──
def attendance_reward(streak: int):
    """연속 출석 streak일차 보상 → (기본, 7일 달성 보너스, 합계).
    1일 1,000만 / 2일 1,300만 / 3일 1,600만 / 4일 1,900만 / 5일 2,200만 / 6일 2,500만 / 7일 이상 3,000만,
    streak가 7의 배수(7·14·21…)일 때마다 +5,000만 골드."""
    streak = max(1, int(streak))
    if streak >= ATTENDANCE_CAP_STREAK:
        base = ATTENDANCE_CAP_GOLD
    else:
        base = ATTENDANCE_BASE_GOLD + (streak - 1) * ATTENDANCE_STEP_GOLD
    bonus = ATTENDANCE_MILESTONE_BONUS if streak % ATTENDANCE_MILESTONE_EVERY == 0 else 0
    return base, bonus, base + bonus


def patrol_bonus_percent(territory_count: int) -> int:
    """의뢰 영지 보너스 % — 영지 1곳당 +10%p, 최대 +100% (영지 10곳)."""
    return min(max(int(territory_count), 0) * PATROL_TERRITORY_BONUS_STEP, PATROL_TERRITORY_BONUS_CAP)


def patrol_bonus_gold(base_gold: int, territory_count: int) -> int:
    """의뢰 영지 보너스 골드 (정수 연산 · 기본 100만 단위라 딱 떨어짐)."""
    return int(base_gold) * patrol_bonus_percent(territory_count) // 100


def commission_consolation(reward: int) -> int:
    """의뢰 실패 위로금 — 기본 보상의 20%, 최소 200만 G."""
    return max(COMMISSION_CONSOLATION_MIN, int(reward) * COMMISSION_CONSOLATION_RATE // 100)


# ── v1.2.0 군량(둔전)·현철(채굴·대장간) 헬퍼 ──
def _extra_food_used_today(player: dict, date_key: str, used_key: str, now: int) -> int:
    """오늘(KST) '군량 의뢰'/'군량 토벌'로 추가한 횟수 (날짜가 다르면 0, 읽기 전용)."""
    if player.get(date_key) != today_kst(now):
        return 0
    return max(0, _safe_int(player.get(used_key, 0), 0))


def commission_daily_limit(player: dict, now: int) -> int:
    """오늘 의뢰 한도 = 기본 3회 + '군량 의뢰' 추가분(최대 2회)."""
    return DAILY_PATROL_LIMIT + _extra_food_used_today(
        player, "food_extra_commission_date", "food_extra_commission_used", now
    )


def raid_daily_limit(player: dict, now: int) -> int:
    """오늘 토벌 한도 = 기본 1회 + '군량 토벌' 추가분(최대 1회)."""
    return DAILY_RAID_LIMIT + _extra_food_used_today(
        player, "food_extra_raid_date", "food_extra_raid_used", now
    )


def farm_remaining_today(player: dict, now: int) -> int:
    """오늘 남은 둔전 횟수 (읽기 전용 · 서량 준마 장착 시 +1/+2회)."""
    used = _safe_int(player.get("farm_count", 0), 0) if player.get("farm_date") == today_kst(now) else 0
    return max(0, farm_daily_limit(player) - used)


def mine_remaining_today(player: dict, now: int) -> int:
    """오늘 남은 채굴 횟수 (읽기 전용)."""
    used = _safe_int(player.get("mine_count", 0), 0) if player.get("mine_date") == today_kst(now) else 0
    return max(0, MINE_DAILY_LIMIT - used)


def territory_food_bonus_breakdown(player: dict):
    """보유 영지별 군량(둔전) 보너스 — [(영지명, 보너스), ...] 높은 순(동률은 영지 목록 순)."""
    owned = player.get("territories") or {}
    order = {n: i for i, n in enumerate(TERRITORY_NAMES)}
    items = [
        (name, int(TERRITORY_FOOD_BONUS.get(name, TERRITORY_FOOD_BONUS_FALLBACK)))
        for name in owned
    ]
    items.sort(key=lambda x: (-x[1], order.get(x[0], 999), x[0]))
    return items


def territory_food_bonus(player: dict):
    """(상한 적용 총합, 상한 전 합계, [(영지명, 보너스), ...])."""
    breakdown = territory_food_bonus_breakdown(player)
    raw = sum(b for _, b in breakdown)
    return min(raw, FOOD_TERRITORY_BONUS_CAP), raw, breakdown


def territory_food_bonus_text(breakdown, shown: int = 3) -> str:
    """'형주 +15, 태항산 +3, 외 1곳' — 영지가 많아도 짧게 유지 (카카오 1,000자 제한 대비)."""
    if not breakdown:
        return "없음 (보유 영지 없음)"
    parts = [f"{n} +{b}" for n, b in breakdown[:shown]]
    if len(breakdown) > shown:
        parts.append(f"외 {len(breakdown) - shown}곳")
    return ", ".join(parts)


def has_mountain_territory(player: dict) -> bool:
    """산(rank == '산') 영지 1곳 이상 보유 여부 — 채굴 현철 +1 보너스."""
    return any(
        (TERRITORY_MAP.get(name) or {}).get("rank") == "산"
        for name in (player.get("territories") or {})
    )


def whetstone_rates(level: int, active: bool = True):
    """숫돌 연마 효과(+3.0%p) 적용 확률 — 유지 확률에서 먼저 차감, 남으면 파괴 확률에서 차감(파괴는 늘지 않음).
    반환: (성공, 유지, 파괴, 적용여부). +0강/최고 경지/비활성은 원래 확률 그대로."""
    s, k, d = enhance_rates(level)
    if not active or not (0 < int(level) < MAX_ENHANCE_LEVEL):
        return s, k, d, False
    add = min(WHETSTONE_BONUS, k)
    s2 = s + add
    k2 = k - add
    rem = WHETSTONE_BONUS - add
    d2 = d - min(rem, d) if rem > 0 else d
    return s2, max(0.0, k2), max(0.0, d2), True


def _add_success_bonus(s: float, k: float, d: float, bonus: float):
    """[v2.10.0] 성공률 +bonus%p — 유지에서 먼저 차감, 부족하면 파괴에서 차감(원래 파괴 0%면 0% 유지).
    합계 100.0 유지 · 0 <= s,k,d <= 100 · 남는 몫은 적용하지 않는다. 반환: (s, k, d, 실제 적용 %p)."""
    s, k, d = float(s), float(k), float(d)
    if bonus <= 0:
        return s, k, d, 0.0
    cut_k = min(float(bonus), k)
    add = cut_k
    k -= cut_k
    rem = float(bonus) - cut_k
    if rem > 0 and d > 0:
        cut_d = min(rem, d)
        add += cut_d
        d -= cut_d
    s = min(100.0, s + add)
    if abs(s + k + d - 100.0) > 1e-9:
        # 부동소수 잔차 보정 — 원래 합계 100.0에서 뺀 만큼만 더했으므로 차이는 반올림 오차뿐
        pass
    return round(s, 4), round(k, 4), round(d, 4), round(add, 4)


def effective_enhance_rates(player, level: int):
    """[v2.10.0] 🏰 궁 영지 버프 + 숫돌 연마를 모두 반영한 검강화 확률 — (성공, 유지, 파괴, 숫돌적용, 궁보너스적용 %p).
    · 숫돌(+3.0%p) → 궁(+3.0%p per 궁, 최대 +6.0%p) 순으로 유지에서 먼저 차감, 부족하면 파괴에서 차감.
    · +0~+9강은 원래 파괴 0% 그대로 유지(단, +0강은 유지 0%라 보너스 미적용) · 합계 정확히 100.0%."""
    s, k, d = enhance_rates(level)
    ws_on = float(player.get("whetstone_bonus", 0.0) or 0.0) > 0 if isinstance(player, dict) else False
    s2, k2, d2, ws_applied = whetstone_rates(level, ws_on)
    palace_bonus = territory_palace_enhance_bonus(player) if isinstance(player, dict) else 0.0
    palace_applied = 0.0
    if palace_bonus > 0 and 0 < int(level) < MAX_ENHANCE_LEVEL:
        s3, k3, d3, palace_applied = _add_success_bonus(s2, k2, d2, palace_bonus)
    else:
        s3, k3, d3 = s2, k2, d2
    return s3, k3, d3, bool(ws_applied), float(palace_applied)


def resolve_enhance_rates(success: float, keep: float, roll: float | None = None):
    """주어진 (성공%, 유지%)로 판정 — 숫돌 효과가 적용된 확률용. 'success' | 'keep' | 'destroy'."""
    if roll is None:
        roll = _rng() * 100.0
    if roll < success:
        return "success"
    if roll < success + keep:
        return "keep"
    return "destroy"


def protect_threshold(player: dict):
    """파괴방지권 자동 보호 기준 강화 수치. 'off'(수동)면 None. 'all'(켬)은 +10강~ (= 파괴 확률이 생기는 전 구간)."""
    mode = str(player.get("protect_mode", PROTECT_DEFAULT_MODE) or PROTECT_DEFAULT_MODE)
    if mode == "off":
        return None
    if mode in ("10", "15", "18", "19"):
        return int(mode)
    if mode == "all":
        return 10  # +0~+9강은 파괴 확률 0%라 어차피 파괴 판정이 나오지 않는다
    return None


def protect_mode_label(player: dict) -> str:
    """파방 모드 표시 문자열 — '수동 (파방강화)' / '+18강~ 자동' / '전체 자동'."""
    mode = str(player.get("protect_mode", PROTECT_DEFAULT_MODE) or PROTECT_DEFAULT_MODE)
    if mode == "all":
        return "전체 자동"
    if mode in ("10", "15", "18", "19"):
        return f"+{mode}강~ 자동"
    return "수동 (파방강화)"


def protection_summary(player: dict) -> str:
    """내정보·검강화 응답용 한 줄 요약."""
    tickets = int(player.get("protect_tickets", 0) or 0)
    shield_txt = "보유" if player.get("first_destroy_shield", True) else "사용 완료"
    return f"파괴방지권 {tickets}장 · 파방: {protect_mode_label(player)} · 최초 파괴 방어: {shield_txt}"


def can_manual_protect(player: dict) -> bool:
    """'파방강화'로 지킬 수 있는 수단(최초 파괴 방어 또는 파괴방지권)이 하나라도 있는가."""
    return bool(player.get("first_destroy_shield", True)) or int(player.get("protect_tickets", 0) or 0) > 0


def enhance_quick_replies(player: dict) -> list:
    """검강화·파방강화 응답용 퀵리플라이.
    +10강 이상(파괴 확률 > 0%)이고 방어 수단(최초 파괴 방어/파괴방지권)이 있으면
    '검강화' 바로 오른쪽에 '파방강화'를 노출한다 (카카오 한도 10개 유지)."""
    base = default_quick_replies()
    lv = int(player.get("enhance_level", 0) or 0)
    if 10 <= lv < MAX_ENHANCE_LEVEL and can_manual_protect(player):
        return (base[:2] + [qr("파방강화")] + base[2:])[:10]
    return base


# ──────────────────────────────────────────────────────────────────────────────
# [v2.6.0] 🐴 명마 10필 헬퍼 — 1필 1버프 · 장착 중인 명마일 때만 적용
# ──────────────────────────────────────────────────────────────────────────────
def _round_man_won(value) -> int:
    """만 원(1만 G) 단위 반올림."""
    return max(0, (int(value) + 5_000) // 10_000 * 10_000)


def horse_image_url(key: str) -> str:
    """[v2.6.0] 명마 유화 카드 URL — HORSE_ART_KEYS 화이트리스트 키 + https 베이스일 때만(아니면 '' → 2461 방지)."""
    if key not in HORSE_ART_KEYS:
        return ""
    base = get_base_url()
    if not base.startswith("https://"):
        return ""
    return f"{base}/img/horse/{key}.jpg"


def horse_lv(player: dict, name: str) -> int:
    """보유 명마의 돌파 수치(0~5). 미보유면 0."""
    h = (player.get("horses") or {}).get(name) if isinstance(player, dict) else None
    if isinstance(h, dict) and name in HORSES:
        return max(0, min(HORSE_MAX_BREAKTHROUGH, _safe_int(h.get("lv", 0), 0)))
    return 0


def active_horse_name(player: dict) -> str:
    """장착 중인 명마 이름 — 보유한 명마일 때만 인정(없으면 '')."""
    name = player.get("active_horse") if isinstance(player, dict) else ""
    if isinstance(name, str) and name in HORSES and name in (player.get("horses") or {}):
        return name
    return ""


def horse_equipped_lv(player: dict, name: str) -> int:
    """장착 중인 명마가 name 이면 돌파 수치(0~5), 아니면 -1(미장착)."""
    return horse_lv(player, name) if active_horse_name(player) == name else -1


def horse_buff_line(name: str, lv: int = 0) -> str:
    """명마 1개 버프를 현재 돌파(+lv돌) 수치로 표기."""
    lv = max(0, min(HORSE_MAX_BREAKTHROUGH, _safe_int(lv, 0)))
    if name == "적토마":
        return f"영지쟁탈 하루 +{2 if lv >= 3 else 1}회"
    if name == "적로":
        return f"검강화 파괴 시 {min(25, 15 + lv * 2)}% 기적 생환"
    if name == "절영":
        return f"영지쟁탈 패배 참전비 {min(75, 50 + lv * 5)}% 환급"
    if name == "조황비전":
        return f"출석 골드 +{min(50, 25 + lv * 5)}%"
    if name == "야조옥사자":
        return f"모병 비용 -{min(30, 15 + lv * 3)}%"
    if name == "오추마":
        extra = min(7, 2 + lv)
        return f"모병 병력 +{extra}명 (10→{10 + extra}명)"
    if name == "백룡구":
        return f"영지쟁탈 승률 +{min(9.0, 4.0 + lv):g}%p"
    if name == "서량 준마":
        return f"둔전 하루 +{2 if lv >= 3 else 1}회"
    if name == "강동 적마":
        return f"검 판매 +{min(18, 8 + lv * 2)}%"
    if name == "북방 철갑마":
        return f"내 영지 방어 시 상대 영지쟁탈 승률 -{min(10.0, 5.0 + lv):g}%p"
    return ""


def horse_contest_daily_bonus(player: dict) -> int:
    """적토마 — 영지쟁탈 하루 +1회 (+3돌 이상 +2회)."""
    lv = horse_equipped_lv(player, "적토마")
    return 0 if lv < 0 else (2 if lv >= 3 else 1)


def contest_daily_limit(player: dict) -> int:
    """오늘 영지쟁탈 한도 = 기본 5회 + 적토마(+1/+2회)."""
    return DAILY_CONTEST_LIMIT + horse_contest_daily_bonus(player)


def horse_farm_daily_bonus(player: dict) -> int:
    """서량 준마 — 둔전 하루 +1회 (+3돌 이상 +2회)."""
    lv = horse_equipped_lv(player, "서량 준마")
    return 0 if lv < 0 else (2 if lv >= 3 else 1)


def farm_daily_limit(player: dict) -> int:
    """오늘 둔전 한도 = 기본 3회 + 서량 준마(+1/+2회)."""
    return FOOD_FARM_DAILY_LIMIT + horse_farm_daily_bonus(player)


def horse_dilu_save_rate(player: dict) -> float:
    """적로 — 검강화 '파괴' 판정 시 기적 생환 확률 % (15% + 2%p×돌파, 상한 25%)."""
    lv = horse_equipped_lv(player, "적로")
    return 0.0 if lv < 0 else float(min(25, 15 + lv * 2))


def horse_jueying_refund_pct(player: dict) -> int:
    """절영 — 영지쟁탈 패배 시 참전비 환급 % (50% + 5%p×돌파, 상한 75%)."""
    lv = horse_equipped_lv(player, "절영")
    return 0 if lv < 0 else min(75, 50 + lv * 5)


def horse_zhua_attendance_pct(player: dict) -> int:
    """조황비전 — 출석 기본 골드 +% (25% + 5%p×돌파, 상한 50%)."""
    lv = horse_equipped_lv(player, "조황비전")
    return 0 if lv < 0 else min(50, 25 + lv * 5)


def horse_yezhao_draft_discount_pct(player: dict) -> int:
    """야조옥사자 — 모병 비용 -% (15% + 3%p×돌파, 상한 30%)."""
    lv = horse_equipped_lv(player, "야조옥사자")
    return 0 if lv < 0 else min(30, 15 + lv * 3)


def horse_wuzhui_draft_extra(player: dict) -> int:
    """오추마 — 모병 묶음(10명)당 추가 병력 (+2명=12명, +1명×돌파, 상한 +7명)."""
    lv = horse_equipped_lv(player, "오추마")
    return 0 if lv < 0 else min(7, 2 + lv)


def horse_bailong_win_bonus(player: dict) -> float:
    """백룡구 — 영지쟁탈 승률 +%p (4.0 + 1.0×돌파, 상한 9.0)."""
    lv = horse_equipped_lv(player, "백룡구")
    return 0.0 if lv < 0 else min(9.0, 4.0 + lv * 1.0)


def horse_ironhorse_defense_malus(player: dict) -> float:
    """북방 철갑마 — 방어 시 상대(공격자) 승률 -%p (5.0 + 1.0×돌파, 상한 10.0)."""
    lv = horse_equipped_lv(player, "북방 철갑마")
    return 0.0 if lv < 0 else min(10.0, 5.0 + lv * 1.0)


def horse_jiangdong_sell_pct(player: dict) -> int:
    """강동 적마 — 검 판매 +% (8% + 2%p×돌파, 상한 18%)."""
    lv = horse_equipped_lv(player, "강동 적마")
    return 0 if lv < 0 else min(18, 8 + lv * 2)


def _roll_horse_name() -> str:
    """[v2.6.0] 명마 등급 확률(천하명마 3% / 일품 명마 15% / 준마 32% / 전마 50%)로 등급을 뽑고 그 등급에서 한 필을 고른다."""
    roll = _rng() * 100.0
    acc = 0.0
    grade = HORSE_GRADE_ORDER[-1]
    for g in HORSE_GRADE_ORDER:
        acc += HORSE_GRADE_RATES[g]
        if roll < acc:
            grade = g
            break
    pool = [n for n in HORSE_ORDER if HORSES[n]["grade"] == grade]
    idx = int(_rng() * len(pool)) % len(pool)
    return pool[idx]


def _horse_owned_names(player: dict) -> list:
    """보유 명마 이름 목록 — HORSE_ORDER 순서(명마·장착 번호의 기준)."""
    owned = player.get("horses") if isinstance(player.get("horses"), dict) else {}
    return [n for n in HORSE_ORDER if n in owned]


def _horse_quick_replies(player: dict) -> list:
    """명마 응답용 퀵리플라이 — 보유 명마 장착 바로가기 + '명마'·'명마 소환'·'내정보' (최대 10)."""
    out = [qr(f"명마 장착 {n}") for n in _horse_owned_names(player)][:6]
    out.append(qr("명마"))
    out.append(qr("명마 소환"))
    if len(out) < 10:
        out.append(qr("내정보"))
    if len(out) < 10:
        out.append(qr("군량"))
    return out[:10]


def _cmd_horse(db, player, now):
    """[v2.6.0] '명마' · '마구간' · '말' · '내 명마' · '명마목록' — 장착 명마(전용 유화 카드) · 버프 · 돌파 · 오늘 소환 횟수 · 보유 목록."""
    owned = player.get("horses") if isinstance(player.get("horses"), dict) else {}
    owned_names = _horse_owned_names(player)
    active = active_horse_name(player)
    qrs = _horse_quick_replies(player)
    today = today_kst(now)
    used = _safe_int(player.get("horse_count", 0), 0) if player.get("horse_date") == today else 0
    left = max(0, HORSE_SUMMON_DAILY_LIMIT - used)
    food = max(0, _safe_int(player.get("food", 0), 0))
    lines = ["🐎 [마구간 — 주군의 명마]"]
    if active:
        h = HORSES[active]
        lv = horse_lv(player, active)
        lines.append(f"• 장착 명마: {HORSE_GRADE_ICONS.get(h['grade'], '')} [{h['grade']}] {active} +{lv}돌")
        lines.append(f"• 버프: {horse_buff_line(active, lv)} · {h['scale']}")
        lines.append(f"• {h['lore']}")
    else:
        lines.append("• 아직 장착한 명마가 없습니다 — '명마 소환'(군량 30석)으로 천하의 명마를 부르십시오. 첫 명마는 자동으로 장착됩니다.")
    lines.append(f"• 보유 군량: {food:,}석 · 오늘 남은 소환: {left}/{HORSE_SUMMON_DAILY_LIMIT}회 (KST 자정 초기화)")
    lines.append("")
    if owned_names:
        lines.append("── 보유 명마 ──")
        for i, name in enumerate(owned_names, start=1):
            lv = horse_lv(player, name)
            mark = " 👈장착" if name == active else ""
            lines.append(f"{i}. [{HORSES[name]['grade']}] {name} +{lv}돌 — {horse_buff_line(name, lv)}{mark}")
        lines.append("• 장착: '명마 장착 <이름|번호>' (예: '명마 장착 1' 또는 '명마 장착 적토마')")
        lines.append("• 중복 소환 = 자동 돌파(+1돌, 최대 +5돌 · +5돌 중복은 군량 10석 환급)")
    else:
        lines.append("── 소환 확률 ──")
        lines.append("• 🔥 천하명마 3% — 적토마")
        lines.append("• 🌟 일품 명마 15% — 적로·절영·조황비전·야조옥사자")
        lines.append("• ⚡ 준마 32% — 오추마·백룡구·서량 준마")
        lines.append("• 🐎 전마 50% — 강동 적마·북방 철갑마")
        lines.append(f"• 소환: '명마 소환' — 군량 {HORSE_SUMMON_FOOD_COST}석 · 하루 {HORSE_SUMMON_DAILY_LIMIT}회")
    text = "\n".join(lines)
    if len(text) > 1000:
        text = text[:999] + "…"
    if active:
        h = HORSES[active]
        lv = horse_lv(player, active)
        return kakao_card(
            title=f"🐎 [{h['grade']}] {active} +{lv}돌",
            description=_clip(f"{horse_buff_line(active, lv)} · {h['scale']}\n{h['lore']}\n보유 군량 {food:,}석 · 오늘 남은 소환 {left}/{HORSE_SUMMON_DAILY_LIMIT}회", 230),
            image_url=horse_image_url(h["key"]),
            intro_text=text,
            buttons=[btn("명마 소환", "명마 소환"), btn("내정보", "내정보")],
            quick_replies=qrs,
        )
    return kakao_text(text, qrs)


def _cmd_horse_summon(db, player, now):
    """[v2.6.0] '명마 소환' — 군량 30석 · 하루 10회(KST 자정) → 명마 1필. 중복은 자동 돌파(+5돌 중복은 군량 10석 환급)."""
    today = today_kst(now)
    used = _safe_int(player.get("horse_count", 0), 0) if player.get("horse_date") == today else 0
    left = max(0, HORSE_SUMMON_DAILY_LIMIT - used)
    food = max(0, _safe_int(player.get("food", 0), 0))
    qrs = _horse_quick_replies(player)
    if left <= 0:
        return kakao_text(
            f"⏳ 주군, 오늘의 명마 소환 {HORSE_SUMMON_DAILY_LIMIT}회를 모두 마치셨습니다. ({used}/{HORSE_SUMMON_DAILY_LIMIT}회)\n"
            f"• 자정(KST)이 지나면 다시 {HORSE_SUMMON_DAILY_LIMIT}회 소환하실 수 있습니다.\n"
            f"• 보유 군량: {food:,}석",
            qrs,
        )
    if food < HORSE_SUMMON_FOOD_COST:
        return kakao_text(
            f"💸 군량이 부족합니다 — 명마 소환에는 군량 {HORSE_SUMMON_FOOD_COST}석이 필요합니다. (보유 {food}석)\n"
            f"• '둔전'으로 군량을 수확하십시오. (하루 {farm_daily_limit(player)}회 · 0 G · KST 자정 초기화)\n"
            f"• 오늘 남은 소환: {left}/{HORSE_SUMMON_DAILY_LIMIT}회",
            qrs,
        )
    player["food"] = food - HORSE_SUMMON_FOOD_COST
    player["horse_date"] = today
    player["horse_count"] = used + 1
    name = _roll_horse_name()
    h = HORSES[name]
    horses = player.get("horses")
    if not isinstance(horses, dict):
        horses = {}
        player["horses"] = horses
    owned = horses.get(name)
    refunded = False
    if isinstance(owned, dict):
        cur = max(0, min(HORSE_MAX_BREAKTHROUGH, _safe_int(owned.get("lv", 0), 0)))
        if cur >= HORSE_MAX_BREAKTHROUGH:
            player["food"] = int(player.get("food", 0) or 0) + HORSE_DUP_REFUND_FOOD
            refunded = True
            status = f"+{HORSE_MAX_BREAKTHROUGH}돌 중복 — 군량 {HORSE_DUP_REFUND_FOOD}석 환급!"
            title = f"🐎 [{h['grade']}] {name} +{HORSE_MAX_BREAKTHROUGH}돌 중복"
        else:
            owned["lv"] = cur + 1
            status = f"💥 돌파! +{cur + 1}돌 달성 — 버프가 강해집니다."
            title = f"🐎 [{h['grade']}] {name} +{cur + 1}돌 돌파!"
    else:
        horses[name] = {"lv": 0}
        status = "✨ 신규 획득!"
        title = f"🐎 [{h['grade']}] {name} 획득!"
    if not active_horse_name(player):
        player["active_horse"] = name
        status += " 첫 명마 — 자동 장착!"
    lv_now = horse_lv(player, name)
    if name == "적토마":
        pname = str(player.get("name", "무명"))[:20]
        _arena_feed_push(db, "horse", f"🐎 [{pname}], 전설의 [적토마] 획득!", now)
    desc = _clip(
        f"{status}\n"
        f"버프: {horse_buff_line(name, lv_now)} · {h['scale']}\n"
        f"남은 군량 {int(player.get('food', 0) or 0):,}석 · 오늘 남은 소환 {max(0, left - 1)}/{HORSE_SUMMON_DAILY_LIMIT}회",
        230,
    )
    return kakao_card(
        title=_clip(title, 50),
        description=desc,
        image_url=horse_image_url(h["key"]),
        buttons=[btn("명마 소환", "명마 소환"), btn("명마", "명마")],
        quick_replies=_horse_quick_replies(player),
    )


def _cmd_horse_equip(db, player, now, arg: str):
    """[v2.6.0] '명마 장착 <이름|번호>' — 보유 명마를 장착(탑승). 이름은 공백 무시·부분 일치 1건 허용."""
    token = "".join(str(arg or "").split())
    owned_names = _horse_owned_names(player)
    if not owned_names:
        return kakao_text(
            "🐎 아직 보유한 명마가 없습니다. '명마 소환'(군량 30석)으로 첫 명마를 부르십시오.",
            _horse_quick_replies(player),
        )
    if not token:
        return _cmd_horse(db, player, now)
    target = None
    if token.isdigit():
        idx = int(token)
        if 1 <= idx <= len(owned_names):
            target = owned_names[idx - 1]
    else:
        for n in owned_names:
            if "".join(n.split()) == token:
                target = n
                break
        if target is None:
            hits = [n for n in owned_names if token in "".join(n.split())]
            if len(hits) == 1:
                target = hits[0]
    if target is None:
        listing = ", ".join(f"{i}. {n}" for i, n in enumerate(owned_names, start=1))
        return kakao_text(
            f"❌ '{str(arg or '').strip()}' — 보유한 명마를 찾지 못했습니다.\n• 보유 명마: {listing}\n• 장착: '명마 장착 <이름|번호>'",
            _horse_quick_replies(player),
        )
    player["active_horse"] = target
    h = HORSES[target]
    lv = horse_lv(player, target)
    text = (
        f"🐎 [{h['grade']}] {target} +{lv}돌 장착 완료!\n"
        f"• 버프: {horse_buff_line(target, lv)} · {h['scale']}\n"
        f"• 이제부터 이 버프가 적용됩니다.\n"
        f"• {h['lore']}"
    )
    return kakao_card(
        title=_clip(f"🐎 {target} 장착! +{lv}돌", 50),
        description=_clip(f"{horse_buff_line(target, lv)} · {h['scale']}\n{h['lore']}", 230),
        image_url=horse_image_url(h["key"]),
        intro_text=text,
        buttons=[btn("명마", "명마"), btn("내정보", "내정보")],
        quick_replies=_horse_quick_replies(player),
    )


def raid_win_chance(player: dict, tier: str) -> float:
    """토벌 승률(%) — calc_power(player)로 보정 후 티어별 상한/하한 클램프."""
    cfg = RAID_TIERS[tier]
    power = calc_power(player)
    raw = cfg["chance_base"] + power * cfg["chance_per_power"]
    return round(max(cfg["chance_min"], min(cfg["chance_max"], raw)), 1)


def route_label(route: dict) -> str:
    return f"{route['a']}↔{route['b']}"


def route_value(route: dict) -> int:
    """보급로 약탈 노획액 (DEFAULT): 800만 + 등급가중치 합 × 100만 → 1,000만~1,300만"""
    wa = RANK_ROUTE_WEIGHT[TERRITORY_MAP[route["a"]]["rank"]]
    wb = RANK_ROUTE_WEIGHT[TERRITORY_MAP[route["b"]]["rank"]]
    return PILLAGE_ROUTE_BASE + PILLAGE_ROUTE_RANK_BONUS * (wa + wb)


def supply_routes_for_territory(territory_name: str):
    return [r for r in SUPPLY_ROUTES if r["a"] == territory_name or r["b"] == territory_name]


def supply_routes_connected() -> bool:
    """보급로 연결망이 15개 영지를 모두 하나로 잇는지 (테스트·헬스체크용)"""
    if not SUPPLY_ROUTES:
        return False
    adj = {n: set() for n in TERRITORY_NAMES}
    for r in SUPPLY_ROUTES:
        if r["a"] in adj and r["b"] in adj:
            adj[r["a"]].add(r["b"])
            adj[r["b"]].add(r["a"])
    seen = set()
    queue = deque([TERRITORY_NAMES[0]])
    while queue:
        cur = queue.popleft()
        if cur in seen:
            continue
        seen.add(cur)
        queue.extend(adj[cur] - seen)
    return len(seen) == len(TERRITORY_NAMES)


def all_territory_owners(db: dict) -> dict:
    """{영지명: {'uid':..., 'name':..., 'faction':..., 'level':...}}"""
    owners = {}
    for uid, p in player_items(db):
        for t_name, lv in (p.get("territories") or {}).items():
            if t_name in TERRITORY_MAP:
                owners[t_name] = {
                    "uid": uid,
                    "name": p.get("name", "무명장주"),
                    "faction": p.get("faction", ""),
                    "level": int(lv),
                }
    return owners


def faction_totals(db: dict) -> dict:
    """세력별 현황 — 주군 수 · 주간 점수 · 보유 영지 수"""
    out = {f: {"players": 0, "score": 0, "territories": 0} for f in FACTIONS}
    for p in player_values(db):
        f = p.get("faction")
        if f not in out:
            continue
        out[f]["players"] += 1
        out[f]["score"] += int(p.get("week_score", 0) or 0)
        out[f]["territories"] += len(p.get("territories") or {})
    return out


# [v1.5.1] 이름 매칭 구분자 — 가운뎃점 종류와 공백·기호 제거용 문자
_NAME_SEP_CHARS = "·•ㆍ・"
_NAME_STRIP_CHARS = set("·•ㆍ・.-_")


def _normalize_name_compact(value) -> str:
    """[v1.5.1] 이름 비교용 압축형 — 공백과 가운뎃점·구분자를 모두 제거한다. ('왕항·형주' → '왕항형주')"""
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value if (not ch.isspace()) and ch not in _NAME_STRIP_CHARS)


def _base_name(value) -> str:
    """[v1.5.1] 구분자 앞의 짧은 이름 — '왕항·형주' → '왕항' (구분자가 없으면 전체 이름의 압축형)."""
    if not isinstance(value, str):
        return ""
    for sep in _NAME_SEP_CHARS:
        if sep in value:
            value = value.split(sep, 1)[0]
            break
    return _normalize_name_compact(value)


def find_player_by_name(db: dict, name: str, exclude_uid: str | None = None):
    """이름으로 플레이어 찾기. 반환: (uid, player) 또는 None.
    [v1.5.1] 가운뎃점(· / • / ㆍ / ・) 없이 입력해도 찾는다.
    우선순위: ① 정확히 일치 ② 구분자·공백 제거 후 유일 일치 ③ 구분자 앞 짧은 이름이 유일 일치.
    ②·③은 후보가 정확히 1명일 때만 반환하고, 2명 이상이면 추측하지 않고 None."""
    raw = (name or "").strip() if isinstance(name, str) else ""
    if not raw:
        return None
    compact = _normalize_name_compact(raw)
    candidates = [(uid, p) for uid, p in player_items(db) if uid != exclude_uid]
    # ① 정확히 일치 (앞뒤 공백만 제거)
    for uid, p in candidates:
        if str(p.get("name") or "").strip() == raw:
            return uid, p
    if not compact:
        return None
    # ② 구분자·공백 제거 후 유일 일치 ('왕항형주' / '왕항 형주' / '왕항•형주' → '왕항·형주')
    compact_hits = [(uid, p) for uid, p in candidates if _normalize_name_compact(p.get("name")) == compact]
    if len(compact_hits) == 1:
        return compact_hits[0]
    if len(compact_hits) > 1:
        return None  # 압축형이 여럿 — 절대 추측하지 않는다
    # ③ 구분자 앞 짧은 이름이 유일 일치 ('왕항' → '왕항·형주') — 2명 이상이면 None
    base_hits = [(uid, p) for uid, p in candidates if _base_name(p.get("name")) == compact]
    if len(base_hits) == 1:
        return base_hits[0]
    return None


# ──────────────────────────────────────────────────────────────────────────────
# 5. 카카오 i 오픈빌더 v2.0 응답 빌더
# ──────────────────────────────────────────────────────────────────────────────
def safe_https_url(url) -> str:
    """유효한 https:// URL만 통과 (2461 오류 원천 차단)"""
    if not isinstance(url, str):
        return ""
    u = url.strip()
    if not u.startswith("https://") or len(u) < 12:
        return ""
    if any(ch.isspace() for ch in u):
        return ""
    return u


def _clip(text, limit: int) -> str:
    s = str(text)
    return s if len(s) <= limit else s[: max(0, limit - 1)].rstrip() + "…"


def qr(label: str, message: str | None = None) -> dict:
    """퀵리플라이 (라벨 ≤ 14자)"""
    return {"action": "message", "label": _clip(label, 14), "messageText": message or label}


def btn(label: str, message: str | None = None) -> dict:
    """카드 버튼 (라벨 ≤ 8자)"""
    return {"action": "message", "label": _clip(label, 8), "messageText": message or label}


def link_btn(label: str, url: str) -> dict:
    return {"action": "webLink", "label": _clip(label, 8), "webLinkUrl": url}


def default_quick_replies() -> list:
    """[v2.6.0] 기본 퀵리플라이 10개 — 활성 핵심만(4재화 · 성장 · 세력 · 명마 · 천하비무 · /지도)."""
    return [
        qr("내정보"),
        qr("검강화"),
        qr("출석"),
        qr("둔전"),
        qr("군량"),
        qr("모병"),
        qr("명마"),
        qr("영지쟁탈"),
        qr("천하비무"),
        qr("/지도"),
    ]


def _skill_response(outputs: list, quick_replies=None):
    outputs = [o for o in outputs if o][:3]
    if not outputs:
        outputs = [{"simpleText": {"text": "응답을 불러왔습니다."}}]
    template = {"outputs": outputs}
    if quick_replies:
        template["quickReplies"] = list(quick_replies)[:10]
    return jsonify({"version": "2.0", "template": template})


def kakao_text(text, quick_replies=None, scene=None):
    """text: 문자열 또는 문자열 리스트(말풍선 최대 3개, 각 1,000자 이내)
    [v1.3.0] scene 키를 주면 basicCard(씬 아트워크 800×400)를 맨 앞에 두고 본문 simpleText(최대 2개)를 뒤에 붙인다.
      → 카드 제목·짧은 설명(≤200자) + 본문 전문(≤1,000자 × 2) = outputs ≤ 3, 본문 잘림·카카오 2461 없음.
      → https 베이스 URL이 없거나 알 수 없는 씬 키면 카드 없이 simpleText만(최대 3개)으로 안전 폴백."""
    if isinstance(text, (list, tuple)):
        texts = [t for t in text if t]
    else:
        texts = [text] if text else []
    if scene:
        img = scene_image_url(scene)
        if img:
            meta = SCENE_CARDS.get(scene, {})
            title = meta.get("title", "삼국의 서막")
            desc = meta.get("description", "")
            outputs = [{"basicCard": {
                "title": _clip(title, 50),
                "description": _clip(desc, 200),
                "thumbnail": {"imageUrl": img, "fixedRatio": True},
            }}]
            outputs.extend({"simpleText": {"text": _clip(t, 1000)}} for t in texts[:2])
            return _skill_response(outputs, quick_replies)
    outputs = [{"simpleText": {"text": _clip(t, 1000)}} for t in texts][:3]
    if not outputs:
        outputs = [{"simpleText": {"text": "응답을 불러왔습니다."}}]
    return _skill_response(outputs, quick_replies)


def scene_reply(scene: str):
    """핸들러 안에서 kakao_text 대용으로 쓰는 씬 카드 응답 헬퍼"""
    def _reply(text, quick_replies=None):
        return kakao_text(text, quick_replies, scene=scene)
    return _reply


def kakao_card(title, description="", image_url="", intro_text="", buttons=None, quick_replies=None):
    """
    basicCard 응답. thumbnail.imageUrl 이 유효한 https:// 가 아니면
    basicCard를 아예 만들지 않고 simpleText 로 폴백한다 → 카카오 2461 오류 방지.
    (제한: title ≤ 50자, description ≤ 230자, 버튼 가로 2개·세로 3개 → 안전하게 2개)
    """
    outputs = []
    if intro_text:
        outputs.append({"simpleText": {"text": _clip(intro_text, 1000)}})
    valid_img = safe_https_url(image_url)
    lines = "\n".join(x for x in (title, description) if x)
    if valid_img:
        card = {
            "title": _clip(title, 50),
            "description": _clip(description, 230),
            "thumbnail": {"imageUrl": valid_img, "fixedRatio": True},
        }
        if buttons:
            card["buttons"] = list(buttons)[:2]
        outputs.append({"basicCard": card})
    else:
        outputs.append({"simpleText": {"text": _clip(lines or "응답을 불러왔습니다.", 1000)}})
    return _skill_response(outputs, quick_replies)


# ──────────────────────────────────────────────────────────────────────────────
# 6. 이미지 URL · 내장 이미지 서버 (PNG: Pillow / SVG: 한글 안전)
# ──────────────────────────────────────────────────────────────────────────────
def get_base_url() -> str:
    """
    우선순위: env PUBLIC_BASE_URL → 요청의 X-Forwarded-Proto/Host 기반 https:// 자동 생성.
    카카오는 https:// 이미지 URL만 허용하므로 http 로 판정되면 빈 문자열(=이미지 없음).
    """
    env = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if env.startswith("https://"):
        return env
    try:
        proto = (request.headers.get("X-Forwarded-Proto") or "https").split(",")[0].strip().lower()
        host = (request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or "").split(",")[0].strip()
        if not host:
            host = request.host or ""
    except Exception:
        return ""
    host = host.strip().rstrip("/")
    if not host or proto != "https":
        return ""
    return f"https://{host}"


def get_map_image_url() -> str:
    custom = safe_https_url(os.environ.get("MAP_IMAGE_URL", ""))
    if custom:
        return custom
    base = get_base_url()
    return f"{base}/img/map.png" if base else ""


def get_sword_image_url(tier: int = 1, weapon: str = "", level: int = 0) -> str:
    custom = safe_https_url(os.environ.get("SWORD_IMAGE_URL", ""))
    if custom:
        return custom
    base = get_base_url()
    if not base:
        return ""
    qs = urllib.parse.urlencode({"tier": int(tier), "weapon": weapon or "", "lv": int(level)})
    return f"{base}/img/sword.png?{qs}"


def get_territory_image_url(name: str, level: int = 1) -> str:
    ter = TERRITORY_MAP.get(name)
    if ter:
        custom = safe_https_url(os.environ.get(ter.get("env_key", ""), ""))
        if custom:
            return custom
    base = get_base_url()
    if not base:
        return ""
    return f"{base}/img/territory/{urllib.parse.quote(name)}.png?lv={int(level)}"


def scene_image_url(name: str) -> str:
    """[v1.3.0] 씬 이미지 URL — 알려진 SCENE_ASSETS 키이고 base 가 https:// 일 때만 반환(아니면 "" → 2461 방지)."""
    if name not in SCENE_ASSETS:
        return ""
    base = get_base_url()
    if not base.startswith("https://"):
        return ""
    return f"{base}/img/scene/{name}.jpg"


# ── 폰트 탐색 (한글 폰트 없으면 로마자 라벨로 안전 폴백 → 네모박스 방지) ──
_FONT_LOCK = threading.Lock()
_FONT_STATE = {"done": False, "korean_path": "", "latin_path": "", "download_tried": False}


def _download_korean_font() -> str:
    url = os.environ.get("KOREAN_FONT_URL", DEFAULT_KOREAN_FONT_URL).strip()
    dest = os.path.join(tempfile.gettempdir(), "samguk_korean_font.ttf")
    try:
        if os.path.isfile(dest) and os.path.getsize(dest) > 10_000:
            return dest
        req = Request(url, headers={"User-Agent": "samguk-bot/1.0"})
        with urlopen(req, timeout=FONT_DOWNLOAD_TIMEOUT) as resp:
            data = resp.read()
        if len(data) > 10_000:
            with open(dest, "wb") as f:
                f.write(data)
            return dest
    except Exception:
        return ""
    return ""


def _init_fonts() -> None:
    if _FONT_STATE["done"]:
        return
    with _FONT_LOCK:
        if _FONT_STATE["done"]:
            return
        korean = ""
        for path in KOREAN_FONT_CANDIDATES:
            if path and os.path.isfile(path):
                korean = path
                break
        if not korean:
            for pattern in KOREAN_FONT_GLOBS:
                try:
                    hits = sorted(glob.glob(pattern, recursive=True))
                except Exception:
                    hits = []
                if hits:
                    korean = hits[0]
                    break
        if not korean and os.environ.get("DISABLE_FONT_DOWNLOAD", "0") != "1":
            korean = _download_korean_font()
        latin = ""
        for path in LATIN_FONT_CANDIDATES:
            if os.path.isfile(path):
                latin = path
                break
        _FONT_STATE.update({"done": True, "korean_path": korean, "latin_path": latin})


def korean_font_available() -> bool:
    _init_fonts()
    return bool(_FONT_STATE["korean_path"])


def _get_font(size: int, bold: bool = False):
    _init_fonts()
    path = _FONT_STATE["korean_path"] or _FONT_STATE["latin_path"]
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def _hex_rgb(hex_color: str, default=(37, 99, 235)):
    try:
        h = hex_color.strip().lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def _darken(rgb, factor: float = 0.35):
    return tuple(max(0, min(255, int(c * factor))) for c in rgb)


def _lighten(rgb, factor: float = 0.55):
    return tuple(max(0, min(255, int(c + (255 - c) * factor))) for c in rgb)


def _draw_gradient(img, top_rgb, bottom_rgb):
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(top_rgb[i] + (bottom_rgb[i] - top_rgb[i]) * t) for i in range(3))
        draw.line([(0, y), (w, y)], fill=col)


def _png_bytes(img) -> io.BytesIO:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


def _label(korean_text: str, roman_text: str) -> str:
    """한글 폰트가 있으면 한글, 없으면 로마자(네모박스 방지)"""
    return korean_text if korean_font_available() else roman_text


# ── 실사 이미지 자산 (무기 5종×20강 · 영지 15장) — static/ 아래 저장 ──
APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
WEAPON_IMG_DIR = os.path.join(STATIC_DIR, "weapons")
TERRITORY_IMG_DIR = os.path.join(STATIC_DIR, "territories")
SCENE_IMG_DIR = os.path.join(STATIC_DIR, "scenes")
TRADE_ICON_DIR = os.path.join(STATIC_DIR, "trade")  # [v1.5.1] 거래소 자산 아이콘 5종(256×256 JPEG)
HORSE_IMG_DIR = os.path.join(STATIC_DIR, "horses")  # [v2.6.0] 명마 유화 카드 10장(800×400 JPEG · /img/horse/<key>.jpg)

# [v1.8.2] 원화 캐릭터 스프라이트 — static/sprites/<key>.webp (투명 알파, 높이 560px)
# [v1.8.3] 공격 포즈 <key>_atk.webp 11종 추가 — 원화 그대로 돌진·휘두르기 자세(동일 화풍) · /img/sprite 화이트리스트
SPRITE_IMG_DIR = os.path.join(STATIC_DIR, "sprites")
SPRITE_IDLE_KEYS = ("lubu", "guanyu", "zhangfei", "zhaoyun", "caocao", "sunquan", "zhouyu",
                    "wei_elite", "shu_elite", "wu_elite", "wanderer",
                    # [v2.2.0] 명장 22인 전원 고유 원화(15인) + 연습 보스 3인 — 29 idle × 2(idle/atk) = 58 WebP
                    "machao", "huangzhong", "weiyan", "zhangliao", "xiahoudun", "xuchu", "dianwei", "xunyu",
                    "caoren", "xuhuang", "zhanghe", "ganning", "taishi", "huanggai", "zhoutai",
                    "zhangbao", "huaxiong", "sunce")
SPRITE_ATK_KEYS = tuple(k + "_atk" for k in SPRITE_IDLE_KEYS)
SPRITE_KEYS = SPRITE_IDLE_KEYS + SPRITE_ATK_KEYS
SPRITE_FOOT_AX = {"lubu": 0.4376, "guanyu": 0.4746, "zhangfei": 0.3913, "zhaoyun": 0.4082, "caocao": 0.5328,
                  "sunquan": 0.4659, "zhouyu": 0.4867, "wei_elite": 0.4764, "shu_elite": 0.4176,
                  "wu_elite": 0.4068, "wanderer": 0.4628,
                  "machao": 0.5252, "huangzhong": 0.5295, "weiyan": 0.4916, "zhangliao": 0.4882,
                  "xiahoudun": 0.5, "xuchu": 0.4628, "dianwei": 0.4295, "xunyu": 0.5565, "caoren": 0.4809,
                  "xuhuang": 0.5604, "zhanghe": 0.4635, "ganning": 0.5213, "taishi": 0.4851,
                  "huanggai": 0.4668, "zhoutai": 0.4586, "zhangbao": 0.498, "huaxiong": 0.4572,
                  "sunce": 0.4622}
# [v1.8.3] 공격 포즈 발 기준점(하단 12% 무게중심) · idle 대비 체구 보정 배율(포즈 스왑 시 머리·몸 크기 유지)
# [v2.4.0] PIL 알파 경계(하단 12% 불투명 무게중심)에서 다시 계산한 공격 포즈 발 기준점
SPRITE_ATK_FOOT_AX = {"lubu": 0.4196, "guanyu": 0.3743, "zhangfei": 0.3881, "zhaoyun": 0.4542, "caocao": 0.4711,
                      "sunquan": 0.4253, "zhouyu": 0.4378, "wei_elite": 0.4246, "shu_elite": 0.4106,
                      "wu_elite": 0.4180, "wanderer": 0.5002,
                      "machao": 0.5263, "huangzhong": 0.4809, "weiyan": 0.3862, "zhangliao": 0.4117,
                      "xiahoudun": 0.4111, "xuchu": 0.4121, "dianwei": 0.3791, "xunyu": 0.4023,
                      "caoren": 0.4553, "xuhuang": 0.4718, "zhanghe": 0.4394, "ganning": 0.4148,
                      "taishi": 0.4484, "huanggai": 0.4388, "zhoutai": 0.4058, "zhangbao": 0.4338,
                      "huaxiong": 0.5134, "sunce": 0.4735}
# [v2.4.0] 공격 포즈 체구 보정 — idle/atk 불투명 세로 경계 높이 비(idleH/atkH)에서 계산.
#  v2.3.0 이하는 0.84~0.99 로 휘두를 때 체구가 6~19% 작아졌다(위연·장료·하후돈·허저 등). 이제 전원 ~1.000 으로 유지.
SPRITE_ATK_SCALE = {"lubu": 1.0000, "guanyu": 1.0036, "zhangfei": 1.0000, "zhaoyun": 1.0018, "caocao": 1.0018,
                    "sunquan": 1.0018, "zhouyu": 1.0018, "wei_elite": 1.0000, "shu_elite": 1.0036,
                    "wu_elite": 1.0000, "wanderer": 1.0000,
                    "machao": 1.0000, "huangzhong": 1.0000, "weiyan": 1.0036, "zhangliao": 1.0000,
                    "xiahoudun": 1.0000, "xuchu": 1.0036, "dianwei": 1.0000, "xunyu": 1.0000,
                    "caoren": 1.0000, "xuhuang": 1.0000, "zhanghe": 1.0000, "ganning": 1.0000,
                    "taishi": 1.0000, "huanggai": 1.0036, "zhoutai": 1.0018, "zhangbao": 1.0000,
                    "huaxiong": 1.0000, "sunce": 1.0000}
# [v2.4.0] 초상화 얼굴 포커스 맵 — PIL 알파 경계 + 원화 눈검수로 확정한 스프라이트별 얼굴 중심 (x, y) 정규화 좌표.
#  HUD 캔버스 썸네일 · 랭킹 · 최강자 카드 · /지도 점령군 초상화가 모두 이 얼굴 중심을 쓴다(무기 날 끝이 아니라 얼굴!).
SPRITE_PORTRAIT_POS = {
    "lubu": (0.530, 0.250), "guanyu": (0.500, 0.240), "zhangfei": (0.490, 0.190), "zhaoyun": (0.490, 0.170),
    "caocao": (0.520, 0.160), "sunquan": (0.530, 0.200), "zhouyu": (0.505, 0.170), "wei_elite": (0.563, 0.166),
    "shu_elite": (0.490, 0.135), "wu_elite": (0.590, 0.215), "wanderer": (0.575, 0.145),
    "machao": (0.530, 0.190), "huangzhong": (0.460, 0.220), "weiyan": (0.500, 0.170), "zhangliao": (0.500, 0.180),
    "xiahoudun": (0.462, 0.165), "xuchu": (0.452, 0.142), "dianwei": (0.520, 0.150), "xunyu": (0.550, 0.180),
    "caoren": (0.450, 0.140), "xuhuang": (0.520, 0.130), "zhanghe": (0.550, 0.190), "ganning": (0.550, 0.140),
    "taishi": (0.460, 0.160), "huanggai": (0.450, 0.150), "zhoutai": (0.495, 0.108), "zhangbao": (0.590, 0.108),
    "huaxiong": (0.495, 0.188), "sunce": (0.500, 0.160),
}
SPRITE_PORTRAIT_ZOOM = 600  # 초상화 컨테이너 대비 원화 높이(%) — 전 스프라이트 높이 560px 동일 기준
# [v2.2.0] 명장 22인 전원 고유 스프라이트 매핑 (중복 0)
SPRITE_GENERAL_KEYS = {"여포": "lubu", "관우": "guanyu", "장비": "zhangfei", "조운": "zhaoyun",
                       "마초": "machao", "조조": "caocao", "장료": "zhangliao", "주유": "zhouyu",
                       "황충": "huangzhong", "손권": "sunquan", "하후돈": "xiahoudun", "허저": "xuchu",
                       "전위": "dianwei", "순욱": "xunyu", "감녕": "ganning", "태사자": "taishi",
                       "조인": "caoren", "서황": "xuhuang", "장합": "zhanghe", "위연": "weiyan",
                       "황개": "huanggai", "주태": "zhoutai"}
# [v2.2.0] 연습 수련 보스 3인 전용 원화 — 무명 도객(general "")로 표기되는 보스 이름 → 스프라이트 키
SPRITE_BOSS_KEYS = {"황건 장보": "zhangbao", "서량 화웅": "huaxiong", "동패왕 손책": "sunce"}

# [v2.1.0] /전장 유화풍 VFX 오버레이 스프라이트 — static/vfx/<key>.webp (순수 검정 배경 → screen 합성)
# [v2.2.0] 기본 무공 5종(강격·속격·방비·격돌·치명타) + 관우/장비/조조 필살기 3종 추가 = 16종
VFX_IMG_DIR = os.path.join(STATIC_DIR, "vfx")
VFX_SPRITE_KEYS = ("dragon_wave", "serpent_thrust", "meteor_impact", "thunder_bolt",
                   "solar_rays", "lubu_moon_slash", "fire_wall", "silver_whirlwind",
                   "heavy_cleave", "quick_flurry", "guard_parry", "clash_burst", "crit_flash",
                   "guanyu_crescent", "zhangfei_roar", "caocao_dominion")

WEAPON_IMAGE_KEYS = {
    "청룡언월도": "cheongryong", "장팔사모": "jangpal", "방천화극": "bangcheon",
    "철척사모": "cheolcheok", "삼첨도": "samcheom",
    "청룡신월도": "cheongryong", "흑룡장팔사모": "jangpal", "염제방천화극": "bangcheon",
    "뇌정철척사모": "cheolcheok", "태양삼첨도": "samcheom",
}
TIER2_GOLD = (251, 191, 36)


def _weapon_image_key(weapon: str) -> str:
    key = WEAPON_IMAGE_KEYS.get(weapon or "")
    if key:
        return key
    base = next((k for k, v in TIER2_WEAPON_MAP.items() if v == weapon), "")
    return WEAPON_IMAGE_KEYS.get(base, "cheongryong")


def _open_static_image(path: str):
    if not PIL_AVAILABLE or not path or not os.path.isfile(path):
        return None
    try:
        return Image.open(path).convert("RGB")
    except Exception:
        return None


def _cover_resize(img, w: int, h: int):
    """비율 유지하며 w×h를 가득 채우도록 확대 후 중앙 크롭"""
    scale = max(w / img.width, h / img.height)
    nw, nh = max(w, int(math.ceil(img.width * scale))), max(h, int(math.ceil(img.height * scale)))
    out = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    return out.crop((left, top, left + w, top + h))


def _fit_contain(img, w: int, h: int):
    scale = min(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)


def _feather_mask(w: int, h: int, side: int = 14, top: int = 6, bottom: int = 6):
    """가운데는 255, 좌우·상하 가장자리는 부드럽게(smoothstep) 0으로 떨어지는 알파 마스크"""
    mask = Image.new("L", (w, h), 255)
    px = mask.load()
    side = max(1, min(side, w // 2))
    top = max(0, min(top, h // 4))
    bottom = max(0, min(bottom, h // 4))

    def _ease(t: float) -> int:
        t = max(0.0, min(1.0, t))
        return int(255 * (t * t * (3 - 2 * t)))

    for y in range(h):
        for x in range(side):
            a = _ease(x / side)
            if a < px[x, y]:
                px[x, y] = a
            if a < px[w - 1 - x, y]:
                px[w - 1 - x, y] = a
    for y in range(top):
        a = _ease(y / max(1, top))
        for x in range(w):
            if a < px[x, y]:
                px[x, y] = a
    for y in range(bottom):
        a = _ease(y / max(1, bottom))
        for x in range(w):
            if a < px[x, h - 1 - y]:
                px[x, h - 1 - y] = a
    return mask


def _soft_glow(canvas, cx: int, cy: int, radius: int, rgb, strength: int = 90):
    """가운데가 밝고 가장자리로 사라지는 타원형 후광 (RGBA 캔버스에 합성)"""
    if radius <= 0:
        return canvas
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    steps = 16
    for i in range(steps, 0, -1):
        t = i / steps
        r = int(radius * t)
        a = int(strength * (1 - t) ** 1.5)
        if a <= 0 or r <= 0:
            continue
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(rgb[0], rgb[1], rgb[2], a))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2, radius // 8)))
    return Image.alpha_composite(canvas.convert("RGBA"), glow)


def _render_sword_vector(tier: int, weapon: str, level: int) -> io.BytesIO:
    """(폴백) 실사 컷이 없을 때의 기존 벡터 검 이미지"""
    roman = WEAPON_ROMAN.get(weapon) or TIER2_ROMAN.get(weapon) or "SAMGUK SWORD"
    accent = _hex_rgb(WEAPON_COLORS.get(weapon) or WEAPON_COLORS.get(
        next((k for k, v in TIER2_WEAPON_MAP.items() if v == weapon), ""), "#22d3ee"))

    w, h = 800, 420
    img = Image.new("RGB", (w, h), (8, 12, 24))
    _draw_gradient(img, _darken(accent, 0.28), (6, 9, 18))
    draw = ImageDraw.Draw(img)

    glow_radius = 70 + level * 9
    for i in range(5):
        rr = glow_radius - i * 12
        if rr <= 0:
            break
        draw.ellipse([w // 2 - rr, 210 - rr, w // 2 + rr, 210 + rr], outline=_darken(accent, 0.45 + i * 0.08), width=2)

    cx = w // 2
    blade_len = 210 + min(level, 20) * 2
    blade_w = 22 if tier == 1 else 30
    blade_col = _lighten(accent, 0.25 if tier == 1 else 0.5)
    tip = (cx, 30)
    left = (cx - blade_w, 30 + blade_len)
    right = (cx + blade_w, 30 + blade_len)
    draw.polygon([tip, left, (cx, 30 + blade_len + 42), right], fill=blade_col)
    draw.line([(cx, 30), (cx, 30 + blade_len + 40)], fill=_lighten(accent, 0.8), width=3)
    draw.rectangle([cx - 74, 30 + blade_len + 40, cx + 74, 30 + blade_len + 60], fill=_darken(accent, 0.8))
    draw.rectangle([cx - 9, 30 + blade_len + 60, cx + 9, h - 20], fill=(120, 86, 46))
    draw.ellipse([cx - 15, h - 26, cx + 15, h - 2], fill=accent)
    if tier == 2:
        for dx in (-26, 26):
            draw.line([(cx + dx, 60), (cx + dx, 30 + blade_len + 30)], fill=_lighten(accent, 0.65), width=3)
            draw.polygon([(cx + dx, 34), (cx + dx - 10, 66), (cx + dx + 10, 66)], fill=_lighten(accent, 0.65))

    for i in range(level):
        ang = i * 0.62
        sx = cx + int(math.cos(ang) * (90 + (i % 5) * 16))
        sy = 170 + int(math.sin(ang) * 80) + (i % 3) * 14
        size = 3 + (i % 4)
        draw.ellipse([sx - size, sy - size, sx + size, sy + size], fill=_lighten(accent, 0.7))

    f_badge = _get_font(22)
    f_name = _get_font(34)
    f_lv = _get_font(64)
    f_sub = _get_font(20)

    badge = f"TIER {tier}" + (" · 신병기" if tier == 2 and korean_font_available() else (" · DIVINE" if tier == 2 else ""))
    draw.rounded_rectangle([28, 24, 236, 64], radius=12, fill=accent)
    draw.text((44, 31), badge, font=f_badge, fill=(10, 12, 20))

    name_text = _label(weapon, roman)
    draw.text((28, 88), name_text, font=f_name, fill=(248, 250, 252))

    lv_text = _label(f"+{level}강", f"+{level}")
    draw.text((w - 30, 24), lv_text, font=f_lv, fill=_lighten(accent, 0.55), anchor="ra")

    if tier == 1 and level >= 1 and weapon in WEAPON_LORE:
        sub = _label("성공률은 확률표로 · 최대 400만 골드", "MAX COST 4,000,000 G · SEE /rates")
        draw.text((28, h - 34), sub, font=f_sub, fill=(148, 163, 184))
    else:
        sub = _label("2티어 신병기 — 1티어로 강등되지 않음", "TIER 2 — NEVER DEMOTED")
        draw.text((28, h - 34), sub, font=f_sub, fill=(148, 163, 184))

    return _png_bytes(img)


def render_sword_png(tier: int = 1, weapon: str = "", level: int = 0) -> io.BytesIO:
    """무기 이미지 PNG — 실제 무기 시트에서 잘라낸 실사 컷을 800×400 다크 판타지 배경에 합성"""
    tier = 2 if int(tier) >= 2 else 1
    level = max(0, min(MAX_ENHANCE_LEVEL, int(level)))
    weapon = weapon or (WEAPONS_T1[0] if tier == 1 else TIER2_WEAPON_MAP[WEAPONS_T1[0]])
    key = _weapon_image_key(weapon)
    cell = _open_static_image(os.path.join(WEAPON_IMG_DIR, key, f"{level:02d}.jpg"))
    if cell is None:
        return _render_sword_vector(tier, weapon, level)

    accent = _hex_rgb(WEAPON_COLORS.get(weapon) or WEAPON_COLORS.get(
        next((k for k, v in TIER2_WEAPON_MAP.items() if v == weapon), ""), "#22d3ee"))
    if tier == 2:
        accent = TIER2_GOLD
    roman = WEAPON_ROMAN.get(weapon) or TIER2_ROMAN.get(weapon) or "SAMGUK SWORD"
    w, h = 800, 400

    # 1) 좌우 여백은 무기 컷을 늘려 블러 확장한 다크 판타지 배경(같은 높이의 색감을 이어 받아 이음새가 없음)
    bg = cell.resize((w, h), Image.BILINEAR).filter(ImageFilter.GaussianBlur(24))
    bg = ImageEnhance.Brightness(bg).enhance(0.62 if tier == 1 else 0.72)
    tint = Image.new("RGB", (w, h), (6, 9, 18))
    if tier == 1:
        _draw_gradient(tint, _darken(accent, 0.20), (4, 7, 15))
    else:
        _draw_gradient(tint, (58, 42, 12), (8, 6, 12))
    img = Image.blend(bg, tint, 0.52 if tier == 1 else 0.46).convert("RGBA")

    # 2) 강화 단계에 따라 커지는 후광 (10강 이상은 2차 후광)
    cx, cy = w // 2, h // 2 + 4
    glow_radius = (54 + level * 8) if tier == 1 else (100 + level * 8)
    img = _soft_glow(img, cx, cy, glow_radius, accent, 80 if tier == 1 else 124)
    if level >= 10:
        img = _soft_glow(img, cx, cy - 20, int(glow_radius * 0.6), _lighten(accent, 0.45), 58)

    # 3) 무기 실사 컷을 중앙에 세로 꽉 차게 합성 (넓은 페더 마스크로 배경과 자연스럽게 융합)
    fg = cell.resize((max(1, int(cell.width * (h - 6) / cell.height)), h - 6), Image.LANCZOS)
    mask = _feather_mask(fg.width, fg.height, side=max(10, int(fg.width * 0.30)), top=10, bottom=10)
    img.paste(fg, (cx - fg.width // 2, 3), mask)

    # 4) 10강 이상 반짝임
    if level >= 10:
        spark = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spark)
        for i in range(max(0, level - 8)):
            ang = i * 0.72 + 0.3
            sx = cx + int(math.cos(ang) * (46 + (i % 4) * 17))
            sy = cy + int(math.sin(ang) * (118 + (i % 3) * 16)) - 4
            sr = 2 + (i % 3)
            sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=_lighten(accent, 0.7) + (150,))
        img = Image.alpha_composite(img, spark)
    img = img.convert("RGB")
    draw = ImageDraw.Draw(img)

    # 5) 2티어: 고급 금빛 테두리
    if tier == 2:
        draw.rounded_rectangle([8, 8, w - 9, h - 9], radius=18, outline=(251, 191, 36), width=4)
        draw.rounded_rectangle([15, 15, w - 16, h - 16], radius=13, outline=(120, 84, 16), width=2)

    # 6) 미니멀 배지 — 무기를 가리지 않는 구석에만
    f_badge = _get_font(18)
    f_name = _get_font(30)
    f_lv = _get_font(46)
    f_sub = _get_font(16)
    f_small = _get_font(12)

    badge = f"TIER {tier}" + (" · 신병기" if tier == 2 and korean_font_available() else (" · DIVINE" if tier == 2 else ""))
    badge_w = int(draw.textlength(badge, font=f_badge)) + 26
    draw.rounded_rectangle([20, 16, 20 + badge_w, 46], radius=10, fill=accent)
    draw.text((33, 31), badge, font=f_badge, fill=(10, 12, 20), anchor="lm")

    name_text = _label(weapon, roman)
    draw.text((21, 57), name_text, font=f_name, fill=(0, 0, 0))
    draw.text((20, 56), name_text, font=f_name, fill=(248, 250, 252))

    lv_text = _label(f"+{level}강", f"+{level}")
    draw.text((w - 21, 15), lv_text, font=f_lv, fill=(0, 0, 0), anchor="ra")
    draw.text((w - 20, 14), lv_text, font=f_lv, fill=_lighten(accent, 0.55), anchor="ra")

    if tier == 2:
        sub = _label("2티어 신병기 — 1티어로 강등되지 않음", "TIER 2 — NEVER DEMOTED")
        draw.text((20, h - 42), sub, font=f_sub, fill=(253, 230, 138))
    elif level >= 1:
        sub = _label("성공률은 확률표로 · 최대 400만 골드", "MAX COST 4,000,000 G · SEE /rates")
        draw.text((20, h - 30), sub, font=f_sub, fill=(203, 213, 225))
    else:
        sub = _label("아직 손을 대지 않은 초심의 한 자루", "UNTOUCHED — +0 ENHANCE")
        draw.text((20, h - 30), sub, font=f_sub, fill=(148, 163, 184))

    draw.text((w - 20, h - (26 if tier == 2 else 17)), "SAMGUK · DAWN OF THREE KINGDOMS", font=f_small, fill=(140, 150, 170), anchor="ra")
    return _png_bytes(img)


def _render_territory_vector(name: str, level: int) -> io.BytesIO:
    """(폴백) 실사 영지 사진이 없을 때의 기존 벡터 영지 이미지"""
    ter = TERRITORY_MAP.get(name) or {"name": name, "rank": "일반영지", "color": "#2563eb", "roman": "TERRITORY", "env_key": ""}
    level = max(1, min(TERRITORY_MAX_LEVEL, int(level)))
    accent = _hex_rgb(ter["color"])
    w, h = 800, 420
    img = Image.new("RGB", (w, h), (10, 14, 28))
    _draw_gradient(img, _darken(accent, 0.3), (7, 10, 20))
    draw = ImageDraw.Draw(img)

    draw.ellipse([w - 150, 40, w - 50, 140], fill=_darken(accent, 0.9))
    rank = ter["rank"]
    if rank == "산":
        draw.polygon([(60, 330), (200, 150), (330, 330)], fill=_darken(accent, 0.75))
        draw.polygon([(240, 330), (420, 110), (610, 330)], fill=_darken(accent, 0.65))
        draw.polygon([(500, 330), (640, 190), (760, 330)], fill=_darken(accent, 0.75))
        draw.polygon([(420, 110), (388, 168), (452, 168)], fill=(241, 245, 249))
    elif rank == "궁":
        draw.rectangle([180, 220, 620, 330], fill=_darken(accent, 0.7))
        draw.polygon([(160, 220), (400, 120), (640, 220)], fill=_lighten(accent, 0.15))
        draw.rectangle([260, 160, 540, 235], fill=_darken(accent, 0.85))
        draw.polygon([(240, 160), (400, 84), (560, 160)], fill=accent)
        for x in range(210, 610, 80):
            draw.rectangle([x, 270, x + 34, 330], fill=(15, 23, 42))
        draw.rectangle([372, 250, 428, 330], fill=(250, 204, 21))
    else:
        draw.rectangle([170, 230, 630, 330], fill=_darken(accent, 0.7))
        for x in range(170, 630, 58):
            draw.rectangle([x, 200, x + 30, 232], fill=_darken(accent, 0.85))
        draw.rectangle([240, 150, 360, 232], fill=_darken(accent, 0.8))
        draw.rectangle([440, 150, 560, 232], fill=_darken(accent, 0.8))
        draw.rectangle([372, 250, 428, 330], fill=(15, 23, 42))

    for i in range(level):
        x = w - 32 - (i + 1) * 20
        draw.rectangle([x, 146, x + 12, 166], fill=_lighten(accent, 0.55))

    f_badge = _get_font(22)
    f_name = _get_font(48)
    f_sub = _get_font(24)
    f_small = _get_font(20)

    badge_text = _label(ter["rank"], {"산": "MOUNTAIN", "일반영지": "TERRITORY", "궁": "PALACE"}.get(rank, "LAND"))
    draw.rounded_rectangle([28, 24, 200, 64], radius=12, fill=accent)
    draw.text((44, 44), badge_text, font=f_badge, fill=(10, 12, 20), anchor="lm")

    draw.text((28, 92), _label(ter["name"], ter.get("roman", "TERRITORY")), font=f_name, fill=(248, 250, 252))
    lv_label = _label(f"영지 +{level}강", f"LV +{level}")
    draw.text((w - 28, 100), lv_label, font=f_sub, fill=_lighten(accent, 0.55), anchor="ra")
    draw.text((28, h - 34), "SAMGUK: DAWN OF THREE KINGDOMS", font=f_small, fill=(148, 163, 184))
    return _png_bytes(img)


def render_territory_png(name: str, level: int = 1) -> io.BytesIO:
    """영지 이미지 PNG — 실제 영지 풍경 사진을 800×400으로 합성하고 모서리에만 깔끔한 배지"""
    ter = TERRITORY_MAP.get(name) or {"name": name, "rank": "일반영지", "color": "#2563eb", "roman": "TERRITORY", "img": ""}
    level = max(1, min(TERRITORY_MAX_LEVEL, int(level)))
    accent = _hex_rgb(ter.get("color", "#2563eb"))
    photo = _open_static_image(os.path.join(TERRITORY_IMG_DIR, f"{ter.get('img', '')}.jpg")) if ter.get("img") else None
    if photo is None:
        return _render_territory_vector(name, level)

    w, h = 800, 400
    aspect = photo.width / max(1, photo.height)
    if aspect >= 2.4:
        # 낙양궁처럼 가로로 긴 사진은 가로를 꽉 채우고 위아래를 블러 확장
        bg = _cover_resize(photo, w, h).filter(ImageFilter.GaussianBlur(16))
        img = ImageEnhance.Brightness(bg).enhance(0.62).convert("RGBA")
        fg = _fit_contain(photo, w, int(h * 0.84))
        mask = _feather_mask(fg.width, fg.height, side=8, top=12, bottom=12)
        img.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2), mask)
    else:
        img = _cover_resize(photo, w, h).convert("RGBA")

    # 상·하단 어두운 그라데이션(배지 가독성 확보)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(0, 105):
        a = int(150 * (1 - y / 105) ** 1.6)
        od.line([(0, y), (w, y)], fill=(5, 8, 16, a))
    for y in range(h - 115, h):
        a = int(205 * ((y - (h - 115)) / 115) ** 1.4)
        od.line([(0, y), (w, y)], fill=(5, 8, 16, a))
    img = Image.alpha_composite(img, ov).convert("RGB")
    draw = ImageDraw.Draw(img)

    f_badge = _get_font(18)
    f_name = _get_font(34)
    f_lv = _get_font(26)
    f_sub = _get_font(15)

    rank = ter.get("rank", "일반영지")
    rank_text = _label(rank, {"산": "MOUNTAIN", "일반영지": "TERRITORY", "궁": "PALACE"}.get(rank, "LAND"))
    name_text = _label(ter["name"], ter.get("roman", "TERRITORY"))
    bw = int(draw.textlength(rank_text, font=f_badge)) + 24
    name_w = int(draw.textlength(name_text, font=f_name))
    plate_w = max(bw, name_w + 20, 290) + 30
    # 원본 사진 속 글씨를 깔끔하게 덮는 모서리 배지 판(좌상단 모서리만 둥글게)
    # 가로로 긴 원본(낙양궁 723×181 등)은 위아래 블러 영역에 원본 캡션이 걸쳐 남으므로 판을 조금 더 내려 덮는다.
    plate_bottom = 152 if aspect >= 2.4 else 124
    plate = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle([-40, -40, 10 + plate_w, plate_bottom], radius=26, fill=(6, 10, 18, 251))
    pd.rounded_rectangle([-40, -40, 10 + plate_w, plate_bottom], radius=26, outline=(_lighten(accent, 0.35)[0], _lighten(accent, 0.35)[1], _lighten(accent, 0.35)[2], 170), width=2)
    img = Image.alpha_composite(img.convert("RGBA"), plate).convert("RGB")
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([22, 16, 22 + bw, 44], radius=9, fill=accent)
    draw.text((34, 30), rank_text, font=f_badge, fill=(10, 12, 20), anchor="lm")

    draw.text((25, 57), name_text, font=f_name, fill=(0, 0, 0))
    draw.text((24, 56), name_text, font=f_name, fill=(248, 250, 252))

    lv_text = _label(f"영지 +{level}강", f"LV +{level}")
    draw.text((w - 19, h - 66), lv_text, font=f_lv, fill=(0, 0, 0), anchor="ra")
    draw.text((w - 18, h - 67), lv_text, font=f_lv, fill=_lighten(accent, 0.55), anchor="ra")
    for i in range(TERRITORY_MAX_LEVEL):
        x = w - 22 - (TERRITORY_MAX_LEVEL - i) * 15
        fill = _lighten(accent, 0.45) if i < level else (60, 68, 86)
        draw.rectangle([x, h - 38, x + 10, h - 28], fill=fill)
    draw.text((18, h - 30), _label("삼국의 서막 · 천하 영지", "SAMGUK: DAWN OF THREE KINGDOMS"), font=f_sub, fill=(203, 213, 225))
    draw.text((w - 18, h - 22), ter.get("roman", "TERRITORY"), font=_get_font(11), fill=(160, 170, 190), anchor="ra")
    return _png_bytes(img)


# 지도 위 15개 영지 좌표 (800×400 천하도)
MAP_COORDS = {
    "왕옥산": (255, 96), "태항산": (405, 64), "업성궁": (545, 96), "북평": (676, 50),
    "장안": (105, 175), "낙양궁": (372, 170),
    "남양": (343, 250), "여남": (478, 226), "수춘": (612, 232),
    "검각산": (72, 254), "익주": (135, 326), "무릉산": (255, 334),
    "형주": (405, 296), "강하": (530, 304), "회계산": (692, 314),
}


def _draw_dashed_line(draw, a, b, fill, width: int = 2, dash: int = 7, gap: int = 5):
    x1, y1 = a
    x2, y2 = b
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist <= 0:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line([(x1 + ux * pos, y1 + uy * pos), (x1 + ux * end, y1 + uy * end)], fill=fill, width=width)
        pos += dash + gap


def _draw_territory_marker(draw, x: int, y: int, rank: str, fill_rgb, own: dict | None):
    """위계별 마커: 궁=성곽, 일반영지=방패, 산=삼각(설산)"""
    outline = (241, 245, 249)
    shadow = (0, 0, 0)
    if rank == "궁":
        # 성곽(성채 + 세 탑)
        for ox, oy in [(1, 2)]:
            draw.rounded_rectangle([x - 15 + ox, y - 4 + oy, x + 15 + ox, y + 12 + oy], radius=2, fill=shadow)
        draw.rectangle([x - 14, y - 4, x + 14, y + 12], fill=fill_rgb, outline=outline, width=2)
        draw.rectangle([x - 14, y - 13, x - 6, y - 3], fill=fill_rgb, outline=outline, width=2)
        draw.rectangle([x - 4, y - 18, x + 4, y - 3], fill=fill_rgb, outline=outline, width=2)
        draw.rectangle([x + 6, y - 13, x + 14, y - 3], fill=fill_rgb, outline=outline, width=2)
        draw.rectangle([x - 4, y + 3, x + 4, y + 12], fill=(15, 23, 42))
        # 왕관 느낌의 금빛 꼭대기
        draw.ellipse([x - 3, y - 22, x + 3, y - 16], fill=(251, 191, 36), outline=(120, 84, 16))
    elif rank == "산":
        # 삼각 산 + 설산 봉우리
        draw.polygon([(x + 1, y - 13), (x + 17, y + 14), (x - 15, y + 14)], fill=shadow)
        draw.polygon([(x, y - 16), (x + 16, y + 12), (x - 16, y + 12)], fill=fill_rgb, outline=outline, width=2)
        draw.polygon([(x, y - 16), (x + 6, y - 5), (x + 2, y - 6), (x - 1, y - 2), (x - 6, y - 5)], fill=(241, 245, 249))
    else:
        # 방패(일반영지)
        pts = [(x - 12, y - 14), (x + 12, y - 14), (x + 12, y + 3), (x, y + 16), (x - 12, y + 3)]
        sh = [(px + 1, py + 2) for px, py in pts]
        draw.polygon(sh, fill=shadow)
        draw.polygon(pts, fill=fill_rgb, outline=outline, width=2)
        inner = [(x - 6, y - 8), (x + 6, y - 8), (x + 6, y + 1), (x, y + 8), (x - 6, y + 1)]
        draw.polygon(inner, fill=_lighten(fill_rgb, 0.35))
    if own:
        tag = f"+{own['level']}"
        tw = int(draw.textlength(tag, font=_get_font(11))) + 10
        draw.rounded_rectangle([x + 5, y - 30, x + 5 + tw, y - 14], radius=7, fill=(10, 14, 26), outline=(251, 191, 36), width=1)
        draw.text((x + 5 + tw // 2, y - 22), tag, font=_get_font(11), fill=(253, 230, 138), anchor="mm")


def render_map_png(db: dict | None = None) -> io.BytesIO:
    """천하 지도 배너 PNG — 고풍 전략지도 질감 + 위·촉·오 권역 + 위계별 마커 + 보급로 점선"""
    w, h = 800, 400
    img = Image.new("RGB", (w, h), (8, 10, 24))
    _draw_gradient(img, (24, 20, 50), (6, 8, 16))
    owners = all_territory_owners(db or {})
    base = img.convert("RGBA")

    # 1) 고풍 양피지 질감(노이즈 + 은은한 격자)
    try:
        noise = Image.effect_noise((w, h), 26).convert("L")
        noise_rgb = Image.merge("RGB", (noise.point(lambda v: int(150 + v * 0.35)),
                                        noise.point(lambda v: int(138 + v * 0.32)),
                                        noise.point(lambda v: int(110 + v * 0.26))))
        base = Image.blend(base.convert("RGB"), noise_rgb, 0.10).convert("RGBA")
    except Exception:
        pass
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for gx in range(40, w, 40):
        gd.line([(gx, 0), (gx, h)], fill=(255, 255, 255, 10), width=1)
    for gy in range(40, h, 40):
        gd.line([(0, gy), (w, gy)], fill=(255, 255, 255, 10), width=1)
    base = Image.alpha_composite(base, grid)

    # 2) 위(魏)·촉(蜀)·오(吳) 세력 권역 그라데이션
    base = _soft_glow(base, 545, 100, 310, _hex_rgb(FACTION_COLORS["위(魏)"]), 82)
    base = _soft_glow(base, 110, 290, 275, _hex_rgb(FACTION_COLORS["촉(蜀)"]), 82)
    base = _soft_glow(base, 640, 290, 255, _hex_rgb(FACTION_COLORS["오(吳)"]), 82)

    # 3) 보급로 점선 (어두운 밑선 + 밝은 점선)
    routes_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(routes_layer)
    for r in SUPPLY_ROUTES:
        a, b = MAP_COORDS.get(r["a"]), MAP_COORDS.get(r["b"])
        if a and b:
            _draw_dashed_line(rd, a, b, (0, 0, 0, 120), width=4, dash=7, gap=5)
    for r in SUPPLY_ROUTES:
        a, b = MAP_COORDS.get(r["a"]), MAP_COORDS.get(r["b"])
        if a and b:
            _draw_dashed_line(rd, a, b, (245, 214, 132, 165), width=2, dash=7, gap=5)
    base = Image.alpha_composite(base, routes_layer).convert("RGB")
    draw = ImageDraw.Draw(base)

    # 4) 영지 마커 + 이름
    f_node = _get_font(14)
    for ter in TERRITORIES:
        name = ter["name"]
        x, y = MAP_COORDS.get(name, (400, 200))
        own = owners.get(name)
        fill = _hex_rgb(FACTION_COLORS.get(own["faction"], "#64748b")) if own else _hex_rgb(ter["color"])
        _draw_territory_marker(draw, x, y, ter["rank"], fill, own)
        node_label = _label(name, ter["roman"][:10])
        ly = y + 18
        draw.text((x + 1, ly + 1), node_label, font=f_node, fill=(0, 0, 0), anchor="ma")
        draw.text((x, ly), node_label, font=f_node, fill=(248, 250, 252), anchor="ma")

    # 5) 상단 타이틀 띠
    band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for y in range(0, 78):
        a = int(120 * (1 - y / 78))
        bd.line([(0, y), (w, y)], fill=(4, 6, 14, a))
    base = Image.alpha_composite(base.convert("RGBA"), band).convert("RGB")
    draw = ImageDraw.Draw(base)
    draw.text((25, 12), _label("삼국의 서막 천하도", "SAMGUK: DAWN OF THREE KINGDOMS"), font=_get_font(28), fill=(0, 0, 0))
    draw.text((24, 11), _label("삼국의 서막 천하도", "SAMGUK: DAWN OF THREE KINGDOMS"), font=_get_font(28), fill=(251, 191, 36))
    sub_txt = _label(f"15개 영지 · {len(SUPPLY_ROUTES)}개 보급로 · 실시간 점령 현황",
                     f"15 TERRITORIES · {len(SUPPLY_ROUTES)} SUPPLY ROUTES · LIVE")
    draw.text((26, 50), sub_txt, font=_get_font(15), fill=(203, 213, 225))

    # 6) 하단 범례 띠
    legend = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(legend)
    ld.rectangle([0, h - 30, w, h], fill=(6, 9, 18, 205))
    ld.line([(0, h - 30), (w, h - 30)], fill=(251, 191, 36, 90), width=1)
    base = Image.alpha_composite(base.convert("RGBA"), legend).convert("RGB")
    draw = ImageDraw.Draw(base)

    f_leg = _get_font(12)
    lx, ly = 16, h - 15
    # 궁(성곽)
    draw.rectangle([lx, ly - 2, lx + 12, ly + 4], fill=(251, 191, 36))
    draw.rectangle([lx, ly - 7, lx + 3, ly - 1], fill=(251, 191, 36))
    draw.rectangle([lx + 4, ly - 9, lx + 8, ly - 1], fill=(251, 191, 36))
    draw.rectangle([lx + 9, ly - 7, lx + 12, ly - 1], fill=(251, 191, 36))
    draw.text((lx + 16, ly), _label("궁", "PALACE"), font=f_leg, fill=(241, 245, 249), anchor="lm")
    lx += 66
    # 일반영지(방패)
    draw.polygon([(lx, ly - 7), (lx + 10, ly - 7), (lx + 10, ly - 1), (lx + 5, ly + 5), (lx, ly - 1)], fill=(96, 165, 250))
    draw.text((lx + 15, ly), _label("일반영지", "TERRITORY"), font=f_leg, fill=(241, 245, 249), anchor="lm")
    lx += 104
    # 산(삼각)
    draw.polygon([(lx + 5, ly - 8), (lx + 11, ly + 3), (lx, ly + 3)], fill=(148, 163, 184))
    draw.text((lx + 16, ly), _label("산", "MOUNTAIN"), font=f_leg, fill=(241, 245, 249), anchor="lm")
    lx += 86
    for f in FACTIONS:
        col = _hex_rgb(FACTION_COLORS.get(f, "#fbbf24"))
        draw.rounded_rectangle([lx, ly - 6, lx + 12, ly + 6], radius=3, fill=col)
        draw.text((lx + 16, ly), _label(f, {"위(魏)": "WEI", "촉(蜀)": "SHU", "오(吳)": "WU"}.get(f, "FACTION")),
                  font=f_leg, fill=(241, 245, 249), anchor="lm")
        lx += 66
    draw.text((w - 14, ly), _label("점선 = 보급로", "DASHED = SUPPLY ROUTE"), font=f_leg, fill=(245, 214, 132), anchor="rm")

    # 7) 고풍 테두리
    draw.rounded_rectangle([1, 1, w - 2, h - 2], radius=14, outline=(120, 100, 60), width=2)
    return _png_bytes(base)


# ── SVG (한글 폰트 없이도 브라우저에서 한글 100% 렌더 · 캐시 친화) ──
def _svg_cache_headers(resp: Response, max_age: int = 300) -> Response:
    resp.headers["Cache-Control"] = f"public, max-age={max_age}"
    return resp


@app.route("/img/map.png", methods=["GET"])
def img_map():
    if not PIL_AVAILABLE:
        return map_banner_svg()
    with DB_LOCK:
        db = load_db()
    return send_file(render_map_png(db), mimetype="image/png", max_age=30)


@app.route("/img/sword.png", methods=["GET"])
def img_sword():
    if not PIL_AVAILABLE:
        return Response(
            _fallback_svg("신물 단련", "+%s강" % (request.args.get("lv", "0"))),
            mimetype="image/svg+xml",
        )
    tier = request.args.get("tier", "1")
    weapon = request.args.get("weapon", "")
    lv = request.args.get("lv", "0")
    try:
        tier = int(tier)
    except Exception:
        tier = 1
    try:
        lv = int(lv)
    except Exception:
        lv = 0
    return send_file(render_sword_png(tier, weapon, lv), mimetype="image/png", max_age=60)


@app.route("/img/territory/<path:ter_name>.png", methods=["GET"])
def img_territory(ter_name):
    if ter_name not in TERRITORY_MAP:
        return Response("존재하지 않는 영지입니다.", status=404, mimetype="text/plain; charset=utf-8")
    if not PIL_AVAILABLE:
        return territory_svg(ter_name)
    try:
        lv = int(request.args.get("lv", "1"))
    except Exception:
        lv = 1
    return send_file(render_territory_png(ter_name, lv), mimetype="image/png", max_age=60)


@app.route("/img/scene/<name>.jpg", methods=["GET"])
def img_scene(name):
    """[v1.3.0] 씬 아트워크 800×400 JPEG — SCENE_ASSETS 화이트리스트만 허용(경로 이탈 불가), 하루 캐시.
    [v2.2.0] 천하비무 무대 배경 DUEL_STAGE_ASSETS 4종도 함께 허용."""
    filename = SCENE_ASSETS.get(name) or DUEL_STAGE_ASSETS.get(name)
    if not filename:
        return Response("존재하지 않는 씬 이미지입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(SCENE_IMG_DIR, filename)
    if not os.path.isfile(path):
        return Response("씬 이미지 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
    resp = send_file(path, mimetype="image/jpeg", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/img/horse/<name>.jpg", methods=["GET"])
def img_horse(name):
    """[v2.6.0] 명마 유화 카드 10장(800×400 JPEG) — HORSE_ART_KEYS 화이트리스트만 허용(경로 이탈 404), 하루 캐시."""
    filename = HORSE_ART_KEYS.get(name)
    if not filename:
        return Response("존재하지 않는 명마 이미지입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(HORSE_IMG_DIR, filename)
    if not os.path.isfile(path):
        return Response("명마 이미지 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
    resp = send_file(path, mimetype="image/jpeg", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/img/trade/<name>.jpg", methods=["GET"])
def img_trade_icon(name):
    """[v1.5.1] 거래소 자산 아이콘 5종 — TRADE_ICONS 화이트리스트만 허용(경로 이탈 불가), 하루 캐시."""
    if name not in TRADE_ICONS:
        return Response("존재하지 않는 거래 아이콘입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(TRADE_ICON_DIR, name + ".jpg")
    if not os.path.isfile(path):
        return Response("거래 아이콘 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
    resp = send_file(path, mimetype="image/jpeg", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/img/sprite/<name>.webp", methods=["GET"])
def img_sprite(name):
    """[v1.8.3] /전장 원화 스프라이트(idle <key> + 공격 <key>_atk) — SPRITE_KEYS 화이트리스트만 허용(경로 이탈 불가), 하루 캐시."""
    if name not in SPRITE_KEYS:
        return Response("존재하지 않는 스프라이트입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(SPRITE_IMG_DIR, name + ".webp")
    if not os.path.isfile(path):
        return Response("스프라이트 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
    resp = send_file(path, mimetype="image/webp", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/img/vfx/<name>.webp", methods=["GET"])
def img_vfx(name):
    """[v2.1.0] /전장 유화풍 VFX 오버레이 스프라이트 — VFX_SPRITE_KEYS 화이트리스트만 허용(경로 이탈 404), 하루 캐시."""
    if name not in VFX_SPRITE_KEYS:
        return Response("존재하지 않는 VFX 스프라이트입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(VFX_IMG_DIR, name + ".webp")
    if not os.path.isfile(path):
        return Response("VFX 스프라이트 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
    resp = send_file(path, mimetype="image/webp", conditional=True, max_age=86400)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


def _fallback_svg(title: str, subtitle: str) -> str:
    t = html_lib.escape(title)
    s = html_lib.escape(subtitle)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="420" viewBox="0 0 800 420">
      <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0f172a"/><stop offset="100%" stop-color="#334155"/></linearGradient></defs>
      <rect width="800" height="420" fill="url(#g)"/>
      <text x="400" y="210" fill="#fbbf24" font-size="52" font-family="sans-serif" font-weight="bold" text-anchor="middle">{t}</text>
      <text x="400" y="280" fill="#f8fafc" font-size="32" font-family="sans-serif" text-anchor="middle">{s}</text>
    </svg>"""


@app.route("/territory-img/<path:ter_name>.svg", methods=["GET"])
def territory_svg(ter_name):
    ter = TERRITORY_MAP.get(ter_name, {"name": ter_name, "rank": "일반영지", "color": "#2563eb", "roman": "TERRITORY"})
    try:
        lv = max(1, min(TERRITORY_MAX_LEVEL, int(request.args.get("lv", "1"))))
    except Exception:
        lv = 1
    bg = ter["color"]
    name_e = html_lib.escape(ter["name"])
    rank_e = html_lib.escape(ter["rank"])
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="420" viewBox="0 0 800 420">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b1220"/><stop offset="100%" stop-color="{bg}"/>
    </linearGradient>
  </defs>
  <rect width="800" height="420" fill="url(#g)"/>
  <rect x="0" y="0" width="800" height="10" fill="{bg}"/>
  <rect x="28" y="24" width="132" height="40" rx="12" fill="{bg}"/>
  <text x="46" y="52" fill="#0b1220" font-size="22" font-family="sans-serif" font-weight="bold">{rank_e}</text>
  <text x="28" y="150" fill="#f8fafc" font-size="52" font-family="sans-serif" font-weight="bold">{name_e}</text>
  <text x="772" y="150" fill="#fde68a" font-size="30" font-family="sans-serif" font-weight="bold" text-anchor="end">영지 +{lv}강</text>
  <text x="28" y="392" fill="#94a3b8" font-size="20" font-family="sans-serif">SAMGUK: DAWN OF THREE KINGDOMS · {name_e} +{lv}</text>
</svg>"""
    return _svg_cache_headers(Response(svg, mimetype="image/svg+xml"))


@app.route("/map-banner.svg", methods=["GET"])
def map_banner_svg():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="800" height="420" viewBox="0 0 800 420">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#1e1b4b"/><stop offset="100%" stop-color="#0f172a"/></linearGradient></defs>
  <rect width="800" height="420" fill="url(#g)"/>
  <text x="400" y="190" fill="#fbbf24" font-size="50" font-family="sans-serif" font-weight="bold" text-anchor="middle">삼국의 서막 천하도</text>
  <text x="400" y="246" fill="#f8fafc" font-size="24" font-family="sans-serif" text-anchor="middle">15대 거점 · 실시간 점령 및 영지 강화 현황</text>
  <text x="400" y="360" fill="#94a3b8" font-size="18" font-family="sans-serif" text-anchor="middle">/지도 에서 전체 영지 지도를 여십시오</text>
</svg>"""
    return _svg_cache_headers(Response(svg, mimetype="image/svg+xml"))


# ──────────────────────────────────────────────────────────────────────────────
# 7. 웹 페이지 (/지도) · 헬스체크 (/ · /health)
# ──────────────────────────────────────────────────────────────────────────────
MAP_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>삼국의 서막 — 천하 영지 지도</title>
<style>
  /* ══ [v1.9.0] 고지도·전략실 테마 — 따뜻한 양피지 지도 두루마리와 먹 · 주홍 도장 ══ */
  :root { color-scheme: light; --paper:#f3ead8; --paper-2:#e6d5b8; --ink:#2c2015; --ink-soft:#5c4a37;
          --walnut:#5e4630; --walnut-2:#8a6d4b; --cinnabar:#a83226; --brass:#9e762c;
          --shu:#246b45; --wei:#254b82; --wu:#b33627; }
  * { box-sizing: border-box; }
  body { margin:0; padding:16px 12px 44px; color:var(--ink); min-height:100vh;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif;
         background-color:var(--paper);
         background-image:
           radial-gradient(120% 90% at 50% 0%, rgba(255,251,238,.92) 0%, rgba(240,227,203,.42) 46%, rgba(214,193,155,.62) 100%),
           repeating-linear-gradient(0deg, rgba(94,70,48,.05) 0 1px, rgba(0,0,0,0) 1px 4px),
           repeating-linear-gradient(90deg, rgba(94,70,48,.035) 0 1px, rgba(0,0,0,0) 1px 6px),
           linear-gradient(135deg, #f5eddc 0%, #eadcc2 56%, #e6d5b8 100%);
         background-attachment: fixed; }
  .wrap { max-width: 980px; margin: 0 auto; }
  .topnav { display:flex; gap:7px; justify-content:flex-end; flex-wrap:wrap; margin-bottom:10px; }
  .topnav a { display:inline-block; padding:6px 12px; border-radius:4px; font-size:12.5px; font-weight:800;
              color:var(--ink); text-decoration:none; background:#fbf5e8; border:1.5px solid var(--walnut);
              box-shadow:2px 2px 0 rgba(94,70,48,.26); }
  .topnav a.me { background:var(--cinnabar); color:#fff8ec; border-color:#7c2017; }
  .topnav a:active { transform:translate(1px,1px); }
  h1 { font-family:"Batang","Nanum Myeongjo","Times New Roman",Georgia,serif; font-size:24px; line-height:1.25;
       margin:2px 0 5px; color:#241a10; letter-spacing:-.01em; }
  h1 .stamp { display:inline-block; font-family:inherit; font-size:12px; vertical-align:middle; padding:2px 8px 3px; margin-left:7px;
             border-radius:4px; background:var(--cinnabar); color:#fff6e4; letter-spacing:.1em;
             box-shadow:inset 0 0 0 1.5px rgba(255,240,214,.55), 1px 1px 0 rgba(90,20,12,.35); }
  .sub { color:var(--ink-soft); font-size:13px; margin: 0 0 13px; line-height:1.5; }
  .factions { display:grid; grid-template-columns: repeat(3, 1fr); gap:8px; margin-bottom:14px; }
  .faction { border-radius:8px; padding:10px 8px; text-align:center; background:#faf3e4;
             border:1.5px solid var(--walnut-2);
             box-shadow: inset 0 0 0 3px #f4ead7, inset 0 0 0 4px rgba(94,70,48,.32), 0 2px 0 rgba(94,70,48,.18); }
  .faction .fname { font-family:"Batang","Nanum Myeongjo",serif; font-weight:900; font-size:16px; margin-bottom:4px; letter-spacing:.02em; }
  .faction .fnum { font-size:12px; color:#3d2f21; line-height:1.5; }
  .faction .fnum b { color:#1f160d; }
  .faction.lead { border-color:var(--cinnabar); box-shadow: inset 0 0 0 3px #f8ecd8, inset 0 0 0 4px rgba(168,50,38,.5), 0 0 0 1.5px rgba(168,50,38,.35); }
  .grid { display:grid; grid-template-columns: 1fr; gap:12px; }
  @media (min-width: 560px) { .grid { grid-template-columns: repeat(2, 1fr); } }
  @media (min-width: 900px) { .grid { grid-template-columns: repeat(3, 1fr); } }
  .card { background:#fbf5e8; border:1.5px solid var(--walnut); border-radius:6px; overflow:hidden;
          box-shadow: inset 0 0 0 3px #f5ecda, inset 0 0 0 4px rgba(94,70,48,.26), 0 3px 0 rgba(94,70,48,.16); }
  .card .art { position:relative; border-bottom:1.5px solid var(--walnut-2); }
  .card img { width:100%; height:auto; display:block; background:var(--paper-2); aspect-ratio: 800 / 400; object-fit:cover;
              filter: sepia(.14) saturate(.96) contrast(1.02); }
  .badge { position:absolute; top:8px; left:8px; font-size:11px; font-weight:900; letter-spacing:.04em;
           padding:3px 9px; border-radius:3px; color:#fff8ec;
           box-shadow:0 1px 0 rgba(0,0,0,.28), inset 0 0 0 1px rgba(255,244,224,.45); }
  .lv { position:absolute; top:8px; right:8px; font-size:12px; font-weight:900; padding:3px 8px; border-radius:3px;
        background:#fbf2dd; color:#6e4208; border:1.5px solid var(--brass); box-shadow:0 1px 0 rgba(0,0,0,.18); }
  .body { padding:10px 12px 12px; }
  .name { font-family:"Batang","Nanum Myeongjo",serif; font-size:18px; font-weight:900; color:#241a10;
          display:flex; align-items:center; justify-content:space-between; gap:6px; }
  .name small { font-family:"Apple SD Gothic Neo","Noto Sans KR",sans-serif; font-size:12px; color:#6b563f; font-weight:700; }
  .meta { font-size:13px; color:#3f3021; margin-top:5px; }
  .meta b { color:#1f160d; }
  .empty { color:#6b563f; font-style:italic; }
  .owner-w { color:var(--wei); font-weight:900; } .owner-s { color:var(--shu); font-weight:900; } .owner-o { color:var(--wu); font-weight:900; }
  footer { margin-top:20px; padding-top:10px; font-size:12px; color:var(--ink-soft); text-align:center; line-height:1.7;
           border-top:1.5px solid rgba(94,70,48,.45); }
  .name, .meta, .faction .fnum { word-break:keep-all; }
</style>
</head>
<body>
<div class="wrap">
  <nav class="topnav">
    <a class="me" href="/지도">🗺️ 지도</a>
    <a href="/거래소">🏪 거래소</a>
    <a href="/전장">⚔️ 전장</a>
  </nav>
  <h1>🗺️ 삼국의 서막 — 천하 영지 지도 <span class="stamp">천하대세</span></h1>
  <p class="sub">총 15개 영지 (산 &lt; 일반영지 &lt; 궁) · 점령 세력 · 영지 강화 +Lv 실시간 현황</p>

  <div class="factions">
    {% for f in factions %}
    <div class="faction {% if f.lead %}lead{% endif %}">
      <div class="fname" style="color: {{ f.map_color }};">{{ f.name }}</div>
      <div class="fnum">주간 점수 <b>{{ f.score }}점</b><br>주군 {{ f.players }}명 · 영지 {{ f.territories }}곳</div>
    </div>
    {% endfor %}
  </div>

  <div class="grid">
    {% for c in cards %}
    <div class="card">
      <div class="art">
        <img src="{{ c.img }}" alt="{{ c.name }} 영지 이미지" loading="lazy">
        <span class="badge" style="background: {{ c.rank_color }};">{{ c.rank }}</span>
        <span class="lv">{{ c.lv_text }}</span>
      </div>
      <div class="body">
        <div class="name">{{ c.name }} <small>{{ c.rank }}</small></div>
        <div class="meta">점령군: {% if c.occupied %}<b class="{{ c.owner_cls }}">{{ c.owner }}</b>{% else %}<span class="empty">무주지 (미점령)</span>{% endif %}</div>
      </div>
    </div>
    {% endfor %}
  </div>

  <footer>
    삼국의 서막 · 갱신 시각 {{ updated }} (KST)<br>
    영지 강화 1회 1,000만 골드 고정 (최대 +10강)<br>
    매주 월요일 00시(KST) 주간 점수·영지 점령 초기화 (첫 영지 초기화: 2027-01-04)
  </footer>
</div>
</body>
</html>
"""


def _owner_cls(faction: str) -> str:
    if "위" in faction:
        return "owner-w"
    if "촉" in faction:
        return "owner-s"
    if "오" in faction:
        return "owner-o"
    return ""


@app.route("/지도", methods=["GET"])
def world_map():
    now = now_ts()
    with DB_LOCK:
        db = load_db()
        if refresh_weeks(db, now):
            save_db(db)  # 주차 전환으로 실제로 바뀐 경우에만 저장 (평시 /지도는 Upstash SET 생략)
        owners = all_territory_owners(db)
        totals = faction_totals(db)

    best_score = max((v["score"] for v in totals.values()), default=0)
    factions = []
    map_faction_ink = {"촉(蜀)": "#246b45", "위(魏)": "#254b82", "오(吳)": "#b33627"}
    for f in FACTIONS:
        v = totals[f]
        factions.append({
            "name": f,
            "color": FACTION_COLORS.get(f, "#fbbf24"),
            "map_color": map_faction_ink.get(f, "#5e4630"),
            "score": v["score"],
            "players": v["players"],
            "territories": v["territories"],
            "lead": best_score > 0 and v["score"] == best_score,
        })

    rank_color = {"산": "#6b5a3e", "일반영지": "#254b82", "궁": "#a83226"}
    cards = []
    for ter in TERRITORIES:
        name = ter["name"]
        own = owners.get(name)
        level = own["level"] if own else 1
        cards.append({
            "name": name,
            "rank": ter["rank"],
            "rank_color": rank_color.get(ter["rank"], "#64748b"),
            "level": level if own else 0,
            "occupied": bool(own),
            "owner": f"{own['name']} ({own['faction']})" if own else "",
            "owner_cls": _owner_cls(own["faction"]) if own else "",
            "supply": fmt_gold(territory_supply_value(name, level if own else 0)),
            "img": f"/img/territory/{urllib.parse.quote(name)}.png?lv={level if own else 1}",
        })
    # 무주지는 레벨 표시 0 대신 "영지 +0강"? → 점령 전에는 +0강 표시 (깔끔하게 '미점령')
    for c in cards:
        c["lv_text"] = f"영지 +{c['level']}강" if c["occupied"] else "미점령"

    html_text = render_template_string(
        MAP_PAGE_TEMPLATE,
        factions=factions,
        cards=cards,
        updated=kst_now(now).strftime("%Y-%m-%d %H:%M"),
    )
    return Response(html_text, mimetype="text/html", headers={"Cache-Control": "no-store"})


@app.route("/", methods=["GET"])
def home():
    return "Samguk Bot Server is running!", 200


@app.route("/health", methods=["GET"])
def health():
    with DB_LOCK:
        db = load_db()  # upstash 모드면 첫 호출에 원격 GET 1회 → players 수로 복원 여부 즉시 확인
        backend = storage_backend()
        if backend == "upstash":
            storage_ok = _last_storage_error is None
            storage_loaded = bool(_loaded_from_remote)
            storage_error = _last_storage_error
        else:
            storage_ok = True
            storage_loaded = True
            storage_error = None
        trade_pending = sum(
            1 for o in _trade_offers_list(db)
            if isinstance(o, dict) and o.get("status") == "pending"
        )
        # [v2.2.1] 1회성 전장 초기화 검증용 비밀 없는 집계값만 노출 (이름·UID·토큰·비밀 필드 0)
        arena_reset_marker = _arena_reset_marker(db)
        # [v2.5.1] 1회성 현철·용린석 정산 보상 — 집계 수치만 노출 (이름·UID·토큰 0)
        legacy_comp_marker = _legacy_comp_marker(db)
        _rs = db.get(DUEL_RANKING_STATE_KEY) if isinstance(db.get(DUEL_RANKING_STATE_KEY), dict) else {}
        _cs = _rs.get("legacy_material_comp_summary") if isinstance(_rs.get("legacy_material_comp_summary"), dict) else {}
        legacy_comp_stats = {
            "players": max(0, _safe_int(_cs.get("players_compensated", 0), 0)),
            "iron": max(0, _safe_int(_cs.get("iron_converted", 0), 0)),
            "food": max(0, _safe_int(_cs.get("food_granted", 0), 0)),
            "dragon_stone": max(0, _safe_int(_cs.get("dragon_stone_converted", 0), 0)),
            "gold": max(0, _safe_int(_cs.get("gold_granted", 0), 0)),
            "offers_refunded": max(0, _safe_int(_cs.get("legacy_offers_refunded", 0), 0)),
        }
        arena_score_total = sum(max(0, _safe_int(p.get("duel_season_score", 0), 0)) for p in player_values(db))
        arena_wins_total = sum(max(0, _safe_int(p.get("duel_wins", 0), 0)) for p in player_values(db))
        arena_pvp_rooms = len(db.get(PVP_ROOMS_KEY) or {}) if isinstance(db.get(PVP_ROOMS_KEY), dict) else 0
        week_score_total = sum(max(0, _safe_int(p.get("week_score", 0), 0)) for p in player_values(db))
    now = now_ts()
    # [v2.8.0] 👑 천자 하사 집계(읽기 전용 · 이름·UID·토큰 0)
    _rg_st = db.get(ROYAL_GRANT_STATE_KEY) if isinstance(db.get(ROYAL_GRANT_STATE_KEY), dict) else {}
    _rg_today = len(_royal_grant_entries_for(db, today_kst(now)))
    lore_total = sum(len(v) for v in WEAPON_LORE.values())
    payload = {
        "status": "ok",
        "storage_backend": backend,
        "storage_ok": storage_ok,
        "storage_loaded": storage_loaded,
        "storage_error": storage_error,
        "service": "삼국의 서막 (Samguk Bot)",
        "version": APP_VERSION,
        "time": now,
        "time_kst": kst_now(now).strftime("%Y-%m-%d %H:%M:%S"),
        "players": player_count(db),
        "territories": len(TERRITORIES),
        "territory_reset_start_week": TERRITORY_RESET_START_WEEK,
        "weapons": len(WEAPONS_T1),
        "scenes": len(SCENE_ASSETS),
        "weapon_lore": lore_total,
        "supply_routes": len(SUPPLY_ROUTES),
        "supply_routes_connected": supply_routes_connected(),
        "pillow": PIL_AVAILABLE,
        "korean_font": korean_font_available(),
        "trade_pending": trade_pending,
        "save_file": os.path.abspath(SAVE_FILE),
        "arena_reset_version": ARENA_RESET_VERSION,
        "arena_reset_marker_ok": arena_reset_marker == ARENA_RESET_VERSION,
        "arena_reset_applied_on_boot": bool(_arena_reset_applied_on_boot),
        "legacy_comp_version": LEGACY_MATERIAL_COMP_VERSION,
        "legacy_comp_marker_ok": legacy_comp_marker == LEGACY_MATERIAL_COMP_VERSION,
        "legacy_comp_applied_on_boot": bool(_legacy_comp_applied_on_boot),
        "legacy_comp_players": legacy_comp_stats["players"],
        "legacy_comp_iron": legacy_comp_stats["iron"],
        "legacy_comp_food": legacy_comp_stats["food"],
        "legacy_comp_dragon_stone": legacy_comp_stats["dragon_stone"],
        "legacy_comp_gold": legacy_comp_stats["gold"],
        "legacy_comp_offers_refunded": legacy_comp_stats["offers_refunded"],
        "arena_score_total": arena_score_total,
        "arena_wins_total": arena_wins_total,
        "arena_pvp_rooms": arena_pvp_rooms,
        "week_score_total": week_score_total,
        "royal_grant_entries_today": _rg_today,
        "royal_grant_last_settled_date": str(_rg_st.get("last_settled_date") or ""),
        # [v2.9.0] ⏳ 녹봉 상수(개인정보 0)
        "stipend_per_hour": STIPEND_GOLD_PER_HOUR,
        "stipend_max_hours": STIPEND_MAX_HOURS,
        # [v2.9.1] ⚔️ 영지쟁탈 상수(개인정보 0)
        "contest_daily_limit": DAILY_CONTEST_LIMIT,
        "contest_win_gold": CONTEST_WIN_GOLD,
        # [v2.10.1] 🔥 검판매가 전체 2배 — 1티어 20강 판매가 상수(개인정보 0)
        "sell_price_t1_max": SELL_PRICES[20],
    }
    return jsonify(payload), 200


# ──────────────────────────────────────────────────────────────────────────────
# 7-B. [v1.6.0] 명장 공방 — 솔로 턴제 제작 미니게임 (카톡 버튼 턴제)
#   은우님 선택: "돈버는 콘텐츠 하나만 더 … 좀 시간 길게 보낼 수 있게" → "다른 거 혼자 즐길 수도 있는 거"
#   → "🔥 명장 공방 (직접 온도·조합 맞춰 명품 만들어 납품)" → "💬 카톡 명령어 (채팅 버튼으로 턴제 온도·타격 진행)"
#   · 기존 대장간(철강화·파방제작·숫돌)과 완전 별개 — 대장간은 '대장간', 이 공방은 '공방'/'제작'.
#   · 대장간·거래소·군령·영지쟁탈·전쟁·약탈·의뢰·토벌·비밀 명령과 절대 충돌하지 않는다.
# ──────────────────────────────────────────────────────────────────────────────
def craft_level_from_xp(xp) -> int:
    """숙련 XP → 장인 등급 (1~6). Lv.1 0 / Lv.2 80 / Lv.3 200 / Lv.4 380 / Lv.5 600 / Lv.6 명장 900."""
    xp = max(0, _safe_int(xp, 0))
    lv = 1
    for i, need in enumerate(WORKSHOP_LEVEL_MIN_XP, start=1):
        if xp >= need:
            lv = i
    return lv


def _workshop_level_text(xp) -> str:
    xp = max(0, _safe_int(xp, 0))
    lv = craft_level_from_xp(xp)
    if lv >= WORKSHOP_MAX_LEVEL:
        return f"Lv.{lv} 명장 ({xp:,} XP · 최고 경지)"
    return f"Lv.{lv} ({xp:,}/{WORKSHOP_LEVEL_MIN_XP[lv]:,} XP)"


def _ws_mult_label(mult) -> str:
    s = f"{float(mult):.2f}".rstrip("0")
    if s.endswith("."):
        s += "0"
    return s


def workshop_delivery_gold(base: int, mult) -> int:
    """등급 기본 대금 × 도안 배율 → 만 원 단위 반올림 (부동소수 오차 없는 Decimal 반올림)."""
    raw = Decimal(int(base)) * Decimal(str(mult))
    man = (raw / Decimal(10_000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(man) * 10_000


def workshop_grade_for_quality(quality) -> tuple:
    """품질(0~100) → (등급, 기본 대금, 기본 XP). 0~39 하품 / 40~59 양품 / 60~79 상품 / 80~94 명품 / 95~100 전설."""
    q = max(0, min(100, _safe_int(quality, 0)))
    for name, hi, base, xp in WORKSHOP_GRADES:
        if q <= hi:
            return name, base, xp
    name, _hi, base, xp = WORKSHOP_GRADES[-1]
    return name, base, xp


def workshop_daily_gold(player: dict, now: int) -> tuple:
    """(오늘 이미 받은 납품 수익, 남은 일일 한도) — KST 날짜가 바뀌면 자동 초기화."""
    used = max(0, _safe_int(player.get("craft_gold_today", 0), 0))
    if player.get("craft_date") != today_kst(now):
        return 0, WORKSHOP_DAILY_GOLD_CAP
    used = min(used, WORKSHOP_DAILY_GOLD_CAP)
    return used, WORKSHOP_DAILY_GOLD_CAP - used


def _ws_bp_by_id(bp_id):
    try:
        return WORKSHOP_BLUEPRINT_MAP.get(int(bp_id))
    except Exception:
        return None


def _ws_find_bp(arg: str):
    """숫자(1~8) 또는 도안 이름(공백 무시: '청동 단도' = '청동단도')으로 도안 찾기."""
    a = "".join(str(arg or "").split())
    if not a:
        return None
    if a.isdigit():
        return _ws_bp_by_id(int(a))
    for bp in WORKSHOP_BLUEPRINTS:
        if "".join(bp["name"].split()) == a:
            return bp
    return None


def _ws_bar(value, maximum, width: int = 10) -> str:
    if not maximum or maximum <= 0:
        frac = 0.0
    else:
        frac = max(0.0, min(1.0, float(value) / float(maximum)))
    filled = max(0, min(width, int(round(frac * width))))
    return "█" * filled + "░" * (width - filled)


def _ws_temp_bar(temp) -> str:
    frac = (float(temp) - WORKSHOP_TEMP_MIN) / float(WORKSHOP_TEMP_MAX - WORKSHOP_TEMP_MIN)
    filled = max(0, min(10, int(round(max(0.0, min(1.0, frac)) * 10))))
    return "█" * filled + "░" * (10 - filled)


def _workshop_clamp_temp(t) -> int:
    return max(WORKSHOP_TEMP_MIN, min(WORKSHOP_TEMP_MAX, int(t)))


def _ws_roll(lo: int, hi: int) -> int:
    """_rng() 기반 정수 굴림 — 테스트에서 rng(v)로 완전히 결정적으로 고정할 수 있다."""
    lo, hi = int(lo), int(hi)
    if hi <= lo:
        return lo
    return max(lo, min(hi, lo + int(_rng() * (hi - lo + 1))))


def _ws_forge_qrs() -> list:
    return [qr("공방 풀무"), qr("공방 조절"), qr("공방 강타"), qr("공방 정밀"), qr("공방 식히기"), qr("공방 포기")]


def _ws_menu_qrs(player: dict) -> list:
    """열린 도안의 '제작 N' 바로가기 + '공방 도감'(+ 여유 있으면 '내정보') — 최대 10개."""
    lv = craft_level_from_xp(player.get("craft_xp", 0))
    out = [qr(f"제작 {bp['id']}") for bp in WORKSHOP_BLUEPRINTS if bp["req_level"] <= lv]
    out.append(qr("공방 도감"))
    if len(out) < 10:
        out.append(qr("내정보"))
    return out[:10]


def _workshop_session_view(player: dict):
    """진행 중 세션을 안전하게 정규화해 (session, bp) 반환. 없거나 손상이면 (None, None)."""
    s = player.get("workshop_session")
    if not isinstance(s, dict):
        if s is not None:
            player["workshop_session"] = None
        return None, None
    bp = _ws_bp_by_id(s.get("bp_id"))
    if bp is None:
        player["workshop_session"] = None
        return None, None
    s["bp_id"] = bp["id"]
    s["temp"] = _workshop_clamp_temp(_safe_int(s.get("temp", WORKSHOP_START_TEMP), WORKSHOP_START_TEMP))
    s["progress"] = max(0, min(bp["target_progress"], _safe_int(s.get("progress", 0), 0)))
    s["durability"] = max(0, min(100, _safe_int(s.get("durability", 100), 100)))
    s["turns_left"] = max(0, min(bp["max_turns"], _safe_int(s.get("turns_left", bp["max_turns"]), bp["max_turns"])))
    s["quality"] = max(0, min(100, _safe_int(s.get("quality", 30), 30)))
    s["combo"] = max(0, _safe_int(s.get("combo", 0), 0))
    if s.get("phase") not in ("forge", "quench"):
        s["phase"] = "forge"
    if not isinstance(s.get("last_event"), str):
        s["last_event"] = ""
    return s, bp


def _cmd_workshop_entry(player, now, note: str = ""):
    """명장 공방 입구(대기) — workshop.jpg 카드 + 장인 등급·XP·오늘 수익/한도·도감 수·도안 8종."""
    lv = craft_level_from_xp(player.get("craft_xp", 0))
    xp = max(0, _safe_int(player.get("craft_xp", 0), 0))
    used, _remain = workshop_daily_gold(player, now)
    codex = player.get("craft_codex") if isinstance(player.get("craft_codex"), dict) else {}
    registered = sum(
        1 for bp in WORKSHOP_BLUEPRINTS
        if isinstance(codex.get(str(bp["id"])), dict)
        and _safe_int(codex[str(bp["id"])].get("count", 0), 0) > 0
    )
    food_have = max(0, _safe_int(player.get("food", 0), 0))
    lines = ["🔨 [명장 공방 — 천하제일 대장공방]"]
    if note:
        lines.append(f"• {note}")
    lines.append(f"• 장인 등급: {_workshop_level_text(xp)} · 보유 군량 {food_have:,}석")
    lines.append(f"• 오늘 납품 수익: {fmt_gold(used)} / 5,000만 G · 도감 {registered}/{len(WORKSHOP_BLUEPRINTS)}")
    for bp in WORKSHOP_BLUEPRINTS:
        lock = "" if lv >= bp["req_level"] else f" 🔒Lv.{bp['req_level']} 필요"
        cost = f" · 군량 {bp['cost_food']}석" if bp["cost_food"] > 0 else ""
        bonus = f" · 전설 보너스 +{bp['legend_bonus']}" if bp["legend_bonus"] > 0 else ""
        lines.append(
            f"{bp['id']}) {bp['name']}{lock} · Lv.{bp['req_level']} · {bp['temp_min']}~{bp['temp_max']}℃ · "
            f"{bp['max_turns']}턴 · ×{_ws_mult_label(bp['mult'])}{cost}{bonus}"
        )
    lines.append("• 턴마다 화로가 식습니다(-20~35℃). 적정 온도에서 '강타'·'정밀'로 진척을 올리고, 검신이 완성되면 담금질 재료를 고르십시오.")
    lines.append("• 명령: '제작 1'~'제작 8' 또는 '제작 청동 단도' · '공방 도감' (※ 파괴방지권은 '파방제작')")
    return kakao_text("\n".join(lines), _ws_menu_qrs(player), scene="workshop")


def _cmd_workshop_codex(player, now):
    """공방 도감 — 도안 8종의 최고 품질·등급·제작 횟수·최초/전설 보너스 수령 여부."""
    lv = craft_level_from_xp(player.get("craft_xp", 0))
    codex = player.get("craft_codex") if isinstance(player.get("craft_codex"), dict) else {}
    registered = 0
    lines = ["📖 [명장 공방 도감 — 도안별 최고 기록]"]
    for bp in WORKSHOP_BLUEPRINTS:
        e = codex.get(str(bp["id"]))
        if isinstance(e, dict) and _safe_int(e.get("count", 0), 0) > 0:
            registered += 1
            marks = f"첫완성{'✓' if e.get('first_rewarded') else '-'} · 전설{'✓' if e.get('legend_rewarded') else '-'}"
            lines.append(
                f"{bp['id']}) {bp['name']} — 최고 품질 {_safe_int(e.get('best_q', 0), 0)} ({e.get('best_grade', '—')}) · "
                f"제작 {_safe_int(e.get('count', 0), 0)}회 · {marks}"
            )
        else:
            lock = f" 🔒Lv.{bp['req_level']}" if lv < bp["req_level"] else ""
            cost = f" · 군량 {bp['cost_food']}석" if bp["cost_food"] > 0 else ""
            lines.append(
                f"{bp['id']}) {bp['name']}{lock} — 미등록 · Lv.{bp['req_level']} · {bp['temp_min']}~{bp['temp_max']}℃ · "
                f"×{_ws_mult_label(bp['mult'])}{cost}"
            )
    lines.append(
        f"• 등록 도안 {registered}/{len(WORKSHOP_BLUEPRINTS)} · 제작 {int(player.get('craft_count', 0) or 0)}회 · "
        f"전설 {int(player.get('craft_legend_count', 0) or 0)}회"
    )
    lines.append(
        f"• 도감 보너스(일일 5,000만 G 한도와 별도 · 도안당 1회): 최초 완성 +{fmt_gold(WORKSHOP_FIRST_CRAFT_BONUS)} · "
        f"첫 전설 +{fmt_gold(WORKSHOP_FIRST_LEGEND_BONUS)}"
    )
    return kakao_text(
        "\n".join(lines),
        [qr("공방"), qr(f"제작 {WORKSHOP_BLUEPRINTS[0]['id']}"), qr("공방 도감"), qr("내정보")],
        scene="workshop",
    )


def _cmd_workshop_forge_status(player, now, header: str = "", note: str = ""):
    """불리는 중(forge) 상태 — 온도·진척·내구 게이지와 행동 버튼."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return _cmd_workshop_entry(player, now, note=note)
    if s["phase"] == "quench":
        return _cmd_workshop_quench_prompt(player, now, header=header, note=note)
    lines = [f"🔥 [명장 공방 — {bp['name']} · 불리는 중]"]
    if header:
        lines.append(header)
    if note:
        lines.append(f"• {note}")
    ev = s.get("last_event") or ""
    if ev:
        lines.append(f"⚡ {ev}")
    lines.append(f"🔥 온도 [{_ws_temp_bar(s['temp'])}] {s['temp']}℃ · 적정 {bp['temp_min']}~{bp['temp_max']}℃")
    lines.append(f"⚒️ 진척 [{_ws_bar(s['progress'], bp['target_progress'])}] {s['progress']}/{bp['target_progress']}")
    lines.append(f"🛡️ 내구 [{_ws_bar(s['durability'], 100)}] {s['durability']}/100")
    lines.append(f"💎 품질 {s['quality']}/100 · 🔥 콤보 {s['combo']} · ⏳ 남은 턴 {s['turns_left']}/{bp['max_turns']}")
    lines.append("• 적정 온도에서 '공방 강타'·'공방 정밀'이 콤보와 품질을 올립니다.")
    return kakao_text("\n".join(lines), _ws_forge_qrs(), scene="workshop_forge")


def _cmd_workshop_quench_prompt(player, now, header: str = "", note: str = ""):
    """담금질(quench) 단계 — 장인의 안내(힌트)와 찬물·기름·소금물 선택 버튼."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return _cmd_workshop_entry(player, now, note=note)
    lines = [f"💧 [명장 공방 — {bp['name']} · 담금질]"]
    if header:
        lines.append(header)
    lines.append("검신이 완성되었습니다! 붉게 달군 검을 담금통에 담그십시오.")
    if note:
        lines.append(f"• {note}")
    lines.append(f"💎 품질 {s['quality']}/100 · 🛡️ 내구 {s['durability']}/100 · ⏳ 남은 턴 {s['turns_left']}/{bp['max_turns']}")
    lines.append(f"🧪 장인의 안내: {bp['hint']}")
    lines.append("담금질 재료를 고르십시오 — 찬물 · 기름 · 소금물")
    return kakao_text(
        "\n".join(lines),
        [qr("찬물"), qr("기름"), qr("소금물"), qr("공방 포기")],
        scene="workshop_quench",
    )


def _cmd_workshop_status(player, now, note: str = ""):
    """'공방'/'제작' — 진행 중이면 현재 단계 상태, 아니면 입구."""
    s, _bp = _workshop_session_view(player)
    if s is None:
        return _cmd_workshop_entry(player, now, note=note)
    if s["phase"] == "quench":
        return _cmd_workshop_quench_prompt(player, now, note=note)
    return _cmd_workshop_forge_status(player, now, note=note)


def _workshop_gust(s: dict) -> str:
    """~15% 화로 돌풍 — +60℃ 불길 / -45℃ 찬 바람 / 품질 +4 곱은 불꽃."""
    if _rng() >= WORKSHOP_GUST_RATE:
        return ""
    kind = int(_rng() * 3)
    if kind <= 0:
        before = s["temp"]
        s["temp"] = _workshop_clamp_temp(before + 60)
        return f"화로 돌풍! 불길이 치솟아 온도 {s['temp'] - before:+d}℃ → {s['temp']}℃"
    if kind == 1:
        before = s["temp"]
        s["temp"] = _workshop_clamp_temp(before - 45)
        return f"찬 바람! 화로로 바람이 새어 온도 {s['temp'] - before:+d}℃ → {s['temp']}℃"
    before = s["quality"]
    s["quality"] = min(100, before + 4)
    return f"곱은 불꽃! 쇠결이 고와져 품질 {s['quality'] - before:+d}"


def _cmd_workshop_forge_action(player, action: str, now):
    """풀무·조절·강타·정밀·식히기 — 1턴 소모. 시작 시 화로 냉각(-20~35℃) → 행동 → 결과 판정."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return _cmd_workshop_entry(player, now)
    if s["phase"] != "forge":
        return _cmd_workshop_quench_prompt(
            player, now,
            note="검신이 완성되었습니다 — 담금질 재료(찬물·기름·소금물)를 고르십시오.",
        )
    if s["turns_left"] <= 0:
        return _workshop_finish(
            player, bp, s["quality"], now,
            reason="⏳ 남은 턴이 모두 지나 검을 완성하지 못했습니다 — 하품으로 마감합니다.",
            forced_hahpum=True,
        )

    temp = s["temp"]
    progress = s["progress"]
    durability = s["durability"]
    quality = s["quality"]
    combo = s["combo"]
    turns_left = s["turns_left"] - 1

    cool = _ws_roll(20, 35)
    temp = _workshop_clamp_temp(temp - cool)
    in_window = bp["temp_min"] <= temp <= bp["temp_max"]
    cool_txt = f"화로 냉각 -{cool}℃"
    s["last_event"] = ""

    if action == "풀무":
        gain = _ws_roll(130, 160)
        before = temp
        temp = _workshop_clamp_temp(temp + gain)
        result = f"🔥 풀무질! 온도 +{temp - before}℃ ({cool_txt}) → {temp}℃"
    elif action == "조절":
        mid = (bp["temp_min"] + bp["temp_max"]) // 2
        bonus = 0
        if in_window:
            bonus = 2
            quality = min(100, quality + bonus)
        before = temp
        if temp < mid:
            step = _ws_roll(55, 75)
            temp = min(mid, temp + step)
        elif temp > mid:
            step = _ws_roll(65, 85)
            temp = max(mid, temp - step)
        temp = _workshop_clamp_temp(temp)
        delta = temp - before
        result = f"🎯 불 조절! 온도 {delta:+d}℃ ({cool_txt}) → {temp}℃"
        if bonus:
            result += " · 품질 +2 (이미 적정 온도)"
    elif action == "강타":
        gain_p = _ws_roll(30, 42)
        progress = min(bp["target_progress"], progress + gain_p)
        if in_window:
            qb = 10 + min(10, combo * 2)
            durability = max(0, durability - 16)
            quality = min(100, quality + qb)
            combo += 1
            result = f"🔨 강타! ✅ 적정 온도! 진척 +{gain_p} · 내구 -16 · 품질 +{qb} (콤보 {combo})"
        else:
            durability = max(0, durability - 26)
            quality = max(0, quality - 6)
            combo = 0
            result = f"🔨 강타! ❌ 온도 이탈! 진척 +{gain_p} · 내구 -26 · 품질 -6 · 콤보 초기화"
    elif action == "정밀":
        gain_p = _ws_roll(18, 26)
        progress = min(bp["target_progress"], progress + gain_p)
        if in_window:
            qb = 14 + min(10, combo * 2)
            durability = max(0, durability - 8)
            quality = min(100, quality + qb)
            combo += 1
            result = f"⚔️ 정밀타! ✅ 적정 온도! 진척 +{gain_p} · 내구 -8 · 품질 +{qb} (콤보 {combo})"
        else:
            durability = max(0, durability - 14)
            quality = max(0, quality - 3)
            combo = 0
            result = f"⚔️ 정밀타! ❌ 온도 이탈! 진척 +{gain_p} · 내구 -14 · 품질 -3 · 콤보 초기화"
    else:  # 식히기
        drop = _ws_roll(110, 140)
        before = temp
        temp = _workshop_clamp_temp(temp - drop)
        dur_before = durability
        durability = min(100, durability + 8)
        result = f"💧 식히기! 온도 -{before - temp}℃ ({cool_txt}) → {temp}℃ · 내구 +{durability - dur_before}"

    s.update({
        "temp": temp, "progress": progress, "durability": durability,
        "quality": quality, "combo": combo, "turns_left": turns_left,
    })

    if progress >= bp["target_progress"] and durability > 0:
        s["phase"] = "quench"
        return _cmd_workshop_quench_prompt(player, now, header=result)
    if durability <= 0:
        return _workshop_finish(
            player, bp, quality, now,
            reason=f"🛡️ 내구도가 0이 되어 검이 부러졌습니다 — 하품으로 마감합니다.\n{result}",
            forced_hahpum=True,
        )
    if turns_left <= 0 and progress < bp["target_progress"]:
        return _workshop_finish(
            player, bp, quality, now,
            reason=f"⏳ 남은 턴이 모두 지나 검을 완성하지 못했습니다 — 하품으로 마감합니다.\n{result}",
            forced_hahpum=True,
        )

    gust = _workshop_gust(s)
    if gust:
        s["last_event"] = gust
    return _cmd_workshop_forge_status(player, now, header=result)


def _cmd_workshop_quench(player, choice: str, now):
    """담금질 선택 — 도안 재료와 같으면 품질 +15(완벽한 담금질!), 다르면 -10(미세 균열)."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return _cmd_workshop_entry(player, now)
    if s["phase"] != "quench":
        return _cmd_workshop_forge_status(
            player, now,
            header="☝️ 아직 검을 불리는 중입니다 — 담금질 재료(찬물·기름·소금물)는 검신이 완성된 뒤에 고릅니다.",
        )
    quality = s["quality"]
    if choice == bp["quench"]:
        quality = min(100, quality + 15)
        reason = f"💧 담금질: {choice} — 완벽한 담금질! 품질 +15"
    else:
        quality = max(0, quality - 10)
        reason = f"💥 담금질: {choice} — 미세 균열이 생겼습니다! 품질 -10"
    return _workshop_finish(player, bp, quality, now, reason=reason)


def _workshop_finish(player, bp, quality, now, reason: str = "", forced_hahpum: bool = False):
    """납품 마감 — 등급 판정 · 일일 한도(5,000만 G) · 도감 최초/전설 보너스 · XP · 레벨업 · 세션 종료."""
    quality = max(0, min(100, _safe_int(quality, 0)))
    if forced_hahpum:
        quality = min(quality, WORKSHOP_HAHPUM_QUALITY_CAP)
    grade, base, xp_base = workshop_grade_for_quality(quality)

    raw_gold = workshop_delivery_gold(base, bp["mult"])
    today = today_kst(now)
    if player.get("craft_date") != today:
        player["craft_date"] = today
        player["craft_gold_today"] = 0
    used_before = max(0, _safe_int(player.get("craft_gold_today", 0), 0))
    remaining = max(0, WORKSHOP_DAILY_GOLD_CAP - used_before)
    paid = min(raw_gold, remaining)
    capped = paid < raw_gold
    player["craft_gold_today"] = used_before + paid

    codex = player.get("craft_codex")
    if not isinstance(codex, dict):
        codex = {}
        player["craft_codex"] = codex
    key = str(bp["id"])
    entry = codex.get(key)
    if not isinstance(entry, dict):
        entry = {}
    first_bonus = 0
    if not entry.get("first_rewarded"):
        first_bonus = WORKSHOP_FIRST_CRAFT_BONUS
        entry["first_rewarded"] = True
    legend_bonus_gold = 0
    if grade == "전설" and not entry.get("legend_rewarded"):
        legend_bonus_gold = WORKSHOP_FIRST_LEGEND_BONUS
        entry["legend_rewarded"] = True
    entry["legend_rewarded"] = bool(entry.get("legend_rewarded", False))
    prev_best = _safe_int(entry.get("best_q", -1), -1)
    entry["count"] = max(0, _safe_int(entry.get("count", 0), 0)) + 1
    if quality > prev_best:
        entry["best_q"] = quality
        entry["best_grade"] = grade
    if "best_q" not in entry:
        entry["best_q"] = quality
    if "best_grade" not in entry:
        entry["best_grade"] = grade
    codex[key] = entry

    xp_gain = xp_base + (WORKSHOP_IRON_XP_BONUS if bp.get("cost_food", 0) > 0 else 0)
    old_xp = max(0, _safe_int(player.get("craft_xp", 0), 0))
    old_lv = craft_level_from_xp(old_xp)
    new_xp = old_xp + xp_gain
    player["craft_xp"] = new_xp
    new_lv = craft_level_from_xp(new_xp)
    player["craft_count"] = max(0, _safe_int(player.get("craft_count", 0), 0)) + 1
    if grade == "전설":
        player["craft_legend_count"] = max(0, _safe_int(player.get("craft_legend_count", 0), 0)) + 1

    bonus_total = first_bonus + legend_bonus_gold
    player["gold"] = max(0, _safe_int(player.get("gold", 0), 0)) + paid + bonus_total
    player["workshop_session"] = None

    scene = "workshop_legend" if grade in ("명품", "전설") else "workshop"
    icon = WORKSHOP_GRADE_ICONS.get(grade, "🔹")
    lines = [f"{icon} [명장 공방 — {grade}! {bp['name']}]"]
    if reason:
        for ln in str(reason).split("\n"):
            if ln.strip():
                lines.append(ln)
    lines.append(f"💎 최종 품질 {quality}/100 ({grade})")
    if paid > 0:
        gold_line = f"• 💰 납품 대금: +{fmt_gold(paid)} (기본 {fmt_gold(raw_gold)} · 도안 배율 ×{_ws_mult_label(bp['mult'])})"
    else:
        gold_line = f"• 💰 납품 대금: 0 G (오늘 한도 5,000만 G 소진 — 기본 {fmt_gold(raw_gold)}은 한도 초과)"
    if capped:
        gold_line += " · ⚠️ 일일 한도 5,000만 G 적용"
    lines.append(gold_line)
    if first_bonus:
        lines.append(f"• 🎁 도감 최초 완성 보너스: +{fmt_gold(first_bonus)} (한도와 별도)")
    if legend_bonus_gold:
        lines.append(f"• 🌟 첫 전설 달성 보너스: +{fmt_gold(legend_bonus_gold)} (한도와 별도)")
    lines.append(f"• 📖 도감: {bp['name']} 최고 품질 {entry['best_q']} ({entry['best_grade']}) · 제작 {entry['count']}회")
    lines.append(f"• ✨ 숙련 XP +{xp_gain} → {_workshop_level_text(new_xp)}")
    if new_lv > old_lv:
        up = f"• 🎉 장인 등급 상승! Lv.{old_lv} → Lv.{new_lv}"
        if new_lv >= WORKSHOP_MAX_LEVEL:
            up += " — 명장의 경지에 올랐습니다!"
        lines.append(up)
    lines.append(f"• 오늘 납품 수익: {fmt_gold(min(player['craft_gold_today'], WORKSHOP_DAILY_GOLD_CAP))} / 5,000만 G")
    return kakao_text(
        "\n".join(lines),
        [qr(f"제작 {bp['id']}"), qr("공방"), qr("공방 도감"), qr("내정보")],
        scene=scene,
    )


def _cmd_workshop_start(player, bp, now):
    """제작 시작 — 등급 잠금 · 군량 즉시 차감(환불 없음 경고) · 초기 세션 생성."""
    s, cur_bp = _workshop_session_view(player)
    if s is not None:
        return _cmd_workshop_forge_status(
            player, now,
            note=f"이미 '{cur_bp['name']}'을(를) 제작 중입니다 — 완성하거나 '공방 포기'로 먼저 마치십시오.",
        )
    lv = craft_level_from_xp(player.get("craft_xp", 0))
    xp = max(0, _safe_int(player.get("craft_xp", 0), 0))
    if lv < bp["req_level"]:
        return kakao_text(
            f"🔒 [명장 공방 — {bp['name']} 잠김]\n"
            f"• {bp['name']} 제작에는 장인 Lv.{bp['req_level']}이(가) 필요합니다 (현재 Lv.{lv} · {xp:,} XP).\n"
            "• 제작을 마치면 숙련 XP를 얻어 등급이 오릅니다 — 지금 열린 도안으로 솜씨를 쌓으십시오.\n"
            "• '공방'으로 열린 도안을 확인하십시오.",
            _ws_menu_qrs(player), scene="workshop",
        )
    cost_food = max(0, _safe_int(bp.get("cost_food", 0), 0))
    food_have = max(0, _safe_int(player.get("food", 0), 0))
    if cost_food > 0 and food_have < cost_food:
        return kakao_text(
            f"🌾 [명장 공방 — {bp['name']} · 군량 부족]\n"
            f"• {bp['name']} 제작에는 군량 {cost_food}석이 필요합니다 (보유 {food_have:,}석).\n"
            "• 군량이 들지 않는 도안을 고르거나, 보유 군량이 넉넉할 때 도전하십시오.",
            [qr("공방"), qr("공방 도감"), qr("내정보")], scene="workshop",
        )
    if cost_food > 0:
        player["food"] = food_have - cost_food

    start_q = min(55, 30 + (lv - 1) * 2 + _safe_int(bp.get("legend_bonus", 0), 0))
    player["workshop_session"] = {
        "bp_id": bp["id"],
        "temp": WORKSHOP_START_TEMP,
        "progress": 0,
        "durability": 100,
        "turns_left": bp["max_turns"],
        "quality": start_q,
        "combo": 0,
        "phase": "forge",
        "last_event": "",
    }
    q_bits = [f"장인 Lv.{lv} 보정 +{(lv - 1) * 2}"]
    if bp["legend_bonus"]:
        q_bits.append(f"도안 보너스 +{bp['legend_bonus']}")
    lines = [
        f"🔨 [명장 공방 — {bp['name']} 제작 시작!]",
        f"• 시작 품질 {start_q}/100 ({' · '.join(q_bits)})",
    ]
    if cost_food > 0:
        lines.append(
            f"• ⚠️ 군량 {cost_food}석을 즉시 투입했습니다 — '공방 포기'·하품으로 끝나도 환불되지 않습니다. "
            f"(남은 군량 {player['food']:,}석)"
        )
    else:
        lines.append("• 군량 소모 없음 — 대금은 담금질까지 마친 뒤 등급에 따라 받습니다.")
    lines.append(f"🔥 온도 [{_ws_temp_bar(WORKSHOP_START_TEMP)}] {WORKSHOP_START_TEMP}℃ · 적정 {bp['temp_min']}~{bp['temp_max']}℃")
    lines.append(f"⚒️ 진척 [{_ws_bar(0, bp['target_progress'])}] 0/{bp['target_progress']}")
    lines.append(f"🛡️ 내구 [{_ws_bar(100, 100)}] 100/100")
    lines.append(f"💎 품질 {start_q}/100 · 🔥 콤보 0 · ⏳ 남은 턴 {bp['max_turns']}/{bp['max_turns']}")
    lines.append("• '공방 풀무'로 열을 올리고, 적정 온도에서 '공방 강타'·'공방 정밀'로 두드리십시오.")
    return kakao_text("\n".join(lines), _ws_forge_qrs(), scene="workshop")


def _cmd_workshop_abandon(player, now):
    """공방 포기 — 세션만 정리. 대금·XP·도감 없음, 투입 군량 환불 없음."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return kakao_text(
            "🚪 진행 중인 제작이 없습니다. '공방'에서 명장 공방을 여십시오.",
            [qr("공방"), qr("공방 도감"), qr("내정보")], scene="workshop",
        )
    player["workshop_session"] = None
    lines = [f"🚪 [명장 공방 — {bp['name']} 제작 포기]"]
    lines.append("• 진행 중이던 제작을 접었습니다. 납품 대금·숙련 XP·도감 기록은 없습니다.")
    if bp.get("cost_food", 0) > 0:
        lines.append(f"• ⚠️ 투입했던 군량 {bp['cost_food']}석은 환불되지 않습니다.")
    return kakao_text(
        "\n".join(lines),
        [qr("공방"), qr(f"제작 {bp['id']}"), qr("내정보")], scene="workshop",
    )


def _ws_handle_arg(player, arg: str, now):
    """'공방 <인자>' / '제작 <인자>' 공통 처리 — 행동·담금질·도감·포기·도안 이름/번호."""
    a = "".join(str(arg or "").split())
    if not a:
        return _cmd_workshop_status(player, now)
    if a == "도감":
        return _cmd_workshop_codex(player, now)
    if a == "포기":
        return _cmd_workshop_abandon(player, now)
    if a in WORKSHOP_QUENCH_CHOICES:
        return _cmd_workshop_quench(player, a, now)
    action = WORKSHOP_ACTION_ALIASES.get(a)
    if action:
        return _cmd_workshop_forge_action(player, action, now)
    bp = _ws_find_bp(a)
    if bp is not None:
        return _cmd_workshop_start(player, bp, now)
    note = f"'{str(arg).strip()[:20]}'은(는) 알 수 없는 제작 명령입니다 — '제작 1'~'제작 8'·'공방 도감'·'공방 포기'처럼 입력하십시오."
    if _workshop_session_view(player)[0] is not None:
        return _cmd_workshop_status(player, now, note=note)
    return _cmd_workshop_entry(player, now, note=note)


def _route_workshop(player, compact: str, now):
    """명장 공방 라우터 — 공방·제작·도감 계열과 (세션이 살아 있을 때만) 맨몸 단축 명령. 해당 없으면 None."""
    s, _bp = _workshop_session_view(player)
    if compact in ("공방", "명장공방", "대장공방"):
        if s is not None:
            return _cmd_workshop_status(player, now)
        return _cmd_workshop_entry(player, now)
    if compact in ("공방도감", "도감"):
        return _cmd_workshop_codex(player, now)
    if compact.startswith("공방") and len(compact) > 2:
        return _ws_handle_arg(player, compact[2:], now)
    if compact == "제작":
        if s is not None:
            return _cmd_workshop_status(player, now)
        return _cmd_workshop_entry(player, now)
    if compact.startswith("제작") and len(compact) > 2:
        return _ws_handle_arg(player, compact[2:], now)
    # 맨몸 단축 명령은 진행 중 세션이 있을 때만 — 다른 어떤 명령과도 절대 충돌하지 않는다
    if s is not None:
        if compact in WORKSHOP_BARE_FORGE:
            return _cmd_workshop_forge_action(player, WORKSHOP_ACTION_ALIASES[compact], now)
        if compact in WORKSHOP_BARE_QUENCH:
            return _cmd_workshop_quench(player, compact, now)
    return None


# ──────────────────────────────────────────────────────────────────────────────
# 8. 명령어 처리 (모두 충복 '주군' 어조)
# ──────────────────────────────────────────────────────────────────────────────
def build_tutorial_bubbles() -> list:
    """[v2.8.1] 은우님 직접 작성 튜토리얼 — 2말풍선(1️⃣~3️⃣ / 4️⃣~6️⃣ · 각 1,000자 이내).

    원문 그대로. 오타·사실 불일치만 최소 보정: '사용됩나다.'→'사용됩니다.' · '(6)'→'6️⃣' ·
    '천하 재패'→'천하 제패' · '1~5위'→'1~4위'(DAILY_DRAFT_TOP_RANK = 4) · '• [천하비무] 업뎃중' 유지.
    """
    part1 = (
        "⚔️ [삼국의 서막 — 튜토리얼]\n"
        "\n"
        "주군, 대업의 첫걸음을 내디딜 때가 왔습니다. 소신이 천하를 호령하는 요체를 간명히 아뢰옵니다.\n"
        "\n"
        "1️⃣ 군자금 확보 — [출석], [둔전], [국가 업무]\n"
        "• [출석]으로 기본 자금을 획득할 수 있습니다.\n"
        "• [둔전]으로 '군량'을 획득할 수 있습니다.\n"
        "• [국가 업무]로 현재 할 수 있는 업무들을 모두 확인할 수 있습니다.\n"
        "\n"
        "* [둔전]으로 획득하는 '군량'은 '모병, 장군 훈련, 파괴방지권 제작, 명마 소환'에 사용됩니다.\n"
        "\n"
        "2️⃣ 신물 단련 — [검강화], [파방강화], [검판매], [확률표], [진급]\n"
        "• [검강화]로 자금을 사용해 검을 강화해보십시오.\n"
        "• [파방강화]로 검강화 시 터짐을 방지하십시오. 파괴방지권은 오직 터질 때만 발동됩니다.\n"
        "• [검판매] 다른 업무에 자금이 필요할 때 사용하십시오. 검을 0강으로 되돌리고 강화 정도에 따라 재화를 지급받습니다.\n"
        "• [진급] 20강 달성이라는 조건하에 검을 2티어로 올립니다. 2티어 후 강화는 1티어의 강화와 동일하게 진행됩니다.\n"
        "\n"
        "3️⃣ 군사 양성 — [모병]\n"
        "• [모병]으로 병력을 증진하여 전투력을 높이십시오. '모병 10'이 기본 단위이며 10명마다 500만 골드가 필요합니다.\n"
        "\n"
        "* 낮은 전투력은 여러 활동에 제한을 걸 수 있지만, 전투력 랭킹 1~4위는 모병 횟수가 제한되니 그렇다고 무조건 올리지 않는 걸 추천드립니다."
    )
    part2 = (
        "4️⃣ 천하 공략 — [영지], [영지점령], [영지쟁탈]\n"
        "• [영지]로 현재 영지들과 영지들의 주인들을 확인하십시오.\n"
        "• [영지점령]으로 주인이 없는 영지를 점령하십시오. 획득한 영지는 [출석] 시 받는 자금의 양을 늘려줍니다.\n"
        "• [영지쟁탈]로 이미 모든 영지에 주인이 존재하거나 원하는 영지에 주인이 있을 경우 쟁탈합니다. 병력과 검 강화 정도에 따라 쟁탈 성공 여부가 결정됩니다.\n"
        "\n"
        "* 영지는 매주 초기화됩니다. 1주일 동안 자금을 모았다 다음 주에 영지를 노려보는 것도 좋은 전략입니다.\n"
        "\n"
        "5️⃣ 새 시작 — [환생], [장군 소환]\n"
        "• [환생] 검의 경지가 2티어 20강에 도달하였을 때 환생하여 '장군 소환권'을 획득할 수 있습니다.\n"
        "• [장군 소환]으로 자신의 첫 장군을 소환하십시오. 장군의 등급은 총 4가지 등급으로 나뉩니다. 자세한 내용은 [장군]으로 확인 가능합니다.\n"
        "\n"
        "6️⃣ 천하 제패 — [장군 훈련], [천하비무]\n"
        "• [장군 훈련]으로 자신의 장군을 더욱이 강력하게 만드십시오. 군량 20석 또는 500만 골드를 사용해 훈련할 수 있습니다.\n"
        "• [천하비무] 업뎃중"
    )
    return [part1, part2]


def _weapon_name(player: dict) -> str:
    return player.get("weapon") or WEAPONS_T1[0]


def _weapon_lore(player: dict, level: int) -> str:
    weapon = _weapon_name(player)
    if int(player.get("tier", 1)) >= 2:
        return TIER2_LORE.get(max(1, min(20, level)), LORE_ZERO).format(w=weapon)
    if level <= 0:
        return LORE_ZERO
    return WEAPON_LORE.get(weapon, {}).get(level, LORE_ZERO)


def _cmd_tutorial(player, now):
    return kakao_text(build_tutorial_bubbles(), default_quick_replies(), scene="tutorial")


def _cmd_info(db, player, now):
    """[v2.4.0] 내정보 — 오직 현재 정보만. 다음 강화 비용·판매가·확률·안내 문구 없음."""
    weapon = _weapon_name(player)
    lv = int(player.get("enhance_level", 0) or 0)
    tier = int(player.get("tier", 1) or 1)
    plays = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    claimed = player.get("duel_claimed_ranks") if isinstance(player.get("duel_claimed_ranks"), list) else []
    my_tier = duel_tier_public(_duel_rating_of(player), plays > 0, claimed)
    rank_line = (f"🏆 관직: {my_tier['icon']} {my_tier['title']} · {_duel_rating_of(player):,}점"
                 if plays > 0 else "🏆 관직: 미배치")
    lines = [
        f"👤 {player.get('name', '무명')} · {player.get('faction', '')}",
        f"🗡️ {weapon} ({tier}티어 +{lv}강)",
    ]
    _ag = active_general_name(player)
    if _ag and _ag in GENERALS:
        _gc = general_reserve_count(player)
        lines.append(f"👑 대표 장군: {_general_label(player, _ag)}" + (f" (+중첩 {_gc}명)" if _gc >= 1 else ""))
    _horse = active_horse_name(player)
    if _horse:
        _hlv = horse_lv(player, _horse)
        lines.append(f"🐎 명마: [{HORSES[_horse]['grade']}] {_horse} +{_hlv}돌 · {horse_buff_line(_horse, _hlv)}")
    elif player.get("horses"):
        lines.append(f"🐎 명마: 없음 (보유 {len(player['horses'])}필 — '명마'에서 장착)")
    else:
        lines.append("🐎 명마: 없음")
    lines += [
        rank_line,
        "",
        f"💰 골드 {fmt_gold_full(_safe_int(player.get('gold', 0), 0))} · 🌾 군량 {_safe_int(player.get('food', 0), 0):,}석",
        f"🛡️ 파괴방지권 {_safe_int(player.get('protect_tickets', 0), 0)}장 · 🎫 소환권 {_safe_int(player.get('general_tickets', 0), 0)}장",
        f"⚔️ 병력 {_safe_int(player.get('troops', 0), 0):,}명 · 🏰 영지 {len(player.get('territories') or {})}곳 · 🏳️ 주간 점수 {_safe_int(player.get('week_score', 0), 0)}점",
    ]
    return kakao_text("\n".join(lines), default_quick_replies())


def _cmd_enhance(db, player, now, use_protection: bool = False, free_with_iron: bool = False):
    """검강화(일반) — v1.1.1부터 기본(파방 수동)에서는 방어 수단을 절대 자동 소모하지 않는다.
    use_protection=True('파방강화'): 원할 때만 방어 수단을 1회 소모하는 보호 강화.
      - 수단(최초 파괴 방어 또는 파괴방지권) 확인을 골드 차감·주사위 굴림보다 먼저 수행.
      - '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 소모(단계 유지). 성공·유지 시 미소모.
      - +0~+9강(파괴 확률 0%)은 방어 수단을 쓰지 않고 안내 후 일반 강화.
    [v1.2.0] free_with_iron=True('철강화'/'철파방강화'): 0 G 대신 현철 5개 소모. 현철 확인은 골드 확인과 같은 자리(굴림 전).
      · 숫돌 연마 효과(whetstone_bonus > 0, 0 < lv < 20): 성공률 +3.0%p (유지 확률에서 먼저 차감, 파괴 확률 불변)
        — 검강화·파방강화·철강화 모두에 적용되며 1회 판정 후 소모된다.
    """
    tier = int(player.get("tier", 1))
    weapon = _weapon_name(player)
    lv = int(player["enhance_level"])

    if lv >= MAX_ENHANCE_LEVEL:
        if tier >= 2:
            return kakao_card(
                title="👑 2티어 +20강 달성 — 환생 대기!",
                description=(
                    "2티어 +20강의 경지에 오르셨습니다. '환생'을 명하시면 장군 소환권 1장을 얻고 "
                    "1티어 +0강(새 일품검)으로 다시 시작하십니다."
                ),
                image_url=get_sword_image_url(tier, weapon, lv),
                buttons=[btn("환생", "환생"), btn("내정보", "내정보")],
                quick_replies=enhance_quick_replies(player),
            )
        return kakao_card(
            title="✨ 이미 최고 경지 +20강 달성!",
            description=f"더 이상 강화할 수 없는 신기의 경지입니다. '검판매'로 4억 골드를 챙기시거나 '진급'으로 2티어 신병기를 여십시오.\n🛡️ {protection_summary(player)}",
            image_url=get_sword_image_url(tier, weapon, lv),
            buttons=[btn("검판매", "검판매"), btn("진급", "진급")],
            quick_replies=enhance_quick_replies(player),
        )

    manual_note = ""
    if use_protection:
        # [v1.1.1] 수단 확인이 먼저! 없으면 골드도 차감하지 않고 주사위도 굴리지 않는다.
        if not can_manual_protect(player):
            return kakao_text(
                "사용 가능한 최초 파괴 방어 또는 파괴방지권이 없습니다. '파방제작'으로 파괴방지권을 만들거나 일반 검강화를 이용해 주세요.",
                [qr("검강화"), qr("파방제작"), qr("내정보"), qr("방지권")],
            )
        if lv < 10:
            # +0~+9강은 파괴 확률 0% — 방어 수단을 쓰지 않고 일반 강화한다.
            manual_note = f"현재 +{lv}강은 파괴 확률이 0%라 파방을 쓰지 않고 일반 강화합니다.\n"
            use_protection = False

    base_cost = enhance_cost(lv)
    cost = 0 if free_with_iron else effective_enhance_cost(player, base_cost)
    terr_pct = 0 if free_with_iron else territory_econ_pct(player)
    if free_with_iron:
        iron_have = int(player.get("iron", 0) or 0)
        if iron_have < IRON_ENHANCE_COST:
            return kakao_text(
                f"⛏️ 현철이 부족합니다 — 철강화에는 현철 {IRON_ENHANCE_COST}개가 필요합니다. (보유 {iron_have}개)\n"
                f"• '채굴'로 현철을 캐십시오. (하루 {MINE_DAILY_LIMIT}회 · 0 G · 용린석 {MINE_DRAGON_STONE_RATE:g}%)\n"
                f"• 장착 검: {weapon} +{lv}강 · 보유 자금: {fmt_gold_full(player['gold'])}",
                [qr("채굴"), qr("대장간"), qr("내정보"), qr("검강화")],
            )
    elif player["gold"] < cost:
        return kakao_text(
            f"💸 자금이 부족합니다.\n• 필요 비용: {fmt_gold_full(cost)}\n• 보유 자금: {fmt_gold_full(player['gold'])}\n"
            f"'출석'·'둔전'으로 자금과 군량을 모으십시오.\n🛡️ {protection_summary(player)}",
            enhance_quick_replies(player),
        )

    base_success, base_keep, base_destroy = enhance_rates(lv)
    success, keep, destroy, ws_applied, palace_applied = effective_enhance_rates(player, lv)
    ws_s, ws_k, ws_d = success, keep, destroy
    if ws_applied:
        ws_s, ws_k, ws_d, _ = whetstone_rates(lv, True)
    if free_with_iron:
        player["iron"] = int(player.get("iron", 0) or 0) - IRON_ENHANCE_COST
    else:
        player["gold"] -= cost
    result = resolve_enhance_rates(success, keep)
    if ws_applied:
        player["whetstone_bonus"] = 0.0  # 1회 판정 후 소모 (성공·유지·파괴 무관)
    palace_note = f" (궁 +{palace_applied:g}%p)" if palace_applied > 0 else ""
    rates_txt = f"확률: 성공 {success:g}% / 유지 {keep:g}% / 파괴 {destroy:g}%{palace_note}"
    whet_txt = (
        f"🪨 숫돌 연마 효과(+{WHETSTONE_BONUS:.1f}%p) 발동! "
        f"(성공 {base_success:g}%→{ws_s:g}% / 유지 {base_keep:g}%→{ws_k:g}% / 파괴 {ws_d:g}%)\n"
        if ws_applied else ""
    )
    cost_txt = (
        f"현철 {IRON_ENHANCE_COST}개 차감 (0 G)" if free_with_iron
        else f"강화 비용 {fmt_gold_full(cost)} 차감"
    )
    # [v2.8.0] ⚒️ 영지 할인 적용 시 1줄 표기
    discount_line = (
        f"· 🚩 영지 할인 -{terr_pct}% (원가 {fmt_gold_full(base_cost)} → {fmt_gold_full(cost)})\n"
        if (not free_with_iron and terr_pct > 0) else ""
    )
    remain_txt = f"남은 자금: {fmt_gold(player['gold'])}"
    if free_with_iron:
        remain_txt += f" · 남은 현철: {int(player.get('iron', 0) or 0)}개"
    if free_with_iron and use_protection:
        action_tag = "🛡️ 철파방강화"
    elif free_with_iron:
        action_tag = "⚒️ 철강화"
    elif use_protection:
        action_tag = "🛡️ 파방강화"
    else:
        action_tag = "⚒️ 검강화"
    again_cmd = "철강화" if free_with_iron else "검강화"
    again_btn = btn("한 번 더", again_cmd)
    # 파방강화로 성공·유지가 나오면 방어 수단은 소모되지 않는다는 안내
    protect_kept_note = (
        "· 🛡️ 파방강화 — '파괴' 판정이 아니므로 최초 파괴 방어·파괴방지권은 소모되지 않았습니다.\n"
        if use_protection else ""
    )
    if use_protection and can_manual_protect(player):
        retry_btn = btn("파방강화", "파방강화")
    else:
        retry_btn = again_btn

    if result == "success":
        new_lv = lv + 1
        player["enhance_level"] = new_lv
        lore = _weapon_lore(player, new_lv)
        score_note = ""
        if new_lv == MAX_ENHANCE_LEVEL:
            add_week_score(player, "enhance_20", now)
            score_note = f"\n🏳️ 20강 달성! 3국 점수 +{MISSION_POINTS['enhance_20']}점"
        # ── [v2.7.0] 👑 2티어 +20강 달성 — 자동 초기화 제거: 검은 2티어 +20강 그대로 유지, 원할 때만 직접 '환생' ──
        if tier >= 2 and new_lv == MAX_ENHANCE_LEVEL:
            player["enhance_level"] = MAX_ENHANCE_LEVEL
            player["tier"] = tier
            player["weapon"] = weapon
            intro = (
                f"{manual_note}{action_tag} {rates_txt}\n"
                f"{whet_txt}"
                f"· {cost_txt} — 2티어 {weapon} +{new_lv}강 달성!! (검 유지)\n"
                f"{discount_line}"
                f"👑 2티어 {weapon} +{MAX_ENHANCE_LEVEL}강 그대로 유지됩니다 — 검이 초기화되지 않습니다.\n"
                f"· 원하실 때만 직접 '환생'을 입력하시면 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강으로 환생합니다.\n"
                f"· 그대로 계속 쓰시거나 '검판매'로 10억 골드를 받으실 수도 있습니다.\n"
                f"· {remain_txt}{score_note}"
            )
            desc = (
                f"신병기 {weapon}이(가) +{MAX_ENHANCE_LEVEL}강 경지에 올랐습니다. 검이 초기화되지 않고 2티어 {weapon} +{MAX_ENHANCE_LEVEL}강 그대로 유지됩니다. "
                f"원하실 때만 직접 '환생' → 장군 소환권 +{TIER2_ASCEND_TICKET}장 · 1티어 +0강. 그대로 쓰거나 '검판매'도 가능합니다."
                f"{score_note}"
            )
            return kakao_card(
                title=f"👑 2티어 +20강 달성! (환생은 직접 '환생')",
                description=desc,
                image_url=get_sword_image_url(tier, weapon, new_lv),
                intro_text=intro,
                buttons=[btn("환생", "환생"), btn("내정보", "내정보")],
                quick_replies=enhance_quick_replies(player),
            )
        asc_note = ""
        if tier >= 2 and new_lv >= 18:
            asc_note = f"\n👑 2티어 +20강 달성 후 원할 때 '환생' → 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강!"
        intro = (
            f"{manual_note}{action_tag} {rates_txt}\n"
            f"{whet_txt}"
            f"· {cost_txt} · {tier}티어 {weapon} +{new_lv}강\n"
            f"{discount_line}"
            f"{protect_kept_note}"
            f"🛡️ {protection_summary(player)}{asc_note}"
        )
        desc = f"{lore}\n{remain_txt}{score_note}"
        return kakao_card(
            title=f"🔥 강화 성공! {weapon} +{new_lv}강",
            description=desc,
            image_url=get_sword_image_url(tier, weapon, new_lv),
            intro_text=intro,
            buttons=[again_btn, btn("내정보", "내정보")],
            quick_replies=enhance_quick_replies(player),
        )

    if result == "keep":
        lore = _weapon_lore(player, lv) if lv >= 1 else LORE_ZERO
        keep_asc_note = f"\n👑 2티어 +20강 달성 후 원할 때 '환생' → 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강!" if (tier >= 2 and lv >= 18) else ""
        intro = (
            f"{manual_note}{action_tag} {rates_txt}\n"
            f"{whet_txt}"
            f"· {cost_txt} — 단계 하락은 없습니다.\n"
            f"{discount_line}"
            f"{protect_kept_note}"
            f"🛡️ {protection_summary(player)}{keep_asc_note}"
        )
        desc = f"단계는 그대로 {weapon} +{lv}강입니다.\n{lore}\n{remain_txt}"
        return kakao_card(
            title=f"🛡️ 강화 유지 — +{lv}강 그대로",
            description=desc,
            image_url=get_sword_image_url(tier, weapon, lv),
            intro_text=intro,
            buttons=[btn("다시 도전", again_cmd), btn("내정보", "내정보")],
            quick_replies=enhance_quick_replies(player),
        )

    # destroy — 하락 없음.
    # v1.1.1 규칙:
    #   · 파방강화(use_protection=True): 수단 확인 완료 → 최초 파괴 방어 → 파괴방지권 1장 순서로 소모(기준 무관), 단계 유지.
    #   · 일반 검강화: protect_mode != off(자동 보호를 명시적으로 켠 경우)에만 최초 파괴 방어 → 기준 이상이면 파괴방지권 1장 소모.
    #     기본(off)에서는 어떤 방어 수단도 소모하지 않고 +0강 초기화.
    #   · 2티어는 어떤 경우에도 2티어 자격 유지.
    # [v2.6.0] 🐎 적로 — '파괴' 판정 시 기적 생환 (15% + 2%p×돌파, 상한 25%).
    #   발동 시 단계 유지 · 최초 파괴 방어·파괴방지권은 소모하지 않는다. 장착 중일 때만 적용.
    dilu_rate = horse_dilu_save_rate(player)
    if dilu_rate > 0 and _rng() * 100.0 < dilu_rate:
        intro = (
            f"{manual_note}{action_tag} 💥 {rates_txt}\n"
            f"{whet_txt}"
            f"· {cost_txt} — '파괴' 판정!\n"
            f"{discount_line}"
            f"🐎 [적로의 가호!] 단계 강을 뛰어넘듯 검이 기적처럼 살아남았습니다! "
            f"(생환 {dilu_rate:g}% · 최초 파괴 방어·파괴방지권 미소모)\n"
            f"🛡️ {protection_summary(player)}"
        )
        desc = (
            f"{weapon} +{lv}강 그대로 — 적로의 가호로 파괴를 면했습니다.\n"
            f"{remain_txt}\n"
            f"{_weapon_lore(player, lv)}"
        )
        return kakao_card(
            title=f"🐎 적로의 가호! +{lv}강 생환",
            description=desc,
            image_url=get_sword_image_url(tier, weapon, lv),
            intro_text=intro,
            buttons=[retry_btn, btn("내정보", "내정보")],
            quick_replies=enhance_quick_replies(player),
        )

    auto_threshold = protect_threshold(player)
    if use_protection or auto_threshold is not None:
        if player.get("first_destroy_shield", True):
            player["first_destroy_shield"] = False
            lead = "🛡️ 파방강화 발동 — 최초 파괴 방어 발동!" if use_protection else "🛡️ 최초 파괴 방어 발동!"
            intro = (
                f"{action_tag} 💥 {rates_txt}\n"
                f"{whet_txt}"
                f"· {cost_txt} — '파괴' 판정!\n"
                f"{discount_line}"
                f"{lead} 생애 첫 파괴를 막고 +{lv}강을 지켜냈습니다! "
                f"(이후 파괴는 '파방제작'으로 만든 파괴방지권으로 방어할 수 있습니다.)\n"
                f"🛡️ {protection_summary(player)}"
            )
            desc = (
                f"{weapon} +{lv}강 그대로 — 최초 파괴 방어 1회 사용 (이제 사용 완료)\n"
                f"{remain_txt}\n"
                f"{_weapon_lore(player, lv)}"
            )
            return kakao_card(
                title=f"🛡️ 최초 파괴 방어 발동! +{lv}강 보호",
                description=desc,
                image_url=get_sword_image_url(tier, weapon, lv),
                intro_text=intro,
                buttons=[retry_btn, btn("파방제작", "파방제작")],
                quick_replies=enhance_quick_replies(player),
            )
        tickets = int(player.get("protect_tickets", 0) or 0)
        ticket_ok = tickets > 0 and (use_protection or (auto_threshold is not None and lv >= auto_threshold))
        if ticket_ok:
            player["protect_tickets"] = tickets - 1
            remaining = tickets - 1
            lead = "🛡️ 파방강화 발동 — 파괴방지권 발동!" if use_protection else "🛡️ 파괴방지권 발동!"
            intro = (
                f"{action_tag} 💥 {rates_txt}\n"
                f"{whet_txt}"
                f"· {cost_txt} — '파괴' 판정!\n"
                f"{discount_line}"
                f"{lead} 파괴를 막고 +{lv}강을 지켜냈습니다. (남은 파괴방지권: {remaining}장)\n"
                f"🛡️ {protection_summary(player)}"
            )
            desc = (
                f"{weapon} +{lv}강 그대로 — 파괴방지권 1장 소모 (남은 {remaining}장)\n"
                f"{remain_txt}\n"
                f"{_weapon_lore(player, lv)}"
            )
            return kakao_card(
                title=f"🛡️ 파괴방지권 발동! +{lv}강 보호",
                description=desc,
                image_url=get_sword_image_url(tier, weapon, lv),
                intro_text=intro,
                buttons=[retry_btn, btn("파방제작", "파방제작")],
                quick_replies=enhance_quick_replies(player),
            )

    player["enhance_level"] = 0
    if tier >= 2:
        after_txt = f"{weapon}(2티어) +0강으로 초기화 — 2티어 자격은 그대로 유지됩니다. 1티어로 강등되지 않습니다."
        desc = f"{weapon} +0강 초기화 (2티어 유지)\n{remain_txt}"
    else:
        after_txt = f"{weapon}(1티어) +0강으로 초기화되었습니다."
        desc = f"{weapon} +0강 초기화 (1티어)\n{remain_txt}"
    manual_keep_note = ""
    if auto_threshold is None and can_manual_protect(player):
        manual_keep_note = (
            "\n· 🛡️ 파방: 수동 (기본) — 보유한 최초 파괴 방어·파괴방지권은 소모되지 않았습니다. "
            "원하실 때 '파방강화'로 방어하십시오."
        )
    intro = (
        f"{manual_note}{action_tag} {whet_txt}💥 {rates_txt}\n"
        f"· {cost_txt} — 실패 시 단계 하락 없이 파괴 처리되었습니다.\n"
        f"{discount_line}"
        f"· {after_txt}{manual_keep_note}\n"
        f"🛡️ {protection_summary(player)}"
    )
    return kakao_card(
        title=f"💥 무기 파괴! +{lv}강 도전 실패",
        description=desc,
        image_url=get_sword_image_url(tier, weapon, 0),
        intro_text=intro,
        buttons=[btn("다시 시작", again_cmd), btn("파방제작", "파방제작")],
        quick_replies=enhance_quick_replies(player),
    )


def _cmd_sell(db, player, now):
    tier = int(player.get("tier", 1))
    weapon = _weapon_name(player)
    lv = int(player["enhance_level"])
    if lv <= 0:
        return kakao_text(
            "주군, +0강의 검은 팔 수 없는 법입니다. +1강 이상으로 단련하신 후 '검판매'를 명하십시오.",
            default_quick_replies(),
        )
    base_price = sell_price(tier, lv)
    jiangdong_pct = horse_jiangdong_sell_pct(player)
    # [v2.8.0] ⚒️ 영지 판매가 보너스 — 영지 1곳당 +2% (최대 +20%) · 강동 적마(+8~18%)와 합연산 (기본가 × (1 + 영지 + 명마))
    territory_pct = territory_econ_pct(player)
    total_pct = territory_pct + jiangdong_pct
    price = _round_man_won(base_price * (100 + total_pct) // 100) if total_pct else base_price
    old_name = weapon
    old_lv = lv
    player["gold"] += price
    # 판매 후 새 1티어 검 지급
    player["tier"] = 1
    player["enhance_level"] = 0
    new_weapon = random.choice(WEAPONS_T1)
    player["weapon"] = new_weapon
    intro = f"💰 {old_name} +{old_lv}강 ({tier}티어) 판매 완료!\n· 판매금 {fmt_gold_full(price)} 입금 → 보유 자금 {fmt_gold(player['gold'])}"
    if territory_pct:
        intro += f"\n· 🚩 영지 판매가 +{territory_pct}% (영지 {len(player.get('territories') or {})}곳)"
    if jiangdong_pct:
        if territory_pct:
            intro += (
                f"\n· 🐎 강동 적마: 검 판매 +{jiangdong_pct}% → 합산 +{total_pct}% "
                f"(기본 {fmt_gold(base_price)} → {fmt_gold(price)})"
            )
        else:
            intro += f"\n· 🐎 강동 적마: 검 판매 +{jiangdong_pct}% (기본 {fmt_gold(base_price)} → {fmt_gold(price)})"
    desc = f"새 검이 지급되었습니다: {new_weapon} +0강 (1티어)\n보유 자금: {fmt_gold(player['gold'])}"
    return kakao_card(
        title=f"💰 검 판매 완료! +{old_lv}강 → {fmt_gold(price)}",
        description=desc,
        image_url=get_sword_image_url(1, new_weapon, 0),
        intro_text=intro,
        buttons=[btn("검강화", "검강화"), btn("내정보", "내정보")],
        quick_replies=default_quick_replies(),
    )


def _cmd_promote(db, player, now):
    tier = int(player.get("tier", 1))
    lv = int(player["enhance_level"])
    weapon = _weapon_name(player)
    if tier >= 2:
        return kakao_text(
            f"주군, 이미 2티어 신병기 '{weapon}' +{lv}강을 호위 중이십니다. 2티어는 1티어로 강등되지 않습니다.",
            default_quick_replies(),
        )
    if lv < MAX_ENHANCE_LEVEL:
        return kakao_text(
            f"주군, 진급은 1티어 +20강에 이르러야 가능합니다.\n· 현재: {weapon} +{lv}강\n"
            f"· '검강화'로 +20강을 이루시면 '검판매'(4억 골드) 또는 '진급'(2티어 신병기)을 선택하실 수 있습니다.",
            default_quick_replies(),
        )
    if player["gold"] < PROMOTE_COST:
        return kakao_text(f"💸 진급 수수료가 부족합니다. 필요: {fmt_gold_full(PROMOTE_COST)}", default_quick_replies())
    player["gold"] -= PROMOTE_COST
    new_weapon = TIER2_WEAPON_MAP.get(weapon, "신병기")
    player["tier"] = 2
    player["weapon"] = new_weapon
    player["enhance_level"] = 0
    lore = _weapon_lore(player, 1)
    intro = (
        f"🐉 1티어 +20강 {weapon}의 정수가 응축되어 상위 신병기로 승급하였습니다.\n"
        f"· {weapon} +20강 → {new_weapon} +0강 (2티어)\n"
        f"· 2티어 신병기는 파괴에도 1티어로 강등되지 않고 2티어 +0강을 유지합니다.\n"
        f"· 👑 2티어 +20강 달성 후 원하실 때 '환생'을 명하시면 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강으로 환생합니다!\n"
        f"· 진급 수수료: {fmt_gold_full(PROMOTE_COST)} (기본값)"
    )
    desc = f"{lore}\n2티어 판매가: 20강 10억 골드 (기본값) · 강화는 다시 +1강부터"
    return kakao_card(
        title=f"🐉 2티어 진급 완료! {new_weapon} +0강",
        description=desc,
        image_url=get_sword_image_url(2, new_weapon, 0),
        intro_text=intro,
        buttons=[btn("검강화", "검강화"), btn("내정보", "내정보")],
        quick_replies=default_quick_replies(),
    )


def player_power_rank(db: dict, player: dict) -> int:
    """[v2.7.0] 천하 랭킹('랭킹') 기준 1-indexed 순위 — _cmd_ranking과 똑같은 정렬 키
    (-calc_power, -gold, name). db에 없거나 못 찾으면 0."""
    try:
        rows = player_items(db)
    except Exception:
        return 0
    rows.sort(key=lambda r: (-calc_power(r[1]), -int(r[1].get("gold", 0) or 0), str(r[1].get("name", ""))))
    idx = 0
    for i, (uid, p) in enumerate(rows, 1):
        if p is player:
            idx = i
            break
        if not idx and str(p.get("name", "")) == str((player or {}).get("name", "")) and p.get("name"):
            idx = i
    return idx


def draft_daily_limit(db: dict, player: dict) -> int:
    """[v2.7.0] 오늘의 모병 한도 — 천하 랭킹 1~4위 5회 · 5위 이하 10회(추격 보너스).
    순위를 못 찾으면 안전하게 1~4위 기준 5회. 모병·순위 변동 때마다 실시간 재계산한다."""
    rank = player_power_rank(db, player)
    if rank and rank > DAILY_DRAFT_TOP_RANK:
        return DAILY_DRAFT_LIMIT_CATCHUP
    return DAILY_DRAFT_LIMIT_TOP


def _draft_rank_hint(rank: int, limit: int) -> str:
    """[v2.7.0] 모병 안내용 짧은 순위·한도 문구."""
    rank_txt = f"천하 랭킹 {rank}위" if rank else "천하 랭킹 순위 미집계"
    if limit >= DAILY_DRAFT_LIMIT_CATCHUP:
        return f"{rank_txt} — {DAILY_DRAFT_TOP_RANK + 1}위 이하 추격 보너스 {DAILY_DRAFT_LIMIT_CATCHUP}회"
    return f"{rank_txt} — 상위 {DAILY_DRAFT_TOP_RANK}위 이내 {DAILY_DRAFT_LIMIT_TOP}회"


def _cmd_draft(db, player, now, arg: str):
    """[v2.6.0 → v2.7.0] 모병 — 10명 1묶음 · 1묶음 500만 G · KST 자정 리셋.
    · 한도: 천하 랭킹 1~4위 하루 5회 · 5위 이하 하루 10회 (draft_daily_limit 실시간 계산 — 순위 변동 즉시 반영).
    · '군량 병력'은 이 한도와 별도.
    · 🐎 야조옥사자: 비용 -15% (+3%p×돌파, 상한 30%) · 🐎 오추마: 묶음당 병력 +2명=12명 (+1명×돌파, 상한 +7명).
    """
    arg = (arg or "").strip()
    reply = scene_reply("war")
    rank = player_power_rank(db, player)
    limit = draft_daily_limit(db, player)
    rank_hint = _draft_rank_hint(rank, limit)
    if not arg:
        count = TROOP_BATCH
    else:
        try:
            count = int(arg.replace("명", "").strip())
        except Exception:
            count = -1
    if count <= 0 or count % TROOP_BATCH != 0:
        return reply(
            f"주군, 모병은 {TROOP_BATCH}명 단위로 명하십시오. (예: '모병' = {TROOP_BATCH}명, '모병 30' = 30명)\n"
            f"· 비용: {TROOP_BATCH}명당 {fmt_gold_full(TROOP_BATCH_COST)} · 오늘 {limit}회 ({rank_hint} · 1묶음 = 1회 · 랭킹 1~4위 하루 {DAILY_DRAFT_LIMIT_TOP}회 / 5위 이하 하루 {DAILY_DRAFT_LIMIT_CATCHUP}회)",
            default_quick_replies(),
        )
    batches = count // TROOP_BATCH
    today = today_kst(now)
    used = _safe_int(player.get("draft_count", 0), 0) if player.get("draft_date") == today else 0
    remaining = max(0, limit - used)
    if batches > remaining:
        if remaining <= 0:
            return reply(
                f"⏳ 주군, 오늘의 모병 {limit}회를 모두 마치셨습니다. (오늘 {used}회 사용)\n"
                f"• 오늘 남은 모병: 0/{limit}회 · {rank_hint} · 자정(KST)에 다시 모병하실 수 있습니다.\n"
                f"• 지금은 '군량 병력'(군량 {FOOD_TROOP_COST}석 → +{FOOD_TROOP_GAIN}명)을 쓰실 수 있습니다 — 모병 횟수와 별도!",
                default_quick_replies(),
            )
        return reply(
            f"⏳ 주군, 오늘 남은 모병은 {remaining}/{limit}회뿐입니다. ({batches}회 요청)\n"
            f"• 모병은 {TROOP_BATCH}명 1묶음이 1회 — 하루 {limit}회 ({rank_hint}) (KST 자정 초기화)\n"
            f"• 오늘 남은 모병: {remaining}/{limit}회 · 자금은 차감되지 않았습니다.",
            default_quick_replies(),
        )
    base_cost = batches * TROOP_BATCH_COST
    yezhao_pct = horse_yezhao_draft_discount_pct(player)
    cost = _round_man_won(base_cost * (100 - yezhao_pct) // 100) if yezhao_pct else base_cost
    if player["gold"] < cost:
        lack_txt = f"💸 모병 자금이 부족합니다.\n· 필요 비용: {fmt_gold_full(cost)} ({count}명)"
        if yezhao_pct:
            lack_txt += f" · 🐎 야조옥사자 -{yezhao_pct}% 적용"
        lack_txt += f"\n· 보유 자금: {fmt_gold_full(player['gold'])}"
        return reply(lack_txt, default_quick_replies())
    wuzhui_extra = horse_wuzhui_draft_extra(player)
    gained_per_batch = TROOP_BATCH + wuzhui_extra
    gained = batches * gained_per_batch
    player["gold"] -= cost
    player["draft_date"] = today
    player["draft_count"] = used + batches
    # [v2.5.0] 새로 모은 병사는 기존 저장 칸(troops_reserve)에 합산 — 화면에는 단일 병력만 보인다
    player["troops_reserve"] = max(0, _safe_int(player.get("troops_reserve", 0), 0)) + gained
    sync_troops_total(player)
    left_after = max(0, limit - player["draft_count"])
    lines = [
        f"🛡️ 모병 완료! 군사 {gained:,}명을 모았습니다.",
        f"• 소모 자금: {fmt_gold_full(cost)} — {TROOP_BATCH}명당 {fmt_gold(TROOP_BATCH_COST)} · 모병 {batches}회",
    ]
    if yezhao_pct:
        lines.append(f"• 🐎 야조옥사자: 모병 비용 -{yezhao_pct}% (기본 {fmt_gold(base_cost)} → {fmt_gold(cost)})")
    if wuzhui_extra:
        lines.append(f"• 🐎 오추마: 묶음당 +{wuzhui_extra}명 (10→{gained_per_batch}명)")
    lines.extend([
        f"• 보유 병력: {player['troops']:,}명",
        f"• 남은 자금: {fmt_gold_full(player['gold'])}",
        f"• 오늘 남은 모병: {left_after}/{limit}회 (KST 자정 초기화 · {rank_hint})",
    ])
    return reply(
        "\n".join(lines),
        [qr("병력"), qr("모병"), qr("군량"), qr("내정보")],
    )


def _parse_troop_assign(utterance: str):
    """'창병 10' · '배치 창병 10' · '분배 창병 10' · '방패병배치 3' · '궁수 전부' 파싱 → (병종, 인자) 또는 None."""
    s = "".join(str(utterance or "").split())
    for pre in ("배치", "분배"):
        if s.startswith(pre) and len(s) > len(pre):
            s = s[len(pre):]
            break
    for cls in TROOP_CLASS_ORDER:
        if not s.startswith(cls):
            continue
        rest = s[len(cls):]
        if rest.startswith("배치") or rest.startswith("분배"):
            rest = rest[2:]
        return cls, rest
    return None


def _cmd_troops_simple(db, player, now):
    """[v2.5.0 → v2.7.0] '병력' — 단일 병력 정수 현황 (병종 분배 없음 · 읽기 전용)."""
    troops = max(0, _safe_int(player.get("troops", 0), 0))
    rank = player_power_rank(db, player)
    limit = draft_daily_limit(db, player)
    rank_txt = f" (현재 {rank}위 → 오늘 {limit}회)" if rank else ""
    lines = [
        "⚔️ [보유 병력]",
        f"⚔️ 보유 병력: {troops:,}명",
        f"• 모집: '모병'({TROOP_BATCH}명 {fmt_gold(TROOP_BATCH_COST)} · 랭킹 1~4위 하루 {DAILY_DRAFT_LIMIT_TOP}회 · 5위 이하 하루 {DAILY_DRAFT_LIMIT_CATCHUP}회{rank_txt}) · '군량 병력'({FOOD_TROOP_COST}석 → +{FOOD_TROOP_GAIN}명)",
        "• 병력은 영지점령·영지쟁탈의 최소 병력 기준이 되며, 전투에서 소모되지 않습니다.",
    ]
    return kakao_text("\n".join(lines), [qr("모병"), qr("군량 병력"), qr("군량"), qr("내정보")])


def _cmd_troops_menu(db, player, now):
    """'병력' — 병종 현황 · 주력 · 삼각상성 · 분배/재배치 안내 (읽기 전용)."""
    c = troop_counts(player)
    deployed = c["창병"] + c["방패병"] + c["궁수"]
    primary = primary_troop_class(player)
    if primary:
        primary_txt = f"{primary} ({c[primary]:,}명)"
    elif c[TROOP_RESERVE_LABEL] > 0:
        primary_txt = f"없음 — {TROOP_RESERVE_LABEL} 병력만 있습니다. '창병 10'처럼 분배하십시오."
    else:
        primary_txt = "없음 — '모병'으로 병력을 모집하십시오."
    lines = [
        "🛡️ [병력 현황 — 병종 분배]",
        f"• 보유 병력: {player['troops']:,}명 (배치 {deployed:,} · {TROOP_RESERVE_LABEL} {c[TROOP_RESERVE_LABEL]:,})",
        f"• 창병 {c['창병']:,} · 방패병 {c['방패병']:,} · 궁수 {c['궁수']:,} · {TROOP_RESERVE_LABEL} {c[TROOP_RESERVE_LABEL]:,}",
        f"• 주력 병종: {primary_txt}",
        "• 삼각상성: 창병 > 방패병 > 궁수 > 창병",
        f"   · 전쟁·영지쟁탈 승률에 최대 ±{TROOP_MATCHUP_MAX_PCT:.1f}%p (배치 병력 비율만큼 · {TROOP_RESERVE_LABEL} 병력 제외)",
        "",
        "• 분배: '창병 <수|전부>' · '방패병 <수|전부>' · '궁수 <수|전부>' (예: 창병 10 · 궁수 전부)",
        "• 재배치: '병력 재배치' — 창병·방패병·궁수를 모두 " + TROOP_RESERVE_LABEL + "로 무료 반환",
    ]
    return kakao_text(
        "\n".join(lines),
        [qr("병력"), qr("창병 10"), qr("방패병 10"), qr("궁수 10"), qr("병력 재배치"), qr("내정보")],
    )


def _cmd_troop_assign(db, player, now, cls: str, arg: str):
    """'창병 <수|전부>' — 미배치 예비 병력을 선택한 병종으로 이동."""
    field = TROOP_CLASS_FIELDS[cls]
    reserve = max(0, _safe_int(player.get("troops_reserve", 0), 0))
    cur = max(0, _safe_int(player.get(field, 0), 0))
    qrs = [qr("병력"), qr("창병 10"), qr("방패병 10"), qr("궁수 10"), qr("병력 재배치"), qr("내정보")]
    token = "".join((arg or "").split())
    if not token:
        # 병종 이름만 입력 — 현황과 사용법 안내 (거절 아님)
        lines = [
            f"🛡️ [{cls} — {cur:,}명 · {TROOP_RESERVE_LABEL} {reserve:,}명]",
            f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})",
            "• 삼각상성: 창병 > 방패병 > 궁수 > 창병",
            f"• 분배: '{cls} 10' · '{cls} 전부' — {TROOP_RESERVE_LABEL} 병력에서 옮깁니다.",
        ]
        if reserve <= 0:
            lines.append(f"• 현재 {TROOP_RESERVE_LABEL} 병력이 없습니다. '모병'으로 모은 뒤 분배하십시오.")
        return kakao_text("\n".join(lines), qrs)
    if token in TROOP_ASSIGN_WORDS:
        n = reserve
    else:
        num_txt = token[:-1] if token.endswith("명") else token
        if not num_txt.isdigit() or int(num_txt) <= 0:
            return kakao_text(
                f"주군, '{cls}' 분배는 숫자 또는 '전부'로 명하십시오. (예: '{cls} 10', '{cls} 전부')\n"
                f"• {TROOP_RESERVE_LABEL} 병력: {reserve:,}명 · {cls}: {cur:,}명",
                qrs,
            )
        n = int(num_txt)
    if reserve <= 0:
        return kakao_text(
            f"🛡️ [{cls} 분배] — {TROOP_RESERVE_LABEL} 예비 병력이 없습니다. (현재 {cls} {cur:,}명)\n"
            f"• '모병'(10명 500만 G) · '군량 병력'(20석 → 10명)으로 병력을 모은 뒤 분배하십시오.\n"
            f"• 이미 배치한 병사를 옮기려면 '병력 재배치'(무료) 후 다시 분배하십시오.",
            qrs,
        )
    if reserve < n:
        return kakao_text(
            f"🛡️ [{cls} 분배] — {TROOP_RESERVE_LABEL} 병력이 부족합니다.\n"
            f"• 요청 {n:,}명 · {TROOP_RESERVE_LABEL} {reserve:,}명 (부족 {n - reserve:,}명)\n"
            f"• '{cls} {reserve}' 또는 '{cls} 전부'로 있는 만큼만 배치할 수 있습니다.",
            qrs,
        )
    player["troops_reserve"] = reserve - n
    player[field] = cur + n
    sync_troops_total(player)
    return kakao_text(
        f"🛡️ [병종 배치 — {cls} +{n:,}명]\n"
        f"• {TROOP_RESERVE_LABEL} {reserve:,}명 → {player['troops_reserve']:,}명 · {cls} {cur:,}명 → {player[field]:,}명\n"
        f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})\n"
        f"• 삼각상성: 창병 > 방패병 > 궁수 > 창병 (±{TROOP_MATCHUP_MAX_PCT:.1f}%p · {TROOP_RESERVE_LABEL} 제외)",
        qrs,
    )


def _cmd_troop_reset(db, player, now):
    """'병력 재배치' — 배치한 창병·방패병·궁수를 모두 미배치로 무료 반환 (손실 0)."""
    c = troop_counts(player)
    moved = c["창병"] + c["방패병"] + c["궁수"]
    qrs = [qr("병력"), qr("창병 10"), qr("방패병 10"), qr("궁수 10"), qr("내정보")]
    if moved <= 0:
        return kakao_text(
            f"♻️ [병력 재배치] — 되돌릴 배치 병력이 없습니다.\n"
            f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})",
            qrs,
        )
    player["troops_spear"] = 0
    player["troops_shield"] = 0
    player["troops_archer"] = 0
    player["troops_reserve"] = c[TROOP_RESERVE_LABEL] + moved
    sync_troops_total(player)
    return kakao_text(
        f"♻️ [병력 재배치 완료 — 무료 · 손실 0]\n"
        f"• 창병 {c['창병']:,} · 방패병 {c['방패병']:,} · 궁수 {c['궁수']:,} → {TROOP_RESERVE_LABEL} +{moved:,}명\n"
        f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})\n"
        f"• 원하는 병종으로 다시 분배하십시오: '창병 10' · '방패병 10' · '궁수 10' · '창병 전부'",
        qrs,
    )


def _cmd_territory_list(db, player, now):
    owners = all_territory_owners(db)
    lines = ["🏰 [천하 15개 영지 — 산 < 일반영지 < 궁]", ""]
    for rank in ("궁", "일반영지", "산"):
        lines.append(f"◈ {rank}")
        for ter in TERRITORIES:
            if ter["rank"] != rank:
                continue
            name = ter["name"]
            own = owners.get(name)
            if own:
                mark = "주군" if own["uid"] == _current_uid.get("value") else own["name"]
                lines.append(f"  • {name} — {mark}[{own['faction']}] +{own['level']}강")
            else:
                lines.append(
                    f"  • {name} — 무주지 (점령 {fmt_gold(TERRITORY_CAPTURE_COST[rank])}·병력 {TERRITORY_CAPTURE_TROOPS[rank]}명)"
                )
    lines.append("")
    lines.append("명령: '영지점령 [영지명]' · '영지강화 [영지명]' · '영지쟁탈 [영지명]' · '/지도'")
    # [v2.8.0] 영지 점령 이유 3종 한 줄 안내 (출석 영지 세금 · 월요일 정산 · 강화비/판매가 버프)
    lines.append("🏆 월요일 00:00 정산: 산 1,000만 / 일반영지 2,000만 / 궁 5,000만 G (+강화분) · 영지 2곳당 파방 1장(최대 5장)")
    lines.append("⚒️ 영지 1곳당 검 강화비 -2% · 판매가 +2% (최대 20%) · 💰 출석 시 영지 세금 자동 합산")
    return kakao_text("\n".join(lines), [qr("영지점령"), qr("영지강화"), qr("영지쟁탈"), qr("/지도"), qr("내정보")])


_current_uid = {"value": None}  # _cmd_territory_list 에서 '주군' 표시용 (요청 처리 중에만 설정)


def _cmd_capture(db, player, uid, now, target_name: str):
    owners = all_territory_owners(db)
    if not target_name:
        unclaimed = [t for t in TERRITORIES if t["name"] not in owners]
        if not unclaimed:
            return kakao_text(
                "주군, 천하 15개 영지가 모두 누군가의 깃발 아래에 있습니다. '영지쟁탈 [영지명]'으로 빼앗으십시오.",
                [qr("영지쟁탈"), qr("영지목록"), qr("내정보"), qr("/지도")],
            )
        lines = ["🚩 [무주지 점령 — 등급별 비용·최소 병력]", ""]
        for rank in ("궁", "일반영지", "산"):
            names = [t["name"] for t in unclaimed if t["rank"] == rank]
            if names:
                lines.append(
                    f"◈ {rank}: {', '.join(names)}  (비용 {fmt_gold(TERRITORY_CAPTURE_COST[rank])} · 최소 병력 {TERRITORY_CAPTURE_TROOPS[rank]}명)"
                )
        lines.append("")
        lines.append("명령 예: '영지점령 태항산'")
        return kakao_text("\n".join(lines), [qr("영지점령 태항산"), qr("모병"), qr("영지목록"), qr("내정보")])

    if target_name not in TERRITORY_MAP:
        return kakao_text(
            f"❌ '{target_name}'이라는 영지는 없습니다.\n영지 목록: {', '.join(TERRITORY_NAMES)}",
            default_quick_replies(),
        )
    ter = TERRITORY_MAP[target_name]
    rank = ter["rank"]
    own = owners.get(target_name)

    if own and own["uid"] == uid:
        return kakao_text(
            f"🏰 {target_name}({rank})은(는) 이미 주군의 영지입니다 (+{own['level']}강). '영지강화 {target_name}'으로 증축하십시오.",
            [qr(f"영지강화 {target_name}"), qr("영지목록"), qr("내정보"), qr("/지도")],
        )
    if own:
        return kakao_text(
            f"⚔️ {target_name}({rank})은(는) 이미 {own['name']}[{own['faction']}]의 영지입니다 (+{own['level']}강).\n"
            f"'영지쟁탈 {target_name}'으로 빼앗으십시오.",
            [qr(f"영지쟁탈 {target_name}"), qr("영지쟁탈"), qr("영지목록")],
        )

    need_gold = TERRITORY_CAPTURE_COST[rank]
    need_troops = TERRITORY_CAPTURE_TROOPS[rank]
    if player["troops"] < need_troops:
        return kakao_text(
            f"🛡️ [영지점령 {target_name}({rank})] — 병력이 부족합니다.\n"
            f"• 필요 최소 병력: {need_troops}명 (현재 {player['troops']:,}명)\n"
            f"• '모병'은 {TROOP_BATCH}명당 {fmt_gold(TROOP_BATCH_COST)}입니다.",
            [qr("모병"), qr("내정보"), qr("영지목록")],
        )
    if player["gold"] < need_gold:
        return kakao_text(
            f"💸 [영지점령 {target_name}({rank})] — 자금이 부족합니다.\n"
            f"• 필요 비용: {fmt_gold_full(need_gold)}\n• 보유 자금: {fmt_gold_full(player['gold'])}",
            [qr("출석"), qr("둔전"), qr("내정보")],
        )

    player["gold"] -= need_gold
    player["territories"][target_name] = 1
    # [v2.4.0] 보유자가 품 안(territory == "") 상태로 새 영지를 점령하면 그 영지에 자동 은닉 — 조용히, 소문 없이
    _seal_cap = _seal_get(db)
    if (isinstance(_seal_cap, dict) and _seal_cap.get("holder_uid") == uid
            and not (_seal_cap.get("territory") or "")):
        _seal_cap["territory"] = target_name
        _seal_cap["location_version"] = _safe_int(_seal_cap.get("location_version", 1), 1) + 1
        _seal_cap["discoveries"] = {}  # 은닉처가 바뀌었으니 옛 흔적은 모두 무효
    intro = (
        f"🚩 {target_name}({rank}) 무주지 점령 성공!\n"
        f"· 투입 비용 {fmt_gold_full(need_gold)} 차감 · 출병 병력 {need_troops}명 이상 충족\n"
        f"· 영지 강화 +1강 → 영지 수입 {fmt_gold(territory_supply_value(target_name, 1))}"
    )
    desc = (
        f"영지 수: {len(player['territories'])}곳 · 남은 자금: {fmt_gold(player['gold'])}\n"
        f"'영지강화 {target_name}'(1회 1,000만 골드, 최대 +10강)로 성채를 증축하십시오."
    )
    return kakao_card(
        title=f"🚩 [{target_name}({rank})] 영지 점령 성공!",
        description=desc,
        image_url=get_territory_image_url(target_name, 1),
        intro_text=intro,
        buttons=[btn("영지강화", f"영지강화 {target_name}"), btn("/지도", "/지도")],
        quick_replies=default_quick_replies(),
    )


def _cmd_upgrade(db, player, now, target_name: str):
    ters = player["territories"]
    if not ters:
        return kakao_text(
            "🏰 주군, 보유 중인 영지가 없습니다. 먼저 '영지점령'으로 무주지를 차지하십시오.",
            [qr("영지점령"), qr("영지목록"), qr("내정보")],
        )
    target_name = (target_name or "").strip()
    if not target_name:
        if len(ters) == 1:
            target_name = next(iter(ters))
        else:
            lines = ["🏰 [영지강화 — 어느 성채를 증축하시겠습니까?]", ""]
            for n, l in ters.items():
                lines.append(f"  • {n} (+{int(l)}강) → +{int(l) + 1}강 비용 {fmt_gold(TERRITORY_UPGRADE_COST)}")
            lines.append("")
            lines.append("명령 예: '영지강화 태항산' (1회 1,000만 골드 고정 · 최대 +10강)")
            return kakao_text("\n".join(lines), [qr(f"영지강화 {n}") for n in list(ters)[:4]] + [qr("내정보")])

    if target_name not in ters:
        return kakao_text(
            f"❌ '{target_name}'은(는) 주군의 영지가 아닙니다.\n보유 영지: {', '.join(ters.keys())}",
            default_quick_replies(),
        )

    cur_lv = int(ters[target_name])
    if cur_lv >= TERRITORY_MAX_LEVEL:
        return kakao_card(
            title=f"✨ [{target_name}] 영지 최고 단계 +{TERRITORY_MAX_LEVEL}강 달성!",
            description="성벽과 보급고가 최대치로 구축되었습니다. 더 이상 강화할 수 없습니다.",
            image_url=get_territory_image_url(target_name, cur_lv),
            buttons=[btn("/지도", "/지도"), btn("내정보", "내정보")],
            quick_replies=default_quick_replies(),
        )

    cost = TERRITORY_UPGRADE_COST  # 1,000만 골드 고정 (은우님 확정)
    if player["gold"] < cost:
        return kakao_text(
            f"💸 영지강화 자금이 부족합니다.\n• 필요 비용: {fmt_gold_full(cost)} (1회 고정)\n• 보유 자금: {fmt_gold_full(player['gold'])}",
            default_quick_replies(),
        )

    player["gold"] -= cost
    new_lv = cur_lv + 1
    ters[target_name] = new_lv
    add_week_score(player, "territory_upgrade", now)
    intro = (
        f"🏯 [{target_name}] 영지 강화 완료! (+{cur_lv}강 → +{new_lv}강)\n"
        f"· 건설 자금 {fmt_gold_full(cost)} 차감 (1회 고정) · 최대 +{TERRITORY_MAX_LEVEL}강\n"
        f"· 3국 미션 점수 +{MISSION_POINTS['territory_upgrade']}점"
    )
    desc = (
        f"영지 수입: {fmt_gold(territory_supply_value(target_name, new_lv))}\n"
        f"남은 자금: {fmt_gold(player['gold'])}"
    )
    return kakao_card(
        title=f"🏯 [{target_name}] 영지 강화! +{new_lv}강",
        description=desc,
        image_url=get_territory_image_url(target_name, new_lv),
        intro_text=intro,
        buttons=[btn("추가 강화", f"영지강화 {target_name}"), btn("/지도", "/지도")],
        quick_replies=default_quick_replies(),
    )


def _cmd_routes(db, player, now):
    lines = [f"🛣️ [삼국지 보급로 — {len(SUPPLY_ROUTES)}개 노선]", ""]
    for r in SUPPLY_ROUTES:
        lines.append(f"{r['id']:>2}. {route_label(r)} — 노획 {fmt_gold(route_value(r))}")
    lines.append("")
    lines.append("'약탈' = 무작위 노선 · '약탈 3' = 3번 노선 · '약탈 형주' = 형주가 낀 노선 (하루 3회)")
    return kakao_text("\n".join(lines), [qr("약탈"), qr("약탈 3"), qr("내정보"), qr("검강화")])


def _resolve_pillage_route(arg: str):
    arg = (arg or "").strip()
    if not arg:
        return random.choice(SUPPLY_ROUTES)
    if arg.isdigit():
        return SUPPLY_ROUTE_MAP.get(int(arg))
    if arg in TERRITORY_MAP:
        routes = supply_routes_for_territory(arg)
        if routes:
            return random.choice(routes)
    return None


def _cmd_pillage(db, player, now, arg: str):
    today = kst_date_str(now)
    reply = scene_reply("war")
    if player.get("pillage_date") != today:
        player["pillage_date"] = today
        player["pillage_count"] = 0
    if int(player.get("pillage_count", 0)) >= DAILY_PILLAGE_LIMIT:
        return reply(
            f"⏳ 주군, 오늘의 약탈 {DAILY_PILLAGE_LIMIT}회를 모두 치렀습니다. 자정(KST)에 기마대가 돌아옵니다.\n"
            f"• 보유 자금: {fmt_gold_full(player['gold'])}",
            default_quick_replies(),
        )
    route = _resolve_pillage_route(arg)
    if route is None:
        return reply(
            f"❌ '{arg}'에 해당하는 보급로를 찾지 못했습니다.\n"
            f"1~{len(SUPPLY_ROUTES)}번 노선 번호나 영지 이름을 쓰십시오. (예: 약탈 3 / 약탈 형주 / '보급로'로 목록 확인)",
            [qr("보급로"), qr("약탈"), qr("내정보")],
        )

    player["pillage_count"] = int(player.get("pillage_count", 0)) + 1
    used = player["pillage_count"]
    left = DAILY_PILLAGE_LIMIT - used
    value = route_value(route)
    roll = _rng() * 100.0
    if roll < PILLAGE_SUCCESS_RATE:
        player["gold"] += value
        add_week_score(player, "pillage", now)
        return reply(
            f"🐎 [{route_label(route)}] 보급로 약탈 성공!\n"
            f"• 노획 자금: +{fmt_gold_full(value)}\n"
            f"• 오늘 약탈: {used}/{DAILY_PILLAGE_LIMIT}회 (남은 {left}회)\n"
            f"• 3국 미션 점수 +{MISSION_POINTS['pillage']}점\n"
            f"• 현재 자금: {fmt_gold_full(player['gold'])}",
            default_quick_replies(),
        )
    penalty = min(int(player["gold"]), PILLAGE_FAIL_PENALTY)
    player["gold"] -= penalty
    return reply(
        f"🛡️ [{route_label(route)}] 약탈 실패 — 수비대에 발각되어 후퇴했습니다.\n"
        f"• 배상금: -{fmt_gold_full(penalty)}\n"
        f"• 오늘 약탈: {used}/{DAILY_PILLAGE_LIMIT}회 (남은 {left}회)\n"
        f"• 현재 자금: {fmt_gold_full(player['gold'])}",
        default_quick_replies(),
    )


def _opponent_lines(db, uid):
    rows = []
    for other_uid, p in player_items(db):
        if other_uid == uid:
            continue
        rows.append((other_uid, p))
    rows.sort(key=lambda r: (-len(r[1].get("territories") or {}), -int(r[1].get("troops", 0))))
    return rows


def _cmd_war(db, player, uid, now, args: list):
    """args: [] → 대상 목록 / ['연습'] 또는 연습전 → 연습전 / [상대이름] 또는 [상대이름, 영지명]"""
    reply = scene_reply("war")
    remaining, next_ts = war_remaining(player, now)
    label_wait = ""
    if remaining == 0 and next_ts:
        label_wait = fmt_duration(next_ts - now)

    if args and args[0] in ("연습", "연습전", "훈련"):
        return _cmd_practice(db, player, now)

    if not args:
        lines = [
            "⚔️ [전쟁 — 유저 간 총력전]",
            f"• 출전 기회: {remaining}/{WAR_MAX_PER_WINDOW}회 남음 (2일에 3회 · 48시간 창 · KST)",
            "• 승리: 상대 영지(또는 무주지) 획득 + 1억 골드",
            "• 패배: 보유 영지 1개 상실 + 보유 검 파괴 (2티어는 2티어 +0강 유지)",
            "• 전투력은 승패에 반영되지 않으며 언제나 일정합니다.",
            "",
        ]
        if remaining == 0:
            lines.append(f"⏳ 다음 출전 기회까지 {label_wait} 남았습니다.")
        opponents = _opponent_lines(db, uid)
        if opponents:
            lines.append("── 출전 가능한 주군 ──")
            for i, (_ouid, op) in enumerate(opponents[:10], 1):
                lines.append(
                    f"{i}. {op.get('name', '무명')} [{op.get('faction', '')}] — 영지 {len(op.get('territories') or {})}곳 · 병력 {int(op.get('troops', 0)):,}명"
                )
            lines.append("")
            lines.append("'전쟁 [이름]'으로 출전하십시오. (예: 전쟁 " + opponents[0][1].get("name", "조운") + " 형주)")
        else:
            lines.append("아직 이 땅에 다른 주군이 없습니다. (다른 유저가 들어오면 '전쟁 [이름]'으로 출전하실 수 있습니다.)")
            lines.append("상대 없이 손을 풀고 싶으시면 '연습전'을 명하십시오 — 보상·페널티·출전 횟수 차감이 없는 가상 훈련입니다.")
        return reply("\n".join(lines), [qr("전쟁"), qr("연습전"), qr("내정보"), qr("랭킹")])

    # 상대 찾기
    target_name = args[0].strip()
    found = find_player_by_name(db, target_name, exclude_uid=uid)
    if found is None:
        # 접두 매칭 시도
        cands = [(ouid, op) for ouid, op in _opponent_lines(db, uid)
                 if str(op.get("name", "")).startswith(target_name)]
        if len(cands) == 1:
            found = cands[0]
        elif len(cands) > 1:
            names = ", ".join(op.get("name", "") for _u, op in cands[:8])
            return reply(f"주군, 같은 이름을 가진 주군이 여럿입니다: {names}\n정확한 이름을 적어 주십시오.", default_quick_replies())
    if found is None:
        return reply(
            f"❌ '{target_name}'이라는 주군을 찾지 못했습니다.\n'전쟁'을 입력하시면 출전 가능한 주군 목록을 보여 드리겠습니다.",
            [qr("전쟁"), qr("내정보"), qr("랭킹")],
        )

    opp_uid, opp = found
    if remaining <= 0:
        return reply(
            f"⏳ 주군, 전쟁 출전 기회(2일에 3회)를 모두 쓰셨습니다. 다음 기회까지 {label_wait} 남았습니다.\n"
            f"그 사이 '연습전'으로 손을 풀어 보십시오 (연습전은 횟수를 차감하지 않습니다).",
            [qr("연습전"), qr("내정보"), qr("랭킹")],
        )

    opp_ters = opp.get("territories") or {}
    requested_ter = args[1].strip() if len(args) > 1 else ""
    target_ter = None
    if requested_ter:
        if requested_ter in opp_ters:
            target_ter = requested_ter
        elif requested_ter in TERRITORY_MAP and requested_ter not in all_territory_owners(db):
            target_ter = requested_ter
        else:
            return reply(
                f"❌ {opp.get('name')} 주군은 '{requested_ter}' 영지를 갖고 있지 않습니다.\n"
                f"보유 영지: {', '.join(opp_ters.keys()) if opp_ters else '없음'}",
                default_quick_replies(),
            )
    if target_ter is None and opp_ters:
        target_ter = random.choice(list(opp_ters.keys()))
    if target_ter is None:
        unclaimed = [n for n in TERRITORY_NAMES if n not in all_territory_owners(db)]
        target_ter = random.choice(unclaimed) if unclaimed else None

    mine = int(player.get("troops", 0))
    theirs = int(opp.get("troops", 0))
    # [v1.8.0] 대표 장군이 있으면 체감 병력(장군 전투력 ÷ 10)을 출전 병력에 더한다 — 원본 저장 병력(troops)은 절대 변하지 않는다
    gen_mine = general_troop_equiv(player)
    gen_theirs = general_troop_equiv(opp)
    mine_eff = mine + gen_mine
    theirs_eff = theirs + gen_theirs
    base_chance = war_win_chance(mine_eff, theirs_eff)  # 전투력 미반영 — 병력(+장군 체감 병력)만
    # [v1.7.0] 삼각상성 보정(±10.0%p) + [v1.9.0] 장군 대결 보정(±15.0%p)을 가산 후 10~90% 클램프
    matchup_pct = troop_matchup_bonus_pct(player, opp)
    gen_pct = general_matchup_bonus(player, opp, "war")
    chance = round(max(0.10, min(0.90, base_chance + (matchup_pct + gen_pct) / 100.0)), 4)
    matchup_line = troop_matchup_line(player, opp)
    my_gen_line = general_battle_line(player)
    opp_gen_line = general_battle_line(opp, "상대 장군")
    gen_lines = "\n".join(x for x in (my_gen_line, opp_gen_line) if x)
    gen_lines = (gen_lines + "\n") if gen_lines else ""
    mine_txt = f"{mine:,}명" + (f" + 장군 체감 {gen_mine:,}명 = {mine_eff:,}명" if gen_mine else "")
    theirs_txt = f"{theirs:,}명" + (f" + 장군 체감 {gen_theirs:,}명 = {theirs_eff:,}명" if gen_theirs else "")
    player.setdefault("war_times", []).append(now)
    won = _rng() < chance
    remaining_after = max(0, remaining - 1)

    if won:
        moved_from_opp = False
        if target_ter and target_ter in opp_ters:
            lv = int(opp_ters.pop(target_ter))
            player["territories"][target_ter] = lv
            moved_from_opp = True
        elif target_ter and target_ter not in player["territories"]:
            player["territories"][target_ter] = 1
        player["gold"] += WAR_WIN_GOLD
        add_week_score(player, "war_win", now)
        # ★ [v1.4.0] 적이 숨겨 둔 옥새 영지를 빼앗았을 수도 있다 — 전쟁 문구에는 절대 노출하지 않고 조용히 재배치
        _seal_after = _seal_get(db)
        if _seal_after is not None:
            _seal_relocate_if_needed(db, _seal_after)

        got_txt = (
            f"{target_ter} 영지 획득 ({TERRITORY_MAP[target_ter]['rank']})" if target_ter else "영지 없음 (상대 보유 영지 없음)"
        )
        intro = (
            f"🏆 전쟁 승리! {opp.get('name')}[{opp.get('faction')}] 주군을 꺾었습니다.\n"
            f"· 승률 {chance * 100:.1f}% (내 병력 {mine_txt} vs 상대 병력 {theirs_txt} · 전투력 미반영)\n"
            f"· {matchup_line}\n"
            f"{gen_lines}"
            f"· 보상: {got_txt} + {fmt_gold_full(WAR_WIN_GOLD)}\n"
            f"· 3국 미션 점수 +{MISSION_POINTS['war_win']}점 · 남은 출전 {remaining_after}/{WAR_MAX_PER_WINDOW}회"
        )
        desc = (
            f"보유 영지 {len(player['territories'])}곳 · 보유 자금 {fmt_gold(player['gold'])}\n"
            + (f"{opp.get('name')} 주군의 영지가 주군의 깃발 아래로 돌아섰습니다." if moved_from_opp else "전리품을 챙겼습니다.")
        )
        img = get_territory_image_url(target_ter, player["territories"].get(target_ter, 1)) if target_ter else get_map_image_url()
        return kakao_card(
            title=f"🏆 전쟁 승리! +{fmt_gold(WAR_WIN_GOLD)}",
            description=desc,
            image_url=img,
            intro_text=intro,
            buttons=[btn("전쟁", "전쟁"), btn("내정보", "내정보")],
            quick_replies=default_quick_replies(),
        )

    # 패배: 보유 영지 1개 상실 + 보유 검 파괴 (2티어는 2티어+0강 유지)
    lost_ter = None
    lost_lv = 1
    my_ters = player["territories"]
    if my_ters:
        lost_ter = random.choice(list(my_ters.keys()))
        lost_lv = int(my_ters.pop(lost_ter))
        opp.setdefault("territories", {})[lost_ter] = lost_lv
    # ★ [v1.4.0] 잃은 영지에 옥새가 숨어 있었더라도 전쟁 결과에는 절대 노출하지 않고 조용히 재배치
    _seal_after = _seal_get(db)
    if _seal_after is not None:
        _seal_relocate_if_needed(db, _seal_after)
    was_tier = int(player.get("tier", 1))
    old_lv = int(player["enhance_level"])
    player["enhance_level"] = 0
    sword_name = _weapon_name(player)
    if was_tier >= 2:
        sword_txt = f"{sword_name}(2티어) 파괴 → 2티어 +0강 유지 (1티어로 강등되지 않음)"
    else:
        sword_txt = f"{sword_name}(1티어) 파괴 → +0강 초기화"

    intro = (
        f"💀 전쟁 패배… {opp.get('name')}[{opp.get('faction')}] 주군에게 무릎을 꿇었습니다.\n"
        f"· 승률 {chance * 100:.1f}% (내 병력 {mine_txt} vs 상대 병력 {theirs_txt} · 전투력 미반영)\n"
        f"· {matchup_line}\n"
        f"{gen_lines}"
        f"· 페널티: {'보유 영지 ' + lost_ter + ' 상실' if lost_ter else '상실한 영지 없음'} + {sword_txt}\n"
        f"· 남은 출전 {remaining_after}/{WAR_MAX_PER_WINDOW}회"
    )
    desc = (
        f"보유 영지 {len(player['territories'])}곳 · 보유 자금 {fmt_gold(player['gold'])}\n"
        f"무너진 검은 다시 단련하면 됩니다 ('검강화')."
    )
    img = get_territory_image_url(lost_ter, lost_lv) if lost_ter else get_territory_image_url(TERRITORY_NAMES[0], 1)
    return kakao_card(
        title="💀 전쟁 패배… 영지 1곳·검 상실",
        description=desc,
        image_url=img,
        intro_text=intro,
        buttons=[btn("검강화", "검강화"), btn("연습전", "연습전")],
        quick_replies=default_quick_replies(),
    )


def _cmd_practice(db, player, now):
    """연습전 — 보상·페널티·출전 횟수 차감 없음. 실존 유저로 가장하지 않음."""
    practice_troops = 30  # DEFAULT — 교두 연습장의 허수아비 부대
    mine = int(player.get("troops", 0))
    chance = war_win_chance(mine, practice_troops)
    won = _rng() < chance
    outcome = "승리" if won else "패배"
    return kakao_text(
        f"🎯 [연습전 — 교두 연습장]\n"
        f"• 상대: 허수아비 부대 (병력 {practice_troops}명 · 가상 훈련용, 주군의 기록에 남지 않음)\n"
        f"• 내 병력: {mine:,}명 · 승률 {chance * 100:.1f}% → 연습전 {outcome}!\n"
        f"• 보상·페널티·영지 변동·출전 횟수 차감은 일절 없습니다.\n"
        f"'전쟁'으로 실제 주군에게 출전하시면 영지와 1억 골드가 오갑니다.",
        [qr("전쟁"), qr("내정보"), qr("모병")],
    )


def _cmd_mission(db, player, now):
    totals = faction_totals(db)
    ranked = sorted(FACTIONS, key=lambda f: (-totals[f]["score"], FACTIONS.index(f)))
    my_faction = player.get("faction", "?")
    lines = [
        "📜 [3국 미션 — 위·촉·오 천하 쟁패]",
        f"주군의 세력: {my_faction} · 주간 기여: {int(player.get('week_score', 0))}점",
        "",
        "【미션별 점수】",
    ]
    for name, pts in (
        ("영지 강화 성공", MISSION_POINTS["territory_upgrade"]),
        ("20강 검 달성", MISSION_POINTS["enhance_20"]),
        ("영지쟁탈 승리", CONTEST_WIN_WEEK_SCORE),
        ("천하비무 승리", DUEL_PVP_WIN_WEEK_SCORE),
    ):
        lines.append(f"• {name}: +{pts}점")
    lines.append("")
    lines.append("【이번 주 3국 순위】")
    for i, f in enumerate(ranked, 1):
        v = totals[f]
        lines.append(f"{i}위 {f} — {v['score']}점 (주군 {v['players']}명 · 영지 {v['territories']}곳)")
    lines.append("")
    lines.append("※ 매주 월요일 00:00 (KST) 주간 점수가 새로 시작됩니다.")
    return kakao_text("\n".join(lines), [qr("랭킹"), qr("내정보"), qr("영지쟁탈"), qr("/지도")])


def build_rates_bubbles(player=None) -> list:
    """[v2.8.0] 확률표 — player 가 있으면 ⚒️ 영지 할인이 반영된 실제 강화 비용으로 표기한다."""
    def _cost(lv: int) -> int:
        base = enhance_cost(lv)
        return effective_enhance_cost(player, base) if player is not None else base

    head = "⚔️ [삼국의 서막] 검 강화 확률표 (+0 → +20)\n형식: 성공 / 유지 / 파괴 · 비용\n"
    rows_lo = []
    for lv in range(0, 10):
        s, k, d = ENHANCE_TABLE[lv]
        rows_lo.append(f"+{lv}→+{lv + 1} : {s:g}% / {k:g}% / {d:g}% · {fmt_man_short(_cost(lv))}")
    rows_hi = []
    for lv in range(10, 20):
        s, k, d = ENHANCE_TABLE[lv]
        rows_hi.append(f"+{lv}→+{lv + 1} : {s:g}% / {k:g}% / {d:g}% · {fmt_man_short(_cost(lv))}")
    b1 = head + "\n".join(rows_lo) + "\n(+10→+11 부터 파괴 등장)"
    terr_pct = territory_econ_pct(player) if player is not None else 0
    terr_note = (
        f"※ 🚩 영지 할인 -{terr_pct}% 적용 중 (강화비 · 판매가 +{terr_pct}%)\n" if terr_pct > 0 else ""
    )
    foot = (
        "※ 실패 시 단계 하락 없음 — '유지' 또는 '파괴'뿐\n"
        "※ 파괴 시 +0강 초기화 (2티어는 2티어 자격 유지 · +0강)\n"
        "※ 강화 비용 최대 400만 골드 상한\n"
        + terr_note
        + "※ +19→+20: 성공 5% / 유지 75% / 파괴 20%\n"
        "※ 판매가(1티어): 19강 9,000만 → 20강 4억 골드 (2티어 ×2.5)\n"
        "※ 영지 강화: 1회 1,000만 골드 고정 · 최대 +10강\n"
        "※ 영지쟁탈 하루 5회 / 출석 하루 1회 / 천하비무 하루 10회 / 둔전 하루 3회"
    )
    b2 = "\n".join(rows_hi) + "\n\n" + foot
    return [b1, b2]


def _cmd_rates(db, player, now):
    return kakao_text(build_rates_bubbles(player), [qr("검강화"), qr("내정보"), qr("튜토리얼")])


def _cmd_ranking(db, player, now):
    rows = player_items(db)
    reply = scene_reply("tutorial")
    if not rows:
        return reply("🏆 아직 천하에 주군이 없습니다.", default_quick_replies())
    rows.sort(key=lambda r: (-calc_power(r[1]), -int(r[1].get("gold", 0)), str(r[1].get("name", ""))))
    lines = ["🏆 [삼국의 서막 — 천하 랭킹]", ""]
    for i, (_uid, p) in enumerate(rows[:10], 1):
        lines.append(
            f"{i}. {p.get('name', '무명')} [{p.get('faction', '')}] — 전투력 {calc_power(p):,} · 영지 {len(p.get('territories') or {})}곳 · "
            f"검 +{int(p.get('enhance_level', 0))}강 ({int(p.get('tier', 1))}티어) · {fmt_gold(p.get('gold', 0))}"
        )
    lines.append("")
    lines.append(f"(총 {len(rows)}명의 주군 · 전투력은 병력·무기·영지 강화·대표 장군으로 정해지며 늘 일정합니다)")
    lines.append("⚔️ 천하비무 시즌 랭킹은 '천하비무 랭킹'으로 확인하십시오.")
    lines.append(f"📈 모병 한도: 랭킹 1~{DAILY_DRAFT_TOP_RANK}위 하루 {DAILY_DRAFT_LIMIT_TOP}회 · {DAILY_DRAFT_TOP_RANK + 1}위 이하 하루 {DAILY_DRAFT_LIMIT_CATCHUP}회")
    return reply("\n".join(lines), [qr("내정보"), qr("미션"), qr("천하비무 랭킹"), qr("/지도")])


def _cmd_map(db, player, now):
    base = get_base_url()
    map_url = f"{base}/지도" if base else ""
    buttons = []
    if map_url.startswith("https://"):
        buttons.append(link_btn("지도 열기", map_url))
    buttons.append(btn("영지목록", "영지목록"))
    return kakao_card(
        title="🗺️ 삼국의 서막 천하 영지 지도",
        description="15개 영지의 등급·점령군·강화 단계(+Lv)와 위·촉·오 3국 현황을 웹 지도에서 확인하십시오.",
        image_url=get_map_image_url(),
        buttons=buttons,
        quick_replies=default_quick_replies(),
    )


# ── v1.1.0 수급처 확장 명령 (출석 · 의뢰/순찰 · 토벌 · 방지권) ──
def _cmd_attendance(db, player, now):
    """출석 — 하루 1회 (KST 자정 리셋). 연속 출석일수에 따라 1,000만~3,000만, 7일마다 +5,000만.
    [v2.8.0] 💰 영지 세금(supply_bonus 합계) 자동 합산 + 👑 천자 하사 자동 청원(하루 1장 무료 · 죽간 번호 #001~#999)."""
    reply = scene_reply("attendance")
    today = today_kst(now)
    uid = _duel_db_uid(db, player)
    if player.get("attendance_last_date") == today:
        streak = int(player.get("attendance_streak", 0) or 0)
        total_days = int(player.get("attendance_total", 0) or 0)
        lines = [
            "📅 주군, 오늘의 출석은 이미 마치셨습니다.",
            f"• 연속 출석: {streak}일차 · 누적 출석: {total_days}일",
            f"• 보유 자금: {fmt_gold_full(player['gold'])}",
        ]
        if uid:
            entries = _royal_grant_entries_for(db, today)
            cur = entries.get(uid) if isinstance(entries.get(uid), dict) else None
            if cur and cur.get("ticket"):
                ticket, rg_n = str(cur.get("ticket")), len(entries)
            else:
                # [v2.8.0] 배포 전 이미 오늘 출석을 마친 기존 유저 — 미등록분 1회 소급 청원(중복 0 · 손해 0)
                ticket, _is_new, rg_n = _royal_grant_register(db, player, uid, now)
            st = _royal_grant_state(db)
            lines.append(
                f"· 👑 천자 하사 자동 청원: 죽간 #{ticket} (오늘 청원 {rg_n}명 · 자정 황은 1억 G / 노자 500만 G!)"
            )
            lines.append(_royal_grant_last_result_line(st))
        lines.append(f"• 자정(KST)이 지나면 내일 출석({streak + 1}일차)을 다시 하실 수 있습니다.")
        return reply("\n".join(lines), [qr("검강화"), qr("방지권"), qr("내정보"), qr("둔전")])
    if player.get("attendance_last_date") == yesterday_kst(now):
        streak = int(player.get("attendance_streak", 0) or 0) + 1
    else:
        streak = 1
    base, bonus, reward = attendance_reward(streak)
    # [v2.6.0] 🐎 조황비전 — 출석 기본 골드 +25% (+5%p×돌파, 상한 +50%) — 기본 출석금(base)에만 적용
    zhua_pct = horse_zhua_attendance_pct(player)
    horse_gold = (base * zhua_pct // 100) if zhua_pct else 0
    # [v2.8.0] 💰 영지 세금 자동 합산 — 보유 영지 수입(territory_supply_value 합계)을 출석 골드에 그대로 더한다
    ter_tax = supply_bonus(player)
    ter_count = len(player.get("territories") or {})
    total_reward = reward + horse_gold + ter_tax
    player["attendance_last_date"] = today
    player["attendance_streak"] = streak
    player["attendance_total"] = int(player.get("attendance_total", 0) or 0) + 1
    player["gold"] += total_reward
    # [v2.8.0] 👑 천자 하사 자동 청원 — 출석 성공 순간 오늘 회차 무료 1장 자동 접수(전원 공정 · 영지 보너스 없음)
    rg_ticket, _rg_new, rg_n = ("", False, 0)
    if uid:
        rg_ticket, _rg_new, rg_n = _royal_grant_register(db, player, uid, now)
    else:
        rg_n = len(_royal_grant_entries_for(db, today))
    if bonus:
        reward_detail = f"기본 {fmt_gold(base)} + {ATTENDANCE_MILESTONE_EVERY}일 연속 보너스 {fmt_gold(bonus)}"
    else:
        reward_detail = f"연속 {streak}일차"
    if horse_gold:
        reward_detail += f" + 🐎 조황비전 +{zhua_pct}% {fmt_gold(horse_gold)}"
    if ter_tax > 0:
        reward_detail += f" + 🚩 영지 세금 {fmt_gold(ter_tax)}"
    nxt_streak = streak + 1
    _nb, nxt_bonus, nxt_total = attendance_reward(nxt_streak)
    nxt_txt = fmt_gold(nxt_total) + (f" ({ATTENDANCE_MILESTONE_EVERY}일 보너스 포함)" if nxt_bonus else "")
    lines = [
        "📅 [일일 출석 — 군자금 하사]",
        f"• 연속 출석: {streak}일차{' 🎉' if bonus else ''} (누적 {player['attendance_total']}일)",
        f"• 오늘 획득: +{fmt_gold_full(total_reward)} ({reward_detail})",
    ]
    if horse_gold:
        lines.append(f"• 🐎 조황비전의 가호: 출석 기본 골드 +{zhua_pct}% (+{fmt_gold(horse_gold)})")
    if ter_tax > 0:
        lines.append(f"· 🚩 영지 세금 ({ter_count}곳): +{fmt_gold(ter_tax)}")
    else:
        lines.append("· 🚩 영지 세금: 0G (영지 점령 시 출석마다 자동 합산!)")
    if rg_ticket:
        lines.append(
            f"· 👑 천자 하사 자동 청원: 죽간 #{rg_ticket} (오늘 청원 {rg_n}명 · 자정 황은 1억 G / 노자 500만 G!)"
        )
        lines.append(_royal_grant_last_result_line(_royal_grant_state(db)))
    lines += [
        f"• 보유 자금: {fmt_gold_full(player['gold'])}",
        f"• 내일({nxt_streak}일차) 보상: {nxt_txt}",
        f"• 하루 1회 · KST 자정 초기화 · {ATTENDANCE_MILESTONE_EVERY}일마다 +{fmt_gold(ATTENDANCE_MILESTONE_BONUS)} 보너스!",
    ]
    return reply("\n".join(lines), [qr("검강화"), qr("방지권"), qr("내정보"), qr("둔전")])


def _cmd_royal_grant(db, player, uid, now):
    """[v2.8.0] 👑 '하사'·'천자하사'·'하사결과'·'황은' — 천자 하사 현황 조회 전용(필수 명령어 아님).
    청원 등록은 오직 '출석' 성공 순간 자동 1장 — 여기서는 미출석자는 조회만, 오늘 출석 후 미등록인 기존 유저만 1회 소급 청원."""
    today = today_kst(now)
    mmdd = f"{today[5:7]}/{today[8:10]}" if len(today) >= 10 else today
    attended_today = player.get("attendance_last_date") == today
    entries = _royal_grant_entries_for(db, today)
    cur = entries.get(uid) if isinstance(entries.get(uid), dict) else None
    ticket = str(cur.get("ticket") or "") if cur else ""
    if attended_today and not ticket and uid:
        # [v2.8.0] 배포 전 이미 오늘 출석을 마친 기존 유저 — 미등록분 1회 소급 청원(중복 0)
        ticket, _is_new, _n = _royal_grant_register(db, player, uid, now)
        entries = _royal_grant_entries_for(db, today)
    rg_n = len(entries)
    st = db.get(ROYAL_GRANT_STATE_KEY) if isinstance(db.get(ROYAL_GRANT_STATE_KEY), dict) else {}
    last_line = _royal_grant_last_result_line(st)
    if ticket:
        lines = [
            f"👑 [천자 하사 — 오늘 청원 현황 ({mmdd})]",
            f"• 내 청원: 완료 · 청원 죽간 번호 #{ticket}",
            f"• 오늘 청원 제후: {rg_n}명 · 하루 1장 무료 (영지 보너스 없음 — 전원 공정!)",
            "• 매일 자정(KST) 천자께서 1명을 택해 황은 1억 G를 하사하시고, 나머지 청원 제후 전원에게 노자 500만 G를 내리십니다!",
            "• 매일 자정(KST) 낙점 · 다음 날 첫 접속 시 자동 지급!",
            last_line,
        ]
    else:
        lines = [
            f"👑 [천자 하사 — 현황 ({mmdd})]",
            "• 아직 오늘 청원 전입니다.",
            "• 오늘 '출석'을 하시면 천자 하사에 자동 청원됩니다!",
            "• 매일 자정(KST) 천자께서 1명을 택해 황은 1억 G를 하사하시고, 나머지 청원 제후 전원에게 노자 500만 G를 내리십니다!",
            last_line,
        ]
    return kakao_text("\n".join(lines), [qr("출석"), qr("국가업무"), qr("기록"), qr("내정보")])


def _stipend_g_short(amount) -> str:
    """[v2.9.0] 녹봉 금액 표기 — 2,000,000 → '200만 G' · 24,000,000 → '2,400만 G'."""
    return fmt_gold(amount).replace(" 골드", " G")


def stipend_status(player: dict, now: int) -> dict:
    """[v2.9.0 → v2.10.0] ⏳ 녹봉 적립 현황 (읽기 전용 · 상태 변경 0).
    player['stipend_at'] = 마지막 정산 기준 시각(유닉스 초). 없거나 <= 0 이면 미초기화(기존 유저).
    [v2.10.0] 🏘️ 일반영지 보너스(시간당 +50만 G × 최대 3곳) 반영."""
    last = _safe_int((player or {}).get("stipend_at", 0), 0)
    per_hour = effective_stipend_per_hour(player)
    if last <= 0:
        return {"uninitialized": True, "hours": 0, "gold": 0, "is_full": False,
                "elapsed": 0, "next_sec": STIPEND_INTERVAL_SEC, "per_hour": per_hour}
    elapsed = max(0, int(now) - last)
    hours = min(STIPEND_MAX_HOURS, elapsed // STIPEND_INTERVAL_SEC)
    gold = hours * per_hour
    is_full = hours >= STIPEND_MAX_HOURS
    next_sec = 0 if is_full else STIPEND_INTERVAL_SEC - (elapsed % STIPEND_INTERVAL_SEC)
    return {"uninitialized": False, "hours": hours, "gold": gold, "is_full": is_full,
            "elapsed": elapsed, "next_sec": next_sec, "per_hour": per_hour}


def _cmd_stipend(db, player, now):
    """[v2.9.0 → v2.10.0] ⏳ '녹봉' — 시간 적립형 골드 수령 (읽기/수령 통합 · 1단어).
    시간당 +200만 G(🏘️ 일반영지 보너스 +50만 G × 최대 3곳) · 최대 12시간 · 1시간 단위 정산, 1시간 미만의 나머지 분·초는 보존한다."""
    qrs = [qr("출석"), qr("검강화"), qr("내정보"), qr("국가업무")]
    per_hour_int = effective_stipend_per_hour(player)
    bonus_int = per_hour_int - STIPEND_GOLD_PER_HOUR
    per_hour = _stipend_g_short(per_hour_int)
    max_gold = _stipend_g_short(per_hour_int * STIPEND_MAX_HOURS)
    bonus_note = f" (일반영지 +{_stipend_g_short(bonus_int)}/h 포함)" if bonus_int > 0 else ""
    st = stipend_status(player, now)
    if st["uninitialized"]:
        # [v2.9.0] 기존 유저 호환 — 처음 '녹봉'을 친 순간부터 적립 시작 (소급 지급 없음)
        player["stipend_at"] = int(now)
        lines = [
            "⏳ [녹봉 적립 시작]",
            f"• 시간당 +{per_hour}{bonus_note} 자동 적립 (최대 {STIPEND_MAX_HOURS}시간 · {max_gold})",
            f"• 첫 수령까지 {STIPEND_INTERVAL_SEC // 60}분 남음 · 생각날 때 '녹봉' 입력!",
        ]
        return kakao_text("\n".join(lines), qrs)
    if st["hours"] < 1:
        next_min = max(1, (st["next_sec"] + 59) // 60)
        lines = [
            "⏳ [녹봉 — 적립 중]",
            "• 아직 1시간이 채워지지 않았습니다.",
            f"• 다음 +{per_hour}까지 {next_min}분 (시간당 +{per_hour}{bonus_note} · 최대 {STIPEND_MAX_HOURS}시간)",
        ]
        return kakao_text("\n".join(lines), qrs)
    hours = st["hours"]
    gold = st["gold"]
    is_full = st["is_full"]
    player["gold"] = _safe_int(player.get("gold", 0), 0) + gold
    if is_full:
        player["stipend_at"] = int(now)
        next_line = "새로 1시간 뒤부터 다시 수령 가능!"
    else:
        rem = st["elapsed"] % STIPEND_INTERVAL_SEC  # 남은 분·초 보존
        player["stipend_at"] = int(now) - rem
        next_min = max(1, (STIPEND_INTERVAL_SEC - rem + 59) // 60)
        next_line = f"다음 +{per_hour}까지 {next_min}분"
    full_note = " · 최대" if is_full else ""
    lines = [
        "⏳ [녹봉 수령 완료!]",
        f"• +{_stipend_g_short(gold)} ({hours}시간분{full_note}) · 보유 {_stipend_g_short(player['gold'])}",
        f"• 시간당 +{per_hour}{bonus_note} · 최대 {STIPEND_MAX_HOURS}시간 ({max_gold})",
        f"• {next_line}",
    ]
    return kakao_text("\n".join(lines), qrs)


def _cmd_protect(db, player, now, arg: str = ""):
    """방지권/파방 — 파괴방지권 보유량·파방 모드 조회/설정.
    [v1.1.1] 기본은 수동(off) — '파방강화'로 원할 때만 사용. '파방 켬'/'방지권 18' 등으로 자동 보호를 명시적으로 켤 수 있다."""
    reply = scene_reply("forge")
    arg_raw = (arg or "").strip()
    tickets = int(player.get("protect_tickets", 0) or 0)
    shield_on = bool(player.get("first_destroy_shield", True))
    shield_txt = "보유 (생애 1회 — '파방강화' 또는 자동 보호 시 사용)" if shield_on else "사용 완료"
    ticket_cost = effective_ticket_food_cost(player)
    sv_discount = TICKET_FOOD_COST - ticket_cost
    sv_note = f" · ⛰️ 산 영지 할인 -{sv_discount}석" if sv_discount > 0 else ""
    if not arg_raw:
        th = protect_threshold(player)
        if th is None:
            mode_txt = "수동 (파방강화) — 원하실 때만 '파방강화'로 방어"
        elif str(player.get("protect_mode")) == "all":
            mode_txt = "전체 자동 (+10강 이상 — 파괴 확률이 생기는 모든 구간)"
        else:
            mode_txt = f"+{th}강 이상 자동 (파괴 시 1장 자동 소모 → 단계 유지)"
        lines = [
            "🛡️ [파괴방지권 — 현황]",
            f"• 최초 파괴 방어: {shield_txt}",
            f"• 보유 파괴방지권: {tickets}장",
            f"• 파방 모드: {mode_txt}",
            "• 사용: '파방강화'라고 명하시면 '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 1회 소모해 단계를 지켜냅니다. (성공·유지 시 미소모)",
            "• 기본은 파방: 수동 (파방강화) — 일반 '검강화'만으로는 최초 파괴 방어·파괴방지권이 절대 자동 소모되지 않습니다.",
            "• 자동 보호를 원하시면: '파방 켬' · '파방 18' · '방지권 10/15/18/19' · '파방 끔'",
            f"• 획득: '파방제작' (군량 {ticket_cost}석{sv_note}) · 주간 영지 순위 결산 보상",
        ]
        return reply(
            "\n".join(lines),
            [qr("파방강화"), qr("파방 켬"), qr("방지권 18"), qr("방지권 끔"), qr("검강화"), qr("내정보")],
        )
    a = arg_raw.replace(" ", "").lower()
    if a.endswith("강"):
        a = a[:-1]
    if a in ("끔", "끄기", "해제", "off"):
        player["protect_mode"] = "off"
        return reply(
            "✅ 파괴방지권 자동 보호를 해제했습니다 (파방: 수동 (파방강화)). 이제 일반 '검강화'에서는 '파괴' 판정 시 최초 파괴 방어·파괴방지권이 소모되지 않고 +0강으로 초기화됩니다. 원하실 때 '파방강화'로 방어하십시오.\n"
            f"• 보유 파괴방지권: {tickets}장 · 최초 파괴 방어: {'보유' if shield_on else '사용 완료'}",
            [qr("파방강화"), qr("방지권"), qr("검강화"), qr("내정보")],
        )
    if a in ("10", "15", "18", "19"):
        player["protect_mode"] = a
        return reply(
            f"✅ 파괴방지권 자동 보호 기준을 +{a}강 이상으로 설정했습니다 (파방: +{a}강~ 자동).\n"
            f"• 이제 일반 '검강화'에서 +{a}강 이상 '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 자동 소모하여 단계를 지켜냅니다.\n"
            f"• 보유 파괴방지권: {tickets}장",
            [qr("파방강화"), qr("방지권"), qr("검강화"), qr("내정보")],
        )
    if a in ("켬", "켜기", "키기", "on", "all", "전체", "자동"):
        player["protect_mode"] = "all"
        return reply(
            "✅ 파괴방지권 자동 보호를 켰습니다 (파방: 전체 자동).\n"
            "• 이제 일반 '검강화'에서 +10강 이상 '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 자동 소모하여 단계를 지켜냅니다.\n"
            f"• 보유 파괴방지권: {tickets}장",
            [qr("파방강화"), qr("방지권"), qr("검강화"), qr("내정보")],
        )
    return reply(
        f"❌ '{arg_raw}'은(는) 설정할 수 없습니다. '10' · '15' · '18' · '19' · '켬(on)' · '끔(off)' 중에서 선택해 주십시오.",
        [qr("파방 10"), qr("파방 15"), qr("파방 18"), qr("파방 19"), qr("파방 켬"), qr("파방 끔"), qr("방지권")],
    )


# ── v1.2.0 군량(둔전) · 현철(채굴·대장간) 명령 ──
FARM_FLAVOR_LINES = [
    "주군의 명을 받들어 둔전에 물을 대었더니 곡식이 무성하옵니다.",
    "황무지를 일군 보람이 있사옵니다 — 군량 창고에 볏섬이 쌓입니다.",
    "봄갈이부터 추수까지 — 주군의 둔전이 알차게 여물었습니다.",
    "군사들이 낫을 들고 일제히 수확하니 군량이 수레에 가득합니다.",
    "비옥한 옥토가 주군의 은덕을 갚아 넉넉한 수확을 바치옵니다.",
]

MINE_FLAVOR_LINES = [
    "{loc}의 암반을 깨니 단단한 철광석이 쏟아져 나옵니다.",
    "{loc} 산길을 더듬어 새 광맥을 찾아냈습니다.",
    "{loc} 광산 갱도에서 현철 원석을 캐냈습니다.",
    "{loc} 계곡에서 광부들이 함성을 지르며 철광을 캐옵니다.",
]


def _cmd_farm(db, player, now):
    """둔전 — 하루 3회(🐎 서량 준마 장착 시 +1/+2회) · 0 G. 기본 30~60석 + 영지별 식량 보너스(곡창 +15·궁 +12·평야 +10·산 +3, 상한 +100석), 15% 풍년 ×1.5."""
    reply = scene_reply("farm")
    today = today_kst(now)
    daily_limit = farm_daily_limit(player)
    horse_bonus = daily_limit - FOOD_FARM_DAILY_LIMIT
    used = _safe_int(player.get("farm_count", 0), 0) if player.get("farm_date") == today else 0
    if used >= daily_limit:
        return reply(
            f"🌾 주군, 오늘의 둔전 수확은 모두 마치셨습니다. ({used}/{daily_limit}회)\n"
            f"• 보유 군량: {int(player.get('food', 0) or 0):,}석\n"
            f"• 자정(KST)이 지나면 내일 다시 {daily_limit}회 수확할 수 있습니다.\n"
            f"• '군량'에서 사용처(군량 병력·장군 훈련·파방제작·명마 소환)를 확인하십시오.",
            [qr("군량"), qr("파방제작"), qr("내정보"), qr("둔전")],
        )
    base = random.randint(FOOD_FARM_BASE_MIN, FOOD_FARM_BASE_MAX)
    bonus, raw_bonus, breakdown = territory_food_bonus(player)
    subtotal = base + bonus
    bounty = _rng() * 100.0 < FOOD_FARM_BOUNTY_RATE
    gained = int(subtotal * FOOD_FARM_BOUNTY_MULT) if bounty else subtotal

    if player.get("farm_date") != today:
        player["farm_date"] = today
        player["farm_count"] = 0
    player["farm_count"] = int(player.get("farm_count", 0) or 0) + 1
    player["food"] = int(player.get("food", 0) or 0) + gained
    remaining = max(0, daily_limit - player["farm_count"])

    flavor = FARM_FLAVOR_LINES[(player["farm_count"] - 1) % len(FARM_FLAVOR_LINES)]
    bonus_detail = territory_food_bonus_text(breakdown)
    if raw_bonus > bonus:
        bonus_detail += f" (상한 {FOOD_TERRITORY_BONUS_CAP}석 적용)"
    lines = [
        f"🌾 [둔전 수확 — 하루 {daily_limit}회 · 0 G]",
        flavor,
        f"• 수확: +{gained}석 (기본 {base}석 + 영지 보너스 {bonus}석)",
        f"• 영지 보너스 +{bonus}석 — {bonus_detail}",
    ]
    if bounty:
        lines.append(f"• ✨ 풍년(대풍)! {subtotal}석 × {FOOD_FARM_BOUNTY_MULT:g} = +{gained}석!")
    if horse_bonus > 0:
        lines.append(f"• 🐎 서량 준마: 둔전 +{horse_bonus}회 (하루 {daily_limit}회)")
    lines.extend([
        f"• 보유 군량: {player['food']:,}석",
        f"• 오늘 남은 둔전: {remaining}/{daily_limit}회 (KST 자정 초기화)",
    ])
    return reply("\n".join(lines), [qr("둔전"), qr("군량"), qr("파방제작"), qr("내정보")])


def _cmd_food_menu(db, player, now):
    """[v2.6.0 → v2.10.0] 군량 메뉴 — 읽기 전용. 사용처는 '군량 병력' · '장군 훈련' · '파방제작' · '명마 소환'.
    [v2.10.0] ⛰️ 산 영지 보유 시 '파방제작' 군량 할인(-10석 per 산, 최대 3곳)을 동적으로 표시."""
    reply = scene_reply("farm")
    food = int(player.get("food", 0) or 0)
    limit = farm_daily_limit(player)
    left = farm_remaining_today(player, now)
    ticket_cost = effective_ticket_food_cost(player)
    sv_discount = TICKET_FOOD_COST - ticket_cost
    sv_note = f" (⛰️ 산 영지 할인 -{sv_discount}석)" if sv_discount > 0 else ""
    lines = [
        "🌾 [군량 — 둔전 · 사용처]",
        f"• 보유 군량: {food:,}석",
        f"• 오늘 남은 둔전: {left}/{limit}회 (하루 {limit}회 · 0 G · KST 자정 초기화)",
        "• 영지 보너스: 곡창(형주·익주·강하) +15석 / 궁 +12석 / 평야 +10석 / 산 +3석 (상한 100석)",
        "",
        f"1) 군량 병력 — {FOOD_TROOP_COST}석 → 병력 +{FOOD_TROOP_GAIN}명",
        f"2) 장군 훈련 — {GENERAL_TRAIN_FOOD_COST}석 → 대표 장군 XP +{GENERAL_TRAIN_XP}",
        f"3) 파방제작 — {ticket_cost}석 → 파괴방지권 1장{sv_note}",
        f"4) 명마 소환 — {HORSE_SUMMON_FOOD_COST}석 → 명마 1필 (하루 {HORSE_SUMMON_DAILY_LIMIT}회)",
        f"• 모병 한도: 랭킹 1~4위 하루 {DAILY_DRAFT_LIMIT_TOP}회 · 5위 이하 하루 {DAILY_DRAFT_LIMIT_CATCHUP}회 (오늘 {draft_daily_limit(db, player)}회)",
        "",
        "명령: '둔전' · '군량 병력' · '장군 훈련' · '파방제작' · '명마 소환'",
    ]
    return reply(
        "\n".join(lines),
        [qr("둔전"), qr("군량 병력"), qr("장군 훈련"), qr("파방제작"), qr("내정보")],
    )


def _food_lack_text(player, need: int, what: str):
    food = int(player.get("food", 0) or 0)
    reply = scene_reply("farm")
    return reply(
        f"💸 군량이 부족합니다 — {what}에는 {need}석이 필요합니다. (보유 {food}석)\n"
        f"• '둔전'으로 군량을 수확하십시오. (하루 {farm_daily_limit(player)}회 · 0 G · KST 자정 초기화)",
        [qr("둔전"), qr("군량"), qr("내정보")],
    )


def _cmd_food_troops(db, player, now):
    """[v2.5.0] 군량 병력 — 20석 → 병력 +10명 (0 G)."""
    reply = scene_reply("farm")
    food = int(player.get("food", 0) or 0)
    if food < FOOD_TROOP_COST:
        return _food_lack_text(player, FOOD_TROOP_COST, "군량 병력")
    player["food"] = food - FOOD_TROOP_COST
    player["troops_reserve"] = max(0, _safe_int(player.get("troops_reserve", 0), 0)) + FOOD_TROOP_GAIN
    sync_troops_total(player)
    return reply(
        "🛡️ [군량 병력 — 군량으로 모병]\n"
        f"• 군량 {FOOD_TROOP_COST}석을 풀어 병력 +{FOOD_TROOP_GAIN}명을 모았습니다. (0 G)\n"
        f"• 보유 병력: {player['troops']:,}명\n"
        f"• 남은 군량: {player['food']:,}석 · 보유 자금: {fmt_gold_full(player['gold'])}\n"
        f"• 모병 일일 한도(랭킹 1~4위 하루 {DAILY_DRAFT_LIMIT_TOP}회 · 5위 이하 하루 {DAILY_DRAFT_LIMIT_CATCHUP}회)와 별도 — 횟수 제한 없이 쓸 수 있습니다.",
        [qr("병력"), qr("모병"), qr("군량"), qr("내정보")],
    )


def _cmd_mine(db, player, now):
    """채굴 — 하루 3회 · 0 G. 현철 2~5개(+산악 영지 보유 시 +1) · 25% 용린석 +1."""
    reply = scene_reply("mine")
    today = today_kst(now)
    used = _safe_int(player.get("mine_count", 0), 0) if player.get("mine_date") == today else 0
    if used >= MINE_DAILY_LIMIT:
        return reply(
            f"⛏️ 주군, 오늘의 채굴은 모두 마치셨습니다. ({used}/{MINE_DAILY_LIMIT}회)\n"
            f"• 보유 현철: {int(player.get('iron', 0) or 0):,}개 · 용린석: {int(player.get('dragon_stone', 0) or 0):,}개\n"
            f"• 자정(KST)이 지나면 내일 다시 {MINE_DAILY_LIMIT}회 캐실 수 있습니다.\n"
            f"• '대장간'의 '파방제작'으로 파괴방지권을 만드십시오.",
            [qr("대장간"), qr("둔전"), qr("내정보"), qr("채굴")],
        )
    location = random.choice(MINE_LOCATIONS)
    iron_base = random.randint(MINE_IRON_MIN, MINE_IRON_MAX)
    mountain = has_mountain_territory(player)
    iron_gain = iron_base + (MINE_MOUNTAIN_BONUS if mountain else 0)
    stone_hit = _rng() * 100.0 < MINE_DRAGON_STONE_RATE

    if player.get("mine_date") != today:
        player["mine_date"] = today
        player["mine_count"] = 0
    player["mine_count"] = int(player.get("mine_count", 0) or 0) + 1
    player["iron"] = int(player.get("iron", 0) or 0) + iron_gain
    if stone_hit:
        player["dragon_stone"] = int(player.get("dragon_stone", 0) or 0) + 1
    remaining = max(0, MINE_DAILY_LIMIT - player["mine_count"])

    flavor = MINE_FLAVOR_LINES[(MINE_LOCATIONS.index(location) + used) % len(MINE_FLAVOR_LINES)].format(loc=location)
    gain_txt = f"+{iron_gain}개 (기본 {iron_base}개"
    gain_txt += f" + 산악 영지 보너스 +{MINE_MOUNTAIN_BONUS})" if mountain else ")"
    lines = [
        f"⛏️ [채굴 — {location} 광산 · 하루 {MINE_DAILY_LIMIT}회 · 0 G]",
        flavor,
        f"• 현철 획득: {gain_txt}",
    ]
    if stone_hit:
        lines.append("• ✨ 희귀 광맥 발견! 용린석 +1개!")
    lines.extend([
        f"• 보유 현철: {player['iron']:,}개 · 용린석: {int(player.get('dragon_stone', 0) or 0):,}개",
        f"• 오늘 남은 채굴: {remaining}/{MINE_DAILY_LIMIT}회 (KST 자정 초기화)",
    ])
    return reply("\n".join(lines), [qr("채굴"), qr("대장간"), qr("둔전"), qr("내정보")])


def _cmd_smith_menu(db, player, now):
    """[v2.4.0] 대장간 메뉴 — 읽기 전용. 철강화·숫돌 제거, 파방제작·낡은 지도만."""
    reply = scene_reply("forge")
    iron = int(player.get("iron", 0) or 0)
    stone = int(player.get("dragon_stone", 0) or 0)
    left = mine_remaining_today(player, now)
    lines = [
        "⚒️ [대장간 — 현철 · 용린석 · 제작]",
        f"• 보유 현철: {iron:,}개 · 용린석: {stone:,}개",
        f"• 오늘 남은 채굴: {left}/{MINE_DAILY_LIMIT}회 (하루 3회 · 0 G · KST 자정 초기화)",
        "• 산악 영지(태항산·무릉산·검각산·왕옥산·회계산) 보유 시 채굴 현철 +1",
        "",
        f"1) 파방제작 — 현철 {IRON_TICKET_COST}개 + 용린석 {TICKET_DRAGON_STONE_COST}개 → 파괴방지권 1장",
        f"2) 낡은 지도 — 골드 2,000만 + 용린석 {SEAL_MAP_STONE_COST}개",
        "    └ 용도가 적히지 않은 빛바랜 비단지도. 펼치면 무언가 보일지도 모른다.",
        "",
        "명령: '채굴' · '파방제작' · '지도 제작' · '지도 펼치기'",
        "• 파괴방지권은 '파방제작'·주간 영지 순위 결산 보상으로 얻습니다.",
    ]
    return reply(
        "\n".join(lines),
        [qr("채굴"), qr("파방제작"), qr("지도 제작"), qr("지도 펼치기"), qr("내정보")],
    )


def _cmd_craft_ticket(db, player, now):
    """[v2.5.0 → v2.10.0] 파방제작 — 군량 100석(-⛰️ 산 영지 할인 최대 -30석 → 최저 70석) → 파괴방지권 1장 (0 G · 하루 제한 없음)."""
    reply = scene_reply("forge")
    food = int(player.get("food", 0) or 0)
    ticket_cost = effective_ticket_food_cost(player)
    sv_discount = TICKET_FOOD_COST - ticket_cost
    if food < ticket_cost:
        return reply(
            f"🌾 파방제작에 군량이 부족합니다 — {ticket_cost}석이 필요합니다. (보유 {food:,}석)\n"
            f"• 부족 {ticket_cost - food}석\n"
            f"• '둔전'으로 군량을 수확하십시오. (하루 {farm_daily_limit(player)}회 · 0 G · KST 자정 초기화)",
            [qr("둔전"), qr("군량"), qr("내정보")],
        )
    player["food"] = food - ticket_cost
    player["protect_tickets"] = int(player.get("protect_tickets", 0) or 0) + 1
    discount_line = (
        f"• ⛰️ 산 영지 할인 -{sv_discount}석 (원가 {TICKET_FOOD_COST}석 → {ticket_cost}석)\n"
        if sv_discount > 0 else ""
    )
    return reply(
        "🛡️ [파방제작 — 파괴방지권 1장 완성!]\n"
        f"• 군량 {ticket_cost}석을 풀어 파괴방지권 1장을 만들었습니다. (0 G)\n"
        f"{discount_line}"
        f"• 보유 파괴방지권: {player['protect_tickets']}장 · 남은 군량: {player['food']:,}석\n"
        f"• 🛡️ {protection_summary(player)}",
        [qr("둔전"), qr("군량"), qr("파방제작"), qr("내정보")],
    )


# ──────────────────────────────────────────────────────────────────────────────
# v1.4.0 ① 전국옥새(傳國玉璽) 이스터에그 쟁탈전 — 비밀 글로벌 상태
#   · db["imperial_seal"]은 최초 1회만 랜덤 보유자를 정하고, 재시작·재배포에도 절대 재추첨하지 않는다.
#   · '옥새'라는 말과 보유 사실은 보유자에게만, 그것도 최초 1회만 스친다(내정보·/health·/지도·랭킹·
#     튜토리얼·대장간·오류 문구 어디에도 절대 노출하지 않는다).
#   · 주간 결산 보상(파괴방지권 10장 + 3억 골드)은 실제 지급 순간에만 안내한다 — 사전 스포일러 금지.
# ──────────────────────────────────────────────────────────────────────────────
def _seal_get(db: dict):
    seal = db.get(IMPERIAL_SEAL_KEY)
    return seal if isinstance(seal, dict) else None


def _seal_owned_territories(db: dict, uid: str) -> list:
    """uid가 현재 점령 중인 영지 이름 목록 (비밀 키·없는 유저 방어)."""
    if not uid or uid in NON_PLAYER_DB_KEYS:
        return []
    p = db.get(uid)
    if not isinstance(p, dict):
        return []
    ters = p.get("territories")
    if not isinstance(ters, dict):
        return []
    return [t for t in ters.keys() if t in TERRITORY_MAP]


def ensure_imperial_seal(db: dict, now: int):
    """옥새 비밀 상태를 1회만 지연 초기화 (플레이어가 1명 이상 있을 때).
    이미 있으면 빠진 필드만 안전하게 메우고 보유자·버전은 절대 재추첨/초기화하지 않는다."""
    seal = db.get(IMPERIAL_SEAL_KEY)
    if isinstance(seal, dict):
        seal.setdefault("initialized", True)
        if not isinstance(seal.get("holder_uid"), str):
            seal["holder_uid"] = ""
        if not isinstance(seal.get("territory"), str):
            seal["territory"] = ""
        seal["location_version"] = max(1, _safe_int(seal.get("location_version", 1), 1))
        seal.setdefault("acquired_at", now)
        seal.setdefault("last_moved_at", now)
        seal["fatigue_defenses"] = max(0, _safe_int(seal.get("fatigue_defenses", 0), 0))
        seal["shield_until"] = _safe_int(seal.get("shield_until", 0), 0)
        if not isinstance(seal.get("last_reward_week"), str) or not seal.get("last_reward_week"):
            seal["last_reward_week"] = kst_week_key(now)
        seal["history_count"] = max(0, _safe_int(seal.get("history_count", 0), 0))
        if not isinstance(seal.get("discoveries"), dict):
            seal["discoveries"] = {}
        return seal
    items = player_items(db)
    if not items:
        return None
    holder_uid = random.choice([uid for uid, _p in items])
    owned = _seal_owned_territories(db, holder_uid)
    territory = random.choice(owned) if owned else ""
    seal = {
        "initialized": True,
        "holder_uid": holder_uid,
        "territory": territory,
        "location_version": 1,
        "acquired_at": now,
        "last_moved_at": now,
        "fatigue_defenses": 0,
        "shield_until": 0,
        "last_reward_week": kst_week_key(now),  # 초기 보유자는 '다음' 주간 결산부터 보상
        "history_count": 0,
        "discoveries": {},
    }
    db[IMPERIAL_SEAL_KEY] = seal
    holder = db.get(holder_uid)
    if isinstance(holder, dict):
        holder["seal_initial_notice"] = True  # 최초 1회만 "옥새를 보유중입니다." — 이번 지급 1회 후 소멸
    return seal


def _grant_seal_weekly_reward(db: dict, seal: dict, wk: str) -> bool:
    """주간 결산 — 영지 초기화보다 먼저, 보유자가 접속하지 않았어도 전역으로 정확히 1회 지급."""
    uid = seal.get("holder_uid") or ""
    holder = db.get(uid) if uid and uid not in NON_PLAYER_DB_KEYS else None
    if isinstance(holder, dict):
        holder["protect_tickets"] = max(0, _safe_int(holder.get("protect_tickets", 0), 0)) + SEAL_WEEK_TICKETS
        holder["gold"] = _safe_int(holder.get("gold", 0), 0) + SEAL_WEEK_GOLD
        holder["seal_reward_notice"] = True  # 실제 지급 순간에만 안내 (사전 스포일러 없음)
    seal["last_reward_week"] = wk
    return True


def _seal_relocate_if_needed(db: dict, seal: dict) -> bool:
    """은닉처가 보유자 수중에서 떠났으면(전쟁 패배·영지쟁탈·월요일 초기화) 소문 없이 재배치.
    다른 보유 영지가 있으면 그중 무작위, 없으면 소지(품 안)='' — location_version을 올려 옛 지도를 낡게 만든다."""
    uid = seal.get("holder_uid") or ""
    ter = seal.get("territory") or ""
    if not ter:
        return False
    owned = _seal_owned_territories(db, uid)
    if ter in owned:
        return False
    seal["territory"] = random.choice(owned) if owned else ""
    seal["location_version"] = _safe_int(seal.get("location_version", 1), 1) + 1
    return True


def seal_win_chance(challenger: dict, holder: dict, fatigue_defenses: int):
    """(최종%, 기본%, 피로도%) — 전투력 비율 20~85% + 방어 피로도 min(30, 횟수×5)%p + 병종 상성(±10%p).
    [v2.4.0] 병종 상성 ±10%p 를 더한 뒤에도 하한 20%·상한 95% 를 지킨다(하한 누락으로 10% 까지 떨어지던 버그 수정)."""
    a = max(0, calc_power(challenger))
    d = max(0, calc_power(holder))
    total = a + d
    ratio = (a / total) if total > 0 else 0.5
    base = max(SEAL_CHANCE_MIN, min(SEAL_CHANCE_MAX, ratio * 100.0))
    bonus = min(SEAL_FATIGUE_CAP, max(0, _safe_int(fatigue_defenses, 0)) * SEAL_FATIGUE_STEP)
    matchup = troop_matchup_bonus_pct(challenger, holder)
    final = max(SEAL_CHANCE_MIN, min(SEAL_CHANCE_TOTAL_CAP, base + bonus + matchup))
    return final, base, bonus


def _cmd_craft_mystery_map(db, player, now):
    """[v2.5.0] 낡은 지도 제작: 골드 2,000만 + 군량 40석 → mystery_maps +1 (여전히 정체 불명 · 비밀)."""
    reply = scene_reply("forge")
    gold = _safe_int(player.get("gold", 0), 0)
    food = _safe_int(player.get("food", 0), 0)
    lack = []
    if gold < SEAL_MAP_GOLD_COST:
        lack.append(f"골드 {SEAL_MAP_GOLD_COST - gold:,} 부족 (필요 {SEAL_MAP_GOLD_COST:,}·보유 {gold:,})")
    if food < SEAL_MAP_FOOD_COST:
        lack.append(f"군량 {SEAL_MAP_FOOD_COST - food}석 부족 (필요 {SEAL_MAP_FOOD_COST}·보유 {food:,})")
    if lack:
        return reply(
            "📜 낡은 지도를 만들 재료가 부족합니다.\n"
            f"• {' / '.join(lack)}\n"
            f"• '출석'으로 골드를, '둔전'(하루 {farm_daily_limit(player)}회 · 0 G)으로 군량을 모으십시오.",
            [qr("둔전"), qr("출석"), qr("내정보")],
        )
    player["gold"] = gold - SEAL_MAP_GOLD_COST
    player["food"] = food - SEAL_MAP_FOOD_COST
    player["mystery_maps"] = _safe_int(player.get("mystery_maps", 0), 0) + 1
    return reply(
        "📜 오래된 비단지도를 손에 넣었습니다. 붉은 실로 봉인된 채 알아볼 수 없는 문양만 희미하게 비칩니다.\n"
        "• '지도 펼치기'로 봉인을 풀어 보십시오.",
        [qr("지도 펼치기"), qr("둔전"), qr("내정보")],
    )


def _cmd_open_mystery_map(db, player, uid, now):
    """지도 펼치기 — 낡은 지도 1장 소모, 붉은 인장의 흔적(은닉 영지 + 주인)을 비공개로 확인.
    '옥새'라는 말은 여기서도 쓰지 않는다. 보유자가 자기 지도를 열면 소모하지 않고 놀려 준다."""
    maps = _safe_int(player.get("mystery_maps", 0), 0)
    if maps < 1:
        return kakao_text(
            "📜 보유한 낡은 지도가 없습니다. '지도 제작'으로 만들 수 있습니다.",
            [qr("둔전"), qr("내정보")],
        )
    seal = ensure_imperial_seal(db, now)
    if seal is None:
        return kakao_text("📜 지도가 아무것도 가리키지 않습니다.", [qr("둔전"), qr("내정보")])
    holder_uid = seal.get("holder_uid") or ""
    if uid == holder_uid:
        # 보유자 본인 — 지도는 소모되지 않는다
        return kakao_text(
            "🗺️ …이 붉은 인장의 기운은 바로 주군 자신의 품에서 나오고 있습니다!",
            [qr("내정보"), qr("둔전")],
        )
    holder = db.get(holder_uid) if holder_uid not in NON_PLAYER_DB_KEYS else None
    holder_name = holder.get("name", "???") if isinstance(holder, dict) else "???"
    if not isinstance(seal.get("discoveries"), dict):
        seal["discoveries"] = {}
    prev = seal["discoveries"].get(uid)
    cur_ver = _safe_int(seal.get("location_version", 1), 1)
    ter = seal.get("territory") or ""
    # [v2.4.0] 이미 같은 위치 버전의 흔적을 쥐고 있으면 낡은 지도를 다시 소모하지 않는다(중복 소모 버그 수정)
    if isinstance(prev, dict) and _safe_int(prev.get("location_version", 0), 0) == cur_ver:
        if ter:
            text = (
                "📜 이미 같은 흔적을 쥐고 있습니다 — 낡은 지도는 소모되지 않았습니다.\n"
                f"• 흔적이 가리키는 곳: [{ter}] (주인: {holder_name})\n"
                "• 이 흔적이 식기 전에 직접 찾아가 보시겠습니까?"
            )
        else:
            text = (
                "📜 이미 같은 흔적을 쥐고 있습니다 — 낡은 지도는 소모되지 않았습니다.\n"
                "• 붉은 기운이 땅이 아니라 어떤 사람의 품속에서 어른거립니다…\n"
                f"• 흔적이 가리키는 자: {holder_name}\n"
                "• 직접 찾아가 보시겠습니까?"
            )
        retry_after = _safe_int(prev.get("retry_after", 0), 0)
        if retry_after > now:
            text += f"\n• 아직 흔적이 흐릿합니다 — {fmt_duration(retry_after - now)} 뒤 다시 추적할 수 있습니다."
        return kakao_text(text, [qr("흔적 추적"), qr("내정보"), qr("둔전")])
    player["mystery_maps"] = maps - 1
    seal["discoveries"][uid] = {
        "location_version": cur_ver,
        "revealed_at": now,
        "retry_after": 0,
    }
    if ter:
        text = (
            "🗺️ 봉인을 풀자 낡은 먹선 끝에 붉은 인장(印章) 모양의 기운이 스며 나옵니다…\n"
            f"• 흔적이 가리키는 곳: [{ter}] (주인: {holder_name})\n"
            "• 이 흔적이 식기 전에 직접 찾아가 보시겠습니까?"
        )
    else:
        text = (
            "🗺️ 봉인을 풀자 붉은 기운이 땅이 아니라 어떤 사람의 품속에서 어른거립니다…\n"
            f"• 흔적이 가리키는 자: {holder_name}\n"
            "• 직접 찾아가 보시겠습니까?"
        )
    return kakao_text(text, [qr("흔적 추적"), qr("내정보"), qr("둔전")])


def _cmd_seal_status(db, player, uid, now):
    """'옥새'/'옥새 확인'/'인장'/'인장 확인' — 보유자에게만 최소한의 문구. 비보유자는 평범한 폴백."""
    seal = _seal_get(db)
    if seal is None or seal.get("holder_uid") != uid:
        return kakao_text(FALLBACK_TEXT, default_quick_replies())
    lines = ["옥새를 보유중입니다."]
    ter = seal.get("territory") or ""
    if ter:
        lines.append(f"위치: {ter}")
    # [v2.4.0] 보유자 UX — 상태 응답에서 바로 '옥새 은닉'으로 이동할 수 있게 퀵리플라이 추가 (문구는 최소 유지)
    return kakao_text("\n".join(lines), [qr("옥새 은닉"), qr("옥새"), qr("내정보")])


def _cmd_seal_hide(db, player, uid, now, arg):
    """'옥새 은닉 <영지>' 계열 — 보유자 전용. 소유 영지 확인 · 첫 은닉은 쿨타임 없음 · 이후 6시간.
    옮기면 location_version+1 → 이전 지도 흔적은 모두 낡은 것이 된다. 응답은 최소한만."""
    seal = _seal_get(db)
    if seal is None or seal.get("holder_uid") != uid:
        return kakao_text(FALLBACK_TEXT, default_quick_replies())
    arg = (arg or "").strip()
    owned = _seal_owned_territories(db, uid)
    if not arg:
        if owned:
            return kakao_text(
                "어느 영지에 두시겠습니까? — 보유 영지: " + ", ".join(owned),
                [qr(f"옥새 은닉 {t}") for t in owned[:4]] + [qr("옥새"), qr("내정보")],
            )
        return kakao_text("점령 중인 영지가 없습니다.", [qr("내정보")])
    target = LEGACY_TERRITORY_ALIASES.get(arg, arg)
    if target not in TERRITORY_MAP or target not in owned:
        return kakao_text("그곳은 주군의 영지가 아닙니다.", [qr("옥새"), qr("내정보")])
    cur = seal.get("territory") or ""
    if target == cur:
        return kakao_text(f"[{target}]에 두었습니다.", [qr("옥새"), qr("내정보")])
    if cur != "" and now - _safe_int(seal.get("last_moved_at", 0), 0) < SEAL_MOVE_COOLDOWN:
        # [v2.4.0] 6시간 쿨타임 — 남은 시간을 정확히 안내 (기존 문구 '아직 옮길 수 없습니다' 유지)
        rem = max(1, SEAL_MOVE_COOLDOWN - (now - _safe_int(seal.get("last_moved_at", 0), 0)))
        rh, rm = rem // 3600, (rem % 3600) // 60
        if rh == 0 and rm == 0:
            rm = 1
        return kakao_text(
            f"아직 옮길 수 없습니다. 남은 대기 {rh}시간 {rm}분",
            [qr("옥새"), qr("내정보")],
        )
    seal["territory"] = target
    seal["last_moved_at"] = now
    seal["location_version"] = _safe_int(seal.get("location_version", 1), 1) + 1
    return kakao_text(f"[{target}]에 두었습니다.", [qr("옥새"), qr("내정보")])


def _cmd_seal_challenge(db, player, uid, now, instant: bool = False):
    """'흔적 추적'/'추적 도전'/'인장 쟁탈'/'옥새 쟁탈' — 현재 location_version에 유효한 발견이 있어야만.
    승리: 옥새 이전 + 보유자 골드의 10%(최대 1,000만 G) 탈취 + 새 보유자 영지 무작위 자동 은닉.
    패배: 손실 0 · 피로도 +5%p(최대 +30%p) · 15분 대기(군량 30석 '군량 추적' 즉시 재시도)."""
    seal = ensure_imperial_seal(db, now)
    if seal is None:
        return kakao_text("🌫️ 현재 따라갈 수 있는 지도의 흔적이 없습니다.", [qr("둔전"), qr("내정보")])
    if seal.get("holder_uid") == uid:
        return kakao_text("옥새를 보유중입니다.", [qr("내정보")])
    discoveries = seal.get("discoveries") if isinstance(seal.get("discoveries"), dict) else {}
    disco = discoveries.get(uid)
    if not isinstance(disco, dict):
        return kakao_text("🌫️ 현재 따라갈 수 있는 지도의 흔적이 없습니다.", [qr("둔전"), qr("내정보")])
    if _safe_int(disco.get("location_version", 0), 0) != seal["location_version"]:
        return kakao_text(
            "🌫️ 지도에 남았던 붉은 흔적이 흩어졌습니다… 그곳엔 아무것도 없습니다. 새 지도로 다시 찾아야 합니다.",
            [qr("둔전"), qr("내정보")],
        )
    shield_until = _safe_int(seal.get("shield_until", 0), 0)
    if now < shield_until:
        return kakao_text(
            f"🛡️ 인장 주위에 붉은 기운이 잠시 흐릿합니다. {fmt_duration(shield_until - now)} 뒤에 다시 추적할 수 있습니다.",
            [qr("내정보")],
        )
    retry_after = _safe_int(disco.get("retry_after", 0), 0)
    if retry_after > now:
        if not instant:
            return kakao_text(
                f"🌫️ 아직 흔적이 흐릿합니다. {fmt_duration(retry_after - now)} 뒤에 다시 추적할 수 있습니다."
                f" (군량 {SEAL_RETRY_FOOD_COST}석으로 즉시 추적: '군량 추적')",
                [qr("군량 추적"), qr("내정보")],
            )
        food = _safe_int(player.get("food", 0), 0)
        if food < SEAL_RETRY_FOOD_COST:
            return kakao_text(
                f"🌾 군량이 부족합니다 — 즉시 추적에는 군량 {SEAL_RETRY_FOOD_COST}석이 필요합니다. (보유 {food}석)",
                [qr("둔전"), qr("내정보")],
            )
        player["food"] = food - SEAL_RETRY_FOOD_COST
    holder_uid = seal.get("holder_uid") or ""
    holder = db.get(holder_uid) if holder_uid not in NON_PLAYER_DB_KEYS else None
    if not isinstance(holder, dict):
        return kakao_text("🌫️ 흔적이 스러졌습니다.", default_quick_replies())
    chance, _base, _bonus = seal_win_chance(player, holder, seal.get("fatigue_defenses", 0))
    won = _rng() * 100.0 < chance
    if won:
        old_gold = max(0, _safe_int(holder.get("gold", 0), 0))
        stolen = min(SEAL_STEAL_CAP, int(old_gold * SEAL_STEAL_RATE))
        holder["gold"] = old_gold - stolen
        player["gold"] = _safe_int(player.get("gold", 0), 0) + stolen
        owned = _seal_owned_territories(db, uid)
        seal["holder_uid"] = uid
        seal["territory"] = random.choice(owned) if owned else ""
        seal["location_version"] = _safe_int(seal.get("location_version", 1), 1) + 1
        seal["acquired_at"] = now
        seal["last_moved_at"] = now
        seal["fatigue_defenses"] = 0
        seal["shield_until"] = now + SEAL_SHIELD_SECONDS
        seal["discoveries"] = {}
        seal["history_count"] = _safe_int(seal.get("history_count", 0), 0) + 1
        # 패자가 다음 명령 때 알게 될 비공개 통지 (1회 표시 후 소멸)
        holder["seal_lost_notice"] = stolen
        holder["seal_initial_notice"] = False
        holder["seal_defend_notice"] = False
        # 승자는 이 승리 문구에서 이미 "옥새를 보유중입니다."를 보았으므로 중복 최초 고지를 남기지 않는다
        player["seal_initial_notice"] = False
        player["seal_lost_notice"] = None
        player["seal_defend_notice"] = False
        return kakao_text(
            f"옥새를 보유중입니다.\n탈취 골드: {fmt_gold(stolen)}",
            [qr("옥새"), qr("내정보")],
        )
    max_def = SEAL_FATIGUE_CAP // SEAL_FATIGUE_STEP
    seal["fatigue_defenses"] = min(max_def, max(0, _safe_int(seal.get("fatigue_defenses", 0), 0)) + 1)
    disco["retry_after"] = now + SEAL_RETRY_COOLDOWN
    holder["seal_defend_notice"] = True  # 수호자에게 1회 조용히 알림 (규칙·보상 스포일러 없음)
    return kakao_text(
        f"🛡️ 수호자에게 막혔습니다. {fmt_duration(SEAL_RETRY_COOLDOWN)} 뒤 같은 흔적을 다시 추적할 수 있습니다."
        f" (군량 {SEAL_RETRY_FOOD_COST}석으로 즉시 추적: '군량 추적')",
        [qr("군량 추적"), qr("내정보"), qr("둔전")],
    )


# ──────────────────────────────────────────────────────────────────────────────
# [v2.8.0] 👑 천자 하사 — 하루 1회 무료 청원 1장(출석 시 자동 청원 · 전원 공정 · 영지 보너스 없음)
#   db["royal_grant_state"] (NON_PLAYER_DB_KEYS) = {
#       "entries_by_date": {"YYYY-MM-DD": {uid: {"name", "ticket", "at"}}},
#       "settled_dates": [...최근 14일], "last_settled_date": "YYYY-MM-DD",
#       "last_result": {"date","winner_id","winner_name","winner_ticket","participants","prize","part_prize"},
#   }
#   · 청원 등록은 오직 '출석' 성공 순간 자동 1장(죽간 번호 #001~#999) — 별도 필수 명령어 없음
#   · '하사'류 명령은 현황 조회 전용(읽기 전용 · 오늘 출석 후 미등록 기존 유저만 1회 소급 청원)
#   · 매일 자정(KST)이 지나면 지난 날짜 청원 제후 중 1명에게 황은 1억 G(1명만 청원해도 그 1명이 황은!) · 나머지 전원에게 노자 500만 G
#   · 오래된 날짜부터 자동 정산 · 정산한 날짜는 entries_by_date에서 pop · settled_dates로 멱등(재지급 0)
#   · 개인 알림 큐(royal_grant_notices) + 천하 속보('기록') 1줄 + last_result
# ──────────────────────────────────────────────────────────────────────────────
def _royal_grant_g_short(amount) -> str:
    """[v2.8.0] 알림용 금액 표기 — 100,000,000 → '1억 G' · 5,000,000 → '500만 G'."""
    return fmt_gold(amount).replace(" 골드", " G")


def _royal_grant_state(db: dict) -> dict:
    """[v2.8.0] db["royal_grant_state"]를 없으면 만들고 껍데기를 채운다."""
    st = db.get(ROYAL_GRANT_STATE_KEY)
    if not isinstance(st, dict):
        st = {}
        db[ROYAL_GRANT_STATE_KEY] = st
    if not isinstance(st.get("entries_by_date"), dict):
        st["entries_by_date"] = {}
    if not isinstance(st.get("settled_dates"), list):
        st["settled_dates"] = []
    if not isinstance(st.get("last_settled_date"), str):
        st["last_settled_date"] = ""
    return st


def _royal_grant_entries_for(db: dict, date_str: str) -> dict:
    """[v2.8.0] 읽기 전용 — 해당 날짜 청원 딕셔너리 (없으면 빈 딕셔너리 · DB 변형 0)."""
    st = db.get(ROYAL_GRANT_STATE_KEY) if isinstance(db, dict) else None
    if not isinstance(st, dict):
        return {}
    ebd = st.get("entries_by_date")
    if not isinstance(ebd, dict):
        return {}
    ent = ebd.get(date_str)
    return ent if isinstance(ent, dict) else {}


def _queue_player_notice(player: dict, key: str, text: str) -> None:
    """[v2.8.0] 다음 카카오톡 명령 때 1회만 보여 줄 개인 알림 큐(최근 5줄) — _consume_player_notices 가 소비."""
    if not isinstance(player, dict):
        return
    arr = player.get(key)
    if not isinstance(arr, list):
        arr = []
    arr.append(str(text or "")[:300])
    player[key] = arr[-5:]


def _royal_grant_new_ticket(entries: dict) -> str:
    """[v2.8.0] 오늘 청원 제후와 겹치지 않는 청원 죽간 번호 '001'~'999'."""
    used = set()
    if isinstance(entries, dict):
        for v in entries.values():
            if isinstance(v, dict) and v.get("ticket"):
                used.add(str(v.get("ticket")))
    for _ in range(40):
        t = f"{random.randint(ROYAL_GRANT_TICKET_MIN, ROYAL_GRANT_TICKET_MAX):03d}"
        if t not in used:
            return t
    for n in range(ROYAL_GRANT_TICKET_MIN, ROYAL_GRANT_TICKET_MAX + 1):
        t = f"{n:03d}"
        if t not in used:
            return t
    return f"{random.randint(ROYAL_GRANT_TICKET_MIN, ROYAL_GRANT_TICKET_MAX):03d}"


def _royal_grant_register(db: dict, player: dict, uid: str, now: int) -> tuple:
    """[v2.8.0] 👑 오늘 청원 1장 자동 등록(출석 전용 · 같은 날 중복 0) — (ticket, is_new, 오늘 청원 수).
    이미 등록돼 있으면 기존 죽간 번호를 그대로 반환한다(중복 청원·차감 없음)."""
    today = today_kst(now)
    st = _royal_grant_state(db)
    ebd = st["entries_by_date"]
    entries = ebd.get(today)
    if not isinstance(entries, dict):
        entries = {}
        ebd[today] = entries
    cur = entries.get(uid)
    if isinstance(cur, dict) and cur.get("ticket"):
        player["royal_grant_date"] = today
        player["royal_grant_ticket"] = str(cur.get("ticket"))
        return str(cur.get("ticket")), False, len(entries)
    ticket = _royal_grant_new_ticket(entries)
    entries[uid] = {"name": str(player.get("name") or "무명"), "ticket": ticket, "at": int(now)}
    player["royal_grant_date"] = today
    player["royal_grant_ticket"] = ticket
    return ticket, True, len(entries)


def _royal_grant_last_result_line(st: dict) -> str:
    """[v2.8.0] 직전 회차 황은 수령자 1줄."""
    lr = st.get("last_result") if isinstance(st, dict) and isinstance(st.get("last_result"), dict) else None
    if not lr or not lr.get("winner_name"):
        return "• 지난 황은 수령자: 아직 없음 — 오늘 자정 첫 하사!"
    d = str(lr.get("date") or "")
    dmmdd = f"{d[5:7]}/{d[8:10]}" if len(d) >= 10 else d
    return (
        f"• 지난({dmmdd}) 황은 수령자: {lr.get('winner_name')} "
        f"({_royal_grant_g_short(ROYAL_GRANT_FIRST_PRIZE)} · 청원 {lr.get('participants') or 0}명)"
    )


def _settle_royal_grant_if_needed(db: dict, now: int) -> bool:
    """[v2.8.0] 👑 자정이 지난 미정산 하사 회차를 오래된 날짜부터 자동 정산 (정확히 1회 · 멱등).
    · 천자가 1명을 택해 황은 +1억 G(청원자가 1명뿐이어도 그 1명이 황은!) · 나머지 청원 제후 전원에게 노자 +500만 G
    · 개인 알림 큐(royal_grant_notices) + 천하 속보(feed) 1줄 + last_result 기록
    · 정산 후 entries_by_date.pop(date) · last_settled_date·settled_dates(최근 14일) 기록
    반환: 하나라도 정산했으면 True(저장 필요 플래그)."""
    st = db.get(ROYAL_GRANT_STATE_KEY) if isinstance(db, dict) else None
    if not isinstance(st, dict):
        return False
    ebd = st.get("entries_by_date")
    if not isinstance(ebd, dict) or not ebd:
        return False
    today = today_kst(now)
    settled = st.get("settled_dates")
    if not isinstance(settled, list):
        settled = []
    due = sorted(d for d in ebd.keys() if isinstance(d, str) and d < today)
    if not due:
        return False
    changed = False
    for date in due:
        entries = ebd.pop(date, None)
        if date in settled:
            if entries is not None:
                changed = True
            continue  # 이미 정산한 날짜 — 재지급 0
        if not isinstance(entries, dict):
            entries = {}
        valid_ids = []
        for pid, ent in entries.items():
            if not isinstance(ent, dict):
                continue
            p = db.get(pid)
            if isinstance(p, dict) and pid not in NON_PLAYER_DB_KEYS:
                valid_ids.append(pid)
        winner_id = random.choice(valid_ids) if valid_ids else ""
        winner_ent = entries.get(winner_id) if winner_id else None
        winner_p = db.get(winner_id) if winner_id else None
        winner_name = str((winner_ent or {}).get("name") or (winner_p or {}).get("name") or "무명") if winner_id else ""
        winner_ticket = str((winner_ent or {}).get("ticket") or "") if winner_id else ""
        mmdd = f"{date[5:7]}/{date[8:10]}" if len(date) >= 10 else date
        n = sum(1 for ent in entries.values() if isinstance(ent, dict))
        for pid, ent in entries.items():
            if not isinstance(ent, dict):
                continue
            p = db.get(pid)
            if not isinstance(p, dict) or pid in NON_PLAYER_DB_KEYS:
                continue
            if pid == winner_id:
                p["gold"] = _safe_int(p.get("gold", 0), 0) + ROYAL_GRANT_FIRST_PRIZE
                _queue_player_notice(
                    p, "royal_grant_notices",
                    f"👑 [천자 하사 · 황은!] 천자께서 {mmdd} 주군의 청원을 택하셨습니다! 황은 +{_royal_grant_g_short(ROYAL_GRANT_FIRST_PRIZE)} (총 {n}명 청원)",
                )
            else:
                p["gold"] = _safe_int(p.get("gold", 0), 0) + ROYAL_GRANT_PART_PRIZE
                _queue_player_notice(
                    p, "royal_grant_notices",
                    f"📜 [천자 하사 · 노자] {mmdd} 황은은 {winner_name}님께 돌아갔습니다. 노자 +{_royal_grant_g_short(ROYAL_GRANT_PART_PRIZE)} 지급!",
                )
        if winner_name:
            _arena_feed_push(db, "news",
                             f"👑 {mmdd} 천자 하사 황은: {winner_name} (1억 G · 청원 {n}명)", now)
        st["last_result"] = {
            "date": date, "winner_id": winner_id, "winner_name": winner_name,
            "winner_ticket": winner_ticket, "participants": n,
            "prize": ROYAL_GRANT_FIRST_PRIZE, "part_prize": ROYAL_GRANT_PART_PRIZE,
        }
        st["last_settled_date"] = date
        settled.append(date)
        changed = True
    st["settled_dates"] = settled[-ROYAL_GRANT_SETTLED_KEEP:]
    return changed


# ──────────────────────────────────────────────────────────────────────────────
# [v2.8.0] 🏆 월요일 초기화 정산 대박 — 주간 영지 초기화 '직전' 1회 정산 (멱등)
# ──────────────────────────────────────────────────────────────────────────────
def _territory_weekly_ranked_players(db: dict) -> list:
    """[v2.10.0] 🏆 주간 개인 순위 후보 — 영지 1곳 이상 보유 주군.
    정렬: ① 영지 수 ↓ ② 병력 ↓ ③ 검 강화(티어 ↓ → 강화 ↓) ④ 이름 ↑ (결정론적)."""
    cands = []
    for uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        ters = p.get("territories")
        if not isinstance(ters, dict) or not ters:
            continue
        cands.append((uid, p))
    cands.sort(key=lambda up: (
        -len(up[1].get("territories") or {}),
        -max(0, _safe_int(up[1].get("troops", 0), 0)),
        -int(_safe_int(up[1].get("tier", 1), 1)),
        -max(0, _safe_int(up[1].get("enhance_level", 0), 0)),
        str(up[1].get("name") or ""),
    ))
    return cands


def _settle_territory_weekly_if_needed(db: dict, wk: str, now: int) -> bool:
    """[v2.10.0] 🏆 주간 개인 순위 결산 — 새 주차 첫 진입(refresh_weeks) 때 영지 초기화 전에 정확히 1회.
    · 대상: 영지 1곳 이상 보유 주군만 (0곳 미지급)
    · 순위: 영지 수 → 병력 → 검 강화(티어→강화) → 이름
    · 보상: TERRITORY_WEEKLY_RANK_REWARDS (1위 5억+파방10+군량250 ~ 6위+ 3,000만+파방1)
    · duel_ranking_state.territory_weekly_settled_week == wk 이면 재지급 0 (멱등 · 새 최상위 키 없음)
    · 개인 알림 큐(territory_weekly_notices) + 천하 속보 1줄
    반환: 이번 호출에서 멱등 기록을 새로 남겼으면 True(저장 필요)."""
    if wk < TERRITORY_RESET_START_WEEK:
        return False
    st = _duel_ranking_state(db, now)
    if st.get("territory_weekly_settled_week") == wk:
        return False
    prev_week = kst_week_key(now - 7 * 86400)  # 직전 주차 (새 주차 첫 진입 시점의 지난주)
    ranked = _territory_weekly_ranked_players(db)
    recipients = 0
    top = None
    for rank, (_uid, p) in enumerate(ranked, 1):
        rw = territory_weekly_rank_reward(rank)
        g = int(rw["gold"])
        t = int(rw["tickets"])
        f = int(rw["food"])
        n = len(p.get("territories") or {})
        troops = max(0, _safe_int(p.get("troops", 0), 0))
        tier = int(_safe_int(p.get("tier", 1), 1))
        lv = max(0, _safe_int(p.get("enhance_level", 0), 0))
        p["gold"] = _safe_int(p.get("gold", 0), 0) + g
        if t > 0:
            p["protect_tickets"] = max(0, _safe_int(p.get("protect_tickets", 0), 0)) + t
        if f > 0:
            p["food"] = max(0, _safe_int(p.get("food", 0), 0)) + f
        notice = (
            f"🏆 [주간 영지 순위 결산 ({prev_week})] {rank}위 (영지 {n}곳·병력 {troops}·{tier}티어 +{lv}강) → +{fmt_gold_full(g)} · 파방 +{t}장"
            + (f" · 군량 +{f}석" if f else "")
        )
        _queue_player_notice(p, "territory_weekly_notices", notice)
        recipients += 1
        if rank == 1:
            top = (str(p.get("name") or "무명"), n, troops, g, t)
    if recipients > 0 and top is not None:
        top_name, top_n, top_troops, top_gold, top_t = top
        _arena_feed_push(
            db, "news",
            f"🏆 {prev_week} 주간 영지 순위 결산 1위 {top_name} — 영지 {top_n}곳 · 병력 {top_troops} · {_royal_grant_g_short(top_gold)} · 파방 {top_t}장 (총 {recipients}명)",
            now,
        )
    st["territory_weekly_settled_week"] = wk
    return True


def _settle_faction_weekly_if_needed(db: dict, wk: str, now: int) -> bool:
    """[v2.10.0] 🏴 주간 3국 세력 승리 보상 — 새 주차 첫 진입(refresh_weeks)에서 week_score=0 초기화·영지 초기화 직전에 정확히 1회.
    · 세력 정렬: 주간 점수 합 ↓ → 총 영지 수 ↓ → 총 전투력(calc_power) ↓ → 고정 순서(위·촉·오)
    · 지급: 각 세력 소속 week_score > 0 인 주군 전원에게 FACTION_WEEKLY_RANK_REWARDS (1위 2억+파방5+군량100 / 2위 1억+2+50 / 3위 3,000만+1)
    · 개인 순위 보상과 중복 수령 가능 · 점수 합 0인 주차는 지급 0(마커만 기록)
    · duel_ranking_state.faction_weekly_settled_week == wk 이면 재지급 0 (멱등 · 새 최상위 키 없음)
    반환: 이번 호출에서 멱등 기록을 새로 남겼으면 True(저장 필요)."""
    if wk < TERRITORY_RESET_START_WEEK:
        return False
    st = _duel_ranking_state(db, now)
    if st.get("faction_weekly_settled_week") == wk:
        return False
    prev_week = kst_week_key(now - 7 * 86400)
    stats = {f: {"score": 0, "territories": 0, "power": 0} for f in FACTIONS}
    members = {f: [] for f in FACTIONS}
    for _uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        f = p.get("faction")
        if f not in stats:
            continue
        stats[f]["score"] += max(0, _safe_int(p.get("week_score", 0), 0))
        stats[f]["territories"] += len(p.get("territories") or {})
        stats[f]["power"] += calc_power(p)
        members[f].append(p)
    total_score = sum(stats[f]["score"] for f in FACTIONS)
    ranked = sorted(FACTIONS, key=lambda f: (
        -stats[f]["score"], -stats[f]["territories"], -stats[f]["power"], FACTIONS.index(f)
    ))
    recipients = 0
    if total_score > 0:
        for frank, f in enumerate(ranked, 1):
            rw = faction_weekly_rank_reward(frank)
            g = int(rw["gold"])
            t = int(rw["tickets"])
            fd = int(rw["food"])
            for p in members[f]:
                if max(0, _safe_int(p.get("week_score", 0), 0)) <= 0:
                    continue
                p["gold"] = _safe_int(p.get("gold", 0), 0) + g
                if t > 0:
                    p["protect_tickets"] = max(0, _safe_int(p.get("protect_tickets", 0), 0)) + t
                if fd > 0:
                    p["food"] = max(0, _safe_int(p.get("food", 0), 0)) + fd
                notice = (
                    f"🏴 [주간 3국 결산 ({prev_week})] {f} {frank}위! → +{fmt_gold_full(g)} · 파방 +{t}장"
                    + (f" · 군량 +{fd}석" if fd else "")
                )
                _queue_player_notice(p, "territory_weekly_notices", notice)
                recipients += 1
        top_f = ranked[0]
        _arena_feed_push(
            db, "news",
            f"🏴 {prev_week} 주간 3국 결산 — {top_f} 1위 ({stats[top_f]['score']}점 · 수령 {recipients}명)",
            now,
        )
    st["faction_weekly_settled_week"] = wk
    return True


def _consume_player_notices(player: dict) -> list:
    """다음 명령 때 1회만 보여 줄 비공개 통지들을 뽑아내고 즉시 지운다."""
    out = []
    if player.get("seal_initial_notice"):
        out.append("옥새를 보유중입니다.")
        player["seal_initial_notice"] = False
    if player.get("seal_reward_notice"):
        out.append("👑 옥새를 지켜내어 파괴방지권 10장 + 3억 골드가 지급되었습니다.")
        player["seal_reward_notice"] = False
    if player.get("seal_lost_notice") is not None:
        stolen = _safe_int(player.get("seal_lost_notice", 0), 0)
        out.append(f"옥새를 빼앗겼습니다. (-{fmt_gold(stolen)})")
        player["seal_lost_notice"] = None
    if player.get("seal_defend_notice"):
        out.append("누군가 숨겨 둔 곳을 다녀갔으나 지켜 냈습니다.")
        player["seal_defend_notice"] = False
    # [v1.5.0] 웹 거래소 1회 알림 — 다음 카카오톡 명령 때 한 번만 붙이고 즉시 비운다
    trade_notices = player.get("trade_notices")
    if isinstance(trade_notices, list) and trade_notices:
        for line in trade_notices:
            text_line = str(line or "").strip()
            if text_line:
                out.append(text_line)
        player["trade_notices"] = []
    elif not isinstance(trade_notices, list):
        player["trade_notices"] = []
    # [v1.8.0] 천하비무 시즌 결산 보상 1회 알림 — 다음 카카오톡 명령 때 한 번만 붙이고 즉시 비운다
    duel_notices = player.get("duel_reward_notices")
    if isinstance(duel_notices, list) and duel_notices:
        for line in duel_notices:
            text_line = str(line or "").strip()
            if text_line:
                out.append(text_line)
        player["duel_reward_notices"] = []
    elif not isinstance(duel_notices, list):
        player["duel_reward_notices"] = []
    # [v2.8.0] 🏆 주간 영지 정산 · 👑 천자 하사 정산 1회 알림 — 다음 카카오톡 명령 때 한 번만 붙이고 즉시 비운다
    for _nk in ("territory_weekly_notices", "royal_grant_notices"):
        _arr = player.get(_nk)
        if isinstance(_arr, list) and _arr:
            for line in _arr:
                text_line = str(line or "").strip()
                if text_line:
                    out.append(text_line)
            player[_nk] = []
    return out


def _prepend_notices(resp, notices: list):
    """응답의 첫 simpleText 맨 앞에 비공개 통지를 한 줄씩 붙인다(이미 같은 문구가 있으면 생략, 1,000자 제한 유지)."""
    if not notices:
        return resp
    data = resp.get_json() if hasattr(resp, "get_json") else None
    if not isinstance(data, dict):
        return resp
    template = data.get("template") or {}
    outputs = template.get("outputs") or []
    target = None
    for o in outputs:
        if isinstance(o, dict) and "simpleText" in o:
            target = o
            break
    if target is None:
        prefix = "\n".join(notices)
        outputs.insert(0, {"simpleText": {"text": _clip(prefix, 1000)}})
        template["outputs"] = outputs[:3]
    else:
        existing = target["simpleText"].get("text", "")
        fresh = [ln for ln in notices if ln and ln not in existing]
        if not fresh:
            return jsonify(data)
        combined = "\n".join(fresh) + "\n\n" + existing
        if len(combined) > 1000:
            combined = combined[:999] + "…"
        target["simpleText"]["text"] = combined
    return jsonify(data)


# ──────────────────────────────────────────────────────────────────────────────
# v1.4.0 ② 영지쟁탈 — 점령된 타 주군 영지 1곳 공성 (v1.4.1부터 같은 세력 포함 · 기존 '전쟁'은 100% 불변)
# ──────────────────────────────────────────────────────────────────────────────
def _territory_shield_until(db: dict, name: str) -> int:
    shields = db.get(TERRITORY_SHIELDS_KEY)
    if not isinstance(shields, dict):
        return 0
    return _safe_int(shields.get(name, 0), 0)


def territory_contest_chance(attacker: dict, defender: dict, ter_lv: int):
    """(최종%, 기본%, 요새 차감%p) — 전투력 비율 25~85% − (Lv-1)×3%p + 병종 상성(±10%p) + 장군 대결(±15%p) + 명마 버프(백룡구 + / 북방 철갑마 -), 최종 20~80% 클램프.
    [v1.8.0] 장군이 없으면 장군 보정은 0이라 기존 수치와 100% 동일. [v2.6.0] 명마 미장착 시에도 기존 수치와 100% 동일."""
    a = max(0, calc_power(attacker))
    d = max(0, calc_power(defender))
    total = a + d
    ratio = (a / total) if total > 0 else 0.5
    base = max(CONTEST_BASE_MIN, min(CONTEST_BASE_MAX, ratio * 100.0))
    fort = max(0, _safe_int(ter_lv, 1) - 1) * CONTEST_FORTIFY_PER_LEVEL
    matchup = troop_matchup_bonus_pct(attacker, defender)
    gen_bonus = general_matchup_bonus(attacker, defender, "contest")
    # [v2.6.0] 🐎 백룡구(공격자 승률 +) · 북방 철갑마(방어자 → 상대 승률 -)
    horse_bonus = horse_bailong_win_bonus(attacker) - horse_ironhorse_defense_malus(defender)
    final = max(CONTEST_FINAL_MIN, min(CONTEST_FINAL_MAX, base - fort + matchup + gen_bonus + horse_bonus))
    return final, base, fort


def _add_week_points(player: dict, pts: int, now: int) -> int:
    """MISSION_POINTS 외 직접 점수 가산(주차가 바뀌었으면 먼저 초기화)."""
    wk = kst_week_key(now)
    if player.get("week_key") != wk:
        player["week_key"] = wk
        player["week_score"] = 0
    player["week_score"] = int(player.get("week_score", 0) or 0) + int(pts)
    return int(player["week_score"])


def _cmd_contest_list(db, player, uid, now):
    """'영지쟁탈' — 점령된 다른 주군의 영지 목록(등급·+Lv·주인·세력·보호시간·남은 횟수). 같은 세력 포함, 본인 영지만 제외."""
    today = kst_date_str(now)
    used = _safe_int(player.get("contest_count", 0), 0) if player.get("contest_date") == today else 0
    daily_limit = contest_daily_limit(player)
    left = max(0, daily_limit - used)
    owners = all_territory_owners(db)
    lines = [
        "⚔️ [영지쟁탈 — 점령된 영지 공성 (같은 세력 포함)]",
        f"• 오늘 남은 쟁탈: {left}/{daily_limit}회 · 참전비 {fmt_gold(CONTEST_ENTRY_COST)} · 최소 병력 {CONTEST_MIN_TROOPS}명",
    ]
    if daily_limit > DAILY_CONTEST_LIMIT:
        lines.append(f"• 🐎 적토마: 영지쟁탈 +{daily_limit - DAILY_CONTEST_LIMIT}회 (하루 {daily_limit}회)")
    lines += [
        f"• 승리: 해당 영지 획득(+Lv 유지) + 상금 {fmt_gold(CONTEST_WIN_GOLD)} + 3국 점수 +{CONTEST_WIN_WEEK_SCORE} · 패배: 참전비만 소모(검·영지·병력 손실 없음)",
        f"• 쟁탈로 주인이 바뀐 영지는 {CONTEST_SHIELD_SECONDS // 60}분간 재쟁탈 보호",
        "",
    ]
    rows = []
    for ter in TERRITORIES:
        own = owners.get(ter["name"])
        if not own or own["uid"] == uid:
            continue
        shield = _territory_shield_until(db, ter["name"])
        sh_txt = f" · 🛡️ {fmt_duration(shield - now)} 보호" if shield > now else ""
        rows.append(
            f"• {ter['name']}({ter['rank']}) +{own['level']}강 — {own['name']}[{own['faction']}]{sh_txt}"
        )
    if rows:
        lines.extend(rows)
        lines.append("")
        lines.append("명령 예: '영지쟁탈 " + next(t["name"] for t in TERRITORIES if t["name"] in owners and owners[t["name"]]["uid"] != uid) + "'")
    else:
        lines.append("지금은 쟁탈할 수 있는 다른 주군의 영지가 없습니다.")
    lines.append("※ 무주지는 '영지점령 <영지>'로 점령하십시오.")
    return kakao_text("\n".join(lines), [qr("영지쟁탈"), qr("영지목록"), qr("내정보"), qr("/지도")], scene="war")


def _cmd_contest(db, player, uid, now, ter_name: str):
    """'영지쟁탈 <영지>' — 점령된 타 주군 영지 1곳 공성 (같은 세력 포함, 본인 영지만 불가).
    참전비 1,000만 G(시도 시 차감) · 최소 병력 10명(소모 없음) · 하루 3회(KST 자정 리셋) · 승리 시 +Lv 유지 이전 +
    주간 점수 +20 + 1시간 보호(옥새가 그곳에 숨어 있었다면 소문 없이 재배치). 패배 시 참전비 외 손실 0."""
    ter_name = (ter_name or "").strip()
    ter_name = LEGACY_TERRITORY_ALIASES.get(ter_name, ter_name)
    if not ter_name:
        return _cmd_contest_list(db, player, uid, now)
    reply = scene_reply("war")
    if ter_name not in TERRITORY_MAP:
        return reply(
            f"❌ '{ter_name}'이라는 영지는 없습니다. '영지쟁탈'로 목록을 확인하십시오.",
            [qr("영지쟁탈"), qr("영지목록"), qr("내정보")],
        )
    rank = TERRITORY_MAP[ter_name]["rank"]
    owners = all_territory_owners(db)
    own = owners.get(ter_name)
    if own is None:
        return reply(
            f"🏳️ {ter_name}({rank})은(는) 무주지입니다. '영지점령 {ter_name}'으로 점령하십시오.",
            [qr(f"영지점령 {ter_name}"), qr("영지쟁탈"), qr("영지목록")],
        )
    if own["uid"] == uid:
        return reply(
            f"🏰 {ter_name}은(는) 이미 주군의 영지입니다. ('영지강화 {ter_name}')",
            [qr("영지목록"), qr("내정보")],
        )
    today = kst_date_str(now)
    if player.get("contest_date") != today:
        player["contest_date"] = today
        player["contest_count"] = 0
    used = _safe_int(player.get("contest_count", 0), 0)
    daily_limit = contest_daily_limit(player)
    if used >= daily_limit:
        extra_txt = f" (🐎 적토마 +{daily_limit - DAILY_CONTEST_LIMIT}회 포함)" if daily_limit > DAILY_CONTEST_LIMIT else ""
        return reply(
            f"⏳ 주군, 오늘의 영지쟁탈 {daily_limit}회를 모두 마치셨습니다.{extra_txt} 자정(KST)에 다시 출정할 수 있습니다.",
            [qr("영지쟁탈"), qr("내정보"), qr("/지도")],
        )
    shield = _territory_shield_until(db, ter_name)
    if shield > now:
        return reply(
            f"🛡️ {ter_name}은(는) 방금 주인이 바뀌어 {fmt_duration(shield - now)} 동안 쟁탈할 수 없습니다.",
            [qr("영지쟁탈"), qr("영지목록"), qr("내정보")],
        )
    my_troops = _safe_int(player.get("troops", 0), 0)
    if my_troops < CONTEST_MIN_TROOPS:
        return reply(
            f"🛡️ [영지쟁탈 {ter_name}] — 병력이 부족합니다.\n"
            f"• 최소 병력: {CONTEST_MIN_TROOPS}명 (현재 {my_troops:,}명 · 병력은 소모되지 않습니다)\n"
            f"• '모병'은 {TROOP_BATCH}명당 {fmt_gold(TROOP_BATCH_COST)}입니다.",
            [qr("모병"), qr("영지쟁탈"), qr("내정보")],
        )
    my_gold = _safe_int(player.get("gold", 0), 0)
    if my_gold < CONTEST_ENTRY_COST:
        return reply(
            f"💸 [영지쟁탈 {ter_name}] — 참전비가 부족합니다.\n"
            f"• 필요 참전비: {fmt_gold_full(CONTEST_ENTRY_COST)}\n• 보유 자금: {fmt_gold_full(my_gold)}",
            [qr("출석"), qr("둔전"), qr("영지쟁탈"), qr("내정보")],
        )
    old_owner = db.get(own["uid"])
    if not isinstance(old_owner, dict):
        return reply(f"❌ {ter_name}의 주인 정보를 찾지 못했습니다.", [qr("영지쟁탈")])
    lv = int(own["level"])
    chance, _base, fort = territory_contest_chance(player, old_owner, lv)
    gen_line = general_battle_line(player)
    gen_line = (gen_line + "\n") if gen_line else ""
    horse_chance_txt = ""
    _bailong_bonus = horse_bailong_win_bonus(player)
    _ironhorse_malus = horse_ironhorse_defense_malus(old_owner)
    if _bailong_bonus:
        horse_chance_txt += f" · 🐎 백룡구 +{_bailong_bonus:g}%p"
    if _ironhorse_malus:
        horse_chance_txt += f" · 🐎 북방 철갑마 -{_ironhorse_malus:g}%p"
    player["gold"] = my_gold - CONTEST_ENTRY_COST
    player["contest_count"] = used + 1
    used_after = used + 1
    left_after = max(0, daily_limit - used_after)
    won = _rng() * 100.0 < chance
    if won:
        old_ters = old_owner.get("territories") or {}
        lv_now = int(old_ters.pop(ter_name, lv))
        player.setdefault("territories", {})[ter_name] = lv_now
        _add_week_points(player, CONTEST_WIN_WEEK_SCORE, now)
        # [v2.9.1] 승리 상금 +2,000만 G (참전비 차감 후 순익 +1,000만 G · 수비자 골드 차감 없음)
        player["gold"] = _safe_int(player.get("gold", 0), 0) + CONTEST_WIN_GOLD
        shields = db.get(TERRITORY_SHIELDS_KEY)
        if not isinstance(shields, dict):
            shields = {}
            db[TERRITORY_SHIELDS_KEY] = shields
        shields[ter_name] = now + CONTEST_SHIELD_SECONDS
        # ★ 비밀: 이 영지에 옥새가 숨어 있었다면 소문 없이 옛 주인의 다른 영지(또는 품 안)로 재배치
        seal = _seal_get(db)
        if seal is not None:
            _seal_relocate_if_needed(db, seal)
        intro = (
            f"🏆 영지쟁탈 승리! {own['name']}[{own['faction']}]의 {ter_name}({rank}) +{lv_now}강을 차지했습니다.\n"
            f"· 승률 {chance:.1f}% (전투력 {calc_power(player):,} vs {calc_power(old_owner):,} · 수비 +{lv_now}강 보정 -{fort:g}%p{horse_chance_txt})\n"
            f"{gen_line}"
            f"· 참전비 {fmt_gold(CONTEST_ENTRY_COST)} 차감 · 3국 미션 점수 +{CONTEST_WIN_WEEK_SCORE}점\n"
            f"· 💰 승리 상금 +{fmt_gold(CONTEST_WIN_GOLD)} (순익 +{fmt_gold(CONTEST_WIN_GOLD - CONTEST_ENTRY_COST)})\n"
            f"· 🛡️ {ter_name}은(는) {CONTEST_SHIELD_SECONDS // 60}분간 재쟁탈 보호됩니다.\n"
            f"· 오늘 남은 쟁탈: {left_after}/{daily_limit}회 · 보유 자금: {fmt_gold(player['gold'])}"
        )
        desc = (
            f"보유 영지 {len(player['territories'])}곳 · {ter_name} +{lv_now}강 그대로 획득\n"
            f"{CONTEST_SHIELD_SECONDS // 60}분간 재쟁탈 보호 · 남은 자금 {fmt_gold(player['gold'])}"
        )
        return kakao_card(
            title=f"🏆 영지쟁탈 승리! {ter_name} 획득",
            description=desc,
            image_url=get_territory_image_url(ter_name, lv_now),
            intro_text=intro,
            buttons=[btn("영지쟁탈", "영지쟁탈"), btn("내정보", "내정보")],
            quick_replies=default_quick_replies(),
        )
    # [v2.6.0] 🐎 절영 — 패배 시 참전비 50% 환급 (+5%p×돌파, 상한 75%)
    refund_pct = horse_jueying_refund_pct(player)
    refund = (CONTEST_ENTRY_COST * refund_pct // 100) if refund_pct else 0
    refund_line = ""
    if refund > 0:
        player["gold"] = _safe_int(player.get("gold", 0), 0) + refund
        refund_line = f"· 🐎 절영의 가호! 참전비 {refund_pct}% 환급 +{fmt_gold(refund)} (보유 자금 {fmt_gold(player['gold'])})\n"
    intro = (
        f"🛡️ 영지쟁탈 패배 — {own['name']}[{own['faction']}]의 {ter_name}({rank}) +{lv}강 수비를 뚫지 못했습니다.\n"
        f"· 승률 {chance:.1f}% (전투력 {calc_power(player):,} vs {calc_power(old_owner):,} · 수비 +{lv}강 보정 -{fort:g}%p{horse_chance_txt})\n"
        f"{gen_line}"
        f"· 손실: 참전비 {fmt_gold(CONTEST_ENTRY_COST)}뿐 — 검·영지·병력은 그대로입니다.\n"
        f"{refund_line}"
        f"· 오늘 남은 쟁탈: {left_after}/{daily_limit}회 · 보유 자금: {fmt_gold(player['gold'])}"
    )
    desc = (
        (f"🐎 절영 환급 +{fmt_gold(refund)} · " if refund else "")
        + f"검·영지·병력 손실 없음 · 보유 영지 {len(player['territories'])}곳 그대로 · 남은 자금 {fmt_gold(player['gold'])}"
    )
    return kakao_card(
        title="🛡️ 영지쟁탈 패배… 참전비만 소모",
        description=desc,
        image_url=get_territory_image_url(ter_name, lv),
        intro_text=intro,
        buttons=[btn("영지쟁탈", "영지쟁탈"), btn("모병", "모병")],
        quick_replies=default_quick_replies(),
    )


# ──────────────────────────────────────────────────────────────────────────────
# v1.5.0 웹 거래소(/거래소) — 군령 인증 · 5종 양방향 1:1 거래 · 에스크로 · 24시간 만료
# ──────────────────────────────────────────────────────────────────────────────
def _trade_url_text() -> str:
    """카카오톡 안내용 /거래소 URL — 요청 호스트에서 동적으로 만든다(/지도 와 동일)."""
    base = get_base_url()
    if base.startswith("https://"):
        return f"{base}{TRADE_PATH}"
    return TRADE_PATH


def _trade_condition_label(cond_id) -> str:
    cid = str(cond_id or "")
    cond = TRADE_CONDITIONS.get(cid)
    if cond:
        return cond["label"]
    legacy = TRADE_LEGACY_CONDITIONS.get(cid)
    if legacy:
        return f"구버전 조건(거래 종료) · {legacy['label']}"
    return "알 수 없는 조건"


def _gunryeong_salt() -> str:
    return secrets.token_hex(16)


def gunryeong_hash_password(password: str, salt_hex: str) -> str:
    """PBKDF2-HMAC-SHA256 (120,000회) — 평문은 절대 저장하지 않는다."""
    return hashlib.pbkdf2_hmac(
        "sha256", str(password).encode("utf-8"), bytes.fromhex(str(salt_hex)), GUNRYEONG_PBKDF2_ITER
    ).hex()


def validate_gunryeong_password(password: str):
    """(ok, 정규화된 비밀번호 또는 오류 코드) — 공백 불가 · 4~20자."""
    pw = password if isinstance(password, str) else ""
    if any(ch.isspace() for ch in pw):
        return False, "whitespace"
    if len(pw) < GUNRYEONG_MIN_LEN:
        return False, "short"
    if len(pw) > GUNRYEONG_MAX_LEN:
        return False, "long"
    return True, pw


def verify_gunryeong(player: dict, password: str) -> bool:
    salt = player.get("gunryeong_salt") or ""
    stored = player.get("gunryeong_hash") or ""
    if not isinstance(salt, str) or not isinstance(stored, str) or not salt or not stored:
        return False
    try:
        calc = gunryeong_hash_password(password or "", salt)
    except Exception:
        return False
    return hmac.compare_digest(calc, stored)


def _gunryeong_hash_prefix(player: dict) -> str:
    h = player.get("gunryeong_hash") or ""
    return h[:16] if isinstance(h, str) else ""


def _get_player_by_uid(db: dict, uid):
    if not isinstance(uid, str) or not uid:
        return None
    value = db.get(uid)
    if not _is_player_entry(uid, value):
        return None
    return value


def _trade_offers_list(db: dict) -> list:
    offers = db.get(TRADE_OFFERS_KEY)
    return offers if isinstance(offers, list) else []


def _trade_asset_text(asset: str, amount) -> str:
    amt = _safe_int(amount, 0)
    if asset == "gold":
        return fmt_gold(amt)
    label = TRADE_ASSET_LABELS.get(asset, asset)
    unit = TRADE_ASSET_UNITS.get(asset, "개")
    return f"{label} {amt:,}{unit}"


def _trade_icon_url(asset) -> str:
    """[v1.5.1] 자산 타입 → 거래소 아이콘 URL (화이트리스트 키만, 아니면 빈 문자열)."""
    key = TRADE_ASSET_ICON_KEYS.get(str(asset or ""))
    return f"/img/trade/{key}.jpg" if key else ""


def _trade_name_input_hint(name) -> str:
    """[v1.5.1] 웹 거래소 이름 입력 안내 — 가운뎃점(·) 없이 입장할 수 있음을 예시와 함께 알린다."""
    raw = str(name or "").strip()
    compact = _normalize_name_compact(raw)
    base = _base_name(raw)
    has_sep = any(sep in raw for sep in _NAME_SEP_CHARS)
    if has_sep and base and base != compact:
        return f"• 이름 입력: 가운뎃점(·) 없이 '{compact}' 또는 '{base}'로 입력해도 됩니다."
    return "• 이름 입력: 가운뎃점(·)이나 공백 없이 이름만 입력해도 됩니다."


def _asset_balance(player: dict, asset: str) -> int:
    if asset not in TRADE_ASSET_FIELDS:
        return 0
    return max(0, _safe_int(player.get(asset, 0), 0))


def _add_asset(player: dict, asset: str, delta: int) -> None:
    """거래 가능 자산만 가감한다 — imperial_seal·mystery_maps·first_destroy_shield 는 절대 건드리지 않는다."""
    if asset not in TRADE_ASSET_FIELDS:
        return
    player[asset] = max(0, _safe_int(player.get(asset, 0), 0) + int(delta))


def _trade_final_gold(base_gold, discount_pct) -> int:
    base = max(0, _safe_int(base_gold, 0))
    d = max(0, min(TRADE_MAX_DISCOUNT, _safe_int(discount_pct, 0)))
    return base * (100 - d) // 100


def _parse_trade_discount(raw):
    """0~10 정수만 허용. 아니면 None."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if 0 <= raw <= TRADE_MAX_DISCOUNT else None
    s = str(raw).strip()
    if not s or not s.isdigit():
        return None
    d = int(s)
    return d if 0 <= d <= TRADE_MAX_DISCOUNT else None


def _add_trade_notice(player: dict, text: str) -> None:
    """다음 카카오톡 명령 때 1회만 표시할 거래 알림 — 최근 5건만 유지."""
    if not isinstance(player, dict) or not text:
        return
    arr = player.get("trade_notices")
    if not isinstance(arr, list):
        arr = []
    arr.append(str(text))
    player["trade_notices"] = arr[-5:]


def _find_trade_offer(db: dict, offer_id):
    if not isinstance(offer_id, str) or not offer_id:
        return None
    for offer in _trade_offers_list(db):
        if isinstance(offer, dict) and offer.get("id") == offer_id:
            return offer
    return None


def _prune_trade_offers(db: dict) -> None:
    """대기 제안은 전부 유지 + 정산 완료 제안은 최근 100건만 유지."""
    offers = db.get(TRADE_OFFERS_KEY)
    if not isinstance(offers, list):
        db[TRADE_OFFERS_KEY] = []
        return
    valid = [o for o in offers if isinstance(o, dict)]
    pending = [o for o in valid if o.get("status") == "pending"]
    done = [o for o in valid if o.get("status") != "pending"]
    if len(done) > TRADE_KEPT_SETTLED:
        done.sort(key=lambda o: _safe_int(o.get("settled_at") or o.get("created_at") or 0, 0), reverse=True)
        done = done[:TRADE_KEPT_SETTLED]
    db[TRADE_OFFERS_KEY] = pending + done


def _refund_trade_escrow(db: dict, offer: dict) -> None:
    proposer = _get_player_by_uid(db, offer.get("from_uid", ""))
    if proposer is None:
        return
    escrow_type = offer.get("escrow_type")
    escrow_amount = max(0, _safe_int(offer.get("escrow_amount", 0), 0))
    if escrow_type in TRADE_ASSET_FIELDS and escrow_amount > 0:
        _add_asset(proposer, escrow_type, escrow_amount)


def expire_trade_offers(db: dict, now: int) -> bool:
    """24시간이 지난 대기 제안을 만료 처리하고 보관 자산을 제안자에게 전액 반환한다."""
    offers = db.get(TRADE_OFFERS_KEY)
    if not isinstance(offers, list):
        return False
    changed = False
    for offer in offers:
        if not isinstance(offer, dict) or offer.get("status") != "pending":
            continue
        if _safe_int(offer.get("expires_at", 0), 0) <= now:
            _expire_single_offer(db, offer, now)
            changed = True
    if changed:
        _prune_trade_offers(db)
    return changed


def _expire_single_offer(db: dict, offer: dict, now: int) -> None:
    """대기 제안 1건 만료 — 에스크로 전액 반환 + 제안자에게 1회 알림."""
    _refund_trade_escrow(db, offer)
    offer["status"] = "expired"
    offer["settled_at"] = now
    proposer = _get_player_by_uid(db, offer.get("from_uid", ""))
    if proposer is not None:
        _add_trade_notice(
            proposer,
            f"⌛ 거래 만료: {offer.get('to_name', '상대')}님에게 보낸 '{_trade_condition_label(offer.get('cond_id'))}' 제안이 24시간 후 만료되어 보관 자산이 반환되었습니다.",
        )


def _pending_trade_count(db: dict, uid: str, role: str = "from") -> int:
    """만료 전 대기 제안 수 — role: 'from'(보낸) 또는 'to'(받은)."""
    field = "from_uid" if role == "from" else "to_uid"
    count = 0
    for o in _trade_offers_list(db):
        if not isinstance(o, dict) or o.get("status") != "pending":
            continue
        if o.get(field) == uid:
            count += 1
    return count


def create_trade_offer(db: dict, proposer_uid: str, cond_id, direction, to_name, discount_raw, now: int):
    """제안 생성 — 에스크로 즉시 차감. 반환: (ok, code, offer).
    [v2.5.1] 현철·용린석(구버전 조건 1·2·5) 신규 제안은 거절(deprecated_cond)."""
    if direction not in ("sell", "buy"):
        return False, "bad_direction", None
    raw_cid = str(cond_id or "").strip()
    if raw_cid in TRADE_DEPRECATED_CONDITION_IDS:
        return False, "deprecated_cond", None
    cond = TRADE_CONDITIONS.get(raw_cid)
    if cond is None:
        return False, "bad_cond", None
    if cond["item_type"] in TRADE_DEPRECATED_ASSETS or cond["pay_type"] in TRADE_DEPRECATED_ASSETS:
        return False, "deprecated_cond", None
    proposer = _get_player_by_uid(db, proposer_uid)
    if proposer is None:
        return False, "login_required", None
    target_name = (to_name or "").strip() if isinstance(to_name, str) else ""
    if not target_name:
        return False, "target_not_found", None
    if target_name == str(proposer.get("name") or "").strip():
        return False, "self_trade", None
    found = find_player_by_name(db, target_name, exclude_uid=proposer_uid)
    if found is None:
        return False, "target_not_found", None
    to_uid, recipient = found
    if to_uid == proposer_uid:
        return False, "self_trade", None
    pending_out = sum(
        1 for o in _trade_offers_list(db)
        if isinstance(o, dict)
        and o.get("status") == "pending"
        and o.get("from_uid") == proposer_uid
        and _safe_int(o.get("expires_at", 0), 0) > now
    )
    if pending_out >= TRADE_MAX_PENDING_OUT:
        return False, "max_pending", None
    is_gold = bool(cond["is_gold"])
    base_gold = int(cond["pay_amount"]) if is_gold else 0
    discount_pct = 0
    if direction == "sell":
        give_type, give_amount = cond["item_type"], int(cond["item_amount"])
        want_type, want_amount = cond["pay_type"], int(cond["pay_amount"])
        escrow_type, escrow_amount = give_type, give_amount
        seller_role = "from"
        if is_gold:
            d = _parse_trade_discount(discount_raw if discount_raw not in (None, "") else "0")
            if d is None:
                return False, "bad_discount", None
            discount_pct = d
    else:  # buy — 제안자는 골드(또는 군량)를 보관하고 물품을 받는다. 할인은 수락 시 판매자(받는 쪽)가 선택.
        give_type, give_amount = cond["pay_type"], int(cond["pay_amount"])
        want_type, want_amount = cond["item_type"], int(cond["item_amount"])
        escrow_type, escrow_amount = give_type, give_amount
        seller_role = "to"
    if _asset_balance(proposer, escrow_type) < escrow_amount:
        return False, "insufficient_funds", None
    _add_asset(proposer, escrow_type, -escrow_amount)
    offer = {
        "id": secrets.token_hex(8),
        "from_uid": proposer_uid,
        "from_name": str(proposer.get("name") or "무명장주"),
        "to_uid": to_uid,
        "to_name": str(recipient.get("name") or "무명장주"),
        "cond_id": cond["id"],
        "direction": direction,
        "give_type": give_type,
        "give_amount": give_amount,
        "want_type": want_type,
        "want_amount": want_amount,
        "escrow_type": escrow_type,
        "escrow_amount": escrow_amount,
        "discount_pct": discount_pct,
        "is_gold_trade": is_gold,
        "base_gold": base_gold,
        "seller_role": seller_role,
        "status": "pending",
        "created_at": now,
        "expires_at": now + TRADE_EXPIRE_SECONDS,
        "settled_at": 0,
    }
    if not isinstance(db.get(TRADE_OFFERS_KEY), list):
        db[TRADE_OFFERS_KEY] = []
    db[TRADE_OFFERS_KEY].append(offer)
    _prune_trade_offers(db)
    _add_trade_notice(
        recipient,
        f"🏪 거래 제안 도착: {offer['from_name']}님이 '{_trade_condition_label(offer['cond_id'])}' 제안을 보냈습니다. 24시간 내 /거래소 에서 확인하십시오.",
    )
    return True, "offer_created", offer


def accept_trade_offer(db: dict, actor_uid: str, offer_id, discount_raw, now: int):
    """받는 쪽이 수락 — 자산 이전(에스크로 정산) · 판매자가 받는 쪽이면 할인 선택 · 부족 시 대기 유지."""
    offer = _find_trade_offer(db, offer_id)
    if offer is None or offer.get("to_uid") != actor_uid:
        return False, "offer_not_found", None
    if offer.get("status") == "pending" and _safe_int(offer.get("expires_at", 0), 0) <= now:
        _expire_single_offer(db, offer, now)
        _prune_trade_offers(db)
        return False, "not_pending", None
    if offer.get("status") != "pending":
        return False, "not_pending", None
    proposer = _get_player_by_uid(db, offer.get("from_uid", ""))
    recipient = _get_player_by_uid(db, actor_uid)
    if proposer is None or recipient is None:
        return False, "offer_not_found", None
    is_gold = bool(offer.get("is_gold_trade"))
    base_gold = max(0, _safe_int(offer.get("base_gold", 0), 0))
    discount_pct = 0
    if is_gold:
        if offer.get("seller_role") == "to":
            d = _parse_trade_discount(discount_raw if discount_raw not in (None, "") else "0")
            if d is None:
                return False, "bad_discount", None
            discount_pct = d
        else:
            discount_pct = max(0, min(TRADE_MAX_DISCOUNT, _safe_int(offer.get("discount_pct", 0), 0)))
    final_gold = _trade_final_gold(base_gold, discount_pct) if is_gold else 0
    want_type = offer.get("want_type")
    pay_type = want_type
    pay_amount = max(0, _safe_int(offer.get("want_amount", 0), 0))
    if is_gold and want_type == "gold":
        pay_amount = final_gold
    escrow_type = offer.get("escrow_type")
    escrow_amount = max(0, _safe_int(offer.get("escrow_amount", 0), 0))
    if escrow_type not in TRADE_ASSET_FIELDS or pay_type not in TRADE_ASSET_FIELDS:
        return False, "offer_not_found", None
    # 받는 쪽 자산 부족 → 대기 유지, 어떤 상태도 바꾸지 않는다
    if _asset_balance(recipient, pay_type) < pay_amount:
        return False, "recipient_insufficient", None
    escrow_return = escrow_amount
    if is_gold and escrow_type == "gold":
        escrow_return = final_gold
    refund = max(0, escrow_amount - escrow_return)
    # 이전: 받는 쪽이 want 를 지불 → 제안자에게 지급, 에스크로를 받는 쪽에게 지급
    _add_asset(recipient, pay_type, -pay_amount)
    _add_asset(proposer, pay_type, pay_amount)
    _add_asset(recipient, escrow_type, escrow_return)
    if refund > 0:
        _add_asset(proposer, "gold", refund)
    offer["discount_pct"] = discount_pct
    offer["status"] = "accepted"
    offer["settled_at"] = now
    _prune_trade_offers(db)
    detail = ""
    if is_gold:
        if offer.get("seller_role") == "from":
            detail = f" 판매 대금 {fmt_gold(final_gold)} 입금."
        else:
            detail = f" {discount_pct}% 할인 적용" + (f" · 차액 {fmt_gold(refund)} 반환" if refund > 0 else "") + "."
    _add_trade_notice(
        proposer,
        f"✅ 거래 성립: {offer.get('to_name', '상대')}님이 '{_trade_condition_label(offer.get('cond_id'))}' 제안을 수락했습니다.{detail}",
    )
    return True, "offer_accepted", offer


def reject_trade_offer(db: dict, actor_uid: str, offer_id, now: int):
    offer = _find_trade_offer(db, offer_id)
    if offer is None or offer.get("to_uid") != actor_uid:
        return False, "offer_not_found"
    if offer.get("status") == "pending" and _safe_int(offer.get("expires_at", 0), 0) <= now:
        _expire_single_offer(db, offer, now)
        _prune_trade_offers(db)
        return False, "not_pending"
    if offer.get("status") != "pending":
        return False, "not_pending"
    _refund_trade_escrow(db, offer)
    offer["status"] = "rejected"
    offer["settled_at"] = now
    _prune_trade_offers(db)
    proposer = _get_player_by_uid(db, offer.get("from_uid", ""))
    if proposer is not None:
        _add_trade_notice(
            proposer,
            f"❌ 거래 거절: {offer.get('to_name', '상대')}님이 '{_trade_condition_label(offer.get('cond_id'))}' 제안을 거절했습니다. 보관 자산이 반환되었습니다.",
        )
    return True, "offer_rejected"


def cancel_trade_offer(db: dict, actor_uid: str, offer_id, now: int):
    offer = _find_trade_offer(db, offer_id)
    if offer is None or offer.get("from_uid") != actor_uid:
        return False, "offer_not_found"
    if offer.get("status") == "pending" and _safe_int(offer.get("expires_at", 0), 0) <= now:
        _expire_single_offer(db, offer, now)
        _prune_trade_offers(db)
        return False, "not_pending"
    if offer.get("status") != "pending":
        return False, "not_pending"
    _refund_trade_escrow(db, offer)
    offer["status"] = "canceled"
    offer["settled_at"] = now
    _prune_trade_offers(db)
    return True, "offer_canceled"


def _trade_offer_view(offer: dict, viewer_uid: str, now: int) -> dict:
    """화면 표시용 — 보는 사람(제안자/받는 쪽) 기준으로 '내가 줌 / 내가 받음'을 계산."""
    viewer_is_from = offer.get("from_uid") == viewer_uid
    is_gold = bool(offer.get("is_gold_trade"))
    base_gold = max(0, _safe_int(offer.get("base_gold", 0), 0))
    disc = max(0, min(TRADE_MAX_DISCOUNT, _safe_int(offer.get("discount_pct", 0), 0))) if is_gold else 0
    final_gold = _trade_final_gold(base_gold, disc) if is_gold else 0
    give_type = offer.get("give_type")
    give_amount = max(0, _safe_int(offer.get("give_amount", 0), 0))
    want_type = offer.get("want_type")
    want_amount = max(0, _safe_int(offer.get("want_amount", 0), 0))
    escrow_type = offer.get("escrow_type")
    escrow_amount = max(0, _safe_int(offer.get("escrow_amount", 0), 0))
    status = offer.get("status") or ""
    is_pending = status == "pending"
    seller_role = offer.get("seller_role")
    can_discount = bool(is_pending and is_gold and seller_role == "to" and not viewer_is_from)
    if is_gold:
        if seller_role == "from":
            # 제안자가 판매자(물품 → 골드): 할인율은 생성 시 고정
            proposer_give = _trade_asset_text(give_type, give_amount)
            proposer_get = fmt_gold(final_gold) + (f" ({disc}% 할인 · 정가 {fmt_gold(base_gold)})" if disc else "")
            recip_give = fmt_gold(final_gold) + (f" ({disc}% 할인)" if disc else "")
            recip_get = _trade_asset_text(give_type, give_amount)
        else:
            # 제안자가 구매자(골드 → 물품): 받는 쪽(판매자)이 수락 시 0~10% 할인 선택
            if can_discount:
                proposer_give = f"{fmt_gold(base_gold)} 보관 중 (판매자 할인 0~10% 선택 시 차액 반환)"
                recip_get = f"{fmt_gold(base_gold)} (할인 0~10% 선택 시 차액은 제안자에게 반환)"
            else:
                proposer_give = fmt_gold(final_gold) + (f" ({disc}% 할인 · 정가 {fmt_gold(base_gold)})" if disc else "")
                recip_get = fmt_gold(final_gold) + (f" ({disc}% 할인)" if disc else "")
            proposer_get = _trade_asset_text(want_type, want_amount)
            recip_give = _trade_asset_text(want_type, want_amount)
    else:
        proposer_give = _trade_asset_text(give_type, give_amount)
        proposer_get = _trade_asset_text(want_type, want_amount)
        recip_give = proposer_get
        recip_get = proposer_give
    if viewer_is_from:
        my_give, my_get = proposer_give, proposer_get
        other_name = offer.get("to_name") or ""
        role_text = "보낸 제안"
    else:
        my_give, my_get = recip_give, recip_get
        other_name = offer.get("from_name") or ""
        role_text = "받은 제안"
    expires_at = _safe_int(offer.get("expires_at", 0), 0)
    if is_pending:
        remain = max(0, expires_at - now)
        time_text = f"남은 시간 {fmt_duration(remain)}" if remain > 0 else "만료 처리 대기"
    else:
        settled = _safe_int(offer.get("settled_at", 0), 0)
        time_text = kst_now(settled).strftime("%m-%d %H:%M") if settled else ""
    my_give_type = give_type if viewer_is_from else want_type
    my_get_type = want_type if viewer_is_from else give_type
    return {
        "id": offer.get("id") or "",
        "other_name": other_name,
        "cond_label": _trade_condition_label(offer.get("cond_id")),
        "status": status,
        "status_label": TRADE_STATUS_LABELS.get(status, status),
        "my_give": my_give,
        "my_get": my_get,
        "my_give_icon": _trade_icon_url(my_give_type),
        "my_get_icon": _trade_icon_url(my_get_type),
        "discount_pct": disc,
        "can_discount": can_discount,
        "is_pending": is_pending,
        "time_text": time_text,
        "role_text": role_text,
        "viewer_is_from": viewer_is_from,
    }


def _cmd_gunryeong(db, player, uid, now, arg: str, has_arg: bool):
    """'군령' 상태 / '군령 <비밀번호>' 설정·변경 — 평문 비밀번호는 응답·DB 어디에도 남기지 않는다."""
    name = player.get("name", "무명장주")
    trade_url = _trade_url_text()
    qrs = [qr("군령"), qr("거래소"), qr("내정보")]
    if not has_arg:
        is_set = bool(player.get("gunryeong_hash"))
        lines = [
            "⚔️ [군령 — 웹 거래소 입장 비밀번호]",
            f"• 주군 이름: {name}",
            _trade_name_input_hint(name),
            f"• 군령 상태: {'등록됨' if is_set else '아직 등록되지 않았습니다'}",
            "• 설정/변경: '군령 <비밀번호>' (4~20자 · 공백 없이)",
            f"• 웹 거래소: {trade_url}",
            "• 거래소 페이지에서 주군 이름과 군령 비밀번호를 입력해 입장하십시오.",
        ]
        if not is_set:
            lines.append("※ 군령은 해시로만 저장하며 원문은 보관하지 않습니다.")
        return kakao_text("\n".join(lines), qrs, scene="trade")
    ok, result = validate_gunryeong_password(arg)
    if not ok:
        if result == "whitespace":
            msg = "⚠️ 군령 비밀번호에는 공백을 넣을 수 없습니다. (4~20자 · 공백 없이)"
        else:
            msg = f"⚠️ 군령 비밀번호는 {GUNRYEONG_MIN_LEN}~{GUNRYEONG_MAX_LEN}자여야 합니다. (공백 없이)"
        return kakao_text(
            msg + f"\n• 주군 이름: {name}\n• 웹 거래소: {trade_url}", qrs, scene="trade"
        )
    salt = _gunryeong_salt()
    player["gunryeong_salt"] = salt
    player["gunryeong_hash"] = gunryeong_hash_password(result, salt)
    lines = [
        "⚔️ [군령 설정 완료 — 웹 거래소 입장 비밀번호]",
        f"• 주군 이름: {name}",
        _trade_name_input_hint(name),
        "• 군령: 등록됨 (해시로만 저장 · 원문은 보관·출력하지 않음)",
        f"• 웹 거래소: {trade_url}",
        "• 입장 방법: 거래소 페이지에서 주군 이름 + 방금 정한 군령 비밀번호를 입력하십시오.",
        "• 변경: '군령 <새 비밀번호>' — 바꾸면 기존 웹 접속은 자동으로 해제됩니다.",
    ]
    return kakao_text("\n".join(lines), qrs, scene="trade")


def _cmd_trade(db, player, uid, now):
    """'거래소' — /거래소 링크 · 주군 이름 · 군령 상태 · 대기 제안 수 · 거래 규칙 요약."""
    expire_trade_offers(db, now)
    name = player.get("name", "무명장주")
    recv = _pending_trade_count(db, uid, "to")
    sent = _pending_trade_count(db, uid, "from")
    trade_url = _trade_url_text()
    is_set = bool(player.get("gunryeong_hash"))
    lines = [
        "🏪 [웹 거래소 — 삼국의 서막]",
        f"• 주군 이름: {name}",
        _trade_name_input_hint(name),
        f"• 군령: {'등록됨' if is_set else '미등록'} ('군령 <비밀번호>'로 설정·변경)",
        f"• 받은 제안 {recv}건 대기 · 보낸 제안 {sent}건 대기",
        f"• 웹 거래소: {trade_url}",
        "",
        "📜 거래 규칙 2종 (모두 양방향 — 사고팔기 모두 가능)",
        "① 군량 10석 ↔ 500만 골드",
        "② 파괴방지권 1장 ↔ 1,000만 골드",
        "• 할인: 판매자가 골드 거래에서 0~10% 지정 가능 · 수수료 없음",
        "• 보낸 제안은 최대 5건 · 24시간 후 자동 만료(보관 자산 반환) · 알림은 다음 명령 때 1회만",
    ]
    return kakao_text("\n".join(lines), [qr("군령"), qr("거래소"), qr("내정보"), qr("/지도")], scene="trade")


# ──────────────────────────────────────────────────────────────────────────────
# v1.5.0 웹 거래소 — 세션(서명 쿠키) · CSRF · 로그인 제한 · HTML 템플릿 · 라우트
# ──────────────────────────────────────────────────────────────────────────────
TRADE_FLASH_MESSAGES = {
    "offer_created": ("ok", "거래 제안을 보냈습니다. 상대가 24시간 안에 수락하면 성립됩니다."),
    "offer_accepted": ("ok", "거래 제안을 수락했습니다. 자산이 이전되었습니다."),
    "offer_rejected": ("ok", "거래 제안을 거절했습니다. 상대의 보관 자산이 반환되었습니다."),
    "offer_canceled": ("ok", "거래 제안을 취소했습니다. 보관 자산이 반환되었습니다."),
    "logged_out": ("ok", "거래소에서 나왔습니다."),
    "self_trade": ("err", "자기 자신에게는 거래를 제안할 수 없습니다."),
    "target_not_found": ("err", "상대 주군을 찾을 수 없습니다. 이름을 정확히 입력하십시오."),
    "bad_cond": ("err", "거래 조건을 선택하십시오."),
    "deprecated_cond": ("err", TRADE_DEPRECATED_MSG),
    "bad_direction": ("err", "거래 방향이 올바르지 않습니다."),
    "bad_discount": ("err", "할인율은 0~10 사이의 정수만 가능합니다."),
    "insufficient_funds": ("err", "보관할 자산이 부족합니다."),
    "max_pending": ("err", "대기 중인 보낸 제안은 최대 5건까지입니다."),
    "offer_not_found": ("err", "해당 제안을 찾을 수 없거나 처리 권한이 없습니다."),
    "not_pending": ("err", "이미 처리되었거나 만료된 제안입니다."),
    "recipient_insufficient": ("err", "자산이 부족하여 거래를 성립할 수 없습니다. 제안은 그대로 유지됩니다."),
    "login_required": ("err", "먼저 군령으로 로그인하십시오."),
    "csrf_error": ("err", "요청이 만료되었습니다. 거래소로 돌아가 다시 시도하십시오."),
    "login_failed": ("err", "이름 또는 군령이 올바르지 않습니다."),
    "gunryeong_not_set": ("err", "아직 군령이 등록되지 않은 주군입니다. 카카오톡에서 '군령 <비밀번호>'로 먼저 설정하십시오."),
    "login_rate_limited": ("err", "로그인 시도가 너무 많습니다. 잠시 후 다시 시도하십시오."),
    "session_expired": ("err", "로그인이 만료되었습니다. 군령으로 다시 로그인하십시오."),
}
TRADE_CSRF_ERROR_TEXT = "잘못된 요청입니다. 거래소로 돌아가 다시 시도하십시오."

_TRADE_LOGIN_ATTEMPTS: dict = {}  # {(ip, name): [실패 타임스탬프, ...]}
_TRADE_LOGIN_LOCK = threading.Lock()


def reset_trade_rate_limits() -> None:
    """로그인 실패 횟수 초기화 (테스트·재설정용)."""
    with _TRADE_LOGIN_LOCK:
        _TRADE_LOGIN_ATTEMPTS.clear()


def _is_https_request() -> bool:
    proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    if proto:
        return proto == "https"
    try:
        return bool(request.is_secure)
    except Exception:
        return False


def _trade_rate_ip() -> str:
    fwd = request.headers.get("X-Forwarded-For") or ""
    if fwd:
        return fwd.split(",")[0].strip() or "unknown"
    return (request.remote_addr or "unknown").strip()


def _trade_login_blocked(key: str, now: int) -> bool:
    with _TRADE_LOGIN_LOCK:
        arr = [t for t in _TRADE_LOGIN_ATTEMPTS.get(key, []) if now - t < TRADE_LOGIN_WINDOW]
        if arr:
            _TRADE_LOGIN_ATTEMPTS[key] = arr
        else:
            _TRADE_LOGIN_ATTEMPTS.pop(key, None)
        return len(arr) >= TRADE_LOGIN_MAX_FAILS


def _trade_login_record_fail(key: str, now: int) -> None:
    with _TRADE_LOGIN_LOCK:
        arr = [t for t in _TRADE_LOGIN_ATTEMPTS.get(key, []) if now - t < TRADE_LOGIN_WINDOW]
        arr.append(now)
        _TRADE_LOGIN_ATTEMPTS[key] = arr


def _trade_login_clear(key: str) -> None:
    with _TRADE_LOGIN_LOCK:
        _TRADE_LOGIN_ATTEMPTS.pop(key, None)


def _get_trade_secret(db: dict, create: bool = True) -> str:
    """db["trade_secret"] — 32바이트 랜덤 hex 세션 서명 비밀. 없으면 1회 생성해 DB에 보존."""
    secret = db.get(TRADE_SECRET_KEY)
    if isinstance(secret, str) and len(secret) >= 32:
        return secret
    if not create:
        return ""
    secret = secrets.token_hex(32)
    db[TRADE_SECRET_KEY] = secret
    return secret


def _trade_sign(secret: str, body: str) -> str:
    return hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()


def make_trade_session_token(db: dict, uid: str) -> str:
    """서명된 세션 토큰 — uid + 군령 해시 접두사(변경 시 자동 무효)를 담는다."""
    secret = _get_trade_secret(db, create=True)
    player = _get_player_by_uid(db, uid) or {}
    payload = {"u": uid, "h": _gunryeong_hash_prefix(player)}
    body = base64.urlsafe_b64encode(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"{body}.{_trade_sign(secret, body)}"


def verify_trade_session_token(db: dict, token: str):
    """유효하면 (uid, player), 아니면 None. 군령 변경 시 해시 접두사 불일치로 무효."""
    if not isinstance(token, str) or "." not in token:
        return None
    secret = _get_trade_secret(db, create=False)
    if not secret:
        return None
    body, sig = token.split(".", 1)
    if not body or not sig:
        return None
    expected = _trade_sign(secret, body)
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        pad = "=" * (-len(body) % 4)
        data = json.loads(base64.urlsafe_b64decode(body + pad).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    uid = data.get("u")
    if not isinstance(uid, str):
        return None
    player = _get_player_by_uid(db, uid)
    if player is None:
        return None
    expected_prefix = _gunryeong_hash_prefix(player)
    if not expected_prefix or not hmac.compare_digest(str(data.get("h") or ""), expected_prefix):
        return None
    return uid, player


def trade_csrf_token(secret: str, session_token: str) -> str:
    return hmac.new(secret.encode("utf-8"), ("csrf:" + session_token).encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _trade_csrf_ok(secret: str, session_token: str) -> bool:
    sent = (request.form.get("csrf") or "").strip()
    if not secret or not session_token or not sent:
        return False
    return hmac.compare_digest(sent, trade_csrf_token(secret, session_token))


TRADE_LOGIN_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>삼국의 서막 — 웹 거래소</title>
<style>
  /* ══ [v1.9.0] 비취·객잔 상단 저잣거리 테마 — 깊은 청자 옥빛 전표와 금화 · 주홍 가격표 ══ */
  :root { color-scheme: dark; --jade-bg:#0e1f1c; --jade-deep:#0a1715; --jade-card:#18312d; --jade-card2:#142925;
          --jade-line:#2e5c52; --jade-hi:#4a8578; --ivory:#f6efe2; --ivory-dim:#c8d6cb; --gold:#e8b948;
          --gold-hi:#f8d97e; --gold-deep:#a8761f; --cinnabar:#d85a4a; }
  * { box-sizing: border-box; }
  body { margin:0; padding:14px 12px 46px; color:var(--ivory); min-height:100vh;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif;
         background-color:#0e1f1c;
         background-image:
           radial-gradient(95% 42% at 50% 0%, rgba(232,185,72,.24) 0%, rgba(232,185,72,.07) 36%, rgba(14,31,28,0) 66%),
           radial-gradient(60% 34% at 6% 24%, rgba(226,128,64,.13) 0%, rgba(14,31,28,0) 62%),
           radial-gradient(60% 34% at 94% 20%, rgba(226,128,64,.13) 0%, rgba(14,31,28,0) 62%),
           linear-gradient(160deg, #162d29 0%, #0e1f1c 52%, #0a1715 100%);
         background-attachment: fixed; }
  .wrap { max-width: 880px; margin: 0 auto; }
  .topnav { display:flex; gap:7px; justify-content:flex-end; flex-wrap:wrap; margin-bottom:10px; }
  .topnav a { display:inline-block; padding:6px 12px; border-radius:99px; font-size:12.5px; font-weight:800; text-decoration:none;
              color:var(--ivory); background:#142925; border:1px solid var(--jade-line); box-shadow:0 2px 0 rgba(0,0,0,.38); }
  .topnav a.me { background:linear-gradient(180deg, var(--gold-hi), var(--gold)); color:#231a05; border-color:#a67b22; }
  .topnav a:active { transform:translateY(1px); }
  .hero { position:relative; border-radius:18px; overflow:hidden; border:1px solid #4d7d70; margin-bottom:14px;
          box-shadow:0 16px 36px rgba(0,0,0,.58), inset 0 0 0 1px rgba(232,185,72,.26); }
  .hero-img { display:block; width:100%; aspect-ratio:2/1; max-height:260px; object-fit:cover; filter:saturate(1.05) contrast(1.02); }
  .hero-scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(10,23,21,.2) 0%, rgba(10,23,21,.22) 38%, rgba(10,23,21,.88) 78%, #0e1f1c 100%); }
  .hero-top { position:absolute; top:0; left:0; right:0; display:flex; align-items:center; justify-content:space-between; gap:8px; padding:10px 12px; }
  .who { font-size:14px; color:var(--ivory); font-weight:800; padding:6px 11px; border-radius:99px;
         background:rgba(10,23,21,.66); border:1px solid rgba(232,185,72,.42); }
  .who small { color:var(--gold-hi); font-weight:700; margin-left:5px; }
  .logout-form { margin:0; }
  button.small { margin:0; padding:7px 13px; font-size:13px; font-weight:700; border-radius:99px; width:auto;
                 border:1px solid var(--jade-line); background:rgba(20,41,37,.86); color:var(--ivory-dim); cursor:pointer; box-shadow:none; }
  .hero-text { position:absolute; left:0; right:0; bottom:0; padding:14px 16px 12px; }
  .hero-kicker { font-size:11px; letter-spacing:.14em; color:var(--gold-hi); opacity:.95; margin-bottom:4px; }
  .hero-text h1 { font-family:"Batang","Nanum Myeongjo","Times New Roman",serif; font-size:24px; line-height:1.2; margin:0 0 5px;
                  color:var(--gold-hi); text-shadow:0 2px 14px rgba(0,0,0,.8), 0 0 24px rgba(232,185,72,.32); }
  .hero-text p { margin:0; font-size:12.5px; color:#e9e2d3; line-height:1.5; text-shadow:0 1px 6px rgba(0,0,0,.85); }
  .hero-text p b { color:var(--gold-hi); }
  .panel { background:rgba(24,49,45,.92); border:1px solid var(--jade-line); border-radius:16px; padding:15px; margin-bottom:12px;
           box-shadow:0 8px 22px rgba(0,0,0,.34), inset 0 1px 0 rgba(143,206,190,.08); }
  .panel-title { font-size:14px; font-weight:800; color:var(--gold-hi); margin:0 0 4px; letter-spacing:.01em; }
  .panel h2 { font-family:"Batang","Nanum Myeongjo",serif; font-size:17px; margin:0 0 6px; color:var(--gold-hi); }
  h2.sec { font-family:"Batang","Nanum Myeongjo",serif; font-size:17px; margin:20px 2px 9px; color:var(--gold-hi); display:flex; align-items:baseline; gap:6px; }
  h2.sec small { font-family:"Apple SD Gothic Neo","Noto Sans KR",sans-serif; font-size:12px; color:var(--ivory-dim); font-weight:600; }
  label { display:block; font-size:13px; color:var(--ivory-dim); margin:12px 0 6px; font-weight:700; }
  .lab-note { font-size:11px; color:#8fa79b; font-weight:500; margin-left:5px; }
  input[type=text], input[type=password], select { width:100%; padding:12px 13px; font-size:16px; border-radius:11px;
         background:#0b1a17; color:var(--ivory); border:1px solid #35655a; outline:none; }
  input:focus, select:focus { border-color:var(--gold); box-shadow:0 0 0 3px rgba(232,185,72,.18); }
  .hint { margin:7px 2px 0; font-size:12px; color:#a9bfb4; line-height:1.55; }
  .hint b { color:var(--gold-hi); }
  button { width:100%; margin-top:16px; padding:14px; font-size:16px; font-weight:900; border-radius:12px; border:0;
           background:linear-gradient(180deg, var(--gold-hi), var(--gold) 55%, var(--gold-deep)); color:#231a05; cursor:pointer;
           box-shadow:0 6px 18px rgba(168,118,31,.34), inset 0 1px 0 rgba(255,245,210,.6); }
  .flash { padding:11px 13px; border-radius:11px; margin-bottom:12px; font-size:14px; line-height:1.5; }
  .flash.err { background:#3a1613; border:1px solid #a13a2c; color:#ffd9cf; }
  .flash.ok { background:#123024; border:1px solid #2f7a55; color:#c8f2d8; }
  .item-strip { display:grid; grid-template-columns:repeat(5, 1fr); gap:7px; margin-top:8px; }
  .item-chip { display:flex; flex-direction:column; align-items:center; gap:4px; padding:7px 3px 6px; border-radius:11px;
               background:#0f221e; border:1px solid var(--jade-line); }
  .item-chip img { width:44px; height:44px; border-radius:9px; display:block; border:1px solid #4a7d70; object-fit:cover; }
  .item-chip span { font-size:10.5px; color:var(--ivory-dim); white-space:nowrap; }
  ul.rules { margin:4px 0 0; padding-left:18px; font-size:13px; color:var(--ivory-dim); line-height:1.75; }
  .balances { display:grid; grid-template-columns: repeat(2, 1fr); gap:8px; margin-bottom:14px; }
  @media (min-width: 700px) { .balances { grid-template-columns: repeat(5, 1fr); } }
  .bal { display:flex; align-items:center; gap:9px; background:rgba(24,49,45,.94); border:1px solid var(--jade-line);
         border-radius:14px; padding:9px 10px; min-width:0; box-shadow:inset 0 1px 0 rgba(143,206,190,.08); }
  .bal-ico { width:40px; height:40px; border-radius:10px; object-fit:cover; border:1px solid #4a7d70; flex:0 0 auto; }
  .bal-body { min-width:0; }
  .bal .bl { font-size:11.5px; color:#a9bfb4; line-height:1.2; }
  .bal .bv { font-size:14px; font-weight:900; color:var(--gold-hi); margin-top:2px; word-break:keep-all; line-height:1.25; }
  .cond-native { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); border:0; }
  .cond-grid { display:grid; grid-template-columns: repeat(2, 1fr); gap:7px; margin-top:2px; }
  @media (min-width: 560px) { .cond-grid { grid-template-columns: repeat(5, 1fr); } }
  .cond-card { position:relative; display:flex; flex-direction:column; align-items:center; gap:5px; padding:12px 5px 8px;
               border-radius:12px; border:1px solid #35655a; background:#0f221e; color:var(--ivory-dim); cursor:pointer;
               font-family:inherit; text-align:center; width:auto; margin:0; font-weight:600; box-shadow:none;
               transition:border-color .15s, background .15s, box-shadow .15s; }
  .cond-card.active { border-color:var(--gold); background:linear-gradient(180deg, rgba(232,185,72,.2), rgba(15,34,30,.94));
                      box-shadow:0 0 0 2px rgba(232,185,72,.24), 0 6px 16px rgba(0,0,0,.34); }
  .cond-icons { display:flex; align-items:center; gap:4px; }
  .cond-icons img { width:32px; height:32px; border-radius:8px; border:1px solid #4a7d70; object-fit:cover; display:block; }
  .cond-arrow { font-size:14px; color:var(--gold); font-weight:900; }
  .cond-id { position:absolute; top:5px; left:6px; font-size:10px; font-weight:900; color:var(--gold-hi); opacity:.95; }
  .cond-label { font-size:11px; line-height:1.35; color:var(--ivory); word-break:keep-all; }
  .dirs { display:grid; grid-template-columns: 1fr; gap:6px; }
  @media (min-width: 560px) { .dirs { grid-template-columns: 1fr 1fr; } }
  .radio { display:flex; align-items:center; gap:7px; margin:0; padding:10px 11px; border:1px solid #35655a;
           border-radius:11px; background:#0f221e; font-size:12.5px; color:var(--ivory); cursor:pointer; font-weight:600; }
  .radio input { width:auto; accent-color:var(--gold); }
  .preview { margin-top:10px; padding:10px 12px; border-radius:11px; background:#0f221e; border:1px dashed #4a7d70;
             font-size:13px; line-height:1.6; color:var(--ivory-dim); }
  .preview b { color:var(--gold-hi); }
  .pv-icons { display:inline-flex; align-items:center; gap:4px; vertical-align:middle; margin-right:3px; }
  .pv-icons img { width:24px; height:24px; border-radius:6px; border:1px solid #4a7d70; vertical-align:middle; }
  button.big { width:100%; margin-top:12px; padding:14px; font-size:16px; font-weight:900; border-radius:12px; border:0;
               background:linear-gradient(180deg, var(--gold-hi), var(--gold) 55%, var(--gold-deep)); color:#231a05; cursor:pointer;
               box-shadow:0 6px 18px rgba(168,118,31,.34), inset 0 1px 0 rgba(255,245,210,.6); }
  button.ok-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:900; border-radius:10px; border:0;
                  background:linear-gradient(180deg,#2f9b74,#1f7a58); color:#f2fff8; cursor:pointer; flex:1; box-shadow:none; width:auto; }
  button.no-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:900; border-radius:10px; border:1px solid #b0473a;
                  background:#2c1512; color:#ffd3c8; cursor:pointer; width:auto; box-shadow:none; }
  button.cancel-btn { margin:0; padding:10px 15px; font-size:13px; font-weight:800; border-radius:10px; border:1px solid var(--jade-line);
                      background:#142925; color:var(--ivory-dim); cursor:pointer; width:auto; box-shadow:none; }
  .offer { background:rgba(24,49,45,.94); border:1px solid var(--jade-line); border-radius:16px; padding:13px 14px; margin-bottom:10px;
           box-shadow:0 6px 18px rgba(0,0,0,.26), inset 0 1px 0 rgba(143,206,190,.08); }
  .offer .otitle { font-size:14px; font-weight:900; color:var(--ivory); display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
  .offer .otitle .cond { display:inline-block; padding:2px 9px; border-radius:99px; background:#0f221e;
                         border:1px solid var(--gold); color:var(--gold-hi); font-size:11.5px; font-weight:800; }
  .swap { display:flex; align-items:stretch; gap:7px; margin-top:10px; }
  .swap-side { flex:1; min-width:0; display:flex; align-items:center; gap:8px; padding:9px 10px; border-radius:12px; background:#0f221e; border:1px solid #2e5c52; }
  .swap-side .ico { width:42px; height:42px; border-radius:10px; border:1px solid #4a7d70; object-fit:cover; flex:0 0 auto; }
  .swap-meta { min-width:0; }
  .swap-meta .k { display:block; font-size:11px; color:#a9bfb4; }
  .swap-meta b { display:block; font-size:13.5px; color:var(--gold-hi); line-height:1.35; word-break:keep-all; }
  .swap-arrow { display:flex; align-items:center; justify-content:center; flex:0 0 auto; width:26px; border-radius:99px;
                background:linear-gradient(180deg, var(--gold-hi), var(--gold)); color:#231a05; font-size:15px; font-weight:900;
                box-shadow:0 4px 10px rgba(168,118,31,.36); }
  .pills { display:flex; flex-wrap:wrap; gap:6px; margin-top:9px; }
  .pill { display:inline-flex; align-items:center; gap:4px; padding:3px 9px; border-radius:99px; font-size:11.5px; font-weight:800; }
  .pill.time { background:#0f221e; border:1px solid var(--jade-line); color:var(--ivory-dim); }
  .pill.disc { background:rgba(216,90,74,.18); border:1px solid rgba(216,90,74,.6); color:#ffc4b8; }
  .acts { display:flex; gap:8px; align-items:flex-end; margin-top:11px; flex-wrap:wrap; }
  .acts form { margin:0; display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap; width:100%; }
  .accept-form { flex:1; }
  .dl { margin:0; font-size:12px; color:var(--ivory-dim); display:flex; align-items:center; gap:6px; }
  .dl select { width:auto; padding:8px 10px; font-size:14px; }
  .hist { background:rgba(24,49,45,.94); border:1px solid var(--jade-line); border-radius:13px; padding:10px 12px; margin-bottom:8px; font-size:13px; color:var(--ivory-dim); }
  .hist .hl { display:flex; justify-content:space-between; gap:8px; font-weight:800; color:var(--ivory); }
  .hist .ht { font-size:12px; color:#a9bfb4; font-weight:600; }
  .hist-swap { display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:6px; line-height:1.5; }
  .hist-swap .ico-sm { width:24px; height:24px; border-radius:6px; border:1px solid #4a7d70; object-fit:cover; }
  .hist-swap .hv { color:var(--ivory); }
  .hist-arrow { color:var(--gold); font-weight:900; }
  .note { font-size:12px; color:#a9bfb4; line-height:1.6; margin-top:9px; }
  footer { margin-top:20px; font-size:12px; color:#8fa79b; text-align:center; line-height:1.7; }
  a { color:var(--gold-hi); }
  .offer .otitle { word-break:keep-all; }
  .hist .hl, .who, .note, .hint, .preview { word-break:keep-all; }
</style>
</head>
<body>
<div class="wrap">
  <nav class="topnav">
    <a href="{{ map_path }}">🗺️ 지도</a>
    <a class="me" href="/거래소">🏪 거래소</a>
    <a href="/전장">⚔️ 전장</a>
  </nav>
  <header class="hero">
    <img class="hero-img" src="/img/scene/trade.jpg" alt="달빛 아래 열린 삼국 시대 야시장">
    <div class="hero-scrim"></div>
    <div class="hero-text">
      <div class="hero-kicker">비취 상단 저잣거리 · 주군간 1:1 거래</div>
      <h1>삼국의 서막 · 웹 거래소</h1>
      <p>카카오톡에서 <b>군령 &lt;비밀번호&gt;</b>로 정한 비밀번호와 주군 이름으로 입장하십시오.</p>
    </div>
  </header>
  {% if msg %}<div class="flash {{ msg[0] }}">{{ msg[1] }}</div>{% endif %}
  <form class="panel" method="post" action="{{ trade_path }}/login" autocomplete="off">
    <div class="panel-title">🏪 거래소 입장</div>
    <label for="name">주군 이름</label>
    <input id="name" name="name" type="text" placeholder="예: 왕항형주 (가운뎃점 없이 OK)" required maxlength="40" value="{{ name_value }}">
    <p class="hint">이름은 <b>가운뎃점(·) 없이</b> 적어도 됩니다 — 예: <b>왕항·형주</b> → <b>왕항형주</b> 또는 유일한 짧은 이름 <b>왕항</b>.</p>
    <label for="password">군령 비밀번호</label>
    <input id="password" name="password" type="password" placeholder="군령 비밀번호 (4~20자)" required maxlength="40">
    <button type="submit">거래소 입장</button>
    <p class="note">※ 군령을 잊었다면 카카오톡에서 <b>군령 &lt;새 비밀번호&gt;</b>로 다시 정하면 됩니다.</p>
  </form>
  <div class="panel">
    <div class="panel-title">💎 거래 가능한 자산 3종</div>
    <div class="item-strip">
      <div class="item-chip"><img src="/img/trade/gold.jpg" alt="골드" width="44" height="44"><span>골드</span></div>
      <div class="item-chip"><img src="/img/trade/food.jpg" alt="군량" width="44" height="44"><span>군량</span></div>
      <div class="item-chip"><img src="/img/trade/protect_ticket.jpg" alt="파괴방지권" width="44" height="44"><span>파괴방지권</span></div>
    </div>
  </div>
  <div class="panel">
    <div class="panel-title">📜 거래 규칙 2종 (모두 양방향 — 사고팔기 모두 가능)</div>
    <ul class="rules">
      <li>① 군량 10석 ↔ 500만 골드</li>
      <li>② 파괴방지권 1장 ↔ 1,000만 골드</li>
    </ul>
    <p class="note">판매자는 골드 거래에서 0~10% 할인 지정 가능 · 수수료 없음 · 제안은 24시간 후 자동 만료(보관 자산 반환)</p>
  </div>
  <footer><a href="{{ map_path }}">🗺️ 천하 영지 지도</a> · <a href="/전장">⚔️ 천하의 전장</a></footer>
</div>
</body>
</html>"""


TRADE_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>삼국의 서막 — 웹 거래소</title>
<style>
  /* ══ [v1.9.0] 비취·객잔 상단 저잣거리 테마 — 깊은 청자 옥빛 전표와 금화 · 주홍 가격표 ══ */
  :root { color-scheme: dark; --jade-bg:#0e1f1c; --jade-deep:#0a1715; --jade-card:#18312d; --jade-card2:#142925;
          --jade-line:#2e5c52; --jade-hi:#4a8578; --ivory:#f6efe2; --ivory-dim:#c8d6cb; --gold:#e8b948;
          --gold-hi:#f8d97e; --gold-deep:#a8761f; --cinnabar:#d85a4a; }
  * { box-sizing: border-box; }
  body { margin:0; padding:14px 12px 46px; color:var(--ivory); min-height:100vh;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif;
         background-color:#0e1f1c;
         background-image:
           radial-gradient(95% 42% at 50% 0%, rgba(232,185,72,.24) 0%, rgba(232,185,72,.07) 36%, rgba(14,31,28,0) 66%),
           radial-gradient(60% 34% at 6% 24%, rgba(226,128,64,.13) 0%, rgba(14,31,28,0) 62%),
           radial-gradient(60% 34% at 94% 20%, rgba(226,128,64,.13) 0%, rgba(14,31,28,0) 62%),
           linear-gradient(160deg, #162d29 0%, #0e1f1c 52%, #0a1715 100%);
         background-attachment: fixed; }
  .wrap { max-width: 880px; margin: 0 auto; }
  .topnav { display:flex; gap:7px; justify-content:flex-end; flex-wrap:wrap; margin-bottom:10px; }
  .topnav a { display:inline-block; padding:6px 12px; border-radius:99px; font-size:12.5px; font-weight:800; text-decoration:none;
              color:var(--ivory); background:#142925; border:1px solid var(--jade-line); box-shadow:0 2px 0 rgba(0,0,0,.38); }
  .topnav a.me { background:linear-gradient(180deg, var(--gold-hi), var(--gold)); color:#231a05; border-color:#a67b22; }
  .topnav a:active { transform:translateY(1px); }
  .hero { position:relative; border-radius:18px; overflow:hidden; border:1px solid #4d7d70; margin-bottom:14px;
          box-shadow:0 16px 36px rgba(0,0,0,.58), inset 0 0 0 1px rgba(232,185,72,.26); }
  .hero-img { display:block; width:100%; aspect-ratio:2/1; max-height:260px; object-fit:cover; filter:saturate(1.05) contrast(1.02); }
  .hero-scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(10,23,21,.2) 0%, rgba(10,23,21,.22) 38%, rgba(10,23,21,.88) 78%, #0e1f1c 100%); }
  .hero-top { position:absolute; top:0; left:0; right:0; display:flex; align-items:center; justify-content:space-between; gap:8px; padding:10px 12px; }
  .who { font-size:14px; color:var(--ivory); font-weight:800; padding:6px 11px; border-radius:99px;
         background:rgba(10,23,21,.66); border:1px solid rgba(232,185,72,.42); }
  .who small { color:var(--gold-hi); font-weight:700; margin-left:5px; }
  .logout-form { margin:0; }
  button.small { margin:0; padding:7px 13px; font-size:13px; font-weight:700; border-radius:99px; width:auto;
                 border:1px solid var(--jade-line); background:rgba(20,41,37,.86); color:var(--ivory-dim); cursor:pointer; box-shadow:none; }
  .hero-text { position:absolute; left:0; right:0; bottom:0; padding:14px 16px 12px; }
  .hero-kicker { font-size:11px; letter-spacing:.14em; color:var(--gold-hi); opacity:.95; margin-bottom:4px; }
  .hero-text h1 { font-family:"Batang","Nanum Myeongjo","Times New Roman",serif; font-size:24px; line-height:1.2; margin:0 0 5px;
                  color:var(--gold-hi); text-shadow:0 2px 14px rgba(0,0,0,.8), 0 0 24px rgba(232,185,72,.32); }
  .hero-text p { margin:0; font-size:12.5px; color:#e9e2d3; line-height:1.5; text-shadow:0 1px 6px rgba(0,0,0,.85); }
  .hero-text p b { color:var(--gold-hi); }
  .panel { background:rgba(24,49,45,.92); border:1px solid var(--jade-line); border-radius:16px; padding:15px; margin-bottom:12px;
           box-shadow:0 8px 22px rgba(0,0,0,.34), inset 0 1px 0 rgba(143,206,190,.08); }
  .panel-title { font-size:14px; font-weight:800; color:var(--gold-hi); margin:0 0 4px; letter-spacing:.01em; }
  .panel h2 { font-family:"Batang","Nanum Myeongjo",serif; font-size:17px; margin:0 0 6px; color:var(--gold-hi); }
  h2.sec { font-family:"Batang","Nanum Myeongjo",serif; font-size:17px; margin:20px 2px 9px; color:var(--gold-hi); display:flex; align-items:baseline; gap:6px; }
  h2.sec small { font-family:"Apple SD Gothic Neo","Noto Sans KR",sans-serif; font-size:12px; color:var(--ivory-dim); font-weight:600; }
  label { display:block; font-size:13px; color:var(--ivory-dim); margin:12px 0 6px; font-weight:700; }
  .lab-note { font-size:11px; color:#8fa79b; font-weight:500; margin-left:5px; }
  input[type=text], input[type=password], select { width:100%; padding:12px 13px; font-size:16px; border-radius:11px;
         background:#0b1a17; color:var(--ivory); border:1px solid #35655a; outline:none; }
  input:focus, select:focus { border-color:var(--gold); box-shadow:0 0 0 3px rgba(232,185,72,.18); }
  .hint { margin:7px 2px 0; font-size:12px; color:#a9bfb4; line-height:1.55; }
  .hint b { color:var(--gold-hi); }
  button { width:100%; margin-top:16px; padding:14px; font-size:16px; font-weight:900; border-radius:12px; border:0;
           background:linear-gradient(180deg, var(--gold-hi), var(--gold) 55%, var(--gold-deep)); color:#231a05; cursor:pointer;
           box-shadow:0 6px 18px rgba(168,118,31,.34), inset 0 1px 0 rgba(255,245,210,.6); }
  .flash { padding:11px 13px; border-radius:11px; margin-bottom:12px; font-size:14px; line-height:1.5; }
  .flash.err { background:#3a1613; border:1px solid #a13a2c; color:#ffd9cf; }
  .flash.ok { background:#123024; border:1px solid #2f7a55; color:#c8f2d8; }
  .item-strip { display:grid; grid-template-columns:repeat(5, 1fr); gap:7px; margin-top:8px; }
  .item-chip { display:flex; flex-direction:column; align-items:center; gap:4px; padding:7px 3px 6px; border-radius:11px;
               background:#0f221e; border:1px solid var(--jade-line); }
  .item-chip img { width:44px; height:44px; border-radius:9px; display:block; border:1px solid #4a7d70; object-fit:cover; }
  .item-chip span { font-size:10.5px; color:var(--ivory-dim); white-space:nowrap; }
  ul.rules { margin:4px 0 0; padding-left:18px; font-size:13px; color:var(--ivory-dim); line-height:1.75; }
  .balances { display:grid; grid-template-columns: repeat(2, 1fr); gap:8px; margin-bottom:14px; }
  @media (min-width: 700px) { .balances { grid-template-columns: repeat(5, 1fr); } }
  .bal { display:flex; align-items:center; gap:9px; background:rgba(24,49,45,.94); border:1px solid var(--jade-line);
         border-radius:14px; padding:9px 10px; min-width:0; box-shadow:inset 0 1px 0 rgba(143,206,190,.08); }
  .bal-ico { width:40px; height:40px; border-radius:10px; object-fit:cover; border:1px solid #4a7d70; flex:0 0 auto; }
  .bal-body { min-width:0; }
  .bal .bl { font-size:11.5px; color:#a9bfb4; line-height:1.2; }
  .bal .bv { font-size:14px; font-weight:900; color:var(--gold-hi); margin-top:2px; word-break:keep-all; line-height:1.25; }
  .cond-native { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); border:0; }
  .cond-grid { display:grid; grid-template-columns: repeat(2, 1fr); gap:7px; margin-top:2px; }
  @media (min-width: 560px) { .cond-grid { grid-template-columns: repeat(5, 1fr); } }
  .cond-card { position:relative; display:flex; flex-direction:column; align-items:center; gap:5px; padding:12px 5px 8px;
               border-radius:12px; border:1px solid #35655a; background:#0f221e; color:var(--ivory-dim); cursor:pointer;
               font-family:inherit; text-align:center; width:auto; margin:0; font-weight:600; box-shadow:none;
               transition:border-color .15s, background .15s, box-shadow .15s; }
  .cond-card.active { border-color:var(--gold); background:linear-gradient(180deg, rgba(232,185,72,.2), rgba(15,34,30,.94));
                      box-shadow:0 0 0 2px rgba(232,185,72,.24), 0 6px 16px rgba(0,0,0,.34); }
  .cond-icons { display:flex; align-items:center; gap:4px; }
  .cond-icons img { width:32px; height:32px; border-radius:8px; border:1px solid #4a7d70; object-fit:cover; display:block; }
  .cond-arrow { font-size:14px; color:var(--gold); font-weight:900; }
  .cond-id { position:absolute; top:5px; left:6px; font-size:10px; font-weight:900; color:var(--gold-hi); opacity:.95; }
  .cond-label { font-size:11px; line-height:1.35; color:var(--ivory); word-break:keep-all; }
  .dirs { display:grid; grid-template-columns: 1fr; gap:6px; }
  @media (min-width: 560px) { .dirs { grid-template-columns: 1fr 1fr; } }
  .radio { display:flex; align-items:center; gap:7px; margin:0; padding:10px 11px; border:1px solid #35655a;
           border-radius:11px; background:#0f221e; font-size:12.5px; color:var(--ivory); cursor:pointer; font-weight:600; }
  .radio input { width:auto; accent-color:var(--gold); }
  .preview { margin-top:10px; padding:10px 12px; border-radius:11px; background:#0f221e; border:1px dashed #4a7d70;
             font-size:13px; line-height:1.6; color:var(--ivory-dim); }
  .preview b { color:var(--gold-hi); }
  .pv-icons { display:inline-flex; align-items:center; gap:4px; vertical-align:middle; margin-right:3px; }
  .pv-icons img { width:24px; height:24px; border-radius:6px; border:1px solid #4a7d70; vertical-align:middle; }
  button.big { width:100%; margin-top:12px; padding:14px; font-size:16px; font-weight:900; border-radius:12px; border:0;
               background:linear-gradient(180deg, var(--gold-hi), var(--gold) 55%, var(--gold-deep)); color:#231a05; cursor:pointer;
               box-shadow:0 6px 18px rgba(168,118,31,.34), inset 0 1px 0 rgba(255,245,210,.6); }
  button.ok-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:900; border-radius:10px; border:0;
                  background:linear-gradient(180deg,#2f9b74,#1f7a58); color:#f2fff8; cursor:pointer; flex:1; box-shadow:none; width:auto; }
  button.no-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:900; border-radius:10px; border:1px solid #b0473a;
                  background:#2c1512; color:#ffd3c8; cursor:pointer; width:auto; box-shadow:none; }
  button.cancel-btn { margin:0; padding:10px 15px; font-size:13px; font-weight:800; border-radius:10px; border:1px solid var(--jade-line);
                      background:#142925; color:var(--ivory-dim); cursor:pointer; width:auto; box-shadow:none; }
  .offer { background:rgba(24,49,45,.94); border:1px solid var(--jade-line); border-radius:16px; padding:13px 14px; margin-bottom:10px;
           box-shadow:0 6px 18px rgba(0,0,0,.26), inset 0 1px 0 rgba(143,206,190,.08); }
  .offer .otitle { font-size:14px; font-weight:900; color:var(--ivory); display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
  .offer .otitle .cond { display:inline-block; padding:2px 9px; border-radius:99px; background:#0f221e;
                         border:1px solid var(--gold); color:var(--gold-hi); font-size:11.5px; font-weight:800; }
  .swap { display:flex; align-items:stretch; gap:7px; margin-top:10px; }
  .swap-side { flex:1; min-width:0; display:flex; align-items:center; gap:8px; padding:9px 10px; border-radius:12px; background:#0f221e; border:1px solid #2e5c52; }
  .swap-side .ico { width:42px; height:42px; border-radius:10px; border:1px solid #4a7d70; object-fit:cover; flex:0 0 auto; }
  .swap-meta { min-width:0; }
  .swap-meta .k { display:block; font-size:11px; color:#a9bfb4; }
  .swap-meta b { display:block; font-size:13.5px; color:var(--gold-hi); line-height:1.35; word-break:keep-all; }
  .swap-arrow { display:flex; align-items:center; justify-content:center; flex:0 0 auto; width:26px; border-radius:99px;
                background:linear-gradient(180deg, var(--gold-hi), var(--gold)); color:#231a05; font-size:15px; font-weight:900;
                box-shadow:0 4px 10px rgba(168,118,31,.36); }
  .pills { display:flex; flex-wrap:wrap; gap:6px; margin-top:9px; }
  .pill { display:inline-flex; align-items:center; gap:4px; padding:3px 9px; border-radius:99px; font-size:11.5px; font-weight:800; }
  .pill.time { background:#0f221e; border:1px solid var(--jade-line); color:var(--ivory-dim); }
  .pill.disc { background:rgba(216,90,74,.18); border:1px solid rgba(216,90,74,.6); color:#ffc4b8; }
  .acts { display:flex; gap:8px; align-items:flex-end; margin-top:11px; flex-wrap:wrap; }
  .acts form { margin:0; display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap; width:100%; }
  .accept-form { flex:1; }
  .dl { margin:0; font-size:12px; color:var(--ivory-dim); display:flex; align-items:center; gap:6px; }
  .dl select { width:auto; padding:8px 10px; font-size:14px; }
  .hist { background:rgba(24,49,45,.94); border:1px solid var(--jade-line); border-radius:13px; padding:10px 12px; margin-bottom:8px; font-size:13px; color:var(--ivory-dim); }
  .hist .hl { display:flex; justify-content:space-between; gap:8px; font-weight:800; color:var(--ivory); }
  .hist .ht { font-size:12px; color:#a9bfb4; font-weight:600; }
  .hist-swap { display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:6px; line-height:1.5; }
  .hist-swap .ico-sm { width:24px; height:24px; border-radius:6px; border:1px solid #4a7d70; object-fit:cover; }
  .hist-swap .hv { color:var(--ivory); }
  .hist-arrow { color:var(--gold); font-weight:900; }
  .note { font-size:12px; color:#a9bfb4; line-height:1.6; margin-top:9px; }
  footer { margin-top:20px; font-size:12px; color:#8fa79b; text-align:center; line-height:1.7; }
  a { color:var(--gold-hi); }
  .offer .otitle { word-break:keep-all; }
  .hist .hl, .who, .note, .hint, .preview { word-break:keep-all; }
</style>
</head>
<body>
<div class="wrap">
  <nav class="topnav">
    <a href="{{ map_path }}">🗺️ 지도</a>
    <a class="me" href="/거래소">🏪 거래소</a>
    <a href="/전장">⚔️ 전장</a>
  </nav>
  <header class="hero">
    <img class="hero-img" src="/img/scene/trade.jpg" alt="달빛 아래 열린 삼국 시대 야시장">
    <div class="hero-scrim"></div>
    <div class="hero-top">
      <span class="who">{{ me.name }}<small>{{ me.faction }}</small></span>
      <form method="post" action="{{ trade_path }}/logout" class="logout-form">
        <input type="hidden" name="csrf" value="{{ csrf }}">
        <button type="submit" class="small">나가기</button>
      </form>
    </div>
    <div class="hero-text">
      <div class="hero-kicker">비취 상단 저잣거리 · 주군간 1:1 거래</div>
      <h1>삼국의 서막 · 웹 거래소</h1>
    </div>
  </header>
  {% if msg %}<div class="flash {{ msg[0] }}">{{ msg[1] }}</div>{% endif %}

  <div class="balances">
    {% for b in balances %}
    <div class="bal">
      <img class="bal-ico" src="{{ b.icon }}" alt="" width="40" height="40" loading="lazy">
      <div class="bal-body"><div class="bl">{{ b.label }}</div><div class="bv">{{ b.value }}</div></div>
    </div>
    {% endfor %}
  </div>

  <div class="panel">
    <h2>➕ 새 거래 제안</h2>
    {% if other_names %}
    <form method="post" action="{{ trade_path }}/offer" id="offer-form">
      <input type="hidden" name="csrf" value="{{ csrf }}">
      <label for="to-name">상대 주군</label>
      <select id="to-name" name="to_name" required>
        {% for n in other_names %}<option value="{{ n }}">{{ n }}</option>{% endfor %}
      </select>
      <label>거래 조건 <span class="lab-note">카드를 누르면 선택됩니다</span></label>
      <select id="cond-select" name="cond_id" class="cond-native" aria-label="거래 조건">
        {% for c in conditions %}<option value="{{ c.id }}">{{ loop.index }}. {{ c.label }}</option>{% endfor %}
      </select>
      <div class="cond-grid" id="cond-grid">
        {% for c in conditions %}
        <button type="button" class="cond-card{% if loop.first %} active{% endif %}" data-cond="{{ c.id }}">
          <span class="cond-id">{{ loop.index }}</span>
          <span class="cond-icons">
            <img src="{{ c.item_icon }}" alt="" width="32" height="32" loading="lazy">
            <span class="cond-arrow">⇄</span>
            <img src="{{ c.pay_icon }}" alt="" width="32" height="32" loading="lazy">
          </span>
          <span class="cond-label">{{ c.label }}</span>
        </button>
        {% endfor %}
      </div>
      <label>방향</label>
      <div class="dirs">
        <label class="radio"><input type="radio" name="direction" value="sell" checked> <span id="dir-sell-text">내가 팔기 (물품 → 골드/교환 자산)</span></label>
        <label class="radio"><input type="radio" name="direction" value="buy"> <span id="dir-buy-text">내가 사기 (골드/교환 자산 → 물품)</span></label>
      </div>
      <div id="discount-box">
        <label for="discount-select">판매자 할인 (골드 거래 · 0~10%)</label>
        <select id="discount-select" name="discount_pct">
          {% for d in range(11) %}<option value="{{ d }}">{{ d }}%</option>{% endfor %}
        </select>
      </div>
      <div class="preview" id="offer-preview">조건과 방향을 고르면 거래 내용이 여기에 표시됩니다.</div>
      <button type="submit" class="big">제안 보내기 (내 자산 즉시 보관)</button>
    </form>
    <p class="note">※ 제안하면 내가 줄 자산이 즉시 보관됩니다. 상대가 수락하면 이전, 거절·취소·24시간 만료 시 전액 반환됩니다.</p>
    {% else %}
    <p class="note">아직 다른 주군이 없습니다.</p>
    {% endif %}
  </div>

  <h2 class="sec">📥 받은 제안 <small>{{ received|length }}건 대기</small></h2>
  {% if received %}
    {% for o in received %}
    <article class="offer">
      <div class="otitle">{{ o.other_name }}님의 제안 <span class="cond">{{ o.cond_label }}</span></div>
      <div class="swap">
        <div class="swap-side">
          <img class="ico" src="{{ o.my_give_icon }}" alt="" width="42" height="42" loading="lazy">
          <div class="swap-meta"><span class="k">내가 줌</span><b>{{ o.my_give }}</b></div>
        </div>
        <div class="swap-arrow" aria-hidden="true">→</div>
        <div class="swap-side">
          <img class="ico" src="{{ o.my_get_icon }}" alt="" width="42" height="42" loading="lazy">
          <div class="swap-meta"><span class="k">내가 받음</span><b>{{ o.my_get }}</b></div>
        </div>
      </div>
      <div class="pills">
        <span class="pill time">⏳ {{ o.time_text }}</span>
        {% if o.discount_pct %}<span class="pill disc">🏷️ {{ o.discount_pct }}% 할인</span>{% endif %}
        {% if o.can_discount %}<span class="pill disc">🏷️ 수락 시 0~10% 할인 선택</span>{% endif %}
      </div>
      <div class="acts">
        <form method="post" action="{{ trade_path }}/accept" class="accept-form">
          <input type="hidden" name="csrf" value="{{ csrf }}">
          <input type="hidden" name="offer_id" value="{{ o.id }}">
          {% if o.can_discount %}
          <label class="dl">수락 시 판매자 할인
            <select name="discount_pct">
              {% for d in range(11) %}<option value="{{ d }}">{{ d }}%</option>{% endfor %}
            </select>
          </label>
          {% endif %}
          <button type="submit" class="ok-btn">수락</button>
        </form>
        <form method="post" action="{{ trade_path }}/reject">
          <input type="hidden" name="csrf" value="{{ csrf }}">
          <input type="hidden" name="offer_id" value="{{ o.id }}">
          <button type="submit" class="no-btn">거절</button>
        </form>
      </div>
    </article>
    {% endfor %}
  {% else %}
    <p class="note">받은 대기 제안이 없습니다.</p>
  {% endif %}

  <h2 class="sec">📤 보낸 제안 <small>{{ sent|length }}건 대기</small></h2>
  {% if sent %}
    {% for o in sent %}
    <article class="offer">
      <div class="otitle">{{ o.other_name }}님에게 보낸 제안 <span class="cond">{{ o.cond_label }}</span></div>
      <div class="swap">
        <div class="swap-side">
          <img class="ico" src="{{ o.my_give_icon }}" alt="" width="42" height="42" loading="lazy">
          <div class="swap-meta"><span class="k">내가 줌</span><b>{{ o.my_give }}</b></div>
        </div>
        <div class="swap-arrow" aria-hidden="true">→</div>
        <div class="swap-side">
          <img class="ico" src="{{ o.my_get_icon }}" alt="" width="42" height="42" loading="lazy">
          <div class="swap-meta"><span class="k">내가 받음</span><b>{{ o.my_get }}</b></div>
        </div>
      </div>
      <div class="pills">
        <span class="pill time">⏳ {{ o.time_text }}</span>
        {% if o.discount_pct %}<span class="pill disc">🏷️ {{ o.discount_pct }}% 할인</span>{% endif %}
      </div>
      <div class="acts">
        <form method="post" action="{{ trade_path }}/cancel">
          <input type="hidden" name="csrf" value="{{ csrf }}">
          <input type="hidden" name="offer_id" value="{{ o.id }}">
          <button type="submit" class="cancel-btn">제안 취소</button>
        </form>
      </div>
    </article>
    {% endfor %}
  {% else %}
    <p class="note">보낸 대기 제안이 없습니다.</p>
  {% endif %}

  <h2 class="sec">📜 최근 거래 내역 <small>최근 10건</small></h2>
  {% if history %}
    {% for o in history %}
    <div class="hist">
      <div class="hl"><span>{{ o.status_label }} · {{ o.other_name }}</span><span class="ht">{{ o.time_text }}</span></div>
      <div class="hist-swap">
        <img class="ico-sm" src="{{ o.my_give_icon }}" alt="" width="24" height="24" loading="lazy">
        <span class="hv">{{ o.my_give }}</span>
        <span class="hist-arrow">→</span>
        <img class="ico-sm" src="{{ o.my_get_icon }}" alt="" width="24" height="24" loading="lazy">
        <span class="hv">{{ o.my_get }}</span>
      </div>
      {% if o.discount_pct %}<div class="pills"><span class="pill disc">🏷️ {{ o.discount_pct }}% 할인</span></div>{% endif %}
    </div>
    {% endfor %}
  {% else %}
    <p class="note">아직 정산된 거래가 없습니다.</p>
  {% endif %}

  <footer>
    삼국의 서막 · 웹 거래소 · 수수료 없음 · 제안 24시간 만료<br>
    <a href="{{ map_path }}">🗺️ 천하 영지 지도</a> · <a href="/전장">⚔️ 천하의 전장</a>
  </footer>
</div>
<script>
(function () {
  var CONDS = {{ cond_js | tojson }};
  var condSel = document.getElementById('cond-select');
  if (!condSel) return;
  var discBox = document.getElementById('discount-box');
  var discSel = document.getElementById('discount-select');
  var preview = document.getElementById('offer-preview');
  var sellText = document.getElementById('dir-sell-text');
  var buyText = document.getElementById('dir-buy-text');
  var condCards = document.querySelectorAll('.cond-card');
  function fmtGold(n) {
    n = Math.round(Number(n) || 0);
    if (n >= 100000000) {
      var eok = Math.floor(n / 100000000);
      var man = Math.floor((n % 100000000) / 10000);
      return eok + '억' + (man ? ' ' + man + '만' : '') + ' 골드';
    }
    if (n >= 10000) {
      var m = Math.floor(n / 10000);
      var r = n % 10000;
      return m + '만' + (r ? ' ' + r : '') + ' 골드';
    }
    return n + ' 골드';
  }
  function currentCond() {
    for (var i = 0; i < CONDS.length; i++) { if (CONDS[i].id === condSel.value) return CONDS[i]; }
    return CONDS[0];
  }
  function syncCondCards() {
    for (var i = 0; i < condCards.length; i++) {
      condCards[i].classList.toggle('active', condCards[i].getAttribute('data-cond') === condSel.value);
    }
  }
  function iconsHtml(a, b) {
    return '<span class="pv-icons"><img src="' + a + '" alt=""><span class="cond-arrow">⇄</span><img src="' + b + '" alt=""></span>';
  }
  function render() {
    var cond = currentCond();
    var checked = document.querySelector('input[name=direction]:checked');
    var dir = checked ? checked.value : 'sell';
    var isGold = !!cond.is_gold;
    var d = parseInt(discSel.value || '0', 10);
    var finalGold = isGold ? Math.floor(cond.pay_amount * (100 - d) / 100) : 0;
    if (isGold) {
      sellText.textContent = '내가 팔기: ' + cond.item_text + ' → ' + fmtGold(finalGold) + (d ? ' (' + d + '% 할인)' : '');
      buyText.textContent = '내가 사기: ' + fmtGold(cond.pay_amount) + ' → ' + cond.item_text + ' (수락 시 판매자가 0~10% 할인 선택)';
    } else {
      sellText.textContent = '내가 팔기: ' + cond.item_text + ' → ' + cond.pay_text;
      buyText.textContent = '내가 사기: ' + cond.pay_text + ' → ' + cond.item_text;
    }
    var html = '';
    if (dir === 'sell') {
      if (isGold) {
        html = iconsHtml(cond.item_icon, cond.pay_icon) + ' 내가 줌: <b>' + cond.item_text + '</b> (즉시 보관) · 내가 받음: <b>' + fmtGold(finalGold) + '</b>' + (d ? ' (정가 ' + fmtGold(cond.pay_amount) + ' · ' + d + '% 할인)' : '');
      } else {
        html = iconsHtml(cond.item_icon, cond.pay_icon) + ' 내가 줌: <b>' + cond.item_text + '</b> (즉시 보관) · 내가 받음: <b>' + cond.pay_text + '</b> · 물물교환(할인 없음)';
      }
      discBox.style.display = isGold ? '' : 'none';
    } else {
      if (isGold) {
        html = iconsHtml(cond.pay_icon, cond.item_icon) + ' 내가 줌: <b>' + fmtGold(cond.pay_amount) + '</b> (즉시 보관) · 내가 받음: <b>' + cond.item_text + '</b> · 수락 시 판매자가 0~10% 할인 → 차액 반환';
      } else {
        html = iconsHtml(cond.pay_icon, cond.item_icon) + ' 내가 줌: <b>' + cond.pay_text + '</b> (즉시 보관) · 내가 받음: <b>' + cond.item_text + '</b> · 물물교환(할인 없음)';
      }
      discBox.style.display = 'none';
    }
    preview.innerHTML = html;
  }
  for (var i = 0; i < condCards.length; i++) {
    condCards[i].addEventListener('click', function () {
      condSel.value = this.getAttribute('data-cond');
      syncCondCards();
      render();
    });
  }
  condSel.addEventListener('change', function () { syncCondCards(); render(); });
  discSel.addEventListener('change', render);
  var radios = document.querySelectorAll('input[name=direction]');
  for (var i = 0; i < radios.length; i++) radios[i].addEventListener('change', render);
  syncCondCards();
  render();
})();
</script>
</body>
</html>"""


@app.route("/trade", methods=["GET"])
def trade_alias():
    return redirect(TRADE_PATH, code=302)


@app.route(TRADE_PATH, methods=["GET"])
def trade_home():
    now = now_ts()
    code = (request.args.get("msg") or "").strip()
    msg = TRADE_FLASH_MESSAGES.get(code) if code else None
    token = request.cookies.get(TRADE_COOKIE_NAME, "")
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        expire_trade_offers(db, now)
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            if msg is None and token:
                msg = TRADE_FLASH_MESSAGES["session_expired"]
            html_text = render_template_string(
                TRADE_LOGIN_TEMPLATE,
                msg=msg,
                trade_path=TRADE_PATH,
                map_path="/지도",
                name_value="",
            )
            return Response(html_text, mimetype="text/html", headers={"Cache-Control": "no-store"})
        uid, player = session
        secret = _get_trade_secret(db, create=False)
        csrf = trade_csrf_token(secret, token) if secret else ""
        offers = [o for o in _trade_offers_list(db) if isinstance(o, dict)]
        received_raw, sent_raw, history_raw = [], [], []
        for o in offers:
            if o.get("from_uid") != uid and o.get("to_uid") != uid:
                continue
            if o.get("status") == "pending":
                if o.get("to_uid") == uid:
                    received_raw.append(o)
                elif o.get("from_uid") == uid:
                    sent_raw.append(o)
            else:
                history_raw.append(o)
        received_raw.sort(key=lambda o: _safe_int(o.get("created_at", 0), 0), reverse=True)
        sent_raw.sort(key=lambda o: _safe_int(o.get("created_at", 0), 0), reverse=True)
        history_raw.sort(key=lambda o: _safe_int(o.get("settled_at") or o.get("created_at") or 0, 0), reverse=True)
        received = [_trade_offer_view(o, uid, now) for o in received_raw]
        sent = [_trade_offer_view(o, uid, now) for o in sent_raw]
        history = [_trade_offer_view(o, uid, now) for o in history_raw[:10]]
        balances = [
            {"key": "gold", "label": "골드", "value": fmt_gold(_asset_balance(player, "gold")), "icon": _trade_icon_url("gold")},
            {"key": "food", "label": "군량", "value": f"{_asset_balance(player, 'food'):,}석", "icon": _trade_icon_url("food")},
            {"key": "protect_ticket", "label": "파괴방지권", "value": f"{_asset_balance(player, 'protect_tickets'):,}장", "icon": _trade_icon_url("protect_tickets")},
        ]
        other_names = sorted(
            str(p.get("name") or "")
            for k, p in player_items(db)
            if k != uid and p.get("name")
        )
        conditions = []
        cond_js = []
        for cid in TRADE_CONDITION_ORDER:
            c = TRADE_CONDITIONS[cid]
            item_text = _trade_asset_text(c["item_type"], c["item_amount"])
            pay_text = _trade_asset_text(c["pay_type"], c["pay_amount"])
            item_icon = _trade_icon_url(c["item_type"])
            pay_icon = _trade_icon_url(c["pay_type"])
            conditions.append({
                "id": cid,
                "label": c["label"],
                "is_gold": bool(c["is_gold"]),
                "item_text": item_text,
                "pay_text": pay_text,
                "item_icon": item_icon,
                "pay_icon": pay_icon,
            })
            cond_js.append({
                "id": cid,
                "label": c["label"],
                "is_gold": bool(c["is_gold"]),
                "item_text": item_text,
                "pay_text": pay_text,
                "pay_amount": int(c["pay_amount"]),
                "item_icon": item_icon,
                "pay_icon": pay_icon,
            })
        me = {"name": player.get("name", ""), "faction": player.get("faction", "")}
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    html_text = render_template_string(
        TRADE_PAGE_TEMPLATE,
        me=me,
        balances=balances,
        other_names=other_names,
        conditions=conditions,
        cond_js=cond_js,
        received=received,
        sent=sent,
        history=history,
        csrf=csrf,
        msg=msg,
        trade_path=TRADE_PATH,
        map_path="/지도",
    )
    return Response(html_text, mimetype="text/html", headers={"Cache-Control": "no-store"})


@app.route(TRADE_PATH + "/login", methods=["POST"])
def trade_login():
    now = now_ts()
    name = (request.form.get("name") or "").strip()[:40]
    pw = request.form.get("password") or ""
    # [v1.5.1] 실패 제한 키는 가운뎃점·공백을 제거한 압축형 — '왕항·형주' / '왕항형주' / '왕항' 이 같은 버킷 공유
    key = f"{_trade_rate_ip()}|{_normalize_name_compact(name)}"
    if _trade_login_blocked(key, now):
        html_text = render_template_string(
            TRADE_LOGIN_TEMPLATE,
            msg=TRADE_FLASH_MESSAGES["login_rate_limited"],
            trade_path=TRADE_PATH,
            map_path="/지도",
            name_value=name,
        )
        return Response(html_text, status=429, mimetype="text/html", headers={"Cache-Control": "no-store"})
    ok = False
    code = "login_failed"
    token = ""
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        found = find_player_by_name(db, name)
        if found is not None:
            uid, player = found
            if not (player.get("gunryeong_hash") or ""):
                code = "gunryeong_not_set"
            elif verify_gunryeong(player, pw):
                ok = True
                token = make_trade_session_token(db, uid)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    if not ok:
        _trade_login_record_fail(key, now)
        html_text = render_template_string(
            TRADE_LOGIN_TEMPLATE,
            msg=TRADE_FLASH_MESSAGES.get(code, TRADE_FLASH_MESSAGES["login_failed"]),
            trade_path=TRADE_PATH,
            map_path="/지도",
            name_value=name,
        )
        return Response(html_text, status=401, mimetype="text/html", headers={"Cache-Control": "no-store"})
    _trade_login_clear(key)
    resp = redirect(TRADE_PATH, code=302)
    resp.set_cookie(
        TRADE_COOKIE_NAME,
        token,
        max_age=TRADE_COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=_is_https_request(),
        path="/",
    )
    return resp


@app.route(TRADE_PATH + "/logout", methods=["POST"])
def trade_logout():
    resp = redirect(TRADE_PATH + "?msg=logged_out", code=302)
    resp.delete_cookie(TRADE_COOKIE_NAME, path="/")
    return resp


def _trade_handle_action(action_fn, now: int):
    """인증·CSRF 확인 뒤 action_fn(db, uid, player) → flash code. DB_LOCK 안에서 저장까지."""
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        expire_trade_offers(db, now)
        token = request.cookies.get(TRADE_COOKIE_NAME, "")
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return redirect(TRADE_PATH + "?msg=login_required", code=302)
        uid, _player = session
        secret = _get_trade_secret(db, create=False)
        if not secret or not _trade_csrf_ok(secret, token):
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return Response(TRADE_CSRF_ERROR_TEXT, status=400, mimetype="text/plain")
        code = action_fn(db, uid)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
        if code == "deprecated_cond":
            # [v2.5.1] 현철·용린석 신규 제안은 HTTP 400 + 한국어 안내로 거절
            return Response(TRADE_DEPRECATED_MSG, status=400, mimetype="text/plain; charset=utf-8")
    return redirect(TRADE_PATH + "?msg=" + urllib.parse.quote(str(code or "")), code=302)


@app.route(TRADE_PATH + "/offer", methods=["POST"])
def trade_offer_create():
    now = now_ts()

    def _action(db, uid):
        _ok, code, _offer = create_trade_offer(
            db,
            uid,
            request.form.get("cond_id"),
            request.form.get("direction"),
            request.form.get("to_name"),
            request.form.get("discount_pct"),
            now,
        )
        return code

    return _trade_handle_action(_action, now)


@app.route(TRADE_PATH + "/accept", methods=["POST"])
def trade_offer_accept():
    now = now_ts()

    def _action(db, uid):
        _ok, code, _offer = accept_trade_offer(
            db, uid, request.form.get("offer_id"), request.form.get("discount_pct"), now
        )
        return code

    return _trade_handle_action(_action, now)


@app.route(TRADE_PATH + "/reject", methods=["POST"])
def trade_offer_reject():
    now = now_ts()

    def _action(db, uid):
        _ok, code = reject_trade_offer(db, uid, request.form.get("offer_id"), now)
        return code

    return _trade_handle_action(_action, now)


@app.route(TRADE_PATH + "/cancel", methods=["POST"])
def trade_offer_cancel():
    now = now_ts()

    def _action(db, uid):
        _ok, code = cancel_trade_offer(db, uid, request.form.get("offer_id"), now)
        return code

    return _trade_handle_action(_action, now)


# ──────────────────────────────────────────────────────────────────────────────
# 10. [v1.8.0] 👑 명장 22인 · ⚔️ 천하비무 · 🔥 적벽 화계 · 🏆 천하비무 3주 시즌 랭킹
#   은우님 지시: "카카오톡 다른 겜이랑 안 비슷하면서 파괴방지권 얻을 수 있는 콘텐츠 추가 그리고
#   2티어 20강 달성 시 장군 소환권 획득 1티어로 초기화 그리고 장군 업뎃 네가 잘 만들어 장군,
#   검으로 전투하는 거야" · "제한 한도 늘리고 웹으로 이펙트가 보이게 만들어줘 근데 카카오톡 대화도
#   가능하게" · "장군은 있으면 병력이 늘어나는 것 처럼 체감되는 효과주게 해주고"
#   · "랭킹 시스템 따로 적용해서 영지, 국가 보다 더 많이줘 파방 골드 군량 다" · "대신에 3주짜리"
#   · "천하비무" (이름 변경) · "게임처럼 이펙트도 넣어 진짜 전투 겜 처럼"
# ──────────────────────────────────────────────────────────────────────────────
def _josa(word: str, with_batchim: str, without_batchim: str) -> str:
    """받침 유무에 맞는 조사를 고른다: _josa('여포', '이', '가') → '가'."""
    w = str(word or "").strip()
    if not w:
        return without_batchim
    ch = w[-1]
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        return with_batchim if (code - 0xAC00) % 28 != 0 else without_batchim
    return without_batchim


def _general_xp_need(level: int) -> int:
    level = max(1, min(GENERAL_LEVEL_MAX, _safe_int(level, 1)))
    if level >= GENERAL_LEVEL_MAX:
        return 0
    return level * 100


def _general_owned_stats(player: dict, gname: str):
    st = (player.get("generals") or {}).get(gname) or {}
    stars = max(0, min(GENERAL_STAR_MAX, _safe_int(st.get("stars", 0), 0)))
    level = max(1, min(GENERAL_LEVEL_MAX, _safe_int(st.get("level", 1), 1)))
    return stars, level, max(0, _safe_int(st.get("xp", 0), 0))


def _general_add_xp(player: dict, gname: str, xp: int) -> int:
    """대표 장군에게 훈련 XP 지급 → 레벨업(필요 XP = level × 100, 최대 Lv.20). 반환: 오른 레벨 수."""
    if not gname or gname not in GENERALS:
        return 0
    gens = player.get("generals")
    if not isinstance(gens, dict) or gname not in gens:
        return 0
    st = gens[gname]
    if not isinstance(st, dict):
        return 0
    st["level"] = max(1, min(GENERAL_LEVEL_MAX, _safe_int(st.get("level", 1), 1)))
    st["xp"] = max(0, _safe_int(st.get("xp", 0), 0)) + max(0, int(xp))
    gained = 0
    while st["level"] < GENERAL_LEVEL_MAX:
        need = st["level"] * 100
        if st["xp"] < need:
            break
        st["xp"] -= need
        st["level"] += 1
        gained += 1
    if st["level"] >= GENERAL_LEVEL_MAX:
        st["xp"] = 0
    return gained


def _general_label(player: dict, gname: str, with_player_name: bool = False) -> str:
    """'[일품 명장] 관우 Lv.3 +1돌 ⭐공명' 형태의 표시용 문구. 장군이 없으면 '무명 도객'."""
    if not gname or gname not in GENERALS or gname not in (player.get("generals") or {}):
        base = "무명 도객"
    else:
        g = GENERALS[gname]
        stars, level, _xp = _general_owned_stats(player, gname)
        res = " ⭐공명" if weapon_resonates(player, gname) else ""
        base = f"[{g['grade']}] {gname} Lv.{level} +{stars}돌{res}"
    if with_player_name:
        return f"{player.get('name', '무명')} — {base}"
    return base


def _general_public(player: dict, gname: str) -> dict:
    """UI용 장군 공개 정보(비밀 정보 없음)."""
    if not gname or gname not in GENERALS:
        return {}
    g = GENERALS[gname]
    info = GENERAL_GRADE_INFO[g["grade"]]
    stars, level, xp = _general_owned_stats(player, gname)
    return {
        "name": gname,
        "grade": g["grade"],
        "color": info["color"],
        "icon": info["icon"],
        "faction": g["faction"],
        "title": g["title"],
        "favored": g["favored"],
        "skill": g["skill"],
        "skill_desc": g["skill_desc"],
        "stars": stars,
        "level": level,
        "xp": xp,
        "xp_need": _general_xp_need(level),
        "resonance": weapon_resonates(player, gname),
        "active": active_general_name(player) == gname,
    }


# ── 👑 명장 소환 · 장착 · 훈련 · 환생 ──────────────────────────────────────────
def _cmd_generals(db, player, now):
    """'장군' · '장군 목록' · '명장' · '장군 정보' — 대표 장군 · 보유 명장 · 확률 · 체감 병력."""
    tickets = max(0, _safe_int(player.get("general_tickets", 0), 0))
    gens = player.get("generals") or {}
    active = active_general_name(player)
    wsk = player_weapon_skill(player)
    lines = [
        "👑 [명장 22인 — 주군의 장수들]",
        f"• 보유 장군 소환권: {tickets}장 (2티어 +20강 달성 후 '환생' 시 +{TIER2_ASCEND_TICKET}장 획득)",
        f"• 대표 장군: {_general_label(player, active)}",
        f"• 무기 스킬: {wsk['skill_name']} — {wsk['desc']} ({_weapon_name(player)} +{int(player.get('enhance_level', 0))}강 · {int(player.get('tier', 1))}티어)",
    ]
    if active:
        g = GENERALS[active]
        _, glv, gxp = _general_owned_stats(player, active)
        need = _general_xp_need(glv)
        bonus = general_power_bonus(player)
        equiv = general_troop_equiv(player)
        lines.append(f"   · 전용 스킬: {g['skill']} — {g['skill_desc']}")
        lines.append(f"   · 전속 병기: {g['favored']} ({'공명 ⭐ +15%' if weapon_resonates(player, active) else '미공명'})")
        lines.append(f"   · 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!)")
        rcount = general_reserve_count(player)
        if rcount >= 1:
            # [v2.7.0] 대표 외 보유 장군 각 20% 자동 합산 — 전투력·천하비무 스탯에 함께 반영
            rp = general_reserve_power_bonus(player)
            rq = general_reserve_troop_equiv(player)
            lines.append(
                f"   • 보유 중첩: +{rcount}명 (각 {int(round(GENERAL_RESERVE_STACK_RATE * 100))}% 자동 합산 · "
                f"전투력 +{rp:,} / 병력 +{rq}명 체감 · 천하비무 스탯 반영)"
            )
        lines.append(f"   · 훈련: Lv.{glv}/{GENERAL_LEVEL_MAX} · XP {gxp}/{need if need else 'MAX'}")
    lines.append("")
    if gens:
        lines.append("── 보유 명장 ──")
        for gname, st in sorted(gens.items(), key=lambda kv: (-GENERAL_GRADE_ORDER.index(GENERALS[kv[0]]["grade"]) if kv[0] in GENERALS else 9, kv[0])):
            if gname not in GENERALS:
                continue
            g = GENERALS[gname]
            stars = _safe_int(st.get("stars", 0), 0)
            glv = _safe_int(st.get("level", 1), 1)
            mark = " 👈대표" if gname == active else ""
            res = " ⭐" if weapon_resonates(player, gname) else ""
            lines.append(f"• [{g['grade']}] {gname} Lv.{glv} +{stars}돌{res} — {g['skill']}{mark}")
    else:
        lines.append("아직 부르신 명장이 없습니다. '장군 소환'으로 천하의 명장을 부르십시오.")
    lines.append("")
    lines.append("── 등급 확률 (4단계) ──")
    for grade in GENERAL_GRADE_ORDER:
        info = GENERAL_GRADE_INFO[grade]
        names = [n for n, g in GENERALS.items() if g["grade"] == grade]
        lines.append(f"• {info['icon']} {grade} {GENERAL_GACHA_RATES[grade]}% — 기본 전투력 {info['power']:,} (병력 +{info['power'] // 10}명 체감) · {', '.join(names)}")
    lines.append("")
    lines.append("명령: '장군 소환' · '장군 장착 <이름>' · '장군 훈련'(군량 20석) · '장군 훈련 골드'(500만 G) · '환생'")
    text = "\n".join(lines)
    return kakao_text([text[:1000], text[1000:2000]] if len(text) > 1000 else text,
                      [qr("장군 소환"), qr("장군 훈련"), qr("장군 훈련 골드"), qr("천하비무"), qr("내정보"), qr("/전장")],
                      scene="general_summon")


def _roll_general_name() -> str:
    """등급 확률(5/12/28/55%)로 등급을 뽑고 그 등급의 명장 중 한 명을 고른다."""
    roll = _rng() * 100.0
    acc = 0.0
    grade = GENERAL_GRADE_ORDER[-1]
    for g in GENERAL_GRADE_ORDER:
        acc += GENERAL_GACHA_RATES[g]
        if roll < acc:
            grade = g
            break
    pool = [n for n in GENERALS if GENERALS[n]["grade"] == grade]
    idx = int(_rng() * len(pool)) % len(pool)
    return pool[idx]


def _cmd_general_summon(db, player, now):
    """'장군 소환' / '소환' — 소환권 1장 소모 → 명장 1명 소환(중복 시 +1돌, +5돌 중복은 1,500만 G 보상)."""
    tickets = max(0, _safe_int(player.get("general_tickets", 0), 0))
    if tickets <= 0:
        return kakao_card(
            title="🎫 장군 소환권이 없습니다",
            description=(
                "2티어 신병기를 +20강까지 달성한 뒤 '환생'을 명하시면 장군 소환권 1장을 받고 1티어 +0강으로 환생합니다. "
                "'진급'으로 2티어를 열고 '검강화'로 +20강에 도전하십시오."
            ),
            image_url=scene_image_url("general_summon") or get_sword_image_url(int(player.get("tier", 1)), _weapon_name(player), int(player.get("enhance_level", 0))),
            buttons=[btn("검강화", "검강화"), btn("내정보", "내정보")],
            quick_replies=[qr("검강화"), qr("진급"), qr("장군"), qr("내정보")],
        )
    player["general_tickets"] = tickets - 1
    gname = _roll_general_name()
    g = GENERALS[gname]
    info = GENERAL_GRADE_INFO[g["grade"]]
    gens = player.setdefault("generals", {})
    if gname in gens:
        cur_stars = max(0, min(GENERAL_STAR_MAX, _safe_int(gens[gname].get("stars", 0), 0)))
        if cur_stars >= GENERAL_STAR_MAX:
            player["gold"] = _safe_int(player.get("gold", 0), 0) + GENERAL_DUPLICATE_MAX_GOLD
            title = f"💎 {gname} +{GENERAL_STAR_MAX}돌 중복 — {fmt_gold(GENERAL_DUPLICATE_MAX_GOLD)} 보상!"
            desc = f"이미 최고 돌파(+{GENERAL_STAR_MAX}돌)에 이른 {gname}입니다. 대신 {fmt_gold_full(GENERAL_DUPLICATE_MAX_GOLD)}을 보상으로 드렸습니다."
            intro = f"👑 장군 소환 결과: [{g['grade']}] {gname} (중복 · 최고 돌파)\n· 보상: +{fmt_gold_full(GENERAL_DUPLICATE_MAX_GOLD)} → 보유 자금 {fmt_gold(player['gold'])}\n· 남은 소환권: {player['general_tickets']}장"
        else:
            gens[gname]["stars"] = cur_stars + 1
            title = f"💥 {gname} 돌파! +{cur_stars + 1}돌 달성"
            desc = f"중복 소환으로 {gname}이(가) +{cur_stars + 1}돌로 돌파했습니다! (능력치·전투력 +12%)\n· 남은 소환권: {player['general_tickets']}장"
            intro = (
                f"👑 장군 소환 결과: [{g['grade']}] {gname} (중복)\n"
                f"· +{cur_stars}돌 → +{cur_stars + 1}돌 (최대 +{GENERAL_STAR_MAX}돌)\n"
                f"· 남은 소환권: {player['general_tickets']}장"
            )
        active = active_general_name(player)
        if active:
            # [v2.7.0] 이미 대표 장군이 있는 상태에서 중복 돌파 → 보유 중첩 20% 자동 합산 안내
            desc = desc + " 보유 중첩 20% 자동 합산!"
            intro = intro + f"\n· 보유 중첩 20% 자동 합산! (대표 외 보유 {general_reserve_count(player)}명 · 각 20%)"
        return kakao_card(
            title=title,
            description=desc[:230],
            image_url=scene_image_url("general_summon"),
            intro_text=intro,
            buttons=[btn("장군", "장군"), btn("내정보", "내정보")],
            quick_replies=[qr("장군 소환"), qr("장군 훈련"), qr("장군"), qr("내정보")],
        )
    gens[gname] = {"stars": 0, "level": 1, "xp": 0}
    had_active = bool(active_general_name(player))
    if not had_active:
        player["active_general"] = gname
    is_active = player.get("active_general") == gname
    res = weapon_resonates(player, gname)
    bonus = general_power_bonus(player) if is_active else 0
    equiv = general_troop_equiv(player) if is_active else 0
    stack_note = ""
    if not is_active and had_active:
        # [v2.7.0] 이미 대표 장군이 있는 상태에서 새 장군 소환 → 보유 중첩 20% 자동 합산
        stack_note = " · 보유 중첩 20% 자동 합산!"
    title = f"👑 [{g['grade']}] {gname} 소환!"
    desc = (
        f"{g['title']} {gname}이(가) 주군의 부름에 응답했습니다! "
        f"전용 스킬 「{g['skill']}」 — {g['skill_desc']}"
        + (f" · {gname}을(를) 자동 장착했습니다." if is_active else stack_note)
        + (f" · 전속 병기 공명 ⭐!" if res else "")
    )
    intro = (
        f"👑 장군 소환 성공 — [{g['grade']}] {gname} ({g['faction']} · {g['title']})\n"
        f"· 전용 스킬: {g['skill']} — {g['skill_desc']}\n"
        f"· 전속 병기: {g['favored']} ({'공명 ⭐' if res else '장착 시 공명'})\n"
        + (f"· 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!)\n" if is_active else f"· '장군 장착 {gname}'으로 대표 장군으로 세우십시오.\n")
        + (f"· 보유 중첩 20% 자동 합산! (보유 중첩 +{general_reserve_count(player)}명 · 전투력 +{general_reserve_power_bonus(player):,})\n" if stack_note else "")
        + f"· 남은 소환권: {player['general_tickets']}장"
    )
    return kakao_card(
        title=title,
        description=desc[:230],
        image_url=scene_image_url("general_summon"),
        intro_text=intro,
        buttons=[btn("장군", "장군"), btn("내정보", "내정보")],
        quick_replies=[qr("장군 소환"), qr("장군 훈련"), qr("천하비무"), qr("내정보")],
    )


def _cmd_general_equip(db, player, now, arg: str):
    """'장군 장착 <이름>' / '장군 선택 <이름>' — 보유 장군을 대표 장군으로 장착."""
    name = (arg or "").strip()
    if not name:
        return kakao_text(
            "어느 장군을 대표로 세우시겠습니까? '장군 장착 <이름>'으로 명하십시오. (예: 장군 장착 여포)\n"
            f"• 보유 명장: {', '.join(player.get('generals', {}).keys()) or '없음'}",
            [qr("장군"), qr("내정보")], scene="general_summon",
        )
    target = None
    if name in (player.get("generals") or {}):
        target = name
    else:
        compact = "".join(name.split())
        for gname in (player.get("generals") or {}):
            if "".join(gname.split()) == compact:
                target = gname
                break
    if target is None:
        return kakao_text(
            f"❌ '{name}' 장군을 보유하고 있지 않습니다.\n• 보유 명장: {', '.join(player.get('generals', {}).keys()) or '없음'}\n• '장군 소환'으로 명장을 부르십시오.",
            [qr("장군 소환"), qr("장군"), qr("내정보")], scene="general_summon",
        )
    player["active_general"] = target
    g = GENERALS[target]
    res = weapon_resonates(player, target)
    bonus = general_power_bonus(player)
    equiv = general_troop_equiv(player)
    lines = [
        f"👑 [{g['grade']}] {target}을(를) 대표 장군으로 세웠습니다.",
        f"• 전용 스킬: {g['skill']} — {g['skill_desc']}",
        f"• 전속 병기: {g['favored']} ({'공명 ⭐ +15%!' if res else '미공명 — 해당 병기 장착 시 +15%'})",
        f"• 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!) — 영지쟁탈·천하비무에 반영",
        f"• 현재 검: {_weapon_name(player)} +{int(player.get('enhance_level', 0))}강 ({int(player.get('tier', 1))}티어)",
    ]
    return kakao_text("\n".join(lines), [qr("장군"), qr("장군 훈련"), qr("천하비무"), qr("내정보")], scene="general_summon")


def _cmd_general_train(db, player, now, use_gold: bool = False):
    """'장군 훈련'(군량 20석 → +100 XP) · '장군 훈련 골드'(500만 G → +100 XP) — 대표 장군 훈련."""
    gname = active_general_name(player)
    if not gname:
        return kakao_text(
            "👑 훈련할 대표 장군이 없습니다. 먼저 '장군 소환'으로 명장을 부르고 '장군 장착 <이름>'으로 세우십시오.",
            [qr("장군 소환"), qr("장군"), qr("내정보")], scene="general_summon",
        )
    g = GENERALS[gname]
    stars, level, xp = _general_owned_stats(player, gname)
    if level >= GENERAL_LEVEL_MAX:
        return kakao_text(
            f"👑 {gname}은(는) 이미 최고 훈련 Lv.{GENERAL_LEVEL_MAX}입니다. 더 이상 훈련할 수 없습니다.\n"
            f"• 체감 효과: 전투력 +{general_power_bonus(player):,} (병력 +{general_troop_equiv(player)}명 체감!)",
            [qr("장군"), qr("천하비무"), qr("내정보")], scene="general_summon",
        )
    fx = general_effects(gname)
    gain = GENERAL_TRAIN_XP
    if use_gold:
        gain = int(round(GENERAL_TRAIN_XP * (1 + float(fx.get("train_gold_pct", 0) or 0) / 100.0)))
        cost = GENERAL_TRAIN_GOLD_COST
        if _safe_int(player.get("gold", 0), 0) < cost:
            return kakao_text(
                f"💸 자금이 부족합니다 — 장군 훈련 골드에는 {fmt_gold_full(cost)}이 필요합니다. (보유 {fmt_gold_full(player.get('gold', 0))})",
                [qr("출석"), qr("장군 훈련"), qr("장군"), qr("내정보")], scene="general_summon",
            )
        player["gold"] = _safe_int(player.get("gold", 0), 0) - cost
        cost_txt = f"골드 {fmt_gold_full(cost)} 차감"
    else:
        cost = GENERAL_TRAIN_FOOD_COST
        if _safe_int(player.get("food", 0), 0) < cost:
            return kakao_text(
                f"🌾 군량이 부족합니다 — 장군 훈련에는 군량 {cost}석이 필요합니다. (보유 {_safe_int(player.get('food', 0), 0)}석)\n"
                f"• '둔전'으로 군량을 모으거나 '장군 훈련 골드'(500만 G)를 이용하십시오.",
                [qr("둔전"), qr("장군 훈련 골드"), qr("장군"), qr("내정보")], scene="general_summon",
            )
        player["food"] = _safe_int(player.get("food", 0), 0) - cost
        cost_txt = f"군량 {cost}석 차감"
    gained = _general_add_xp(player, gname, gain)
    _, new_lv, new_xp = _general_owned_stats(player, gname)
    need = _general_xp_need(new_lv)
    bonus = general_power_bonus(player)
    equiv = general_troop_equiv(player)
    lv_txt = f" · 🎉 레벨업! Lv.{level} → Lv.{new_lv} (+{gained}레벨 · 능력치 +{int(gained * GENERAL_LEVEL_BONUS * 100)}%)" if gained else ""
    lines = [
        f"🏋️ [{g['grade']}] {gname} 훈련 완료 — +{gain} XP",
        f"• {cost_txt} · Lv.{new_lv}/{GENERAL_LEVEL_MAX} · XP {new_xp}/{need if need else 'MAX'}{lv_txt}",
        f"• 훈련 후 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!)",
        f"• {gname}의 {g['skill']}이(가) 한층 벼려졌습니다.",
    ]
    return kakao_text("\n".join(lines), [qr("장군 훈련"), qr("장군 훈련 골드"), qr("장군"), qr("내정보")], scene="general_summon")


def _grant_tier2_ascension(player: dict) -> str:
    """[v1.8.0 → v2.7.0] 수동 '환생' 보상 — 장군 소환권 +1장 지급 + 1티어 +0강(새 일품검) 초기화. 반환: 새 검 이름.
    2티어 +20강을 달성해도 더 이상 자동 호출되지 않는다(원할 때 '환생' 명령으로만)."""
    player["general_tickets"] = max(0, _safe_int(player.get("general_tickets", 0), 0)) + TIER2_ASCEND_TICKET
    player["tier2_ascensions"] = max(0, _safe_int(player.get("tier2_ascensions", 0), 0)) + 1
    new_weapon = random.choice(WEAPONS_T1)
    player["tier"] = 1
    player["enhance_level"] = 0
    player["weapon"] = new_weapon
    return new_weapon


def _cmd_rebirth(db, player, now):
    """[v2.7.0] '환생' / '각성' / '소환권 교환' — 2티어 +20강이면 직접 입력 시 소환권 +1장 지급 후 1티어 +0강 환생(자동 초기화 없음)."""
    tier = int(player.get("tier", 1) or 1)
    lv = int(player.get("enhance_level", 0) or 0)
    if tier < 2:
        return kakao_text(
            "👑 환생은 2티어 신병기 +20강에 이르러야 가능합니다.\n"
            f"• 현재: {_weapon_name(player)} +{lv}강 ({tier}티어)\n"
            f"• 2티어 +20강을 달성한 뒤 '환생'을 명하시면 장군 소환권 +{TIER2_ASCEND_TICKET}장을 얻고 1티어 +0강으로 환생합니다.",
            [qr("진급"), qr("검강화"), qr("장군"), qr("내정보")], scene="general_summon",
        )
    if lv < MAX_ENHANCE_LEVEL:
        return kakao_text(
            f"👑 아직 2티어 {_weapon_name(player)} +{lv}강입니다. +{MAX_ENHANCE_LEVEL}강에 달성하면 장군 소환권 +{TIER2_ASCEND_TICKET}장과 함께 환생할 수 있습니다.",
            [qr("검강화"), qr("내정보")], scene="general_summon",
        )
    old_weapon = _weapon_name(player)
    new_weapon = _grant_tier2_ascension(player)
    intro = (
        f"👑 환생 완료! 2티어 {old_weapon} +{MAX_ENHANCE_LEVEL}강 → 1티어 {new_weapon} +0강\n"
        f"· 장군 소환권 +{TIER2_ASCEND_TICKET}장 획득 (보유 {player['general_tickets']}장)\n"
        f"· 누적 환생: {player['tier2_ascensions']}회"
    )
    desc = f"장군 소환권 {player['general_tickets']}장 보유 — '장군 소환'으로 천하의 명장을 부르십시오. 새 검: {new_weapon} +0강 (1티어)"
    return kakao_card(
        title=f"👑 환생 완료! 소환권 +{TIER2_ASCEND_TICKET}장",
        description=desc[:230],
        image_url=scene_image_url("general_summon"),
        intro_text=intro,
        buttons=[btn("장군 소환", "장군 소환"), btn("내정보", "내정보")],
        quick_replies=[qr("장군 소환"), qr("장군"), qr("검강화"), qr("내정보")],
    )


# ── ⚔️ 천하비무 — 사선 검무 대결 (카톡 + /전장 공용 서버 로직) ────────────────
DUEL_CUE_TEMPLATES = {
    "강격": [
        "{n}이(가) 대도를 뒤로 크게 젖히며 숨을 고릅니다…",
        "{n}의 어깨에 힘이 잔뜩 들어가고 검이 무겁게 가라앉습니다…",
    ],
    "방비": [
        "{n}이(가) 칼끝을 비스듬히 세워 방진을 굳힙니다…",
        "{n}이(가) 발을 굳게 딛고 칼을 세워 막아설 채비를 합니다…",
    ],
    "속격": [
        "{n}이(가) 몸을 낮춰 발을 빼며 틈을 노립니다…",
        "{n}의 신형이 흐려지며 발끝이 미끄러집니다…",
    ],
    "필살기": [
        "⚠️ {n}의 검이 붉게 끓어오릅니다! 필살기 경계!",
        "⚠️ {n}의 주위로 검기가 소용돌이칩니다 — 필살기입니다!",
    ],
}


def _duel_ensure_day(player: dict, now: int) -> None:
    """[v1.8.2] KST 자정 리셋 — 유저 대결(PvP 10회)과 연습 수련(20회)을 따로 집계한다."""
    today = kst_date_str(now)
    if player.get("duel_date") != today:
        player["duel_date"] = today
        player["duel_count"] = 0
    if player.get("duel_ai_daily_date") != today:
        player["duel_ai_daily_date"] = today
        player["duel_ai_daily_count"] = 0


def _duel_boss_tickets_today(player: dict, today: str) -> int:
    """[v1.9.1] 오늘 연습 수련 여포 격파로 받은 파괴방지권 수 (0~3장).
    v1.9.1 이전 세이브 호환: duel_boss_ticket_date == today 인데 duel_boss_tickets_today 가 없거나 0이면
    이미 오늘 첫 승 확정 1장을 받은 것으로 간주해 1을 돌려준다 (확정 1장 중복 방지)."""
    if player.get("duel_boss_ticket_date") != today:
        return 0
    cnt = _safe_int(player.get("duel_boss_tickets_today"), 0)
    if cnt <= 0:
        cnt = 1
    return max(0, min(DUEL_AI_DAILY_TICKET_CAP, cnt))


def duel_remaining(player: dict, now: int) -> int:
    """[v1.8.2] 오늘 남은 유저 대결(PvP) 횟수 — 하루 10회, 시즌 랭킹 반영."""
    today = kst_date_str(now)
    used = _safe_int(player.get("duel_count", 0), 0) if player.get("duel_date") == today else 0
    return max(0, DAILY_DUEL_LIMIT - used)


def duel_ai_remaining(player: dict, now: int) -> int:
    """[v1.8.2] 오늘 남은 연습 수련 횟수 — PvP 10회와 별도로 하루 20회 (시즌 랭킹 미반영)."""
    today = kst_date_str(now)
    used = _safe_int(player.get("duel_ai_daily_count", 0), 0) if player.get("duel_ai_daily_date") == today else 0
    return max(0, DUEL_AI_DAILY_LIMIT - used)


def _duel_season_reset_check(player: dict, now: int) -> None:
    cur = kst_duel_season_info(now)[0]
    if player.get("duel_season_key") != cur:
        player["duel_season_key"] = cur
        player["duel_season_score"] = 0
        player["duel_season_plays"] = 0
        player["duel_streak"] = 0
        player["duel_rating"] = DUEL_RATING_START
        player["duel_peak_rating"] = DUEL_RATING_START
        player["duel_claimed_ranks"] = []
        player["duel_upsets"] = 0
        player["general_duel_stats"] = {}


def _duel_add_season_score(player: dict, pts: int, now: int) -> None:
    _duel_season_reset_check(player, now)
    player["duel_season_score"] = max(0, _safe_int(player.get("duel_season_score", 0), 0)) + max(0, int(pts))


def _duel_weapon_skill(weapon: str, tier: int, enhance: int = 0) -> dict:
    """천하비무용 무기 스킬 상세 — 강화 단계·티어에 따라 위력이 커진다(weapon_skill_scale)."""
    info = weapon_skill_info(weapon, tier)
    base = info.get("base", "")
    sk = WEAPON_SKILLS.get(base, {})
    is_t2 = bool(info.get("is_t2"))
    scale, badge = weapon_skill_scale(enhance, 2 if is_t2 else 1)
    cap = WEAPON_SKILL_POTENCY_CAP

    def _sc(v):
        return round(float(v) * scale, 2)

    ignore_def = min(cap, _sc(sk.get("ignore_def_pct", 0))) if base == "청룡언월도" else 0
    t2_crit_dmg = sk.get("t2_crit_dmg_pct", 0) if (base == "청룡언월도" and is_t2) else 0
    proc_base = (sk.get("t2_proc_pct") if is_t2 else sk.get("proc_pct", 0)) if base == "장팔사모" else 0
    proc_pct = min(cap, _sc(proc_base)) if proc_base else 0
    extra_pct = _sc(sk.get("extra_pct", 0)) if base == "장팔사모" else 0
    clash_pct = _sc(sk.get("clash_pct", 0)) if base == "방천화극" else 0
    flame_base = (sk.get("t2_flame_bonus") if is_t2 else sk.get("flame_bonus", 0)) if base == "방천화극" else 0
    flame_bonus = _sc(flame_base) if flame_base else 0
    counter_pct = _sc(sk.get("counter_pct", 0)) if base == "철척사모" else 0
    qi_base = (sk.get("t2_qi_proc_pct") if is_t2 else sk.get("qi_proc_pct", 0)) if base == "철척사모" else 0
    qi_proc_pct = min(cap, _sc(qi_base)) if qi_base else 0
    seal_base = (sk.get("t2_seal_proc_pct") if is_t2 else sk.get("seal_proc_pct", 0)) if base == "삼첨도" else 0
    seal_proc_pct = min(cap, _sc(seal_base)) if seal_base else 0
    ult_base = (sk.get("t2_ult_pct") if is_t2 else sk.get("ult_pct", 0)) if base == "삼첨도" else 0
    ult_pct = _sc(ult_base) if ult_base else 0
    return {
        "base": base, "skill": info.get("skill_name", ""), "color": info.get("color", "#94a3b8"),
        "desc": info.get("desc", ""), "is_t2": is_t2, "scale": scale, "badge": badge,
        "scale_label": f"[{badge} ×{scale:g}]",
        "ignore_def_pct": ignore_def, "t2_crit_dmg_pct": t2_crit_dmg,
        "proc_pct": proc_pct, "extra_pct": extra_pct,
        "clash_pct": clash_pct, "flame_bonus": flame_bonus,
        "counter_pct": counter_pct, "qi_proc_pct": qi_proc_pct,
        "seal_proc_pct": seal_proc_pct, "ult_pct": ult_pct,
    }


def duel_sword_contribution(player: dict) -> dict:
    """[v1.8.0] 천하비무 검 기여도 — 강화 1단계당 ATK+12(2티어+18)·DEF+4(+6)·HP+18(+28)·CRIT+0.5%p(+0.7%p), 2티어 검 기본 ×1.45."""
    lv = max(0, min(MAX_ENHANCE_LEVEL, _safe_int(player.get("enhance_level", 0), 0)))
    tier = 2 if _safe_int(player.get("tier", 1), 1) >= 2 else 1
    tmult = DUEL_SWORD_T2_BLADE_MULT if tier >= 2 else 1.0
    if tier >= 2:
        atk = (40 + lv * DUEL_SWORD_ATK_PER_LV_T2) * tmult
        df = (20 + lv * DUEL_SWORD_DEF_PER_LV_T2) * tmult
        hp = (120 + lv * DUEL_SWORD_HP_PER_LV_T2) * tmult
        crit = lv * DUEL_SWORD_CRIT_PER_LV_T2
    else:
        atk = (40 + lv * DUEL_SWORD_ATK_PER_LV) * tmult
        df = (20 + lv * DUEL_SWORD_DEF_PER_LV) * tmult
        hp = (120 + lv * DUEL_SWORD_HP_PER_LV) * tmult
        crit = lv * DUEL_SWORD_CRIT_PER_LV
    return {"atk": round(atk, 2), "def": round(df, 2), "hp": int(round(hp)), "crit": round(crit, 2),
            "tier": tier, "enhance": lv}


def duel_player_stats(player: dict) -> dict:
    """플레이어의 천하비무 전투 능력치 — 검 강화(+티어)×무기 스킬 + 대표 장군(등급·레벨·돌파·공명·전용 스킬)
    [v2.7.0] + 보유 중첩 장군 각 20%(hp/atk/def·power·troop_equiv) — 대표 장군 1명만 있으면 기존과 100% 동일."""
    lv = max(0, min(MAX_ENHANCE_LEVEL, _safe_int(player.get("enhance_level", 0), 0)))
    tier = 2 if _safe_int(player.get("tier", 1), 1) >= 2 else 1
    weapon = _weapon_name(player)
    wsk = _duel_weapon_skill(weapon, tier, lv)
    sword = duel_sword_contribution(player)
    gname = active_general_name(player)
    if gname:
        g = GENERALS[gname]
        info = GENERAL_GRADE_INFO[g["grade"]]
        stars, glv, _xp = _general_owned_stats(player, gname)
        mult = (1.0 + (glv - 1) * GENERAL_LEVEL_BONUS) * (1.0 + stars * GENERAL_STAR_BONUS)
        res = weapon_resonates(player, gname)
        if res:
            mult *= GENERAL_RESONANCE_MULT
        fx = general_effects(gname)
        # 대표 장군 100% (atk_pct/def_pct 버프는 대표 장군 계산분에만) → 그 뒤에 보유 중첩 20%를 더한다
        atk = info["atk"] * mult + sword["atk"]
        df = info["def"] * mult + sword["def"]
        if fx.get("def_pct"):
            df *= 1.0 + float(fx["def_pct"]) / 100.0
        if fx.get("atk_pct"):
            atk *= 1.0 + float(fx["atk_pct"]) / 100.0
        reserve = general_reserve_duel_bonus(player)
        hp = int(round(info["hp"] * mult + reserve["hp"])) + sword["hp"]
        atk = atk + reserve["atk"]
        df = df + reserve["def"]
        crit = DUEL_BASE_CRIT + float(fx.get("crit_pct", 0) or 0) + sword["crit"] + (GENERAL_RESONANCE_CRIT if res else 0.0)
        crit_dmg = 0.6 + float(fx.get("crit_dmg_pct", 0) or 0) / 100.0 + float(wsk.get("t2_crit_dmg_pct", 0) or 0) / 100.0
        return {
            "name": str(player.get("name", "무명")), "general": gname, "grade": g["grade"],
            "stars": stars, "level": glv, "weapon": weapon, "tier": tier, "enhance": lv,
            "resonance": res, "hp": int(hp), "atk": round(atk, 2), "def": round(df, 2),
            "crit": round(crit, 2), "crit_dmg": crit_dmg,
            "fx": dict(fx), "skill": g["skill"], "color": info["color"],
            "weapon_skill": wsk,
            "label": f"[{g['grade']}] {gname} Lv.{glv} +{stars}돌",
            "power": general_power_bonus(player), "troop_equiv": general_troop_equiv(player),
        }
    hp = 700 + sword["hp"]
    atk = 35 + sword["atk"]
    df = 15 + sword["def"]
    return {
        "name": str(player.get("name", "무명")), "general": "", "grade": "", "stars": 0, "level": 0,
        "weapon": weapon, "tier": tier, "enhance": lv, "resonance": False,
        "hp": int(hp), "atk": round(float(atk), 2), "def": round(float(df), 2),
        "crit": round(DUEL_BASE_CRIT + sword["crit"], 2),
        "crit_dmg": 0.6 + float(wsk.get("t2_crit_dmg_pct", 0) or 0) / 100.0,
        "fx": {}, "skill": "", "color": "#94a3b8", "weapon_skill": wsk,
        "label": "무명 도객", "power": 0, "troop_equiv": 0,
    }


def _duel_ai_stats(tier_key: str) -> dict:
    cfg = DUEL_AI_TIERS[tier_key]
    gname = cfg.get("general", "")
    fx = general_effects(gname)
    label = f"[{GENERALS[gname]['grade']}] {gname}" if gname else "무명 도객"
    color = GENERAL_GRADE_INFO[GENERALS[gname]["grade"]]["color"] if gname else "#94a3b8"
    crit = 8.0 + float(fx.get("crit_pct", 0) or 0)
    # 보스 여포는 염제방천화극(2티어) — 화극 파쇄격을 쓴다
    wname = "염제방천화극" if tier_key == "여포" else ""
    wsk = _duel_weapon_skill(wname, 2, int(cfg["sword"])) if wname else _duel_weapon_skill("", 1, 0)
    return {
        "name": cfg["name"], "general": gname,
        "grade": GENERALS[gname]["grade"] if gname else "",
        "stars": int(cfg.get("general_stars", 0) or 0), "level": int(cfg.get("general_level", 0) or 0),
        "weapon": wname or f"{cfg['name']}의 병기", "tier": 2 if tier_key == "여포" else 1, "enhance": int(cfg["sword"]),
        "resonance": False, "hp": int(cfg["hp"]), "atk": float(cfg["atk"]), "def": float(cfg["def"]),
        "crit": crit, "crit_dmg": 0.6, "fx": dict(fx), "skill": GENERALS[gname]["skill"] if gname else "",
        "color": color, "weapon_skill": wsk, "label": label, "power": 0, "troop_equiv": 0,
    }


def _duel_pvp_stats(opp: dict) -> dict:
    st = duel_player_stats(opp)
    st["name"] = str(opp.get("name", "무명"))
    return st


def _duel_cue(name: str, intent: str) -> str:
    tmpl = DUEL_CUE_TEMPLATES.get(intent) or DUEL_CUE_TEMPLATES["강격"]
    idx = int(_rng() * len(tmpl)) % len(tmpl)
    return tmpl[idx].format(n=name).replace("이(가)", _josa(name, "이", "가"))


def _duel_set_enemy_intent(session: dict) -> None:
    if int(session.get("enemy_qi", 0)) >= DUEL_QI_MAX:
        intent = "필살기"
    else:
        intent = DUEL_MOVES[int(_rng() * len(DUEL_MOVES)) % len(DUEL_MOVES)]
    session["enemy_intent"] = intent
    session["enemy_cue"] = _duel_cue(session.get("opp_name", "적장"), intent)


def _duel_active(session) -> bool:
    return isinstance(session, dict) and bool(session.get("opp_name")) and not session.get("finished")


# [v2.2.0] 천하비무 무대 배경 — 연습 티어·유저 대결·실시간 방별로 어울리는 유화 무대를 자동 선택
DUEL_STAGE_INFO = {
    "duel": {"bg": "duel", "label": "달빛 검무장"},
    "duel_yellow": {"bg": "duel_yellow", "label": "황건 토벌전"},
    "duel_hulao": {"bg": "duel_hulao", "label": "호로관 화염 성문"},
    "duel_redcliff": {"bg": "duel_redcliff", "label": "적벽 수군 전선"},
    "duel_imperial": {"bg": "duel_imperial", "label": "낙양 황궁 연무장"},
}
DUEL_STAGE_BY_TIER = {"초급": "duel_yellow", "중급": "duel_hulao", "상급": "duel_redcliff", "여포": "duel_hulao"}


def _duel_stage_info(tier_key: str = "", mode: str = "ai") -> dict:
    """[v2.2.0] 대결 종류 → {duel_bg_key, duel_bg_label}. 유저 대결·실시간 방은 낙양 황궁 연무장."""
    key = "duel"
    if str(mode or "") in ("pvp", "pvp_live") or str(tier_key or "") == "pvp":
        key = "duel_imperial"
    elif str(tier_key or "") in DUEL_STAGE_BY_TIER:
        key = DUEL_STAGE_BY_TIER[str(tier_key)]
    info = DUEL_STAGE_INFO.get(key, DUEL_STAGE_INFO["duel"])
    return {"duel_bg_key": info["bg"], "duel_bg_label": info["label"]}


def _duel_public_session(player: dict) -> dict:
    s = player.get("duel_session")
    if not isinstance(s, dict) or not s.get("opp_name"):
        return {}
    token = s.get("frame_token") or ""
    out = {
        "active": not s.get("finished"),
        "finished": bool(s.get("finished")),
        "result": s.get("result"),
        "mode": s.get("mode", "ai"),
        "ranked": s.get("mode") == "pvp",
        "tier": s.get("tier_key", ""),
        "round": int(s.get("round", 1)),
        "opp_name": s.get("opp_name", ""),
        "opp_label": s.get("enemy_label", "무명 도객"),
        "my_label": s.get("my_label", "무명 도객"),
        "my_name": s.get("my_name", ""),
        "my_general": s.get("my_general", ""),
        "enemy_general": s.get("enemy_general", ""),
        "my_skill": s.get("my_skill", ""),
        "enemy_skill": s.get("enemy_skill", ""),
        "my_weapon": s.get("my_weapon", ""),
        "enemy_weapon": s.get("enemy_weapon", ""),
        "my_ws_label": s.get("my_ws_label", ""),
        "enemy_ws_label": s.get("enemy_ws_label", ""),
        "my_ws_skill": (s.get("my_stats") or {}).get("weapon_skill", {}).get("skill", ""),
        "my_ws_color": (s.get("my_stats") or {}).get("weapon_skill", {}).get("color", "#94a3b8"),
        "enemy_ws_skill": (s.get("enemy_stats") or {}).get("weapon_skill", {}).get("skill", ""),
        "my_color": (s.get("my_stats") or {}).get("color", "#94a3b8"),
        "enemy_color": (s.get("enemy_stats") or {}).get("color", "#94a3b8"),
        "my_enhance": int(s.get("my_enhance", 0)),
        "enemy_enhance": int(s.get("enemy_enhance", 0)),
        "my_resonance": bool(s.get("my_resonance")),
        "cue_kind": (s.get("enemy_intent", "") if not s.get("finished") else ""),
        "my_hp": max(0, int(s.get("my_hp", 0))),
        "my_max_hp": max(1, int(s.get("my_max_hp", 1))),
        "enemy_hp": max(0, int(s.get("enemy_hp", 0))),
        "enemy_max_hp": max(1, int(s.get("enemy_max_hp", 1))),
        "my_qi": int(s.get("my_qi", 0)),
        "enemy_qi": int(s.get("enemy_qi", 0)),
        "enemy_intent": s.get("enemy_intent", ""),
        "enemy_cue": s.get("enemy_cue", ""),
        "reward": s.get("reward") or None,
        "last_event": s.get("last_event") or None,
        "frame_url": f"/img/duel/{token}.jpg" if token else "",
    }
    my_st = s.get("my_stats") or {}
    en_st = s.get("enemy_stats") or {}
    my_rig = _arena_fighter_rig(
        s.get("my_faction", ""), s.get("my_general", ""), my_st.get("grade", ""),
        s.get("my_weapon", ""), my_st.get("tier", 1), s.get("my_enhance", 0),
        name=s.get("my_name", ""), label=s.get("my_label", ""),
        level=my_st.get("level", 0), stars=my_st.get("stars", 0),
        resonance=bool(s.get("my_resonance")), actor_name=s.get("my_name", ""),
    )
    en_rig = _arena_fighter_rig(
        s.get("enemy_faction", ""), s.get("enemy_general", ""), en_st.get("grade", ""),
        s.get("enemy_weapon", ""), en_st.get("tier", 1), s.get("enemy_enhance", 0),
        name=s.get("opp_name", ""), label=s.get("enemy_label", ""),
        level=en_st.get("level", 0), stars=en_st.get("stars", 0),
        resonance=bool(en_st.get("resonance")), actor_name=s.get("opp_name", ""),
    )
    if not s.get("finished"):
        en_rig["cue_kind"] = s.get("enemy_intent", "") or ""
        my_rig["cue_kind"] = "필살기" if int(s.get("my_qi", 0)) >= DUEL_QI_MAX else ""
    out["fighters"] = {"left": my_rig, "right": en_rig}
    stage = _duel_stage_info(s.get("tier_key", ""), s.get("mode", "ai"))
    out["duel_bg_key"] = stage["duel_bg_key"]
    out["duel_bg_label"] = stage["duel_bg_label"]
    return out


def start_duel(db: dict, player: dict, uid: str, now: int, tier_key: str = "", opp_name: str = "") -> tuple:
    """천하비무 시작. tier_key ∈ 초급/중급/상급/여포(보스) 또는 opp_name(유저 이름). 반환: (ok, error|session_view)."""
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    my = duel_player_stats(player)
    mode = "ai"
    enemy = None
    enemy_faction = ""
    pvp_ctx = None
    if opp_name:
        if duel_remaining(player, now) <= 0:
            return False, f"⏳ 오늘의 유저 대결 {DAILY_DUEL_LIMIT}회를 모두 마치셨습니다. (연습 수련은 별도 {DUEL_AI_DAILY_LIMIT}회 가능) 자정(KST)에 다시 검을 들 수 있습니다."
        found = find_player_by_name(db, opp_name, exclude_uid=uid)
        if found is None:
            return False, f"❌ '{opp_name}'이라는 주군을 찾지 못했습니다. '천하비무'로 상대 목록을 확인하십시오."
        ouid, opp = found
        mode = "pvp"
        enemy = _duel_pvp_stats(opp)
        enemy_faction = str(opp.get("faction", "") or "")
        tier_key = "pvp"
        opp_key = ouid
        # [v2.3.0] 비동기 스냅샷 대결 — 도전 시점의 상대 관직 레이팅·등급·장수 기록을 박아 둔다(상대는 변하지 않는다)
        pvp_ctx = _duel_opponent_snapshot(opp, ouid)
    else:
        if tier_key not in DUEL_AI_TIERS:
            return False, "도전할 상대를 고르십시오: '천하비무 초급' · '천하비무 중급' · '천하비무 상급' · '천하비무 여포'"
        if duel_ai_remaining(player, now) <= 0:
            return False, f"⏳ 오늘의 연습 수련 {DUEL_AI_DAILY_LIMIT}회를 모두 마치셨습니다. 자정(KST)에 다시 검을 들 수 있습니다. (유저 대결은 하루 {DAILY_DUEL_LIMIT}회 별도 · 시즌 랭킹 반영)"
        enemy = _duel_ai_stats(tier_key)
        if enemy.get("general") in GENERALS:
            enemy_faction = str(GENERALS[enemy["general"]].get("faction", "") or "")
        opp_key = ""
    my_fx = my.get("fx") or {}
    enemy_fx = enemy.get("fx") or {}
    session = {
        "mode": mode,
        "tier_key": tier_key,
        "opp_uid": opp_key,
        "pvp_ctx": pvp_ctx,
        "my_faction": str(player.get("faction", "") or ""),
        "enemy_faction": enemy_faction,
        "opp_name": enemy["name"],
        "round": 1,
        "my_name": str(player.get("name", "")),
        "my_label": my["label"],
        "my_general": my["general"],
        "my_skill": my["skill"],
        "my_weapon": my["weapon"],
        "my_enhance": my["enhance"],
        "my_ws_label": f"{my['weapon_skill'].get('skill', '')} {my['weapon_skill'].get('scale_label', '')}".strip(),
        "enemy_ws_label": f"{enemy['weapon_skill'].get('skill', '')} {enemy['weapon_skill'].get('scale_label', '')}".strip() if enemy.get("weapon_skill", {}).get("skill") else "",
        "my_resonance": bool(my["resonance"]),
        "enemy_label": enemy["label"],
        "enemy_general": enemy["general"],
        "enemy_skill": enemy["skill"],
        "enemy_weapon": enemy["weapon"],
        "enemy_enhance": enemy["enhance"],
        "my_hp": my["hp"], "my_max_hp": my["hp"], "my_qi": int(my_fx.get("start_qi", 0) or 0),
        "enemy_hp": enemy["hp"], "enemy_max_hp": enemy["hp"], "enemy_qi": 0,
        "my_stats": {k: my[k] for k in ("atk", "def", "crit", "crit_dmg", "fx", "enhance", "tier", "general", "name", "label", "weapon", "resonance", "skill", "color", "weapon_skill")},
        "enemy_stats": {k: enemy[k] for k in ("atk", "def", "crit", "crit_dmg", "fx", "enhance", "tier", "general", "name", "label", "weapon", "resonance", "skill", "color", "weapon_skill")},
        "finished": False, "result": None, "reward": None, "last_event": None,
        "frame_token": "", "started_at": int(now),
    }
    _duel_set_enemy_intent(session)
    player["duel_session"] = session
    if mode == "pvp":
        # [v1.8.2] 유저 대결만 하루 10회 한도와 시즌 출전 수에 반영된다
        player["duel_count"] = _safe_int(player.get("duel_count", 0), 0) + 1
        player["duel_season_plays"] = _safe_int(player.get("duel_season_plays", 0), 0) + 1
    else:
        # 연습 수련은 별도 20회 한도만 소모 — 시즌 랭킹 점수·출전 수는 그대로
        player["duel_ai_daily_count"] = _safe_int(player.get("duel_ai_daily_count", 0), 0) + 1
    token = _store_duel_frame(session, None)
    session["frame_token"] = token
    return True, _duel_public_session(player)


def _duel_guard_value(combatant: dict, hp: int, max_hp: int) -> float:
    """방어력 실효값 (황개의 HP 50% 이하 방어 +20% 반영)."""
    df = float(combatant.get("def", 40))
    fx = combatant.get("fx") or {}
    if fx.get("low_hp_def_pct") and hp * 100.0 <= max_hp * float(fx.get("low_hp_def_threshold", 50)):
        df *= 1.0 + float(fx["low_hp_def_pct"]) / 100.0
    return df


def _duel_damage(attacker: dict, defender: dict, mult: float, ignore_pct: float = 0.0,
                 defender_hp: int = 0, defender_max: int = 1) -> float:
    """기본 대미지 = 배율 × 공격력 × (150 / (실효 방어 + 150))."""
    eff_def = _duel_guard_value(defender, defender_hp, defender_max) * max(0.0, 1.0 - ignore_pct / 100.0)
    return float(mult) * float(attacker.get("atk", 50)) * (150.0 / (eff_def + 150.0))


def _duel_mitigate(defender: dict, dmg: float, defender_hp: int, defender_max: int, is_crit: bool = False) -> float:
    fx = defender.get("fx") or {}
    if fx.get("dmg_taken_pct"):
        dmg *= max(0.2, 1.0 - float(fx["dmg_taken_pct"]) / 100.0)
    if fx.get("low_hp_dmg_taken_pct") and defender_hp * 100.0 <= defender_max * float(fx.get("low_hp_dmg_threshold", 50)):
        dmg *= max(0.2, 1.0 - float(fx["low_hp_dmg_taken_pct"]) / 100.0)
    if is_crit and fx.get("crit_dmg_taken_pct"):
        dmg *= max(0.2, 1.0 - float(fx["crit_dmg_taken_pct"]) / 100.0)
    return max(0.0, dmg)


def _duel_rng_between(lo: float, hi: float) -> float:
    return lo + (hi - lo) * _rng()


def duel_round(player: dict, move: str, now: int, db: dict | None = None) -> tuple:
    """천하비무 1합 진행 (카톡 · /전장 공용). 반환: (ok, error|event).
    무기 스킬(청룡 파천참·흑사 연환돌·화극 파쇄격·뇌정 반격파·태양 삼연광)이 강화 단계 배수대로 발동한다."""
    s = player.get("duel_session")
    if not _duel_active(s):
        return False, "진행 중인 천하비무가 없습니다. '천하비무'로 상대를 고르십시오."
    move = (move or "").strip()
    if move == "검기":
        move = "필살기"
    if move not in ("강격", "방비", "속격", "필살기"):
        return False, "무공은 '강격' · '방비' · '속격' · '필살기' 중에서 고르십시오."
    if move == "필살기" and int(s.get("my_qi", 0)) < DUEL_QI_MAX:
        return False, f"검기가 부족합니다 ({int(s.get('my_qi', 0))}/{DUEL_QI_MAX}) — 강격·방비로 검기를 모으십시오."

    my = dict(s.get("my_stats") or {})
    en = dict(s.get("enemy_stats") or {})
    my_fx = dict(my.get("fx") or {})
    en_fx = dict(en.get("fx") or {})
    my_ws = dict(my.get("weapon_skill") or {})
    en_ws = dict(en.get("weapon_skill") or {})
    round_no = int(s.get("round", 1))
    if my_fx.get("suppress_enemy") and round_no == 1:
        en_fx = {}
    en["fx"] = en_fx

    intent = s.get("enemy_intent", "강격")
    if _rng() * 100.0 < DUEL_TELEGRAPH_RATE:
        en_move = intent
    else:
        if intent == "필살기":
            options = list(DUEL_MOVES)
        else:
            options = [m for m in DUEL_MOVES if m != intent]
        en_move = options[int(_rng() * len(options)) % len(options)]
    if en_move == "필살기" and int(s.get("enemy_qi", 0)) < DUEL_QI_MAX:
        en_move = "강격"

    my_hp = int(s.get("my_hp", 0)); my_max = max(1, int(s.get("my_max_hp", 1)))
    en_hp = int(s.get("enemy_hp", 0)); en_max = max(1, int(s.get("enemy_max_hp", 1)))
    my_qi = int(s.get("my_qi", 0)); en_qi = int(s.get("enemy_qi", 0))

    my_first_strike = bool(my_fx.get("first_strike"))
    my_low_mult = 1.0
    if my_fx.get("low_hp_atk_mult") and my_hp * 100.0 <= my_max * float(my_fx.get("low_hp_atk_threshold", 45)):
        my_low_mult = float(my_fx["low_hp_atk_mult"])
    en_low_mult = 1.0
    if en_fx.get("low_hp_atk_mult") and en_hp * 100.0 <= en_max * float(en_fx.get("low_hp_atk_threshold", 45)):
        en_low_mult = float(en_fx["low_hp_atk_mult"])
    my_basic_pct = float(my_fx.get("basic_atk_pct", 0) or 0)
    en_basic_pct = float(en_fx.get("basic_atk_pct", 0) or 0)

    log = []
    dmg_to_enemy = 0.0
    dmg_to_enemy_extra = 0.0   # 2연타·속격 추가타 등
    dmg_to_me = 0.0
    crit_hit = False
    en_crit = False
    dodge_flag = False
    en_dodge = False
    clash_type = "일반"
    skill_banner = ""
    my_burn = 0
    my_qi_gain = 0
    en_qi_gain = 0
    ws_fx = None
    my_ult = move == "필살기"
    en_ult = en_move == "필살기"
    my_ult_mult = DUEL_ULT_MULT * (1.0 + float(my_fx.get("ult_coeff_pct", 0) or 0) / 100.0)
    en_ult_mult = DUEL_ULT_MULT * (1.0 + float(en_fx.get("ult_coeff_pct", 0) or 0) / 100.0)
    if my_ult:
        my_qi = 0
        my_qi_gain = 0
        skill_banner = ((my_fx and (GENERALS.get(my.get("general", "")) or {}).get("skill")) or "필살검기") + "!"
        if my_ws.get("ult_pct"):
            my_ult_mult *= 1.0 + float(my_ws["ult_pct"]) / 100.0
            ws_fx = {"name": my_ws.get("skill", ""), "color": my_ws.get("color", "#eab308"), "side": "me"}
            log.append(f"🌞 태양 삼연광 — 필살기의 궤적이 태양처럼 타오릅니다! (필살기 피해 +{my_ws['ult_pct']:g}% · {my_ws.get('scale_label', '')})")
    if en_ult:
        en_qi = 0
        en_qi_gain = 0
        if not skill_banner:
            skill_banner = f"{en.get('skill') or '필살검기'}!"
        if en_ws.get("ult_pct"):
            en_ult_mult *= 1.0 + float(en_ws["ult_pct"]) / 100.0

    # ── 태양 삼연광: 이번 합 적 회피 봉쇄 ──
    seal_enemy_dodge = False
    seal_my_dodge = False
    if my_ws.get("seal_proc_pct") and _rng() * 100.0 < float(my_ws["seal_proc_pct"]):
        seal_enemy_dodge = True
        if not ws_fx:
            ws_fx = {"name": my_ws.get("skill", ""), "color": my_ws.get("color", "#eab308"), "side": "me"}
        log.append(f"🌞 {my_ws.get('skill', '태양 삼연광')} 발동 — 적의 그림자가 태양빛에 얼어붙어 회피할 수 없습니다! ({my_ws.get('scale_label', '')})")
    if en_ws.get("seal_proc_pct") and _rng() * 100.0 < float(en_ws["seal_proc_pct"]):
        seal_my_dodge = True
        log.append(f"🌞 {en.get('name', '적')}의 {en_ws.get('skill', '태양 삼연광')} 발동 — 이번 합 주군은 회피할 수 없습니다!")

    def _roll_crit(att: dict) -> bool:
        return _rng() * 100.0 < float(att.get("crit", 0) or 0)

    def _dodge_roll(defender: dict) -> bool:
        fx = defender.get("fx") or {}
        dp = float(fx.get("dodge_pct", 0) or 0)
        if dp <= 0:
            return False
        return _rng() * 100.0 < dp

    def _apply_hit(att: dict, deff: dict, raw: float, is_crit: bool, deff_hp: int, deff_max: int,
                   label: str, is_ult: bool = False, no_dodge: bool = False) -> tuple:
        """(실제 대미지, 회피 여부) — 회피·감소·치명 생존(주태) 판정 포함."""
        nonlocal skill_banner
        if not is_ult and not no_dodge and _dodge_roll(deff):
            log.append(f"💨 {label} — {deff.get('name', '적')}{_josa(deff.get('name', '적'), '이', '가')} 몸을 비틀어 피했습니다! (회피!)")
            return 0.0, True
        final = _duel_mitigate(deff, raw, deff_hp, deff_max, is_crit)
        final = int(round(final))
        dfx = deff.get("fx") or {}
        if deff_hp - final <= 0 and dfx.get("crit_survive") and is_crit:
            final = max(0, deff_hp - 1)
            log.append(f"🔥 {deff.get('name', '적')}의 「불굴의 상흔」 발동 — 치명타를 버텨내고 1의 체력으로 서 있습니다!")
        return float(final), False

    # ── 같은 무공 → 칼날 격돌 ──
    if move == en_move and move in DUEL_MOVES:
        clash_type = "격돌"
        my_clash_mult = 1.0 + float(my_ws.get("clash_pct", 0) or 0) / 100.0
        en_clash_mult = 1.0 + float(en_ws.get("clash_pct", 0) or 0) / 100.0
        my_pow = (float(my.get("atk", 50)) + float(my.get("enhance", 0)) * 6.0 + (15.0 if my_first_strike else 0.0) + float(my_fx.get("clash_bonus", 0) or 0)) * my_clash_mult
        en_pow = (float(en.get("atk", 50)) + float(en.get("enhance", 0)) * 6.0 + float(en_fx.get("clash_bonus", 0) or 0)) * en_clash_mult
        my_pow *= _duel_rng_between(0.9, 1.1)
        en_pow *= _duel_rng_between(0.9, 1.1)
        log.append(f"⚔️ 칼날 격돌! 양측의 {move}{_josa(move, '이', '가')} 정면에서 맞부딪칩니다 — 금속성이 사방으로 튀습니다!")
        if my_ws.get("clash_pct"):
            ws_fx = ws_fx or {"name": my_ws.get("skill", ""), "color": my_ws.get("color", "#ef4444"), "side": "me"}
            log.append(f"🔥 {my_ws.get('skill', '화극 파쇄격')} — 격돌 위력 +{my_ws['clash_pct']:g}%! ({my_ws.get('scale_label', '')})")
        if en_ws.get("clash_pct") and not my_ws.get("clash_pct"):
            log.append(f"🔥 {en.get('name', '적')}의 {en_ws.get('skill', '화극 파쇄격')} — 격돌 위력이 강화되어 있습니다!")
        if abs(my_pow - en_pow) <= max(1.0, (my_pow + en_pow) * 0.02):
            dmg_to_enemy = float(int(round(_duel_damage(my, en, DUEL_CLASH_CHIP * 0.5, 0, en_hp, en_max))))
            dmg_to_me = float(int(round(_duel_damage(en, my, DUEL_CLASH_CHIP * 0.5, 0, my_hp, my_max))))
            log.append("🔥 팽팽한 힘겨루기 끝에 양측이 동시에 뒤로 밀려납니다!")
        elif my_pow >= en_pow:
            dmg_to_enemy = float(int(round(_duel_damage(my, en, DUEL_CLASH_CHIP, 0, en_hp, en_max))))
            log.append(f"💥 {my.get('name', '주군')}{_josa(my.get('name', '주군'), '이', '가')} 격돌에서 밀어붙여 {en.get('name', '적')}{_josa(en.get('name', '적'), '을', '를')} 뒤로 밀어냈습니다! (-{int(dmg_to_enemy)})")
        else:
            dmg_to_me = float(int(round(_duel_mitigate(my, _duel_damage(en, my, DUEL_CLASH_CHIP, 0, my_hp, my_max), my_hp, my_max, False))))
            log.append(f"💥 {en.get('name', '적')}의 격돌이 무거워 {my.get('name', '주군')}{_josa(my.get('name', '주군'), '이', '가')} 뒤로 밀렸습니다! (-{int(dmg_to_me)})")
        if move == "강격":
            my_qi_gain = 1; en_qi_gain = 1
        elif move == "방비":
            my_qi_gain = 1 + int(my_fx.get("guard_extra_qi", 0) or 0)
            en_qi_gain = 1 + int(en_fx.get("guard_extra_qi", 0) or 0)

    # ── 필살기 ──
    elif my_ult or en_ult:
        my_ignore = min(100.0, 40.0 + float(my_fx.get("ignore_def_pct", 0) or 0))
        en_ignore = min(100.0, 40.0 + float(en_fx.get("ignore_def_pct", 0) or 0))
        if my_ult and en_ult:
            clash_type = "필살기 격돌"
            log.append(f"🌋 필살기 격돌! {skill_banner} 양측의 필살기가 충돌해 하늘이 갈라집니다!")
            if my_pow_ult(my, my_ult_mult) >= my_pow_ult(en, en_ult_mult):
                dmg_to_enemy = _duel_damage(my, en, my_ult_mult * 0.7, my_ignore, en_hp, en_max) * my_low_mult
                dmg_to_me = _duel_damage(en, my, en_ult_mult * 0.3, en_ignore, my_hp, my_max)
            else:
                dmg_to_me = _duel_damage(en, my, en_ult_mult * 0.7, en_ignore, my_hp, my_max)
                dmg_to_enemy = _duel_damage(my, en, my_ult_mult * 0.3, my_ignore, en_hp, en_max) * my_low_mult
            dmg_to_enemy = float(int(round(dmg_to_enemy)))
            dmg_to_me = float(int(round(_duel_mitigate(my, dmg_to_me, my_hp, my_max, False))))
            log.append(f"🌀 {my.get('name', '주군')}의 {skill_banner}이(가) 적을 가릅니다! (-{int(dmg_to_enemy)})")
            log.append(f"🌀 {en.get('name', '적')}의 {(en.get('skill') or '필살기')}에 주군이 밀립니다! (-{int(dmg_to_me)})")
        elif my_ult:
            clash_type = "필살기"
            raw = _duel_damage(my, en, my_ult_mult, my_ignore, en_hp, en_max) * my_low_mult * (1.0 + my_basic_pct / 100.0)
            if round_no == 1 and my_fx.get("first_clash_mult"):
                raw *= float(my_fx["first_clash_mult"])
            if en_move == "방비":
                raw *= 0.6
                log.append(f"🛡️ {en.get('name', '적')}{_josa(en.get('name', '적'), '이', '가')} 방비로 필살기를 받아냈지만 충격을 다 흘리지 못합니다!")
            if _roll_crit(my):
                crit_hit = True
                raw *= 1.0 + float(my.get("crit_dmg", 0.6) or 0.6)
            dealt, _dodged = _apply_hit(my, en, raw, crit_hit, en_hp, en_max, f"{skill_banner or '필살기'}", is_ult=True)
            dmg_to_enemy = dealt
            if crit_hit:
                log.append(f"✨ 치명타! {skill_banner}")
            log.append(f"🌀 {my.get('name', '주군')}의 {skill_banner or '필살기'} 작렬! {en.get('name', '적')}에게 -{int(dmg_to_enemy)}의 강타!")
            if my_fx.get("burn_pct"):
                my_burn = int(round(en_max * float(my_fx["burn_pct"]) / 100.0))
                log.append(f"🔥 적벽화검의 화상이 적을 태웁니다! 추가 피해 -{my_burn}")
        else:
            clash_type = "필살기"
            raw = _duel_damage(en, my, en_ult_mult, en_ignore, my_hp, my_max) * (1.0 + en_basic_pct / 100.0)
            if round_no == 1 and en_fx.get("first_clash_mult"):
                raw *= float(en_fx["first_clash_mult"])
            if move == "방비":
                raw *= 0.6
                log.append("🛡️ 주군이 방비로 적의 필살기를 받아냈지만 충격이 밀려옵니다!")
            if _roll_crit(en):
                en_crit = True
                raw *= 1.0 + float(en.get("crit_dmg", 0.6) or 0.6)
            dealt, _dodged = _apply_hit(en, my, raw, en_crit, my_hp, my_max, f"{skill_banner or '필살기'}", is_ult=True)
            dmg_to_me = dealt
            if en_crit:
                log.append("✨ 적의 치명타!")
            log.append(f"🌀 {en.get('name', '적')}의 {skill_banner or '필살기'} 작렬! 주군에게 -{int(dmg_to_me)}의 강타!")
            if en_fx.get("burn_pct"):
                my_burn_extra = int(round(my_max * float(en_fx["burn_pct"]) / 100.0))
                dmg_to_me += my_burn_extra
                log.append(f"🔥 적의 화상이 타오릅니다! 추가 피해 -{my_burn_extra}")
        if move == "방비":
            my_qi_gain = 1 + int(my_fx.get("guard_extra_qi", 0) or 0)
        if en_move == "방비":
            en_qi_gain = 1 + int(en_fx.get("guard_extra_qi", 0) or 0)

    # ── 강격 vs 방비 (방비 파쇄!) ──
    elif (move == "강격" and en_move == "방비") or (move == "방비" and en_move == "강격"):
        clash_type = "파쇄"
        attacker_is_me = move == "강격"
        att = my if attacker_is_me else en
        deff = en if attacker_is_me else my
        att_fx = my_fx if attacker_is_me else en_fx
        att_ws = my_ws if attacker_is_me else en_ws
        deff_hp = en_hp if attacker_is_me else my_hp
        deff_max = en_max if attacker_is_me else my_max
        heavy_mult = DUEL_MOVE_DAMAGE["강격"] * DUEL_GUARD_BREAK
        heavy_mult *= 1.0 + (float(att_fx.get("heavy_pct", 0) or 0) + float(att_fx.get("basic_atk_pct", 0) or 0)) / 100.0
        heavy_mult *= my_low_mult if attacker_is_me else en_low_mult
        if round_no == 1 and att_fx.get("first_clash_mult"):
            heavy_mult *= float(att_fx["first_clash_mult"])
        ignore = float(att_fx.get("ignore_def_pct", 0) or 0)
        if att_ws.get("ignore_def_pct"):
            ignore = min(100.0, ignore + float(att_ws["ignore_def_pct"]))
            if attacker_is_me:
                ws_fx = ws_fx or {"name": att_ws.get("skill", ""), "color": att_ws.get("color", "#22d3ee"), "side": "me"}
                log.append(f"🐉 {att_ws.get('skill', '청룡 파천참')} — 강격이 적 방어의 {att_ws['ignore_def_pct']:g}%를 꿰뚫습니다! ({att_ws.get('scale_label', '')})")
            else:
                log.append(f"🐉 {en.get('name', '적')}의 {att_ws.get('skill', '청룡 파천참')} — 강격이 방어를 꿰뚫습니다!")
        raw = _duel_damage(att, deff, heavy_mult, ignore, deff_hp, deff_max)
        crit_ok = _roll_crit(att)
        if crit_ok:
            raw *= 1.0 + float(att.get("crit_dmg", 0.6) or 0.6)
        dealt, _dodged = _apply_hit(att, deff, raw, crit_ok, deff_hp, deff_max, "강격")
        if crit_ok:
            skill_banner = skill_banner or "치명타!"
        flame = float(att_ws.get("flame_bonus", 0) or 0)
        if flame:
            dealt += flame
            if attacker_is_me:
                ws_fx = ws_fx or {"name": att_ws.get("skill", ""), "color": att_ws.get("color", "#ef4444"), "side": "me"}
                log.append(f"🔥 {att_ws.get('skill', '화극 파쇄격')} — 방비를 부순 화염이 추가 피해 +{int(flame)}를 입힙니다! ({att_ws.get('scale_label', '')})")
            else:
                log.append(f"🔥 {en.get('name', '적')}의 {att_ws.get('skill', '화극 파쇄격')} — 화염 추가 피해 +{int(flame)}!")
        if attacker_is_me:
            crit_hit = crit_ok
            dmg_to_enemy = dealt
            log.append(f"🪓 방비 파쇄!! 주군의 강격이 적의 방진을 정면으로 부숩니다! -{int(dmg_to_enemy)}")
            if crit_hit:
                log.append("✨ 치명타!")
            my_qi_gain = 1
            en_qi_gain = 1 + int(en_fx.get("guard_extra_qi", 0) or 0)
        else:
            en_crit = crit_ok
            dmg_to_me = dealt
            log.append(f"🪓 방비 파쇄!! {en.get('name', '적')}의 강격이 주군의 방진을 부숩니다! -{int(dmg_to_me)}")
            if en_crit:
                log.append("✨ 적의 치명타!")
            en_qi_gain = 1
            my_qi_gain = 1 + int(my_fx.get("guard_extra_qi", 0) or 0)

    # ── 속격 vs 강격 (선수 필중!) ──
    elif (move == "속격" and en_move == "강격") or (move == "강격" and en_move == "속격"):
        clash_type = "선수"
        quick_is_me = move == "속격"
        att = my if quick_is_me else en
        deff = en if quick_is_me else my
        att_fx = my_fx if quick_is_me else en_fx
        att_ws = my_ws if quick_is_me else en_ws
        deff_hp = en_hp if quick_is_me else my_hp
        deff_max = en_max if quick_is_me else my_max
        quick_mult = DUEL_MOVE_DAMAGE["속격"] * 1.3
        quick_mult *= 1.0 + (float(att_fx.get("quick_pct", 0) or 0) + float(att_fx.get("basic_atk_pct", 0) or 0)) / 100.0
        quick_mult *= my_low_mult if quick_is_me else en_low_mult
        ignore = float(att_fx.get("ignore_def_pct", 0) or 0)
        raw = _duel_damage(att, deff, quick_mult, ignore, deff_hp, deff_max)
        crit_ok = _roll_crit(att)
        if crit_ok:
            raw *= 1.0 + float(att.get("crit_dmg", 0.6) or 0.6)
        no_dodge = seal_enemy_dodge if quick_is_me else seal_my_dodge
        dealt, dodged = _apply_hit(att, deff, raw, crit_ok, deff_hp, deff_max, "속격", no_dodge=no_dodge)
        if dodged:
            if quick_is_me:
                en_dodge = True
            else:
                dodge_flag = True
        # 흑사 연환돌 — 속격 명중 시 확률적 꿰뚫는 추가 타격
        proc = 0.0
        if dealt > 0 and att_ws.get("proc_pct") and _rng() * 100.0 < float(att_ws["proc_pct"]):
            proc = round(dealt * float(att_ws.get("extra_pct", 30)) / 100.0)
            if quick_is_me:
                dmg_to_enemy_extra += proc
                ws_fx = ws_fx or {"name": att_ws.get("skill", ""), "color": att_ws.get("color", "#a855f7"), "side": "me"}
                log.append(f"🟣 {att_ws.get('skill', '흑사 연환돌')} 발동! 흑사가 적을 한 번 더 꿰뚫습니다! (+{int(proc)} · {att_ws.get('scale_label', '')})")
            else:
                dmg_to_me += proc
                log.append(f"🟣 {en.get('name', '적')}의 {att_ws.get('skill', '흑사 연환돌')} 발동! 추가 피해 +{int(proc)}")
        if crit_ok:
            skill_banner = skill_banner or "치명타!"
        if quick_is_me:
            crit_hit = crit_ok
            dmg_to_enemy += dealt
            log.append(f"⚡ 선수 필중! 주군의 속격이 강격의 허점을 찔러 꿰뚫습니다! -{int(dealt)}")
            if crit_ok:
                log.append("✨ 치명타!")
        else:
            en_crit = crit_ok
            dmg_to_me += dealt
            log.append(f"⚡ 선수 필중! {en.get('name', '적')}의 속격이 강격의 허점을 찔러 꿰뚫습니다! -{int(dealt)}")
            if crit_ok:
                log.append("✨ 적의 치명타!")

    # ── 속격 vs 방비 (반격!) ──
    elif (move == "속격" and en_move == "방비") or (move == "방비" and en_move == "속격"):
        clash_type = "반격"
        quick_is_me = move == "속격"
        att = my if quick_is_me else en
        guarder = en if quick_is_me else my
        att_fx = my_fx if quick_is_me else en_fx
        att_ws = my_ws if quick_is_me else en_ws
        guard_ws = en_ws if quick_is_me else my_ws
        deff_hp = en_hp if quick_is_me else my_hp
        deff_max = en_max if quick_is_me else my_max
        quick_mult = DUEL_MOVE_DAMAGE["속격"] * 0.4 * (1.0 + (float(att_fx.get("quick_pct", 0) or 0)) / 100.0)
        raw = _duel_damage(att, guarder, quick_mult, 0, deff_hp, deff_max)
        no_dodge = seal_enemy_dodge if quick_is_me else seal_my_dodge
        dealt, dodged = _apply_hit(att, guarder, raw, False, deff_hp, deff_max, "속격", no_dodge=no_dodge)
        if quick_is_me:
            dmg_to_enemy += dealt
        else:
            dmg_to_me += dealt
        # 흑사 연환돌 (속격이 방비에 막혔어도 명중하면 발동)
        if dealt > 0 and att_ws.get("proc_pct") and _rng() * 100.0 < float(att_ws["proc_pct"]):
            proc = round(dealt * float(att_ws.get("extra_pct", 30)) / 100.0)
            if quick_is_me:
                dmg_to_enemy_extra += proc
                ws_fx = ws_fx or {"name": att_ws.get("skill", ""), "color": att_ws.get("color", "#a855f7"), "side": "me"}
                log.append(f"🟣 {att_ws.get('skill', '흑사 연환돌')} 발동! (+{int(proc)} · {att_ws.get('scale_label', '')})")
            else:
                dmg_to_me += proc
                log.append(f"🟣 {en.get('name', '적')}의 {att_ws.get('skill', '흑사 연환돌')} 발동! (+{int(proc)})")
        # 반격 — 뇌정 반격파(철척사모)는 반격 위력 +392%대신 +counter_pct% 및 확률 검기 +1
        counter_mult = DUEL_COUNTER_MULT * (1.0 + float(guarder.get("fx", {}).get("guard_counter_pct", 0) or 0) / 100.0)
        if guard_ws.get("counter_pct"):
            counter_mult *= 1.0 + float(guard_ws["counter_pct"]) / 100.0
        counter_raw = _duel_damage(guarder, att, counter_mult, float((guarder.get("fx") or {}).get("ignore_def_pct", 0) or 0))
        counter_dmg = float(int(round(counter_raw)))
        if quick_is_me:
            counter_dmg = float(int(round(_duel_mitigate(my, counter_dmg, my_hp, my_max, False))))
            dmg_to_me += counter_dmg
            log.append(f"🛡️ 반격! 적이 방비로 속격을 흘려내고 역으로 베어냅니다! (내 피해 -{int(counter_dmg)})")
        else:
            counter_dmg = float(int(round(_duel_mitigate(en, counter_dmg, en_hp, en_max, False))))
            dmg_to_enemy += counter_dmg
            log.append(f"🛡️ 반격! 주군이 방비로 적의 속격을 흘려내고 역으로 베어냅니다! (적 피해 -{int(counter_dmg)})")
        if guard_ws.get("counter_pct"):
            if quick_is_me:
                log.append(f"⚡ {en.get('name', '적')}의 {guard_ws.get('skill', '뇌정 반격파')} — 반격이 번개처럼 내리칩니다!")
            else:
                ws_fx = ws_fx or {"name": guard_ws.get("skill", ""), "color": guard_ws.get("color", "#f97316"), "side": "me"}
                log.append(f"⚡ {guard_ws.get('skill', '뇌정 반격파')} — 반격 위력 +{guard_ws['counter_pct']:g}%! ({guard_ws.get('scale_label', '')})")
        if guard_ws.get("qi_proc_pct") and _rng() * 100.0 < float(guard_ws["qi_proc_pct"]):
            if quick_is_me:
                en_qi_gain += 1
                log.append(f"⚡ {en.get('name', '적')}의 검기에 뇌전이 스칩니다 (검기 +1 추가)")
            else:
                my_qi_gain += 1
                ws_fx = ws_fx or {"name": guard_ws.get("skill", ""), "color": guard_ws.get("color", "#f97316"), "side": "me"}
                log.append(f"⚡ {guard_ws.get('skill', '뇌정 반격파')} — 뇌전이 검기에 번져 검기 +1 추가!")
        if move == "방비":
            my_qi_gain += 1 + int(my_fx.get("guard_extra_qi", 0) or 0)
        if en_move == "방비":
            en_qi_gain += 1 + int(en_fx.get("guard_extra_qi", 0) or 0)

    # ── 안전망: 그 외 단독 공격 ──
    else:
        att_is_me = move in ("강격", "속격")
        att = my if att_is_me else en
        deff = en if att_is_me else my
        att_fx = my_fx if att_is_me else en_fx
        att_ws = my_ws if att_is_me else en_ws
        mult = DUEL_MOVE_DAMAGE.get(move, 1.0) if att_is_me else DUEL_MOVE_DAMAGE.get(en_move, 1.0)
        ignore = float(att_fx.get("ignore_def_pct", 0) or 0)
        raw = _duel_damage(att, deff, mult, ignore, en_hp if att_is_me else my_hp, en_max if att_is_me else my_max)
        no_dodge = seal_enemy_dodge if att_is_me else seal_my_dodge
        dealt, _dodged = _apply_hit(att, deff, raw, False, en_hp if att_is_me else my_hp, en_max if att_is_me else my_max, str(move), no_dodge=no_dodge)
        if att_is_me:
            dmg_to_enemy += dealt
            if move == "강격":
                my_qi_gain += 1
            log.append(f"⚔️ 주군의 {move}이(가) 적을 베어냅니다! -{int(dealt)}")
        else:
            dmg_to_me += dealt
            if en_move == "강격":
                en_qi_gain += 1
            log.append(f"⚔️ {en.get('name', '적')}의 {en_move}이(가) 주군을 베어냅니다! -{int(dealt)}")

    # ── 태사자 '쌍극연격' — 일반 공격(강격·속격) 30% 확률 2연타 ──
    if move in ("강격", "속격") and my_fx.get("double_hit_chance") and dmg_to_enemy > 0 and clash_type in ("일반", "선수", "파쇄", "격돌"):
        if _rng() * 100.0 < float(my_fx["double_hit_chance"]):
            extra = round(dmg_to_enemy * 0.6)
            dmg_to_enemy_extra += extra
            log.append(f"🌀 쌍극연격! 이어지는 두 번째 칼날이 적을 다시 후립니다! (-{int(extra)})")
    if en_move in ("강격", "속격") and en_fx.get("double_hit_chance") and dmg_to_me > 0 and clash_type in ("일반", "선수", "파쇄", "격돌"):
        if _rng() * 100.0 < float(en_fx["double_hit_chance"]):
            extra = round(dmg_to_me * 0.6)
            dmg_to_me += extra
            log.append(f"🌀 {en.get('name', '적')}의 쌍극연격! 두 번째 칼날이 스칩니다! (-{int(extra)})")

    # ── 검기 수급 ──
    my_qi = min(DUEL_QI_MAX, my_qi + my_qi_gain)
    en_qi = min(DUEL_QI_MAX, en_qi + en_qi_gain)

    # ── 체력 반영 ──
    my_hp_new = max(0, my_hp - int(round(dmg_to_me)))
    en_hp_new = max(0, en_hp - int(round(dmg_to_enemy)) - int(round(dmg_to_enemy_extra)) - int(my_burn))
    # 전위 '고래의 쌍극' — 맞고 살아 있으면 35% 확률 반격
    if dmg_to_me > 0 and my_hp_new > 0 and my_fx.get("counter_chance") and not my_ult:
        if _rng() * 100.0 < float(my_fx["counter_chance"]):
            counter2 = int(round(_duel_damage(my, en, 0.5, 0, en_hp_new, en_max)))
            en_hp_new = max(0, en_hp_new - counter2)
            log.append(f"💢 고래의 쌍극 — 반격의 일격! (-{counter2})")
    if dmg_to_enemy > 0 and en_hp_new > 0 and en_fx.get("counter_chance") and not en_ult:
        if _rng() * 100.0 < float(en_fx["counter_chance"]):
            counter3 = int(round(_duel_damage(en, my, 0.5, 0, my_hp_new, my_max)))
            my_hp_new = max(0, my_hp_new - counter3)
            log.append(f"💢 적의 반격! (-{counter3})")

    s["my_hp"] = my_hp_new
    s["enemy_hp"] = en_hp_new
    s["my_qi"] = my_qi
    s["enemy_qi"] = en_qi

    finished = False
    result = None
    if en_hp_new <= 0 and my_hp_new <= 0:
        finished = True
        result = "win" if my_hp_new >= en_hp_new else "lose"
    elif en_hp_new <= 0:
        finished = True
        result = "win"
    elif my_hp_new <= 0:
        finished = True
        result = "lose"
    elif round_no >= 30:
        finished = True
        result = "win" if (my_hp_new / my_max) >= (en_hp_new / en_max) else "lose"

    reward = None
    if finished:
        reward = _duel_finish(player, s, result == "win", now, db=db)
        s["finished"] = True
        s["result"] = result
        s["reward"] = reward
        if result == "win":
            log.append(f"🏆 승리! {s.get('opp_name', '적')}{_josa(s.get('opp_name', '적'), '을', '를')} 쓰러뜨렸습니다!")
        else:
            log.append(f"💀 패배… {s.get('opp_name', '적')}의 검이 더 매서웠습니다.")
    else:
        s["round"] = round_no + 1
        _duel_set_enemy_intent(s)

    total_to_enemy = int(round(dmg_to_enemy)) + int(round(dmg_to_enemy_extra)) + int(my_burn)
    event = {
        "round": round_no,
        "my_move": move,
        "enemy_move": en_move,
        "clash_type": clash_type,
        "dmg_to_enemy": total_to_enemy,
        "dmg_to_me": int(round(dmg_to_me)),
        "crit": bool(crit_hit),
        "enemy_crit": bool(en_crit),
        "dodge": bool(dodge_flag),
        "enemy_dodge": bool(en_dodge),
        "skill_banner": skill_banner,
        "my_skill": s.get("my_skill", ""),
        "enemy_skill": s.get("enemy_skill", ""),
        "weapon_skill_fx": ws_fx,
        "enemy_weapon_skill_fx": None,
        "my_weapon_skill": {"name": my_ws.get("skill", ""), "color": my_ws.get("color", "#94a3b8"), "badge": my_ws.get("scale_label", "")},
        "my_enhance": int(s.get("my_enhance", 0)),
        "log_lines": log,
        "my_hp": my_hp_new, "my_max_hp": my_max,
        "enemy_hp": en_hp_new, "enemy_max_hp": en_max,
        "my_qi": my_qi, "enemy_qi": en_qi,
        "finished": finished, "result": result, "reward": reward,
        "enemy_intent": s.get("enemy_intent", ""),
        "enemy_cue": s.get("enemy_cue", ""),
    }
    s["last_event"] = event
    token = _store_duel_frame(s, event)
    s["frame_token"] = token
    event["frame_url"] = f"/img/duel/{token}.jpg"
    return True, event


def my_pow_ult(att: dict, ult_mult: float) -> float:
    return float(att.get("atk", 50)) * float(ult_mult)


def _duel_finish(player: dict, s: dict, won: bool, now: int, opp_ctx: dict | None = None,
                 live_room: bool = False, draw: bool = False, forfeit: bool = False,
                 db: dict | None = None) -> dict:
    """천하비무 정산 — 보상(골드·XP·현철·파괴방지권) + [v2.3.0] 관직 Elo·승급 보상·장수별 기록 + 전적. 검·영지·병력 손실 없음.
    유저 대결(PvP)만 랭킹 반영 — 연습 수련은 관직·시즌·장수 기록을 절대 건드리지 않는다."""
    today = kst_date_str(now)
    _duel_season_reset_check(player, now)
    if player.get("duel_boss_ticket_date") != today:
        player["duel_boss_tickets_today"] = 0  # [v1.9.1] 날짜가 바뀌면 오늘 받은 보스 파방 수 초기화
    reward = {"win": won, "gold": 0, "xp": 0, "iron": 0, "tickets": 0, "week_score": 0, "season_score": 0, "level_ups": 0, "ticket_note": "",
              "ranked": s.get("mode") == "pvp", "rating": None, "promotions": [], "general_stat": None}
    if s.get("mode") == "pvp":
        ctx = opp_ctx if isinstance(opp_ctx, dict) else s.get("pvp_ctx")
        if not isinstance(ctx, dict):
            # 구 세션 호환 — 스냅샷이 없으면 적장 등급·기본 1000점으로 계산
            ctx = _duel_ctx_fallback(s)
        if won:
            gold = DUEL_PVP_WIN_GOLD
            xp = DUEL_PVP_WIN_XP
            _add_week_points(player, DUEL_PVP_WIN_WEEK_SCORE, now)
            reward["week_score"] = DUEL_PVP_WIN_WEEK_SCORE
        else:
            gold = DUEL_PVP_LOSE_GOLD
            xp = DUEL_PVP_LOSE_XP
        if draw:
            reward["draw"] = True
        rating_summary = _duel_apply_ranked_result(player, ctx, won, now, forfeit=forfeit, draw=draw, notify=bool(live_room), db=db)
        reward["rating"] = rating_summary
        reward["promotions"] = rating_summary["promotions"]
        reward["general_stat"] = rating_summary["general"]
        reward["season_score"] = rating_summary["delta"]
        mode_txt = f"유저 대결 — {s.get('opp_name', '')}"
    else:
        tier_key = s.get("tier_key", "초급")
        cfg = DUEL_AI_TIERS.get(tier_key, DUEL_AI_TIERS["초급"])
        if won:
            xp = cfg["win_xp"]
            gold = cfg["win_gold"] if DUEL_REWARDS_ENABLED else 0
            if DUEL_REWARDS_ENABLED:
                if cfg.get("win_iron"):
                    # [v2.5.1] 현철 폐지 — 연습 수련 승리 보상 현철 N개를 공식 환산(1개=군량 2석) 그대로 군량으로 지급
                    reward["food"] = int(cfg["win_iron"]) * LEGACY_IRON_TO_FOOD
                    player["food"] = max(0, _safe_int(player.get("food", 0), 0)) + reward["food"]
                if tier_key == "여포":
                    # [v1.9.1] 하루 최대 3장 상한 — 첫 승 1장 확정 + 이후 35% 추가, 3장에 도달하면 더 이상 지급하지 않는다
                    tickets_today = _duel_boss_tickets_today(player, today)
                    rate = float(cfg.get("boss_ticket_rate", 35.0))
                    if tickets_today >= DUEL_AI_DAILY_TICKET_CAP:
                        reward["tickets"] = 0
                        reward["ticket_note"] = f"오늘 연습 수련 파방 획득 한도({DUEL_AI_DAILY_TICKET_CAP}/{DUEL_AI_DAILY_TICKET_CAP}장) 달성"
                    elif tickets_today == 0:
                        reward["tickets"] = 1
                        player["duel_boss_ticket_date"] = today
                        player["duel_boss_tickets_today"] = 1
                        reward["ticket_note"] = f"오늘 첫 여포 격파 보상! (오늘 1/{DUEL_AI_DAILY_TICKET_CAP}장)"
                    elif _rng() * 100.0 < rate:
                        new_cnt = min(DUEL_AI_DAILY_TICKET_CAP, tickets_today + 1)
                        reward["tickets"] = 1
                        player["duel_boss_ticket_date"] = today
                        player["duel_boss_tickets_today"] = new_cnt
                        reward["ticket_note"] = f"35% 확률 추가 획득! (오늘 {new_cnt}/{DUEL_AI_DAILY_TICKET_CAP}장)"
                    else:
                        reward["tickets"] = 0
                        reward["ticket_note"] = f"오늘 {tickets_today}/{DUEL_AI_DAILY_TICKET_CAP}장"
                    if reward["tickets"] > 0:
                        player["protect_tickets"] = max(0, _safe_int(player.get("protect_tickets", 0), 0)) + reward["tickets"]
            # [v2.10.0] 🚫 천하비무 보상 OFF — 연습 수련(여포 포함) 골드·군량·파방 0 · duel_boss_tickets_today 증가 없음
        else:
            xp = cfg["lose_xp"]
            gold = cfg["lose_gold"] if DUEL_REWARDS_ENABLED else 0
        mode_txt = f"연습 수련 {tier_key} — {cfg['name']} (시즌 랭킹 제외)"
    if won:
        player["duel_wins"] = _safe_int(player.get("duel_wins", 0), 0) + 1
    else:
        player["duel_losses"] = _safe_int(player.get("duel_losses", 0), 0) + 1
    player["gold"] = _safe_int(player.get("gold", 0), 0) + gold
    gname = active_general_name(player)
    if gname and xp > 0:
        reward["level_ups"] = _general_add_xp(player, gname, xp)
    reward.update({"gold": gold, "xp": xp, "mode_txt": mode_txt,
                   "ranked": s.get("mode") == "pvp", "general": gname or DUEL_NO_GENERAL_KEY})
    return reward


def duel_forfeit(player: dict, now: int, db: dict | None = None) -> tuple:
    """'천하비무 포기' — 깔끔하게 기권 (검·영지·병력 손실 없음 · 승리 아님).
    [v2.3.0] 랭킹 PvP 포기는 패배로 처리 — 최소 -8점(하한 600 유지). 연습 수련 포기는 관직·기록을 건드리지 않는다."""
    s = player.get("duel_session")
    if not _duel_active(s):
        return False, "진행 중인 천하비무가 없습니다."
    s["finished"] = True
    s["result"] = "forfeit"
    player["duel_losses"] = _safe_int(player.get("duel_losses", 0), 0) + 1
    reward = {"win": False, "gold": 0, "xp": 0, "iron": 0, "tickets": 0,
              "week_score": 0, "season_score": 0, "level_ups": 0, "ticket_note": "",
              "ranked": s.get("mode") == "pvp", "rating": None, "promotions": [], "general_stat": None}
    log_line = f"🏳️ 천하비무 포기 — {s.get('opp_name', '적')}에게 검을 거두었습니다. (검·영지·병력 손실 없음 · 시즌 점수 0)"
    if s.get("mode") == "pvp":
        ctx = s.get("pvp_ctx")
        if not isinstance(ctx, dict):
            ctx = _duel_ctx_fallback(s)
        rating_summary = _duel_apply_ranked_result(player, ctx, False, now, forfeit=True, notify=False, db=db)
        reward["rating"] = rating_summary
        reward["promotions"] = rating_summary["promotions"]
        reward["general_stat"] = rating_summary["general"]
        reward["season_score"] = rating_summary["delta"]
        log_line = (f"🏳️ 천하비무 포기 — {s.get('opp_name', '적')}에게 검을 거두었습니다. "
                    f"(관직 Elo {rating_summary['before']:,} → {rating_summary['after']:,} · {rating_summary['delta']:+d}점 · 검·영지·병력 손실 없음)")
    else:
        player["duel_streak"] = 0
    event = {
        "round": int(s.get("round", 1)), "my_move": "포기", "enemy_move": "", "clash_type": "포기",
        "dmg_to_enemy": 0, "dmg_to_me": 0, "crit": False, "enemy_crit": False, "dodge": False, "enemy_dodge": False,
        "skill_banner": "", "log_lines": [log_line],
        "my_hp": int(s.get("my_hp", 0)), "my_max_hp": int(s.get("my_max_hp", 1)),
        "enemy_hp": int(s.get("enemy_hp", 0)), "enemy_max_hp": int(s.get("enemy_max_hp", 1)),
        "my_qi": int(s.get("my_qi", 0)), "enemy_qi": int(s.get("enemy_qi", 0)),
        "finished": True, "result": "forfeit", "reward": reward,
        "enemy_intent": "", "enemy_cue": "",
    }
    s["last_event"] = event
    s["reward"] = reward
    token = _store_duel_frame(s, event)
    s["frame_token"] = token
    event["frame_url"] = f"/img/duel/{token}.jpg"
    return True, event


def _duel_hub_text(db: dict, player: dict, uid: str, now: int) -> str:
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    left = duel_remaining(player, now)
    ai_left = duel_ai_remaining(player, now)
    gname = active_general_name(player)
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    _plays = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    _tier = duel_tier_public(_duel_rating_of(player), _plays > 0, player.get("duel_claimed_ranks") if isinstance(player.get("duel_claimed_ranks"), list) else [])
    _my_rank_txt = f"{_tier['icon']} {_tier['title']} {_duel_rating_of(player):,}점" if _plays > 0 else "미배치 — 첫 유저 대결 1,000점"
    lines = [
        "⚔️ [천하비무 — 달빛 아래 사선 검무]",
        f"• 오늘 남은 유저 대결(관직 Elo): {left}/{DAILY_DUEL_LIMIT}회 · 연습 수련: {ai_left}/{DUEL_AI_DAILY_LIMIT}회 (KST 자정 초기화)",
        "※ 시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다. (연습 수련 제외 · 관직 Elo 반영)",
        f"• 대표 장군: {_general_label(player, gname)}" + (f" — 전투력 +{general_power_bonus(player):,}" if gname else " — '장군'에서 명성을 세우십시오"),
        f"• 현재 검: {_weapon_name(player)} +{int(player.get('enhance_level', 0))}강 ({int(player.get('tier', 1))}티어)",
        f"• 천하비무 시즌 {season_key} — {start_s} ~ {end_s} (남은 {fmt_duration(remain)}) · 내 관직: {_my_rank_txt}",
        "── 수읽기 ──",
        "• 강격 > 방비(방비 파쇄!) · 방비 > 속격(반격!) · 속격 > 강격(선수 필중!) · 같은 무공은 칼날 격돌!",
        "• 강격·방비로 검기 +1 (순욱 +2) → 검기 3에 '필살기' · 적의 예고(72%)를 읽으십시오!",
        "── 도전 상대 ──",
    ]
    for key in DUEL_AI_ORDER:
        cfg = DUEL_AI_TIERS[key]
        if DUEL_REWARDS_ENABLED:
            lines.append(
                f"• 천하비무 {key} — {cfg['name']} · [연습 수련·랭킹 제외] 승 {fmt_gold(cfg['win_gold'])} + XP {cfg['win_xp']}"
                + (f" + 파방(첫 승)+{cfg.get('boss_ticket_rate', 35.0):g}%·하루 최대 {DUEL_AI_DAILY_TICKET_CAP}장" if cfg.get("win_ticket") else "")
                + f" · 패 {fmt_gold(cfg['lose_gold'])}"
            )
        else:
            lines.append(
                f"• 천하비무 {key} — {cfg['name']} · [연습 수련·랭킹 제외] {DUEL_NO_REWARD_TEXT} + XP {cfg['win_xp']}"
            )
    others = [p.get("name", "") for ouid, p in player_items(db) if ouid != uid and p.get("name")]
    if others:
        lines.append("── 유저 대결 (이름으로 도전 · 관직 Elo 반영) ──")
        lines.append("• " + ", ".join(others[:12]))
        lines.append(f"예: '천하비무 {others[0]}' — 승 {fmt_gold(DUEL_PVP_WIN_GOLD)} + 주간 +{DUEL_PVP_WIN_WEEK_SCORE} + 관직 Elo +6~34")
    lines.append("명령: '천하비무 초급/중급/상급/여포' · '천하비무 <이름>' · '천하비무 랭킹' · '천하비무 포기' · /전장")
    return "\n".join(lines)


def _cmd_duel(db, player, uid, now, arg: str = ""):
    """'천하비무' 명령 라우터 — 허브 · 도전 · 포기 · 랭킹 · 인듀얼 무공은 handle_utterance에서 직접 처리."""
    arg = (arg or "").strip()
    if arg in ("방", "비무방", "방목록", "열린방", "실시간"):
        return _cmd_duel_rooms(db, player, uid, now)
    if arg in ("랭킹", "순위", "시즌랭킹", "시즌 랭킹"):
        return _cmd_duel_ranking(db, player, now)
    if arg in ("포기", "항복", "기권"):
        ok, res = duel_forfeit(player, now, db=db)
        if not ok:
            return kakao_text(res, [qr("천하비무"), qr("내정보")], scene="duel")
        return kakao_text(res["log_lines"], [qr("천하비무"), qr("내정보")], scene="duel")
    if not arg:
        # 진행 중인 대결이 있으면 현황을 먼저 보여 준다
        s = player.get("duel_session")
        if _duel_active(s):
            return _duel_status_reply(player, s, None, now)
        msg = _duel_hub_text(db, player, uid, now)
        base = get_base_url()
        buttons = [btn("초급 도전", "천하비무 초급")]
        if base.startswith("https://"):
            buttons.append(link_btn("전장 열기", f"{base}/전장"))
        else:
            buttons.append(btn("천하비무 랭킹", "천하비무 랭킹"))
        return kakao_card(
            title="⚔️ 천하비무 — 사선 검무 대결",
            description="달빛 아래 두 장수가 검을 맞부딪칩니다. 강격·방비·속격의 수읽기와 검기 필살기로 승부하십시오! (유저 대결 하루 10회 · 시즌 랭킹 반영 / 연습 수련 하루 20회 · 랭킹 제외)",
            image_url=scene_image_url("duel"),
            intro_text=msg[:1000],
            buttons=buttons,
            quick_replies=[qr("천하비무 초급"), qr("천하비무 중급"), qr("천하비무 상급"), qr("천하비무 여포"),
                           qr("천하비무 랭킹"), qr("장군"), qr("내정보"), qr("/전장")],
        )
    tier_alias = {"보스": "여포", "여포보스": "여포", "하급": "초급", "중급": "중급", "상급": "상급"}
    key = tier_alias.get(arg, arg)
    if key in DUEL_AI_TIERS:
        if _duel_active(player.get("duel_session")):
            return _duel_status_reply(player, player["duel_session"], None, now)
        ok, res = start_duel(db, player, uid, now, tier_key=key)
        if not ok:
            return kakao_text(res, [qr("천하비무"), qr("천하비무 랭킹"), qr("내정보")], scene="duel")
        return _duel_status_reply(player, player["duel_session"], None, now)
    if _duel_active(player.get("duel_session")):
        return _duel_status_reply(player, player["duel_session"], None, now)
    ok, res = start_duel(db, player, uid, now, opp_name=arg)
    if not ok:
        return kakao_text(res, [qr("천하비무"), qr("천하비무 랭킹"), qr("내정보")], scene="duel")
    return _duel_status_reply(player, player["duel_session"], None, now)


def _duel_quick_replies(session: dict, finished: bool = False) -> list:
    if finished:
        return [qr("천하비무"), qr("천하비무 랭킹"), qr("천하비무 여포"), qr("내정보"), qr("/전장")]
    qrs = [qr("강격"), qr("방비"), qr("속격")]
    if int(session.get("my_qi", 0)) >= DUEL_QI_MAX:
        qrs.append(qr("필살기"))
    qrs.extend([qr("천하비무 포기"), qr("천하비무 랭킹"), qr("/전장")])
    return qrs[:10]


def _duel_rating_breakdown(r: dict) -> str:
    """Elo 델타 구성 문자열 — '기본 +18 · 연승 +3 · 하극상 +8'."""
    if not isinstance(r, dict):
        return ""
    parts = [f"기본 {int(r.get('base', 0)):+d}"]
    if int(r.get("streak_bonus", 0) or 0):
        parts.append(f"연승 +{int(r['streak_bonus'])}")
    if int(r.get("underdog_bonus", 0) or 0):
        parts.append(f"하극상 +{int(r['underdog_bonus'])}")
    return " · ".join(parts)


def _duel_rating_lines(reward: dict) -> list:
    """카톡 결과 카드용 관직 Elo·하극상·장수 기록·승급 배너 줄 목록 (랭킹 PvP 전용)."""
    r = reward.get("rating") if isinstance(reward, dict) else None
    if not isinstance(r, dict):
        return []
    out = []
    out.append(f"· 관직 Elo {int(r.get('before', 0)):,} → {int(r.get('after', 0)):,} ({int(r.get('delta', 0)):+d}점) [{_duel_rating_breakdown(r)}]")
    t = r.get("tier") or {}
    if t:
        nxt = ""
        if t.get("next_title"):
            nxt = f" · 다음 {t.get('next_icon', '')} {t['next_title']}까지 {int(t.get('gap', 0))}점"
        else:
            nxt = " · 최고 관직!"
        out.append(f"· 관직: {t.get('icon', '')} {t.get('title', '')} (최고 {int(r.get('peak', r.get('after', 0))):,}){nxt}")
    if r.get("is_upset"):
        gap = int(r.get("grade_gap", 0) or 0)
        out.append(f"🎖 하극상! [{r.get('opp_grade', '무명')}] 상대 격파" + (f" — 등급 격차 +{gap}" if gap > 0 else " — 레이팅 100+ 격차"))
    gs = r.get("general") if isinstance(r.get("general"), dict) else None
    if gs:
        tot = int(gs.get("wins", 0)) + int(gs.get("losses", 0))
        wr = int(round(gs.get("wins", 0) * 100.0 / tot)) if tot else 0
        out.append(f"· 장수 「{gs.get('name', '')}」 {int(gs.get('wins', 0))}승 {int(gs.get('losses', 0))}패 (승률 {wr}%) · 장수 Elo {int(gs.get('rating_before', 0)):,} → {int(gs.get('rating', 0)):,} ({int(gs.get('delta', 0)):+d})")
    for pr in (r.get("promotions") or []):
        if DUEL_REWARDS_ENABLED:
            out.append(f"🎖 관직 승급! {pr.get('icon', '')} {pr.get('title', '')} — {pr.get('reward_text', '')} 하사!")
        else:
            out.append(f"🎖 관직 승급! {pr.get('icon', '')} {pr.get('title', '')} — {DUEL_NO_REWARD_TEXT}")
    return out


def _duel_status_reply(player: dict, session: dict, event: dict, now: int):
    """천하비무 진행/결과 카카오 카드 — Pillow 전투 프레임 이미지 + HP·검기·예고 + 무공 버튼."""
    base = get_base_url()
    token = session.get("frame_token") or ""
    img = f"{base}/img/duel/{token}.jpg" if (base.startswith("https://") and token) else scene_image_url("duel")
    round_no = int(session.get("round", 1))
    my_hp = int(session.get("my_hp", 0)); my_max = max(1, int(session.get("my_max_hp", 1)))
    en_hp = int(session.get("enemy_hp", 0)); en_max = max(1, int(session.get("enemy_max_hp", 1)))
    my_qi = int(session.get("my_qi", 0)); en_qi = int(session.get("enemy_qi", 0))

    def _orb(q):
        return "●" * q + "○" * max(0, DUEL_QI_MAX - q)

    finished = bool(session.get("finished"))
    ev_lines = []
    if event and event.get("log_lines"):
        ev_lines.extend(str(x) for x in event["log_lines"])
    my_ws = player_weapon_skill(player)
    header = [
        f"⚔️ ROUND {round_no} — {session.get('my_name', '주군')} vs {session.get('opp_name', '적')}",
        f"· 주군: {session.get('my_label', '무명 도객')} · {session.get('my_weapon', '')} +{int(session.get('my_enhance', 0))}강"
        + (" ⭐공명" if session.get("my_resonance") else "")
        + f" · 무기 스킬 {session.get('my_ws_label', '') or my_ws['skill_name']}",
        f"· 적장: {session.get('enemy_label', '무명 도객')} · {session.get('enemy_weapon', '')} +{int(session.get('enemy_enhance', 0))}강"
        + (f" · 무기 스킬 {session.get('enemy_ws_label', '')}" if session.get("enemy_ws_label") else ""),
        f"· 체력: 나 {my_hp:,}/{my_max:,} ({int(my_hp * 100 / my_max)}%) · 적 {en_hp:,}/{en_max:,} ({int(en_hp * 100 / en_max)}%)",
        f"· 검기: 나 {_orb(my_qi)} {my_qi}/{DUEL_QI_MAX} · 적 {_orb(en_qi)} {en_qi}/{DUEL_QI_MAX}",
    ]
    if not finished:
        lines = ev_lines + ([""] if ev_lines else []) + header
        cue = session.get("enemy_cue", "")
        lines.append(f"\n👁️ 적의 기세: {cue}")
        lines.append("명령: '강격' · '방비' · '속격'" + (" · '필살기'" if my_qi >= DUEL_QI_MAX else " (검기 3이 차면 '필살기')") + " · '천하비무 포기'")
        desc = f"ROUND {round_no} · 나 {my_hp:,}/{my_max:,} (검기 {my_qi}) · 적 {en_hp:,}/{en_max:,} (검기 {en_qi}) — {cue}"
        return kakao_card(
            title=f"⚔️ 천하비무 R{round_no} — {session.get('opp_name', '적')}",
            description=desc[:230],
            image_url=img,
            intro_text="\n".join(lines)[:1000],
            buttons=[btn("강격", "강격"), btn("방비", "방비")],
            quick_replies=_duel_quick_replies(session, finished=False),
        )
    # ── 결과 요약을 맨 앞에 둬서 1,000자 제한에 관직 Elo·승급 배너가 절대 잘리지 않게 한다 ──
    result = session.get("result")
    reward = session.get("reward") or {}
    lines = []
    if result == "win":
        if reward.get("ranked") or DUEL_REWARDS_ENABLED:
            gain = f"🏆 승리 보상: +{fmt_gold_full(reward.get('gold', 0))}"
            if reward.get("tickets"):
                gain += f" · 파괴방지권 +{reward['tickets']}장 ({reward.get('ticket_note', '')})"
            elif reward.get("ticket_note"):
                gain += f" · 파괴방지권 미획득 ({reward.get('ticket_note', '')})"
            lines.append(gain)
        else:
            # [v2.10.0] 🚫 천하비무 보상 OFF — 연습 수련은 보상 없음 표시
            lines.append(f"🏆 승리 — {DUEL_NO_REWARD_TEXT}")
        if reward.get("xp"):
            lines.append(
                f"· 장군 XP +{reward.get('xp')} ({reward.get('general', '대표 장군')}"
                + (f" · 레벨업 +{reward['level_ups']}" if reward.get("level_ups") else "") + ")"
            )
        if reward.get("week_score"):
            lines.append(f"· 주간 3국 점수 +{reward['week_score']}점")
        if reward.get("ranked"):
            lines.extend(_duel_rating_lines(reward))
            lines.append(f"· 오늘 남은 유저 대결: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회 · 연습 수련: {duel_ai_remaining(player, now)}/{DUEL_AI_DAILY_LIMIT}회")
        else:
            lines.append("· 연습 수련 — 시즌 랭킹 점수·보상(참가상 포함) 미반영 (유저 대결만 반영)")
            lines.append(f"· 오늘 남은 연습 수련: {duel_ai_remaining(player, now)}/{DUEL_AI_DAILY_LIMIT}회 · 유저 대결: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회")
        title = f"🏆 천하비무 승리! {session.get('opp_name', '적')} 격파"
    elif result == "forfeit":
        if reward.get("ranked"):
            lines.append("🏳️ 천하비무 포기 — 관직 Elo 패배 처리(검·영지·병력 손실 없음)")
            lines.extend(_duel_rating_lines(reward))
            lines.append(f"· 오늘 남은 유저 대결: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회 · 연습 수련: {duel_ai_remaining(player, now)}/{DUEL_AI_DAILY_LIMIT}회")
        else:
            lines.append("🏳️ 천하비무 포기 — 연습 수련 (관직·시즌 랭킹 미반영 · 검·영지·병력 손실 없음)")
        title = "🏳️ 천하비무 포기"
    else:
        if reward.get("ranked"):
            lines.append(
                f"💀 패배 위로금: +{fmt_gold_full(reward.get('gold', 0))} · 장군 XP +{reward.get('xp', 0)}"
            )
            if reward.get("draw"):
                lines.append("🤝 무승부 — 관직 Elo 변동 없음")
            lines.extend(_duel_rating_lines(reward))
            lines.append(f"· 오늘 남은 유저 대결: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회 · 연습 수련: {duel_ai_remaining(player, now)}/{DUEL_AI_DAILY_LIMIT}회")
        else:
            lines.append(
                f"💀 패배 — {DUEL_NO_REWARD_TEXT} · 장군 XP +{reward.get('xp', 0)}"
            )
            lines.append("· 연습 수련 — 시즌 랭킹 점수·보상(참가상 포함) 미반영 (유저 대결만 반영)")
        lines.append("· 검·영지·병력 손실은 없습니다. '천하비무'로 다시 도전하십시오.")
        title = f"💀 천하비무 패배… {session.get('opp_name', '적')}"
    lines.append("")
    lines.extend(header)
    if ev_lines:
        lines.append("")
        lines.extend(ev_lines)
    desc = f"나 {my_hp:,}/{my_max:,} · 적 {en_hp:,}/{en_max:,} · 검기 {my_qi}/{DUEL_QI_MAX} · 무기 스킬 {my_ws['skill_name']}"
    return kakao_card(
        title=title,
        description=desc[:230],
        image_url=img,
        intro_text="\n".join(lines)[:1000],
        buttons=[btn("천하비무", "천하비무"), btn("내정보", "내정보")],
        quick_replies=_duel_quick_replies(session, finished=True),
    )


def _split_kakao_text(lines, limit: int = 1000) -> list:
    """줄 목록을 카카오 말풍선(각 ≤limit 자)로 깔끔하게 나눈다 — 한 줄이 길면 limit 단위로 자른다."""
    chunks = []
    cur = []
    cur_len = 0
    for raw in lines:
        line = str(raw)
        if len(line) > limit:
            if cur:
                chunks.append("\n".join(cur))
                cur = []
                cur_len = 0
            for i in range(0, len(line), limit):
                chunks.append(line[i:i + limit])
            continue
        add = len(line) + (1 if cur else 0)
        if cur and cur_len + add > limit:
            chunks.append("\n".join(cur))
            cur = [line]
            cur_len = len(line)
        else:
            cur.append(line)
            cur_len += add
    if cur:
        chunks.append("\n".join(cur))
    return chunks or [""]


def _duel_tier_threshold_label(tier: dict) -> str:
    if tier["key"] == "hyangyong":
        return f"{DUEL_RATING_START} 미만"
    return f"{tier['min_rating']}+"


def _cmd_duel_ranking(db: dict, player: dict, now: int):
    """[v2.3.0] '천하비무 랭킹' — 장수 관직 Elo 순위제 (영지·국가 주간 랭킹과 별개 · 유저 간 대결만 반영).
    모든 말풍선은 1,000자 이하로 깔끔하게 분할된다."""
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    rows = _duel_ranked_rows(db)
    my_rank = 0
    for i, r in enumerate(rows, 1):
        if r["uid"] == _current_uid["value"] or r["player"] is player:
            my_rank = i
            break
    plays = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    placed = plays > 0
    rating = _duel_rating_of(player)
    peak = _duel_peak_of(player, rating)
    claimed = player.get("duel_claimed_ranks") if isinstance(player.get("duel_claimed_ranks"), list) else []
    tier = duel_tier_public(rating, placed, claimed)
    wins = max(0, _safe_int(player.get("duel_wins", 0), 0))
    losses = max(0, _safe_int(player.get("duel_losses", 0), 0))
    win_rate = round(wins * 100.0 / (wins + losses), 1) if (wins + losses) else 0.0
    upsets = max(0, _safe_int(player.get("duel_upsets", 0), 0))
    streak = max(0, _safe_int(player.get("duel_streak", 0), 0))
    lines1 = [
        f"🏆 [천하비무 시즌 {season_key} · 장수 관직 랭킹]",
        f"• 기간: {start_s} ~ {end_s} (남은 시간 {fmt_duration(remain)})",
    ]
    if placed:
        lines1.append(f"• 내 순위: {my_rank if my_rank else '-'}위 · {tier['icon']} {tier['title']} · {rating:,}점 (최고 {peak:,})")
        lines1.append(f"• 전적: {wins}승 {losses}패 (승률 {win_rate:g}%) · 하극상 {upsets}회 · 연승 {streak} · 출전 {plays}회")
        if tier.get("next_title"):
            lines1.append(f"• 다음 관직: {tier['next_icon']} {tier['next_title']}까지 {tier['gap']}점")
        else:
            lines1.append("• 최고 관직 천하무쌍 — 더 오를 곳이 없습니다")
    else:
        lines1.append("• 내 관직: 미배치 — 첫 유저 대결에서 1,000점(🛡 교위) 배치")
        lines1.append("• 다음 관직: ⚔️ 중랑장 1150점 — 유저 대결로 승급")
    lines1.append(f"• 오늘 남은 유저 대결: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회 · 연습 수련: {duel_ai_remaining(player, now)}/{DUEL_AI_DAILY_LIMIT}회")
    lines1.append("※ 시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다. (연습 수련 제외)")
    lines1.append("• 최근 전적·천하 속보는 '기록' 명령으로 확인하실 수 있습니다.")
    lines1.append("")
    lines1.append("── 종합 관직 순위 (상위 10명) ──")
    if rows:
        for i, r in enumerate(rows[:10], 1):
            t = r["tier"]
            rw = duel_rank_reward(i)
            gtxt = r["general_name"] or DUEL_NO_GENERAL_KEY
            extra = f"·하극상{r['upsets']}" if r["upsets"] else ""
            if not DUEL_REWARDS_ENABLED:
                reward_txt = DUEL_NO_REWARD_TEXT
            elif i <= 5 or r["plays"] >= DUEL_PARTICIPATION_MIN_PLAYS:
                reward_txt = f"파방{rw['tickets']}장+{_duel_gold_short(rw['gold'])}+군량{rw['food']}석"
            else:
                reward_txt = f"출전 {r['plays']}/{DUEL_PARTICIPATION_MIN_PLAYS}회 — 참가상 미달"
            lines1.append(
                f"{i}. {t['icon']}{t['title']} {r['rating']:,} — {r['name']}[{r['faction']}] {gtxt} · {r['wins']}승{r['losses']}패{extra} · 예상 {reward_txt}"
            )
    else:
        lines1.append("아직 이번 시즌에 검을 든 주군이 없습니다 — 첫 유저 대결로 관직에 오르십시오!")
    champions = _duel_general_champions(db)
    st = db.get(DUEL_RANKING_STATE_KEY) if isinstance(db.get(DUEL_RANKING_STATE_KEY), dict) else {}
    last_results = st.get("last_results") if isinstance(st.get("last_results"), list) else []
    last_lines = []
    if last_results:
        last_lines.append("")
        last_lines.append("── 지난 시즌 결산 (상위 3명) ──")
        for r in last_results[:3]:
            if not isinstance(r, dict):
                continue
            last_rw = r.get("reward_text", "") if DUEL_REWARDS_ENABLED else DUEL_NO_REWARD_TEXT
            last_lines.append(f"• {r.get('rank')}위 {r.get('tier_icon', '')} {r.get('tier_title', '')} {r.get('name')}[{r.get('faction', '')}] {r.get('rating', r.get('score', 0))}점 — {last_rw}")

    def _build_bubbles(champ_n: int = 6, with_last: bool = True):
        lines2 = ["── 명장별 최강자 (장수별 1위) ──"]
        if champions:
            for c in champions[:champ_n]:
                lines2.append(
                    f"• {c['grade_icon']}{c['general']} {c['name']}[{c['faction']}] — 장수 Elo {c['rating']:,} · {c['wins']}승{c['losses']}패 · 최다연승 {c['best_streak']}"
                )
        else:
            lines2.append("아직 장수별 최강자가 없습니다 — 첫 유저 대결 승자가 각 장수의 초대 최강자!")
        lines2.append("")
        lines2.append("── 7단계 관직 사다리 (승급 보상 없음 — 업데이트 준비 중) ──" if not DUEL_REWARDS_ENABLED
                     else "── 7단계 관직 사다리 (승급 시 시즌 1회 보상) ──")
        for t in DUEL_RANK_TIERS:
            lines2.append(f"{t['icon']} {t['title']} {_duel_tier_threshold_label(t)} — {duel_tier_reward_text(t) or DUEL_NO_REWARD_TEXT}")
        lines2.append("")
        lines2.append("── Elo 규칙 ──")
        lines2.append("• 승리 +6~34 (동점 +18) · 패배 -4~-24 (동점 -18) · 하한 600")
        lines2.append("• 연승 스파크: 2연승 +3 · 3연승 +6 · 4연승+ +9")
        lines2.append("• 하극상: 상대 장수 등급이 높으면 격차×3 (최대 +12) · 레이팅 100+ 아래 승리도 하극상")
        lines2.append("• 랭킹 PvP 포기는 패배 처리(최소 -8점) · 무승부는 Elo 변동 없음")
        if DUEL_REWARDS_ENABLED:
            lines2.append(f"• 시즌 보상: 1~5위는 순위대로 · 6위 이하 참가상은 유저 대결 출전 {DUEL_PARTICIPATION_MIN_PLAYS}회 이상")
        else:
            lines2.append(f"• 시즌 보상: {DUEL_NO_REWARD_TEXT}")
        lines2.append("• 시즌 21일마다 월요일 00:00 KST 결산 — 관직 Elo는 1,000점으로 초기화")
        if with_last and last_lines:
            lines2.extend(last_lines)
        return _split_kakao_text(lines1, 1000) + _split_kakao_text(lines2, 1000)

    bubbles = _build_bubbles(6, True)
    if len(bubbles) > 3:
        bubbles = _build_bubbles(6, False)
    if len(bubbles) > 3:
        bubbles = _build_bubbles(3, False)
    scene = "duel" if len(bubbles) <= 2 else None
    payload = bubbles if len(bubbles) > 1 else bubbles[0]
    return kakao_text(
        payload,
        [qr("천하비무"), qr("천하비무 랭킹"), qr("장군"), qr("내정보"), qr("/전장")],
        scene=scene,
    )


# ── 동적 Pillow 천하비무 전투 프레임 이미지 (/img/duel/<token>.jpg) ─────────────
_DUEL_FRAME_LOCK = threading.Lock()
_DUEL_FRAME_CACHE = {}   # token -> JPEG bytes (삽입 순 FIFO, 최대 DUEL_FRAME_CACHE_MAX)
_DUEL_FRAME_ORDER = deque()


def _duel_frame_put(token: str, data: bytes) -> None:
    with _DUEL_FRAME_LOCK:
        if token in _DUEL_FRAME_CACHE:
            _DUEL_FRAME_CACHE[token] = data
            return
        _DUEL_FRAME_CACHE[token] = data
        _DUEL_FRAME_ORDER.append(token)
        while len(_DUEL_FRAME_ORDER) > DUEL_FRAME_CACHE_MAX:
            old = _DUEL_FRAME_ORDER.popleft()
            _DUEL_FRAME_CACHE.pop(old, None)


def reset_duel_frame_cache() -> None:
    with _DUEL_FRAME_LOCK:
        _DUEL_FRAME_CACHE.clear()
        _DUEL_FRAME_ORDER.clear()


def _duel_frame_get(token: str):
    with _DUEL_FRAME_LOCK:
        return _DUEL_FRAME_CACHE.get(token)


def _bar(draw, x, y, w, h, ratio, fg, bg=(20, 28, 48)):
    draw.rounded_rectangle([x, y, x + w, y + h], radius=max(2, h // 2), fill=bg)
    fill_w = int(max(0.0, min(1.0, ratio)) * w)
    if fill_w > 0:
        draw.rounded_rectangle([x, y, x + max(fill_w, h // 2), y + h], radius=max(2, h // 2), fill=fg)


_FRAME_ALLOWED_EXTRA = set("·—–…★☆●○×←→↑↓")


def _frame_clean(text) -> str:
    """Pillow 프레임용 텍스트 정화 — 한글·영숫자·기본 문장부호만 남기고 이모지(폰트 밖)는 제거한다."""
    out = []
    for ch in str(text or ""):
        o = ord(ch)
        if ch.isalnum() or ch in " .,!?()[]{}:;'\"+-_/&%#@=~<>|":
            out.append(ch)
        elif ch in _FRAME_ALLOWED_EXTRA or 0xAC00 <= o <= 0xD7A3 or 0x3130 <= o <= 0x318F:
            out.append(ch)
    return "".join(out).strip()


def render_duel_frame(session: dict, event: dict | None = None) -> bytes:
    """800×400 천하비무 전투 프레임 — duel.jpg 위에 체력바·검기 구슬·중앙 판정 배지·대미지 표시 (비밀 정보 없음)."""
    try:
        base_path = os.path.join(SCENE_IMG_DIR, "duel.jpg")
        img = Image.open(base_path).convert("RGB") if os.path.isfile(base_path) else Image.new("RGB", (800, 400), (10, 14, 28))
        img = img.resize((800, 400))
        img = ImageEnhance.Brightness(img).enhance(0.52)
        if event and event.get("clash_type") in ("필살기", "필살기 격돌") and event.get("skill_banner"):
            img = ImageEnhance.Brightness(img).enhance(1.35)
        overlay = Image.new("RGBA", (800, 400), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        # 좌·우·중앙 패널 (반투명)
        od.rounded_rectangle([8, 8, 300, 152], radius=12, fill=(6, 10, 22, 190), outline=(148, 163, 184, 120))
        od.rounded_rectangle([500, 8, 792, 152], radius=12, fill=(6, 10, 22, 190), outline=(148, 163, 184, 120))
        od.rounded_rectangle([286, 22, 514, 118], radius=12, fill=(6, 10, 22, 200), outline=(251, 191, 36, 180))
        od.rounded_rectangle([8, 300, 792, 392], radius=12, fill=(6, 10, 22, 205), outline=(148, 163, 184, 110))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        f_small = _get_font(12)
        f_mid = _get_font(15)
        f_big = _get_font(22)
        f_huge = _get_font(30)

        def _txt(xy, text, font, fill):
            draw.text(xy, _frame_clean(text), font=font, fill=fill)

        my_max = max(1, int(session.get("my_max_hp", 1)))
        en_max = max(1, int(session.get("enemy_max_hp", 1)))
        my_hp = max(0, int(session.get("my_hp", 0)))
        en_hp = max(0, int(session.get("enemy_hp", 0)))
        my_ratio = my_hp / my_max
        en_ratio = en_hp / en_max

        # ── 좌측: 주군 ──
        _txt((20, 16), _clip(str(session.get("my_name", "주군")), 14), f_mid, (248, 250, 252))
        _txt((20, 40), _clip(str(session.get("my_label", "무명 도객")), 24), f_small, (134, 239, 172))
        _txt((20, 60), _clip(f"{session.get('my_weapon','')} +{int(session.get('my_enhance', 0))}강" + (" ⭐공명" if session.get("my_resonance") else ""), 26), f_small, (253, 230, 138))
        _bar(draw, 20, 86, 264, 16, my_ratio, (34, 197, 94) if my_ratio > 0.3 else (239, 68, 68))
        _txt((20, 106), f"HP {my_hp:,}/{my_max:,}", f_small, (226, 232, 240))
        my_qi = int(session.get("my_qi", 0))
        for i in range(DUEL_QI_MAX):
            cx = 24 + i * 26
            cy = 132
            color = (34, 211, 238) if i < my_qi else (51, 65, 85)
            draw.ellipse([cx, cy - 8, cx + 16, cy + 8], fill=color, outline=(8, 12, 24))

        # ── 우측: 적장 ──
        _txt((516, 16), _clip(str(session.get("opp_name", "적")), 14), f_mid, (254, 202, 202))
        _txt((516, 40), _clip(str(session.get("enemy_label", "무명 도객")), 24), f_small, (252, 165, 165))
        _txt((516, 60), _clip(f"{session.get('enemy_weapon','')} +{int(session.get('enemy_enhance', 0))}강", 26), f_small, (253, 230, 138))
        _bar(draw, 516, 86, 264, 16, en_ratio, (239, 68, 68) if en_ratio <= 0.3 else (244, 114, 114))
        _txt((516, 106), f"HP {en_hp:,}/{en_max:,}", f_small, (226, 232, 240))
        en_qi = int(session.get("enemy_qi", 0))
        for i in range(DUEL_QI_MAX):
            cx = 764 - i * 26
            cy = 132
            color = (248, 113, 113) if i < en_qi else (51, 65, 85)
            draw.ellipse([cx, cy - 8, cx + 16, cy + 8], fill=color, outline=(8, 12, 24))

        # ── 중앙 배지 ──
        finished = bool(session.get("finished"))
        if finished:
            result = session.get("result")
            badge = "승리!" if result == "win" else ("포기" if result == "forfeit" else "패배…")
            badge_color = (251, 191, 36) if result == "win" else (148, 163, 184)
        elif event:
            badge = {
                "파쇄": "방비 파쇄!", "격돌": "칼날 격돌!", "반격": "반격!", "선수": "선수 필중!",
                "필살기": (event.get("skill_banner") or "필살기!"), "필살기 격돌": "필살기 격돌!",
            }.get(event.get("clash_type", ""), event.get("my_move", "대결"))
            badge_color = (251, 146, 60)
            if event.get("crit") or event.get("enemy_crit"):
                badge_color = (250, 204, 21)
        else:
            badge = "대결 개시"
            badge_color = (251, 191, 36)
        _txt((306, 30), f"ROUND {int(session.get('round', 1))}", f_mid, (226, 232, 240))
        _txt((302, 56), _clip(str(badge), 12), f_big if len(str(badge)) <= 8 else f_mid, badge_color)
        if event:
            dmg_e = int(event.get("dmg_to_enemy", 0) or 0)
            dmg_m = int(event.get("dmg_to_me", 0) or 0)
            _txt((300, 88), f"-{dmg_e}  /  -{dmg_m}", f_small, (253, 186, 116))
        else:
            _txt((300, 88), "검을 맞부딪쳐라", f_small, (148, 163, 184))

        # ── 하단 로그 ──
        logs = []
        if event and event.get("log_lines"):
            logs = [str(x) for x in event["log_lines"] if str(x).strip()]
        elif session.get("enemy_cue"):
            logs = [f"적의 기세: {session.get('enemy_cue')}"]
        elif session.get("finished"):
            logs = [f"천하비무 종료 — {'승리' if session.get('result') == 'win' else '패배'}"]
        y = 308
        for line in logs[:4]:
            _txt((18, y), _clip(line, 66), f_small, (226, 232, 240) if y == 308 else (203, 213, 225))
            y += 20
        if event and event.get("reward") and session.get("finished"):
            rw = event["reward"]
            if not rw.get("ranked") and not DUEL_REWARDS_ENABLED:
                _gain_line = f"{DUEL_NO_REWARD_TEXT} · 연습 수련(랭킹 제외)"
            else:
                gain = f"보상: +{int(rw.get('gold', 0)):,} G"
                if rw.get("tickets"):
                    gain += f" · 파괴방지권 +{rw['tickets']}"
                _ssf = int(rw.get("season_score", 0) or 0)
                _gain_line = gain + ((f" · 시즌 +{_ssf}점") if (rw.get("ranked") or _ssf > 0) else " · 연습 수련(랭킹 제외)")
            _txt((18, 372), _clip(_gain_line, 72), f_small, (253, 224, 71))

        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        return buf.getvalue()
    except Exception:
        # 어떤 예외에도 깨진 이미지 대신 원본 장면을 돌려준다
        try:
            with open(os.path.join(SCENE_IMG_DIR, "duel.jpg"), "rb") as f:
                return f.read()
        except Exception:
            return b""


def _store_duel_frame(session: dict, event: dict | None) -> str:
    token = secrets.token_hex(8)
    data = render_duel_frame(session, event)
    _duel_frame_put(token, data)
    return token




# ──────────────────────────────────────────────────────────────────────────────
# 11. [v1.8.0] 🌐 /전장 — 실시간 애니메이션 웹 전투 아레나 (천하비무 + 적벽 화계 + 랭킹)
#   · /거래소 와 같은 '군령' 로그인 세션 쿠키(TRADE_COOKIE_NAME, path=/)를 공유한다.
#   · 서버 전투 로직은 카카오톡과 100% 동일한 함수(start_duel / duel_round / fire_start / fire_move)를 쓴다.
#   · 응답은 공개 필드만 명시적으로 담는다 (옥새·군령 해시·지도·거래 비밀 등 절대 미포함).
# ──────────────────────────────────────────────────────────────────────────────
ARENA_PATH = "/전장"


def _arena_weapon_public(player: dict) -> dict:
    ws = player_weapon_skill(player)
    return {
        "name": _weapon_name(player),
        "tier": int(player.get("tier", 1) or 1),
        "enhance": int(player.get("enhance_level", 0) or 0),
        "skill_name": ws.get("skill_name", ""),
        "color": ws.get("color", "#94a3b8"),
        "desc": ws.get("desc", ""),
        "scale": ws.get("scale", 1.0),
        "badge": ws.get("badge", "일반"),
        "scale_label": ws.get("scale_label", ""),
        "resonance": bool(ws.get("resonance")),
        "weapon_base": ws.get("base", "") or "",
        "is_t2": bool(ws.get("is_t2")),
    }


def _general_sprite_key(general_name: str, faction: str = "", actor_name: str = "") -> str:
    """[v1.8.2] 장군명·세력 → 원화 스프라이트 키. [v2.2.0] 명장 22인 전원 고유 + 연습 보스 3인 + 무명 도객(wanderer) 매핑."""
    name = str(general_name or "").strip()
    if name in SPRITE_GENERAL_KEYS:
        return SPRITE_GENERAL_KEYS[name]
    act = str(actor_name or "").strip()
    if act in SPRITE_BOSS_KEYS:
        return SPRITE_BOSS_KEYS[act]
    if not name:
        return "wanderer"
    f = _arena_fighter_faction(faction, name)
    if f == "위":
        return "wei_elite"
    if f == "촉":
        return "shu_elite"
    if f == "오":
        return "wu_elite"
    return "wanderer"


# ── [v2.4.0] 기록(최근 5전) 도우미 ──

def _duel_recent_public(player) -> list:
    """'기록' 명령용 최근 5전 — 상대·장수·승패·Elo 변화·하극상·시각만(비밀 없음)."""
    raw = player.get("duel_recent") if isinstance(player, dict) else None
    out = []
    if not isinstance(raw, list):
        return out
    for it in raw[:DUEL_RECENT_MAX]:
        if not isinstance(it, dict):
            continue
        ts = max(0, _safe_int(it.get("ts", 0), 0))
        out.append({
            "opp_name": str(it.get("opp_name") or "적")[:40],
            "opp_general": str(it.get("opp_general") or DUEL_NO_GENERAL_KEY)[:40],
            "won": bool(it.get("won")), "draw": bool(it.get("draw")),
            "delta": _safe_int(it.get("delta", 0), 0),
            "is_upset": bool(it.get("is_upset")),
            "time_text": kst_now(ts).strftime("%m/%d %H:%M") if ts else "",
            "ts": ts,
        })
    return out


def _arena_fighter_faction(faction: str, general_name: str) -> str:
    """[v1.8.1] 캔버스 무장 팔레트용 세력 키 — '·' 없는 세력명(촉/위/오/군웅) 아니면 빈 값(무명 도객)."""
    if general_name in GENERALS:
        return str(GENERALS[general_name].get("faction", "") or "")
    raw = str(faction or "")
    for key in ("촉", "위", "오", "군웅"):
        if key in raw:
            return key
    return ""


def _arena_fighter_rig(faction, general_name, general_grade, weapon_name, tier, enhance,
                       name="", label="", level=0, stars=0, resonance=False, actor_name="") -> dict:
    """[v1.8.1] /전장 캔버스 무장 캐릭터(관절 리그)용 공개 메타.
    무기 계열(5종)·2티어·강화 단계·장군/등급·세력만 담는다 — 비밀 정보 없음."""
    info = weapon_skill_info(weapon_name, tier)
    base = info.get("base", "") or ""
    if not base:
        base = "청룡언월도"  # 이름 없는 적장의 병기 → 철제 언월도 실루엣
    is_t2 = bool(info.get("is_t2")) or _safe_int(tier, 1) >= 2
    g = GENERALS.get(general_name or "") or {}
    grade = str(general_grade or "") or str(g.get("grade", "") or "")
    if grade and grade not in GENERAL_GRADE_INFO:
        grade = ""
    sprite_key = _general_sprite_key(general_name or "", faction, actor_name)
    return {
        "name": str(name or ""),
        "label": str(label or ""),
        "faction": _arena_fighter_faction(faction, general_name or ""),
        "sprite_key": sprite_key,
        "sprite_ax": SPRITE_FOOT_AX.get(sprite_key, 0.45),
        "sprite_atk_key": sprite_key + "_atk",
        "sprite_atk_ax": SPRITE_ATK_FOOT_AX.get(sprite_key, 0.45),
        "sprite_atk_scale": SPRITE_ATK_SCALE.get(sprite_key, 0.9),
        "general_name": str(general_name or ""),
        "general_grade": grade,
        "weapon_name": str(weapon_name or ""),
        "weapon_base": base,
        "is_t2": bool(is_t2),
        "enhance_level": max(0, min(MAX_ENHANCE_LEVEL, _safe_int(enhance, 0))),
        "level": _safe_int(level, 0),
        "stars": _safe_int(stars, 0),
        "resonance": bool(resonance),
        "color": info.get("color", "#94a3b8") or "#94a3b8",
        "cue_kind": "",
    }


def _arena_leaderboard(db: dict, player: dict, now: int, uid: str) -> dict:
    """[v2.3.0] /전장 랭킹 탭 데이터 — 종합 관직 순위(7단계·Elo) + 장수별 최강자 + 내 관직 카드."""
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    rows = _duel_ranked_rows(db)
    out_rows = []
    my_rank = 0
    for i, r in enumerate(rows, 1):
        is_me = r["uid"] == uid
        if is_me:
            my_rank = i
        if i <= 10:
            rw = duel_rank_reward(i)
            t = r["tier"]
            eligible = (i <= 5) or (r["plays"] >= DUEL_PARTICIPATION_MIN_PLAYS)
            out_rows.append({
                "rank": i, "is_me": bool(is_me),
                "name": r["name"], "faction": r["faction"],
                "general": r["general_label"], "general_name": r["general_name"],
                "general_grade": r["general_grade"], "general_sprite": r["general_sprite"],
                "rating": r["rating"], "peak_rating": r["peak_rating"], "score": r["rating"],
                "tier_title": t["title"], "tier_icon": t["icon"], "tier_color": t["color"], "tier_key": t["key"],
                "wins": r["wins"], "losses": r["losses"], "win_rate": r["win_rate"], "plays": r["plays"],
                "streak": r["streak"], "upsets": r["upsets"], "tier": t,
                "reward_text": (
                    DUEL_NO_REWARD_TEXT if not DUEL_REWARDS_ENABLED else
                    (f"파괴방지권 {rw['tickets']}장 + {fmt_gold(rw['gold'])} + 군량 {rw['food']}석" if eligible
                     else f"출전 {r['plays']}/{DUEL_PARTICIPATION_MIN_PLAYS}회 — 참가상 조건 미달")),
                "reward_title": rw["title"], "eligible": bool(eligible),
            })
    plays = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    placed = plays > 0
    rating = _duel_rating_of(player)
    peak = _duel_peak_of(player, rating)
    claimed_keys = player.get("duel_claimed_ranks") if isinstance(player.get("duel_claimed_ranks"), list) else []
    claimed_keys = [str(x) for x in claimed_keys if isinstance(x, str)]
    my_tier = duel_tier_public(rating, placed, claimed_keys)
    my_wins = max(0, _safe_int(player.get("duel_wins", 0), 0))
    my_losses = max(0, _safe_int(player.get("duel_losses", 0), 0))
    claimed_pills = [
        {"key": t["key"], "title": t["title"], "icon": t["icon"], "color": t["color"],
         "reward_text": duel_tier_reward_text(t)}
        for t in DUEL_RANK_TIERS if t["key"] in claimed_keys and duel_tier_reward_text(t)
    ]
    if my_rank:
        rw_me = duel_rank_reward(my_rank)
        if not DUEL_REWARDS_ENABLED:
            my_reward_text = DUEL_NO_REWARD_TEXT
        elif my_rank <= 5 or plays >= DUEL_PARTICIPATION_MIN_PLAYS:
            my_reward_text = f"파괴방지권 {rw_me['tickets']}장 + {fmt_gold(rw_me['gold'])} + 군량 {rw_me['food']}석"
        else:
            my_reward_text = f"출전 {plays}/{DUEL_PARTICIPATION_MIN_PLAYS}회 — 6위 이하 참가상 조건 미달"
        my_reward_title = rw_me["title"]
    else:
        my_reward_text = "미배치 — 첫 유저 대결에서 1,000점으로 배치됩니다"
        my_reward_title = ""
    tiers_public = [
        {"key": t["key"], "title": t["title"], "icon": t["icon"], "color": t["color"],
         "min_rating": t["min_rating"], "threshold_label": _duel_tier_threshold_label(t),
         "reward_text": duel_tier_reward_text(t) or DUEL_NO_REWARD_TEXT}
        for t in DUEL_RANK_TIERS
    ]
    champions = _duel_general_champions(db)
    st = db.get(DUEL_RANKING_STATE_KEY) if isinstance(db.get(DUEL_RANKING_STATE_KEY), dict) else {}
    last_results = st.get("last_results") if isinstance(st.get("last_results"), list) else []
    last_public = [
        {"rank": r.get("rank"), "name": r.get("name"), "faction": r.get("faction"),
         "score": r.get("rating", r.get("score")), "rating": r.get("rating", r.get("score")),
         "tier_title": r.get("tier_title", ""), "tier_icon": r.get("tier_icon", ""),
         "tier_color": r.get("tier_color", "#94a3b8"), "general": r.get("general", ""),
         "general_grade": r.get("general_grade", ""), "general_sprite": r.get("general_sprite", ""),
         "upsets": r.get("upsets", 0), "wins": r.get("wins", 0), "losses": r.get("losses", 0),
         "reward_text": (r.get("reward_text", "") if DUEL_REWARDS_ENABLED else DUEL_NO_REWARD_TEXT)}
        for r in last_results[:10] if isinstance(r, dict)
    ]
    rewards = [
        {"rank": 1, "title": DUEL_RANK_REWARD_TABLE[0]["title"], "tickets": DUEL_RANK_REWARD_TABLE[0]["tickets"],
         "gold": DUEL_RANK_REWARD_TABLE[0]["gold"], "food": DUEL_RANK_REWARD_TABLE[0]["food"], "label": "1위"},
        {"rank": 2, "title": DUEL_RANK_REWARD_TABLE[1]["title"], "tickets": DUEL_RANK_REWARD_TABLE[1]["tickets"],
         "gold": DUEL_RANK_REWARD_TABLE[1]["gold"], "food": DUEL_RANK_REWARD_TABLE[1]["food"], "label": "2위"},
        {"rank": 3, "title": DUEL_RANK_REWARD_TABLE[2]["title"], "tickets": DUEL_RANK_REWARD_TABLE[2]["tickets"],
         "gold": DUEL_RANK_REWARD_TABLE[2]["gold"], "food": DUEL_RANK_REWARD_TABLE[2]["food"], "label": "3위"},
        {"rank": 4, "title": DUEL_RANK_REWARD_TABLE[3]["title"], "tickets": DUEL_RANK_REWARD_TABLE[3]["tickets"],
         "gold": DUEL_RANK_REWARD_TABLE[3]["gold"], "food": DUEL_RANK_REWARD_TABLE[3]["food"], "label": "4~5위"},
        {"rank": 6, "title": DUEL_RANK_REWARD_TABLE[4]["title"], "tickets": DUEL_RANK_REWARD_TABLE[4]["tickets"],
         "gold": DUEL_RANK_REWARD_TABLE[4]["gold"], "food": DUEL_RANK_REWARD_TABLE[4]["food"],
         "label": f"6위 이하 (출전 {DUEL_PARTICIPATION_MIN_PLAYS}회 이상)"},
    ]
    return {
        "season_key": season_key,
        "season_num": season_num,
        "start": start_s,
        "end": end_s,
        "remaining_text": fmt_duration(remain),
        "remaining_sec": remain,
        "rows": out_rows,
        "my_rank": my_rank,
        "my_score": rating if placed else 0,
        "my_plays": plays,
        "my": {
            "rank": my_rank, "placed": bool(placed), "rating": rating, "peak_rating": peak,
            "wins": my_wins, "losses": my_losses,
            "win_rate": round(my_wins * 100.0 / (my_wins + my_losses), 1) if (my_wins + my_losses) else 0.0,
            "plays": plays, "streak": max(0, _safe_int(player.get("duel_streak", 0), 0)),
            "upsets": max(0, _safe_int(player.get("duel_upsets", 0), 0)),
            "tier": my_tier, "claimed": claimed_pills, "claimed_keys": claimed_keys,
            "expected_reward_text": my_reward_text, "expected_reward_title": my_reward_title,
        },
        "tiers": tiers_public,
        "champions": champions,
        "participation_min_plays": DUEL_PARTICIPATION_MIN_PLAYS,
        "rewards": rewards,
        "rewards_enabled": bool(DUEL_REWARDS_ENABLED),
        "no_reward_text": DUEL_NO_REWARD_TEXT,
        "last_results": last_public,
    }


def _arena_public_state(db: dict, uid: str, player: dict, now: int) -> dict:
    """전장 프런트엔드용 공개 상태 — 화이트리스트 필드만 담아 어떤 비밀도 새지 않는다."""
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    _pvp_cleanup_rooms(db, now)  # [v1.8.4] 오래된 실시간 대결 방 자동 정리
    gname = active_general_name(player)
    gen_pub = _general_public(player, gname) if gname else None
    if gen_pub:
        gen_pub["power"] = general_power_bonus(player)
        gen_pub["troop_equiv"] = general_troop_equiv(player)
    owned = []
    for n in (player.get("generals") or {}):
        if n in GENERALS:
            gp = _general_public(player, n)
            gp["power"] = general_power_bonus(player) if n == gname else 0
            owned.append(gp)
    tiers = []
    for key in DUEL_AI_ORDER:
        cfg = DUEL_AI_TIERS[key]
        tiers.append({
            "key": key, "name": cfg["name"], "desc": cfg["desc"],
            "win_gold": cfg["win_gold"], "lose_gold": cfg["lose_gold"], "win_xp": cfg["win_xp"],
            "win_iron": int(cfg.get("win_iron", 0) or 0), "win_ticket": int(cfg.get("win_ticket", 0) or 0),
            "boss_ticket_rate": float(cfg.get("boss_ticket_rate", 0) or 0), "boss_ticket_cap": DUEL_AI_DAILY_TICKET_CAP,
            "win_score": 0, "lose_score": 0,  # [v1.8.2] 연습 수련은 시즌 랭킹 점수에 반영되지 않는다
        })
    players = []
    _my_rating_pub = _duel_rating_of(player)
    _my_grade_rank_pub = _duel_grade_rank(_duel_player_grade(player))
    for ouid, op in player_items(db):
        if ouid == uid or not isinstance(op, dict) or not op.get("name"):
            continue
        og = active_general_name(op) if isinstance(op.get("generals"), dict) else ""
        _orating = _duel_rating_of(op)
        _oplays = max(0, _safe_int(op.get("duel_season_plays", 0), 0))
        _otier = duel_tier_public(_orating, _oplays > 0, op.get("duel_claimed_ranks") if isinstance(op.get("duel_claimed_ranks"), list) else [])
        _ograde = _duel_player_grade(op)
        _gap = max(0, _duel_grade_rank(_ograde) - _my_grade_rank_pub)
        _upset_bonus = min(DUEL_UNDERDOG_CAP, _gap * DUEL_UNDERDOG_STEP) if _gap > 0 else 0
        _upset_hint = ""
        if _upset_bonus > 0:
            _upset_hint = f"하극상 +{_upset_bonus}"
        elif _orating >= _my_rating_pub + DUEL_UPSET_GAP:
            _upset_hint = "하극상 기록"
        players.append({
            "name": str(op.get("name", ""))[:40],
            "faction": str(op.get("faction", "")),
            "general": _general_label(op, og) if og else DUEL_NO_GENERAL_KEY,
            "ws_label": player_weapon_skill(op).get("skill_name", "") if isinstance(op.get("generals"), dict) else "",
            "rating": _orating, "placed": bool(_oplays > 0),
            "tier_title": _otier["title"], "tier_icon": _otier["icon"], "tier_color": _otier["color"],
            "general_grade": _ograde, "upset_bonus": _upset_bonus, "upset_hint": _upset_hint,
        })
    players.sort(key=lambda x: x["name"])
    _my_plays_pub = max(0, _safe_int(player.get("duel_season_plays", 0), 0))
    _my_claimed_pub = player.get("duel_claimed_ranks") if isinstance(player.get("duel_claimed_ranks"), list) else []
    _my_tier_pub = duel_tier_public(_my_rating_pub, _my_plays_pub > 0, _my_claimed_pub)
    return {
        "ok": True,
        "me": {
            "name": player.get("name", ""),
            "faction": player.get("faction", ""),
            "gold": _safe_int(player.get("gold", 0), 0),
            "food": _safe_int(player.get("food", 0), 0),
            "iron": _safe_int(player.get("iron", 0), 0),
            "protect_tickets": _safe_int(player.get("protect_tickets", 0), 0),
            "general_tickets": _safe_int(player.get("general_tickets", 0), 0),
            "duel_remaining": duel_remaining(player, now),
            "duel_limit": DAILY_DUEL_LIMIT,
            "duel_ai_remaining": duel_ai_remaining(player, now),
            "duel_ai_limit": DUEL_AI_DAILY_LIMIT,
            "boss_tickets_today": _duel_boss_tickets_today(player, kst_date_str(now)),
            "boss_ticket_cap": DUEL_AI_DAILY_TICKET_CAP,
            "duel_wins": _safe_int(player.get("duel_wins", 0), 0),
            "duel_losses": _safe_int(player.get("duel_losses", 0), 0),
            "duel_streak": _safe_int(player.get("duel_streak", 0), 0),
            "duel_season_score": _safe_int(player.get("duel_season_score", 0), 0),
            "duel_season_plays": _my_plays_pub,
            "duel_rating": _my_rating_pub,
            "duel_peak_rating": _duel_peak_of(player, _my_rating_pub),
            "duel_upsets": max(0, _safe_int(player.get("duel_upsets", 0), 0)),
            "rank_badge": {
                "placed": bool(_my_plays_pub > 0), "rating": _my_rating_pub,
                "peak_rating": _duel_peak_of(player, _my_rating_pub), "tier": _my_tier_pub,
                "claimed_keys": [str(x) for x in _my_claimed_pub if isinstance(x, str)],
            },
            "active_general": gname,
            "general": gen_pub,
            "generals": owned,
            "weapon": _arena_weapon_public(player),
            "rig": _arena_fighter_rig(
                player.get("faction", ""), gname,
                (gen_pub or {}).get("grade", ""), _weapon_name(player),
                int(player.get("tier", 1) or 1), int(player.get("enhance_level", 0) or 0),
                name=str(player.get("name", "")),
                label=_general_label(player, gname) if gname else "무명 도객",
                level=int((gen_pub or {}).get("level", 0) or 0),
                stars=int((gen_pub or {}).get("stars", 0) or 0),
                resonance=bool((gen_pub or {}).get("resonance")),
                actor_name=str(player.get("name", "")),
            ),
        },
        "duel": _duel_public_session(player),
        "tiers": tiers,
        "players": players[:40],
        "leaderboard": _arena_leaderboard(db, player, now, uid),
        "duel_rewards_enabled": bool(DUEL_REWARDS_ENABLED),
        "duel_no_reward_text": DUEL_NO_REWARD_TEXT,
        # [v1.8.4] ⚡ 실시간 유저 대결 방 — 초기 로드에도 열린 대기방이 바로 보인다
        "pvp_rooms": _pvp_open_rooms(db, uid, now),
        "pvp_my_room": _pvp_my_room(db, uid),
    }


# ──────────────────────────────────────────────────────────────────────────────
# 11-B. [v1.8.4] ⚡ 실시간 유저 대결 방 (pvp_rooms) — /전장 천하비무 탭
#   · 방 만들기(waiting) → 코드/초대링크 입장(join) → 30초 턴제 수 선택(move) → 합 판정 → 정산
#   · 방 상태는 db[PVP_ROOMS_KEY] 에 저장 (NON_PLAYER_DB_KEYS — players 수 불변)
#   · 수 선택은 상대에게 절대 노출하지 않는다 (양쪽 다 제출 or 30초 만료 시에만 공개·판정)
#   · 판정 공식은 duel_round 와 동일한 실제 함수(_duel_damage·_duel_guard_value·_duel_mitigate 등)를
#     재사용하되 좌우 대칭(host/guest)으로 계산해 어느 쪽이 왼쪽이어도 같은 결과가 나온다.
# ──────────────────────────────────────────────────────────────────────────────

def _pvp_rooms_map(db: dict) -> dict:
    rooms = db.get(PVP_ROOMS_KEY)
    if not isinstance(rooms, dict):
        rooms = {}
        db[PVP_ROOMS_KEY] = rooms
    return rooms


def _pvp_other(side: str) -> str:
    return "guest" if side == "host" else "host"


def _pvp_role(room: dict, uid: str) -> str:
    if not isinstance(room, dict) or not uid:
        return ""
    if room.get("host_uid") == uid:
        return "host"
    if room.get("guest_uid") and room.get("guest_uid") == uid:
        return "guest"
    return ""


def _pvp_cleanup_rooms(db: dict, now: int) -> int:
    """오래된 방 정리 — waiting 15분 · active 유휴 10분(만료) · finished/cancelled 2시간."""
    rooms = _pvp_rooms_map(db)
    removed = 0
    for code in list(rooms.keys()):
        room = rooms.get(code)
        if not isinstance(room, dict):
            rooms.pop(code, None)
            removed += 1
            continue
        status = str(room.get("status", ""))
        created = _safe_int(room.get("created_at", 0), 0)
        touched = max(_safe_int(room.get("updated_at", 0), 0), _safe_int(room.get("finished_at", 0), 0))
        if status == "waiting" and now - created > PVP_ROOM_WAIT_TTL:
            rooms.pop(code, None)
            removed += 1
        elif status == "active" and now - touched > PVP_ROOM_IDLE_TTL:
            rooms.pop(code, None)
            removed += 1
        elif status in ("finished", "cancelled") and now - touched > PVP_ROOM_FINISHED_TTL:
            rooms.pop(code, None)
            removed += 1
    return removed


def _pvp_new_code(rooms: dict) -> str:
    """충돌 없는 4자리 대문자/숫자 방 코드."""
    for _ in range(200):
        code = "".join(secrets.choice(PVP_ROOM_CODE_ALPHABET) for _ in range(PVP_ROOM_CODE_LEN))
        if code not in rooms:
            return code
    for i in range(10000):
        code = ("Z" + str(i).zfill(PVP_ROOM_CODE_LEN - 1))[-PVP_ROOM_CODE_LEN:]
        if code not in rooms:
            return code
    raise RuntimeError("pvp_room_code_exhausted")


def _pvp_rig(room: dict, side: str) -> dict:
    """실시간 방 참가자의 /전장 캔버스 무장 메타 — 방에 스냅샷된 실제 능력치 기준."""
    st = room.get(f"{side}_stats") or {}
    return _arena_fighter_rig(
        room.get(f"{side}_faction", ""), st.get("general", ""), st.get("grade", ""),
        st.get("weapon", ""), st.get("tier", 1), st.get("enhance", 0),
        name=st.get("name", ""), label=st.get("label", ""),
        level=st.get("level", 0), stars=st.get("stars", 0),
        resonance=bool(st.get("resonance")), actor_name=st.get("name", ""),
    )


def _pvp_open_rooms(db: dict, uid: str, now: int) -> list:
    """열린 대기방 목록 — 공개 정보만(방장 이름·세력·대표 장군·무기·강화)."""
    rooms = _pvp_rooms_map(db)
    out = []
    for code, room in rooms.items():
        if not isinstance(room, dict) or room.get("status") != "waiting":
            continue
        hs = room.get("host_stats") or {}
        out.append({
            "code": str(room.get("code") or code),
            "host_name": str(hs.get("name", "")),
            "host_faction": str(room.get("host_faction", "") or ""),
            "general": str(hs.get("label", "") or "무명 도객"),
            "general_name": str(hs.get("general", "") or ""),
            "general_grade": str(hs.get("grade", "") or ""),
            "weapon": str(hs.get("weapon", "") or ""),
            "enhance": _safe_int(hs.get("enhance", 0), 0),
            "tier": _safe_int(hs.get("tier", 1), 1),
            "created_at": _safe_int(room.get("created_at", 0), 0),
            "mine": room.get("host_uid") == uid,
            "invite_url": f"{ARENA_PATH}?room={room.get('code') or code}",
        })
    out.sort(key=lambda x: -x["created_at"])
    return out[:PVP_ROOM_MAX_OPEN_LIST]


def _pvp_my_room(db: dict, uid: str):
    """내가 대기 중/진행 중인 실시간 방 — 새로고침해도 이어서 볼 수 있게."""
    rooms = _pvp_rooms_map(db)
    cands = []
    for code, room in rooms.items():
        if not isinstance(room, dict) or room.get("status") not in ("waiting", "active"):
            continue
        role = _pvp_role(room, uid)
        if not role:
            continue
        touched = max(_safe_int(room.get("updated_at", 0), 0), _safe_int(room.get("created_at", 0), 0))
        cands.append((touched, str(room.get("code") or code), str(room.get("status")), role))
    if not cands:
        return None
    cands.sort(key=lambda t: -t[0])
    _t, code, status, role = cands[0]
    return {"code": code, "status": status, "role": role}


def _pvp_room_public(room: dict, uid: str, now: int) -> dict:
    """방 공개 뷰(내 관점) — 절대 상대의 수(opp_move)를 담지 않는다. 내 수(my_move)만."""
    code = str(room.get("code", "") or "")
    role = _pvp_role(room, uid)
    rnd = int(room.get("round", 1) or 1)
    status = str(room.get("status", "waiting"))
    me = role or "host"
    op = _pvp_other(me)
    my_sub = bool(role) and bool(room.get(f"{me}_move")) and int(room.get(f"{me}_move_round", 0) or 0) == rnd
    op_sub = bool(role) and bool(room.get(f"{op}_move")) and int(room.get(f"{op}_move_round", 0) or 0) == rnd
    deadline = _safe_int(room.get("turn_deadline", 0), 0)
    return {
        "code": code,
        "status": status,
        "round": rnd,
        "role": role,
        "my_role": role,
        "turn_deadline": deadline,
        "server_now": now,
        "turn_remaining": max(0, deadline - now) if status == "active" else 0,
        "my_submitted": bool(my_sub),
        "opp_submitted": bool(op_sub),
        "my_move": (room.get(f"{me}_move") if my_sub else None),
        "my_timeouts": (_safe_int(room.get(f"{me}_timeouts", 0), 0) if role else 0),
        "opp_timeouts": (_safe_int(room.get(f"{op}_timeouts", 0), 0) if role else 0),
        "host_name": str((room.get("host_stats") or {}).get("name", "")),
        "guest_name": str((room.get("guest_stats") or {}).get("name", "")) if room.get("guest_stats") else "",
        "created_at": _safe_int(room.get("created_at", 0), 0),
        "finished_at": _safe_int(room.get("finished_at", 0), 0),
        "settled": bool(room.get("settled")),
        "forfeit_by": str(room.get("forfeit_by", "") or ""),
        "invite_url": f"{ARENA_PATH}?room={code}",
    }


def _pvp_result_for(room: dict, side: str):
    """내 관점 결과 — 'win' | 'lose' | 'draw' | 'forfeit' | None."""
    if room.get("status") != "finished":
        return None
    me = side
    op = _pvp_other(side)
    fb = room.get("forfeit_by", "")
    if fb:
        return "forfeit" if fb == me else "win"
    winner = room.get("winner", "")
    if winner == me:
        return "win"
    if winner == op:
        return "lose"
    if winner == "draw":
        return "draw"
    return None


def _pvp_duel_view(room: dict, side: str):
    """/전장 프런트엔드가 기존 duel 뷰와 똑같이 그릴 수 있는 실시간 방 대결 뷰(내 시점 · 왼쪽=나)."""
    if not side:
        return None
    me, op = side, _pvp_other(side)
    ms = room.get(f"{me}_stats") or {}
    os_ = room.get(f"{op}_stats") or {}
    if not os_:
        return None
    status = str(room.get("status", "waiting"))
    finished = status == "finished"
    mws = ms.get("weapon_skill") or {}
    ows = os_.get("weapon_skill") or {}

    def _wsl(ws):
        return f"{ws.get('skill', '')} {ws.get('scale_label', '')}".strip()

    return {
        "active": status == "active",
        "finished": finished,
        "result": _pvp_result_for(room, side),
        "mode": "pvp_live", "ranked": True, "pvp_live": True,
        "code": str(room.get("code", "") or ""),
        "tier": "",
        "round": int(room.get("round", 1) or 1),
        "opp_name": str(os_.get("name", "") or ""),
        "opp_label": str(os_.get("label", "무명 도객") or "무명 도객"),
        "my_label": str(ms.get("label", "무명 도객") or "무명 도객"),
        "my_name": str(ms.get("name", "") or ""),
        "my_general": str(ms.get("general", "") or ""),
        "enemy_general": str(os_.get("general", "") or ""),
        "my_skill": str(ms.get("skill", "") or ""),
        "enemy_skill": str(os_.get("skill", "") or ""),
        "my_weapon": str(ms.get("weapon", "") or ""),
        "enemy_weapon": str(os_.get("weapon", "") or ""),
        "my_ws_label": _wsl(mws),
        "enemy_ws_label": _wsl(ows),
        "my_ws_skill": str(mws.get("skill", "") or ""),
        "my_ws_color": str(mws.get("color", "#94a3b8") or "#94a3b8"),
        "enemy_ws_skill": str(ows.get("skill", "") or ""),
        "my_color": str(ms.get("color", "#94a3b8") or "#94a3b8"),
        "enemy_color": str(os_.get("color", "#94a3b8") or "#94a3b8"),
        "my_enhance": _safe_int(ms.get("enhance", 0), 0),
        "enemy_enhance": _safe_int(os_.get("enhance", 0), 0),
        "my_resonance": bool(ms.get("resonance")),
        "cue_kind": "",
        "my_hp": max(0, _safe_int(room.get(f"{me}_hp", 0), 0)),
        "my_max_hp": max(1, _safe_int(room.get(f"{me}_max_hp", 1), 1)),
        "enemy_hp": max(0, _safe_int(room.get(f"{op}_hp", 0), 0)),
        "enemy_max_hp": max(1, _safe_int(room.get(f"{op}_max_hp", 1), 1)),
        "my_qi": max(0, _safe_int(room.get(f"{me}_qi", 0), 0)),
        "enemy_qi": max(0, _safe_int(room.get(f"{op}_qi", 0), 0)),
        "enemy_intent": "", "enemy_cue": "",
        "reward": (room.get(f"reward_{me}") if finished else None),
        "last_event": None,
        "frame_url": "",
        "duel_bg_key": "duel_imperial",
        "duel_bg_label": DUEL_STAGE_INFO["duel_imperial"]["label"],
        "fighters": {"left": _pvp_rig(room, me), "right": _pvp_rig(room, op)},
    }


def _pvp_event_for(room: dict, side: str):
    """마지막 합 이벤트를 '내 시점(왼쪽=나)'으로 미러링해 돌려준다. 상대 수는 합 판정 뒤에만 공개된다."""
    if not side:
        return None
    me, op = side, _pvp_other(side)
    ms = room.get(f"{me}_stats") or {}
    os_ = room.get(f"{op}_stats") or {}
    if not os_:
        return None
    finished = room.get("status") == "finished"
    result = _pvp_result_for(room, side)
    mws = ms.get("weapon_skill") or {}

    def _base():
        return {
            "my_skill": str(ms.get("skill", "") or ""),
            "enemy_skill": str(os_.get("skill", "") or ""),
            "my_weapon_skill": {"name": str(mws.get("skill", "") or ""),
                                "color": str(mws.get("color", "#94a3b8") or "#94a3b8"),
                                "badge": str(mws.get("scale_label", "") or "")},
            "my_enhance": _safe_int(ms.get("enhance", 0), 0),
            "enemy_enhance": _safe_int(os_.get("enhance", 0), 0),
            "my_hp": max(0, _safe_int(room.get(f"{me}_hp", 0), 0)),
            "my_max_hp": max(1, _safe_int(room.get(f"{me}_max_hp", 1), 1)),
            "enemy_hp": max(0, _safe_int(room.get(f"{op}_hp", 0), 0)),
            "enemy_max_hp": max(1, _safe_int(room.get(f"{op}_max_hp", 1), 1)),
            "my_qi": max(0, _safe_int(room.get(f"{me}_qi", 0), 0)),
            "enemy_qi": max(0, _safe_int(room.get(f"{op}_qi", 0), 0)),
            "enemy_intent": "", "enemy_cue": "",
            "weapon_skill_fx": None, "enemy_weapon_skill_fx": None,
            "frame_url": "",
        }

    fb = room.get("forfeit_by", "")
    if fb:
        ev = _base()
        mine = fb == me
        ev.update({
            "round": max(1, _safe_int(room.get("round", 1), 1)),
            "my_move": "포기" if mine else "",
            "enemy_move": "" if mine else "포기",
            "clash_type": "포기",
            "dmg_to_enemy": 0, "dmg_to_me": 0,
            "crit": False, "enemy_crit": False, "dodge": False, "enemy_dodge": False,
            "skill_banner": "",
            "log_lines": ([f"🏳️ 기권 — {os_.get('name', '상대')}에게 검을 거두었습니다. (검·영지·병력 손실 없음)"]
                          if mine else
                          [f"🏆 {os_.get('name', '상대')}의 기권으로 승리했습니다!"]),
            "finished": True,
            "result": result,
            "reward": (room.get(f"reward_{me}") if finished else None),
        })
        return ev

    ev0 = room.get("last_event")
    if not isinstance(ev0, dict):
        return None
    ev = _base()
    ws0 = ev0.get("ws_fx") or {}
    mine_ws = ws0.get(me) if isinstance(ws0, dict) else None
    theirs_ws = ws0.get(op) if isinstance(ws0, dict) else None
    if mine_ws:
        ev["weapon_skill_fx"] = {"name": str(mine_ws.get("name", "") or ""), "color": str(mine_ws.get("color", "#fde68a") or "#fde68a"), "side": "me"}
    elif theirs_ws:
        ev["weapon_skill_fx"] = {"name": str(theirs_ws.get("name", "") or ""), "color": str(theirs_ws.get("color", "#fde68a") or "#fde68a"), "side": "enemy"}
    ev.update({
        "round": int(ev0.get("round", 1) or 1),
        "my_move": str(ev0.get(f"{me}_move", "") or ""),
        "enemy_move": str(ev0.get(f"{op}_move", "") or ""),
        "clash_type": str(ev0.get("clash_type", "일반") or "일반"),
        "dmg_to_enemy": max(0, _safe_int(ev0.get(f"dmg_to_{op}", 0), 0)),
        "dmg_to_me": max(0, _safe_int(ev0.get(f"dmg_to_{me}", 0), 0)),
        "crit": bool(ev0.get(f"{me}_crit")),
        "enemy_crit": bool(ev0.get(f"{op}_crit")),
        "dodge": bool(ev0.get(f"{me}_dodged")),
        "enemy_dodge": bool(ev0.get(f"{op}_dodged")),
        "skill_banner": str(ev0.get("skill_banner", "") or ""),
        "log_lines": [str(x) for x in (ev0.get("log") or [])],
        "my_hp": max(0, _safe_int(ev0.get(f"{me}_hp", ev["my_hp"]), 0)),
        "my_max_hp": max(1, _safe_int(ev0.get(f"{me}_max_hp", ev["my_max_hp"]), 1)),
        "enemy_hp": max(0, _safe_int(ev0.get(f"{op}_hp", ev["enemy_hp"]), 0)),
        "enemy_max_hp": max(1, _safe_int(ev0.get(f"{op}_max_hp", ev["enemy_max_hp"]), 1)),
        "my_qi": max(0, _safe_int(ev0.get(f"{me}_qi", ev["my_qi"]), 0)),
        "enemy_qi": max(0, _safe_int(ev0.get(f"{op}_qi", ev["enemy_qi"]), 0)),
        "finished": bool(ev0.get("finished")) or finished,
        "result": result,
        "reward": (room.get(f"reward_{me}") if finished else None),
    })
    return ev


def _pvp_create_room(db: dict, uid: str, player: dict, now: int):
    """방 만들기 — waiting 방 생성, 내 이전 대기방은 취소. 티켓은 아직 소모하지 않는다."""
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    if duel_remaining(player, now) <= 0:
        return False, (f"⏳ 오늘의 유저 대결 {DAILY_DUEL_LIMIT}회를 모두 마치셨습니다. "
                       f"(연습 수련은 별도 {DUEL_AI_DAILY_LIMIT}회 가능) 자정(KST)에 다시 검을 들 수 있습니다."), None
    for r2 in rooms.values():
        if not isinstance(r2, dict):
            continue
        if r2.get("status") == "active" and _pvp_role(r2, uid):
            return False, "이미 진행 중인 실시간 대결이 있습니다. 먼저 그 방을 마치거나 기권하십시오.", None
    # 같은 주군이 열어 둔 이전 대기방은 깔끔하게 취소 (티켓 소모 없음)
    for r2 in rooms.values():
        if isinstance(r2, dict) and r2.get("status") == "waiting" and r2.get("host_uid") == uid:
            r2["status"] = "cancelled"
            r2["updated_at"] = now
    stats = copy.deepcopy(duel_player_stats(player))
    stats["name"] = str(player.get("name", stats.get("name", "무명")) or "무명")
    fx = stats.get("fx") or {}
    code = _pvp_new_code(rooms)
    room = {
        "code": code, "status": "waiting", "created_at": now, "updated_at": now, "finished_at": 0,
        "host_uid": uid, "host_faction": str(player.get("faction", "") or ""),
        "guest_uid": "", "guest_faction": "",
        "host_stats": stats, "guest_stats": None,
        "host_hp": int(stats["hp"]), "host_max_hp": int(stats["hp"]), "host_qi": int(fx.get("start_qi", 0) or 0),
        "guest_hp": 0, "guest_max_hp": 0, "guest_qi": 0,
        "round": 0, "turn_deadline": 0,
        "host_move": "", "guest_move": "", "host_move_round": 0, "guest_move_round": 0,
        "host_timeouts": 0, "guest_timeouts": 0,
        "last_event": None, "settled": False, "winner": "", "forfeit_by": "",
        "reward_host": None, "reward_guest": None,
    }
    rooms[code] = room
    return True, room, code


def _pvp_join_room(db: dict, uid: str, player: dict, now: int, code: str):
    """코드 입장 — waiting 방을 active 로 전환. 이 순간 양쪽 하루 유저 대결 1회씩 차감."""
    code = str(code or "").strip().upper()
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    room = rooms.get(code)
    if not isinstance(room, dict):
        return False, "❌ 그 코드의 방을 찾을 수 없습니다. (오래된 대기방은 15분 뒤 자동 정리됩니다)", "room_not_found"
    if room.get("status") == "waiting" and room.get("host_uid") == uid:
        return False, "자기 방에는 입장할 수 없습니다 — 초대 코드를 상대에게 보내십시오.", "self_join"
    if room.get("status") == "active":
        if _pvp_role(room, uid):
            return True, room, ""  # 이미 참가 중 — 재접속
        return False, "이미 대결이 시작된 방입니다.", "room_active"
    if room.get("status") != "waiting":
        return False, "이미 종료된 방입니다.", "room_closed"
    host_uid = room.get("host_uid", "")
    host_raw = db.get(host_uid) if host_uid and host_uid not in NON_PLAYER_DB_KEYS else None
    if not uid or host_uid in NON_PLAYER_DB_KEYS or not _is_player_entry(host_uid, host_raw):
        room["status"] = "cancelled"
        room["updated_at"] = now
        return False, "방장이 없어 방이 닫혔습니다.", "host_missing"
    host_player = normalize_player(db[host_uid], now)
    _duel_ensure_day(host_player, now)
    _duel_season_reset_check(host_player, now)
    if duel_remaining(player, now) <= 0:
        return False, (f"⏳ 오늘의 유저 대결 {DAILY_DUEL_LIMIT}회를 모두 마치셨습니다. "
                       f"(연습 수련은 별도 {DUEL_AI_DAILY_LIMIT}회 가능) 자정(KST)에 다시 검을 들 수 있습니다."), "no_ticket"
    if duel_remaining(host_player, now) <= 0:
        return False, "상대 주군의 오늘 유저 대결 횟수가 모두 소진되어 입장할 수 없습니다.", "host_no_ticket"
    gstats = copy.deepcopy(duel_player_stats(player))
    gstats["name"] = str(player.get("name", gstats.get("name", "무명")) or "무명")
    gfx = gstats.get("fx") or {}
    hfx = (room.get("host_stats") or {}).get("fx") or {}
    room["guest_uid"] = uid
    room["guest_faction"] = str(player.get("faction", "") or "")
    room["guest_stats"] = gstats
    room["guest_max_hp"] = int(gstats["hp"])
    room["guest_hp"] = int(gstats["hp"])
    room["guest_qi"] = int(gfx.get("start_qi", 0) or 0)
    room["host_hp"] = int(room.get("host_max_hp", 1) or 1)
    room["host_qi"] = int(hfx.get("start_qi", 0) or 0)
    room["status"] = "active"
    room["round"] = 1
    room["turn_deadline"] = now + PVP_ROOM_TURN_SECONDS
    room["host_move"] = ""
    room["guest_move"] = ""
    room["host_move_round"] = 0
    room["guest_move_round"] = 0
    room["host_timeouts"] = 0
    room["guest_timeouts"] = 0
    room["last_event"] = None
    room["settled"] = False
    room["winner"] = ""
    room["forfeit_by"] = ""
    room["reward_host"] = None
    room["reward_guest"] = None
    room["updated_at"] = now
    room["finished_at"] = 0
    # [v1.8.4] 대결이 실제로 시작(active)될 때만 양쪽 하루 유저 대결 1회 차감 — 취소된 대기방은 티켓을 쓰지 않는다
    for p in (host_player, player):
        p["duel_count"] = _safe_int(p.get("duel_count", 0), 0) + 1
        p["duel_season_plays"] = _safe_int(p.get("duel_season_plays", 0), 0) + 1
    return True, room, ""


def _pvp_cancel_room(db: dict, uid: str, now: int, code: str):
    """방장이 waiting 방을 취소 — 티켓 소모 0."""
    code = str(code or "").strip().upper()
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    room = rooms.get(code)
    if not isinstance(room, dict):
        return False, "그 코드의 방을 찾을 수 없습니다.", "room_not_found"
    if _pvp_role(room, uid) != "host":
        return False, "방장만 대기방을 취소할 수 있습니다.", "not_host"
    if room.get("status") != "waiting":
        return False, "이미 시작된 대결은 취소할 수 없습니다 — 대결 중에는 기권을 사용하십시오.", "not_waiting"
    room["status"] = "cancelled"
    room["updated_at"] = now
    return True, room, ""


def _pvp_room_forfeit_side(room: dict, side: str, now: int, reason: str = "forfeit") -> None:
    if room.get("status") == "finished":
        return
    room["status"] = "finished"
    room["forfeit_by"] = side
    room["winner"] = _pvp_other(side)
    room["reason"] = reason
    room["finished_at"] = now
    room["updated_at"] = now
    room["host_move"] = ""
    room["guest_move"] = ""
    room["host_move_round"] = 0
    room["guest_move_round"] = 0


def _pvp_room_settle(db: dict, room: dict, now: int) -> None:
    """정산 멱등 — settled 플래그로 두 번 지급하지 않는다. 양쪽 모두 PvP 보상·관직 Elo 정산.
    [v2.3.0] 실시간 방은 양쪽 다 실제로 참전 → 양쪽 관직 레이팅·장수 기록을 각각 상대의 사전 스냅샷으로 갱신한다."""
    if room.get("settled"):
        return
    room["settled"] = True
    winner = room.get("winner", "")
    fb = room.get("forfeit_by", "")
    pre = {}
    for side in ("host", "guest"):
        uid = str(room.get(f"{side}_uid", "") or "")
        raw = db.get(uid) if (uid and uid not in NON_PLAYER_DB_KEYS) else None
        if uid and uid not in NON_PLAYER_DB_KEYS and _is_player_entry(uid, raw):
            pp = normalize_player(db[uid], now)
            pre[side] = _duel_opponent_snapshot(pp, uid)
    for side in ("host", "guest"):
        uid = str(room.get(f"{side}_uid", "") or "")
        raw = db.get(uid) if (uid and uid not in NON_PLAYER_DB_KEYS) else None
        if not uid or uid in NON_PLAYER_DB_KEYS or not _is_player_entry(uid, raw):
            room[f"reward_{side}"] = None
            continue
        p = normalize_player(db[uid], now)
        _duel_ensure_day(p, now)
        _duel_season_reset_check(p, now)
        opp_name = str(((room.get(f"{_pvp_other(side)}_stats") or {}).get("name", "")) or "")
        sess = {"mode": "pvp", "opp_name": opp_name, "tier_key": "pvp"}
        won = (winner == side) and winner in ("host", "guest")
        rw = _duel_finish(p, sess, won, now, opp_ctx=pre.get(_pvp_other(side)), live_room=True,
                          draw=(winner == "draw"), forfeit=(fb == side), db=db)
        if winner == "draw":
            rw["draw"] = True
        if fb == side:
            rw["forfeit"] = True
        rw["live"] = True
        room[f"reward_{side}"] = rw
    room["updated_at"] = now


def _pvp_submit_move(db: dict, uid: str, player: dict, now: int, code: str, move: str):
    """무공 제출 — 내 선택만 저장. 양쪽 다 제출됐을 때만(또는 30초 마감) 합을 판정한다.
    반환: (ok, error, status, room). status ∈ 'waiting_opponent'|'already_submitted'|'resolved'|error_code."""
    code = str(code or "").strip().upper()
    move = str(move or "").strip()
    if move == "검기":
        move = "필살기"
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    room = rooms.get(code)
    if not isinstance(room, dict):
        return False, "그 코드의 방을 찾을 수 없습니다.", "room_not_found", None
    role = _pvp_role(room, uid)
    if not role:
        return False, "이 방의 참가자가 아닙니다.", "not_participant", room
    if room.get("status") != "active":
        return False, "진행 중인 대결이 아닙니다.", "not_active", room
    if move not in PVP_ROOM_MOVES:
        return False, "무공은 '강격' · '방비' · '속격' · '필살기' 중에서 고르십시오.", "bad_move", room
    # 30초 마감이 지났으면 먼저 합을 정리(제출 안 한 쪽은 '방비') — 그 뒤 내 새 제출은 다음 합에 적용
    if now >= _safe_int(room.get("turn_deadline", 0), 0):
        _pvp_room_resolve_round(room, now, timed_out=True)
        if room.get("status") == "finished":
            _pvp_room_settle(db, room, now)
            return True, "", "resolved", room
    rnd = int(room.get("round", 1) or 1)
    already = bool(room.get(f"{role}_move")) and int(room.get(f"{role}_move_round", 0) or 0) == rnd
    if already:
        room["updated_at"] = now
        return True, "", "already_submitted", room
    if move == "필살기" and _safe_int(room.get(f"{role}_qi", 0), 0) < DUEL_QI_MAX:
        return False, (f"검기가 부족합니다 ({_safe_int(room.get(f'{role}_qi', 0), 0)}/{DUEL_QI_MAX}) "
                       "— 강격·방비로 검기를 모으십시오."), "no_qi", room
    room[f"{role}_move"] = move
    room[f"{role}_move_round"] = rnd
    room["updated_at"] = now
    op = _pvp_other(role)
    opp_sub = bool(room.get(f"{op}_move")) and int(room.get(f"{op}_move_round", 0) or 0) == rnd
    if opp_sub:
        _pvp_room_resolve_round(room, now, timed_out=False)
        if room.get("status") == "finished":
            _pvp_room_settle(db, room, now)
        return True, "", "resolved", room
    return True, "", "waiting_opponent", room


def _pvp_forfeit_room(db: dict, uid: str, now: int, code: str):
    """기권 — 기권한 쪽 패배, 상대 승리, 양쪽 보상·시즌 점수 정산(멱등)."""
    code = str(code or "").strip().upper()
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    room = rooms.get(code)
    if not isinstance(room, dict):
        return False, "그 코드의 방을 찾을 수 없습니다.", "room_not_found", None
    role = _pvp_role(room, uid)
    if not role:
        return False, "이 방의 참가자가 아닙니다.", "not_participant", room
    if room.get("status") == "finished":
        return True, "", "already_finished", room
    if room.get("status") != "active":
        return False, "진행 중인 대결이 아닙니다.", "not_active", room
    _pvp_room_forfeit_side(room, role, now, reason="forfeit")
    _pvp_room_settle(db, room, now)
    return True, "", "", room


def _pvp_room_resolve_round(room: dict, now: int, timed_out: bool = False) -> dict:
    """실시간 방 1합 판정 — host/guest 완전 대칭(누가 왼쪽이어도 같은 공식·같은 결과).
    양쪽 제출 완료 또는 30초 마감(timed_out=True) 시 호출. 제출 안 한 쪽은 '방비'로 기본 처리.
    3연속 시간 초과 → 자동 기권. 반환: 이번 합의 대칭 결과 dict(last_event 로 저장)."""
    if room.get("status") != "active":
        return {}
    round_no = int(room.get("round", 1) or 1)
    sides = ("host", "guest")
    moves = {}
    for sd in sides:
        submitted = bool(room.get(f"{sd}_move")) and int(room.get(f"{sd}_move_round", 0) or 0) == round_no
        if submitted:
            moves[sd] = str(room.get(f"{sd}_move"))
            room[f"{sd}_timeouts"] = 0
        else:
            moves[sd] = "방비"
            room[f"{sd}_move"] = "방비"
            room[f"{sd}_move_round"] = round_no
            if timed_out:
                room[f"{sd}_timeouts"] = _safe_int(room.get(f"{sd}_timeouts", 0), 0) + 1
    for sd in sides:
        if timed_out and _safe_int(room.get(f"{sd}_timeouts", 0), 0) >= PVP_ROOM_TIMEOUT_FORFEIT:
            _pvp_room_forfeit_side(room, sd, now, reason="timeout")
            return {"round": round_no, "finished": True, "winner": room.get("winner", ""),
                    "forfeit_by": sd, "timeout_forfeit": True}

    C = {}
    for sd in sides:
        st = dict(room.get(f"{sd}_stats") or {})
        fx = dict(st.get("fx") or {})
        ws = dict(st.get("weapon_skill") or {})
        mv = moves[sd] if moves[sd] in PVP_ROOM_MOVES else "방비"
        C[sd] = {
            "side": sd, "st": st, "fx": fx, "ws": ws, "move": mv,
            "hp": max(0, int(room.get(f"{sd}_hp", 0) or 0)),
            "max": max(1, int(room.get(f"{sd}_max_hp", 1) or 1)),
            "qi": max(0, int(room.get(f"{sd}_qi", 0) or 0)),
        }

    def nm(sd):
        return str(C[sd]["st"].get("name", "") or ("주군" if sd == "host" else "상대"))

    def josa(name, a, b):
        return _josa(name, a, b)

    # 필살기는 검기 3을 소모해야 한다 (부족하면 강격으로 대체)
    for sd in sides:
        if C[sd]["move"] == "필살기" and C[sd]["qi"] < DUEL_QI_MAX:
            C[sd]["move"] = "강격"
    mh, mg = C["host"]["move"], C["guest"]["move"]

    # 장료 '합비야습' — 첫 합 상대 스킬 억제 (양쪽이 동시에 발동하면 서로 상쇄)
    sup_h = bool(C["host"]["fx"].get("suppress_enemy")) and round_no == 1
    sup_g = bool(C["guest"]["fx"].get("suppress_enemy")) and round_no == 1
    if sup_h and not sup_g:
        C["guest"]["fx"] = {}
    elif sup_g and not sup_h:
        C["host"]["fx"] = {}

    inc = {"host": 0.0, "guest": 0.0}     # 확정 피해 (감소 반영 후)
    extra = {"host": 0.0, "guest": 0.0}   # 추가타 (2연타·흑사 꿰뚫기 등)
    burn = {"host": 0, "guest": 0}        # 화상 피해
    qi_gain = {"host": 0, "guest": 0}
    crit = {"host": False, "guest": False}
    dodged = {"host": False, "guest": False}
    ws_fx = {"host": None, "guest": None}
    log = []
    clash_type = "일반"
    skill_banner = ""
    banner = {"host": "", "guest": ""}

    ult = {"host": mh == "필살기", "guest": mg == "필살기"}
    ult_mult = {
        sd: DUEL_ULT_MULT * (1.0 + float(C[sd]["fx"].get("ult_coeff_pct", 0) or 0) / 100.0)
        for sd in sides
    }
    low_mult = {"host": 1.0, "guest": 1.0}
    for sd in sides:
        fx = C[sd]["fx"]
        if fx.get("low_hp_atk_mult") and C[sd]["hp"] * 100.0 <= C[sd]["max"] * float(fx.get("low_hp_atk_threshold", 45)):
            low_mult[sd] = float(fx["low_hp_atk_mult"])
    for sd in sides:
        if ult[sd]:
            C[sd]["qi"] = 0
            qi_gain[sd] = 0
            gname = str(C[sd]["st"].get("general", "") or "")
            skill_name = (((GENERALS.get(gname) or {}).get("skill") or "") if C[sd]["fx"] else "") or "필살검기"
            banner[sd] = skill_name + "!"
            wsu = C[sd]["ws"]
            if wsu.get("ult_pct"):
                ult_mult[sd] *= 1.0 + float(wsu["ult_pct"]) / 100.0
                ws_fx[sd] = {"name": wsu.get("skill", ""), "color": wsu.get("color", "#eab308")}
                log.append(f"🌞 태양 삼연광 — {nm(sd)}의 필살기 궤적이 태양처럼 타오릅니다! "
                           f"(필살기 피해 +{float(wsu['ult_pct']):g}% · {wsu.get('scale_label', '')})")
    skill_banner = banner["host"] or banner["guest"]

    # 태양 삼연광(삼첨도) — 이번 합 상대 회피 봉쇄
    seal_dodge = {"host": False, "guest": False}
    for sd in sides:
        wsu = C[sd]["ws"]
        if wsu.get("seal_proc_pct") and _rng() * 100.0 < float(wsu["seal_proc_pct"]):
            op = _pvp_other(sd)
            seal_dodge[op] = True
            ws_fx[sd] = ws_fx[sd] or {"name": wsu.get("skill", ""), "color": wsu.get("color", "#eab308")}
            log.append(f"🌞 {nm(sd)}의 {wsu.get('skill', '태양 삼연광')} 발동 — {nm(op)}의 그림자가 태양빛에 얼어붙어 "
                       f"회피할 수 없습니다! ({wsu.get('scale_label', '')})")

    def _roll_crit(sd):
        return _rng() * 100.0 < float(C[sd]["st"].get("crit", 0) or 0)

    def _dodge_roll(sd):
        dp = float(C[sd]["fx"].get("dodge_pct", 0) or 0)
        if dp <= 0:
            return False
        return _rng() * 100.0 < dp

    def _apply_hit(att, deff, raw, is_crit, label, is_ult=False, no_dodge=False):
        if not is_ult and not no_dodge and _dodge_roll(deff):
            log.append(f"💨 {label} — {nm(deff)}{josa(nm(deff), '이', '가')} 몸을 비틀어 피했습니다! (회피!)")
            dodged[deff] = True
            return 0.0, True
        final = _duel_mitigate(C[deff]["st"], raw, C[deff]["hp"], C[deff]["max"], is_crit)
        final = int(round(final))
        dfx = C[deff]["fx"]
        if C[deff]["hp"] - final <= 0 and dfx.get("crit_survive") and is_crit:
            final = max(0, C[deff]["hp"] - 1)
            log.append(f"🔥 {nm(deff)}의 「불굴의 상흔」 발동 — 치명타를 버텨내고 1의 체력으로 서 있습니다!")
        return float(final), False

    def _dmg(att, deff, mult, ignore=0.0, deff_hp=None, deff_max=None):
        return _duel_damage(C[att]["st"], C[deff]["st"], mult, ignore,
                            C[deff]["hp"] if deff_hp is None else deff_hp,
                            C[deff]["max"] if deff_max is None else deff_max)

    def _crit_dmg(sd):
        return float(C[sd]["st"].get("crit_dmg", 0.6) or 0.6)

    # ── ① 같은 무공 → 칼날 격돌 ──
    if mh == mg and mh in DUEL_MOVES:
        clash_type = "격돌"
        pow_ = {}
        for sd in sides:
            st = C[sd]["st"]
            fx = C[sd]["fx"]
            cmult = 1.0 + float(C[sd]["ws"].get("clash_pct", 0) or 0) / 100.0
            pw = (float(st.get("atk", 50)) + float(st.get("enhance", 0) or 0) * 6.0
                  + (15.0 if fx.get("first_strike") else 0.0) + float(fx.get("clash_bonus", 0) or 0)) * cmult
            pow_[sd] = pw * _duel_rng_between(0.9, 1.1)
        log.append(f"⚔️ 칼날 격돌! 양측의 {mh}{josa(mh, '이', '가')} 정면에서 맞부딪칩니다 — 금속성이 사방으로 튀습니다!")
        for sd in sides:
            if C[sd]["ws"].get("clash_pct"):
                ws_fx[sd] = ws_fx[sd] or {"name": C[sd]["ws"].get("skill", ""), "color": C[sd]["ws"].get("color", "#ef4444")}
                log.append(f"🔥 {nm(sd)}의 {C[sd]['ws'].get('skill', '화극 파쇄격')} — 격돌 위력 +{float(C[sd]['ws']['clash_pct']):g}%! "
                           f"({C[sd]['ws'].get('scale_label', '')})")
        if abs(pow_["host"] - pow_["guest"]) <= max(1.0, (pow_["host"] + pow_["guest"]) * 0.02):
            inc["host"] += float(int(round(_dmg("guest", "host", DUEL_CLASH_CHIP * 0.5))))
            inc["guest"] += float(int(round(_dmg("host", "guest", DUEL_CLASH_CHIP * 0.5))))
            log.append("🔥 팽팽한 힘겨루기 끝에 양측이 동시에 뒤로 밀려납니다!")
        elif pow_["host"] >= pow_["guest"]:
            d = float(int(round(_dmg("host", "guest", DUEL_CLASH_CHIP))))
            inc["guest"] += d
            log.append(f"💥 {nm('host')}{josa(nm('host'), '이', '가')} 격돌에서 밀어붙여 {nm('guest')}{josa(nm('guest'), '을', '를')} 뒤로 밀어냈습니다! (-{int(d)})")
        else:
            d = float(int(round(_duel_mitigate(C["host"]["st"], _dmg("guest", "host", DUEL_CLASH_CHIP),
                                               C["host"]["hp"], C["host"]["max"], False))))
            inc["host"] += d
            log.append(f"💥 {nm('guest')}의 격돌이 무거워 {nm('host')}{josa(nm('host'), '이', '가')} 뒤로 밀렸습니다! (-{int(d)})")
        if mh == "강격":
            qi_gain["host"] += 1
            qi_gain["guest"] += 1
        elif mh == "방비":
            for sd in sides:
                qi_gain[sd] += 1 + int(C[sd]["fx"].get("guard_extra_qi", 0) or 0)

    # ── ② 필살기 (한쪽 또는 양쪽) ──
    elif ult["host"] or ult["guest"]:
        ignore = {sd: min(100.0, 40.0 + float(C[sd]["fx"].get("ignore_def_pct", 0) or 0)) for sd in sides}
        if ult["host"] and ult["guest"]:
            clash_type = "필살기 격돌"
            log.append(f"🌋 필살기 격돌! {skill_banner} 양측의 필살기가 충돌해 하늘이 갈라집니다!")
            if float(C["host"]["st"].get("atk", 50)) * ult_mult["host"] >= float(C["guest"]["st"].get("atk", 50)) * ult_mult["guest"]:
                win_s, lose_s = "host", "guest"
            else:
                win_s, lose_s = "guest", "host"
            d_l = float(int(round(_dmg(win_s, lose_s, ult_mult[win_s] * 0.7, ignore[win_s]) * low_mult[win_s])))
            d_w = float(int(round(_duel_mitigate(C[win_s]["st"], _dmg(lose_s, win_s, ult_mult[lose_s] * 0.3, ignore[lose_s]),
                                                C[win_s]["hp"], C[win_s]["max"], False))))
            inc[lose_s] += d_l
            inc[win_s] += d_w
            log.append(f"🌀 {nm(win_s)}의 {banner[win_s] or '필살기'}이(가) {nm(lose_s)}을(를) 가릅니다! (-{int(d_l)})")
            log.append(f"🌀 {nm(lose_s)}의 {banner[lose_s] or '필살기'}에 {nm(win_s)}이(가) 밀립니다! (-{int(d_w)})")
        else:
            clash_type = "필살기"
            A = "host" if ult["host"] else "guest"
            D = _pvp_other(A)
            raw = _dmg(A, D, ult_mult[A], ignore[A]) * low_mult[A] * (1.0 + float(C[A]["fx"].get("basic_atk_pct", 0) or 0) / 100.0)
            if round_no == 1 and C[A]["fx"].get("first_clash_mult"):
                raw *= float(C[A]["fx"]["first_clash_mult"])
            if C[D]["move"] == "방비":
                raw *= 0.6
                log.append(f"🛡️ {nm(D)}{josa(nm(D), '이', '가')} 방비로 필살기를 받아냈지만 충격을 다 흘리지 못합니다!")
            crit_ok = _roll_crit(A)
            if crit_ok:
                crit[A] = True
                raw *= 1.0 + _crit_dmg(A)
            dealt, _dodged = _apply_hit(A, D, raw, crit_ok, banner[A] or "필살기", is_ult=True)
            inc[D] += dealt
            if crit_ok:
                log.append(f"✨ 치명타! {banner[A] or '필살기'}")
            log.append(f"🌀 {nm(A)}의 {banner[A] or '필살기'} 작렬! {nm(D)}에게 -{int(dealt)}의 강타!")
            if C[A]["fx"].get("burn_pct"):
                burn[D] += int(round(C[D]["max"] * float(C[A]["fx"]["burn_pct"]) / 100.0))
                log.append(f"🔥 적벽화검의 화상이 {nm(D)}을 태웁니다! 추가 피해 -{burn[D]}")
        for sd in sides:
            if C[sd]["move"] == "방비" and not ult[sd]:
                qi_gain[sd] = 1 + int(C[sd]["fx"].get("guard_extra_qi", 0) or 0)

    # ── ③ 강격 vs 방비 → 방비 파쇄! ──
    elif (mh == "강격" and mg == "방비") or (mh == "방비" and mg == "강격"):
        clash_type = "파쇄"
        A = "host" if mh == "강격" else "guest"
        D = _pvp_other(A)
        fx_a, ws_a = C[A]["fx"], C[A]["ws"]
        heavy_mult = DUEL_MOVE_DAMAGE["강격"] * DUEL_GUARD_BREAK
        heavy_mult *= 1.0 + (float(fx_a.get("heavy_pct", 0) or 0) + float(fx_a.get("basic_atk_pct", 0) or 0)) / 100.0
        heavy_mult *= low_mult[A]
        if round_no == 1 and fx_a.get("first_clash_mult"):
            heavy_mult *= float(fx_a["first_clash_mult"])
        ig = float(fx_a.get("ignore_def_pct", 0) or 0)
        if ws_a.get("ignore_def_pct"):
            ig = min(100.0, ig + float(ws_a["ignore_def_pct"]))
            ws_fx[A] = ws_fx[A] or {"name": ws_a.get("skill", ""), "color": ws_a.get("color", "#22d3ee")}
            log.append(f"🐉 {nm(A)}의 {ws_a.get('skill', '청룡 파천참')} — 강격이 {nm(D)} 방어의 "
                       f"{float(ws_a['ignore_def_pct']):g}%를 꿰뚫습니다! ({ws_a.get('scale_label', '')})")
        raw = _dmg(A, D, heavy_mult, ig)
        crit_ok = _roll_crit(A)
        if crit_ok:
            crit[A] = True
            raw *= 1.0 + _crit_dmg(A)
        dealt, _dodged = _apply_hit(A, D, raw, crit_ok, "강격")
        flame = float(ws_a.get("flame_bonus", 0) or 0)
        if flame:
            dealt += flame
            ws_fx[A] = ws_fx[A] or {"name": ws_a.get("skill", ""), "color": ws_a.get("color", "#ef4444")}
            log.append(f"🔥 {ws_a.get('skill', '화극 파쇄격')} — 방비를 부순 화염이 추가 피해 +{int(flame)}를 입힙니다! ({ws_a.get('scale_label', '')})")
        inc[D] += dealt
        log.append(f"🪓 방비 파쇄!! {nm(A)}의 강격이 {nm(D)}의 방진을 정면으로 부숩니다! -{int(dealt)}")
        if crit_ok:
            skill_banner = skill_banner or "치명타!"
            log.append(f"✨ {nm(A)}의 치명타!")
        qi_gain[A] = 1
        qi_gain[D] = 1 + int(C[D]["fx"].get("guard_extra_qi", 0) or 0)

    # ── ④ 속격 vs 강격 → 선수 필중! ──
    elif (mh == "속격" and mg == "강격") or (mh == "강격" and mg == "속격"):
        clash_type = "선수"
        A = "host" if mh == "속격" else "guest"
        D = _pvp_other(A)
        fx_a, ws_a = C[A]["fx"], C[A]["ws"]
        quick_mult = DUEL_MOVE_DAMAGE["속격"] * 1.3
        quick_mult *= 1.0 + (float(fx_a.get("quick_pct", 0) or 0) + float(fx_a.get("basic_atk_pct", 0) or 0)) / 100.0
        quick_mult *= low_mult[A]
        raw = _dmg(A, D, quick_mult, float(fx_a.get("ignore_def_pct", 0) or 0))
        crit_ok = _roll_crit(A)
        if crit_ok:
            crit[A] = True
            raw *= 1.0 + _crit_dmg(A)
        dealt, _dodged = _apply_hit(A, D, raw, crit_ok, "속격", no_dodge=seal_dodge[D])
        inc[D] += dealt
        if dealt > 0 and ws_a.get("proc_pct") and _rng() * 100.0 < float(ws_a["proc_pct"]):
            proc = round(dealt * float(ws_a.get("extra_pct", 30)) / 100.0)
            extra[D] += proc
            ws_fx[A] = ws_fx[A] or {"name": ws_a.get("skill", ""), "color": ws_a.get("color", "#a855f7")}
            log.append(f"🟣 {ws_a.get('skill', '흑사 연환돌')} 발동! 흑사가 {nm(D)}을 한 번 더 꿰뚫습니다! "
                       f"(+{int(proc)} · {ws_a.get('scale_label', '')})")
        log.append(f"⚡ 선수 필중! {nm(A)}의 속격이 {nm(D)}의 강격 허점을 찔러 꿰뚫습니다! -{int(dealt)}")
        if crit_ok:
            skill_banner = skill_banner or "치명타!"
            log.append(f"✨ {nm(A)}의 치명타!")

    # ── ⑤ 속격 vs 방비 → 반격! ──
    elif (mh == "속격" and mg == "방비") or (mh == "방비" and mg == "속격"):
        clash_type = "반격"
        Q = "host" if mh == "속격" else "guest"
        D = _pvp_other(Q)
        fx_q, ws_q = C[Q]["fx"], C[Q]["ws"]
        g_ws = C[D]["ws"]
        quick_mult = DUEL_MOVE_DAMAGE["속격"] * 0.4 * (1.0 + float(fx_q.get("quick_pct", 0) or 0) / 100.0)
        raw = _dmg(Q, D, quick_mult, 0)
        dealt, _dodged = _apply_hit(Q, D, raw, False, "속격", no_dodge=seal_dodge[D])
        inc[D] += dealt
        if dealt > 0 and ws_q.get("proc_pct") and _rng() * 100.0 < float(ws_q["proc_pct"]):
            proc = round(dealt * float(ws_q.get("extra_pct", 30)) / 100.0)
            extra[D] += proc
            ws_fx[Q] = ws_fx[Q] or {"name": ws_q.get("skill", ""), "color": ws_q.get("color", "#a855f7")}
            log.append(f"🟣 {ws_q.get('skill', '흑사 연환돌')} 발동! (+{int(proc)} · {ws_q.get('scale_label', '')})")
        counter_mult = DUEL_COUNTER_MULT * (1.0 + float(C[D]["fx"].get("guard_counter_pct", 0) or 0) / 100.0)
        if g_ws.get("counter_pct"):
            counter_mult *= 1.0 + float(g_ws["counter_pct"]) / 100.0
        counter_raw = _dmg(D, Q, counter_mult, float(C[D]["fx"].get("ignore_def_pct", 0) or 0))
        counter_dmg = float(int(round(counter_raw)))
        counter_dmg = float(int(round(_duel_mitigate(C[Q]["st"], counter_dmg, C[Q]["hp"], C[Q]["max"], False))))
        inc[Q] += counter_dmg
        log.append(f"🛡️ 반격! {nm(D)}{josa(nm(D), '이', '가')} 방비로 {nm(Q)}의 속격을 흘려내고 역으로 베어냅니다! "
                   f"({nm(Q)} 피해 -{int(counter_dmg)})")
        if g_ws.get("counter_pct"):
            ws_fx[D] = ws_fx[D] or {"name": g_ws.get("skill", ""), "color": g_ws.get("color", "#f97316")}
            log.append(f"⚡ {g_ws.get('skill', '뇌정 반격파')} — 반격 위력 +{float(g_ws['counter_pct']):g}%! ({g_ws.get('scale_label', '')})")
        if g_ws.get("qi_proc_pct") and _rng() * 100.0 < float(g_ws["qi_proc_pct"]):
            qi_gain[D] += 1
            ws_fx[D] = ws_fx[D] or {"name": g_ws.get("skill", ""), "color": g_ws.get("color", "#f97316")}
            log.append(f"⚡ {g_ws.get('skill', '뇌정 반격파')} — 뇌전이 검기에 번져 {nm(D)} 검기 +1 추가!")
        qi_gain[D] += 1 + int(C[D]["fx"].get("guard_extra_qi", 0) or 0)

    # ── ⑥ 방비 vs 방비 (또는 안전망 단독 공격) ──
    else:
        if mh == "방비" and mg == "방비":
            log.append(f"🛡️ {nm('host')}와(과) {nm('guest')}가 서로 방비를 굳히며 한 합을 흘려보냅니다.")
        else:
            A = "host" if mh in ("강격", "속격") else "guest"
            D = _pvp_other(A)
            mult = DUEL_MOVE_DAMAGE.get(C[A]["move"], 1.0)
            raw = _dmg(A, D, mult, float(C[A]["fx"].get("ignore_def_pct", 0) or 0))
            dealt, _dodged = _apply_hit(A, D, raw, False, str(C[A]["move"]), no_dodge=seal_dodge[D])
            inc[D] += dealt
            if C[A]["move"] == "강격":
                qi_gain[A] += 1
            log.append(f"⚔️ {nm(A)}의 {C[A]['move']}{josa(C[A]['move'], '이', '가')} {nm(D)}을 베어냅니다! -{int(dealt)}")

    # ── 태사자 '쌍극연격' — 일반 공격(강격·속격) 30% 확률 2연타 ──
    for sd in sides:
        op = _pvp_other(sd)
        if (C[sd]["move"] in ("강격", "속격") and C[sd]["fx"].get("double_hit_chance") and inc[op] > 0
                and clash_type in ("일반", "선수", "파쇄", "격돌")):
            if _rng() * 100.0 < float(C[sd]["fx"]["double_hit_chance"]):
                ex = round(inc[op] * 0.6)
                extra[op] += ex
                log.append(f"🌀 {nm(sd)}의 쌍극연격! 이어지는 두 번째 칼날이 {nm(op)}을 다시 후립니다! (-{int(ex)})")

    # ── 검기 반영 ──
    qi_after = {sd: (0 if ult[sd] else min(DUEL_QI_MAX, C[sd]["qi"] + qi_gain[sd])) for sd in sides}

    # ── 체력 반영 ──
    hp_new = {}
    for sd in sides:
        dmg_in = int(round(inc[sd])) + int(round(extra[sd])) + int(burn[sd])
        hp_new[sd] = max(0, C[sd]["hp"] - dmg_in)
    # 전위 '고래의 쌍극' — 맞고 살아 있으면 35% 확률 반격 (필살기 사용 시 제외)
    counter_ok = {}
    for sd in sides:
        fx = C[sd]["fx"]
        counter_ok[sd] = bool(inc[sd] > 0 and hp_new[sd] > 0 and fx.get("counter_chance") and not ult[sd]
                              and _rng() * 100.0 < float(fx["counter_chance"]))
    for sd in sides:
        if counter_ok[sd]:
            op = _pvp_other(sd)
            c2 = int(round(_dmg(sd, op, 0.5, 0, hp_new[op], C[op]["max"])))
            hp_new[op] = max(0, hp_new[op] - c2)
            log.append(f"💢 {nm(sd)}의 고래의 쌍극 — 반격의 일격! (-{c2})")

    # ── 승부 판정 ──
    finished = False
    winner = ""
    if hp_new["host"] <= 0 and hp_new["guest"] <= 0:
        finished = True
        winner = "host" if hp_new["host"] > hp_new["guest"] else ("guest" if hp_new["guest"] > hp_new["host"] else "draw")
    elif hp_new["guest"] <= 0:
        finished = True
        winner = "host"
    elif hp_new["host"] <= 0:
        finished = True
        winner = "guest"
    elif round_no >= PVP_ROOM_MAX_ROUNDS:
        finished = True
        hr = hp_new["host"] / float(C["host"]["max"])
        gr = hp_new["guest"] / float(C["guest"]["max"])
        winner = "host" if hr > gr else ("guest" if gr > hr else "draw")
    if finished:
        if winner == "draw":
            log.append("🤝 양측이 한계에 이르렀습니다 — 무승부!")
        else:
            lose_s = _pvp_other(winner)
            log.append(f"🏆 {nm(winner)} 승리! {nm(lose_s)}{josa(nm(lose_s), '을', '를')} 쓰러뜨렸습니다!")

    ev = {
        "round": round_no,
        "host_move": mh, "guest_move": mg,
        "clash_type": clash_type,
        "dmg_to_host": max(0, C["host"]["hp"] - hp_new["host"]),
        "dmg_to_guest": max(0, C["guest"]["hp"] - hp_new["guest"]),
        "host_crit": bool(crit["host"]), "guest_crit": bool(crit["guest"]),
        "host_dodged": bool(dodged["host"]), "guest_dodged": bool(dodged["guest"]),
        "skill_banner": skill_banner,
        "ws_fx": ws_fx,
        "log": log,
        "host_hp": hp_new["host"], "guest_hp": hp_new["guest"],
        "host_max_hp": C["host"]["max"], "guest_max_hp": C["guest"]["max"],
        "host_qi": qi_after["host"], "guest_qi": qi_after["guest"],
        "finished": finished, "winner": winner,
    }
    room["host_hp"] = hp_new["host"]
    room["guest_hp"] = hp_new["guest"]
    room["host_qi"] = qi_after["host"]
    room["guest_qi"] = qi_after["guest"]
    room["last_event"] = ev
    room["host_move"] = ""
    room["guest_move"] = ""
    room["host_move_round"] = 0
    room["guest_move_round"] = 0
    room["updated_at"] = now
    if finished:
        room["status"] = "finished"
        room["winner"] = winner
        room["finished_at"] = now
    else:
        room["round"] = round_no + 1
        room["turn_deadline"] = now + PVP_ROOM_TURN_SECONDS
    return ev


def _pvp_state_payload(db: dict, uid: str, player: dict, now: int, code: str):
    """GET /전장/pvp/state?code=XXXX — 내 관점 방 상태 + 마지막 합 이벤트(내 시점 미러)."""
    code = str(code or "").strip().upper()
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_rooms_map(db)
    room = rooms.get(code) if code else None
    if not isinstance(room, dict):
        return 404, {"ok": False, "error": "room_not_found",
                     "message": "방을 찾을 수 없습니다. (오래된 대기방은 자동 정리됩니다)",
                     "rooms": _pvp_open_rooms(db, uid, now)}
    role = _pvp_role(room, uid)
    if not role:
        return 403, {"ok": False, "error": "not_participant", "message": "이 방의 참가자가 아닙니다."}
    if room.get("status") == "active" and now >= _safe_int(room.get("turn_deadline", 0), 0):
        _pvp_room_resolve_round(room, now, timed_out=True)
        if room.get("status") == "finished":
            _pvp_room_settle(db, room, now)
    csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
    return 200, {
        "ok": True, "csrf": csrf,
        "room": _pvp_room_public(room, uid, now),
        "duel": _pvp_duel_view(room, role),
        "event": _pvp_event_for(room, role),
        "me": {"name": player.get("name", ""), "duel_remaining": duel_remaining(player, now)},
    }


def _pvp_rooms_payload(db: dict, uid: str, player: dict, now: int) -> dict:
    """GET /전장/pvp/rooms — 열린 대기방 목록(+내 방)."""
    _pvp_cleanup_rooms(db, now)
    return {"ok": True, "rooms": _pvp_open_rooms(db, uid, now), "my_room": _pvp_my_room(db, uid),
            "me": {"name": player.get("name", ""), "duel_remaining": duel_remaining(player, now)}}


def _cmd_duel_rooms(db: dict, player: dict, uid: str, now: int):
    """'비무방' · '천하비무 방' — 열린 실시간 대기방 목록 + /전장 링크 (기존 비동기 도전은 그대로)."""
    _duel_ensure_day(player, now)
    _pvp_cleanup_rooms(db, now)
    rooms = _pvp_open_rooms(db, uid, now)
    others = [r for r in rooms if not r.get("mine")]
    base = get_base_url()
    lines = [f"⚡ 실시간 비무방 — 열린 대기방 {len(others)}개"]
    if rooms:
        for r in rooms:
            lines.append(f"• {r['code']} — {r['host_name']} [{r['host_faction']}] · {r['general']} · "
                         f"{r['weapon']} +{r['enhance']}강" + (" (내 방)" if r.get("mine") else ""))
    else:
        lines.append("• 아직 열린 대기방이 없습니다. /전장에서 '방 만들기'로 첫 방을 열어 보십시오.")
    lines.append("")
    lines.append("입장: /전장 → ⚡ 실시간 유저 대결 → 4자리 코드 입력 또는 열린 방 [참가]")
    lines.append("※ 기존 '천하비무 <유저이름>' 비동기 스냅샷 도전도 그대로 동작합니다.")
    buttons = []
    if base.startswith("https://"):
        buttons.append(link_btn("전장 열기", f"{base}/전장"))
    else:
        buttons.append(btn("천하비무", "천하비무"))
    return kakao_card(
        title="⚡ 실시간 비무방 — 열린 대기방",
        description="방 코드를 알려 주거나 열린 대기방 [참가]로 바로 입장하십시오. 양쪽이 무공을 고르면 30초 안에 합이 판정됩니다.",
        image_url=scene_image_url("duel"),
        intro_text="\n".join(lines)[:1000],
        buttons=buttons,
        quick_replies=[qr("천하비무"), qr("천하비무 랭킹"), qr("내정보"), qr("/전장")],
    )


ARENA_LOGIN_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>삼국의 서막 — 천하의 전장</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; padding:14px 12px 40px; background:radial-gradient(120% 60% at 50% 0%, #241427 0%, #0b1020 55%, #070b16 100%); color:#e2e8f0;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif; min-height:100vh; }
  .wrap { max-width: 520px; margin: 0 auto; }
  .hero { position:relative; border-radius:18px; overflow:hidden; border:1px solid #3a2a54; margin-bottom:14px; box-shadow:0 14px 34px rgba(0,0,0,.5); }
  .hero-img { display:block; width:100%; aspect-ratio:2/1; object-fit:cover; }
  .hero-scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(7,11,22,.05) 0%, rgba(7,11,22,.25) 45%, rgba(11,16,32,.95) 100%); }
  .hero-text { position:absolute; left:0; right:0; bottom:0; padding:14px 16px 12px; }
  .hero-kicker { font-size:11px; letter-spacing:.14em; color:#fca5a5; margin-bottom:4px; }
  .hero-text h1 { font-size:23px; margin:0 0 5px; color:#fbbf24; text-shadow:0 2px 14px rgba(0,0,0,.8); }
  .hero-text p { margin:0; font-size:12.5px; color:#dbe4f3; line-height:1.5; }
  .hero-text p b { color:#fde68a; }
  .panel { background:rgba(17,26,51,.92); border:1px solid #2b3554; border-radius:16px; padding:15px; margin-bottom:12px; }
  .panel-title { font-size:14px; font-weight:800; color:#fbbf24; margin:0 0 4px; }
  label { display:block; font-size:13px; color:#cbd5e1; margin:12px 0 6px; font-weight:600; }
  input[type=text], input[type=password] { width:100%; padding:12px 13px; font-size:16px; border-radius:11px; background:#0b1020; color:#f8fafc; border:1px solid #334155; outline:none; }
  input:focus { border-color:#fbbf24; box-shadow:0 0 0 3px rgba(251,191,36,.16); }
  .hint { margin:7px 2px 0; font-size:12px; color:#94a3b8; line-height:1.55; }
  button { width:100%; margin-top:16px; padding:14px; font-size:16px; font-weight:800; border-radius:12px; border:0; background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; cursor:pointer; }
  .flash { padding:11px 13px; border-radius:11px; margin-bottom:12px; font-size:14px; line-height:1.5; }
  .flash.err { background:#3b1219; border:1px solid #7f1d1d; color:#fecaca; }
  a { color:#fbbf24; }
  .links { display:flex; gap:10px; justify-content:center; margin-top:14px; font-size:13px; }

  /* ══ [v1.9.0] 흑요석·화염 연무장 입장 ══ */
  :root { color-scheme: dark; --gold:#f4b242; --crimson:#e0412d; --line:#61312f; }
  body { background:radial-gradient(120% 60% at 50% 0%, #35120f 0%, #1a0d0f 48%, #0b0708 100%); background-attachment: fixed; color:#f3e6e1; }
  .hero { border-color:#7c2e24; box-shadow:0 14px 34px rgba(0,0,0,.6), 0 0 26px rgba(224,65,45,.2); }
  .hero-scrim { background:linear-gradient(180deg, rgba(10,5,6,.08) 0%, rgba(10,5,6,.28) 45%, rgba(26,13,15,.95) 100%); }
  .hero-kicker { color:#f4b242; }
  .hero-text h1 { color:#f4b242; text-shadow:0 2px 14px rgba(0,0,0,.85), 0 0 22px rgba(224,65,45,.45); }
  .hero-text p b { color:#ffd98a; }
  .panel { background:rgba(22,12,14,.9); border-color:#61312f; }
  .panel-title { color:#f4b242; }
  label { color:#d9c7c1; }
  input[type=text], input[type=password] { background:#110809; border-color:#5b2d28; color:#f3e6e1; }
  input:focus { border-color:#f4b242; box-shadow:0 0 0 3px rgba(244,178,66,.18); }
  .hint { color:#b9a7a2; }
  .hint b { color:#ffd98a; }
  button { background:linear-gradient(180deg,#f8d97e,#e8b948 55%,#b07f22); color:#231305; box-shadow:0 6px 18px rgba(176,127,34,.4); }
  .flash.err { background:#3a1613; border-color:#a13a2c; color:#ffd9cf; }
  a { color:#f4b242; }
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <img class="hero-img" src="/img/scene/duel.jpg" alt="달빛 아래 검을 맞부딪치는 두 장수">
    <div class="hero-scrim"></div>
    <div class="hero-text">
      <div class="hero-kicker">달빛 검무 · 천하비무 랭킹</div>
      <h1>삼국의 서막 · 천하의 전장</h1>
      <p>카카오톡에서 <b>군령 &lt;비밀번호&gt;</b>로 정한 비밀번호와 주군 이름으로 입장하십시오. (거래소와 같은 군령)</p>
    </div>
  </header>
  {% if msg %}<div class="flash err">{{ msg }}</div>{% endif %}
  <form class="panel" method="post" action="/전장/login" autocomplete="off">
    <div class="panel-title">⚔️ 전장 입장</div>
    <label for="name">주군 이름</label>
    <input id="name" name="name" type="text" placeholder="예: 왕항형주 (가운뎃점 없이 OK)" required maxlength="40" value="{{ name_value }}">
    <label for="password">군령 비밀번호</label>
    <input id="password" name="password" type="password" placeholder="군령 비밀번호 (4~20자)" required maxlength="40">
    <input id="room" name="room" type="hidden" value="{{ room_value }}">
    <button type="submit">전장으로 출정</button>
    <p class="hint">※ 군령을 잊었다면 카카오톡에서 <b>군령 &lt;새 비밀번호&gt;</b>로 다시 정하면 됩니다.</p>
  </form>
  <div class="links"><a href="/지도">🗺️ 천하 지도</a><a href="/거래소">🏪 웹 거래소</a></div>
</div>
</body>
</html>"""


ARENA_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>삼국의 서막 — 천하의 전장</title>
<style>
  :root { color-scheme: dark; --gold:#fbbf24; --panel:#111a33; --line:#2b3554; }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body { margin:0; padding:0; background:#070b16; color:#e2e8f0; font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif; }
  body { background:radial-gradient(130% 55% at 50% 0%, #1a1533 0%, #0b1020 50%, #070b16 100%); min-height:100vh; padding-bottom:36px; }
  .wrap { max-width: 620px; margin: 0 auto; padding: 8px 10px 20px; }
  .topbar { display:flex; align-items:center; gap:6px; flex-wrap:wrap; padding:6px 4px 8px; }
  .brand { font-weight:900; font-size:16px; color:var(--gold); letter-spacing:.02em; margin-right:auto; text-shadow:0 0 16px rgba(251,191,36,.35); }
  .chip { font-size:11.5px; padding:4px 8px; border-radius:99px; background:#131c38; border:1px solid var(--line); color:#cbd5e1; white-space:nowrap; }
  .chip b { color:#fde68a; }
  .icon-btn { background:#131c38; border:1px solid var(--line); color:#e2e8f0; border-radius:10px; padding:5px 9px; font-size:12.5px; cursor:pointer; text-decoration:none; }
  .me-line { display:flex; gap:6px; flex-wrap:wrap; padding:0 2px 8px; }
  .tabs { display:grid; grid-template-columns:repeat(3,1fr); gap:6px; margin:2px 0 10px; }
  .tab { padding:10px 4px; border-radius:12px; text-align:center; font-weight:800; font-size:13.5px; background:#101830; border:1px solid var(--line); color:#94a3b8; cursor:pointer; }
  .tab.on { background:linear-gradient(180deg,#3b2a14,#2a1c0c); color:#fde68a; border-color:#b45309; box-shadow:0 0 18px rgba(251,191,36,.18); }
  .panel { background:rgba(17,26,51,.9); border:1px solid var(--line); border-radius:14px; padding:10px; margin-bottom:10px; }
  .stage { position:relative; width:100%; aspect-ratio:2/1; border-radius:16px; overflow:hidden; border:1px solid #3a2a54; background:#0b1020; box-shadow:0 12px 30px rgba(0,0,0,.55); touch-action:manipulation; }
  .stage img.bg { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; user-select:none; pointer-events:none; }
  .stage canvas { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; }
  .stage.shake { will-change: transform; }
  .scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(5,8,18,.35) 0%, rgba(5,8,18,0) 30%, rgba(5,8,18,0) 62%, rgba(5,8,18,.7) 100%); pointer-events:none; }
  .fighter { position:absolute; bottom:6%; width:33%; transition: transform .16s ease-out; will-change: transform; }
  #fLeft { left:3%; } #fRight { right:3%; }
  .fighter .fcard { background:rgba(6,10,22,.72); border:1px solid rgba(148,163,184,.35); border-radius:10px; padding:5px 6px; backdrop-filter: blur(2px); }
  .fighter .fname { font-size:12.5px; font-weight:900; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .fighter .fgen { font-size:10.5px; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .fighter .fweapon { font-size:10px; color:#fde68a; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .fighter .fskill { font-size:10px; color:#93c5fd; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .hpbar { position:relative; height:11px; border-radius:99px; background:#0a1124; border:1px solid #334155; overflow:hidden; margin-top:4px; }
  .hp-trail { position:absolute; left:0; top:0; bottom:0; width:100%; background:linear-gradient(90deg,#fde68a,#fb923c); transition: width .75s cubic-bezier(.2,.8,.2,1) .12s; }
  .hp-fill { position:absolute; left:0; top:0; bottom:0; width:100%; background:linear-gradient(90deg,#22c55e,#4ade80); transition: width .16s ease-out; }
  #fRight .hp-fill { background:linear-gradient(90deg,#ef4444,#fb7185); }
  .hp-txt { font-size:10px; color:#e2e8f0; margin-top:2px; text-align:center; }
  .qis { display:flex; gap:4px; justify-content:center; margin-top:3px; }
  .qi { width:11px; height:11px; border-radius:50%; background:#1e293b; border:1px solid #475569; }
  .qi.on { background:radial-gradient(circle at 35% 30%, #a5f3fc, #0891b2); border-color:#67e8f9; box-shadow:0 0 8px #22d3ee; }
  .qi.full { animation: qiPulse .9s infinite alternate; }
  @keyframes qiPulse { from { box-shadow:0 0 6px #22d3ee; } to { box-shadow:0 0 16px #fde68a, 0 0 26px #f59e0b; } }
  .fLeftBar { display:flex; flex-direction:column; }
  .roundBadge { position:absolute; top:8px; left:50%; transform:translateX(-50%); background:rgba(6,10,22,.78); border:1px solid rgba(251,191,36,.55); color:#fde68a; font-weight:900; font-size:12.5px; padding:4px 12px; border-radius:99px; letter-spacing:.04em; white-space:nowrap; }
  .cueBox { position:absolute; top:34px; left:50%; transform:translateX(-50%); width:74%; text-align:center; font-size:11.5px; color:#fecaca; background:rgba(30,10,16,.72); border:1px solid rgba(248,113,113,.4); border-radius:10px; padding:4px 8px; line-height:1.35; }
  .cueBox:empty { display:none; }
  .cutin { position:absolute; inset:0; display:none; align-items:center; justify-content:center; flex-direction:column; background:linear-gradient(115deg, rgba(15,23,42,.88), rgba(120,20,20,.75)); z-index:6; pointer-events:none; overflow:hidden; }
  .cutin.show { display:flex; animation: cutinIn .95s ease-out forwards; }
  .cutin .k { font-size:11.5px; letter-spacing:.22em; color:#fde68a; opacity:.9; }
  .cutin .big { font-size:clamp(26px, 9vw, 44px); font-weight:900; color:#fff; text-shadow:0 0 22px #fb923c, 0 4px 0 #7f1d1d; letter-spacing:.03em; transform: skewX(-6deg); }
  .cutin .sub { font-size:13px; color:#fca5a5; font-weight:800; margin-top:2px; }
  .cutin::before { content:""; position:absolute; inset:-40%; background:repeating-linear-gradient(100deg, rgba(255,255,255,.0) 0 18px, rgba(255,255,255,.16) 18px 22px); animation: speedLines .5s linear infinite; }
  @keyframes cutinIn { 0% { opacity:0; transform:scale(1.25); } 12% { opacity:1; transform:scale(1); } 78% { opacity:1; } 100% { opacity:0; transform:scale(1.05); } }
  @keyframes speedLines { from { transform:translateX(-60px); } to { transform:translateX(60px); } }
  .wsBanner { position:absolute; top:18%; left:50%; transform:translate(-50%,-10px) scale(.8); opacity:0; font-weight:900; font-size:15px; padding:5px 12px; border-radius:99px; background:rgba(6,10,22,.85); border:2px solid #fff; white-space:nowrap; z-index:5; pointer-events:none; text-shadow:0 0 12px currentColor; }
  .wsBanner.show { animation: wsPop 1.15s ease-out forwards; }
  @keyframes wsPop { 0% { opacity:0; transform:translate(-50%,6px) scale(.7); } 15% { opacity:1; transform:translate(-50%,-6px) scale(1.08); } 70% { opacity:1; transform:translate(-50%,-6px) scale(1); } 100% { opacity:0; transform:translate(-50%,-18px) scale(1); } }
  .floatLayer { position:absolute; inset:0; pointer-events:none; overflow:hidden; z-index:4; }
  .dmg { position:absolute; font-weight:900; font-size:20px; color:#fff; text-shadow:0 2px 0 #7f1d1d, 0 0 12px rgba(0,0,0,.9); animation: dmgPop .95s ease-out forwards; white-space:nowrap; transform:translate(-50%,-50%); }
  .dmg.crit { color:#fde047; font-size:25px; text-shadow:0 2px 0 #7c2d12, 0 0 16px #f59e0b; }
  .dmg.miss { color:#93c5fd; font-size:17px; text-shadow:0 1px 0 #1e3a8a; }
  .dmg.heal { color:#86efac; font-size:16px; }
  .dmg.skill { color:#f0abfc; font-size:18px; }
  @keyframes dmgPop { 0% { opacity:0; transform:translate(-50%,-30%) scale(.5); } 15% { opacity:1; transform:translate(-50%,-60%) scale(1.25); } 35% { transform:translate(-50%,-70%) scale(1); } 100% { opacity:0; transform:translate(-50%,-150%) scale(.9); } }
  .resultBanner { position:absolute; left:50%; top:42%; transform:translate(-50%,-50%) scale(.7); opacity:0; font-size:clamp(28px,10vw,46px); font-weight:900; z-index:7; pointer-events:none; letter-spacing:.04em; text-shadow:0 4px 0 rgba(0,0,0,.6), 0 0 30px currentColor; }
  .resultBanner.show { animation: resIn .9s ease-out forwards; }
  @keyframes resIn { 0% { opacity:0; transform:translate(-50%,-50%) scale(1.8) rotate(-6deg); } 20% { opacity:1; transform:translate(-50%,-50%) scale(1) rotate(-3deg); } 80% { opacity:1; } 100% { opacity:0; transform:translate(-50%,-60%) scale(1.05); } }
  .row { display:flex; gap:6px; flex-wrap:wrap; }
  .btn { flex:1 1 auto; min-width:74px; padding:12px 8px; border-radius:12px; border:1px solid #334155; background:linear-gradient(180deg,#1b2748,#131c38); color:#e2e8f0; font-weight:800; font-size:14px; cursor:pointer; text-align:center; transition: transform .06s ease, box-shadow .15s; }
  .btn:active { transform:scale(.96); }
  .btn:disabled { opacity:.4; cursor:not-allowed; }
  .btn.heavy { border-color:#b45309; color:#fde68a; background:linear-gradient(180deg,#3a2410,#241407); }
  .btn.guard { border-color:#1d4ed8; color:#bfdbfe; background:linear-gradient(180deg,#132445,#0b1730); }
  .btn.quick { border-color:#0e7490; color:#a5f3fc; background:linear-gradient(180deg,#0f2d3c,#082230); }
  .btn.ult { border-color:#f59e0b; color:#fff7ed; background:linear-gradient(180deg,#7c2d12,#b45309); box-shadow:0 0 18px rgba(251,191,36,.4); }
  .btn.ult.ready { animation: ultPulse .85s infinite alternate; }
  @keyframes ultPulse { from { box-shadow:0 0 8px rgba(251,191,36,.35); } to { box-shadow:0 0 26px rgba(253,224,71,.9), 0 0 40px rgba(245,158,11,.5); } }
  .btn.ghost { flex:0 0 auto; min-width:56px; font-size:12.5px; color:#94a3b8; }
  .btn.go { border-color:#b45309; background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; }
  .mini { font-size:12px; color:#94a3b8; line-height:1.5; }
  .log { font-size:12.5px; line-height:1.62; color:#dbe4f3; background:#0b1226; border:1px solid #223055; border-radius:10px; padding:8px 10px; max-height:150px; overflow:auto; white-space:pre-wrap; }
  .log b { color:#fde68a; }
  .chips { display:flex; gap:6px; flex-wrap:wrap; margin:6px 0; }
  .sc { display:inline-block; padding:4px 9px; border-radius:99px; font-size:12px; font-weight:800; border:1px solid #334155; background:#101830; }
  .sc.wind { border-color:#38bdf8; color:#bae6fd; } .sc.terrain { border-color:#a78bfa; color:#ddd6fe; } .sc.form { border-color:#fbbf24; color:#fde68a; }
  .tierCard { display:flex; justify-content:space-between; gap:8px; align-items:center; padding:9px 10px; border-radius:12px; border:1px solid #334155; background:#101830; margin-bottom:6px; font-size:12.5px; }
  .tierCard b { color:#fde68a; } .tierCard small { color:#94a3b8; display:block; font-size:11px; margin-top:2px; }
  .tierCard button { padding:8px 12px; border-radius:10px; border:0; font-weight:900; font-size:12.5px; cursor:pointer; background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; white-space:nowrap; }
  .pList { display:flex; flex-wrap:wrap; gap:6px; }
  .pChip { padding:6px 10px; border-radius:99px; border:1px solid #334155; background:#101830; font-size:12px; color:#cbd5e1; cursor:pointer; }
  .pChip:hover { border-color:#fbbf24; color:#fde68a; }
  table.lb { width:100%; border-collapse:collapse; font-size:12.5px; }
  table.lb th, table.lb td { padding:6px 4px; border-bottom:1px solid #223055; text-align:left; }
  table.lb th { color:#94a3b8; font-size:11px; }
  table.lb td.rk { color:#fde68a; font-weight:900; width:30px; }
  table.lb td.sc { color:#fca5a5; font-weight:800; }
  .me-row { background:rgba(251,191,36,.08); }
  .reward { display:flex; justify-content:space-between; gap:6px; padding:6px 8px; border-radius:9px; background:#0b1226; border:1px solid #223055; margin-bottom:5px; font-size:12px; }
  .reward b { color:#fde68a; }
  .hidden { display:none !important; }
  .endBox { margin-top:8px; padding:9px 10px; border-radius:12px; background:rgba(251,191,36,.08); border:1px solid rgba(251,191,36,.35); font-size:12.5px; line-height:1.55; }
  footer { text-align:center; font-size:11.5px; color:#64748b; margin-top:12px; line-height:1.7; }
  a { color:#fbbf24; text-decoration:none; }
  @media (min-width: 700px) { .wrap { max-width: 860px; } .stage { aspect-ratio: 2/1; } }

  /* ══ [v1.8.2] 원화 스프라이트 전장 · 상단 글래스 HUD · 필살기 일러스트 컷인 ══ */
  #duelStage { aspect-ratio: 4 / 4.2; min-height: 410px; background:#070b18; }
  #duelStage .fighter { position:absolute; top:5px; bottom:auto; width:34%; max-width:168px; transition:none; will-change:auto; z-index:4; pointer-events:none; }
  #duelStage #fLeft { left:5px; right:auto; }
  #duelStage #fRight { right:5px; left:auto; }
  #duelStage .fighter .fcard { background:linear-gradient(180deg, rgba(6,10,22,.74) 0%, rgba(8,13,28,.56) 100%); border:1px solid rgba(148,163,184,.28); border-radius:12px; padding:5px 7px 4px; box-shadow:0 6px 18px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.10); -webkit-backdrop-filter:blur(4px); backdrop-filter:blur(4px); }
  #duelStage #fLeft .fcard { border-left:3px solid #38bdf8; }
  #duelStage #fRight .fcard { border-right:3px solid #f87171; }
  #duelStage .fighter .fname { font-size:11px; line-height:1.25; letter-spacing:-.01em; color:#f8fafc; text-shadow:0 1px 4px rgba(0,0,0,.8); }
  #duelStage .fighter .fgen { font-size:9px; line-height:1.3; }
  #duelStage .fighter .fweapon { font-size:9px; line-height:1.3; }
  #duelStage .fighter .fskill { font-size:8.2px; line-height:1.26; white-space:normal; word-break:keep-all; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
  #duelStage .hpbar { height:7px; margin-top:3px; border-color:rgba(148,163,184,.42); }
  #duelStage .hp-txt { font-size:8.6px; margin-top:1px; line-height:1.22; opacity:.94; }
  #duelStage .qis { margin-top:2px; gap:3px; }
  #duelStage .qi { width:8px; height:8px; }
  #duelStage .roundBadge { top:6px; font-size:11px; padding:2px 10px; z-index:5; background:rgba(6,10,22,.7); border-color:rgba(251,191,36,.5); box-shadow:0 2px 10px rgba(0,0,0,.45); }
  #duelStage .cueBox { top:auto; bottom:7px; left:50%; transform:translateX(-50%); width:92%; font-size:10.5px; line-height:1.35; padding:4px 10px; border-radius:10px; z-index:5; background:linear-gradient(180deg, rgba(12,10,22,.8), rgba(20,8,14,.86)); border:1px solid rgba(248,113,113,.4); color:#fecaca; box-shadow:0 4px 14px rgba(0,0,0,.45); }
  #duelStage .cueBox.cue-heavy { border-color:rgba(248,113,113,.65); color:#fecaca; }
  #duelStage .cueBox.cue-guard { border-color:rgba(96,165,250,.65); color:#bfdbfe; }
  #duelStage .cueBox.cue-quick { border-color:rgba(34,211,238,.65); color:#a5f3fc; }
  #duelStage .cueBox.cue-ult { border-color:rgba(251,191,36,.75); color:#fde68a; }
  #duelStage .wsBanner { top:46px; font-size:12px; padding:3px 10px; z-index:5; }
  /* 필살기 일러스트 컷인 — 대각선 스피드라인 + 줌인 원화 스프라이트 + 황금 타이포 */
  #duelStage .cutin { position:absolute; inset:0; display:none; overflow:hidden; z-index:6; pointer-events:none; background:radial-gradient(120% 130% at 30% 50%, rgba(54,10,14,.975) 0%, rgba(10,10,24,.985) 55%, rgba(3,5,12,.995) 100%); }
  #duelStage .cutin.show { display:block; animation:cutinIn2 .66s ease-out forwards; }
  #duelStage .cutin::before { content:""; position:absolute; inset:-45%; background:repeating-linear-gradient(104deg, rgba(255,255,255,0) 0 15px, rgba(255,255,255,.14) 15px 19px, rgba(255,255,255,0) 19px 44px); animation:speedLines2 .4s linear infinite; opacity:.9; }
  #duelStage .cutin::after { content:""; position:absolute; left:-30%; right:-30%; top:47%; height:15%; background:linear-gradient(90deg, rgba(0,0,0,0), var(--ult-col, #fde047), #fff, var(--ult-col, #fde047), rgba(0,0,0,0)); transform:rotate(-14deg) translateY(-50%); filter:blur(7px); opacity:.8; animation:ribbonSweep .8s ease-out both; z-index:1; }
  #duelStage .cutin-hero { position:absolute; bottom:-5%; right:0%; height:118%; width:auto; max-width:none; z-index:2; transform-origin:50% 100%; filter:drop-shadow(0 0 14px var(--ult-col, #fde047)) drop-shadow(0 10px 16px rgba(0,0,0,.85)) contrast(1.06) saturate(1.08); animation:heroSlideL .5s cubic-bezier(.16,.9,.3,1) both; }
  #duelStage .cutin[data-side="R"] .cutin-hero { right:auto; left:0%; animation-name:heroSlideR; }
  #duelStage .cutin-txt { position:absolute; left:16px; top:14%; width:60%; z-index:3; text-align:left; padding-left:2px; }
  #duelStage .cutin[data-side="R"] .cutin-txt { left:auto; right:16px; text-align:right; padding-right:2px; }
  #duelStage .cutin .k { display:inline-block; font-size:10px; letter-spacing:.12em; color:#fde68a; text-shadow:0 1px 4px rgba(0,0,0,.95); background:rgba(6,8,16,.66); border:1px solid rgba(253,224,71,.4); padding:1px 8px; border-radius:7px; -webkit-backdrop-filter:blur(2px); backdrop-filter:blur(2px); }
  #duelStage .cutin .big { font-size:clamp(24px, 8.6vw, 42px); font-weight:900; line-height:1.08; color:#fff; letter-spacing:.01em; margin:3px 0 2px; transform:skewX(-6deg); transform-origin:left center; word-break:keep-all; background:linear-gradient(180deg, #fff 6%, var(--ult-col, #fde047) 55%, #f97316 100%); -webkit-background-clip:text; background-clip:text; -webkit-text-fill-color:transparent; filter:drop-shadow(0 2px 0 rgba(90,10,10,.9)) drop-shadow(0 0 16px var(--ult-col, #fde047)); }
  #duelStage .cutin .sub { display:inline-block; font-size:11px; color:#fff1f1; font-weight:800; text-shadow:0 1px 4px rgba(0,0,0,.95); line-height:1.35; background:rgba(6,8,16,.66); border:1px solid rgba(255,255,255,.22); padding:2px 8px; border-radius:7px; margin-top:4px; -webkit-backdrop-filter:blur(2px); backdrop-filter:blur(2px); }
  #duelStage .cutin[data-side="R"] .cutin .big { transform:skewX(6deg); transform-origin:right center; }
  @keyframes cutinIn2 { 0% { opacity:0; } 9% { opacity:1; } 80% { opacity:1; } 100% { opacity:0; } }
  @keyframes speedLines2 { from { transform:translateX(-36px); } to { transform:translateX(36px); } }
  @keyframes heroSlideL { 0% { transform:translateX(46%) scale(1.2) skewX(6deg); opacity:0; } 55% { opacity:1; } 100% { transform:translateX(0) scale(1.02) skewX(0deg); opacity:1; } }
  @keyframes heroSlideR { 0% { transform:scaleX(-1) translateX(46%) scale(1.2) skewX(6deg); opacity:0; } 55% { opacity:1; } 100% { transform:scaleX(-1) translateX(0) scale(1.02) skewX(0deg); opacity:1; } }
  @keyframes ribbonSweep { 0% { opacity:0; transform:rotate(-14deg) translateY(-50%) scaleX(.2); } 25% { opacity:.8; } 100% { opacity:0; transform:rotate(-14deg) translateY(-50%) scaleX(1.3); } }
  @media (min-width: 700px) {
    #duelStage { aspect-ratio: 2 / 1; min-height: 0; }
    #duelStage .fighter { width:19%; max-width:200px; top:6px; }
    #duelStage .fighter .fname { font-size:13px; }
    #duelStage .fighter .fgen, #duelStage .fighter .fweapon { font-size:11px; }
    #duelStage .fighter .fskill { font-size:10.5px; }
    #duelStage .cueBox { font-size:12px; bottom:8px; width:72%; }
    #duelStage .roundBadge { font-size:12.5px; top:8px; }
    #duelStage .wsBanner { top:62px; font-size:14px; }
    #duelStage .cutin-txt { left:34px; top:20%; width:48%; }
    #duelStage .cutin[data-side="R"] .cutin-txt { left:auto; right:34px; }
    #duelStage .cutin .k { font-size:12.5px; }
    #duelStage .cutin .big { font-size:46px; }
    #duelStage .cutin .sub { font-size:13px; }
    #duelStage .cutin-hero { right:3%; }
    #duelStage .cutin[data-side="R"] .cutin-hero { left:3%; }
  }

  /* ══ [v2.2.0] 천하비무 무대 배지 · 전투원 초상화 썸네일 · HUD 카드 재배치 ══ */
  #duelStage .stageLabel { position:absolute; top:27px; left:50%; transform:translateX(-50%); font-size:9.5px; font-weight:800; letter-spacing:.12em; color:#fde7c0; background:rgba(6,10,22,.46); border:1px solid rgba(251,191,36,.24); padding:1.5px 10px; border-radius:99px; z-index:4; pointer-events:none; white-space:nowrap; text-shadow:0 1px 4px rgba(0,0,0,.95); opacity:.92; }
  #duelStage .fighter .fhead { display:flex; align-items:center; gap:5px; margin-bottom:1px; }
  #duelStage #fRight .fhead { flex-direction:row-reverse; }
  #duelStage .fighter .fcol { flex:1 1 auto; min-width:0; }
  #duelStage #fRight .fhead .fcol { text-align:right; }
  #duelStage .fighter .fport { flex:0 0 auto; position:relative; width:30px; height:30px; border-radius:9px; overflow:hidden; border:1.5px solid rgba(244,178,66,.72); background:radial-gradient(circle at 50% 35%, #22304f, #0a1020); box-shadow:0 2px 8px rgba(0,0,0,.55), inset 0 1px 0 rgba(255,255,255,.14); }
  #duelStage #fRight .fport { border-color:rgba(224,65,45,.82); }
  #duelStage .fighter .fport canvas { position:static; inset:auto; display:block; width:100%; height:100%; }
  @media (min-width: 700px) {
    #duelStage .fighter .fport { width:38px; height:38px; border-radius:11px; }
    #duelStage .stageLabel { font-size:11px; top:34px; }
  }

  /* ══ [v1.8.4] ⚡ 실시간 유저 대결 방 ══ */
  .pvpPanel { border-color:#3b4a7a; }
  .pvpH { font-weight:900; font-size:14px; color:#7dd3fc; margin-bottom:7px; }
  .pvpH small { font-weight:700; font-size:10.5px; color:#94a3b8; }
  .pvpCodeIn { flex:1; min-width:0; padding:9px 10px; border-radius:10px; background:#0b1020; color:#f8fafc; border:1px solid #334155; font-size:14px; font-weight:800; letter-spacing:.12em; text-transform:uppercase; outline:none; }
  .pvpCodeIn:focus { border-color:#7dd3fc; }
  .pvpSub { font-size:11.5px; font-weight:800; color:#cbd5e1; margin:9px 0 5px; }
  .pvpRooms { display:flex; flex-direction:column; gap:5px; }
  .pvpRoom { display:flex; align-items:center; gap:7px; background:#0e1730; border:1px solid #2b3554; border-radius:11px; padding:7px 8px; }
  .pvpRoom .pr-code { font-weight:900; font-size:13px; letter-spacing:.08em; color:#fde68a; background:#231a09; border:1px solid #b45309; border-radius:7px; padding:3px 6px; }
  .pvpRoom .pr-info { flex:1; min-width:0; font-size:11px; color:#cbd5e1; line-height:1.35; }
  .pvpRoom .pr-info b { color:#f8fafc; font-size:12px; }
  .pvpRoom button { border:0; border-radius:8px; padding:7px 10px; font-size:12px; font-weight:900; background:linear-gradient(180deg,#38bdf8,#0284c7); color:#04121f; cursor:pointer; }
  .pvpRoom .pr-mine { font-size:10.5px; color:#fbbf24; font-weight:800; }
  .pvpWaitCode { text-align:center; font-size:12px; color:#94a3b8; margin:4px 0 6px; }
  .pvpWaitCode b { display:inline-block; font-size:30px; letter-spacing:.22em; color:#fde047; margin-left:6px; text-shadow:0 0 18px rgba(251,191,36,.5); }
  .pvpWaitingInd { text-align:center; font-size:12.5px; font-weight:800; color:#7dd3fc; margin:8px 0 4px; animation:pvpPulse 1.3s ease-in-out infinite; }
  @keyframes pvpPulse { 0%,100% { opacity:.45; } 50% { opacity:1; } }
  .pvpLiveTop { display:flex; align-items:center; justify-content:space-between; gap:6px; }
  .pvpRound { font-size:12px; font-weight:900; color:#fbbf24; }
  .pvpOppBadge { font-size:11.5px; font-weight:800; padding:3px 8px; border-radius:99px; background:#0e1730; border:1px solid #2b3554; color:#93c5fd; }
  .pvpOppBadge.ready { background:#0f2a1c; border-color:#22c55e; color:#86efac; }
  .pvpTimerWrap { height:7px; border-radius:99px; background:#0b1020; border:1px solid #2b3554; overflow:hidden; margin-top:6px; }
  .pvpTimerBar { height:100%; width:100%; background:linear-gradient(90deg,#22d3ee,#fbbf24,#f87171); transition:width .25s linear; }
  .pvpTimerTxt { font-size:11px; font-weight:800; color:#cbd5e1; margin-top:3px; text-align:right; }
  .btn.locked { outline:2px solid #fde047; box-shadow:0 0 14px rgba(253,224,71,.55); filter:brightness(1.15); }
  .btn[disabled] { opacity:.45; }
  .pvpEndRow { display:flex; gap:6px; margin-top:8px; }
  .pvpNearWrap { display:flex; align-items:center; gap:8px; background:#0e1730; border:1px solid #2b3554; border-radius:11px; padding:6px 9px; margin-top:6px; font-size:12px; font-weight:800; color:#cbd5e1; }
  .pvpNearCol { flex:1; min-width:0; }


  /* ══ [v1.9.0] 흑요석·화염 연무장 테마 — 화로 불빛 아래 흑요석과 주홍 벼림 ══ */
  :root { color-scheme: dark; --gold:#f4b242; --panel:#160c0e; --line:#61312f; --crimson:#e0412d; --brass:#f4b242; --steel:#98b4c9; }
  html, body { background:#0b0708; color:#f3e6e1; }
  body { background:radial-gradient(130% 55% at 50% 0%, #35120f 0%, #1a0d0f 46%, #0b0708 100%); background-attachment: fixed; }
  .brand { color:var(--brass); text-shadow:0 0 18px rgba(224,65,45,.55), 0 1px 0 #2a0a07; }
  .chip { background:rgba(22,12,14,.88); border:1px solid var(--line); color:#e9d7d2; }
  .chip b { color:#ffd98a; }
  .icon-btn { background:rgba(22,12,14,.88); border:1px solid var(--line); color:#f3e6e1; }
  .icon-btn:hover { border-color:var(--crimson); }
  .tab { background:#170b0d; border:1px solid #4a2523; color:#b9a7a2; }
  .tab.on { background:linear-gradient(180deg,#5e1a11,#2c0d0a); color:#ffd9a0; border-color:var(--crimson); box-shadow:0 0 20px rgba(224,65,45,.35); }
  .panel { background:rgba(22,12,14,.86); border:1px solid #61312f; box-shadow:0 8px 22px rgba(0,0,0,.42), inset 0 1px 0 rgba(244,178,66,.08); }
  .panel.pvpPanel { border-color:#7c3c36; }
  .mini { color:#b9a7a2; }
  .stage { border-color:#7c2e24; background:#120708; box-shadow:0 12px 30px rgba(0,0,0,.65), 0 0 24px rgba(224,65,45,.2); }
  .scrim { background:linear-gradient(180deg, rgba(10,5,6,.42) 0%, rgba(10,5,6,0) 30%, rgba(10,5,6,0) 60%, rgba(10,5,6,.78) 100%); }
  .fighter .fcard { background:rgba(18,9,11,.76); border:1px solid rgba(244,178,66,.28); }
  #duelStage .fighter .fcard { background:linear-gradient(180deg, rgba(26,11,13,.8) 0%, rgba(15,7,9,.6) 100%); border:1px solid rgba(244,178,66,.26); box-shadow:0 6px 18px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,210,150,.12); }
  #duelStage #fLeft .fcard { border-left:3px solid #f4b242; }
  #duelStage #fRight .fcard { border-right:3px solid #e0412d; }
  .hpbar { background:#140a0b; border-color:#5b2d28; }
  .hp-trail { background:linear-gradient(90deg,#ffd98a,#e0412d); }
  .hp-fill { background:linear-gradient(90deg,#3ea576,#8fd9a8); }
  #fRight .hp-fill { background:linear-gradient(90deg,#e0412d,#ff8a6b); }
  .qi { background:#281214; border-color:#5b2d28; }
  .qi.on { background:radial-gradient(circle at 35% 30%, #ffe0a0, #d98a2b); border-color:#f4b242; box-shadow:0 0 8px #e0412d; }
  .roundBadge { background:rgba(18,8,10,.82); border-color:rgba(244,178,66,.62); color:#ffd98a; }
  .btn { border:1px solid #65302c; background:linear-gradient(180deg,#2c1416,#180b0d); color:#f3e6e1; }
  .btn.heavy { border-color:#e0412d; color:#ffe3d8; background:linear-gradient(180deg,#6b1b0f,#2e0b07); }
  .btn.guard { border-color:#7fa2bc; color:#dbe9f4; background:linear-gradient(180deg,#1d2d39,#0e1820); }
  .btn.quick { border-color:#d99a35; color:#ffe7b8; background:linear-gradient(180deg,#3c2510,#1c1107); }
  .btn.ult { border-color:#f4b242; color:#fff7ea; background:linear-gradient(180deg,#e0412d,#8e1c12); box-shadow:0 0 18px rgba(224,65,45,.45); }
  .btn.go { border-color:#a8761f; background:linear-gradient(180deg,#f8d97e,#e8b948 55%,#b07f22); color:#231305; }
  .btn.ghost { color:#c9b6b0; }
  .log { background:#110809; border:1px solid #4a2523; color:#ecddd8; }
  .log b { color:#ffd98a; }
  .sc { background:#190d0f; border-color:#5b2d28; color:#e9d7d2; }
  .sc.wind { border-color:#98b4c9; color:#dbe9f6; } .sc.terrain { border-color:#d98a2b; color:#ffe0a8; } .sc.form { border-color:#f4b242; color:#ffd98a; }
  .tierCard { background:#190d0f; border:1px solid #4a2523; color:#e9d7d2; }
  .tierCard b { color:#ffd98a; } .tierCard small { color:#b9a7a2; }
  .tierCard button { background:linear-gradient(180deg,#f8d97e,#e8b948 55%,#b07f22); color:#231305; }
  .pChip { background:#190d0f; border:1px solid #4a2523; color:#e0cfc9; }
  .pChip:hover { border-color:#f4b242; color:#ffd98a; }
  table.lb th { color:#b9a7a2; }
  table.lb th, table.lb td { border-bottom:1px solid #3c1e1c; }
  table.lb td.rk { color:#ffd98a; } table.lb td.sc { color:#ff9d86; }
  .me-row { background:rgba(224,65,45,.14); }
  .reward { background:#110809; border:1px solid #3c1e1c; }
  .reward b { color:#ffd98a; }
  .endBox { background:rgba(244,178,66,.1); border:1px solid rgba(244,178,66,.42); }
  footer { color:#8f7c77; }
  a { color:#f4b242; }
  .pvpCodeIn { background:#110809; border-color:#5b2d28; color:#f3e6e1; }
  .pvpCodeIn:focus { border-color:#f4b242; }
  .pvpSub { color:#d9c7c1; }
  .pvpH { color:#f4b242; }
  .pvpH small { color:#b9a7a2; }
  .pvpRoom { background:#150b0d; border-color:#4a2523; }
  .pvpRoom .pr-code { color:#ffd98a; background:#2c1408; border-color:#a8761f; }
  .pvpRoom .pr-info { color:#c9b6b0; } .pvpRoom .pr-info b { color:#f3e6e1; }
  .pvpRoom button { background:linear-gradient(180deg,#f8d97e,#e8b948 55%,#b07f22); color:#231305; }
  .pvpRoom .pr-mine { color:#f4b242; }
  .pvpOppBadge { background:#150b0d; border-color:#4a2523; color:#98b4c9; }
  .pvpOppBadge.ready { background:#2a120c; border-color:#e0412d; color:#ffd0a0; }
  .pvpTimerWrap { background:#110809; border-color:#4a2523; }
  .pvpTimerBar { background:linear-gradient(90deg,#98b4c9,#f4b242,#e0412d); }
  .pvpWaitCode b { color:#ffd98a; text-shadow:0 0 20px rgba(224,65,45,.55); }
  .pvpWaitingInd { color:#f4b242; }
  .pvpNearWrap { background:#150b0d; border-color:#4a2523; color:#d9c7c1; }
  #duelStage .cueBox { background:linear-gradient(180deg, rgba(26,10,12,.84), rgba(20,8,10,.9)); border:1px solid rgba(224,65,45,.5); color:#ffc9bf; }

  /* ══ [v2.0.0] 스킬 시그니처 배지 pill — 어떤 무기 스킬 연출이 터졌는지 한눈에 ══ */
  #duelStage .skillPill { position:absolute; left:50%; top:57px; transform:translate(-50%, 6px) scale(.86); opacity:0; padding:3px 11px; border-radius:99px; font-size:11.5px; font-weight:900; white-space:nowrap; background:rgba(8,6,10,.84); border:1.5px solid #f4b242; color:#fff; z-index:5; pointer-events:none; text-shadow:0 0 10px currentColor; box-shadow:0 2px 14px rgba(0,0,0,.6); -webkit-backdrop-filter:blur(3px); backdrop-filter:blur(3px); letter-spacing:.01em; }
  #duelStage .skillPill.show { animation: skillPillPop 1.4s cubic-bezier(.16,.9,.3,1) forwards; }
  @keyframes skillPillPop { 0% { opacity:0; transform:translate(-50%,8px) scale(.7); } 12% { opacity:1; transform:translate(-50%,-2px) scale(1.07); } 72% { opacity:1; transform:translate(-50%,-2px) scale(1); } 100% { opacity:0; transform:translate(-50%,-12px) scale(1); } }
  @media (min-width: 700px) { #duelStage .skillPill { top:74px; font-size:13.5px; padding:4px 14px; } }

  /* ══ [v2.3.0] 장수 관직 Elo 순위제 · 7단계 관직 · 명장별 최강자 ══ */
  .rankSubTabs { display:flex; gap:6px; margin:10px 0 10px; }
  .rankSubTab { flex:1; text-align:center; padding:9px 6px; border-radius:11px; font-size:12.5px; font-weight:900; cursor:pointer; background:#150b0d; border:1px solid #4a2523; color:#d9c7c1; }
  .rankSubTab.on { background:linear-gradient(180deg,#f8d97e,#e8b948 55%,#b07f22); color:#231305; border-color:#f4b242; }
  .tierBadge { display:inline-flex; align-items:center; gap:4px; padding:2px 9px; border-radius:99px; font-size:11.5px; font-weight:900; border:1px solid currentColor; background:rgba(8,6,10,.5); white-space:nowrap; }
  .tierBadge.sm { padding:1px 7px; font-size:10.5px; }
  .myRankCard { background:linear-gradient(160deg, rgba(244,178,66,.13), rgba(20,8,10,.6)); border:1px solid rgba(244,178,66,.42); border-radius:14px; padding:12px; margin-bottom:10px; }
  .myRankTop { display:flex; align-items:flex-end; justify-content:space-between; gap:8px; flex-wrap:wrap; }
  .myRankTier { font-size:19px; font-weight:900; letter-spacing:.01em; line-height:1.25; }
  .myRankRating { font-size:24px; font-weight:900; color:#ffd98a; line-height:1.1; }
  .rankProgress { position:relative; height:9px; border-radius:99px; background:#2a1416; overflow:hidden; margin:10px 0 4px; border:1px solid #4a2523; }
  .rankProgress > i { display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,#f4b242,#e0412d); }
  .rankStatGrid { display:grid; grid-template-columns:repeat(4, 1fr); gap:6px; margin-top:9px; }
  .rankStat { background:#150b0d; border:1px solid #3c1e1c; border-radius:10px; padding:6px 4px; text-align:center; }
  .rankStat b { display:block; font-size:13px; color:#ffd98a; }
  .rankStat small { font-size:10px; color:#b9a7a2; }
  .pillRow { display:flex; flex-wrap:wrap; gap:5px; margin-top:8px; }
  .rewardPill { font-size:10.5px; font-weight:800; padding:2px 8px; border-radius:99px; background:rgba(244,178,66,.12); border:1px solid rgba(244,178,66,.4); color:#ffe1a6; }
  .rewardPill.dim { opacity:.45; border-color:#4a2523; background:#150b0d; color:#b9a7a2; }
  .tierLadderRow { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:6px 8px; border-radius:9px; border-bottom:1px dashed #3c1e1c; font-size:12px; }
  .tierLadderRow:last-child { border-bottom:0; }
  .tierLadderRow.cur { background:rgba(244,178,66,.13); }
  .tierLadderRow b { white-space:nowrap; }
  .tierLadderRow span.rw { color:#d9c7c1; font-size:11px; text-align:right; }
  .champGrid { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:8px; }
  @media (min-width: 520px) { .champGrid { grid-template-columns:repeat(3, minmax(0, 1fr)); } }
  .champCard { background:linear-gradient(165deg, #1b0d0f, #120708); border:1px solid #4a2523; border-radius:13px; padding:9px; display:flex; flex-direction:column; gap:5px; position:relative; overflow:hidden; }
  .champCard .ccTop { display:flex; gap:8px; align-items:center; padding-right:40px; }
  .champCard img.ccSprite { width:46px; height:46px; object-fit:cover; object-position:top center; border-radius:10px; background:#0c0607; border:1px solid #5b2d28; flex:0 0 auto; }
  .champCard .ccGen { font-size:13.5px; font-weight:900; line-height:1.2; }
  .champCard .ccGrade { font-size:10px; font-weight:800; }
  .champCard .ccChamp { font-size:12px; color:#ffd98a; font-weight:800; }
  .champCard .ccEl { position:absolute; top:8px; right:8px; font-size:15px; font-weight:900; color:#ffd98a; }
  .champCard .ccMeta { font-size:10.5px; color:#c9b6b0; line-height:1.45; }
  .emptyState { text-align:center; padding:18px 10px; font-size:12.5px; color:#c9b6b0; line-height:1.6; }
  .ratingCard { margin-top:8px; padding:10px 11px; border-radius:12px; background:linear-gradient(160deg, rgba(244,178,66,.16), rgba(20,8,10,.75)); border:1px solid rgba(244,178,66,.5); }
  .ratingCard.up { border-color:rgba(74,222,128,.55); background:linear-gradient(160deg, rgba(34,197,94,.16), rgba(10,20,12,.75)); }
  .ratingCard.down { border-color:rgba(248,113,113,.5); background:linear-gradient(160deg, rgba(224,65,45,.15), rgba(24,8,10,.75)); }
  .rcDelta { font-size:19px; font-weight:900; color:#ffd98a; }
  .ratingCard.up .rcDelta { color:#86efac; }
  .ratingCard.down .rcDelta { color:#fca5a5; }
  .rcPills { display:flex; flex-wrap:wrap; gap:5px; margin-top:6px; }
  .rcPill { font-size:10.5px; font-weight:900; padding:2px 8px; border-radius:99px; background:rgba(8,6,10,.55); border:1px solid #6b3a2a; color:#ffe1a6; }
  .rcPill.underdog { border-color:#f4b242; color:#fde68a; box-shadow:0 0 10px rgba(244,178,66,.4); }
  .rcPill.streak { border-color:#38bdf8; color:#7dd3fc; }
  .rcGenLine { margin-top:6px; font-size:11.5px; color:#d9c7c1; line-height:1.45; }
  .promoBanner { margin-top:8px; padding:10px 12px; border-radius:12px; background:linear-gradient(120deg, rgba(244,178,66,.28), rgba(224,65,45,.25)); border:1.5px solid #f4b242; color:#fff3d1; font-weight:900; font-size:13px; box-shadow:0 0 18px rgba(244,178,66,.35); animation: promoGlow 1.8s ease-in-out infinite alternate; }
  @keyframes promoGlow { from { box-shadow:0 0 8px rgba(244,178,66,.25); } to { box-shadow:0 0 22px rgba(244,178,66,.6); } }
  .rankChipStrong { border-color:#f4b242 !important; color:#ffe1a6; }
  .pChip .pcRank { font-size:10px; font-weight:800; margin-left:5px; }
  .pChip .pcUpset { font-size:10px; font-weight:900; color:#fde68a; margin-left:4px; }
  .rankList { display:flex; flex-direction:column; gap:6px; }
  .rankRow { display:flex; gap:8px; align-items:flex-start; padding:8px 9px; border-radius:12px; background:#150b0d; border:1px solid #3c1e1c; }
  .rankRow.me { background:rgba(224,65,45,.16); border-color:#a8452e; }
  .rankRow .rrRank { flex:0 0 20px; font-size:15px; font-weight:900; color:#ffd98a; text-align:center; padding-top:2px; }
  .rankRow .rrMain { flex:1; min-width:0; display:flex; flex-direction:column; gap:3px; }
  .rankRow .rrTop { display:flex; align-items:center; gap:5px; flex-wrap:wrap; font-size:12.5px; }
  .rankRow .rrTop img { width:26px; height:26px; object-fit:cover; object-position:top center; border-radius:7px; border:1px solid #5b2d28; flex:0 0 auto; }
  .rankRow .rrName { font-weight:900; color:#f8ece7; }
  .rankRow .rrFaction { font-size:10.5px; color:#94a3b8; }
  .rankRow .rrRating { margin-left:auto; font-size:14px; font-weight:900; color:#ffd98a; white-space:nowrap; }
  .rankRow .rrSub { font-size:11px; color:#c9b6b0; line-height:1.4; word-break:keep-all; }
  .rankRow .rrReward { font-size:10.5px; color:#b9a7a2; line-height:1.4; word-break:keep-all; }
  .rankRow .rrUpset { color:#fde68a; font-weight:900; }
  /* ══ [v2.4.0] 얼굴 포커스 초상화 · 대비/줄바꿈 마감 (간소화 — 속보·최근패널·자랑카드 없음) ══ */
  .portrait { position:relative; display:inline-block; overflow:hidden; border-radius:50%; flex:0 0 auto; vertical-align:middle; background:radial-gradient(circle at 50% 32%, #3d2a22, #0c0607 74%); border:1.5px solid rgba(244,178,66,.78); box-shadow:0 0 0 1px rgba(0,0,0,.55), 0 2px 8px rgba(0,0,0,.5); }
  .portrait img { position:absolute; left:50%; top:50%; width:auto; max-width:none; display:block; pointer-events:none; }
  .portrait.s24 { width:24px; height:24px; } .portrait.s28 { width:28px; height:28px; }
  .portrait.s34 { width:34px; height:34px; } .portrait.s42 { width:42px; height:42px; } .portrait.s46 { width:46px; height:46px; }
  .rankSubTab { word-break:keep-all; }
  .rankSubTab.on { color:#1a1208 !important; text-shadow:0 1px 0 rgba(255,246,214,.6); box-shadow:inset 0 1px 0 rgba(255,255,255,.62), inset 0 -1px 0 rgba(120,80,10,.35), 0 2px 8px rgba(0,0,0,.35); }
  .champCard .ccTop { gap:7px; }
  .tabs.tabs2 { grid-template-columns:repeat(2,1fr); }
  .wrap { word-break: keep-all; }
  .wrap { overflow-wrap: break-word; }
  .promoBanner { word-break:keep-all; }
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand">⚔️ 천하의 전장</div>
    <button class="icon-btn" id="sndBtn" title="효과음 켜기/끄기">🔊</button>
    <a class="icon-btn" href="/지도">🗺️ 지도</a>
    <a class="icon-btn" href="/거래소">🏪 거래소</a>
    <form method="post" action="/전장/logout" style="display:inline"><button class="icon-btn" type="submit">나가기</button></form>
  </div>
  <div class="me-line" id="meLine"></div>
  <div class="tabs tabs2">
    <div class="tab on" data-tab="duel" id="tabDuel">⚔️ 천하비무</div>
    <div class="tab" data-tab="rank" id="tabRank">🏆 랭킹</div>
  </div>

  <!-- ══ 천하비무 탭 ══ -->
  <section id="secDuel">
    <div class="stage" id="duelStage">
      <canvas id="duelCanvas"></canvas>
      <div class="roundBadge" id="roundBadge">천하비무</div>
      <div class="stageLabel" id="stageLabel">⚔ 달빛 검무장</div>
      <div class="cueBox" id="cueBox"></div>
      <div class="fighter" id="fLeft">
        <div class="fcard">
          <div class="fhead">
            <div class="fport"><canvas id="lPortrait" width="96" height="96"></canvas></div>
            <div class="fcol">
              <div class="fname" id="lName">주군</div>
              <div class="fgen" id="lGen">무명 도객</div>
            </div>
          </div>
          <div class="fweapon" id="lWeapon">—</div>
          <div class="fskill" id="lSkill">—</div>
          <div class="hpbar"><div class="hp-trail" id="lTrail"></div><div class="hp-fill" id="lFill"></div></div>
          <div class="hp-txt" id="lHp">—</div>
          <div class="qis" id="lQi"></div>
        </div>
      </div>
      <div class="fighter" id="fRight">
        <div class="fcard">
          <div class="fhead">
            <div class="fport"><canvas id="rPortrait" width="96" height="96"></canvas></div>
            <div class="fcol">
              <div class="fname" id="rName">적장</div>
              <div class="fgen" id="rGen">—</div>
            </div>
          </div>
          <div class="fweapon" id="rWeapon">—</div>
          <div class="fskill" id="rSkill">—</div>
          <div class="hpbar"><div class="hp-trail" id="rTrail"></div><div class="hp-fill" id="rFill"></div></div>
          <div class="hp-txt" id="rHp">—</div>
          <div class="qis" id="rQi"></div>
        </div>
      </div>
      <div class="wsBanner" id="wsBanner"></div>
      <div class="skillPill" id="skillPill"></div>
      <div class="cutin" id="cutin" data-side="L"><img class="cutin-hero" id="cutinHero" alt=""><div class="cutin-txt"><div class="k" id="cutinK"></div><div class="big" id="cutinBig"></div><div class="sub" id="cutinSub"></div></div></div>
      <div class="resultBanner" id="resultBanner"></div>
      <div class="floatLayer" id="duelFloat"></div>
    </div>
    <div class="panel pvpPanel" id="pvpPanel">
      <div class="pvpH">⚡ 실시간 유저 대결 <small>직접 수 선택 · 30초 타이머 · 하루 10회(대결 시작 시 1회 차감)</small></div>
      <div id="pvpLobby">
        <div class="row">
          <button class="btn go" id="bPvpCreate">➕ 방 만들기</button>
          <button class="btn ghost" id="bPvpRefresh">🔄 새로고침</button>
        </div>
        <div class="row" style="margin-top:6px">
          <input id="pvpCodeInput" class="pvpCodeIn" type="text" maxlength="4" autocomplete="off" autocapitalize="characters" spellcheck="false">
          <button class="btn quick" id="bPvpJoin" style="flex:0 0 auto;min-width:84px">입장</button>
        </div>
        <div class="pvpSub">열린 대기방 <span id="pvpRoomCount"></span></div>
        <div id="pvpRoomList" class="pvpRooms"><div class="mini">열린 대기방이 없습니다 — 방을 만들어 상대를 기다려 보십시오.</div></div>
      </div>
      <div id="pvpWaiting" class="hidden">
        <div class="pvpWaitCode">방 코드<b id="pvpWaitCodeVal">----</b></div>
        <div class="row">
          <button class="btn ghost" id="bPvpCopyCode">📋 코드 복사</button>
          <button class="btn ghost" id="bPvpCopyLink">🔗 초대 링크 복사</button>
          <button class="btn ghost" id="bPvpCancel">취소</button>
        </div>
        <div class="pvpWaitingInd">상대 주군 입장 대기 중...</div>
        <div class="mini" id="pvpWaitInfo" style="text-align:center"></div>
      </div>
      <div id="pvpLiveInfo" class="hidden">
        <div class="pvpLiveTop">
          <span class="pvpRound" id="pvpRoundTxt">ROUND 1</span>
          <span class="pvpOppBadge" id="pvpOppBadge">상대가 수를 고르는 중...</span>
        </div>
        <div class="pvpTimerWrap"><div class="pvpTimerBar" id="pvpTimerBar"></div></div>
        <div class="pvpTimerTxt" id="pvpTimerTxt">⏱ 30초</div>
        <div class="pvpNearWrap">⚡ <span class="pvpNearCol" id="pvpNearTxt"></span></div>
      </div>
      <div id="pvpEndBox" class="hidden"></div>
    </div>
    <div class="panel">
      <div id="duelPicker">
        <div class="row" style="margin-bottom:8px">
          <button class="btn go hidden" id="bSummon">👑 장군 소환</button>
        </div>
        <div style="font-weight:900;font-size:14px;color:#f4b242;margin-bottom:6px">🪵 연습 수련 상대 <small style="font-weight:700;font-size:11px;color:#b9a7a2">하루 20회 · 시즌 랭킹 점수·보상 제외</small></div>
        <div id="tierList"></div>
        <div style="font-weight:900;font-size:13px;color:#98b4c9;margin:10px 0 6px">⚔️ 유저 대결 — 이름을 누르면 도전 <small style="font-weight:700;font-size:11px;color:#b9a7a2">하루 10회 · 시즌 랭킹 반영</small></div>
        <div class="pList" id="pList"></div>
        <div class="mini" style="margin-top:8px">상성: <b>강격 &gt; 방비(파쇄) · 방비 &gt; 속격(반격) · 속격 &gt; 강격(선수)</b> · 같으면 칼날 격돌 · 강격/방비로 검기 +1 → 검기 3에 필살기 · 적의 예고를 읽으십시오.<br>※ 시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다. (연습 수련 제외)</div>
        <div class="mini" id="wsLine" style="margin-top:6px"></div>
      </div>
      <div id="duelControls" class="hidden">
        <div class="row">
          <button class="btn heavy" id="bHeavy">🪓 강격</button>
          <button class="btn guard" id="bGuard">🛡️ 방비</button>
          <button class="btn quick" id="bQuick">⚡ 속격</button>
          <button class="btn ult" id="bUlt">🌋 필살기</button>
        </div>
        <div class="row" style="margin-top:6px">
          <button class="btn ghost" id="bForfeit">🏳️ 포기</button>
          <button class="btn ghost" id="bNewDuel">⚔️ 새 대결</button>
        </div>
      </div>
      <div id="duelEnd" class="hidden"></div>
    </div>
    <div class="panel"><div style="font-weight:900;font-size:13px;color:#f4b242;margin-bottom:5px">전투 기록</div><div class="log" id="duelLog">대결을 시작하십시오.</div></div>
  </section>

  <!-- ══ 랭킹 탭 ══ -->
  <section id="secRank" class="hidden">
    <div class="panel">
      <div style="font-weight:900;font-size:15px;color:#f4b242">🏆 천하비무 장수 관직 랭킹</div>
      <div class="mini" id="rankHead"></div>
      <div class="rankSubTabs">
        <div class="rankSubTab on" id="rankSubOverall" data-rank-sub="overall">🏅 종합 관직 순위</div>
        <div class="rankSubTab" id="rankSubChamp" data-rank-sub="champ">👑 명장별 최강자</div>
      </div>
      <div id="rankOverallPane">
        <div id="rankMyCard"></div>
        <div style="font-weight:900;font-size:13px;color:#f4b242;margin:10px 0 4px">🏅 관직 순위표 (상위 10명)</div>
        <div class="rankList" id="rankTable"></div>
      </div>
      <div id="rankChampPane" class="hidden">
        <div class="mini" style="margin-bottom:8px">이번 시즌 랭킹 PvP에서 장수별로 가장 높은 장수 Elo를 쌓은 주군입니다. (장수 Elo K=32 · 시작 1,000 · 하한 600)</div>
        <div class="champGrid" id="champGrid"></div>
      </div>
    </div>
    <div class="panel" id="rankLadderPanel">
      <div style="font-weight:900;font-size:14px;color:#f4b242;margin-bottom:6px">🪜 7단계 관직 사다리 · 승급 보상 없음 (업데이트 준비 중)</div>
      <div id="rankTiers"></div>
    </div>
    <div class="panel">
      <div style="font-weight:900;font-size:14px;color:#f4b242;margin-bottom:6px">시즌 보상 — 보상 없음 (업데이트 준비 중)</div>
      <div id="rankRewards"></div>
    </div>
    <div class="panel">
      <div style="font-weight:900;font-size:14px;color:#f4b242;margin-bottom:6px">지난 시즌 결산</div>
      <div id="rankLast" class="mini">아직 결산된 시즌이 없습니다.</div>
    </div>
  </section>

  <footer>천하의 전장 · 삼국의 서막 v2.10.1 — 카카오톡과 같은 판을 이어서 두실 수 있습니다.<br>군령 로그인은 거래소와 공유됩니다.</footer>
</div>

<script>
(function () {
  'use strict';
  var S = { csrf: '', state: null, base: null, tab: 'duel', busy: false, sound: true, rankSub: 'overall' };
  var $ = function (id) { return document.getElementById(id); };
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function fmtWon(n) { n = Number(n || 0); if (n >= 100000000) { return (n / 100000000).toFixed(n % 100000000 ? 1 : 0) + '억 G'; } if (n >= 10000) { return Math.round(n / 10000).toLocaleString() + '만 G'; } return n.toLocaleString() + ' G'; }
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function hexA(hex, a) {
    if (!hex || hex.charAt(0) !== '#') { return hex || 'rgba(255,255,255,' + a + ')'; }
    var v = hex.length === 4 ? hex.replace(/([0-9a-f])/gi, '$1$1') : hex;
    var n = parseInt(v.slice(1), 16);
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function prand(i) { var x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
  function mix(a, b) { var o = {}, k; for (k in a) { o[k] = a[k]; } if (b) { for (k in b) { o[k] = b[k]; } } return o; }

  /* ── [v2.4.0] 얼굴 포커스 초상화 — SPRITE_PORTRAIT_POS 맵으로 무기 날이 아닌 얼굴 중심을 크롭 ── */
  function portraitStyle(key) {
    var pp = (typeof SPRITE_PORTRAIT_POS !== 'undefined' && SPRITE_PORTRAIT_POS[key]) ? SPRITE_PORTRAIT_POS[key] : [0.5, 0.2];
    return 'left:50%;top:50%;transform:translate(-' + (pp[0] * 100).toFixed(2) + '%,-' + (pp[1] * 100).toFixed(2) + '%);height:600%';
  }
  function portraitHtml(key, sizeCls) {
    var k = String(key || 'wanderer');
    return '<span class="portrait ' + (sizeCls || 's28') + '"><img src="/img/sprite/' + encodeURIComponent(k) + '.webp" alt="" style="' + portraitStyle(k) + '"></span>';
  }

  /* ── Web Audio API: 외부 파일 없는 절차적 타격음 ── */
  var AC = null;
  function ac() {
    if (!AC) { try { AC = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { AC = null; } }
    if (AC && AC.state === 'suspended') { try { AC.resume(); } catch (e) {} }
    return AC;
  }
  function tone(freq, dur, type, vol, slideTo, delay) {
    var c = ac(); if (!c || !S.sound) { return; }
    var t0 = c.currentTime + (delay || 0);
    var o = c.createOscillator(); var g = c.createGain();
    o.type = type || 'sine'; o.frequency.setValueAtTime(freq, t0);
    if (slideTo) { o.frequency.exponentialRampToValueAtTime(Math.max(20, slideTo), t0 + dur); }
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(vol || 0.12, t0 + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(c.destination); o.start(t0); o.stop(t0 + dur + 0.03);
  }
  function noise(dur, vol, freq, q, delay) {
    var c = ac(); if (!c || !S.sound) { return; }
    var t0 = c.currentTime + (delay || 0);
    var len = Math.max(1, Math.floor(c.sampleRate * dur));
    var buf = c.createBuffer(1, len, c.sampleRate);
    var d = buf.getChannelData(0);
    for (var i = 0; i < len; i++) { d[i] = (Math.random() * 2 - 1) * (1 - i / len); }
    var src = c.createBufferSource(); src.buffer = buf;
    var f = c.createBiquadFilter(); f.type = 'bandpass'; f.frequency.value = freq || 1800; f.Q.value = q || 0.9;
    var g = c.createGain(); g.gain.value = vol || 0.15;
    src.connect(f); f.connect(g); g.connect(c.destination); src.start(t0);
  }
  var SFX = {
    clang: function () { noise(0.16, 0.22, 3200, 1.6); tone(2200, 0.18, 'triangle', 0.12, 900); tone(1400, 0.22, 'square', 0.06, 600); },
    whoosh: function () { noise(0.2, 0.16, 900, 0.7); tone(300, 0.22, 'sawtooth', 0.06, 120); },
    parry: function () { tone(1800, 0.16, 'sine', 0.14, 1200); noise(0.08, 0.12, 4200, 2.2); },
    hit: function () { noise(0.12, 0.2, 500, 0.6); tone(140, 0.2, 'sine', 0.16, 55); },
    ult: function () { noise(0.4, 0.28, 160, 0.5); tone(70, 0.55, 'sine', 0.25, 32); tone(520, 0.4, 'sawtooth', 0.08, 130, 0.05); noise(0.3, 0.2, 2800, 1.2, 0.16); },
    arrow: function () { noise(0.28, 0.09, 2600, 2.5); tone(700, 0.22, 'sine', 0.03, 1500); },
    boom: function () { noise(0.55, 0.3, 120, 0.4); tone(60, 0.5, 'sine', 0.22, 28); },
    wave: function () { noise(0.9, 0.24, 420, 0.5); tone(120, 0.9, 'sine', 0.1, 60); },
    ambush: function () { noise(0.09, 0.2, 5200, 1.8); noise(0.09, 0.2, 5200, 1.8, 0.11); tone(900, 0.18, 'sawtooth', 0.07, 200); },
    win: function () { [523, 659, 784, 1046].forEach(function (f, i) { tone(f, 0.22, 'triangle', 0.12, null, i * 0.11); }); },
    lose: function () { [392, 330, 262].forEach(function (f, i) { tone(f, 0.34, 'sine', 0.12, null, i * 0.16); }); },
    rain: function () { noise(1.4, 0.12, 1500, 0.4); },
    tick: function () { tone(880, 0.05, 'square', 0.05); },
    gust: function () { noise(0.5, 0.08, 420, 0.5); tone(180, 0.5, 'sine', 0.03, 90); },
    dragon: function () { noise(0.5, 0.16, 300, 0.6); tone(110, 0.55, 'sawtooth', 0.1, 220); tone(660, 0.3, 'sine', 0.05, 990, 0.06); },
    serpent: function () { noise(0.1, 0.14, 4200, 1.8); noise(0.1, 0.14, 4800, 1.8, 0.12); noise(0.1, 0.14, 5200, 1.8, 0.24); tone(1200, 0.12, 'triangle', 0.06, 500); },
    meteor: function () { noise(0.45, 0.24, 180, 0.5); tone(90, 0.5, 'sine', 0.16, 35); noise(0.3, 0.2, 900, 0.6, 0.2); },
    thunder: function () { noise(0.12, 0.3, 5200, 1.4); tone(180, 0.4, 'square', 0.1, 42); noise(0.5, 0.22, 260, 0.5, 0.06); },
    solar: function () { tone(880, 0.28, 'triangle', 0.09, 1320); tone(1320, 0.32, 'sine', 0.07, 1760, 0.08); noise(0.25, 0.1, 3600, 1.4, 0.05); }
  };

  /* ══════════ 캔버스 & VFX 엔진 ══════════ */
  var duelCv, duelCtx, lastCssW = 0;
  var VFX = { sparks: [], rings: [], auras: [], slashes: [], arcs: [], glints: [], streaks: [], cracks: [], flashes: [], embers: [], rain: [], arrows: [], waves: [], blades: [], dust: [], skids: [], shake: 0, shakeEnd: 0, stopUntil: 0, frozenAt: 0, zoom: null };
  VFX.sig = []; VFX.sweeps = []; VFX.stars = [];
  var AMB = { fire: [] };
  function initAmbient(arr, n) { arr.length = 0; for (var i = 0; i < n; i++) { arr.push({ x: Math.random(), y: Math.random(), s: rnd(0.4, 1.6), v: rnd(0.004, 0.016), ph: rnd(0, 6.28), hue: Math.random() }); } }
  function fit(cv) {
    var w = cv.clientWidth || 400, h = cv.clientHeight || 200, dpr = Math.min(2, window.devicePixelRatio || 1);
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    return { w: w, h: h, dpr: dpr };
  }
  function drawAmbient(ctx, arr, w, h, now, warm) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < arr.length; i++) {
      var e = arr[i];
      var y = 1 - ((e.y + now * e.v * 0.001) % 1);
      var x = (e.x + Math.sin(now * 0.0004 + e.ph) * 0.03) % 1;
      var a = 0.25 + 0.5 * Math.abs(Math.sin(now * 0.0011 + e.ph));
      var r = e.s * (warm ? 1.4 : 0.9);
      ctx.beginPath();
      ctx.fillStyle = warm ? ('rgba(255,' + Math.floor(120 + e.hue * 90) + ',40,' + a.toFixed(2) + ')') : ('rgba(190,220,255,' + (a * 0.6).toFixed(2) + ')');
      ctx.shadowColor = warm ? '#fb923c' : '#93c5fd'; ctx.shadowBlur = 8;
      ctx.arc(x * w, y * h, r, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }
  function addShake(px, ms) { VFX.shake = Math.max(VFX.shake, px); VFX.shakeEnd = performance.now() + (ms || 320); }
  function hitStop(ms) { var n = performance.now(); VFX.stopUntil = Math.max(VFX.stopUntil, n + ms); }
  function addSparks(x, y, n, color, power, spread, grav) {
    for (var i = 0; i < n; i++) {
      var a = rnd(0, Math.PI * 2), sp = rnd(0.4, 1) * (power || 260);
      VFX.sparks.push({ x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 40, g: grav == null ? 520 : grav, t0: performance.now(), life: rnd(0.28, 0.7), color: color || '#fde68a', size: rnd(1.0, 2.3), spread: spread || 0 });
    }
  }
  function addRing(x, y, r0, r1, color, dur, width) { VFX.rings.push({ x: x, y: y, r0: r0, r1: r1, color: color || '#fde68a', t0: performance.now(), dur: dur || 420, width: width || 3 }); }
  /* ── [v2.4.0] 화염 먹빛 오라 — 유화 VFX 위에 얹던 얇은 네온 원형 링을 대신하는 따뜻하고 절제된 금·엠버 잉크 광채 ── */
  function addEmberAura(x, y, r, dur) { VFX.auras.push({ x: x, y: y, r: r || 160, t0: performance.now(), dur: dur || 640 }); }
  function addGlint(x, y, color, dur, size) {
    VFX.glints.push({ x: x, y: y, color: color || '#fff7d6', t0: performance.now(), dur: dur || 300, size: size || 26 });
  }
  function addStreaks(x, y, n, dir, color, len) {
    var t0 = performance.now();
    for (var i = 0; i < n; i++) {
      VFX.streaks.push({ x: x + rnd(-16, 16), y: y + rnd(-52, 46), len: (len || 70) * rnd(0.6, 1.3), dir: dir || 1, color: color || '#dbeafe', t0: t0 + i * 10, dur: rnd(180, 320), w: rnd(1.3, 3.4) });
    }
  }
  function addCracks(x, y, color, dur, r) {
    var segs = [], n = 7, i, j;
    for (i = 0; i < n; i++) {
      var a = (i / n) * Math.PI * 2 + rnd(-0.3, 0.3);
      var pts = [[0, 0]];
      var rr = (r || 60) * rnd(0.62, 1.0);
      for (j = 1; j <= 3; j++) {
        var q = j / 3;
        pts.push([Math.cos(a) * rr * q + rnd(-5, 5), Math.sin(a) * rr * q * 0.34 + rnd(-2, 2)]);
      }
      segs.push(pts);
    }
    VFX.cracks.push({ x: x, y: y, segs: segs, color: color || '#fde68a', t0: performance.now(), dur: dur || 520 });
  }
  /* [v1.8.3] 검기/참격 궤적 — 거대한 테이퍼드 초승달 아크(다층) */
  function addSlash(side, kind, color, enhance, opt) {
    opt = opt || {};
    var enh = Number(enhance || 0);
    var rg = RIG[side];
    var W = Wpx(), H = Hpx(), G = geom(W, H);
    var dir = side === 'L' ? 1 : -1;
    var sH = (rg && rg.sH) ? rg.sH : H * SPRITE_SCALE;
    var px = (rg && rg.px) ? rg.px : (side === 'L' ? W * 0.34 : W * 0.66);
    var py = (rg && rg.py) ? rg.py : G.groundY;
    // [v1.8.5] 아크 중심을 칼끝 쪽(공격자 앞)으로 당기고 반경을 무대 안에 맞춰 — 거대 초승달이 화면 밖으로 잘리지 않고 상대 앞을 가로지른다
    var cx0 = px + dir * sH * (kind === 'guard' ? 0.02 : 0.20) + (opt.dx || 0);
    var cy0 = py - sH * 0.44;
    var t0 = performance.now();
    var col = color || '#22d3ee';
    var lite = opt.lite || '#e0f2fe';
    var big = 1 + Math.min(0.10, enh * 0.004) + (enh >= 20 ? 0.03 : 0);
    var seed = Math.floor(Math.random() * 90) + 1;
    function push(o) {
      VFX.arcs.push(Object.assign({ side: side, dir: dir, cx: cx0, cy: cy0, rot: 0, r: sH * 0.58, a0: -1.5, a1: 0.7, thick: 0.16, color: col, lite: lite, t0: t0, dur: 420, seed: seed }, o));
    }
    /* [v1.8.4] '휘두르는 모션 크게' — 200°~250° 광폭 스윕 · 궤적 유지 1.25배 */
    /* [v1.8.5] 반경은 무대 안에 들어오게(0.51~0.68 sH) + 중심을 공격자 앞으로 — 초승달이 상대 앞을 가로질러 선명하게 보인다 */
    if (kind === 'quick') {
      push({ r: sH * 0.56 * big, a0: -1.62, a1: 1.00, thick: 0.085, dur: 410, t0: t0, cx: cx0 + dir * sH * 0.04 });
      push({ r: sH * 0.51 * big, a0: -1.28, a1: 1.06, thick: 0.07, dur: 380, t0: t0 + 95, seed: seed + 7, lite: '#e0f2fe', cx: cx0 + dir * sH * 0.05 });
      push({ r: sH * 0.53 * big, a0: 1.26, a1: -0.96, thick: 0.07, dur: 360, t0: t0 + 185, seed: seed + 13, color: opt.color2 || col, lite: '#fef9c3', cx: cx0 + dir * sH * 0.04 });
    } else if (kind === 'heavy') {
      push({ r: sH * 0.56 * big, a0: -2.50, a1: 1.38, thick: 0.115, dur: 590, t0: t0, cx: cx0 + dir * sH * 0.06, cy: cy0 - sH * 0.04 });
      push({ r: sH * 0.51 * big, a0: -2.16, a1: 1.16, thick: 0.07, dur: 530, t0: t0 + 40, seed: seed + 5, color: '#fecdd3', lite: '#fff1f2', cx: cx0 + dir * sH * 0.07, cy: cy0 - sH * 0.03 });
    } else if (kind === 'guard') {
      push({ r: sH * 0.66 * big, a0: -1.55, a1: 1.55, thick: 0.07, dur: 520, t0: t0, lite: '#dbeafe' });
      push({ r: sH * 0.73 * big, a0: -1.28, a1: 1.28, thick: 0.045, dur: 470, t0: t0 + 40, seed: seed + 3 });
    } else if (kind === 'thrust') {
      push({ r: sH * 0.56 * big, a0: -1.00, a1: 0.90, thick: 0.08, dur: 430, t0: t0, cx: cx0 + dir * sH * 0.04 });
      push({ r: sH * 0.61 * big, a0: -0.78, a1: 0.72, thick: 0.05, dur: 400, t0: t0 + 30, seed: seed + 4, lite: '#e0f2fe', cx: cx0 + dir * sH * 0.04 });
    } else if (kind === 'ult') {
      push({ r: sH * 0.56 * big, a0: -2.20, a1: 1.10, thick: 0.115, dur: 620, t0: t0, cx: cx0 + dir * sH * 0.06, cy: cy0 + sH * 0.02 });
      push({ r: sH * 0.52 * big, a0: 1.76, a1: -1.06, thick: 0.085, dur: 580, t0: t0 + 110, seed: seed + 9, color: opt.color2 || '#fb7185', lite: '#fde68a', cx: cx0 + dir * sH * 0.07, cy: cy0 - sH * 0.02 });
      push({ r: sH * 0.60 * big, a0: -1.66, a1: 0.96, thick: 0.05, dur: 500, t0: t0 + 60, seed: seed + 21, color: '#fde047', lite: '#fff7d6', cx: cx0 + dir * sH * 0.06, cy: cy0 - sH * 0.02 });
    } else {
      push({ r: sH * 0.56 * big, a0: -1.96, a1: 1.10, thick: 0.15, dur: 520, t0: t0, cx: cx0 + dir * sH * 0.04 });
    }
    if (enh >= 15) { addSparks(px + dir * sH * 0.30, cy0, 16, col, 260); }
    addSweep(side, kind, color, { enhance: enhance });
  }
  function addFlash(color, alpha, dur) { VFX.flashes.push({ color: color || '#fff', alpha: alpha || 0.55, t0: performance.now(), dur: dur || 140 }); }
  function addDustAt(x, y, n, dirX, power, warm) {
    for (var i = 0; i < n; i++) {
      VFX.dust.push({ x: x + rnd(-7, 7), y: y + rnd(-2, 2), vx: (dirX || 0) * rnd(10, 70) * (power || 1) + rnd(-24, 24), vy: -rnd(4, 36), r: rnd(4, 9), vr: rnd(8, 26), t0: performance.now(), life: rnd(380, 760), warm: !!warm });
    }
  }
  function clearVFX() { VFX.sparks.length = 0; VFX.rings.length = 0; VFX.auras.length = 0; VFX.slashes.length = 0; VFX.arcs.length = 0; VFX.glints.length = 0; VFX.streaks.length = 0; VFX.cracks.length = 0; VFX.flashes.length = 0; VFX.arrows.length = 0; VFX.waves.length = 0; VFX.blades.length = 0; VFX.rain.length = 0; VFX.dust.length = 0; VFX.skids.length = 0; VFX.sig.length = 0; VFX.sweeps.length = 0; VFX.stars.length = 0; VFX.zoom = null; }

  /* ── [v1.8.3] 거대 초승달 검기 궤적 · 글린트 · 스피드라인 · 지면 균열 ── */
  function crescentPath(ctx, R, a0, a1, uT, uH, thick) {
    if (uH - uT < 0.02) { return false; }
    var N = 26, i, q, u, a, prof, w;
    function profAt(qq) {
      // 꼬리(q→0)는 가늘게, 선두(q→1) 부근에서 두꺼워졌다가 끝은 뾰족하게 — 실제 검기 궤적 형태
      var sn = Math.sin(Math.PI * Math.pow(qq, 1.9));
      return Math.pow(Math.max(0, sn), 0.45) * (0.35 + 0.65 * qq);
    }
    ctx.beginPath();
    for (i = 0; i <= N; i++) {
      q = i / N; u = uT + (uH - uT) * q;
      prof = profAt(q);
      w = R * thick * prof;
      a = a0 + (a1 - a0) * u;
      var xo = Math.cos(a) * (R + w * 0.55), yo = Math.sin(a) * (R + w * 0.55);
      if (i === 0) { ctx.moveTo(xo, yo); } else { ctx.lineTo(xo, yo); }
    }
    for (i = N; i >= 0; i--) {
      q = i / N; u = uT + (uH - uT) * q;
      prof = profAt(q);
      w = R * thick * prof;
      a = a0 + (a1 - a0) * u;
      ctx.lineTo(Math.cos(a) * (R - w * 0.55), Math.sin(a) * (R - w * 0.55));
    }
    ctx.closePath();
    return true;
  }
  function drawCrescent(ctx, w, h, s, now) {
    var p = clamp((now - s.t0) / s.dur, 0, 1);
    if (p <= 0 || p >= 1) { return; }
    var uH = ease(clamp(p / 0.36, 0, 1), 'out');
    var uT = ease(clamp((p - 0.26) / 0.74, 0, 1), 'in');
    var fade = clamp(1.08 - p * 1.02, 0, 1);
    if (fade <= 0.01) { return; }
    var R = s.r * (0.90 + 0.14 * uH);
    var col = s.color || '#22d3ee';
    var lite = s.lite || '#e0f2fe';
    ctx.save();
    ctx.translate(s.cx, s.cy);
    ctx.rotate(s.rot || 0);
    ctx.scale(s.dir, 1);
    // 1) 바깥 넓은 글로우 (가산)
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    if (crescentPath(ctx, R, s.a0, s.a1, uT, uH, s.thick * 1.45)) {
      ctx.globalAlpha = fade * 0.12;
      ctx.fillStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 14; ctx.fill();
    }
    ctx.restore();
    // 2) 본체 — 선명한 단색 초승달 (source-over 로 색이 날아가지 않게)
    if (crescentPath(ctx, R, s.a0, s.a1, uT, uH, s.thick)) {
      ctx.globalAlpha = fade * 0.58; ctx.fillStyle = col; ctx.fill();
    }
    // 3) 밝은 하이라이트 (얇게, 가산)
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    if (crescentPath(ctx, R * 1.006, s.a0, s.a1, uT, uH, s.thick * 0.42)) {
      ctx.globalAlpha = fade * 0.16; ctx.fillStyle = lite; ctx.fill();
    }
    ctx.restore();
    // 4) 백열 화이트 코어 — 칼날 끝(바깥쪽)을 따라 가는 가는 선
    if (crescentPath(ctx, R * 1.03, s.a0, s.a1, uT * 0.97 + 0.02, uH, s.thick * 0.15)) {
      ctx.globalAlpha = fade * 0.95; ctx.fillStyle = '#ffffff'; ctx.fill();
    }
    // 5) 궤적 선두 섬광 + 날려 나가는 불티·파편
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    var ah = s.a0 + (s.a1 - s.a0) * uH;
    if (uH > 0.12 && p < 0.8) {
      var hx = Math.cos(ah) * R, hy = Math.sin(ah) * R;
      var g = ctx.createRadialGradient(hx, hy, 0, hx, hy, R * 0.15);
      g.addColorStop(0, 'rgba(255,255,255,' + (fade * 0.85).toFixed(3) + ')');
      g.addColorStop(0.35, hexA(col, fade * 0.7));
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.globalAlpha = 1; ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(hx, hy, R * 0.15, 0, 6.283); ctx.fill();
    }
    for (var i = 0; i < 8; i++) {
      var fq = prand(i * 3.7 + s.seed) * 0.9;
      if (fq > uH - uT) { continue; }
      var fu = uT + fq;
      var fa = s.a0 + (s.a1 - s.a0) * fu;
      var fr = R + (10 + p * 42 * (0.4 + prand(i + 1)));
      var px2 = Math.cos(fa) * fr, py2 = Math.sin(fa) * fr;
      var sz = (1.6 + prand(i * 5.1 + s.seed) * 2.6) * (1 - p * 0.4);
      ctx.globalAlpha = fade * (0.55 + 0.4 * prand(i * 2.3));
      ctx.fillStyle = i % 3 === 0 ? '#ffffff' : (i % 3 === 1 ? col : '#fdba74');
      ctx.beginPath(); ctx.ellipse(px2, py2, sz * 1.7, sz, fa + p * 3.0, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    ctx.restore();
  }
  function drawGlint(ctx, g, now) {
    var p = clamp((now - g.t0) / g.dur, 0, 1);
    var k2 = Math.sin(Math.min(1, p * 1.15) * Math.PI);
    if (k2 <= 0.01) { return; }
    var sz = g.size * 0.66 * (0.55 + 0.75 * k2) * (1 - p * 0.25);
    var col = g.color || '#fff7d6';
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    ctx.translate(g.x, g.y);
    var rg = ctx.createRadialGradient(0, 0, 0, 0, 0, sz * 0.9);
    rg.addColorStop(0, 'rgba(255,255,255,' + (0.9 * k2).toFixed(3) + ')');
    rg.addColorStop(0.35, hexA(col, 0.65 * k2));
    rg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rg; ctx.beginPath(); ctx.arc(0, 0, sz * 0.9, 0, 6.283); ctx.fill();
    ctx.globalAlpha = k2 * 0.85;
    ctx.strokeStyle = '#ffffff'; ctx.lineCap = 'round'; ctx.shadowColor = col; ctx.shadowBlur = 8;
    for (var i = 0; i < 4; i++) {
      var a = i * Math.PI / 4;
      var l = (i % 2 === 0) ? sz * 1.4 : sz * 0.7;
      ctx.lineWidth = (i % 2 === 0) ? 1.8 : 1.2;
      ctx.beginPath(); ctx.moveTo(-Math.cos(a) * l, -Math.sin(a) * l); ctx.lineTo(Math.cos(a) * l, Math.sin(a) * l); ctx.stroke();
    }
    ctx.restore();
  }
  function drawStreak(ctx, s, now) {
    var p = clamp((now - s.t0) / s.dur, 0, 1);
    if (p <= 0 || p >= 1) { return; }
    var a = Math.sin(Math.min(1, p * 1.1) * Math.PI);
    var len = s.len * (0.55 + p * 0.9);
    var x0 = s.x - s.dir * p * 60;
    var x1 = x0 - s.dir * len;
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = a * 0.75;
    var g = ctx.createLinearGradient(x1, 0, x0, 0);
    g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(0.75, hexA(s.color, 0.55)); g.addColorStop(1, 'rgba(255,255,255,0.95)');
    ctx.strokeStyle = g; ctx.lineWidth = s.w; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(x1, s.y); ctx.lineTo(x0, s.y); ctx.stroke();
    ctx.restore();
  }
  function drawCracks(ctx, c, now) {
    var p = clamp((now - c.t0) / c.dur, 0, 1);
    var a = Math.pow(1 - p, 1.4);
    if (a <= 0.02) { return; }
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = a * 0.9;
    ctx.translate(c.x, c.y); ctx.strokeStyle = c.color; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.shadowColor = c.color; ctx.shadowBlur = 10;
    var grow = Math.min(1, p * 3.4);
    for (var i = 0; i < c.segs.length; i++) {
      var pts = c.segs[i];
      ctx.lineWidth = 2.6 * (1 - p * 0.5);
      ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]);
      for (var j = 1; j < pts.length; j++) { ctx.lineTo(pts[j][0] * grow, pts[j][1] * grow); }
      ctx.stroke();
    }
    ctx.globalAlpha = a * 0.6; ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.ellipse(0, 0, 40 + p * 46, 12 + p * 13, 0, 0, 6.283); ctx.stroke();
    ctx.restore();
  }
  /* [v2.1.0] BACK 레이어 이펙트 — 지면 균열 + 캐릭터 뒤 대기형 VFX 스프라이트(전투원보다 먼저) */
  function drawEffectsBack(ctx, w, h, now) {
    var i;
    VFX.cracks = VFX.cracks.filter(function (c2) { return now - c2.t0 < c2.dur; });
    for (i = 0; i < VFX.cracks.length; i++) { drawCracks(ctx, VFX.cracks[i], now); }
    drawV200Back(ctx, w, h, now);
  }
  function drawEffects(ctx, w, h, now) {
    var i;
    VFX.arcs = VFX.arcs.filter(function (a) { return now - a.t0 < a.dur; });
    for (i = 0; i < VFX.arcs.length; i++) { drawCrescent(ctx, w, h, VFX.arcs[i], now); }
    VFX.glints = VFX.glints.filter(function (g) { return now - g.t0 < g.dur; });
    for (i = 0; i < VFX.glints.length; i++) { drawGlint(ctx, VFX.glints[i], now); }
    VFX.streaks = VFX.streaks.filter(function (s2) { return now - s2.t0 < s2.dur; });
    for (i = 0; i < VFX.streaks.length; i++) { drawStreak(ctx, VFX.streaks[i], now); }
    VFX.rings = VFX.rings.filter(function (r) { return now - r.t0 < r.dur; });
    for (i = 0; i < VFX.rings.length; i++) {
      var rr = VFX.rings[i]; var p = clamp((now - rr.t0) / rr.dur, 0, 1);
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = (1 - p) * 0.46;
      ctx.strokeStyle = rr.color; ctx.lineWidth = rr.width * 0.8 * (1 - p * 0.6); ctx.shadowColor = rr.color; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.arc(rr.x, rr.y, rr.r0 + (rr.r1 - rr.r0) * (1 - Math.pow(1 - p, 2)), 0, 6.283); ctx.stroke(); ctx.restore();
    }
    // [v2.4.0] 따뜻한 금·엠버 잉크 오라 — 원형 네온 링 대체(경계선 없는 부드러운 광채, screen 합성)
    VFX.auras = VFX.auras.filter(function (a) { return now - a.t0 < a.dur; });
    for (i = 0; i < VFX.auras.length; i++) {
      var ar = VFX.auras[i]; var pa = clamp((now - ar.t0) / ar.dur, 0, 1);
      var envA = Math.sin(Math.PI * Math.min(1, pa * 1.04)) * (1 - pa * 0.30);
      if (envA <= 0.01) { continue; }
      var arx = ar.r * (0.84 + 0.24 * pa), ary = ar.r * (0.58 + 0.18 * pa);
      ctx.save(); ctx.globalCompositeOperation = 'screen';
      var ag = ctx.createRadialGradient(ar.x, ar.y, ar.r * 0.10, ar.x, ar.y, arx);
      ag.addColorStop(0, 'rgba(255,226,160,' + (0.22 * envA).toFixed(3) + ')');
      ag.addColorStop(0.48, 'rgba(244,178,66,' + (0.13 * envA).toFixed(3) + ')');
      ag.addColorStop(0.82, 'rgba(168,74,28,' + (0.05 * envA).toFixed(3) + ')');
      ag.addColorStop(1, 'rgba(120,52,18,0)');
      ctx.fillStyle = ag;
      ctx.beginPath(); ctx.ellipse(ar.x, ar.y, arx, ary, 0, 0, 6.283); ctx.fill();
      ctx.restore();
    }
    VFX.sparks = VFX.sparks.filter(function (s) { return now - s.t0 < s.life; });
    for (i = 0; i < VFX.sparks.length; i++) {
      var sp = VFX.sparks[i]; var p2 = clamp((now - sp.t0) / sp.life, 0, 1);
      sp.vy += sp.g * 0.016;
      sp.x += sp.vx * 0.016; sp.y += sp.vy * 0.016;
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = Math.max(0, 1 - p2) * 0.5;
      ctx.fillStyle = sp.color;
      ctx.beginPath(); ctx.arc(sp.x, sp.y, Math.max(0.3, sp.size * (1 - p2 * 0.5)) * 1.7, 0, 6.283); ctx.fill();
      ctx.globalAlpha = Math.max(0, 1 - p2);
      ctx.fillStyle = '#fff7e0';
      ctx.beginPath(); ctx.arc(sp.x, sp.y, Math.max(0.3, sp.size * (1 - p2 * 0.5)), 0, 6.283); ctx.fill(); ctx.restore();
    }
    VFX.flashes = VFX.flashes.filter(function (f) { return now - f.t0 < f.dur; });
    for (i = 0; i < VFX.flashes.length; i++) {
      var fl = VFX.flashes[i]; var p3 = clamp((now - fl.t0) / fl.dur, 0, 1);
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = fl.alpha * (1 - p3) * 0.85; ctx.fillStyle = fl.color; ctx.fillRect(0, 0, w, h); ctx.restore();
    }
    // 먼지 (지면 돌풍·착지·스키드)
    VFX.dust = VFX.dust.filter(function (d) { return now - d.t0 < d.life; });
    for (i = 0; i < VFX.dust.length; i++) {
      var du = VFX.dust[i]; var pd = clamp((now - du.t0) / du.life, 0, 1);
      du.x += du.vx * 0.016; du.y += du.vy * 0.016; du.vy += 26 * 0.016; du.vx *= 0.975; du.r += du.vr * 0.016;
      ctx.save(); ctx.globalAlpha = (1 - pd) * 0.42;
      var dg = ctx.createRadialGradient(du.x, du.y, 0, du.x, du.y, du.r);
      dg.addColorStop(0, du.warm ? 'rgba(255,210,150,.9)' : 'rgba(206,216,242,.85)'); dg.addColorStop(1, 'rgba(120,140,190,0)');
      ctx.fillStyle = dg; ctx.beginPath(); ctx.arc(du.x, du.y, du.r, 0, 6.283); ctx.fill(); ctx.restore();
    }
    // 화공 불화살
    VFX.arrows = VFX.arrows.filter(function (a) { return now - a.t0 < a.dur; });
    for (i = 0; i < VFX.arrows.length; i++) { drawArrow(ctx, w, h, VFX.arrows[i], now); }
    // 수공 파도
    VFX.waves = VFX.waves.filter(function (v) { return now - v.t0 < v.dur; });
    for (i = 0; i < VFX.waves.length; i++) { drawWave(ctx, w, h, VFX.waves[i], now); }
    // 매복 그림자 칼날
    VFX.blades = VFX.blades.filter(function (b) { return now - b.t0 < b.dur; });
    for (i = 0; i < VFX.blades.length; i++) { drawBlade(ctx, w, h, VFX.blades[i], now); }
    // 기우제 빗줄기
    VFX.rain = VFX.rain.filter(function (r2) { return now - r2.t0 < r2.dur; });
    for (i = 0; i < VFX.rain.length; i++) {
      var rn = VFX.rain[i]; var p4 = (now - rn.t0) / rn.dur;
      ctx.save(); ctx.globalAlpha = (1 - p4) * 0.6; ctx.strokeStyle = '#7dd3fc'; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(rn.x - 10, rn.y - 4); ctx.lineTo(rn.x + 10, rn.y + 4); ctx.stroke(); ctx.restore();
    }
    drawV200Effects(ctx, w, h, now);
  }
  function drawArrow(ctx, w, h, a, now) {
    var p = (now - a.t0) / a.dur;
    if (p < 0) { return; }
    var x = a.x0 + (a.x1 - a.x0) * p;
    var y = a.y0 + (a.y1 - a.y0) * p - Math.sin(p * Math.PI) * a.arc;
    var x2 = a.x0 + (a.x1 - a.x0) * Math.max(0, p - 0.06);
    var y2 = a.y0 + (a.y1 - a.y0) * Math.max(0, p - 0.06) - Math.sin(Math.max(0, p - 0.06) * Math.PI) * a.arc;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    ctx.strokeStyle = '#fdba74'; ctx.shadowColor = '#f97316'; ctx.shadowBlur = 12; ctx.lineWidth = 2.6; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(x2, y2); ctx.lineTo(x, y); ctx.stroke();
    ctx.fillStyle = '#fff7ed'; ctx.beginPath(); ctx.arc(x, y, 2.4, 0, 6.283); ctx.fill();
    ctx.restore();
    if (p >= 1 && !a.boomed) {
      a.boomed = true;
      var bx = a.x1, by = a.y1;
      addRing(bx, by, 4, 48, '#fb923c', 420, 4);
      addSparks(bx, by, 16, '#fdba74', 260);
      addFlash('#f97316', 0.18, 130);
      addShake(5, 160);
    }
  }
  function drawWave(ctx, w, h, v, now) {
    var p = (now - v.t0) / v.dur;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var x = v.dir > 0 ? (p * (w + 180) - 120) : (w - p * (w + 180) + 120);
    var grd = ctx.createLinearGradient(x - 130, 0, x + 130, 0);
    grd.addColorStop(0, 'rgba(34,211,238,0)'); grd.addColorStop(0.5, 'rgba(56,189,248,0.75)'); grd.addColorStop(1, 'rgba(255,255,255,0.9)');
    ctx.fillStyle = grd; ctx.globalAlpha = Math.sin(Math.min(1, p * 1.15) * Math.PI) * 0.95;
    ctx.beginPath();
    ctx.moveTo(x - 120, h);
    for (var t = 0; t <= 10; t++) {
      var yy = h - (t / 10) * h * 0.78 - Math.sin(p * 12 + t) * 10;
      ctx.lineTo(x - 120 + t * 24, yy);
    }
    ctx.lineTo(x + 130, h); ctx.closePath(); ctx.fill();
    if (Math.random() < 0.4) { addSparks(x + rnd(-60, 60), rnd(h * 0.35, h * 0.85), 3, '#67e8f9', 160); }
    ctx.restore();
  }
  function drawBlade(ctx, w, h, b, now) {
    var p = (now - b.t0) / b.dur;
    if (p < 0.5) { return; }
    var q = (p - 0.5) * 2;
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = Math.sin(q * Math.PI);
    ctx.strokeStyle = b.color || '#c084fc'; ctx.lineWidth = 4; ctx.shadowColor = b.color || '#a855f7'; ctx.shadowBlur = 18; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(b.x0, b.y0); ctx.lineTo(b.x0 + (b.x1 - b.x0) * Math.min(1, q * 2.4), b.y0 + (b.y1 - b.y0) * Math.min(1, q * 2.4)); ctx.stroke();
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(b.x0, b.y0); ctx.lineTo(b.x0 + (b.x1 - b.x0) * Math.min(1, q * 2.4), b.y0 + (b.y1 - b.y0) * Math.min(1, q * 2.4)); ctx.stroke();
    ctx.restore();
  }


  /* ══════════════════════════════════════════════════════════════════════════
     [v2.0.0] 스킬별 고유 연출(Signature VFX) · 칼날 스윕 리본 · 스킬 안무 이동(돌진·도약·관통)
     ══════════════════════════════════════════════════════════════════════════ */
  var SKILL_OF_WEAPON = { '청룡언월도': '청룡 파천참', '장팔사모': '흑사 연환돌', '방천화극': '화극 파쇄격', '철척사모': '뇌정 반격파', '삼첨도': '태양 삼연광' };
  var SKILL_FX_TYPE = { '청룡 파천참': 'dragon', '흑사 연환돌': 'serpent', '화극 파쇄격': 'meteor', '뇌정 반격파': 'thunder', '태양 삼연광': 'solar' };
  var SKILL_PAL = {
    '청룡 파천참': { main: '#10b981', hi: '#6ee7b7', lite: '#ecfdf5', glow: '#34d399', acc: '#22d3ee' },
    '흑사 연환돌': { main: '#6d28d9', hi: '#a78bfa', lite: '#ede9fe', glow: '#8b5cf6', acc: '#cbd5e1' },
    '화극 파쇄격': { main: '#f97316', hi: '#fb923c', lite: '#fff7ed', glow: '#ef4444', acc: '#fde047' },
    '뇌정 반격파': { main: '#22d3ee', hi: '#fde047', lite: '#f0fdff', glow: '#38bdf8', acc: '#facc15' },
    '태양 삼연광': { main: '#fbbf24', hi: '#fde68a', lite: '#fffbeb', glow: '#f59e0b', acc: '#fff7d6' },
    '천하무쌍격': { main: '#b45309', hi: '#fbbf24', lite: '#fef3c7', glow: '#dc2626', acc: '#fde047' },
    '단기구주': { main: '#93c5fd', hi: '#e2e8f0', lite: '#ffffff', glow: '#60a5fa', acc: '#bae6fd' },
    '적벽화검': { main: '#ef4444', hi: '#fb923c', lite: '#fff1d0', glow: '#f97316', acc: '#fde047' },
    '청룡언월참': { main: '#10b981', hi: '#6ee7b7', lite: '#ecfdf5', glow: '#34d399', acc: '#a7f3d0' },
    '장팔의 포효': { main: '#b91c1c', hi: '#fb923c', lite: '#fff7ed', glow: '#7f1d1d', acc: '#fde047' },
    '난세의 간웅': { main: '#7c3aed', hi: '#fbbf24', lite: '#fef3c7', glow: '#4c1d95', acc: '#fde047' }
  };
  var ULT_SKILL_BY_GEN = { '여포': '천하무쌍격', '조운': '단기구주', '주유': '적벽화검', '관우': '청룡언월참', '장비': '장팔의 포효', '조조': '난세의 간웅' };
  var ULT_KIND_BY_SKILL = { '천하무쌍격': 'ult_lubu', '단기구주': 'ult_zhaoyun', '적벽화검': 'ult_zhouyu', '청룡언월참': 'ult_guanyu', '장팔의 포효': 'ult_zhangfei', '난세의 간웅': 'ult_caocao' };
  var SWEEP_KIND = {
    heavy: { a0: -2.18, a1: 0.72, thick: 0.21, dur: 340, R: 0.52, hitY: 0.58 },
    quick: { a0: -1.28, a1: 0.86, thick: 0.14, dur: 250, R: 0.54, hitY: 0.6 },
    thrust: { a0: -0.72, a1: 0.4, thick: 0.16, dur: 240, R: 0.55, hitY: 0.56 },
    guard: { a0: -1.5, a1: 1.5, thick: 0.09, dur: 300, R: 0.6, hitY: 0.5 },
    ult: { a0: -2.5, a1: 0.92, thick: 0.25, dur: 440, R: 0.56, hitY: 0.56 }
  };

  function skillPal(name) { return SKILL_PAL[name] || { main: '#f4b242', hi: '#fde68a', lite: '#fffbe6', glow: '#f59e0b', acc: '#fff' }; }
  function skillFxType(name) { return SKILL_FX_TYPE[name] || 'slash'; }
  function weaponSkillOf(side) {
    var rg = RIG[side];
    var base = (rg && rg.meta && rg.meta.weapon_base) || '';
    return SKILL_OF_WEAPON[base] || '';
  }

  function showSkillPill(name, color, icon) {
    var el = $('skillPill');
    if (!el || !name) { return; }
    el.textContent = (icon || '🗡') + ' ' + name + '!';
    el.style.color = color || '#fff';
    el.style.borderColor = color || '#f4b242';
    el.classList.remove('show'); void el.offsetWidth; el.classList.add('show');
  }

  /* ── [v2.0.0] 칼날 스윕 리본 — 무기 원소 색으로 어깨 뒤 → 타격점을 가로지르는 테이퍼드 궤적 ── */
  function addStar(x, y, color, size, dur) {
    VFX.stars.push({ x: x, y: y, color: color || '#ffffff', size: size || 16, t0: performance.now(), dur: dur || 200, rot: rnd(-0.5, 0.5) });
  }
  function drawStar(ctx, st, now) {
    var p = clamp((now - st.t0) / st.dur, 0, 1);
    if (p <= 0 || p >= 1) { return; }
    var k = Math.sin(Math.min(1, p * 1.04) * Math.PI);
    var grow = 0.55 + 0.8 * easeOutExpo(clamp(p * 1.5, 0, 1));
    var sz = st.size * grow * (0.55 + 0.45 * k);
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.translate(st.x, st.y); ctx.rotate(st.rot);
    var rg = ctx.createRadialGradient(0, 0, 0, 0, 0, sz * 1.2);
    rg.addColorStop(0, 'rgba(255,255,255,' + (0.95 * k).toFixed(3) + ')');
    rg.addColorStop(0.32, hexA(st.color, 0.78 * k));
    rg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rg; ctx.beginPath(); ctx.arc(0, 0, sz * 1.2, 0, 6.283); ctx.fill();
    for (var i = 0; i < 8; i++) {
      var ang = i * Math.PI / 4;
      var len = (i % 2 === 0) ? sz * (i % 4 === 0 ? 2.9 : 1.6) : sz * 0.95;
      var wd = sz * (i % 2 === 0 ? 0.16 : 0.11);
      ctx.save(); ctx.rotate(ang);
      ctx.fillStyle = i % 2 === 0 ? '#ffffff' : st.color;
      ctx.globalAlpha = k * (i % 2 === 0 ? 0.92 : 0.7);
      ctx.beginPath(); ctx.moveTo(0, -wd); ctx.lineTo(len, 0); ctx.lineTo(0, wd); ctx.closePath(); ctx.fill();
      ctx.restore();
    }
    ctx.restore();
  }
  function addClangSparks(x, y, dir, pal, mult) {
    var now = performance.now();
    for (var i = 0; i < 16; i++) {
      var a = (dir > 0 ? 0 : Math.PI) + rnd(-0.95, 0.95);
      var sp = rnd(220, 660) * (mult || 1);
      VFX.sparks.push({ x: x + rnd(-4, 4), y: y + rnd(-6, 6), vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - rnd(20, 120), g: 620, t0: now + rnd(0, 30), life: rnd(0.2, 0.52), color: i % 3 === 0 ? '#ffffff' : (i % 3 === 1 ? ((pal && pal.hi) || '#fde68a') : ((pal && pal.main) || '#fbbf24')), size: rnd(1.0, 2.3), spread: 0 });
    }
  }
  function addSweep(side, kind, color, opt) {
    opt = opt || {};
    var rg = RIG[side];
    if (!rg || !rg.meta) { return; }
    var W = Wpx(), H = Hpx(), G = geom(W, H);
    var dir = side === 'L' ? 1 : -1;
    var pal = skillPal(weaponSkillOf(side));
    var cfg = SWEEP_KIND[kind] || SWEEP_KIND.heavy;
    var sH = (rg.sH || H * SPRITE_SCALE), sW = (rg.sW || sH * 0.8);
    var px = rg.px || (rg.home * W), py = rg.py || G.groundY;
    var enh = Number(opt.enhance || (rg.meta && rg.meta.enhance_level) || 0);
    VFX.sweeps.push({ dir: dir, px: px, py: py, sH: sH, sW: sW, kind: kind, a0: cfg.a0, a1: cfg.a1,
      thick: cfg.thick * (1 + Math.min(0.28, enh * 0.012)), dur: cfg.dur, R: cfg.R, hitY: cfg.hitY,
      pal: pal, t0: performance.now(), seed: Math.floor(Math.random() * 90) + 1, ult: kind === 'ult' });
    var cx = px + dir * sW * 0.40, cy = py - sH * cfg.hitY;
    addStar(cx, cy, pal.lite, (kind === 'ult' ? 22 : 15) + Math.min(9, enh * 0.35), kind === 'ult' ? 240 : 190);
    addClangSparks(cx, cy, dir, pal, (kind === 'ult' ? 1.35 : 1) + Math.min(0.4, enh * 0.015));
    addDustAt(px + dir * sW * 0.16, G.groundY + 1, kind === 'ult' ? 7 : 4, dir, 0.7);
  }
  function drawSweep(ctx, w, h, s, now) {
    var p = clamp((now - s.t0) / s.dur, 0, 1);
    if (p <= 0 || p >= 1) { return; }
    var uH = easeOutExpo(clamp(p / 0.46, 0, 1));
    var uT = ease(clamp((p - 0.30) / 0.70, 0, 1), 'in') * 0.92;
    var uHead = Math.max(0.02, uH), uTail = Math.min(uT, uHead - 0.02);
    if (uHead - uTail < 0.02) { return; }
    var fade = clamp(1.06 - p * 1.0, 0, 1);
    var R = s.sH * s.R;
    var pal = s.pal || skillPal('');
    var N = 22, i, q, a, prof, wd;
    var cx = s.px + s.dir * s.sW * 0.06, cy = s.py - s.sH * 0.5;
    var ribbon = function (ctx2, Rr, th, qa, qb) {
      ctx2.beginPath();
      for (i = 0; i <= N; i++) {
        q = qa + (qb - qa) * (i / N);
        prof = Math.pow(Math.max(0, q), 1.85) * (1 - 0.12 * Math.pow(q, 9));
        wd = Rr * th * prof;
        a = s.a0 + (s.a1 - s.a0) * q;
        var xo = Math.cos(a) * (Rr + wd * 0.55), yo = Math.sin(a) * (Rr + wd * 0.55);
        if (i === 0) { ctx2.moveTo(xo, yo); } else { ctx2.lineTo(xo, yo); }
      }
      for (i = N; i >= 0; i--) {
        q = qa + (qb - qa) * (i / N);
        prof = Math.pow(Math.max(0, q), 1.85) * (1 - 0.12 * Math.pow(q, 9));
        wd = Rr * th * prof;
        a = s.a0 + (s.a1 - s.a0) * q;
        ctx2.lineTo(Math.cos(a) * (Rr - wd * 0.55), Math.sin(a) * (Rr - wd * 0.55));
      }
      ctx2.closePath();
    };
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(s.dir, 1);
    // 1) 바깥 번짐 글로우
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = fade * 0.18;
    ctx.fillStyle = pal.main; ctx.shadowColor = pal.glow || pal.main; ctx.shadowBlur = 14;
    ribbon(ctx, R * 1.01, s.thick * 1.5, uTail, uHead); ctx.fill();
    ctx.restore();
    // 2) 본체 — 꼬리에서 선두로 갈수록 짙어지는 그라데이션 테이퍼드 스미어
    var aTail = s.a0 + (s.a1 - s.a0) * uTail, aHead = s.a0 + (s.a1 - s.a0) * uHead;
    var gx0 = Math.cos(aTail) * R, gy0 = Math.sin(aTail) * R;
    var gx1 = Math.cos(aHead) * R, gy1 = Math.sin(aHead) * R;
    var grd = ctx.createLinearGradient(gx0, gy0, gx1, gy1);
    grd.addColorStop(0, hexA(pal.main, 0));
    grd.addColorStop(0.35, hexA(pal.main, 0.62));
    grd.addColorStop(0.82, hexA(pal.hi || pal.main, 0.96));
    grd.addColorStop(1, '#ffffff');
    ctx.globalAlpha = fade * 0.72;
    ctx.fillStyle = grd;
    ribbon(ctx, R, s.thick, uTail, uHead); ctx.fill();
    // 3) 백열 선단 — 날카로운 하얀 칼끝 띠
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    var lq0 = Math.max(uTail, uHead - 0.30);
    ctx.globalAlpha = fade * 0.95;
    ctx.fillStyle = '#ffffff'; ctx.shadowColor = pal.lite || '#fff'; ctx.shadowBlur = 12;
    ribbon(ctx, R * 1.02, s.thick * 0.52, lq0, uHead); ctx.fill();
    ctx.restore();
    // 4) 선단 섬광 플레어 (칼끝이 지나가는 지점)
    if (uHead > 0.1 && p < 0.8) {
      var hx = Math.cos(aHead) * R, hy = Math.sin(aHead) * R;
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      var fr = s.sH * 0.16 * (0.6 + 0.6 * fade);
      var fg = ctx.createRadialGradient(hx, hy, 0, hx, hy, fr);
      fg.addColorStop(0, 'rgba(255,255,255,' + (fade * 0.95).toFixed(3) + ')');
      fg.addColorStop(0.3, hexA(pal.hi || pal.main, fade * 0.7));
      fg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = fg; ctx.globalAlpha = 1;
      ctx.beginPath(); ctx.arc(hx, hy, fr, 0, 6.283); ctx.fill();
      ctx.strokeStyle = '#ffffff'; ctx.lineCap = 'round'; ctx.globalAlpha = fade * 0.9; ctx.lineWidth = 1.6;
      for (var j2 = 0; j2 < 3; j2++) {
        var ja = aHead + (j2 - 1) * 0.5;
        ctx.beginPath(); ctx.moveTo(hx + Math.cos(ja) * fr * 0.4, hy + Math.sin(ja) * fr * 0.4);
        ctx.lineTo(hx + Math.cos(ja) * fr * 1.55, hy + Math.sin(ja) * fr * 1.55); ctx.stroke();
      }
      ctx.restore();
    }
    // 5) 궤적을 따라 날아가는 금속 불티·파편
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var i2 = 0; i2 < 10; i2++) {
      var fq2 = prand(i2 * 3.7 + s.seed) * 0.9;
      if (fq2 > uHead - uTail) { continue; }
      var fu = uTail + fq2;
      var fa = s.a0 + (s.a1 - s.a0) * fu;
      var fr2 = R + 6 + p * 30 * (0.4 + prand(i2 + 1));
      var px2 = Math.cos(fa) * fr2, py2 = Math.sin(fa) * fr2;
      var sz = (1.4 + prand(i2 * 5.1 + s.seed) * 2.2) * (1 - p * 0.35);
      ctx.globalAlpha = fade * (0.5 + 0.4 * prand(i2 * 2.3));
      ctx.fillStyle = i2 % 3 === 0 ? '#ffffff' : (i2 % 3 === 1 ? (pal.hi || pal.main) : pal.main);
      ctx.beginPath(); ctx.ellipse(px2, py2, sz * 1.9, sz * 0.9, fa, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    ctx.restore();
  }

  /* ── 빔/크레센트 공용 테이퍼드 리본 헬퍼 ── */
  function beamRibbon(ctx, x0, y0, x1, y1, halfWMax, qa, qb, envPow) {
    var N = 16, q, qq, x, y, wv;
    ctx.beginPath();
    for (var i = 0; i <= N; i++) {
      q = i / N; qq = qa + (qb - qa) * q;
      x = x0 + (x1 - x0) * qq; y = y0 + (y1 - y0) * qq;
      wv = halfWMax * Math.pow(Math.sin(Math.PI * clamp(qq, 0.001, 0.999)), envPow || 0.7);
      if (i === 0) { ctx.moveTo(x, y - wv); } else { ctx.lineTo(x, y - wv); }
    }
    for (var j = N; j >= 0; j--) {
      q = j / N; qq = qa + (qb - qa) * q;
      x = x0 + (x1 - x0) * qq; y = y0 + (y1 - y0) * qq;
      wv = halfWMax * Math.pow(Math.sin(Math.PI * clamp(qq, 0.001, 0.999)), envPow || 0.7);
      ctx.lineTo(x, y + wv);
    }
    ctx.closePath();
  }

  /* ── [v2.1.0] 스킬 안무 — 절제된 무게중심 이동(한 걸음 전진·포즈 전환·복귀). 종이처럼 나는 도약/화면 밖 활공 금지 ── */
  function choreoZFront(side, until) {
    var rg = RIG[side];
    if (rg) { rg._zFrontUntil = Math.max(rg._zFrontUntil || 0, until); }
  }
  function choreoSkill(side, type, opt) {
    opt = opt || {};
    var rg = RIG[side];
    if (!rg || !rg.meta || opt.noMove) { return; }
    var now = performance.now(), home = rg.home || (side === 'L' ? 0.27 : 0.73);
    var mir = function (fx) { return side === 'L' ? fx : 1 - fx; };
    var keys, dur;
    if (opt.clash) {
      dur = 620;
      keys = [
        [0, {}],
        [110, { x: mir(0.31), jump: 0, crouch: 0.30, lean: -0.08, rot: -0.03, charge: 0.55, aura: 0.5, ghost: 0, atk: 0 }, 'inout'],
        [240, { x: mir(0.385), jump: 4, crouch: 0.16, lean: 0.13, rot: 0.06, charge: 0.30, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05 }, 'expo'],
        [330, { x: mir(0.37), jump: 0, crouch: 0.30, lean: 0.09, rot: 0.07, charge: 0, aura: 0.5, ghost: 0.2, atk: 1 }, 'out'],
        [520, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (type === 'dragon') {
      dur = 1000;
      keys = [
        [0, {}],
        [110, { x: mir(0.30), jump: 0, crouch: 0.34, lean: -0.08, rot: -0.03, charge: 0.5, aura: 0.5, ghost: 0, atk: 0, scale: 1 }, 'inout'],
        [260, { x: mir(0.335), jump: 3, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.25, aura: 0.6, ghost: 0.3, atk: 1, scale: 1.04 }, 'expo'],
        [400, { x: mir(0.33), jump: 0, crouch: 0.24, lean: 0.08, rot: 0.04, charge: 0, aura: 0.45, ghost: 0.15, atk: 1 }, 'out'],
        [620, { x: mir(0.30), jump: 0, crouch: 0.20, lean: 0.03, rot: 0, ghost: 0.05, atk: 1 }, 'inout'],
        [820, { x: mir(0.285), jump: 0, crouch: 0.12, lean: 0.02, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [980, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (type === 'serpent') {
      dur = 1080;
      keys = [
        [0, {}],
        [90, { x: mir(0.30), jump: 0, crouch: 0.36, lean: -0.09, rot: -0.03, charge: 0.6, aura: 0.5, ghost: 0, atk: 0 }, 'inout'],
        [190, { x: mir(0.345), jump: 2, crouch: 0.16, lean: 0.13, rot: 0.06, charge: 0.25, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05 }, 'expo'],
        [280, { x: mir(0.325), jump: 0, crouch: 0.26, lean: 0.08, rot: 0.03, ghost: 0.2, atk: 1 }, 'out'],
        [370, { x: mir(0.355), jump: 2, crouch: 0.15, lean: 0.12, rot: -0.05, ghost: 0.35, atk: 1 }, 'expo'],
        [470, { x: mir(0.35), jump: 0, crouch: 0.28, lean: 0.10, rot: 0.06, ghost: 0.25, atk: 1 }, 'out'],
        [560, { x: mir(0.375), jump: 3, crouch: 0.14, lean: 0.13, rot: 0.05, ghost: 0.4, atk: 1, scale: 1.06 }, 'expo'],
        [660, { x: mir(0.34), jump: 0, crouch: 0.26, lean: 0.04, rot: 0, ghost: 0.15, atk: 1 }, 'inout'],
        [860, { x: mir(0.29), jump: 0, crouch: 0.12, lean: 0.02, ghost: 0, atk: 0 }, 'inout'],
        [1070, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (type === 'meteor') {
      dur = 1080;
      keys = [
        [0, {}],
        [120, { x: mir(0.30), jump: 0, crouch: 0.42, lean: -0.09, rot: -0.03, charge: 0.7, aura: 0.6, ghost: 0, atk: 0 }, 'inout'],
        [300, { x: mir(0.32), jump: 10, crouch: 0.12, lean: 0.06, rot: 0.03, charge: 0.85, aura: 0.7, ghost: 0.15, atk: 1, scale: 1.05 }, 'out'],
        [420, { x: mir(0.335), jump: 12, crouch: 0.10, lean: 0.04, rot: 0, charge: 0.9, aura: 0.75, ghost: 0.1, atk: 1, scale: 1.06 }, 'sine'],
        [480, { x: mir(0.35), jump: 0, crouch: 0.52, lean: 0.12, rot: 0.08, charge: 0, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05 }, 'in'],
        [560, { x: mir(0.35), jump: 0, crouch: 0.42, lean: 0.08, rot: 0.05, ghost: 0.1, atk: 1 }, 'out'],
        [760, { x: mir(0.32), jump: 0, crouch: 0.26, lean: 0.04, rot: 0.02, ghost: 0, atk: 0 }, 'inout'],
        [900, { x: mir(0.285), jump: 0, crouch: 0.14, lean: 0.02, rot: 0, atk: 0 }, 'inout'],
        [1080, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (type === 'thunder') {
      dur = 780;
      keys = [
        [0, {}],
        [90, { x: mir(0.29), jump: 0, crouch: 0.30, lean: -0.07, rot: -0.03, charge: 0.7, aura: 0.55, ghost: 0, atk: 0 }, 'out'],
        [180, { x: mir(0.295), jump: 0, crouch: 0.34, lean: -0.09, rot: -0.04, charge: 0.85, aura: 0.65, ghost: 0, atk: 0 }, 'inout'],
        [260, { x: mir(0.335), jump: 2, crouch: 0.20, lean: 0.13, rot: 0.06, charge: 0.3, aura: 0.7, ghost: 0.3, atk: 1, scale: 1.04 }, 'expo'],
        [340, { x: mir(0.33), jump: 0, crouch: 0.28, lean: 0.09, rot: 0.05, charge: 0, aura: 0.55, ghost: 0.15, atk: 1 }, 'out'],
        [520, { x: mir(0.32), jump: 0, crouch: 0.22, lean: 0.05, rot: 0.02, ghost: 0, atk: 1 }, 'inout'],
        [640, { x: mir(0.29), jump: 0, crouch: 0.12, lean: 0.02, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [780, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (type === 'solar') {
      dur = 1040;
      keys = [
        [0, {}],
        [80, { x: mir(0.295), jump: 0, crouch: 0.32, lean: -0.07, rot: -0.03, charge: 0.55, aura: 0.5, ghost: 0, atk: 0 }, 'inout'],
        [210, { x: mir(0.335), jump: 2, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.25, aura: 0.6, ghost: 0.3, atk: 1, scale: 1.04 }, 'expo'],
        [330, { x: mir(0.35), jump: 3, crouch: 0.16, lean: 0.10, rot: -0.04, charge: 0.2, aura: 0.65, ghost: 0.3, atk: 1 }, 'expo'],
        [450, { x: mir(0.36), jump: 0, crouch: 0.28, lean: 0.12, rot: 0.05, charge: 0, aura: 0.55, ghost: 0.25, atk: 1 }, 'expo'],
        [560, { x: mir(0.345), jump: 0, crouch: 0.24, lean: 0.07, rot: 0.03, ghost: 0.1, atk: 1 }, 'out'],
        [740, { x: mir(0.30), jump: 0, crouch: 0.14, lean: 0.03, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [1040, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else {
      dur = 780;
      keys = [
        [0, {}],
        [110, { x: mir(0.30), jump: 0, crouch: 0.36, lean: -0.08, rot: -0.03, charge: 0.6, aura: 0.5, ghost: 0, atk: 0 }, 'inout'],
        [250, { x: mir(0.345), jump: 3, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.25, aura: 0.6, ghost: 0.3, atk: 1, scale: 1.04 }, 'expo'],
        [380, { x: mir(0.34), jump: 0, crouch: 0.28, lean: 0.08, rot: 0.04, charge: 0, aura: 0.45, ghost: 0.1, atk: 1 }, 'out'],
        [560, { x: mir(0.295), jump: 0, crouch: 0.12, lean: 0.02, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [780, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    }
    rg.freeXUntil = now + dur + 70;
    rigScript(side, keys);
  }

  function choreoUlt(side, kind, opt) {
    opt = opt || {};
    var rg = RIG[side];
    if (!rg || !rg.meta || opt.noMove) { return; }
    var now = performance.now(), home = rg.home || (side === 'L' ? 0.27 : 0.73);
    var mir = function (fx) { return side === 'L' ? fx : 1 - fx; };
    var keys, dur;
    if (kind === 'ult_lubu') {
      dur = 1120;
      keys = [
        [0, {}],
        [130, { x: mir(0.295), jump: 0, crouch: 0.42, lean: -0.09, rot: -0.03, charge: 0.9, aura: 0.75, ghost: 0, atk: 0, scale: 1.02 }, 'inout'],
        [330, { x: mir(0.32), jump: 12, crouch: 0.10, lean: 0.05, rot: 0.03, charge: 1, aura: 0.85, ghost: 0.2, atk: 1, scale: 1.05 }, 'out'],
        [470, { x: mir(0.345), jump: 8, crouch: 0.14, lean: 0.10, rot: 0.06, charge: 0.5, aura: 0.85, ghost: 0.3, atk: 1, scale: 1.06 }, 'sine'],
        [540, { x: mir(0.35), jump: 0, crouch: 0.50, lean: 0.12, rot: 0.08, charge: 0, aura: 0.7, ghost: 0.35, atk: 1, scale: 1.04 }, 'in'],
        [640, { x: mir(0.35), jump: 0, crouch: 0.40, lean: 0.08, rot: 0.05, ghost: 0.1, atk: 1 }, 'out'],
        [860, { x: mir(0.30), jump: 0, crouch: 0.22, lean: 0.03, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [1120, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (kind === 'ult_zhaoyun') {
      dur = 840;
      keys = [
        [0, {}],
        [100, { x: mir(0.28), jump: 0, crouch: 0.36, lean: -0.09, rot: -0.03, charge: 0.8, aura: 0.7, ghost: 0, atk: 0 }, 'inout'],
        [240, { x: mir(0.36), jump: 3, crouch: 0.16, lean: 0.14, rot: 0.06, charge: 0.25, aura: 0.8, ghost: 0.4, atk: 1, scale: 1.05 }, 'expo'],
        [340, { x: mir(0.365), jump: 0, crouch: 0.26, lean: 0.10, rot: 0.05, ghost: 0.25, atk: 1 }, 'out'],
        [420, { x: mir(0.35), jump: 0, crouch: 0.30, lean: 0.06, rot: 0.02, ghost: 0.1, atk: 1 }, 'inout'],
        [620, { x: mir(0.30), jump: 0, crouch: 0.14, lean: 0.02, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [840, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (kind === 'ult_zhouyu') {
      dur = 860;
      keys = [
        [0, {}],
        [130, { x: mir(0.32), jump: 0, crouch: 0.24, lean: 0.08, rot: 0.05, charge: 0.7, aura: 0.7, ghost: 0.15, atk: 1, scale: 1.03 }, 'out'],
        [320, { x: mir(0.27), jump: 2, crouch: 0.12, lean: -0.10, rot: -0.05, charge: 0.45, aura: 0.7, ghost: 0.3, atk: 0 }, 'out'],
        [480, { x: mir(0.245), jump: 0, crouch: 0.20, lean: -0.07, rot: -0.03, ghost: 0.15, atk: 0 }, 'out'],
        [620, { x: mir(0.28), jump: 0, crouch: 0.16, lean: 0.02, rot: 0, ghost: 0.05, atk: 0, scale: 1, charge: 0.2, aura: 0.5 }, 'inout'],
        [860, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else if (kind === 'ult_guanyu') {
      dur = 920;
      keys = [
        [0, {}],
        [120, { x: mir(0.295), jump: 0, crouch: 0.38, lean: -0.09, rot: -0.03, charge: 0.75, aura: 0.6, ghost: 0, atk: 0 }, 'inout'],
        [260, { x: mir(0.35), jump: 3, crouch: 0.18, lean: 0.13, rot: 0.06, charge: 0.4, aura: 0.75, ghost: 0.3, atk: 1, scale: 1.05 }, 'out'],
        [380, { x: mir(0.365), jump: 0, crouch: 0.30, lean: 0.11, rot: 0.07, charge: 0.15, aura: 0.75, ghost: 0.25, atk: 1, scale: 1.05 }, 'expo'],
        [500, { x: mir(0.355), jump: 0, crouch: 0.26, lean: 0.08, rot: 0.04, ghost: 0.1, atk: 1 }, 'inout'],
        [680, { x: mir(0.30), jump: 0, crouch: 0.14, lean: 0.03, rot: 0, ghost: 0, atk: 0 }, 'inout'],
        [920, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    } else {
      dur = 900;
      keys = [
        [0, {}],
        [130, { x: mir(0.30), jump: 0, crouch: 0.36, lean: -0.08, rot: -0.03, charge: 0.75, aura: 0.65, ghost: 0, atk: 0 }, 'inout'],
        [330, { x: mir(0.345), jump: 4, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.3, aura: 0.8, ghost: 0.3, atk: 1, scale: 1.05 }, 'expo'],
        [520, { x: mir(0.35), jump: 0, crouch: 0.32, lean: 0.10, rot: 0.06, charge: 0, aura: 0.65, ghost: 0.2, atk: 1 }, 'out'],
        [680, { x: mir(0.30), jump: 0, crouch: 0.20, lean: 0.04, rot: 0.02, ghost: 0, atk: 0 }, 'inout'],
        [900, { x: home, jump: 0, crouch: 0.08, lean: 0.035, rot: 0, ghost: 0, atk: 0, scale: 1, charge: 0, aura: 0.16 }, 'inout']
      ];
    }
    rg.freeXUntil = now + dur + 70;
    rigScript(side, keys);
  }

  /* ── [v2.0.0] 무기 스킬 시그니처 연출 디스패처 ── */
  function playSkillVfx(skillName, fxType, attacker, defender, ctx) {
    var opt = ctx || {};
    var nm = String(skillName || '');
    var W = Wpx(), H = Hpx(), G = geom(W, H), k = G.k;
    var att = attacker === 'R' ? 'R' : 'L';
    var def = (defender === 'L' || defender === 'R') ? defender : other(att);
    if (def === att) { def = other(att); }
    var type = fxType || skillFxType(nm);
    var pal = skillPal(nm);
    var rgA = RIG[att] || {}, rgD = RIG[def] || {};
    if (!rgA.meta) { return null; }
    var aPx = rgA.px || ((rgA.home || (att === 'L' ? 0.27 : 0.73)) * W);
    var dPx = rgD.px || ((rgD.home || (def === 'L' ? 0.27 : 0.73)) * W);
    var sH = rgD.sH || rgA.sH || H * SPRITE_SCALE;
    var gy = G.groundY;
    var dir = aPx <= dPx ? 1 : -1;
    var delay = opt.delayMs != null ? opt.delayMs : (type === 'thunder' ? 180 : 0);
    var dur = 900, impactMs = 0;
    if (type === 'dragon') { dur = 1150; }
    else if (type === 'serpent') { dur = 1050; }
    else if (type === 'meteor') { impactMs = 470; dur = impactMs + 900; }
    else if (type === 'thunder') { dur = 950; }
    else if (type === 'solar') { dur = 1020; }
    else { dur = 780; }
    var rec = { kind: type, name: nm, pal: pal, t0: performance.now() + delay, dur: dur, impactMs: impactMs,
      aSide: att, dSide: def, ax: aPx, dx: dPx, ay: gy - sH * 0.52, dy: gy - sH * 0.5,
      gy: gy, sH: sH, W: W, H: H, k: k, dir: dir, seed: Math.floor(Math.random() * 999) + 1 };
    VFX.sig.push(rec);
    showSkillPill(nm, pal.main, '🗡');
    var offs = [-0.17, 0.13, -0.04];
    if (type === 'dragon') {
      setTimeout(function () { addStar(dPx, rec.dy, pal.lite, 12, 200); addEmberAura(dPx, rec.dy, sH * 0.42, 620); addSparks(dPx, rec.dy, 12, pal.hi, 300, 0, 140); addSparks(dPx, rec.dy, 6, '#ffffff', 260, 0, 100); addFlash(pal.main, 0.05, 150); }, delay + 600);
      SFX.dragon();
    } else if (type === 'serpent') {
      for (var i = 0; i < 3; i++) {
        (function (ii) {
          setTimeout(function () {
            var by = rec.dy + offs[ii] * sH;
            addStar(dPx + dir * sH * 0.04, by, pal.hi, 9, 170);
            addSparks(dPx + dir * sH * 0.04, by, 8, pal.hi, 300, 0, 200);
          }, delay + 140 + ii * 150);
        })(i);
      }
      setTimeout(function () { addEmberAura(dPx, rec.dy, sH * 0.38, 560); SFX.clang(); }, delay + 470);
      SFX.serpent();
    } else if (type === 'meteor') {
      setTimeout(function () { addStar(dPx, gy - 10, '#fff7d6', 14, 210); addEmberAura(dPx, gy, sH * 0.48, 640); addSparks(dPx, gy, 14, '#fdba74', 320, 0, -30); addFlash('#f97316', 0.06, 140); addShake(8, 360); addZoom(0.055, dPx / W, 0.56, 340); SFX.clang(); SFX.boom(); }, delay + impactMs);
      SFX.meteor();
    } else if (type === 'thunder') {
      setTimeout(function () { addStar(dPx, rec.dy, '#f0fdff', 12, 190); addSparks(dPx, rec.dy, 14, pal.hi, 360, 0, 220); addFlash('#dff6ff', 0.10, 110); addShake(7, 300); addZoom(0.05, dPx / W, 0.5, 320); }, delay + 40);
      SFX.thunder();
    } else if (type === 'solar') {
      for (var j = 0; j < 3; j++) {
        (function (jj) {
          setTimeout(function () { addStar(dPx, rec.dy, '#fffbe6', 9, 180); addSparks(dPx, rec.dy, 8, pal.hi, 300, 0, 80); }, delay + 150 + jj * 120);
        })(j);
      }
      addFlash('#fde68a', 0.05, 170); SFX.solar();
    } else { SFX.whoosh(); }
    if (!opt.noMove) { choreoSkill(att, type, opt); }
    return rec;
  }

  /* ── [v2.0.0] 필살기 장군 고유 오버레이 ── */
  function playUltVfx(side, banner, opt) {
    opt = opt || {};
    var att = side === 'R' ? 'R' : 'L', def = other(att);
    var rg = RIG[att];
    if (!rg || !rg.meta) { return null; }
    var W = Wpx(), H = Hpx(), G = geom(W, H), k = G.k;
    var rgD = RIG[def] || {};
    var gen = rg.meta.general_name || '';
    var bn = String(banner || '');
    var skill = '';
    for (var key in ULT_SKILL_BY_GEN) { if (bn.indexOf(ULT_SKILL_BY_GEN[key]) >= 0) { skill = ULT_SKILL_BY_GEN[key]; break; } }
    if (!skill && ULT_SKILL_BY_GEN[gen]) { skill = ULT_SKILL_BY_GEN[gen]; }
    var kind = ULT_KIND_BY_SKILL[skill] || 'ult_halo';
    var aPx = rg.px || ((rg.home || (att === 'L' ? 0.27 : 0.73)) * W);
    var dPx = rgD.px || ((rgD.home || (def === 'L' ? 0.27 : 0.73)) * W);
    var sH = rgD.sH || rg.sH || H * SPRITE_SCALE;
    var gy = G.groundY;
    var pal, delay, dur;
    if (kind === 'ult_halo') {
      var gcol = GRADE_AURA[rg.meta.general_grade || ''] || ['#94a3b8', '#cbd5e1'];
      pal = { main: gcol[0], hi: gcol[1], lite: '#ffffff', glow: gcol[0], acc: '#fde68a' };
      delay = 60; dur = 900;
      showSkillPill(((gen ? gen + ' · ' : '') + '필살기'), pal.main, '👑');
    } else {
      pal = skillPal(skill);
      delay = kind === 'ult_lubu' ? 400 : (kind === 'ult_zhaoyun' ? 60 : (kind === 'ult_zhouyu' ? 160 : 140));
      dur = kind === 'ult_zhouyu' ? 1150 : (kind === 'ult_lubu' ? 1050 : 1000);
      showSkillPill(skill, pal.main, '👑');
    }
    var rec = { kind: kind, name: skill || '필살기', pal: pal, t0: performance.now() + delay, dur: dur,
      aSide: att, dSide: def, ax: aPx, dx: dPx, ay: gy - sH * 0.52, dy: gy - sH * 0.5,
      gy: gy, sH: sH, W: W, H: H, k: k, dir: aPx <= dPx ? 1 : -1, seed: Math.floor(Math.random() * 999) + 1 };
    VFX.sig.push(rec);
    if (SIG_SPRITE[kind] && SIG_SPRITE[kind].key) { ensureVfx(SIG_SPRITE[kind].key); }
    if (!opt.noMove) { choreoUlt(att, kind, opt); }
    return rec;
  }

  /* ── [v2.2.0] 기본 무공 유화 VFX 오버레이 — 강격·속격·방비·격돌·치명타 ── */
  function playBasicVfx(kind, opt) {
    opt = opt || {};
    var cfg = SIG_SPRITE[kind];
    if (!cfg || !cfg.key) { return null; }
    var W = Wpx(), H = Hpx(), G = geom(W, H), k = G.k;
    var att = opt.att === 'R' ? 'R' : 'L';
    var def = (opt.def === 'L' || opt.def === 'R') ? opt.def : other(att);
    if (def === att) { def = other(att); }
    var rgA = RIG[att] || {}, rgD = RIG[def] || {};
    var aPx = rgA.px || ((rgA.home || (att === 'L' ? 0.27 : 0.73)) * W);
    var dPx = rgD.px || ((rgD.home || (def === 'L' ? 0.27 : 0.73)) * W);
    var sH = rgD.sH || rgA.sH || H * SPRITE_SCALE;
    var gy = G.groundY;
    var dur = opt.dur || 760;
    var rec = { kind: kind, name: '', basic: true, pal: { main: '#f4b242', hi: '#fde68a', lite: '#fffbe6', glow: '#f59e0b', acc: '#ffffff' },
      t0: performance.now() + (opt.delayMs || 0), dur: dur, alphaK: opt.alpha || 1,
      aSide: att, dSide: def, ax: aPx, dx: dPx, ay: gy - sH * 0.52, dy: gy - sH * 0.5,
      gy: gy, sH: sH, W: W, H: H, k: k, dir: aPx <= dPx ? 1 : -1, seed: Math.floor(Math.random() * 999) + 1 };
    VFX.sig.push(rec);
    ensureVfx(cfg.key);
    return rec;
  }

  /* ══════════════════════════════════════════════════════════════════════════
     [v2.1.0] 유화풍 VFX 오버레이 스프라이트 — static/vfx/<key>.webp (순수 #000 배경 → screen 합성)
     · BACK 레이어: 대기 실루엣·혈월·불길 장벽·용기류·회오리 (캐릭터 뒤, rich alpha 0.86~0.90)
     · FRONT 레이어: 뇌전·태양 광선·관통 창기류·유성 폭발 (캐릭터 앞, 0.78~0.86 · 명중 지점 쪽)
     · 스프라이트 미로드 시에만 얇고 절제된 Canvas 폴백 + 미세 입자(꽃잎·불티·서리·금가루)
     ══════════════════════════════════════════════════════════════════════════ */
  var VFX_SPRITE_LIST = ['dragon_wave', 'serpent_thrust', 'meteor_impact', 'thunder_bolt', 'solar_rays', 'lubu_moon_slash', 'fire_wall', 'silver_whirlwind',
    'heavy_cleave', 'quick_flurry', 'guard_parry', 'clash_burst', 'crit_flash', 'guanyu_crescent', 'zhangfei_roar', 'caocao_dominion'];
  var VFX_IMG = {};
  var VFX_LOADING = {};
  var SIG_LAYER = 'front';
  var SIG_SPRITE = {
    dragon: { key: 'dragon_wave', layer: 'back', alpha: 0.90, wf: 1.42, cx: 'mid', cy: -0.02, dx: 0.05, flip: 'dir', sc: 1.0 },
    serpent: { key: 'serpent_thrust', layer: 'front', alpha: 0.84, wf: 1.04, cx: 'def', cxb: -0.12, cy: -0.01, flip: '-dir', sc: 1.0 },
    meteor: { key: 'meteor_impact', layer: 'front', alpha: 0.86, wf: 1.10, cx: 'def', cxb: 0.02, anchor: 'ground', gy: 10, flip: '-dir', sc: 1.0, grow: true },
    thunder: { key: 'thunder_bolt', layer: 'front', alpha: 0.84, hf: 1.02, cx: 'def', anchor: 'ground', gy: 6, sc: 1.0 },
    solar: { key: 'solar_rays', layer: 'front', alpha: 0.78, wf: 1.46, cx: 'def', cy: -0.01, sc: 1.0 },
    ult_lubu: { key: 'lubu_moon_slash', layer: 'back', alpha: 0.90, wf: 1.30, cx: 'att', cxb: 0.18, cy: -0.02, sc: 1.0 },
    ult_zhaoyun: { key: 'silver_whirlwind', layer: 'back', alpha: 0.86, hf: 0.94, cx: 'def', anchor: 'ground', gy: 8, sc: 1.0 },
    ult_zhouyu: { key: 'fire_wall', layer: 'back', alpha: 0.90, wf: 1.28, cx: 'def', cxb: 0.06, anchor: 'ground', gy: 8, sc: 1.0 },
    ult_guanyu: { key: 'guanyu_crescent', layer: 'back', alpha: 0.88, wf: 1.32, cx: 'mid', cy: -0.02, dx: 0.03, flip: 'dir', sc: 1.0 },
    ult_zhangfei: { key: 'zhangfei_roar', layer: 'back', alpha: 0.82, wf: 1.40, cx: 'mid', cy: -0.01, dx: 0.02, flip: 'dir', sc: 1.0 },
    ult_caocao: { key: 'caocao_dominion', layer: 'back', alpha: 0.86, hf: 1.30, cx: 'mid', cy: -0.02, dx: 0.02, sc: 1.0 },
    heavy_cleave: { key: 'heavy_cleave', layer: 'front', alpha: 0.74, hf: 1.02, cx: 'def', cxb: 0.02, anchor: 'ground', gy: 2, flip: '-dir', sc: 1.0, grow: true },
    quick_flurry: { key: 'quick_flurry', layer: 'front', alpha: 0.82, wf: 1.12, cx: 'def', cxb: 0.0, cy: -0.02, flip: '-dir', sc: 1.0 },
    guard_parry: { key: 'guard_parry', layer: 'front', alpha: 0.72, wf: 1.02, cx: 'def', cxb: -0.05, cy: -0.01, flip: 'none', sc: 1.0 },
    clash_burst: { key: 'clash_burst', layer: 'front', alpha: 0.80, wf: 1.04, cx: 'mid', cy: -0.03, flip: 'none', sc: 1.0 },
    crit_flash: { key: 'crit_flash', layer: 'front', alpha: 0.78, wf: 0.96, cx: 'att', cxb: 0.0, cy: -0.02, flip: 'none', sc: 1.0 },
    ult_halo: { key: '', layer: 'back' }
  };
  function ensureVfx(k) {
    if (!k || VFX_IMG[k] || VFX_LOADING[k] || VFX_SPRITE_LIST.indexOf(k) < 0) { return; }
    VFX_LOADING[k] = true;
    var im = new Image();
    im.onload = function () { VFX_IMG[k] = im; };
    im.src = '/img/vfx/' + k + '.webp';
  }
  function preloadVfxKeys(keys) {
    for (var i = 0; i < keys.length; i++) { ensureVfx(keys[i]); }
  }
  function preloadVfxSprites() {
    for (var i = 0; i < VFX_SPRITE_LIST.length; i++) { ensureVfx(VFX_SPRITE_LIST[i]); }
  }
  /* screen 합성 — 순수 블랙은 투명처럼 사라지고 빛만 남는다 (사각 테두리 0) */
  function drawVfxSprite(ctx, s, now, cfg, pass) {
    var img = VFX_IMG[cfg.key];
    if (!img || !img.naturalWidth) { return false; }
    if (pass !== cfg.layer) { return true; }
    var el = now - s.t0, dur = s.dur;
    if (el < 0) { return true; }
    var inP = ease(clamp(el / 180, 0, 1), 'out');
    var outP = ease(clamp((el - dur * 0.58) / (dur * 0.42), 0, 1), 'inc');
    var env = inP * (1 - outP);
    if (env <= 0.004) { return true; }
    var W = s.W, H = s.H, gy = s.gy, sH = s.sH;
    var iw = img.naturalWidth, ih = img.naturalHeight;
    var dw, dh;
    if (cfg.hf) { dh = H * cfg.hf; dw = dh * (iw / ih); }
    else { dw = W * cfg.wf; dh = dw * (ih / iw); }
    var cx = s.dx, cy = s.dy;
    if (cfg.cx === 'mid') { cx = (s.ax + s.dx) * 0.5; }
    else if (cfg.cx === 'att') { cx = s.ax + s.dir * sH * (cfg.cxb || 0); }
    else if (cfg.cx === 'def') { cx = s.dx + s.dir * sH * (cfg.cxb || 0); }
    cx += (cfg.dx || 0) * W * s.dir * ease(clamp(el / 520, 0, 1), 'out');
    if (cfg.anchor === 'ground') { cy = gy + (cfg.gy || 8) - dh * 0.5; }
    else { cy = s.dy + (cfg.cy || 0) * H; }
    if (cfg.grow) { cy += (1 - inP) * 12; }
    var sc = (cfg.sc || 1) * (0.90 + 0.10 * inP) * (1 + 0.010 * Math.sin(el * 0.012)) * (cfg.grow ? (1 + 0.05 * (1 - inP)) : 1);
    var flip = (cfg.flip === 'dir') ? (s.dir > 0 ? -1 : 1) : (cfg.flip === '-dir' ? (s.dir > 0 ? 1 : -1) : 1);
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    ctx.globalAlpha = clamp(cfg.alpha * env * (s.alphaK || 1), 0, 1);
    ctx.translate(cx, cy);
    ctx.scale(flip * sc, sc);
    try { ctx.drawImage(img, -dw * 0.5, -dh * 0.5, dw, dh); } catch (e) {}
    ctx.restore();
    return true;
  }

  /* ── [v2.1.0] 유화 오버레이 위에 얹는 미세한 마무리 입자 (얇은 꽃잎·불티·서리·다이아 스파크) ── */
  function drawVfxAccents(ctx, s, now) {
    var el = now - s.t0, p = clamp(el / s.dur, 0, 1);
    var fade = clamp(1 - Math.pow(p, 2.2), 0, 1) * clamp(el / 120, 0, 1);
    if (fade <= 0.01) { return; }
    var sH = s.sH, gy = s.gy, dir = s.dir;
    var cx = s.dx, cy = s.dy;
    var kd = s.kind, i, q, ang, rad, x, y;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    if (kd === 'dragon' || kd === 'ult_guanyu') {
      for (i = 0; i < 14; i++) {
        q = (p * (0.55 + prand(i + 3) * 0.5) + prand(i + s.seed)) % 1;
        ang = prand(i * 3 + 1) * 6.283 + el * 0.0012 * (i % 2 ? 1 : -1);
        rad = sH * (0.20 + 0.42 * q) * (0.55 + 0.45 * prand(i + 7));
        x = cx + Math.cos(ang) * rad + Math.sin(el * 0.003 + i) * 8;
        y = cy + Math.sin(ang) * rad * 0.62 - q * sH * 0.16;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * (0.55 + 0.35 * prand(i + 5)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#ecfdf5' : (i % 3 === 1 ? '#6ee7b7' : '#10b981');
        ctx.save(); ctx.translate(x, y); ctx.rotate(ang + el * 0.003);
        ctx.beginPath(); ctx.ellipse(0, 0, sH * 0.032, sH * 0.012, 0, 0, 6.283); ctx.fill();
        ctx.restore();
      }
      for (i = 0; i < 10; i++) {
        q = prand(i * 7 + s.seed);
        x = cx + (prand(i * 2 + 3) - 0.5) * sH * 0.8;
        y = cy + (prand(i * 5 + 9) - 0.5) * sH * 0.5 - el * 0.02 * (0.4 + q);
        ctx.globalAlpha = fade * (0.35 + 0.45 * q) * Math.max(0, Math.sin(el * 0.008 + i));
        ctx.fillStyle = '#d1fae5';
        ctx.beginPath(); ctx.arc(x, y, 1.0 + q * 1.5, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'serpent') {
      for (i = 0; i < 3; i++) {
        var tHit = 140 + i * 150;
        var age = el - tHit;
        if (age < 0 || age > 300) { continue; }
        q = age / 300;
        var offsA = [-0.17, 0.12, -0.04];
        var oy = sH * offsA[i] * 0.9;
        var hx = s.dx + dir * sH * 0.06, hy = s.dy + oy;
        var kk = Math.sin(Math.PI * Math.min(1, q * 1.15));
        ctx.globalAlpha = clamp(fade * kk * 0.9, 0, 1);
        ctx.fillStyle = i % 2 ? '#ede9fe' : '#c4b5fd';
        ctx.save(); ctx.translate(hx, hy); ctx.rotate(Math.PI / 4);
        var ds = sH * 0.055 * (0.5 + 0.6 * q);
        ctx.beginPath(); ctx.moveTo(0, -ds); ctx.lineTo(ds * 0.42, 0); ctx.lineTo(0, ds); ctx.lineTo(-ds * 0.42, 0); ctx.closePath(); ctx.fill();
        ctx.restore();
        for (var f = 0; f < 5; f++) {
          var fa = prand(i * 5 + f + s.seed) * 6.283;
          var fr = sH * (0.03 + 0.12 * q);
          ctx.globalAlpha = clamp(fade * (1 - q) * 0.8, 0, 1);
          ctx.fillStyle = '#ddd6fe';
          ctx.beginPath(); ctx.arc(hx + Math.cos(fa) * fr, hy + Math.sin(fa) * fr, 1.0 + prand(f + i) * 1.2, 0, 6.283); ctx.fill();
        }
      }
    } else if (kd === 'meteor') {
      var im = s.impactMs || 300;
      if (el >= im) {
        var ie = el - im;
        var ig = clamp(1 - ie / 520, 0, 1);
        if (ig > 0.01) {
          var ix = s.dx, iy = gy + 2;
          for (i = 0; i < 16; i++) {
            q = clamp((ie - prand(i + s.seed) * 90) / 620, 0, 1);
            if (q <= 0 || q >= 1) { continue; }
            var vx = (prand(i * 3 + s.seed) - 0.5) * sH * 0.9;
            var vy = -(0.25 + prand(i * 5 + s.seed) * 0.55) * sH;
            x = ix + vx * q * 0.8 + Math.sin(q * 9 + i) * 5;
            y = iy + vy * q + 0.38 * sH * q * q;
            ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * 0.85, 0, 1);
            ctx.fillStyle = i % 3 === 0 ? '#fff7d6' : (i % 3 === 1 ? '#fbbf24' : '#fb923c');
            ctx.beginPath(); ctx.arc(x, y, 1.1 + prand(i + 2) * 1.5, 0, 6.283); ctx.fill();
          }
          ctx.globalAlpha = clamp(ig * 0.85, 0, 1);
          ctx.fillStyle = '#fff7d6';
          ctx.save(); ctx.translate(ix, iy - sH * 0.06); ctx.rotate(Math.PI / 4);
          var dsz = sH * 0.075 * (0.55 + 0.45 * Math.sin(Math.PI * clamp(ie / 360, 0, 1)));
          ctx.beginPath(); ctx.moveTo(0, -dsz); ctx.lineTo(dsz * 0.36, 0); ctx.lineTo(0, dsz); ctx.lineTo(-dsz * 0.36, 0); ctx.closePath(); ctx.fill();
          ctx.restore();
        }
      }
    } else if (kd === 'thunder') {
      var tx = s.dx, ty = gy;
      for (i = 0; i < 2; i++) {
        q = clamp((el - 30 - i * 110) / 460, 0, 1);
        if (q <= 0 || q >= 1) { continue; }
        var trr = sH * (0.16 + 0.72 * easeOutExpo(q));
        ctx.globalAlpha = clamp((1 - q) * 0.20, 0, 1);
        ctx.strokeStyle = i % 2 ? '#ffe9c4' : '#f4b242'; ctx.lineWidth = 1.0 + (i === 0 ? 0.4 : 0);
        ctx.beginPath(); ctx.ellipse(tx, ty + 1, trr, trr * 0.30, 0, 0, 6.283); ctx.stroke();
      }
      for (i = 0; i < 4; i++) {
        q = clamp((el - 20 - i * 60) / 220, 0, 1);
        if (q <= 0 || q >= 1) { continue; }
        var a0 = prand(i * 3 + s.seed) * 6.283;
        var ax = s.dx + Math.cos(a0) * sH * 0.16, ay = s.dy + Math.sin(a0) * sH * 0.2;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * 0.8, 0, 1);
        ctx.strokeStyle = '#a5f3fc'; ctx.lineWidth = 1.0; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(ax, ay);
        var xx = ax, yy = ay;
        for (var qq = 0; qq < 3; qq++) { xx += (prand(i * 11 + qq + s.seed) - 0.5) * sH * 0.11; yy += (prand(i * 13 + qq + 3 + s.seed) - 0.5) * sH * 0.11; ctx.lineTo(xx, yy); }
        ctx.stroke();
      }
    } else if (kd === 'solar') {
      for (i = 0; i < 22; i++) {
        q = (p * (0.4 + prand(i + 4) * 0.45) + prand(i + s.seed)) % 1;
        x = cx + (prand(i * 3 + 1) - 0.5) * sH * 0.95 + Math.sin(el * 0.003 + i) * 8;
        y = cy + (prand(i * 5 + 7) - 0.5) * sH * 0.8 - q * sH * 0.22;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * (0.35 + 0.5 * prand(i + 6)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fffbeb' : (i % 3 === 1 ? '#fde68a' : '#fbbf24');
        ctx.beginPath(); ctx.arc(x, y, 0.9 + prand(i + 8) * 1.5, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'ult_lubu') {
      for (i = 0; i < 20; i++) {
        q = (p * (0.5 + prand(i + 5) * 0.45) + prand(i + s.seed)) % 1;
        ang = (i / 20) * 6.283 + prand(i + s.seed) * 0.5;
        rad = sH * (0.10 + 0.62 * q) * (0.55 + 0.45 * prand(i + 2));
        x = cx + Math.cos(ang) * rad; y = cy + Math.sin(ang) * rad * 0.72 - q * sH * 0.08;
        ctx.globalAlpha = clamp((1 - q) * fade * (0.45 + 0.4 * prand(i + 7)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fde68a' : (i % 3 === 1 ? '#fb923c' : '#dc2626');
        ctx.beginPath(); ctx.arc(x, y, 1.2 + prand(i + 3) * 1.7, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'ult_zhaoyun') {
      for (i = 0; i < 18; i++) {
        q = (p * (0.5 + prand(i + 2) * 0.5) + prand(i + s.seed)) % 1;
        ang = el * 0.0022 * (i % 2 ? 1 : -1) + i * 1.3;
        rad = sH * (0.14 + 0.36 * q) * (0.5 + 0.5 * prand(i + 6));
        x = cx + Math.cos(ang) * rad; y = cy + (prand(i + 9) - 0.5) * sH * 0.75 - q * sH * 0.12;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * 0.85, 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#ffffff' : (i % 3 === 1 ? '#e2e8f0' : '#93c5fd');
        ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
        ctx.beginPath(); ctx.ellipse(0, 0, 2.4 + prand(i) * 1.6, 0.8, 0, 0, 6.283); ctx.fill();
        ctx.restore();
      }
    } else if (kd === 'ult_zhouyu') {
      for (i = 0; i < 20; i++) {
        q = (p * (0.45 + prand(i + 4) * 0.5) + prand(i + s.seed)) % 1;
        x = cx + (prand(i * 3 + s.seed) - 0.5) * sH * 1.25 + Math.sin(el * 0.005 + i) * 8;
        y = gy - q * sH * 0.95;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * (0.35 + 0.45 * prand(i + 6)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fde68a' : (i % 3 === 1 ? '#fb923c' : '#f87171');
        ctx.beginPath(); ctx.arc(x, y, 0.9 + prand(i + 9) * 1.6, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'heavy_cleave') {
      for (i = 0; i < 16; i++) {
        q = (p * (0.45 + prand(i + 3) * 0.5) + prand(i + s.seed)) % 1;
        x = s.dx + (prand(i * 3 + 2) - 0.5) * sH * 0.9;
        y = gy - q * sH * 0.62 - prand(i + 4) * sH * 0.06;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * (0.4 + 0.45 * prand(i + 6)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fff1c2' : (i % 3 === 1 ? '#fb923c' : '#dc2626');
        ctx.beginPath(); ctx.arc(x, y, 1.0 + prand(i + 9) * 1.7, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'quick_flurry') {
      for (i = 0; i < 12; i++) {
        q = (p * (0.55 + prand(i + 4) * 0.45) + prand(i + s.seed)) % 1;
        x = s.dx + (prand(i * 3 + 1) - 0.5) * sH * 0.72 - dir * q * sH * 0.2;
        y = s.dy + (prand(i * 5 + 7) - 0.5) * sH * 0.6;
        ctx.globalAlpha = clamp((1 - q) * fade * 0.8, 0, 1);
        ctx.fillStyle = i % 2 ? '#ecfeff' : '#67e8f9';
        ctx.save(); ctx.translate(x, y); ctx.rotate(-0.62);
        ctx.fillRect(-5, -0.7, 10 * (0.5 + prand(i + 2)), 1.4);
        ctx.restore();
      }
    } else if (kd === 'guard_parry' || kd === 'clash_burst') {
      for (i = 0; i < 14; i++) {
        q = (p * (0.5 + prand(i + 5) * 0.5) + prand(i + s.seed)) % 1;
        ang = prand(i * 3 + s.seed) * 6.283;
        rad = sH * (0.06 + 0.42 * q);
        x = cx + Math.cos(ang) * rad; y = cy + Math.sin(ang) * rad * 0.8;
        ctx.globalAlpha = clamp((1 - q) * fade * (0.45 + 0.4 * prand(i + 7)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#ffffff' : (i % 3 === 1 ? '#fde68a' : '#fbbf24');
        ctx.beginPath(); ctx.arc(x, y, 1.0 + prand(i + 3) * 1.4, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'crit_flash') {
      for (i = 0; i < 18; i++) {
        ang = prand(i * 5 + s.seed) * 6.283 + el * 0.0006;
        rad = sH * (0.08 + 0.5 * q0(p, i, s));
        x = cx + Math.cos(ang) * rad; y = cy + Math.sin(ang) * rad * 0.85;
        ctx.globalAlpha = clamp((1 - q0(p, i, s)) * fade * (0.5 + 0.4 * prand(i + 4)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fff7ed' : (i % 3 === 1 ? '#fbbf24' : '#ef4444');
        ctx.beginPath(); ctx.arc(x, y, 1.1 + prand(i + 8) * 1.8, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'ult_zhangfei') {
      for (i = 0; i < 20; i++) {
        q = (p * (0.4 + prand(i + 4) * 0.5) + prand(i + s.seed)) % 1;
        ang = (i / 20) * 6.283 + prand(i + s.seed) * 0.4;
        rad = sH * (0.16 + 0.72 * q) * (0.7 + 0.3 * prand(i + 2));
        x = cx + Math.cos(ang) * rad; y = cy + Math.sin(ang) * rad * 0.78;
        ctx.globalAlpha = clamp((1 - q) * fade * (0.45 + 0.4 * prand(i + 7)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fca5a5' : (i % 3 === 1 ? '#ef4444' : '#7f1d1d');
        ctx.beginPath(); ctx.arc(x, y, 1.1 + prand(i + 3) * 1.6, 0, 6.283); ctx.fill();
      }
    } else if (kd === 'ult_caocao') {
      for (i = 0; i < 20; i++) {
        q = (p * (0.4 + prand(i + 5) * 0.5) + prand(i + s.seed)) % 1;
        x = cx + (prand(i * 3 + s.seed) - 0.5) * sH * 0.9 + Math.sin(el * 0.004 + i) * 6;
        y = gy - q * sH * 0.9;
        ctx.globalAlpha = clamp(Math.sin(q * Math.PI) * fade * (0.4 + 0.4 * prand(i + 6)), 0, 1);
        ctx.fillStyle = i % 3 === 0 ? '#fde68a' : (i % 3 === 1 ? '#a78bfa' : '#4c1d95');
        ctx.beginPath(); ctx.arc(x, y, 0.9 + prand(i + 9) * 1.6, 0, 6.283); ctx.fill();
      }
    }
    ctx.restore();
  }
  function q0(p, i, s) { return (p * (0.5 + prand(i + 6) * 0.5) + prand(i + s.seed)) % 1; }

  /* ── [v2.1.0] BACK 레이어 패스 (캐릭터 뒤): 지면 균열 + 대기형 스킬 스프라이트 ── */
  function drawV200Back(ctx, w, h, now) {
    var i;
    SIG_LAYER = 'back';
    for (i = 0; i < VFX.sig.length; i++) {
      var sb = VFX.sig[i];
      if (now - sb.t0 >= sb.dur || now < sb.t0) { continue; }
      drawSigVfx(ctx, w, h, sb, now);
    }
    SIG_LAYER = 'front';
  }

  function drawV200Effects(ctx, w, h, now) {
    var i;
    SIG_LAYER = 'front';
    VFX.sweeps = VFX.sweeps.filter(function (s) { return now - s.t0 < s.dur; });
    for (i = 0; i < VFX.sweeps.length; i++) { drawSweep(ctx, w, h, VFX.sweeps[i], now); }
    VFX.sig = VFX.sig.filter(function (s) { return now - s.t0 < s.dur; });
    for (i = 0; i < VFX.sig.length; i++) { drawSigVfx(ctx, w, h, VFX.sig[i], now); }
    VFX.stars = VFX.stars.filter(function (s) { return now - s.t0 < s.dur; });
    for (i = 0; i < VFX.stars.length; i++) { drawStar(ctx, VFX.stars[i], now); }
  }

  function drawSigVfx(ctx, w, h, s, now) {
    var p = clamp((now - s.t0) / s.dur, 0, 1);
    if (p <= 0 || p >= 1) { return; }
    var cfg = SIG_SPRITE[s.kind];
    var painted = (cfg && cfg.key) ? drawVfxSprite(ctx, s, now, cfg, SIG_LAYER) : false;
    if (!painted) {
      if (s.kind === 'dragon') { drawSigDragon(ctx, s, now); }
      else if (s.kind === 'serpent') { drawSigSerpent(ctx, s, now); }
      else if (s.kind === 'meteor') { drawSigMeteor(ctx, s, now); }
      else if (s.kind === 'thunder') { drawSigThunder(ctx, s, now); }
      else if (s.kind === 'solar') { drawSigSolar(ctx, s, now); }
      else if (s.kind === 'ult_lubu') { drawUltLubu(ctx, s, now); }
      else if (s.kind === 'ult_zhaoyun') { drawUltZhaoyun(ctx, s, now); }
      else if (s.kind === 'ult_zhouyu') { drawUltZhouyu(ctx, s, now); }
      else if (s.kind === 'ult_guanyu') { drawUltGuanyu(ctx, s, now); }
      else if (s.kind === 'ult_halo') { drawUltHalo(ctx, s, now); }
      else if (s.kind === 'ult_zhangfei' || s.kind === 'ult_caocao') { drawUltHalo(ctx, s, now); }
      else if (s.kind === 'heavy_cleave' || s.kind === 'quick_flurry' || s.kind === 'guard_parry' || s.kind === 'clash_burst' || s.kind === 'crit_flash') { /* 유화 오버레이 전용 — 미로드 시 생략 */ }
      else { drawSigSlash(ctx, s, now); }
    }
    if (SIG_LAYER === 'front') { drawVfxAccents(ctx, s, now); }
  }

  /* ── [v2.1.0] 폴백 — 스프라이트 미로드 시에도 얇고 절제된 광채만 (굵은 네온 덩어리 금지) ── */
  function drawSigDragon(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, dir = s.dir;
    var qH = easeOutExpo(clamp(el / 560, 0, 1));
    var fade = clamp(1.1 - el / (s.dur * 0.92), 0, 1);
    var x0 = s.ax + dir * sH * 0.05, x1 = s.dx + dir * sH * 0.22, cy = s.dy;
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (var f = 0; f < 2; f++) {
      var sgn = f === 0 ? -1 : 1;
      ctx.strokeStyle = f === 0 ? pal.main : pal.hi;
      ctx.shadowColor = pal.glow; ctx.shadowBlur = 8;
      ctx.lineWidth = f === 0 ? 2.2 : 1.2;
      ctx.globalAlpha = fade * (f === 0 ? 0.6 : 0.85);
      ctx.beginPath();
      for (var i = 0; i <= 20; i++) {
        var q = qH * (i / 20);
        var x = x0 + (x1 - x0) * q;
        var y = cy + sgn * sH * (0.20 * Math.sin(Math.PI * q) + 0.04 * Math.sin(q * 9 - el * 0.006));
        if (i === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
      }
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawSigSerpent(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, dir = s.dir;
    var x0 = s.ax + dir * sH * 0.12, x1 = s.dx + dir * sH * 0.10;
    var offs = [-0.15, 0.10, -0.03];
    for (var i = 0; i < 3; i++) {
      var pi = (el - i * 150) / 330;
      if (pi <= 0 || pi >= 1) { continue; }
      var qH = easeOutExpo(clamp(pi / 0.5, 0, 1));
      var fade = clamp(1.05 - pi, 0, 1);
      var y0 = s.ay + offs[i] * sH, y1 = s.dy + offs[i] * sH;
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round';
      ctx.strokeStyle = pal.main; ctx.shadowColor = pal.glow; ctx.shadowBlur = 8;
      ctx.globalAlpha = fade * 0.35; ctx.lineWidth = 4.2;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 + (x1 - x0) * qH, y0 + (y1 - y0) * qH); ctx.stroke();
      ctx.strokeStyle = pal.hi; ctx.shadowBlur = 0; ctx.globalAlpha = fade * 0.85; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 + (x1 - x0) * qH, y0 + (y1 - y0) * qH); ctx.stroke();
      ctx.strokeStyle = '#ffffff'; ctx.globalAlpha = fade * 0.9; ctx.lineWidth = 0.8;
      var qt = Math.max(0, qH - 0.4);
      ctx.beginPath(); ctx.moveTo(x0 + (x1 - x0) * qt, y0 + (y1 - y0) * qt); ctx.lineTo(x0 + (x1 - x0) * qH, y0 + (y1 - y0) * qH); ctx.stroke();
      ctx.restore();
    }
  }

  function drawSigMeteor(ctx, s, now) {
    var el = now - s.t0, sH = s.sH, dir = s.dir;
    var gy = s.gy, impact = s.impactMs || 300;
    var ix = s.dx, iy = s.dy;
    if (el < impact + 40) {
      var u = clamp(el / impact, 0, 1);
      var p0x = s.ax - dir * sH * 0.30, p0y = -sH * 0.30;
      var hpx = p0x + (ix - p0x) * u, hpy = p0y + (iy + sH * 0.05 - p0y) * (u * u * 0.6 + u * 0.4);
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round';
      var gx0 = p0x + (ix - p0x) * Math.max(0, u - 0.34), gy0 = p0y + (iy - p0y) * Math.max(0, u - 0.34);
      var lg = ctx.createLinearGradient(gx0, gy0, hpx, hpy);
      lg.addColorStop(0, 'rgba(249,115,22,0)'); lg.addColorStop(0.7, 'rgba(251,146,60,0.55)'); lg.addColorStop(1, '#fff7d6');
      ctx.strokeStyle = lg; ctx.lineWidth = 3.2; ctx.globalAlpha = 0.85;
      ctx.beginPath(); ctx.moveTo(gx0, gy0); ctx.lineTo(hpx, hpy); ctx.stroke();
      var hr = sH * 0.07;
      var rg = ctx.createRadialGradient(hpx, hpy, 0, hpx, hpy, hr);
      rg.addColorStop(0, 'rgba(255,247,214,0.9)'); rg.addColorStop(0.45, 'rgba(251,146,60,0.5)'); rg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = rg; ctx.globalAlpha = 0.8; ctx.beginPath(); ctx.arc(hpx, hpy, hr, 0, 6.283); ctx.fill();
      ctx.restore();
    }
    if (el < impact) { return; }
    var e2 = el - impact;
    var fa = clamp(1 - (e2 - 320) / 520, 0, 1);
    if (fa <= 0.01) { return; }
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round';
    var bp = clamp(e2 / 460, 0, 1);
    ctx.globalAlpha = (1 - bp) * 0.5; ctx.strokeStyle = '#fdba74'; ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.ellipse(ix, gy + 1, sH * (0.14 + 0.6 * easeOutExpo(bp)), sH * (0.05 + 0.2 * easeOutExpo(bp)), 0, 0, 6.283); ctx.stroke();
    for (var c = 0; c < 7; c++) {
      var ang = (c / 7) * 6.283 + prand(c + s.seed) * 0.4;
      var len = sH * (0.26 + 0.34 * prand(c * 3 + s.seed + 1));
      ctx.strokeStyle = '#fb923c'; ctx.globalAlpha = fa * (0.55 - c * 0.03); ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(ix, gy);
      ctx.lineTo(ix + Math.cos(ang) * len + (prand(c * 7 + s.seed) - 0.5) * 10, gy + Math.sin(ang) * len * 0.26 + (prand(c * 11 + s.seed) - 0.5) * 3);
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawSigThunder(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, W = s.W, H = s.H;
    var gy = s.gy, dx = s.dx, dy = s.dy;
    if (el < 220) {
      var sf = clamp(1 - el / 220, 0, 1);
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      var sg = ctx.createLinearGradient(0, 0, 0, H * 0.5);
      sg.addColorStop(0, 'rgba(214,244,255,' + (0.16 * sf).toFixed(3) + ')');
      sg.addColorStop(1, 'rgba(120,200,255,0)');
      ctx.fillStyle = sg; ctx.fillRect(0, 0, W, H * 0.5);
      ctx.restore();
    }
    var env = el < 110 ? 1 : (el < 160 ? 0.25 : (el < 250 ? 0.9 : clamp(1 - (el - 250) / 240, 0, 1) * 0.4));
    if (env > 0.03) {
      var seed = s.seed + Math.floor(el / 52) * 17;
      var xTop = dx + (prand(seed) - 0.5) * sH * 0.30;
      var N = 11, pts = [[xTop, -8]];
      for (var i = 1; i < N; i++) {
        var t = i / N;
        pts.push([xTop + (dx - xTop) * t + (prand(seed + i * 3) - 0.5) * sH * 0.26 * (1 - t * 0.3), -8 + (dy + 8) * t]);
      }
      pts.push([dx, dy]);
      var strokeThin = function (arr, lw, col, alpha, blur) {
        ctx.save(); ctx.globalCompositeOperation = 'lighter';
        ctx.strokeStyle = col; ctx.shadowColor = pal.main; ctx.shadowBlur = blur; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
        ctx.globalAlpha = alpha; ctx.lineWidth = lw;
        ctx.beginPath(); ctx.moveTo(arr[0][0], arr[0][1]);
        for (var j = 1; j < arr.length; j++) { ctx.lineTo(arr[j][0], arr[j][1]); }
        ctx.stroke(); ctx.restore();
      };
      strokeThin(pts, 3.2, pal.main, 0.28 * env, 10);
      strokeThin(pts, 1.5, pal.hi, 0.85 * env, 6);
      strokeThin(pts, 0.8, '#ffffff', 0.95 * env, 2);
      for (var f2 = 0; f2 < 3; f2++) {
        var bp0 = pts[3 + f2 * 3];
        var fork = [[bp0[0], bp0[1]]];
        var fdir = f2 % 2 === 0 ? -1 : 1;
        var fx0 = bp0[0], fy0 = bp0[1];
        for (var q = 1; q <= 4; q++) {
          fx0 += fdir * sH * 0.055 + (prand(seed + f2 * 9 + q) - 0.5) * 8;
          fy0 += (dy - bp0[1]) * 0.15 + (prand(seed + f2 * 5 + q) - 0.5) * 6;
          fork.push([fx0, fy0]);
        }
        strokeThin(fork, 1.2, pal.main, 0.4 * env, 5);
        strokeThin(fork, 0.6, '#ffffff', 0.8 * env, 2);
      }
    }
    for (var r2 = 0; r2 < 3; r2++) {
      var rp = clamp((el - 20 - r2 * 95) / 520, 0, 1);
      if (rp <= 0 || rp >= 1) { continue; }
      var rr = sH * (0.14 + 1.0 * easeOutExpo(rp));
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = (1 - rp) * 0.55;
      ctx.strokeStyle = r2 % 2 ? pal.hi : pal.main; ctx.lineWidth = 1.8 * (1 - rp * 0.5);
      ctx.beginPath(); ctx.ellipse(dx, gy + 1, rr, rr * 0.3, 0, 0, 6.283); ctx.stroke();
      ctx.restore();
    }
  }

  function drawSigSolar(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, dir = s.dir, W = s.W;
    var cx = s.dx - dir * sH * 0.04, cy = s.dy;
    var angles = [-0.62, 0.56, -0.06];
    for (var i = 0; i < 3; i++) {
      var pi = (el - i * 120) / 330;
      if (pi <= 0 || pi >= 1) { continue; }
      var qH = easeOutExpo(clamp(pi / 0.46, 0, 1));
      var qT = ease(clamp((pi - 0.28) / 0.72, 0, 1), 'in') * qH;
      if (qH - qT < 0.02) { continue; }
      var fade = clamp(1.05 - pi, 0, 1);
      var ang = angles[i] + dir * (i === 1 ? -0.2 : 0);
      var L = W * 1.1;
      var dx0 = Math.cos(ang), dy0 = Math.sin(ang) * dir;
      var px0 = cx - dx0 * L, py0 = cy - dy0 * L;
      var nx2 = cx + dx0 * L, ny2 = cy + dy0 * L;
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = fade * 0.18; ctx.fillStyle = '#f59e0b'; ctx.shadowColor = '#fbbf24'; ctx.shadowBlur = 12;
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.030, qT, qH, 0.75); ctx.fill();
      ctx.shadowBlur = 0; ctx.globalAlpha = fade * 0.55; ctx.fillStyle = pal.main;
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.012, qT, qH, 0.75); ctx.fill();
      ctx.globalAlpha = fade * 0.9; ctx.fillStyle = '#fffbeb';
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.005, Math.max(qT, qH - 0.5), qH, 0.75); ctx.fill();
      ctx.restore();
    }
    var hp = clamp((el - 90) / 200, 0, 1), hfade = clamp(1.1 - el / s.dur, 0, 1) * hp;
    if (hfade > 0.01) {
      var hrad = sH * 0.20;
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      var hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, hrad * 1.4);
      hg.addColorStop(0, 'rgba(255,251,235,' + (0.4 * hfade).toFixed(3) + ')');
      hg.addColorStop(0.4, 'rgba(253,224,71,' + (0.18 * hfade).toFixed(3) + ')');
      hg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = hg; ctx.globalAlpha = 1; ctx.beginPath(); ctx.arc(cx, cy, hrad * 1.4, 0, 6.283); ctx.fill();
      ctx.restore();
    }
  }

  function drawSigSlash(ctx, s, now) {
    var el = now - s.t0, p = clamp(el / s.dur, 0, 1);
    var pal = s.pal, sH = s.sH, dir = s.dir;
    var cx = s.ax + dir * sH * 0.2, cy = s.ay;
    var uH = easeOutExpo(clamp(p / 0.45, 0, 1));
    var uT = ease(clamp((p - 0.3) / 0.7, 0, 1), 'in');
    var fade = clamp(1.05 - p, 0, 1);
    ctx.save(); ctx.translate(cx, cy); ctx.scale(dir, 1); ctx.globalCompositeOperation = 'lighter';
    var R = sH * 0.52;
    for (var lyr = 0; lyr < 3; lyr++) {
      ctx.beginPath();
      ctx.arc(0, 0, R + lyr * 2, -2.1 + uT * 2.9, -2.1 + uH * 2.9);
      ctx.strokeStyle = lyr === 0 ? pal.main : (lyr === 1 ? pal.hi : '#ffffff');
      ctx.globalAlpha = fade * (lyr === 0 ? 0.3 : (lyr === 1 ? 0.55 : 0.9));
      ctx.lineWidth = (lyr === 0 ? 13 : (lyr === 1 ? 5.5 : 1.8)) * (0.5 + 0.5 * Math.sin(Math.PI * clamp((uH + uT) * 0.5, 0, 1)));
      ctx.lineCap = 'round';
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawUltLubu(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, W = s.W;
    var cx = s.ax + s.dir * sH * 0.18, cy = s.dy;
    var p = clamp(el / s.dur, 0, 1);
    var fade = clamp(1.08 - p, 0, 1);
    if (el < 820) {
      var ma = Math.sin(Math.PI * clamp(el / 820, 0, 1));
      var mr = sH * 0.56;
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      var mg = ctx.createRadialGradient(cx, cy, mr * 0.1, cx, cy, mr);
      mg.addColorStop(0, 'rgba(127,29,29,' + (0.5 * ma).toFixed(3) + ')');
      mg.addColorStop(0.62, 'rgba(185,28,28,' + (0.34 * ma).toFixed(3) + ')');
      mg.addColorStop(0.86, 'rgba(220,38,38,' + (0.22 * ma).toFixed(3) + ')');
      mg.addColorStop(1, 'rgba(80,10,10,0)');
      ctx.fillStyle = mg; ctx.beginPath(); ctx.arc(cx, cy, mr, 0, 6.283); ctx.fill();
      ctx.restore();
    }
    var qH = easeOutExpo(clamp(el / 360, 0, 1));
    var qT = ease(clamp((el - 220) / 600, 0, 1), 'in') * 0.9;
    if (qH - qT > 0.02) {
      var L = W * 1.05;
      var angs = [0.72, -0.72];
      for (var a = 0; a < 2; a++) {
        var ang = angs[a];
        var dx0 = Math.cos(ang), dy0 = Math.sin(ang);
        var p0x = cx - dx0 * L, p0y = cy - dy0 * L, p1x = cx + dx0 * L, p1y = cy + dy0 * L;
        ctx.save(); ctx.globalCompositeOperation = 'lighter';
        ctx.globalAlpha = fade * 0.22; ctx.fillStyle = '#7f1d1d'; ctx.shadowColor = '#ef4444'; ctx.shadowBlur = 14;
        beamRibbon(ctx, p0x, p0y, p1x, p1y, sH * 0.07, qT, qH, 0.7); ctx.fill();
        ctx.shadowBlur = 0; ctx.globalAlpha = fade * 0.55; ctx.fillStyle = pal.hi;
        beamRibbon(ctx, p0x, p0y, p1x, p1y, sH * 0.020, qT, qH, 0.7); ctx.fill();
        ctx.globalAlpha = fade * 0.95; ctx.fillStyle = '#fffbeb';
        beamRibbon(ctx, p0x, p0y, p1x, p1y, sH * 0.006, Math.max(qT, qH - 0.45), qH, 0.7); ctx.fill();
        ctx.restore();
      }
    }
  }

  function drawUltZhaoyun(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH, W = s.W;
    var dx = s.dx, gy = s.gy;
    if (el < 920) {
      var tp = clamp(el / 920, 0, 1);
      var env = Math.sin(Math.PI * Math.min(1, tp * 1.02)) * 0.6 + 0.25 * (1 - tp);
      var top = gy - sH * 1.1, ht = sH * 1.05;
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round';
      for (var j = 0; j < 4; j++) {
        ctx.beginPath();
        for (var i = 0; i <= 30; i++) {
          var q = i / 30;
          var y = top + q * ht;
          var rad = sH * (0.09 + 0.26 * Math.pow(q, 1.25));
          var ang = q * 9.5 + el * 0.018 + j * (Math.PI * 2 / 4);
          var x = dx + Math.cos(ang) * rad * (0.82 + 0.2 * q);
          var yy = y + Math.sin(ang) * rad * 0.22;
          if (i === 0) { ctx.moveTo(x, yy); } else { ctx.lineTo(x, yy); }
        }
        ctx.strokeStyle = j % 2 ? pal.hi : pal.main;
        ctx.globalAlpha = env * (0.4 - j * 0.05);
        ctx.lineWidth = 1.8 - j * 0.25;
        ctx.stroke();
      }
      ctx.restore();
    }
    for (var d2 = 0; d2 < 3; d2++) {
      var pi = (el - 70 - d2 * 150) / 290;
      if (pi <= 0 || pi >= 1) { continue; }
      var qH = easeOutExpo(clamp(pi / 0.45, 0, 1));
      var qT = ease(clamp((pi - 0.25) / 0.75, 0, 1), 'in') * qH;
      if (qH - qT < 0.02) { continue; }
      var fade2 = clamp(1.05 - pi, 0, 1);
      var ang2 = (d2 % 2 === 0 ? -0.30 : 0.26) * s.dir + (d2 === 2 ? 0.05 : 0);
      var dx0 = Math.cos(ang2), dy0 = Math.sin(ang2) * s.dir;
      var L = W * 1.05;
      var cx2 = dx, cy2 = s.dy;
      var px0 = cx2 - dx0 * L, py0 = cy2 - dy0 * L;
      var nx2 = cx2 + dx0 * L, ny2 = cy2 + dy0 * L;
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = fade2 * 0.18; ctx.fillStyle = '#60a5fa'; ctx.shadowColor = '#93c5fd'; ctx.shadowBlur = 12;
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.030, qT, qH, 0.7); ctx.fill();
      ctx.shadowBlur = 0; ctx.globalAlpha = fade2 * 0.55; ctx.fillStyle = '#e2e8f0';
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.011, qT, qH, 0.7); ctx.fill();
      ctx.globalAlpha = fade2 * 0.95; ctx.fillStyle = '#ffffff';
      beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.005, Math.max(qT, qH - 0.5), qH, 0.7); ctx.fill();
      ctx.restore();
    }
  }

  function drawUltZhouyu(ctx, s, now) {
    var el = now - s.t0, sH = s.sH;
    var cx = s.dx - s.dir * sH * 0.20;
    var gy = s.gy;
    var rise = easeOutExpo(clamp(el / 240, 0, 1));
    var fall = clamp(1 - (el - (s.dur - 380)) / 380, 0, 1);
    var env = rise * Math.max(0, fall);
    if (env <= 0.01) { return; }
    var baseY = gy + 2, hmax = sH * 1.25 * (0.55 + 0.45 * env);
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var gg = ctx.createRadialGradient(cx, gy, 0, cx, gy, sH * 0.85);
    gg.addColorStop(0, 'rgba(255,196,90,' + (0.26 * env).toFixed(3) + ')');
    gg.addColorStop(0.45, 'rgba(239,68,68,' + (0.14 * env).toFixed(3) + ')');
    gg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = gg; ctx.beginPath(); ctx.ellipse(cx, gy + 2, sH * 0.85, sH * 0.26, 0, 0, 6.283); ctx.fill();
    var nT = 9, wallW = sH * 1.0;
    for (var i = 0; i < nT; i++) {
      var fx = cx + (i / (nT - 1) - 0.5) * wallW + Math.sin(el * 0.012 + i * 1.7) * 6;
      var hh = hmax * (0.5 + 0.5 * prand(i * 3 + s.seed)) * (0.82 + 0.18 * Math.sin(el * 0.02 + i * 2.1));
      var wd = wallW / nT * (0.95 + 0.3 * prand(i + s.seed));
      var sway = Math.sin(el * 0.016 + i * 1.3) * wd * 0.5;
      var g2 = ctx.createLinearGradient(0, baseY - hh, 0, baseY);
      g2.addColorStop(0, 'rgba(240,60,30,0)');
      g2.addColorStop(0.4, 'rgba(239,68,68,' + (0.34 * env).toFixed(3) + ')');
      g2.addColorStop(0.8, 'rgba(249,115,22,' + (0.44 * env).toFixed(3) + ')');
      g2.addColorStop(1, 'rgba(255,170,60,' + (0.46 * env).toFixed(3) + ')');
      ctx.fillStyle = g2; ctx.globalAlpha = 1;
      ctx.beginPath();
      ctx.moveTo(fx - wd, baseY);
      ctx.quadraticCurveTo(fx - wd * 0.9 + sway * 0.4, baseY - hh * 0.5, fx + sway, baseY - hh);
      ctx.quadraticCurveTo(fx + wd * 0.9 + sway * 0.4, baseY - hh * 0.5, fx + wd, baseY);
      ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }

  function drawUltGuanyu(ctx, s, now) {
    var el = now - s.t0, pal = s.pal, sH = s.sH;
    var p = clamp(el / s.dur, 0, 1);
    var fade = clamp(1.08 - p, 0, 1);
    var cx = s.dx - s.dir * sH * 0.78, cy = s.dy;
    var uH = easeOutExpo(clamp(el / 420, 0, 1));
    var uT = ease(clamp((el - 300) / 620, 0, 1), 'in') * uH * 0.92;
    var R = sH * 0.80;
    if (uH - uT > 0.02) {
      ctx.save();
      ctx.translate(cx, cy); ctx.scale(s.dir, 1);
      var a0 = -2.3, a1 = 0.82, thick = 0.16;
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      if (crescentPath(ctx, R, a0, a1, uT, uH, thick * 1.4)) { ctx.globalAlpha = fade * 0.16; ctx.fillStyle = pal.main; ctx.shadowColor = pal.glow; ctx.shadowBlur = 16; ctx.fill(); }
      ctx.restore();
      if (crescentPath(ctx, R, a0, a1, uT, uH, thick)) { ctx.globalAlpha = fade * 0.66; ctx.fillStyle = pal.main; ctx.fill(); }
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      if (crescentPath(ctx, R * 1.006, a0, a1, uT, uH, thick * 0.4)) { ctx.globalAlpha = fade * 0.5; ctx.fillStyle = pal.hi; ctx.fill(); }
      if (crescentPath(ctx, R * 1.03, a0, a1, uT * 0.97 + 0.02, uH, thick * 0.12)) { ctx.globalAlpha = fade * 0.95; ctx.fillStyle = '#ffffff'; ctx.fill(); }
      ctx.restore();
      ctx.restore();
    }
  }

  function drawUltHalo(ctx, s, now) {
    if (SIG_LAYER === 'front') { return; }
    var el = now - s.t0, p = clamp(el / s.dur, 0, 1);
    var fade = 1 - p, pal = s.pal;
    var cx = s.dx, cy = s.dy, sH = s.sH;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var rr = sH * (0.2 + 0.8 * easeOutExpo(clamp(el / 520, 0, 1)));
    ctx.globalAlpha = fade * 0.5; ctx.strokeStyle = pal.main; ctx.lineWidth = 2.4 * (1 - p * 0.5);
    ctx.beginPath(); ctx.ellipse(cx, s.gy + 1, rr, rr * 0.3, 0, 0, 6.283); ctx.stroke();
    var hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, sH * 0.55);
    hg.addColorStop(0, hexA(pal.hi, 0.26 * fade)); hg.addColorStop(0.5, hexA(pal.main, 0.12 * fade)); hg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = hg; ctx.globalAlpha = 1;
    ctx.beginPath(); ctx.arc(cx, cy, sH * 0.55, 0, 6.283); ctx.fill();
    ctx.restore();
  }

  /* ══════════ [v1.8.2] 원화 스프라이트 전장 엔진 (실사 duel.jpg 배경 + 투명 컷아웃 무장) ══════════ */
  /* [v1.8.3] idle + *_atk 공격 포즈 스프라이트 전부 프리로드 */
  var SPRITE_KEYS = ['lubu', 'guanyu', 'zhangfei', 'zhaoyun', 'caocao', 'sunquan', 'zhouyu', 'wei_elite', 'shu_elite', 'wu_elite', 'wanderer',
    'machao', 'huangzhong', 'weiyan', 'zhangliao', 'xiahoudun', 'xuchu', 'dianwei', 'xunyu', 'caoren', 'xuhuang', 'zhanghe',
    'ganning', 'taishi', 'huanggai', 'zhoutai', 'zhangbao', 'huaxiong', 'sunce'];
  var SPRITE_ATK_KEYS = [];
  for (var sk0 = 0; sk0 < SPRITE_KEYS.length; sk0++) { SPRITE_ATK_KEYS.push(SPRITE_KEYS[sk0] + '_atk'); }
  var SPRITE_PORTRAIT_POS = __SPRITE_PORTRAIT_POS_JSON__;
  var SPRITE_IMG = {}, SPRITE_SIL = {}, SPRITE_TINT = {}, ARENA_SCENE_IMG = null;
  var HAS_FILTER = (typeof CanvasRenderingContext2D !== 'undefined') && ('filter' in CanvasRenderingContext2D.prototype);
  var WCOL = { '청룡언월도': '#22d3ee', '장팔사모': '#a855f7', '방천화극': '#ef4444', '철척사모': '#f97316', '삼첨도': '#eab308' };
  var GRADE_AURA = { '천하무쌍': ['#fbbf24', '#ef4444'], '일품 명장': ['#c084fc', '#fbbf24'], '절세 맹장': ['#38bdf8', '#bae6fd'], '선봉 무장': ['#94a3b8', '#cbd5e1'] };

  function buildSpriteSil(key, img) {
    try {
      var c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      var x = c.getContext('2d');
      x.drawImage(img, 0, 0);
      x.globalCompositeOperation = 'source-in';
      x.fillStyle = '#ffffff'; x.fillRect(0, 0, c.width, c.height);
      SPRITE_SIL[key] = c;
    } catch (e) {}
  }
  function spriteTint(key, color) {
    var ck = key + '|' + color;
    if (SPRITE_TINT[ck]) { return SPRITE_TINT[ck]; }
    var sil = SPRITE_SIL[key];
    if (!sil) { return null; }
    try {
      var c = document.createElement('canvas');
      c.width = sil.width; c.height = sil.height;
      var x = c.getContext('2d');
      x.drawImage(sil, 0, 0);
      x.globalCompositeOperation = 'source-in';
      x.fillStyle = color; x.fillRect(0, 0, c.width, c.height);
      SPRITE_TINT[ck] = c;
      return c;
    } catch (e) { return null; }
  }
  /* ══════════ [v2.2.0] 스마트 지연 프리로드 — 전투 중인 전투원·현재 무대·핵심 VFX 먼저, 나머지는 유휴 시간에 조용히 ══════════ */
  var SPRITE_LOADING = {}, SCENE_LOADING = {}, ARENA_SCENE_IMGS = {};
  var STAGE_SCENE_SRC = {
    duel: '/img/scene/duel.jpg',
    duel_yellow: '/img/scene/duel_yellow.jpg',
    duel_hulao: '/img/scene/duel_hulao.jpg',
    duel_redcliff: '/img/scene/duel_redcliff.jpg',
    duel_imperial: '/img/scene/duel_imperial.jpg'
  };
  var STAGE_DEFAULT_LABEL = '달빛 검무장';
  var ARENA_STAGE = { key: 'duel', label: STAGE_DEFAULT_LABEL };
  var BASIC_VFX_KEYS = ['heavy_cleave', 'quick_flurry', 'guard_parry', 'clash_burst', 'crit_flash', 'guanyu_crescent', 'zhangfei_roar', 'caocao_dominion'];
  var ULT_VFX_BY_GEN = { '여포': 'lubu_moon_slash', '조운': 'silver_whirlwind', '주유': 'fire_wall', '관우': 'guanyu_crescent', '장비': 'zhangfei_roar', '조조': 'caocao_dominion' };
  var SKILL_VFX_BY_BASE = { '청룡언월도': 'dragon_wave', '장팔사모': 'serpent_thrust', '방천화극': 'meteor_impact', '철척사모': 'thunder_bolt', '삼첨도': 'solar_rays' };
  var BG_PRELOAD_QUEUE = { items: [], timer: 0 };
  function onSpriteLoaded(k) {
    var bk = (k.length > 4 && k.slice(-4) === '_atk') ? k.slice(0, -4) : k;
    paintPortraitFor(bk);
  }
  function preloadOneSprite(k) {
    if (SPRITE_IMG[k] || SPRITE_LOADING[k]) { return; }
    SPRITE_LOADING[k] = true;
    var im = new Image();
    im.onload = function () { SPRITE_IMG[k] = im; buildSpriteSil(k, im); onSpriteLoaded(k); };
    im.src = '/img/sprite/' + k + '.webp';
  }
  function ensureFighterSprites(key) {
    if (!key) { return; }
    preloadOneSprite(key);
    preloadOneSprite(key + '_atk');
  }
  function ensureStageBg(key) {
    var k = STAGE_SCENE_SRC[key] ? key : 'duel';
    if (ARENA_SCENE_IMGS[k] || SCENE_LOADING[k]) { return; }
    SCENE_LOADING[k] = true;
    var im = new Image();
    im.onload = function () {
      ARENA_SCENE_IMGS[k] = im;
      if (k === 'duel') { ARENA_SCENE_IMG = im; }
      if (ARENA_STAGE.key === k) { ARENA_BG.cv = null; }
    };
    im.src = STAGE_SCENE_SRC[k];
  }
  function stageKeyOfState(st) {
    var d = (st && st.duel) || {};
    var k = d.duel_bg_key || '';
    return STAGE_SCENE_SRC[k] ? k : 'duel';
  }
  function stageLabelOfState(st) {
    var d = (st && st.duel) || {};
    return d.duel_bg_label || STAGE_DEFAULT_LABEL;
  }
  function applyStageFromState(st) {
    var k = stageKeyOfState(st), lbl = stageLabelOfState(st);
    ARENA_STAGE.key = k; ARENA_STAGE.label = lbl;
    var el = $('stageLabel'); if (el) { el.textContent = '⚔ ' + lbl; }
    if (ARENA_BG.stage !== k) { ARENA_BG.stage = k; ARENA_BG.cv = null; }
    ensureStageBg(k);
  }
  function queueBackgroundPreload(items) {
    for (var i = 0; i < items.length; i++) { if (BG_PRELOAD_QUEUE.items.indexOf(items[i]) < 0) { BG_PRELOAD_QUEUE.items.push(items[i]); } }
    if (!BG_PRELOAD_QUEUE.timer) { stepBackgroundPreload(); }
  }
  function stepBackgroundPreload() {
    BG_PRELOAD_QUEUE.timer = 0;
    if (document.hidden) { BG_PRELOAD_QUEUE.timer = setTimeout(stepBackgroundPreload, 1500); return; }
    var item = BG_PRELOAD_QUEUE.items.shift();
    if (!item) { return; }
    if (item.indexOf('vfx:') === 0) { ensureVfx(item.slice(4)); }
    else if (item.indexOf('bg:') === 0) { ensureStageBg(item.slice(3)); }
    else if (item.indexOf('s_') === 0) { preloadOneSprite(item.slice(2)); }
    else { preloadOneSprite(item); }
    BG_PRELOAD_QUEUE.timer = setTimeout(stepBackgroundPreload, 110);
  }
  function preloadSprites() {
    // [v2.2.0] 지금 싸우는 전투원 idle+atk · 현재 무대 배경 · 핵심 VFX만 먼저 (대결 시작을 막지 않음)
    var first = [];
    try {
      var st = S.state || {}, d = st.duel || {}, f = d.fighters || {};
      if (f.left && f.left.sprite_key) { first.push(f.left.sprite_key); }
      if (f.right && f.right.sprite_key) { first.push(f.right.sprite_key); }
      if (st.me && st.me.rig && st.me.rig.sprite_key) { first.push(st.me.rig.sprite_key); }
      var gl = (f.left && f.left.general_name) || (st.me && st.me.general && st.me.general.name) || '';
      var gr = (f.right && f.right.general_name) || '';
      var wb = (f.left && f.left.weapon_base) || (st.me && st.me.weapon && st.me.weapon.weapon_base) || '';
      if (ULT_VFX_BY_GEN[gl]) { ensureVfx(ULT_VFX_BY_GEN[gl]); }
      if (ULT_VFX_BY_GEN[gr]) { ensureVfx(ULT_VFX_BY_GEN[gr]); }
      if (SKILL_VFX_BY_BASE[wb]) { ensureVfx(SKILL_VFX_BY_BASE[wb]); }
    } catch (e) {}
    for (var i = 0; i < first.length; i++) { ensureFighterSprites(first[i]); }
    applyStageFromState(S.state);
    for (var v = 0; v < BASIC_VFX_KEYS.length; v++) { ensureVfx(BASIC_VFX_KEYS[v]); }
    // 나머지 스프라이트(idle+atk) · VFX · 다른 무대 배경은 백그라운드에서 순차 프리로드
    var rest = [];
    for (var j = 0; j < SPRITE_KEYS.length; j++) {
      var k2 = SPRITE_KEYS[j];
      if (first.indexOf(k2) >= 0) { continue; }
      rest.push(k2); rest.push('s_' + k2 + '_atk');
    }
    for (var w = 0; w < VFX_SPRITE_LIST.length; w++) {
      if (BASIC_VFX_KEYS.indexOf(VFX_SPRITE_LIST[w]) < 0) { rest.push('vfx:' + VFX_SPRITE_LIST[w]); }
    }
    for (var b in STAGE_SCENE_SRC) { if (b !== ARENA_STAGE.key) { rest.push('bg:' + b); } }
    queueBackgroundPreload(rest);
  }

  /* ── 무대 기하 ── */
  /* ── 무대 기하 ── */
  function geom(w, h) {
    return { w: w, h: h, k: h / 300, groundY: h * 0.905, cx: w * 0.5, cy: h * 0.6 };
  }
  var ARENA_BG = { cv: null, w: 0, h: 0, dpr: 0, stage: 'duel', map: { sc: 1, dx: 0, dy: 0, dw: 800, dh: 400 } };
  var HOME_U = 86, CLASH_U = 50, STRIKE_U = 34, DODGE_U = 98, KNOCK_U = 108;
  var SPRITE_SCALE = 0.60;
  var BRAZIERS = [[30, 232], [70, 252], [110, 250], [690, 250], [730, 252], [772, 232]];
  /* [v2.2.0] 무대별 분위기 — 달/태양 글로우 위치 · 화로·횃불 발광점 · 그레이딩 틴트 */
  var STAGE_ATMOS = {
    duel: { moon: [400, 74], moonRGB: '214,228,255', glow: BRAZIERS, tint: null, dim: [0.40, 0.32] },
    duel_yellow: { moon: [330, 148], moonRGB: '255,208,140', glow: [[120, 210], [280, 214], [520, 214], [680, 210]], tint: 'rgba(104,62,10,0.08)', dim: [0.18, 0.10] },
    duel_hulao: { moon: [556, 94], moonRGB: '255,140,110', glow: [[70, 238], [150, 224], [650, 224], [730, 238]], tint: 'rgba(96,24,8,0.06)', dim: [0.22, 0.14] },
    duel_redcliff: { moon: null, moonRGB: '255,170,110', glow: [[120, 220], [200, 210], [420, 224], [640, 214], [730, 228]], tint: 'rgba(84,26,8,0.06)', dim: [0.22, 0.14] },
    duel_imperial: { moon: [330, 56], moonRGB: '226,234,255', glow: [[90, 244], [180, 242], [620, 242], [710, 244]], tint: 'rgba(22,38,88,0.10)', dim: [0.20, 0.14] }
  };

  /* ── 배경 — 유화 duel.jpg 풀블리드 크롭 + 무드 그레이딩 (오프스크린 캐시) ── */
  function buildArenaBg(w, h, dpr) {
    var c = document.createElement('canvas');
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    var x = c.getContext('2d');
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    var stg = STAGE_ATMOS[ARENA_STAGE.key] || STAGE_ATMOS.duel;
    var im = ARENA_SCENE_IMGS[ARENA_STAGE.key] || ARENA_SCENE_IMGS.duel || ARENA_SCENE_IMG;
    var iw = (im && im.naturalWidth) ? im.naturalWidth : 800;
    var ih = (im && im.naturalHeight) ? im.naturalHeight : 400;
    var sc = Math.max(w / iw, h / ih);
    var dw = iw * sc, dh = ih * sc, dx = (w - dw) / 2, dy = (h - dh) / 2 - h * 0.03;
    ARENA_BG.map = { sc: sc, dx: dx, dy: dy, dw: dw, dh: dh };
    var portrait = (w / h) < 1.25;
    if (im && im.naturalWidth) {
      try {
        if (portrait && typeof x.filter === 'string') {
          // [v2.2.0] 새 유화 무대는 원화가 읽히도록 세로 화면 블러를 약하게 (기본 duel.jpg 는 기존 그대로)
          x.filter = (ARENA_STAGE.key === 'duel') ? 'blur(2.6px) brightness(0.8) saturate(0.9)' : 'blur(1.05px) brightness(0.94) saturate(1.02)';
          x.drawImage(im, dx - 8, dy - 8, dw + 16, dh + 16);
          x.filter = 'none';
        } else { x.drawImage(im, dx, dy, dw, dh); }
      } catch (e) {}
    } else {
      var fg0 = x.createLinearGradient(0, 0, 0, h);
      fg0.addColorStop(0, '#0c1226'); fg0.addColorStop(1, '#1a2038');
      x.fillStyle = fg0; x.fillRect(0, 0, w, h);
    }
    // 어둡고 서늘한 야간 그레이딩 — [v2.2.0] 무대별 감광·틴트
    var dimK = portrait ? stg.dim[0] : stg.dim[1];
    x.fillStyle = 'rgba(7,11,26,' + dimK + ')'; x.fillRect(0, 0, w, h);
    x.fillStyle = 'rgba(18,26,64,' + (ARENA_STAGE.key === 'duel' ? 0.16 : 0.08) + ')'; x.fillRect(0, 0, w, h);
    if (stg.tint) { x.fillStyle = stg.tint; x.fillRect(0, 0, w, h); }
    // 상단 HUD 가독용 그라데이션
    var tg = x.createLinearGradient(0, 0, 0, h * 0.42);
    tg.addColorStop(0, 'rgba(4,7,18,0.86)'); tg.addColorStop(0.5, 'rgba(4,7,18,0.32)'); tg.addColorStop(1, 'rgba(4,7,18,0)');
    x.fillStyle = tg; x.fillRect(0, 0, w, h * 0.42);
    // 바닥 그라운드 어둠
    var isWarmStage = (ARENA_STAGE.key !== 'duel');
    var bg2 = x.createLinearGradient(0, h * 0.58, 0, h);
    bg2.addColorStop(0, 'rgba(3,6,14,0)'); bg2.addColorStop(0.65, isWarmStage ? 'rgba(3,6,14,0.24)' : 'rgba(3,6,14,0.4)'); bg2.addColorStop(1, isWarmStage ? 'rgba(2,4,10,0.62)' : 'rgba(2,4,10,0.86)');
    x.fillStyle = bg2; x.fillRect(0, h * 0.58, w, h * 0.42);
    // 비네트
    var isDuelDefault = (ARENA_STAGE.key === 'duel');
    var vg = x.createRadialGradient(w * 0.5, h * 0.5, h * 0.24, w * 0.5, h * 0.52, Math.max(w, h) * 0.8);
    vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, isDuelDefault ? 'rgba(0,0,0,0.62)' : 'rgba(0,0,0,0.44)');
    x.fillStyle = vg; x.fillRect(0, 0, w, h);
    // [v2.0.0] 무대 퀄리티 — 따뜻한 화로 림라이트 비네트 · 좌우 화로 발광 · 바닥 원근 깊이 층
    var rlv = x.createRadialGradient(w * 0.5, h * 0.62, h * 0.18, w * 0.5, h * 0.6, Math.max(w, h) * 0.78);
    rlv.addColorStop(0, 'rgba(255,176,96,0)');
    rlv.addColorStop(0.62, 'rgba(255,150,70,0.05)');
    rlv.addColorStop(1, 'rgba(120,32,10,0.34)');
    x.fillStyle = rlv; x.fillRect(0, 0, w, h);
    var bl = x.createRadialGradient(-w * 0.06, h * 0.96, 4, -w * 0.06, h * 0.96, w * 0.62);
    bl.addColorStop(0, 'rgba(255,148,64,0.30)'); bl.addColorStop(0.5, 'rgba(224,65,45,0.10)'); bl.addColorStop(1, 'rgba(0,0,0,0)');
    x.fillStyle = bl; x.fillRect(0, 0, w, h);
    x.save(); x.translate(w, 0); x.scale(-1, 1); x.fillStyle = bl; x.fillRect(0, 0, w, h); x.restore();
    var fld = x.createLinearGradient(0, h * 0.62, 0, h);
    fld.addColorStop(0, 'rgba(10,6,8,0)'); fld.addColorStop(0.35, isWarmStage ? 'rgba(8,5,8,0.10)' : 'rgba(8,5,8,0.18)'); fld.addColorStop(1, isWarmStage ? 'rgba(2,2,5,0.40)' : 'rgba(2,2,5,0.62)');
    x.fillStyle = fld; x.fillRect(0, h * 0.62, w, h * 0.38);
    for (var fy = 0; fy < 5; fy++) {
      var fq2 = fy / 5;
      var yy2 = h * (0.66 + fq2 * 0.30);
      x.strokeStyle = 'rgba(190,150,120,' + (0.05 + 0.05 * (1 - fq2)).toFixed(3) + ')';
      x.lineWidth = 1;
      x.beginPath(); x.moveTo(w * (0.04 + fq2 * 0.02), yy2); x.lineTo(w * (0.96 - fq2 * 0.02), yy2); x.stroke();
    }
    return c;
  }
  function bgPt(sx, sy) {
    var m = ARENA_BG.map;
    return { x: m.dx + sx * m.sc, y: m.dy + sy * m.sc };
  }

  /* ── 대기 레이어(전투원 뒤): 달빛·화로 불빛·달빛 안개 띠 ── */
  function drawArenaAtmos(ctx, w, h, now) {
    var t = now * 0.001, i;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    // 달빛/노을 글로우 — [v2.2.0] 무대별 위치·색
    var stg = STAGE_ATMOS[ARENA_STAGE.key] || STAGE_ATMOS.duel;
    var moon = stg.moon ? bgPt(stg.moon[0], stg.moon[1]) : { x: -99999, y: -99999 }, mr = 165 * ARENA_BG.map.sc;
    if (moon.x > -mr && moon.x < w + mr) {
      var pulse = 0.5 + 0.5 * Math.sin(t * 0.8);
      var mg = ctx.createRadialGradient(moon.x, moon.y, mr * 0.1, moon.x, moon.y, mr);
      mg.addColorStop(0, 'rgba(' + stg.moonRGB + ',' + (0.17 + pulse * 0.05).toFixed(3) + ')');
      mg.addColorStop(0.5, 'rgba(' + stg.moonRGB + ',0.06)'); mg.addColorStop(1, 'rgba(' + stg.moonRGB + ',0)');
      ctx.fillStyle = mg; ctx.fillRect(moon.x - mr, moon.y - mr, mr * 2, mr * 2);
    }
    // 화로·횃불 불빛 일렁임 — [v2.2.0] 무대별 발광점
    var glows = stg.glow || BRAZIERS;
    for (i = 0; i < glows.length; i++) {
      var bp = bgPt(glows[i][0], glows[i][1]);
      if (bp.x < -70 || bp.x > w + 70) { continue; }
      var fl = 0.62 + 0.22 * Math.sin(t * 8.5 + i * 1.9) + 0.14 * Math.sin(t * 19 + i * 3.1);
      var br = 58 * ARENA_BG.map.sc;
      var bg = ctx.createRadialGradient(bp.x, bp.y, 1, bp.x, bp.y, br);
      bg.addColorStop(0, 'rgba(255,196,110,' + (0.56 * fl).toFixed(3) + ')');
      bg.addColorStop(0.35, 'rgba(255,150,60,' + (0.26 * fl).toFixed(3) + ')');
      bg.addColorStop(1, 'rgba(255,110,30,0)');
      ctx.fillStyle = bg; ctx.beginPath(); ctx.arc(bp.x, bp.y, br, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    // [v2.0.0] 화로 주변을 떠도는 불티·재 — 무대에 잔잔한 생기를 더한다
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (i = 0; i < 22; i++) {
      var aph = ((t * (0.12 + prand(i + 3) * 0.16) + prand(i + 40)) % 1);
      var abx = (prand(i + 50) < 0.5 ? w * (0.03 + prand(i + 51) * 0.18) : w * (0.79 + prand(i + 51) * 0.18));
      var aex = abx + Math.sin(t * 0.8 + i * 1.7) * 14 + (prand(i + 52) - 0.5) * 22;
      var aey = h * 0.86 - aph * h * (0.28 + prand(i + 53) * 0.4);
      var aa = Math.sin(aph * Math.PI) * (0.35 + 0.45 * prand(i + 54));
      ctx.globalAlpha = aa;
      ctx.fillStyle = i % 4 === 3 ? 'rgba(190,196,210,1)' : 'rgba(255,170,90,1)';
      ctx.beginPath(); ctx.arc(aex, aey, 0.8 + prand(i + 55) * 1.5, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    // 낮게 흐르는 달빛 안개 띠
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (i = 0; i < 4; i++) {
      var bandW = w * (0.9 + i * 0.16), bandH = h * (0.052 + i * 0.012);
      var speed = (12 + i * 7) * (i % 2 ? -1 : 1);
      var span = w + bandW;
      var bx = ((t * speed + prand(i + 11) * span * 1.5) % span + span) % span - bandW * 0.5;
      var by = h * (0.55 + i * 0.075) + Math.sin(t * 0.5 + i) * 6;
      var alpha = 0.055 + 0.03 * Math.sin(t * 0.35 + i * 1.3);
      var g2 = ctx.createRadialGradient(bx + bandW / 2, by, 2, bx + bandW / 2, by, bandW / 2);
      g2.addColorStop(0, 'rgba(150,180,235,' + alpha.toFixed(3) + ')');
      g2.addColorStop(0.6, 'rgba(130,160,220,' + (alpha * 0.55).toFixed(3) + ')');
      g2.addColorStop(1, 'rgba(120,150,220,0)');
      ctx.fillStyle = g2;
      ctx.beginPath(); ctx.ellipse(bx + bandW / 2, by, bandW / 2, bandH, 0, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }

  /* ── 전경 레이어: 승리 광기둥 · 패배의 잿빛 재 · 떨어지는 밤 불꽃·보케 ── */
  function drawArenaFore(ctx, w, h, now) {
    var t = now * 0.001, i, G = geom(w, h);
    for (var s = 0; s < 2; s++) {
      var sd = s === 0 ? 'L' : 'R', rg = RIG[sd];
      if (!rg || !rg.meta || !rg.result) { continue; }
      var px = rg.px || (rg.home * w);
      if (rg.result === 'win') {
        ctx.save(); ctx.globalCompositeOperation = 'lighter';
        var pul = 0.72 + 0.28 * Math.sin(t * 3.4 + s);
        var cw = w * 0.11;
        var pg = ctx.createLinearGradient(0, G.groundY - h * 0.72, 0, G.groundY + 4);
        pg.addColorStop(0, 'rgba(253,224,71,0)');
        pg.addColorStop(0.45, 'rgba(253,224,71,' + (0.14 * pul).toFixed(3) + ')');
        pg.addColorStop(1, 'rgba(251,191,36,' + (0.4 * pul).toFixed(3) + ')');
        ctx.fillStyle = pg;
        ctx.beginPath();
        ctx.moveTo(px - cw * 0.36, G.groundY - h * 0.72); ctx.lineTo(px + cw * 0.36, G.groundY - h * 0.72);
        ctx.lineTo(px + cw, G.groundY + 4); ctx.lineTo(px - cw, G.groundY + 4); ctx.closePath(); ctx.fill();
        var hg = ctx.createRadialGradient(px, G.groundY - h * 0.36, 4, px, G.groundY - h * 0.36, h * 0.34);
        hg.addColorStop(0, 'rgba(253,224,71,' + (0.24 * pul).toFixed(3) + ')'); hg.addColorStop(1, 'rgba(251,146,60,0)');
        ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(px, G.groundY - h * 0.36, h * 0.34, 0, 6.283); ctx.fill();
        for (i = 0; i < 10; i++) {
          var ph = ((t * (0.35 + (i % 4) * 0.08) + prand(i + s * 17)) % 1);
          var sx = px + (prand(i * 3 + 1) - 0.5) * w * 0.34;
          var sy = G.groundY - ph * h * 0.66;
          ctx.globalAlpha = (1 - ph) * 0.75;
          ctx.fillStyle = i % 2 ? '#fde68a' : '#fbbf24';
          ctx.beginPath(); ctx.arc(sx + Math.sin(t * 2 + i) * 6, sy, 1.8 + prand(i + 9) * 1.8, 0, 6.283); ctx.fill();
        }
        ctx.restore();
      } else if (rg.result === 'lose') {
        ctx.save();
        for (i = 0; i < 8; i++) {
          var ph2 = ((t * (0.16 + (i % 3) * 0.05) + prand(i + s * 13)) % 1);
          var lx = px + (prand(i * 5 + 2) - 0.5) * w * 0.42 + Math.sin(t + i) * 8;
          var ly = -10 + ph2 * (G.groundY + 10);
          ctx.globalAlpha = Math.sin(ph2 * Math.PI) * 0.5;
          ctx.fillStyle = i % 2 ? '#64748b' : '#94a3b8';
          ctx.beginPath(); ctx.arc(lx, ly, 1.4 + prand(i + 4) * 1.4, 0, 6.283); ctx.fill();
        }
        ctx.restore();
      }
    }
    // 떨어지는 밤 불꽃·먼지 보케 (사선 낙하)
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (i = 0; i < 26; i++) {
      var sp = 10 + prand(i + 21) * 26;
      var ex = ((prand(i) * (w + 40) + t * sp * 1.8) % (w + 40)) - 20;
      var ey = ((prand(i + 7) * (h + 30) + t * sp) % (h + 30)) - 16;
      var fl2 = 0.35 + 0.65 * Math.abs(Math.sin(t * (1.1 + prand(i + 2) * 1.4) + i * 1.7));
      var warm = prand(i + 30) > 0.28;
      ctx.globalAlpha = (0.22 + 0.5 * prand(i + 5)) * fl2;
      ctx.fillStyle = warm ? 'rgba(255,186,110,1)' : 'rgba(170,200,255,1)';
      var r2 = 0.9 + prand(i + 3) * 1.9;
      ctx.beginPath(); ctx.arc(ex, ey, r2, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    // 하단 소프트 페이드 (cueBox 가독성)
    var fg = ctx.createLinearGradient(0, h * 0.82, 0, h);
    fg.addColorStop(0, 'rgba(3,5,12,0)'); fg.addColorStop(1, 'rgba(3,5,12,0.62)');
    ctx.fillStyle = fg; ctx.fillRect(0, h * 0.82, w, h * 0.18);
  }

  /* ══════════ 원화 스프라이트 전투원 — 포즈(키프레임) 시스템 ══════════ */
  var RIG_KEYS = ['x', 'jump', 'lean', 'crouch', 'kneel', 'rot', 'alpha', 'ghost', 'flash', 'aura', 'charge', 'guard', 'tilt', 'scale', 'skew', 'desat', 'atk'];
  var RIG = {};
  function makeRig(side) {
    return {
      side: side, dir: side === 'L' ? 1 : -1, home: side === 'L' ? 0.27 : 0.73,
      meta: null, sig: '', cue: '', result: '',
      kf: [], kfEnd: 0, endPose: null, idle: null, emPhase: side === 'L' ? 0.7 : 2.9,
      px: 0, py: 0, cx: 0, cy: 0, sH: 0, sW: 0, ax: 0.45,
      trail: [], tremorUntil: 0, tremorAmp: 0, flashUntil: 0, vx: 0, lastPx: null, lastT: null, fx: null
    };
  }
  function initRigs() { RIG = { L: makeRig('L'), R: makeRig('R') }; }

  /* [v1.9.0] 애니메이션 타이밍 곡선 — 선형 로봇처럼 움직이지 않게 구간별 전용 이징 */
  function easeOutExpo(u) { return u >= 1 ? 1 : 1 - Math.pow(2, -10 * u); }
  function easeInCubic(u) { return u * u * u; }
  function easeOutBack(u) { var c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2); }
  function easeInOutSine(u) { return -(Math.cos(Math.PI * u) - 1) / 2; }
  function ease(u, kind) {
    u = clamp(u, 0, 1);
    if (kind === 'in') { return u * u * u; }
    if (kind === 'out') { return 1 - Math.pow(1 - u, 3); }
    if (kind === 'inout') { return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; }
    if (kind === 'back') { return easeOutBack(u); }
    if (kind === 'soft') { return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2; }
    if (kind === 'expo') { return easeOutExpo(u); }
    if (kind === 'inc') { return easeInCubic(u); }
    if (kind === 'oback') { return easeOutBack(u); }
    if (kind === 'sine') { return easeInOutSine(u); }
    if (kind === 'lin') { return u; }
    return 1 - Math.pow(1 - u, 3);
  }

  function idlePose(side, now) {
    var rg = RIG[side], t = now * 0.001, ph = rg.emPhase;
    var br = Math.sin(t * 2.0 + ph), sw = Math.sin(t * 1.25 + ph * 1.7), sw2 = Math.sin(t * 0.9 + ph * 0.6);
    var p = { x: rg.home, jump: 1.8 + br * 2.4, lean: 0.035 + sw * 0.026, crouch: 0.07 + br * 0.04, kneel: 0, rot: sw2 * 0.02, alpha: 1, ghost: 0, flash: 0,
              aura: 0.16 + 0.08 * Math.sin(t * 2.2 + ph), charge: 0, guard: 0, tilt: sw2 * 0.014, scale: 1 + 0.016 * br, skew: sw * 0.024, desat: 0, atk: 0 };
    if (rg.result === 'win') {
      p.lean = -0.05 + sw * 0.012; p.crouch = 0.0; p.aura = 0.6 + 0.12 * Math.sin(t * 3 + ph);
      p.jump = 4 + Math.sin(t * 3.2 + ph) * 3.2; p.skew = sw * 0.008; p.atk = 0;
      return p;
    }
    if (rg.result === 'lose') {
      p.kneel = 1; p.crouch = 0.92; p.lean = 0.2 + Math.sin(t * 1.4 + ph) * 0.012; p.aura = 0; p.desat = 1;
      p.x = rg.home + rg.dir * 0.012; p.skew = 0; p.jump = 0; p.atk = 0;
      return p;
    }
    if (rg.result === 'bow') {
      p.lean = 0.15; p.crouch = 0.18; p.tilt = 0.04; p.aura = 0.08; p.atk = 0;
      return p;
    }
    p.x = rg.home + Math.sin(t * 0.8 + ph * 1.4) * 0.007 + Math.sin(t * 0.33 + ph) * 0.004;
    var cue = rg.cue;
    if (cue === '강격') { p.lean = -0.06; p.crouch = 0.16 + br * 0.015; p.charge = 0.22 + 0.08 * Math.sin(t * 4 + ph); }
    else if (cue === '방비') { p.lean = 0.05; p.crouch = 0.2 + br * 0.012; p.guard = 0.78 + 0.2 * Math.sin(t * 3.2 + ph); }
    else if (cue === '속격') { p.crouch = 0.42 + br * 0.012; p.lean = 0.12; p.charge = 0.16; }
    else if (cue === '필살기') { p.lean = -0.03; p.crouch = 0.12; p.charge = 0.62 + 0.2 * Math.sin(t * 5 + ph); p.aura = 0.42; }
    return p;
  }

  function evalKF(kf, now) {
    if (now <= kf[0].t) { return kf[0].p; }
    var n = kf.length;
    if (now >= kf[n - 1].t) { return kf[n - 1].p; }
    for (var i = 0; i < n - 1; i++) {
      if (now >= kf[i].t && now < kf[i + 1].t) {
        var u = (now - kf[i].t) / Math.max(1, kf[i + 1].t - kf[i].t);
        u = ease(u, kf[i + 1].e);
        var out = {};
        for (var j = 0; j < RIG_KEYS.length; j++) { var key = RIG_KEYS[j]; out[key] = lerp(kf[i].p[key], kf[i + 1].p[key], u); }
        return out;
      }
    }
    return kf[n - 1].p;
  }

  function poseAt(rg, now, mutateIdle) {
    var idleTarget = idlePose(rg.side, now);
    if (!rg.idle) {
      rg.idle = {};
      for (var j0 = 0; j0 < RIG_KEYS.length; j0++) { rg.idle[RIG_KEYS[j0]] = idleTarget[RIG_KEYS[j0]]; }
    } else if (mutateIdle !== false) {
      var kk = 1 - Math.exp(-0.016 * 7.5);
      for (var j1 = 0; j1 < RIG_KEYS.length; j1++) { var key = RIG_KEYS[j1]; rg.idle[key] += (idleTarget[key] - rg.idle[key]) * kk; }
    }
    var kf = rg.kf;
    if (kf.length) {
      if (now < kf[kf.length - 1].t) { return evalKF(kf, now); }
      var e = ease(clamp((now - rg.kfEnd) / 380, 0, 1), 'inout');
      var out = {};
      for (var j2 = 0; j2 < RIG_KEYS.length; j2++) { var k2 = RIG_KEYS[j2]; out[k2] = lerp(rg.endPose[k2], rg.idle[k2], e); }
      if (e >= 1) { rg.kf = []; rg.endPose = null; }
      return out;
    }
    return rg.idle;
  }

  function rigScript(side, keys) {
    var rg = RIG[side];
    if (!rg.meta) { return; }
    var now = performance.now();
    var cur = poseAt(rg, now, true);
    var prev = cur;
    var full = [];
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i];
      var p = {};
      for (var j = 0; j < RIG_KEYS.length; j++) {
        var key = RIG_KEYS[j];
        p[key] = (k[1] && k[1][key] != null) ? k[1][key] : prev[key];
      }
      full.push({ t: now + k[0], p: p, e: k[2] || 'out' });
      prev = p;
    }
    rg.kf = full;
    rg.kfEnd = full[full.length - 1].t;
    rg.endPose = full[full.length - 1].p;
  }
  function clearScript(rg) { rg.kf = []; rg.endPose = null; rg.kfEnd = 0; }

  /* ── 스프라이트 연출 보조 ── */
  function hexPath(ctx, cx, cy, r, rot) {
    ctx.beginPath();
    for (var i = 0; i < 6; i++) {
      var a = rot + i * Math.PI / 3;
      var x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r;
      if (i === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
    }
    ctx.closePath();
  }

  function drawCueAura(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, gcol, k) {
    var cue = rg.cue || '';
    if (!cue) { return; }
    var t = now * 0.001, pulse = 0.5 + 0.5 * Math.sin(t * 6.2);
    var midY = footY - sH * 0.5, topY = footY - sH;
    var side = rg.side === 'L' ? 1 : -1;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    if (cue === '강격') {
      var gx = px + side * sW * 0.14, gy = topY + sH * 0.1, gr = sH * 0.46;
      var gg = ctx.createRadialGradient(gx, gy, 2, gx, gy, gr);
      gg.addColorStop(0, 'rgba(255,90,80,' + (0.34 + 0.22 * pulse).toFixed(3) + ')');
      gg.addColorStop(1, 'rgba(255,60,40,0)');
      ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(gx, gy, gr, 0, 6.283); ctx.fill();
      for (var i = 0; i < 3; i++) {
        var ph = ((t * 1.35 + i / 3) % 1);
        var yy = topY - sH * 0.16 + ph * sH * 0.2;
        var hw = sW * 0.2 * (0.7 + 0.3 * ph);
        ctx.globalAlpha = (1 - ph) * 0.85;
        ctx.strokeStyle = '#ff6b6b'; ctx.lineWidth = Math.max(2, 2.4 * k); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
        ctx.shadowColor = '#ef4444'; ctx.shadowBlur = 10;
        ctx.beginPath(); ctx.moveTo(px - hw, yy - hw * 0.5); ctx.lineTo(px, yy + hw * 0.35); ctx.lineTo(px + hw, yy - hw * 0.5); ctx.stroke();
      }
    } else if (cue === '방비') {
      var rr = sH * 0.56 * (0.97 + 0.03 * pulse);
      ctx.strokeStyle = 'rgba(147,197,253,0.92)'; ctx.lineWidth = 1.7; ctx.shadowColor = '#60a5fa'; ctx.shadowBlur = 10;
      ctx.globalAlpha = 0.26 + 0.18 * pulse;
      hexPath(ctx, px, midY, rr, t * 0.35); ctx.stroke();
      ctx.globalAlpha = 0.14 + 0.12 * pulse;
      hexPath(ctx, px, midY, rr * 0.76, -t * 0.25); ctx.stroke();
      ctx.globalAlpha = 0.30 + 0.18 * pulse;
      ctx.strokeStyle = 'rgba(191,219,254,0.95)'; ctx.lineWidth = 2.2;
      ctx.beginPath(); ctx.arc(px, midY, rr * 0.9, side > 0 ? -0.7 : Math.PI - 0.7, side > 0 ? 0.7 : Math.PI + 0.7); ctx.stroke();
    } else if (cue === '속격') {
      ctx.strokeStyle = 'rgba(103,232,249,0.95)'; ctx.shadowColor = '#22d3ee'; ctx.shadowBlur = 10;
      for (var j = 0; j < 5; j++) {
        var ph2 = ((t * 2.2 + j * 0.21) % 1);
        var ly = midY - sH * 0.35 + (j / 4) * sH * 0.7;
        var x0 = px - side * sW * (0.35 + 0.5 * ph2), x1 = x0 + side * sW * 0.34 * (1 - ph2 * 0.5);
        ctx.globalAlpha = (1 - ph2) * 0.8;
        ctx.lineWidth = 1.8 + (j % 2) * 1.2;
        ctx.beginPath(); ctx.moveTo(x0, ly); ctx.lineTo(x1, ly + 3); ctx.stroke();
      }
    } else if (cue === '필살기') {
      var vc = sH * 0.6, vx = px, vy = midY;
      for (var q = 0; q < 3; q++) {
        var a0 = t * (2.4 + q * 0.9) * side + q * 2.1;
        ctx.globalAlpha = 0.42 + 0.3 * pulse;
        ctx.strokeStyle = q === 0 ? '#fde047' : '#fb7185';
        ctx.shadowColor = q === 0 ? '#fbbf24' : '#ef4444'; ctx.shadowBlur = 14;
        ctx.lineWidth = 3 - q * 0.6; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.ellipse(vx, vy, vc * (0.95 - q * 0.2), vc * (0.3 - q * 0.05), a0, 0, 4.4); ctx.stroke();
      }
      var vg2 = ctx.createRadialGradient(vx, vy, 2, vx, vy, vc);
      vg2.addColorStop(0, 'rgba(253,224,71,' + (0.2 + 0.14 * pulse).toFixed(3) + ')');
      vg2.addColorStop(1, 'rgba(251,146,60,0)');
      ctx.shadowBlur = 0; ctx.globalAlpha = 1; ctx.fillStyle = vg2; ctx.beginPath(); ctx.arc(vx, vy, vc, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }

  function drawChargeAura(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, gcol, k) {
    var cg = p.charge;
    if (cg <= 0.03) { return; }
    var t = now * 0.001, midY = footY - sH * 0.5;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var rr = sH * (0.46 + 0.1 * cg + 0.03 * Math.sin(t * 12));
    var g = ctx.createRadialGradient(px, midY, 4, px, midY, rr);
    g.addColorStop(0, hexA(gcol[0], (0.28 * cg).toFixed(3)));
    g.addColorStop(0.55, hexA(gcol[1], (0.14 * cg).toFixed(3)));
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(px, midY, rr, 0, 6.283); ctx.fill();
    for (var i = 0; i < 9; i++) {
      var ph = ((t * (1.5 + (i % 4) * 0.3) + i * 0.17) % 1);
      var sx = px + (prand(i * 3 + 1) - 0.5) * sW * 0.62;
      var sy = footY - sH * (0.05 + ph * 0.95);
      ctx.globalAlpha = (1 - ph) * 0.72 * cg;
      ctx.fillStyle = i % 3 === 0 ? '#fff7d6' : (i % 3 === 1 ? gcol[0] : wcol);
      ctx.beginPath(); ctx.ellipse(sx, sy, 1.6 + (1 - ph) * 1.6, 3.4 + (1 - ph) * 3.2, 0, 0, 6.283); ctx.fill();
    }
    ctx.strokeStyle = gcol[0]; ctx.shadowColor = gcol[0]; ctx.shadowBlur = 12;
    ctx.globalAlpha = 0.55 * cg; ctx.lineWidth = 2.2; ctx.lineCap = 'round';
    for (var j = 0; j < 3; j++) {
      var a = t * 3.6 * (j % 2 ? -1 : 1) + j * 2.09;
      ctx.beginPath(); ctx.ellipse(px, footY - sH * (0.12 + j * 0.3), sW * (0.44 - j * 0.06), sH * 0.1, 0, a, a + 2.2); ctx.stroke();
    }
    ctx.restore();
  }

  function drawGhosts(ctx, rg, now, p, wcol) {
    var tr = rg.trail, gv = Math.max(p.ghost || 0, rg.ghostExtra || 0);
    if (gv <= 0.05 || tr.length < 2) { return; }
    var col = wcol || '#9ad8ff';
    var ages = [40, 84, 132, 186];
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var a = 0; a < ages.length; a++) {
      var want = ages[a], best = null, bd = 36;
      for (var i = 0; i < tr.length; i++) {
        var d = Math.abs((now - tr[i].t) - want);
        if (d < bd) { bd = d; best = tr[i]; }
      }
      if (!best) { continue; }
      var alpha = gv * (0.26 - a * 0.055);
      if (alpha <= 0.02) { continue; }
      var sil = spriteTint(best.key, col);
      if (!sil) { continue; }
      ctx.globalAlpha = clamp(alpha, 0, 1);
      ctx.save();
      ctx.translate(best.px, best.footY);
      ctx.rotate(best.rot);
      ctx.scale(best.dir * best.sx, best.sy);
      ctx.drawImage(sil, -best.ax * best.sW, -best.sH, best.sW, best.sH);
      ctx.restore();
    }
    ctx.restore();
  }

  function drawWeaponAuraFx(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, enh, isT2) {
    var t = now * 0.001;
    var lvl = enh >= 20 ? 3 : (enh >= 15 ? 2 : (enh >= 10 ? 1 : 0));
    var baseA = 0.16 + enh * 0.016 + (isT2 ? 0.12 : 0) + lvl * 0.08;
    var side = rg.side === 'L' ? 1 : -1;
    var cxw = px + side * sW * 0.2, cyw = footY - sH * 0.46;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var rings = 1 + (enh >= 8 ? 1 : 0) + (enh >= 20 ? 1 : 0);
    for (var i = 0; i < rings; i++) {
      var ph = ((t * (0.5 + 0.1 * lvl) + i / rings) % 1);
      var rad = sW * (0.06 + 0.19 * ph);
      var yy = cyw + (0.3 - ph * 0.5) * sH * 0.6;
      ctx.globalAlpha = (1 - ph) * (0.16 + 0.035 * lvl + (isT2 ? 0.05 : 0));
      ctx.strokeStyle = wcol; ctx.lineWidth = 1 + 0.35 * lvl;
      ctx.beginPath(); ctx.ellipse(cxw, yy, rad, rad * 0.34, 0, 0, 6.283); ctx.stroke();
    }
    var nm = 3 + Math.floor(enh / 4) + (isT2 ? 2 : 0);
    for (var j = 0; j < nm; j++) {
      var seed = j * 7.13 + 3.1;
      var ph2 = ((t * (0.42 + (j % 5) * 0.06) + prand(seed)) % 1);
      var mx = cxw + (prand(seed + 1) - 0.5) * sW * 0.44;
      var my = footY - sH * (0.2 + 0.78 * ph2);
      var mr = (0.9 + prand(seed + 2) * 1.3) * (1 + lvl * 0.22) * (1 - ph2 * 0.45);
      ctx.globalAlpha = (1 - ph2) * (0.34 + 0.09 * lvl + (isT2 ? 0.07 : 0));
      ctx.fillStyle = wcol;
      ctx.beginPath(); ctx.arc(mx, my, mr, 0, 6.283); ctx.fill();
      ctx.globalAlpha *= 0.7; ctx.fillStyle = '#fff8e6';
      ctx.beginPath(); ctx.arc(mx, my, mr * 0.42, 0, 6.283); ctx.fill();
    }
    if (lvl >= 2) {
      ctx.strokeStyle = wcol; ctx.lineWidth = 1.5; ctx.shadowColor = wcol; ctx.shadowBlur = 10; ctx.lineJoin = 'round';
      for (var q = 0; q < 2; q++) {
        var sd = Math.floor(now / 55) + q * 13 + Math.floor(enh) * 7;
        if (prand(sd + 3) <= 0.45) { continue; }
        var x0 = cxw + (prand(sd) - 0.5) * sW * 0.5, y0 = cyw + (prand(sd + 1) - 0.5) * sH * 0.4;
        ctx.globalAlpha = 0.55 + 0.3 * prand(sd + 2);
        ctx.beginPath(); ctx.moveTo(x0, y0);
        var xx = x0, yy2 = y0;
        for (var k2 = 0; k2 < 4; k2++) {
          xx += (prand(sd + 10 + k2) - 0.5) * sW * 0.3;
          yy2 += (prand(sd + 20 + k2) - 0.5) * sH * 0.22;
          ctx.lineTo(xx, yy2);
        }
        ctx.stroke();
      }
      ctx.shadowBlur = 0;
    }
    if (enh >= 20) {
      var cg = ctx.createRadialGradient(px, footY - sH * 0.5, 4, px, footY - sH * 0.5, sH * 0.62);
      cg.addColorStop(0, 'rgba(255,236,160,' + (0.12 + 0.06 * Math.sin(t * 5)).toFixed(3) + ')');
      cg.addColorStop(0.6, 'rgba(251,191,36,0.06)'); cg.addColorStop(1, 'rgba(251,146,60,0)');
      ctx.globalAlpha = 1; ctx.fillStyle = cg; ctx.beginPath(); ctx.arc(px, footY - sH * 0.5, sH * 0.62, 0, 6.283); ctx.fill();
      ctx.strokeStyle = 'rgba(253,240,190,' + (0.5 + 0.3 * Math.sin(t * 4)).toFixed(3) + ')'; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.ellipse(px, footY - 2, sW * 0.42, sW * 0.12, 0, 0, 6.283); ctx.stroke();
      for (var a = 0; a < 6; a++) {
        var ang = t * 1.1 + a * Math.PI / 3;
        var r0 = sW * 0.44, r1 = sW * 0.54;
        ctx.globalAlpha = 0.5 + 0.3 * Math.sin(t * 6 + a);
        ctx.beginPath(); ctx.moveTo(px + Math.cos(ang) * r0, footY - 2 + Math.sin(ang) * r0 * 0.28);
        ctx.lineTo(px + Math.cos(ang) * r1, footY - 2 + Math.sin(ang) * r1 * 0.28); ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawGuardShield(ctx, px, footY, sW, sH, dir, now, gv) {
    var t = now * 0.001;
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    ctx.translate(px, footY - sH * 0.48);
    ctx.scale(dir, 1);
    ctx.rotate(-0.1);
    var r = sH * 0.36;
    var archs = [[-1.12, 1.12, r, 'rgba(147,197,253,0.9)', 3.4], [-0.96, 0.96, r * 0.84, 'rgba(224,242,254,0.95)', 1.8], [-1.24, 1.24, r * 1.16, 'rgba(96,165,250,0.55)', 1.5]];
    for (var i = 0; i < archs.length; i++) {
      ctx.globalAlpha = clamp(gv, 0, 1) * (0.38 + 0.18 * Math.sin(t * 9 + i));
      ctx.beginPath(); ctx.arc(0, 0, archs[i][2], archs[i][0], archs[i][1]);
      ctx.strokeStyle = archs[i][3]; ctx.lineWidth = archs[i][4]; ctx.lineCap = 'round';
      ctx.shadowColor = '#60a5fa'; ctx.shadowBlur = 14; ctx.stroke();
    }
    ctx.shadowBlur = 0;
    ctx.globalAlpha = clamp(gv, 0, 1) * 0.35;
    ctx.strokeStyle = 'rgba(191,219,254,0.9)'; ctx.lineWidth = 1;
    for (var j = 0; j < 3; j++) { hexPath(ctx, r * 0.32, (j - 1) * r * 0.42, r * 0.26, t * 0.5); ctx.stroke(); }
    ctx.restore();
  }

  /* ── [v1.9.0] 2.5D 수평 스트립 메시 변형 + poseBlend 렌더 엔진 ──
     · 18겹 수평 슬라이스(+1px 겹침 · DPR2 이음선 0) — 발은 지면에 고정, 허리/몸통/머리로 갈수록 굽힘·지연이 커진다
     · 호흡(가슴 sin(t*2.1) · 머리/깃발 +0.9rad 지연) · 바람/망토 2차 리플 · 속도 추종 follow-through 스프링
     · 임팩트 스쿼시&스트레치(체적 보존) · 피격 채찍 리코일 파동 · 포즈 블렌드(하드 컷 제거) + 스윙 모션 스미어 */
  var STRIP_N = 18;
  var STRIP_OVL = 1.0;

  function smooth01(a, b, x) {
    var u = clamp((x - a) / (b - a), 0, 1);
    return u * u * (3 - 2 * u);
  }

  function ensureFx(rg) {
    if (rg.fx) { return rg.fx; }
    rg.fx = {
      lag: 0, lagV: 0, bend: 0, bendV: 0, squash: 0, squashV: 0,
      recAmp: 0, recT0: -1e9, poseBlend: 0, atkOn: false,
      blendFrom: 0, blendT0: -1, blendDur: 1, blendKind: 'expo',
      whipT0: -1e9, atkKey: '', lastFlash: 0, lastCharge: 0, lastJump: 0,
      dustT: -1e9, skidT: -1e9, glintT: -1e9, prevSpd: 0, blendVel: 0, prevBlend: 0
    };
    rg._ym = new Float32Array(STRIP_N + 1);
    rg._dx = new Float32Array(STRIP_N);
    rg._ws = new Float32Array(STRIP_N);
    return rg.fx;
  }

  /* [v1.9.0] 프레임 물리 — 포즈 블렌드 상태 기계 + 감쇠 스프링(지연·굽힘·스쿼시) + 리코일/먼지/글린트 트리거 */
  function stepFighterFx(rg, p, now, dtMs, dir, jumpPx, k, px, footY, sW, sH, gy) {
    var fx = ensureFx(rg);
    var dt = clamp(dtMs / 1000, 0, 0.034);
    if (dt <= 0) { return fx; }
    var key0 = (rg.meta && rg.meta.sprite_key) || 'wanderer';
    var atkOn = (p.atk || 0) >= 0.5 && !!SPRITE_IMG[key0 + '_atk'];
    var pre = (p.charge || 0) > 0.05 ? 0.18 * clamp((p.charge || 0) / 0.85, 0, 1) : 0;
    var preB = atkOn ? 1 : pre;
    // ── 1) [v2.2.0] poseBlend 상태 기계: 발동 70ms 빠른 easeOut / 복귀 190ms easeInOutSine (하드 컷 0 · 이중 몸체 최소화) ──
    if (atkOn && !fx.atkOn) {
      fx.atkOn = true;
      fx.blendFrom = fx.poseBlend; fx.blendT0 = now; fx.blendDur = 70; fx.blendKind = 'out';
      fx.whipT0 = now; fx.atkKey = key0 + '_atk';
      // 발동 순간: 상체가 아주 살짝 뒤로 젖혔다가(마이크로 예비동작) 스윙 방향으로 채찍처럼 휘어진다
      fx.lagV -= 1.15; fx.bendV += 2.7; fx.squashV += 1.9;
    } else if (!atkOn && fx.atkOn) {
      fx.atkOn = false;
      fx.blendFrom = fx.poseBlend; fx.blendT0 = now; fx.blendDur = 190; fx.blendKind = 'sine';
      fx.squashV += 0.85;   // 복귀 후 가벼운 숨 고르기 오버슈트
    }
    if (fx.blendT0 >= 0) {
      var bu = clamp((now - fx.blendT0) / fx.blendDur, 0, 1);
      fx.poseBlend = lerp(fx.blendFrom, preB, ease(bu, fx.blendKind));
      if (bu >= 1) { fx.poseBlend = preB; fx.blendT0 = -1; }
    } else {
      fx.poseBlend += (preB - fx.poseBlend) * (1 - Math.exp(-dt * 12));
    }
    fx.blendVel = (fx.poseBlend - fx.prevBlend) / dt;
    fx.prevBlend = fx.poseBlend;

    // ── 2) 피격 리코일 파동 트리거 — 화이트 플래시가 솟는 순간 ──
    var fl = p.flash || 0;
    if (fl > 0.45 && fx.lastFlash <= 0.45) {
      fx.recAmp = 1; fx.recT0 = now;
      fx.bendV -= 2.5; fx.lagV -= 1.0; fx.squashV -= 2.1;
    }
    fx.lastFlash = fl;

    // ── 3) 착지 스쿼시 ──
    if (fx.lastJump > 10 && jumpPx <= 3) { fx.squashV -= 2.2; }
    fx.lastJump = jumpPx;

    // ── 4) 속도 추종 지연(follow-through & overlapping action) — 가속 중 뒤로 처지고 감속때 앞으로 넘어온다 ──
    var vxL = (rg.vx || 0) * dir;
    var lagTarget = clamp(-vxL * 0.0010, -0.26, 0.26);
    fx.lagV += ((lagTarget - fx.lag) * 78 - fx.lagV * 11.5) * dt;
    fx.lag += fx.lagV * dt;
    fx.lag = clamp(fx.lag, -0.42, 0.42);

    // ── 5) 몸통 굽힘(bend) 스프링 — 키프레임 기울기 의도를 곡선으로 추종, 휘두르기 임펄스에 오버슈트 ──
    var tiltIntent = (p.lean || 0) + (p.tilt || 0) + (p.rot || 0);
    var bendGoal = clamp(tiltIntent * 0.82, -0.30, 0.30);
    fx.bendV += ((bendGoal - fx.bend) * 108 - fx.bendV * 13) * dt;
    fx.bend += fx.bendV * dt;
    fx.bend = clamp(fx.bend, -0.5, 0.5);

    // ── 6) 임팩트 스쿼시 & 스트레치 스프링 (렌더에서 sx=1+k · sy=1/(1+k) 체적 보존) ──
    fx.squashV += ((-fx.squash) * 150 - fx.squashV * 15) * dt;
    fx.squash += fx.squashV * dt;
    fx.squash = clamp(fx.squash, -0.11, 0.11);

    // ── 7) 예비동작 정점 글린트 + 속도 연동 발밑 먼지/스키드 ──
    var ch = p.charge || 0;
    if (!fx.atkOn && ch > 0.78 && fx.lastCharge <= 0.78 && now - fx.glintT > 420) {
      addGlint(px + dir * sW * 0.44, footY - sH * 0.66, '#fff7d6', 300, 22);
      fx.glintT = now;
    }
    fx.lastCharge = ch;
    var spd = Math.abs(rg.vx || 0);
    var grounded = jumpPx < 8 * k;
    if (grounded && spd > 260 && now - fx.dustT > 85) {
      addDustAt(px - dir * 5 * k, gy + 1, 2, -(rg.vx >= 0 ? 1 : -1) * 0.7, 0.55 + Math.min(0.7, spd * 0.00035));
      fx.dustT = now;
    }
    if (fx.prevSpd > 420 && spd < fx.prevSpd * 0.45 && grounded && now - fx.skidT > 160) {
      addDustAt(px, gy + 1, 4, dir * 0.5, 0.9);
      fx.skidT = now; fx.squashV -= 0.8;
    }
    fx.prevSpd = spd;
    return fx;
  }

  /* [v1.9.0] 스트립별 변형 프로파일 계산 — h∈[0=발, 1=머리/깃발] */
  function buildDeform(rg, p, now) {
    var fx = ensureFx(rg);
    var t = now * 0.001, ph = rg.emPhase;
    var brC = Math.sin(t * 2.1 + ph);          // 가슴 호흡
    var brH = Math.sin(t * 2.1 + ph + 0.9);    // 머리·깃발은 +0.9rad 늦게 따라온다
    var swA = Math.sin(t * 1.65 + ph * 1.3);
    var swB = Math.sin(t * 2.75 + ph * 0.7);
    var swC = Math.sin(t * 3.9 + ph * 1.9);
    var recAge = (now - fx.recT0) / 1000;
    var rec = (recAge >= 0 && recAge < 0.7) ? fx.recAmp * Math.exp(-recAge * 6.5) : 0;
    var ym = rg._ym, dxa = rg._dx, wsa = rg._ws, N = STRIP_N;
    var riseK = 0.0072 * brC;
    for (var b = 0; b <= N; b++) {
      var hb = b / N;
      var ramp = smooth01(0.38, 0.74, hb);
      ym[b] = hb + riseK * ramp + 0.0012 * brH * hb * hb;   // 가슴·상체가 살짝 솟는다 (발 h=0 고정)
    }
    for (var i = 0; i < N; i++) {
      var hc = (i + 0.5) / N;
      var plant = smooth01(0.04, 0.26, hc);   // h=0 발은 0 — 지면에 붙박이
      var wChest = Math.exp(-Math.pow((hc - 0.66) / 0.17, 2));
      var wHead = Math.exp(-Math.pow((hc - 0.93) / 0.09, 2));
      var wPlume = hc > 0.78 ? Math.pow((hc - 0.78) / 0.22, 1.5) : 0;
      wsa[i] = 1 + 0.027 * brC * wChest + 0.011 * brH * wHead;
      var upper = hc > 0.42 ? Math.pow((hc - 0.42) / 0.58, 1.5) : 0;
      var ripple = upper * (0.010 * swA + 0.006 * swB * Math.sin(hc * 5.2 + ph) + 0.004 * swC);
      var plume = wPlume * 0.018 * Math.sin(t * 2.4 + ph + 0.9 + hc * 2.2);
      var lagD = fx.lag * Math.pow(hc, 1.35);      // 엉덩이는 적게, 상체·머리는 크게 지연
      var bendD = fx.bend * Math.pow(hc, 1.55);    // 몸통 굽힘 곡선 (허리 < 가슴 < 어깨)
      var recD = 0;
      if (rec > 0.01) {
        var env = Math.exp(-Math.pow((hc - 0.62) / 0.34, 2));   // 가슴(h≈0.6)에서 시작해 머리로 번지는 채찍 파동
        recD = -rec * 0.15 * Math.sin(recAge * 34 - hc * 5.0) * env;
      }
      dxa[i] = plant * (lagD + bendD + recD) + ripple + plume;
    }
    return { ym: ym, dx: dxa, ws: wsa };
  }

  /* [v1.9.0] 18겹 수평 스트립 렌더 — 1px 겹침으로 DPR2 이음선 제거 */
  function drawStripBody(ctx, img, ax, sW, sH, def, overlap) {
    if (!img) { return; }
    var srcW = img.naturalWidth || img.width, srcH = img.naturalHeight || img.height;
    if (!srcW || !srcH) { return; }
    var N = STRIP_N, ym = def.ym, dxa = def.dx, wsa = def.ws;
    var srcOvl = srcH * (overlap / Math.max(1, sH));
    for (var i = 0; i < N; i++) {
      var h0 = i / N, h1 = (i + 1) / N;
      var yb = -sH * ym[i], yt = -sH * ym[i + 1];
      var bh = yb - yt;
      if (bh <= 0.01) { continue; }
      var sy0 = srcH * (1 - h1), sy1 = srcH * (1 - h0);
      var ext = Math.min(srcOvl, srcH - sy1);
      var srcHH = (sy1 - sy0) + ext;
      var dstH = bh * (srcHH / (sy1 - sy0));
      var wS = wsa[i];
      ctx.drawImage(img, 0, sy0, srcW, srcHH, -ax * sW * wS + dxa[i] * sW, yt, sW * wS, dstH);
    }
  }

  /* [v1.9.0] 스윙 모션 스미어 — 발동 순간 스윙 벡터 뒤로 밀려나는 3겹 잔상 + 가로 블러 잔광 */
  function drawPoseSmear(ctx, rg, now, imgAtk, ax, sW, sH) {
    var fx = rg.fx;
    if (!fx || !imgAtk) { return; }
    var age = now - fx.whipT0;
    if (age < 0 || age > 190) { return; }
    var kk = Math.exp(-age / 105);
    if (kk < 0.05) { return; }
    var tint = spriteTint(fx.atkKey, '#ffe9c4') || imgAtk;
    var dirK = fx.blendVel >= 0 ? 1 : -1;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var s = 1; s <= 3; s++) {
      var off = -dirK * s * (6 + 10 * kk);
      var stx = 1 + 0.085 * s;
      ctx.globalAlpha = clamp(0.30 * kk / (0.65 + s * 0.62), 0, 1);
      ctx.save();
      ctx.translate(off, 0);
      ctx.scale(stx, 1);
      ctx.drawImage(tint, -ax * sW, -sH, sW, sH);
      ctx.restore();
    }
    var gw = sW * 1.25, gy = -sH * 0.58, ghh = sH * 0.42;
    var lg = ctx.createLinearGradient(-gw, 0, gw, 0);
    lg.addColorStop(0, 'rgba(255,238,196,0)');
    lg.addColorStop(0.5, 'rgba(255,244,214,' + (0.16 * kk).toFixed(3) + ')');
    lg.addColorStop(1, 'rgba(255,238,196,0)');
    ctx.globalAlpha = 1; ctx.fillStyle = lg;
    ctx.fillRect(-gw, gy, gw * 2, ghh);
    ctx.restore();
  }

  /* ── [v1.8.3] 원화 스프라이트 파이터 렌더 (v1.9.0: 스트립 변형 · poseBlend · 높이 추적 그림자) ── */
  function drawFighterSprite(ctx, side, now, w, h) {
    var rg = RIG[side], meta = rg.meta;
    if (!meta) { return; }
    var G = geom(w, h), k = G.k;
    var p = poseAt(rg, now);
    var dir = side === 'L' ? 1 : -1;
    var key = meta.sprite_key || 'wanderer';
    var atkKey = key + '_atk';
    var imgIdle = SPRITE_IMG[key] || null;
    var imgAtk = SPRITE_IMG[atkKey] || null;
    var fx = ensureFx(rg);
    var aspectIdle = imgIdle ? (imgIdle.naturalWidth / imgIdle.naturalHeight) : 0.78;
    var aspectAtk = imgAtk ? (imgAtk.naturalWidth / imgAtk.naturalHeight) : aspectIdle;
    var atkScaleMeta = (meta.sprite_atk_scale != null && meta.sprite_atk_scale > 0) ? Number(meta.sprite_atk_scale) : 1;
    var axIdle = (meta.sprite_ax != null && meta.sprite_ax > 0) ? Number(meta.sprite_ax) : 0.45;
    var axAtk = (meta.sprite_atk_ax != null && meta.sprite_atk_ax > 0) ? Number(meta.sprite_atk_ax) : 0.45;
    var baseH = G.h * SPRITE_SCALE * (p.scale || 1);
    var sHIdle = baseH, sWIdle = sHIdle * aspectIdle;
    var sHAtk = baseH * atkScaleMeta, sWAtk = sHAtk * aspectAtk;
    var blend = imgAtk ? clamp(fx.poseBlend, 0, 1) : 0;   // [v1.9.0] idle ↔ atk 크로스페이드 0..1
    var sH = lerp(sHIdle, sHAtk, blend);
    var sW = lerp(sWIdle, sWAtk, blend);
    var ax = lerp(axIdle, axAtk, blend);
    var maxW = Math.max(sWIdle, sWAtk);
    var fxFreeX = rg.freeXUntil && rg.freeXUntil > now;
    var padX = fxFreeX ? 10 : maxW * 0.28;
    var px = clamp(p.x * w, padX, w - padX);
    var crouch = clamp(p.crouch, 0, 1.3), kneel = clamp(p.kneel, 0, 1);
    var sx = (1 + 0.145 * crouch) / (1 + 0.06 * crouch);
    var sy = 1 - 0.215 * crouch - 0.11 * kneel;
    var jumpPx = p.jump * k;
    if (now < rg.tremorUntil) {
      px += Math.sin(now * 0.29) * rg.tremorAmp * k * 0.9;
    }
    var footY = G.groundY - jumpPx + 4 * k * crouch + 3 * k * kneel;
    // [v1.8.5] 몸통 기울기 상한 — 큰 휘두르기에서도 전사가 옆으로 눕지 않게 lean+tilt+rot 합을 ±0.32 rad(약 18°)로 제한
    // (회피 구르기 360° 스핀 |합|>1.4 는 그대로 허용)
    var tiltSum = p.lean + p.tilt + p.rot;
    var tiltAbs = Math.abs(tiltSum);
    if (tiltAbs <= 1.4) { tiltAbs = Math.min(tiltAbs, 0.32); }
    var rot = tiltAbs * (tiltSum < 0 ? -1 : 1) * dir;
    // [v1.8.3] 이동 속도 추정 — 대시 중 그림자가 가로로 늘어나고, 도약 중에는 작아지고 옅어진다
    var dtMs = now - (rg.lastT == null ? now : rg.lastT);
    if (rg.lastPx != null && dtMs > 0 && dtMs < 90) {
      var vx = (px - rg.lastPx) / dtMs * 1000;
      rg.vx = (rg.vx || 0) * 0.7 + vx * 0.3;
    } else { rg.vx = (rg.vx || 0) * 0.6; }
    rg.lastPx = px; rg.lastT = now;
    // [v1.9.0] 애니메이션 물리 스텝 · 스트립 변형 프로파일 · 체적 보존 스쿼시&스트레치
    stepFighterFx(rg, p, now, dtMs, dir, jumpPx, k, px, footY, sW, sH, G.groundY);
    var def = buildDeform(rg, p, now);
    var sq = fx.squash;
    var sxAll = sx * (1 + sq), syAll = sy / (1 + sq);
    rg.px = px; rg.py = footY; rg.sH = sH; rg.sW = sW; rg.ax = ax; rg.dir = dir;
    rg.cx = px + dir * sW * 0.12; rg.cy = footY - sH * 0.52;
    var grade = meta.general_grade || '';
    var gcol = GRADE_AURA[grade] || ['#94a3b8', '#cbd5e1'];
    var wcol = WCOL[meta.weapon_base] || meta.color || '#94a3b8';
    var enh = Number(meta.enhance_level || 0);
    var isT2 = !!meta.is_t2;
    var t = now * 0.001;
    var dead = rg.result === 'lose' || p.desat > 0.4;
    var jumpK = 1 / (1 + jumpPx / (44 * k));
    var stretch = 1 + clamp(Math.abs(rg.vx || 0) * 0.002, 0, 0.6);
    var imgKey = blend >= 0.5 ? atkKey : key;

    // 1) 접지 그림자 — 높이(도약)·속도(대시) 추적
    ctx.save();
    var shR = sW * 0.4 * stretch, shY = G.groundY + 4 * k;
    var sg = ctx.createRadialGradient(px, shY, 0, px, shY, shR);
    sg.addColorStop(0, 'rgba(0,0,0,' + (0.72 * jumpK).toFixed(3) + ')');
    sg.addColorStop(0.55, 'rgba(0,0,0,' + (0.34 * jumpK).toFixed(3) + ')');
    sg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = sg;
    ctx.beginPath(); ctx.ellipse(px, shY, shR, shR * 0.26 * (0.72 + 0.28 * jumpK), 0, 0, 6.283); ctx.fill();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.32 * jumpK;
    var bg3 = ctx.createRadialGradient(px, shY, 0, px, shY, shR * 0.7);
    bg3.addColorStop(0, hexA(wcol, 0.5)); bg3.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = bg3; ctx.beginPath(); ctx.ellipse(px, shY, shR * 0.7, shR * 0.17, 0, 0, 6.283); ctx.fill();
    ctx.restore();

    // 2) 등급 오라 링 + 어깨 뒤 림 헤일로
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var auraK = clamp(0.12 + (p.aura || 0) * 0.34 + (dead ? -0.2 : 0), 0, 0.62);
    var hy = footY - sH * 0.52;
    var hg = ctx.createRadialGradient(px, hy, sH * 0.04, px, hy, sH * 0.62);
    hg.addColorStop(0, hexA(gcol[0], (0.36 * auraK).toFixed(3)));
    hg.addColorStop(0.55, hexA(gcol[1], (0.16 * auraK).toFixed(3)));
    hg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(px, hy, sH * 0.62, 0, 6.283); ctx.fill();
    var ringPulse = 0.7 + 0.3 * Math.sin(t * 2.6 + rg.emPhase);
    ctx.globalAlpha = clamp(auraK * 1.5 * ringPulse, 0, 1);
    ctx.strokeStyle = gcol[0]; ctx.lineWidth = Math.max(1.6, 2.2 * k); ctx.shadowColor = gcol[0]; ctx.shadowBlur = 10;
    ctx.beginPath(); ctx.ellipse(px, G.groundY + 2 * k, sW * 0.32 * ringPulse * (0.85 + 0.15 * jumpK), sW * 0.085 * (0.85 + 0.15 * jumpK), 0, 0, 6.283); ctx.stroke();
    ctx.globalAlpha = clamp(auraK * 0.9 * ringPulse, 0, 1); ctx.strokeStyle = gcol[1]; ctx.lineWidth = 1.2; ctx.shadowBlur = 0;
    ctx.beginPath(); ctx.ellipse(px, G.groundY + 2 * k, sW * 0.24, sW * 0.064, 0, 0, 6.283); ctx.stroke();
    ctx.restore();

    // 3) 예고 오라 (뒤) · 4) 차지 오라 · 5) 잔상
    drawCueAura(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, gcol, k);
    drawChargeAura(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, gcol, k);
    drawGhosts(ctx, rg, now, p, wcol);

    // 6) 본체 스프라이트 — [v1.9.0] 18겹 스트립 메시 변형 + poseBlend 크로스페이드 + 스윙 스미어
    ctx.save();
    ctx.translate(px, footY);
    ctx.rotate(rot);
    if (p.skew) { ctx.transform(1, 0, -p.skew, 1, 0, 0); }
    ctx.scale(dir * sxAll, syAll);
    if (p.desat > 0.05 && HAS_FILTER) {
      ctx.filter = 'saturate(' + (1 - 0.82 * clamp(p.desat, 0, 1)).toFixed(2) + ') brightness(' + (1 - 0.36 * clamp(p.desat, 0, 1)).toFixed(2) + ')';
    }
    if (imgIdle || imgAtk) {
      var pa = clamp(p.alpha == null ? 1 : p.alpha, 0, 1);
      if (blend > 0.02 && imgAtk) { drawPoseSmear(ctx, rg, now, imgAtk, axAtk, sWAtk, sHAtk); }
      // [v2.2.0] idle → atk 크로스페이드: 겹침 구간(0.25~0.60)을 좁혀 이중 몸체 고스팅 제거
      var aIdleK = clamp((0.60 - blend) / 0.35, 0, 1);
      var aAtkK = clamp((blend - 0.25) / 0.35, 0, 1);
      if (imgIdle && aIdleK > 0.001) {
        ctx.globalAlpha = pa * aIdleK;
        drawStripBody(ctx, imgIdle, axIdle, sWIdle, sHIdle, def, STRIP_OVL);
      }
      if (imgAtk && aAtkK > 0.001) {
        ctx.globalAlpha = pa * aAtkK;
        drawStripBody(ctx, imgAtk, axAtk, sWAtk, sHAtk, def, STRIP_OVL);
      }
      ctx.globalAlpha = 1;
    } else {
      ctx.fillStyle = hexA(wcol, 0.5);
      ctx.beginPath(); ctx.ellipse(0, -sH * 0.5, sW * 0.28, sH * 0.44, 0, 0, 6.283); ctx.fill();
    }
    ctx.restore();

    // 7) 피격 화이트/골드 실루엣 플래시 (같은 스트립 변형으로 정렬)
    var fl = Math.max(p.flash || 0, now < rg.flashUntil ? 0.72 : 0);
    if (fl > 0.03) {
      var tint = spriteTint(imgKey, fl > 0.7 ? '#fff6d8' : '#ffd27a');
      if (tint) {
        ctx.save(); ctx.globalCompositeOperation = 'lighter';
        ctx.globalAlpha = clamp(fl, 0, 1) * 0.46;
        ctx.translate(px, footY); ctx.rotate(rot); ctx.scale(dir * sxAll, syAll);
        if (blend >= 0.5 && imgAtk) { drawStripBody(ctx, tint, axAtk, sWAtk, sHAtk, def, STRIP_OVL); }
        else if (imgIdle) { drawStripBody(ctx, tint, axIdle, sWIdle, sHIdle, def, STRIP_OVL); }
        ctx.restore();
      }
    }

    // 8) 무기 강화 오라 · 9) 방비 실드 아크
    drawWeaponAuraFx(ctx, rg, p, px, footY, sW, sH, now, dir, wcol, enh, isT2);
    if (p.guard > 0.03) { drawGuardShield(ctx, px, footY, sW, sH, dir, now, p.guard); }

    // 10) 잔상용 궤적 기록
    rg.trail.push({ t: now, px: px, footY: footY, rot: rot, sx: sxAll, sy: syAll, dir: dir, sH: sH, sW: sW, ax: ax, key: imgKey });
    while (rg.trail.length && now - rg.trail[0].t > 340) { rg.trail.shift(); }
    if (rg.trail.length > 44) { rg.trail.splice(0, rg.trail.length - 44); }
  }

  function drawDuelScene(ctx, w, h, now, t) {
    if (!ARENA_BG.cv || ARENA_BG.w !== w || ARENA_BG.h !== h || ARENA_BG.stage !== ARENA_STAGE.key) {
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      ARENA_BG.stage = ARENA_STAGE.key;
      ARENA_BG.cv = buildArenaBg(w, h, dpr); ARENA_BG.w = w; ARENA_BG.h = h; ARENA_BG.dpr = dpr;
    }
    // [v1.8.4] 카메라 줌 펀치 — 임팩트 순간 1.0 → 1.07~1.09 배로 밀었다가 되돌아온다 (캔버스만, HUD 무관)
    var zf = 1, zx = w * 0.5, zy = h * 0.55;
    if (VFX.zoom) {
      var zel = (now - VFX.zoom.t0) / VFX.zoom.dur;
      if (zel >= 1 || zel < 0) { VFX.zoom = null; }
      else {
        zf = 1 + VFX.zoom.amp * Math.sin(Math.PI * Math.pow(clamp(zel, 0, 1), 0.65));
        zx = clamp(VFX.zoom.x, 0.2, 0.8) * w; zy = clamp(VFX.zoom.y, 0.2, 0.85) * h;
      }
    }
    ctx.save();
    if (zf > 1.0005) { ctx.translate(zx, zy); ctx.scale(zf, zf); ctx.translate(-zx, -zy); }
    ctx.drawImage(ARENA_BG.cv, 0, 0, w, h);
    drawArenaAtmos(ctx, w, h, t);
    drawEffectsBack(ctx, w, h, t);
    var hasL = !!RIG.L.meta, hasR = !!RIG.R.meta;
    var ft = t;   // 히트스톱(freeze) 시 파이터·잔상·이펙트가 함께 멈춘다
    if (hasL && hasR) {
      var lFirst = RIG.L.px <= RIG.R.px;
      var lFrontZ = (RIG.L._zFrontUntil || 0) > t, rFrontZ = (RIG.R._zFrontUntil || 0) > t;
      if (lFrontZ && !rFrontZ) { lFirst = false; }
      else if (rFrontZ && !lFrontZ) { lFirst = true; }
      if (lFirst) { drawFighterSprite(ctx, 'L', ft, w, h); drawFighterSprite(ctx, 'R', ft, w, h); }
      else { drawFighterSprite(ctx, 'R', ft, w, h); drawFighterSprite(ctx, 'L', ft, w, h); }
    } else if (hasL) { drawFighterSprite(ctx, 'L', ft, w, h); }
    else if (hasR) { drawFighterSprite(ctx, 'R', ft, w, h); }
    drawEffects(ctx, w, h, t);
    drawArenaFore(ctx, w, h, t);
    ctx.restore();
  }

  var lastT = performance.now();
  function loop(now) {
    requestAnimationFrame(loop);
    var t = now < VFX.stopUntil ? VFX.frozenAt : now;
    if (now >= VFX.stopUntil) { VFX.frozenAt = now; }
    var cv = duelCv;
    var ctx = duelCtx;
    if (!cv || !ctx) { return; }
    var secId = 'sec' + (S.tab === 'rank' ? 'Rank' : 'Duel');
    var sec = $(secId);
    if (sec && sec.classList.contains('hidden')) { return; }
    var dim = fit(cv);
    ctx.setTransform(dim.dpr, 0, 0, dim.dpr, 0, 0);
    ctx.clearRect(0, 0, dim.w, dim.h);
    if (S.tab === 'duel') {
      drawDuelScene(ctx, dim.w, dim.h, now, t);
    }
    var st = duelCv;
    if (now < VFX.shakeEnd && VFX.shake > 0.3) {
      var k = (VFX.shakeEnd - now) / 320;
      st.style.transform = 'translate(' + (Math.sin(now * 0.09) * VFX.shake * k).toFixed(1) + 'px,' + (Math.cos(now * 0.13) * VFX.shake * 0.6 * k).toFixed(1) + 'px)';
    } else if (st.style.transform) { st.style.transform = ''; VFX.shake = 0; }
    lastT = t;
  }

  /* ══════════ API & 상태 ══════════ */
  function api(path, body) {
    body = body || {};
    return fetch(path, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': S.csrf },
      body: JSON.stringify(Object.assign({ csrf: S.csrf }, body))
    }).then(function (r) {
      if (r.status === 401) { location.reload(); return { ok: false, error: 'login_required' }; }
      return r.json().catch(function () { return { ok: false, error: 'bad_json' }; });
    }).catch(function () { return { ok: false, error: 'network' }; });
  }
  function loadState() {
    return fetch('/전장/state', { credentials: 'same-origin' })
      .then(function (r) { if (r.status === 401) { location.reload(); return null; } return r.json(); })
      .then(function (d) {
        if (d && d.ok && d.state) {
          S.csrf = d.csrf || d.state.csrf || S.csrf;
          S.base = d.state;
          if (!PVP.code) { S.state = d.state; renderAll(); }
          else { if (PVP.duel) { S.base.duel = PVP.duel; } S.state = S.base; renderHeader(); renderPvp(); }
        }
        return d;
      });
  }

  /* ══════════ [v1.8.2] 스프라이트 리그 메타 동기화 ══════════ */
  function X(u) {
    var G = geom(Wpx(), Hpx());
    return clamp(0.5 + u * G.k / G.w, 0.06, 0.94);
  }
  function Wpx() { return $('duelStage').clientWidth || 370; }
  function Hpx() { return $('duelStage').clientHeight || 410; }

  function applyRigMeta(side, meta, result) {
    var rg = RIG[side];
    if (!meta) {
      if (rg.meta) { rg.meta = null; rg.sig = ''; clearScript(rg); rg.trail.length = 0; }
      rg.result = ''; rg.cue = '';
      return;
    }
    var sig = [meta.general_name, meta.general_grade, meta.faction, meta.weapon_base, meta.is_t2 ? 1 : 0, meta.enhance_level, meta.name, meta.sprite_key].join('|');
    if (rg.sig !== sig) {
      rg.sig = sig; rg.meta = meta; clearScript(rg); rg.idle = null; rg.trail.length = 0; rg.fx = null; rg.freeXUntil = 0; rg._zFrontUntil = 0;
    }
    rg.meta = meta;
    rg.home = X(side === 'L' ? -HOME_U : HOME_U);
    if (!rg.px) { rg.px = rg.home * Wpx(); }
    rg.result = result || '';
    rg.cue = meta.cue_kind || '';
  }
  function syncRigs() {
    var st = S.state; if (!st) { return; }
    var d = st.duel || {};
    var leftMeta = (d.fighters && d.fighters.left) ? d.fighters.left : ((st.me && st.me.rig) ? st.me.rig : null);
    var rightMeta = (d.opp_name && d.fighters && d.fighters.right) ? d.fighters.right : null;
    var lRes = '', rRes = '';
    if (d.finished) {
      if (d.result === 'win') { lRes = 'win'; rRes = 'lose'; }
      else if (d.result === 'lose') { lRes = 'lose'; rRes = 'win'; }
      else if (d.result === 'forfeit') { lRes = 'bow'; rRes = 'win'; }
    }
    applyRigMeta('L', leftMeta, lRes);
    applyRigMeta('R', rightMeta, rRes);
    applyStageFromState(st);
    if (leftMeta && leftMeta.sprite_key) { ensureFighterSprites(leftMeta.sprite_key); }
    if (rightMeta && rightMeta.sprite_key) { ensureFighterSprites(rightMeta.sprite_key); }
    paintPortraits();
  }
  /* ── [v2.2.0] HUD 초상화 썸네일 — 각 전투원 원화의 머리 부분을 크롭해 그린다 ── */
  var PORTRAIT_INFO = {};
  function portraitInfo(key, img) {
    /* [v2.4.0] 얼굴 포커스 맵(SPRITE_PORTRAIT_POS) 우선 — 관우·여포 등 무기 날이 아니라 얼굴 중심을 크롭한다 */
    if (PORTRAIT_INFO[key]) { return PORTRAIT_INFO[key]; }
    var info = { cx: 0.5, cy: 0.2 };
    var pp = (typeof SPRITE_PORTRAIT_POS !== 'undefined' && SPRITE_PORTRAIT_POS[key]) ? SPRITE_PORTRAIT_POS[key] : null;
    if (pp) { info = { cx: pp[0], cy: pp[1] }; }
    PORTRAIT_INFO[key] = info;
    return info;
  }
  function paintPortrait(side, key) {
    var cv = $(side === 'L' ? 'lPortrait' : 'rPortrait');
    if (!cv) { return; }
    var ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    var g = ctx.createRadialGradient(W * 0.5, H * 0.34, 2, W * 0.5, H * 0.55, W * 0.78);
    if (side === 'L') { g.addColorStop(0, 'rgba(72,144,204,.58)'); g.addColorStop(1, 'rgba(8,14,30,.96)'); }
    else { g.addColorStop(0, 'rgba(206,74,62,.58)'); g.addColorStop(1, 'rgba(26,8,10,.96)'); }
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    var img = key ? SPRITE_IMG[key] : null;
    if (!img || !img.naturalWidth) { return; }
    var iw = img.naturalWidth, ih = img.naturalHeight;
    var info = portraitInfo(key, img);
    var half = 0.105 * ih;
    var sx = clamp(info.cx * iw - half, 0, Math.max(0, iw - half * 2));
    var sy = clamp(info.cy * ih - half, 0, Math.max(0, ih - half * 2));
    try { ctx.drawImage(img, sx, sy, half * 2, half * 2, 0, 0, W, H); } catch (e) {}
  }
  function paintPortraits() {
    paintPortrait('L', (RIG.L && RIG.L.meta) ? RIG.L.meta.sprite_key : '');
    paintPortrait('R', (RIG.R && RIG.R.meta) ? RIG.R.meta.sprite_key : '');
  }
  function paintPortraitFor(key) {
    ['L', 'R'].forEach(function (sd) {
      var m = RIG[sd] && RIG[sd].meta;
      if (m && m.sprite_key === key) { paintPortrait(sd, key); }
    });
  }
  function resetRigsForNewDuel() {
    ['L', 'R'].forEach(function (sd) {
      var rg = RIG[sd];
      clearScript(rg); rg.idle = null; rg.trail.length = 0; rg.result = ''; rg.cue = ''; rg.tremorUntil = 0; rg.flashUntil = 0; rg.fx = null; rg.vx = 0;
      rg.freeXUntil = 0; rg._zFrontUntil = 0; rg.ghostExtra = 0;
    });
  }

  /* ══════════ 상단/공통 렌더 ══════════ */
  function renderHeader() {
    var me = S.state.me, w = me.weapon;
    var rb = me.rank_badge || null;
    var rankChip = '';
    if (rb && rb.placed) {
      var tt = rb.tier || {};
      rankChip = '<span class="chip rankChipStrong" title="장수 관직 Elo 순위 — 유저 대결만 반영">' + esc(tt.icon || '') + ' ' + esc(tt.title || '') + ' · <b>' + Number(rb.rating || 0).toLocaleString() + '</b>점</span>';
    } else {
      rankChip = '<span class="chip" title="첫 유저 대결에서 1,000점으로 배치됩니다">⚔️ 미배치 · 첫 대결 1,000점</span>';
    }
    $('meLine').innerHTML =
      '<span class="chip">👤 <b>' + esc(me.name) + '</b> [' + esc(me.faction) + ']</span>' +
      '<span class="chip">💰 <b>' + esc(fmtWon(me.gold)) + '</b></span>' +
      '<span class="chip">🌾 <b>' + me.food + '</b>석</span>' +
      '<span class="chip">🛡️ 파방 <b>' + me.protect_tickets + '</b>장</span>' +
      '<span class="chip">🎫 소환권 <b>' + me.general_tickets + '</b>장</span>' +
      '<span class="chip" title="유저 간 대결 — 관직 Elo 반영">⚔️ 유저 대결 <b>' + me.duel_remaining + '</b>/' + me.duel_limit + '</span>' +
      '<span class="chip" title="연습 수련 — 관직·시즌 랭킹 제외">🪵 연습 수련 <b>' + me.duel_ai_remaining + '</b>/' + me.duel_ai_limit + '</span>' +
      rankChip;
    var sb = $('bSummon');
    if (sb) {
      if (me.general_tickets > 0) { sb.classList.remove('hidden'); sb.textContent = '👑 장군 소환 (' + me.general_tickets + '장)'; }
      else { sb.classList.add('hidden'); }
    }
    var ws = me.weapon;
    $('wsLine').innerHTML = '🗡️ <b>' + esc(ws.name) + ' +' + ws.enhance + '강 (' + ws.tier + '티어)</b> — 무기 스킬 <b style="color:' + esc(ws.color) + '">' + esc(ws.skill_name) + '</b> ' + esc(ws.scale_label) + (ws.resonance ? ' ⭐공명' : '') + ' · ' + esc(ws.desc) +
      (me.general ? ' · 👑 대표 장군 <b>' + esc(me.general.name) + '</b> — 전투력 +' + Number(me.general.power || 0).toLocaleString() + ' (병력 +' + (me.general.troop_equiv || 0) + '명 체감!)' : ' · 👑 대표 장군 없음 (무명 도객 — 무기 스킬로만 싸웁니다)');
  }
  function orbHtml(n, max) {
    var h = '';
    for (var i = 0; i < max; i++) { h += '<span class="qi' + (i < n ? ' on' : '') + (n >= max ? ' full' : '') + '"></span>'; }
    return h;
  }
  function setHp(side, hp, max) {
    var pct = clamp(hp / Math.max(1, max) * 100, 0, 100);
    $(side + 'Fill').style.width = pct + '%';
    $(side + 'Trail').style.width = pct + '%';
    $(side + 'Hp').textContent = 'HP ' + Number(hp).toLocaleString() + ' / ' + Number(max).toLocaleString() + ' (' + Math.round(pct) + '%)';
  }
  function renderDuel() {
    var me = S.state.me, d = S.state.duel || {};
    var active = !!d.active;
    var hasSession = !!d.opp_name;
    $('duelPicker').classList.toggle('hidden', active);
    $('duelControls').classList.toggle('hidden', !active);
    $('duelEnd').classList.toggle('hidden', active || !hasSession || !d.finished);
    $('bUlt').disabled = !active || (d.my_qi || 0) < 3;
    $('bUlt').classList.toggle('ready', active && (d.my_qi || 0) >= 3);
    if (!active) {
      var th = '';
      (S.state.tiers || []).forEach(function (t) {
        if (S.state.duel_rewards_enabled === false) {
          th += '<div class="tierCard"><div><b>천하비무 ' + esc(t.key) + '</b> — ' + esc(t.name) +
            '<small>' + esc(t.desc) + ' · ' + esc(S.state.duel_no_reward_text || '보상 없음 (업데이트 준비 중)') + ' · XP ' + t.win_xp +
            ' · 연습 수련(시즌 점수 제외)</small></div>' +
            '<button data-tier="' + esc(t.key) + '">도전</button></div>';
          return;
        }
        th += '<div class="tierCard"><div><b>천하비무 ' + esc(t.key) + '</b> — ' + esc(t.name) +
          '<small>' + esc(t.desc) + ' · 승리 ' + esc(fmtWon(t.win_gold)) + ' + XP ' + t.win_xp + (t.win_ticket ? ' + 파방 1장(첫 승) + ' + (t.boss_ticket_rate || 35) + '% 추가 (하루 최대 ' + (t.boss_ticket_cap || 3) + '장)' : '') +
          ' · 패배 ' + esc(fmtWon(t.lose_gold)) + ' · 연습 수련(시즌 점수 제외)</small></div>' +
          '<button data-tier="' + esc(t.key) + '">도전</button></div>';
      });
      $('tierList').innerHTML = th;
      var ph = '';
      (S.state.players || []).forEach(function (p) {
        var rk = p.placed ? ('<span class="pcRank" style="color:' + esc(p.tier_color || '#94a3b8') + '">' + esc(p.tier_icon || '') + ' ' + esc(p.tier_title || '') + ' ' + Number(p.rating || 0).toLocaleString() + '</span>') : '<span class="pcRank" style="color:#94a3b8">미배치</span>';
        var uh = p.upset_hint ? '<span class="pcUpset">' + esc(p.upset_hint) + '</span>' : '';
        ph += '<span class="pChip" data-opp="' + esc(p.name) + '">' + esc(p.name) + ' <small>' + esc(p.general) + '</small>' + rk + uh + '</span>';
      });
      $('pList').innerHTML = ph || '<span class="mini">다른 주군이 없습니다.</span>';
    }
    var myLabel = d.my_label || (me.general ? ('[' + me.general.grade + '] ' + me.general.name) : '무명 도객');
    var myName = d.my_name || me.name;
    var myWeapon = (d.my_weapon || me.weapon.name) + ' +' + (d.my_enhance != null ? d.my_enhance : me.weapon.enhance) + '강';
    var myWsLabel = d.my_ws_label || (me.weapon.skill_name + ' ' + me.weapon.scale_label);
    var mySkill = d.my_skill || (me.general ? me.general.skill : '');
    $('lName').textContent = myName;
    $('lGen').textContent = myLabel.replace(/ Lv\\.[0-9]+/, '').replace(' ⭐공명', ' ⭐');
    $('lGen').style.color = (me.general && me.general.color) || '#86efac';
    $('lGen').title = myLabel;
    $('lWeapon').textContent = myWeapon + (me.weapon.is_t2 ? ' · 2T' : '');
    $('lSkill').textContent = '🗡 ' + (me.weapon.skill_name || '') + (me.weapon.badge ? ' [' + me.weapon.badge + ']' : '') + (mySkill ? ' · 👑 ' + mySkill : '');
    $('lWeapon').title = myWeapon + (me.weapon.resonance ? ' ⭐공명' : ''); $('lSkill').title = myWsLabel + (mySkill ? ' · ' + mySkill : '');
    $('lSkill').style.color = (d.my_ws_color || me.weapon.color || '#93c5fd');
    if (hasSession) {
      $('rName').textContent = d.opp_name || '적장';
      $('rGen').textContent = (d.opp_label || '무명 도객').replace(/ Lv\\.[0-9]+/, '').replace(' ⭐공명', ' ⭐');
      $('rGen').style.color = d.enemy_color || '#fca5a5';
      $('rGen').title = d.opp_label || '';
      $('rWeapon').textContent = (d.enemy_weapon || '') + ' +' + (d.enemy_enhance || 0) + '강' + (d.fighters && d.fighters.right && d.fighters.right.is_t2 ? ' · 2T' : '');
      var eBadge = '';
      var eLbl = String(d.enemy_ws_label || '');
      if (eLbl.indexOf('[') >= 0) { eBadge = ' [' + eLbl.split('[')[1].split('×')[0].replace(']', '').trim() + ']'; }
      $('rSkill').textContent = (d.enemy_ws_skill ? '🗡 ' + d.enemy_ws_skill + eBadge + ' · ' : '') + (d.enemy_skill ? '👑 ' + d.enemy_skill : '');
      $('rSkill').title = eLbl + ' ' + (d.enemy_skill || '');
      $('rSkill').style.color = '#fca5a5';
      setHp('l', d.my_hp || 0, d.my_max_hp || 1);
      setHp('r', d.enemy_hp || 0, d.enemy_max_hp || 1);
      $('lQi').innerHTML = orbHtml(d.my_qi || 0, 3);
      $('rQi').innerHTML = orbHtml(d.enemy_qi || 0, 3);
      $('roundBadge').textContent = d.finished ? (d.result === 'win' ? '승리!' : (d.result === 'forfeit' ? '포기' : '패배…')) : ('ROUND ' + (d.round || 1));
      $('cueBox').textContent = active ? (d.enemy_cue || '') : '';
      $('cueBox').className = 'cueBox' + (active && d.cue_kind === '강격' ? ' cue-heavy' : (active && d.cue_kind === '방비' ? ' cue-guard' : (active && d.cue_kind === '속격' ? ' cue-quick' : (active && d.cue_kind === '필살기' ? ' cue-ult' : ''))));
    } else {
      $('rName').textContent = '적장';
      $('rGen').textContent = '도전을 기다리는 중';
      $('rWeapon').textContent = '—'; $('rSkill').textContent = '—';
      $('rSkill').style.color = '#94a3b8';
      $('lQi').innerHTML = orbHtml(0, 3); $('rQi').innerHTML = orbHtml(0, 3);
      setHp('l', 1, 1); setHp('r', 1, 1);
      $('lHp').textContent = 'HP — / —'; $('rHp').textContent = 'HP — / —';
      $('roundBadge').textContent = '천하비무';
      $('cueBox').textContent = '';
    }
    if (hasSession && d.finished) {
      var rw = d.reward || {};
      var html = '<div class="endBox"><b>' + (d.result === 'win' ? '🏆 승리!' : (d.result === 'forfeit' ? '🏳️ 포기' : '💀 패배…')) + '</b>';
      if (rw.ranked === false && S.state.duel_rewards_enabled === false) {
        html += ' · ' + esc(S.state.duel_no_reward_text || '보상 없음 (업데이트 준비 중)');
      } else {
        if (rw.gold) { html += ' · +' + esc(fmtWon(rw.gold)); }
        if (rw.tickets) { html += ' · 파괴방지권 +' + rw.tickets + '장 (' + esc(rw.ticket_note || '') + ')'; }
        else if (rw.ticket_note) { html += ' · 파괴방지권 미획득 (' + esc(rw.ticket_note) + ')'; }
      }
      if (rw.xp) { html += '<br>장군 XP +' + rw.xp + (rw.level_ups ? ' · 레벨업 +' + rw.level_ups : ''); }
      if (rw.week_score) { html += ' · 주간 3국 점수 +' + rw.week_score; }
      if (rw.ranked === false) { html += '<br>※ 연습 수련 — 시즌 랭킹 점수·보상(참가상 포함) 미반영 (유저 대결만 반영)'; }
      html += ratingCardHtml(rw);
      html += '</div>';
      $('duelEnd').innerHTML = html;
    } else { $('duelEnd').innerHTML = ''; }
    syncRigs();
  }

  function ratingCardHtml(rw) {
    var r = rw && rw.rating;
    if (!r) { return ''; }
    var cls = r.delta > 0 ? 'up' : (r.delta < 0 ? 'down' : '');
    var t = r.tier || {};
    var h = '<div class="ratingCard ' + cls + '">';
    h += '<div class="rcDelta">' + Number(r.before).toLocaleString() + ' → ' + Number(r.after).toLocaleString() + ' (' + (r.delta > 0 ? '+' : '') + r.delta + ')</div>';
    h += '<div class="rcPills">';
    h += '<span class="rcPill">기본 ' + (r.base > 0 ? '+' : '') + r.base + '</span>';
    if (r.streak_bonus) { h += '<span class="rcPill streak">연승 +' + r.streak_bonus + '</span>'; }
    if (r.underdog_bonus) { h += '<span class="rcPill underdog">하극상 +' + r.underdog_bonus + '</span>'; }
    if (r.is_upset) { h += '<span class="rcPill underdog">🎖 하극상!</span>'; }
    if (r.draw) { h += '<span class="rcPill">무승부 · Elo 변동 없음</span>'; }
    h += '</div>';
    if (t.title) {
      h += '<div class="rcGenLine">' + esc(t.icon || '') + ' ' + esc(t.title) + ' · 최고 ' + Number(r.peak || r.after).toLocaleString() + '점' + (t.next_title ? (' · 다음 ' + esc(t.next_icon || '') + ' ' + esc(t.next_title) + '까지 ' + t.gap + '점') : ' · 최고 관직!') + '</div>';
    }
    var g = r.general;
    if (g) {
      h += '<div class="rcGenLine">👑 장수 「' + esc(g.name) + '」 ' + g.wins + '승 ' + g.losses + '패 · 장수 Elo ' + Number(g.rating_before).toLocaleString() + ' → ' + Number(g.rating).toLocaleString() + ' (' + (g.delta > 0 ? '+' : '') + g.delta + ')</div>';
    }
    h += '</div>';
    var promo = '';
    (r.promotions || []).forEach(function (pr) {
      var hasRw = pr.reward_text && pr.reward_text.indexOf('보상 없음') !== 0;
      promo += '<div class="promoBanner">🎖 관직 승급! ' + esc(pr.icon || '') + ' ' + esc(pr.title) + ' — ' + (hasRw ? esc(pr.reward_text) + ' 하사!' : esc(pr.reward_text || '보상 없음 (업데이트 준비 중)')) + '</div>';
    });
    return h + promo;
  }

  function showRankSub(sub) {
    S.rankSub = sub === 'champ' ? 'champ' : 'overall';
    var ov = $('rankOverallPane'), cp = $('rankChampPane');
    if (ov) { ov.classList.toggle('hidden', S.rankSub !== 'overall'); }
    if (cp) { cp.classList.toggle('hidden', S.rankSub !== 'champ'); }
    var so = $('rankSubOverall'), sc = $('rankSubChamp');
    if (so) { so.classList.toggle('on', S.rankSub === 'overall'); }
    if (sc) { sc.classList.toggle('on', S.rankSub === 'champ'); }
  }

  function renderRank() {
    var lb = S.state.leaderboard;
    var my = lb.my || {};
    var tiers = lb.tiers || [];
    var t = my.tier || {};
    $('rankHead').innerHTML = '시즌 <b>' + esc(lb.season_key) + ' (S' + lb.season_num + ')</b> · ' + esc(lb.start) + ' ~ ' + esc(lb.end) + ' · <span style="white-space:nowrap">남은 시간 <b>' + esc(lb.remaining_text) + '</b></span><br>※ 시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다. <span style="white-space:nowrap">(연습 수련 제외)</span>';
    var mh = '<div class="myRankCard">';
    mh += '<div class="myRankTop"><div><div style="font-size:11px;color:#b9a7a2;font-weight:800">내 관직' + (my.rank ? (' · ' + my.rank + '위') : '') + '</div>';
    if (my.placed) {
      mh += '<div class="myRankTier" style="color:' + esc(t.color || '#ffd98a') + '">' + esc(t.icon || '') + ' ' + esc(t.title || '') + '</div>';
    } else {
      mh += '<div class="myRankTier" style="color:#cbd5e1">⚔️ 미배치</div>';
    }
    mh += '</div><div style="text-align:right"><div class="myRankRating">' + Number(my.rating || 1000).toLocaleString() + '<small style="font-size:11px;color:#b9a7a2"> 점</small></div><div style="font-size:10.5px;color:#b9a7a2">' + (my.placed ? ('최고 ' + Number(my.peak_rating || my.rating).toLocaleString()) : '첫 대결에서 1,000점 배치') + '</div></div></div>';
    if (my.placed && t.next_threshold) {
      var curMin = t.min_rating || 1000, nextMin = t.next_threshold;
      var pct = clamp((my.rating - curMin) / Math.max(1, nextMin - curMin) * 100, 0, 100);
      mh += '<div class="rankProgress"><i style="width:' + Math.round(pct) + '%"></i></div>';
      mh += '<div style="font-size:10.5px;color:#d9c7c1;display:flex;justify-content:space-between;gap:6px"><span>' + esc(t.icon || '') + ' ' + esc(t.title) + ' ' + curMin + '</span><span>다음 ' + esc(t.next_icon || '') + ' ' + esc(t.next_title) + ' ' + nextMin + '까지 ' + t.gap + '점</span></div>';
    } else if (my.placed) {
      mh += '<div class="mini" style="margin-top:6px">👑 최고 관직 천하무쌍 — 더 오를 곳이 없습니다</div>';
    } else {
      mh += '<div class="mini" style="margin-top:6px">첫 유저 대결에서 1,000점(🛡 교위)으로 배치됩니다 · 관직 승급 보상: 보상 없음 (업데이트 준비 중)</div>';
    }
    mh += '<div class="rankStatGrid">' +
      '<div class="rankStat"><b>' + (my.wins || 0) + '승 ' + (my.losses || 0) + '패</b><small>전적</small></div>' +
      '<div class="rankStat"><b>' + (my.plays ? (my.win_rate || 0) + '%' : '-') + '</b><small>승률</small></div>' +
      '<div class="rankStat"><b>' + (my.upsets || 0) + '</b><small>하극상</small></div>' +
      '<div class="rankStat"><b>' + (my.streak || 0) + '</b><small>연승</small></div></div>';
    mh += '<div class="mini" style="margin-top:7px">예상 시즌 보상: <b style="color:#ffd98a">' + esc(my.expected_reward_text || '-') + '</b></div>';
    mh += '<div class="mini" style="margin-top:7px;font-size:10.5px">' + (lb.rewards_enabled === false ? '관직 승급 보상 — 보상 없음 (업데이트 준비 중)' : '관직 승급 보상 (승급 시 시즌 1회 · 획득 ✓)') + '</div>';
    mh += '<div class="pillRow">';
    tiers.forEach(function (tt) {
      if (lb.rewards_enabled === false) { return; }
      if (!tt.reward_text || tt.reward_text.indexOf('보상 없음') === 0) { return; }
      var isClaimed = (my.claimed_keys || []).indexOf(tt.key) >= 0;
      mh += '<span class="rewardPill' + (isClaimed ? '' : ' dim') + '" title="' + esc(tt.reward_text) + '">' + esc(tt.icon) + ' ' + esc(tt.title) + (isClaimed ? ' ✓' : '') + '</span>';
    });
    mh += '</div></div>';
    $('rankMyCard').innerHTML = mh;
    var rows = '';
    if (!lb.rows.length) { rows = '<div class="emptyState">아직 이번 시즌에 검을 든 주군이 없습니다 — 첫 유저 대결로 1위와 첫 관직에 오르십시오!</div>'; }
    lb.rows.forEach(function (r) {
      var spr = r.general_sprite ? portraitHtml(r.general_sprite, 's28') : '';
      var isMe = r.is_me || lb.my_rank === r.rank;
      rows += '<div class="rankRow' + (isMe ? ' me' : '') + '">' +
        '<div class="rrRank">' + r.rank + '</div>' +
        '<div class="rrMain">' +
          '<div class="rrTop"><span class="tierBadge sm" style="color:' + esc(r.tier_color || '#94a3b8') + '">' + esc(r.tier_icon || '') + ' ' + esc(r.tier_title || '') + '</span>' + spr +
            '<span class="rrName">' + esc(r.name) + '</span><span class="rrFaction">[' + esc(r.faction) + ']</span>' +
            '<span class="rrRating">' + Number(r.rating).toLocaleString() + '</span></div>' +
          '<div class="rrSub">' + esc(r.general) + ' · ' + r.wins + '승 ' + r.losses + '패 (' + (r.win_rate || 0) + '%)' +
            (r.upsets ? ' · <span class="rrUpset">하극상 ' + r.upsets + '</span>' : '') +
            (r.streak > 1 ? ' · <span style="white-space:nowrap">' + r.streak + '연승</span>' : '') + '</div>' +
          '<div class="rrReward">예상: ' + esc(r.reward_text) + '</div>' +
        '</div></div>';
    });
    $('rankTable').innerHTML = rows;
    var champs = lb.champions || [];
    if (!champs.length) {
      $('champGrid').innerHTML = '<div class="emptyState" style="grid-column:1/-1">⚔️ 아직 장수별 최강자가 없습니다.<br>첫 유저 대결을 치르면 사용한 장수의 초대 최강자가 됩니다!</div>';
    } else {
      var ch = '';
      champs.forEach(function (c) {
        var _cskey = c.sprite || String(c.sprite_url || '').split('/').pop().replace('.webp', '') || 'wanderer';
        ch += '<div class="champCard" style="border-color:' + esc(c.grade_color || '#4a2523') + '66">' +
          '<div class="ccEl">' + Number(c.rating).toLocaleString() + '</div>' +
          '<div class="ccTop">' + portraitHtml(_cskey, 's46') +
          '<div><div class="ccGen" style="color:' + esc(c.grade_color || '#f3e6e1') + '">' + esc(c.general) + '</div>' +
          '<div class="ccGrade" style="color:' + esc(c.grade_color || '#94a3b8') + '">' + esc(c.grade_icon || '') + ' ' + esc(c.grade) + '</div></div></div>' +
          '<div class="ccChamp">👑 ' + esc(c.name) + ' <small style="color:#c9b6b0">[' + esc(c.faction) + ']</small></div>' +
          '<div class="ccMeta">장수 Elo <b style="color:#ffd98a">' + Number(c.rating).toLocaleString() + '</b> · ' + c.wins + '승 ' + c.losses + '패 (' + (c.win_rate || 0) + '%)<br>하극상 ' + (c.upsets || 0) + ' · 최다 연승 ' + (c.best_streak || 0) + '</div>' +
          '</div>';
      });
      $('champGrid').innerHTML = ch;
    }
    var th = '';
    tiers.forEach(function (tt) {
      var cur = my.placed && t.key === tt.key;
      th += '<div class="tierLadderRow' + (cur ? ' cur' : '') + '">' +
        '<b style="color:' + esc(tt.color) + '">' + esc(tt.icon) + ' ' + esc(tt.title) + ' <small style="color:#b9a7a2;font-weight:700">' + esc(tt.threshold_label) + '</small></b>' +
        '<span class="rw">' + esc(tt.reward_text) + '</span></div>';
    });
    $('rankTiers').innerHTML = th;
    var rh = '';
    lb.rewards.forEach(function (w) {
      var wtxt = (lb.rewards_enabled === false) ? esc(lb.no_reward_text || '보상 없음 (업데이트 준비 중)')
        : ('파방 ' + w.tickets + '장 + ' + esc(fmtWon(w.gold)) + ' + 군량 ' + w.food + '석');
      rh += '<div class="reward"><span><b>' + esc(w.label) + ' · ' + esc(w.title) + '</b></span><span>' + wtxt + '</span></div>';
    });
    $('rankRewards').innerHTML = rh + '<div class="mini" style="margin-top:6px">※ 시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다. (연습 수련 제외)<br>관직 Elo(유저 대결): 승리 +6~34 (동점 +18) · 패배 -4~-24 (동점 -18) · 하한 600 · 연승 스파크 +3/+6/+9 · 하극상(상대 등급 격차×3, 최대 +12)<br>' + (lb.rewards_enabled === false ? '※ 시즌 순위·참가상·승급 보상: 보상 없음 (업데이트 준비 중)<br>' : ('참가상(6위 이하)은 유저 대결 출전 ' + (lb.participation_min_plays || 3) + '회 이상 · ')) + '시즌 21일마다 월요일 00:00 KST 결산 · 하루 한도: 유저 대결 10회 · 연습 수련 20회 (별도 집계)</div>';
    if (lb.last_results && lb.last_results.length) {
      var lh = '';
      lb.last_results.slice(0, 5).forEach(function (r) {
        lh += '• ' + r.rank + '위 ' + esc(r.tier_icon || '') + ' ' + esc(r.tier_title || '') + ' ' + esc(r.name) + '[' + esc(r.faction || '') + '] ' + Number(r.rating != null ? r.rating : r.score).toLocaleString() + '점' + (r.general ? (' · ' + esc(r.general)) : '') + ' — ' + esc(r.reward_text) + '<br>';
      });
      $('rankLast').innerHTML = lh;
    } else { $('rankLast').textContent = '아직 결산된 시즌이 없습니다. (S1 결산: 2027-01-18 00:00 KST)'; }
    showRankSub(S.rankSub || 'overall');
  }
  function renderAll() { if (!S.state) { return; } renderHeader(); renderDuel(); renderRank(); renderPvp(); }

  function showTab(tab) {
    S.tab = tab;
    ['duel', 'rank'].forEach(function (t) {
      $('sec' + t.charAt(0).toUpperCase() + t.slice(1)).classList.toggle('hidden', t !== tab);
      $('tab' + t.charAt(0).toUpperCase() + t.slice(1)).classList.toggle('on', t === tab);
    });
    if (tab === 'rank') { loadState(); }
  }

  /* ══════════ 천하비무 연출 (원화 스프라이트 안무 + VFX) ══════════ */
  function floatText(text, xPct, yPct, cls) {
    var d = document.createElement('div');
    d.className = 'dmg ' + (cls || '');
    d.textContent = text;
    d.style.left = xPct + '%'; d.style.top = yPct + '%';
    $('duelFloat').appendChild(d);
    setTimeout(function () { if (d.parentNode) { d.parentNode.removeChild(d); } }, 1000);
  }
  function showWsBanner(name, color) {
    var b = $('wsBanner');
    b.textContent = '🗡 ' + name + '!';
    b.style.color = color; b.style.borderColor = color;
    b.classList.remove('show'); void b.offsetWidth; b.classList.add('show');
  }
  function showCutin(kicker, big, sub, opt) {
    opt = opt || {};
    $('cutinK').textContent = kicker; $('cutinBig').textContent = big; $('cutinSub').textContent = sub || '';
    var c = $('cutin');
    var key = opt.sprite || 'wanderer';
    var hero = $('cutinHero');
    // [v1.8.3] 컷인도 공격 포즈(*_atk)로 — 미로드 시 idle 로 폴백
    hero.onerror = function () { this.onerror = null; this.src = '/img/sprite/' + key + '.webp'; };
    hero.src = '/img/sprite/' + key + '_atk.webp';
    c.setAttribute('data-side', opt.side === 'R' ? 'R' : 'L');
    c.style.setProperty('--ult-col', opt.color || '#fde047');
    c.classList.remove('show'); void c.offsetWidth; c.classList.add('show');
  }
  function showResultBanner(text, color) {
    var el = $('resultBanner');
    el.textContent = text; el.style.color = color;
    el.classList.remove('show'); void el.offsetWidth; el.classList.add('show');
  }
  function moveKind(m) { return m === '강격' ? 'heavy' : (m === '방비' ? 'guard' : (m === '속격' ? 'quick' : 'ult')); }
  function moveColor(m, wsColor) {
    if (m === '강격') { return '#fb7185'; }
    if (m === '방비') { return '#93c5fd'; }
    if (m === '속격') { return wsColor || '#22d3ee'; }
    return '#fde047';
  }
  function waitUntil(t0, ms) { var d = t0 + ms - performance.now(); if (d > 1) { return sleep(d); } return Promise.resolve(); }
  function other(sd) { return sd === 'L' ? 'R' : 'L'; }
  function sdX(sd, u) { return X(sd === 'L' ? -u : u); }
  function rigX(sd) {
    var rg = RIG[sd];
    if (rg.px) { return rg.px; }
    return sdX(sd, HOME_U) * Wpx();
  }
  function sclH(sd) {
    var rg = RIG[sd];
    return (rg && rg.sH) ? rg.sH : Hpx() * SPRITE_SCALE;
  }
  function tipPoint(sd) {
    var G = geom(Wpx(), Hpx());
    var rg = RIG[sd];
    var dir = sd === 'L' ? 1 : -1;
    var sH = sclH(sd);
    var sW = (rg && rg.sW) ? rg.sW : sH * 0.8;
    var px = rigX(sd);
    var py = (rg && rg.py) ? rg.py : G.groundY;
    return { x: px + dir * sW * 0.46, y: py - sH * 0.62 };
  }
  function contactPoint(defSd, attSd) {
    var G = geom(Wpx(), Hpx());
    var dx = rigX(defSd);
    if (attSd) {
      var ax = rigX(attSd);
      return { x: ax + (dx - ax) * 0.74, y: G.groundY - G.h * 0.34 };
    }
    return { x: dx, y: G.groundY - G.h * 0.30 };
  }
  // [v1.8.3] 예비동작 연출 — 검끝 글린트 + 발밑 먼지
  function windupFx(sd, col, big) {
    var tp = tipPoint(sd);
    addGlint(tp.x, tp.y, col || '#fff7d6', 320, big ? 26 : 20);
    var G = geom(Wpx(), Hpx());
    addDustAt(rigX(sd), G.groundY + 1, big ? 8 : 5, sd === 'L' ? -0.5 : 0.5, 0.9);
  }
  // [v1.8.3] 대시 연출 — 스피드라인 + 스키드 먼지
  function dashFx(sd, col) {
    var G = geom(Wpx(), Hpx()), k = G.k;
    var sH = sclH(sd);
    var px = rigX(sd), dir = sd === 'L' ? 1 : -1;
    addStreaks(px - dir * 10, G.groundY - sH * 0.5, 7, dir, col || '#dbeafe', 56 * k);
    addDustAt(px, G.groundY + 1, 7, -dir, 1.25);
  }
  // [v1.8.4] 카메라 줌 펀치 — 캔버스만 순간 확대(HTML HUD 카드는 그대로), 임팩트/타격자 쪽으로 바이어스
  function addZoom(amp, xPct, yPct, dur) {
    VFX.zoom = { amp: amp || 0.08, x: (xPct == null ? 0.5 : xPct), y: (yPct == null ? 0.55 : yPct),
                 t0: performance.now(), dur: dur || 380 };
  }

  function winScript(sd, delay) {
    var d = delay || 0;
    rigScript(sd, [
      [d, {}],
      [d + 240, { crouch: 0.32, lean: 0.08, charge: 0.55, aura: 0.85, jump: 0, ghost: 0, guard: 0, atk: 0 }, 'out'],
      [d + 430, { crouch: 0.0, lean: -0.05, charge: 0, aura: 0.9, jump: 18, ghost: 0, atk: 0 }, 'out'],
      [d + 640, { crouch: 0.04, lean: -0.03, aura: 0.62, jump: 0, atk: 0 }, 'in'],
      [d + 900, { crouch: 0.0, lean: -0.04, aura: 0.62, jump: 0, atk: 0 }, 'inout']
    ]);
  }
  function loseScript(sd, delay) {
    var d = delay || 0;
    var x0 = sdX(sd, HOME_U + 8);
    rigScript(sd, [
      [d, {}],
      [d + 380, { x: x0, kneel: 1, crouch: 0.95, lean: 0.2, desat: 1, aura: 0, charge: 0, guard: 0, ghost: 0, flash: 0.85, rot: 0, jump: 0, atk: 0 }, 'in'],
      [d + 520, { flash: 0, desat: 1, kneel: 1, crouch: 0.95, lean: 0.22, atk: 0 }, 'out']
    ]);
    setTimeout(function () {
      var G = geom(Wpx(), Hpx());
      addDustAt(rigX(sd), G.groundY + 1, 9, 0, 0.9);
    }, Math.max(0, d + 290));
  }
  function bowScript(sd) {
    rigScript(sd, [
      [0, {}],
      [260, { lean: 0.16, crouch: 0.18, tilt: 0.04, charge: 0, aura: 0, guard: 0, ghost: 0, atk: 0 }, 'inout'],
      [520, { lean: 0.2, tilt: 0.06, atk: 0 }, 'inout']
    ]);
  }

  function applyDuelNumbers(ev, st) {
    var d = st.duel;
    // [v2.2.0] 치명타 섬광 — 핏빛·황금 번개 파열 (맞은 쪽 위치)
    if (ev.crit) { playBasicVfx('crit_flash', { att: 'R', def: 'L', dur: 860 }); }
    if (ev.enemy_crit) { playBasicVfx('crit_flash', { att: 'L', def: 'R', dur: 860 }); }
    if (ev.dmg_to_enemy > 0) { floatText('-' + ev.dmg_to_enemy + (ev.crit ? ' 치명타!' : ''), 70, 26, ev.crit ? 'crit' : ''); }
    if (ev.enemy_dodge) { floatText('회피!', 70, 28, 'miss'); }
    if (ev.dmg_to_me > 0) { floatText('-' + ev.dmg_to_me + (ev.enemy_crit ? ' 치명타!' : ''), 30, 26, ev.enemy_crit ? 'crit' : ''); }
    if (ev.dodge) { floatText('회피!', 30, 28, 'miss'); }
    setHp('l', d.my_hp, d.my_max_hp);
    setHp('r', d.enemy_hp, d.enemy_max_hp);
    $('lQi').innerHTML = orbHtml(d.my_qi || 0, 3);
    $('rQi').innerHTML = orbHtml(d.enemy_qi || 0, 3);
    $('bUlt').disabled = (d.my_qi || 0) < 3;
    $('bUlt').classList.toggle('ready', (d.my_qi || 0) >= 3);
    $('duelLog').innerHTML = (ev.log_lines || []).map(function (l) { return esc(l); }).join('\\n');
  }

  function finishAnim(ev, keepPose) {
    var res = ev.result;
    if (keepPose) {
      if (res === 'win') { showResultBanner('승리!', '#fde047'); SFX.win(); addFlash('#fde68a', 0.3, 260); }
      else if (res === 'draw') { showResultBanner('무승부', '#93c5fd'); }
      else { showResultBanner('패배…', '#f87171'); SFX.lose(); }
    } else if (res === 'win') {
      winScript('L', 0); loseScript('R', 140);
      showResultBanner('승리!', '#fde047'); SFX.win(); addFlash('#fde68a', 0.3, 260);
    } else if (res === 'forfeit') {
      bowScript('L'); winScript('R', 220);
      showResultBanner('포기', '#94a3b8');
    } else if (res === 'draw') {
      showResultBanner('무승부', '#93c5fd'); SFX.tick();
    } else {
      loseScript('L', 140); winScript('R', 0);
      showResultBanner('패배…', '#f87171'); SFX.lose();
    }
    $('roundBadge').textContent = res === 'win' ? '승리!' : (res === 'forfeit' ? '포기' : (res === 'draw' ? '무승부' : '패배…'));
  }

  function setNextCue(ev, newState) {
    $('cueBox').textContent = ev.enemy_cue || '';
    $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1));
  }

  async function playDuelEvent(ev, newState) {
    S.state = newState;
    syncRigs();
    var G = geom(Wpx(), Hpx()), W = G.w, H = G.h, k = G.k;
    var cx = W * 0.5, cy = G.groundY - H * 0.24;
    var d = newState.duel || {};
    var myMove = ev.my_move || '', enMove = ev.enemy_move || '';
    var ct = ev.clash_type || '일반';
    var myKind = moveKind(myMove), enKind = moveKind(enMove);
    var myColor = moveColor(myMove, S.state.me.weapon.color);
    var enColor = '#f87171';
    if (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'me') { myColor = ev.weapon_skill_fx.color || myColor; }
    if (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'enemy') { enColor = ev.weapon_skill_fx.color || enColor; }
    var myEnh = ev.my_enhance || 0, enEnh = ev.enemy_enhance || 0;
    var dodgeMe = !!ev.dodge, dodgeEn = !!ev.enemy_dodge;
    var T = performance.now();
    var finished = !!ev.finished;
    var gy = G.groundY + 2 * k;
    var wsFxMe = (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'me') ? ev.weapon_skill_fx : null;
    var wsFxEn = (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'enemy') ? ev.weapon_skill_fx : null;

    if (ev.weapon_skill_fx) { showWsBanner(ev.weapon_skill_fx.name, ev.weapon_skill_fx.color || '#fde68a'); }

    if (ct === '포기' || myMove === '포기') {
      SFX.tick();
      if (myMove === '포기') { bowScript('L'); winScript('R', 220); }
      else { winScript('L', 0); bowScript('R'); }
      $('duelLog').innerHTML = (ev.log_lines || []).map(esc).join('\\n');
      await waitUntil(T, 460);
      finishAnim(ev, (ev.result === 'win' && ct === '포기'));
      return;
    }

    var sigNameOf = function (sd) {
      if (sd === 'L' && wsFxMe && wsFxMe.name) { return wsFxMe.name; }
      if (sd === 'R' && wsFxEn && wsFxEn.name) { return wsFxEn.name; }
      return weaponSkillOf(sd);
    };
    var fireSig = function (sd, opt) {
      var nm = sigNameOf(sd);
      if (!nm) { return null; }
      return playSkillVfx(nm, '', sd, other(sd), opt || {});
    };
    var fireUlt = function (sd, opt) { return playUltVfx(sd, ev.skill_banner || '', opt || {}); };

    var myUlt = myMove === '필살기', enUlt = enMove === '필살기';

    /* ─── 필살기 (한쪽 또는 양쪽) — 컷인 → 대시 → 거대 쌍검기 → 충격 ─── */
    if (myUlt || enUlt) {
      if (myUlt) {
        var g = S.state.me.general;
        showCutin((g ? ('[' + g.grade + '] ' + g.name) : '무명 도객') + ' · 필살기', ev.skill_banner || '필살기!', '🗡 ' + S.state.me.weapon.skill_name + ' ' + S.state.me.weapon.scale_label,
          { sprite: (RIG.L.meta && RIG.L.meta.sprite_key) || 'wanderer', side: 'L', color: myColor });
        SFX.ult(); addShake(13, 620); addFlash(myColor, 0.2, 280);
      }
      if (enUlt) {
        if (!myUlt) {
          showCutin('적장 ' + (d.opp_name || ''), ev.skill_banner || '필살기!', '적의 검기가 끓어오릅니다!',
            { sprite: (RIG.R.meta && RIG.R.meta.sprite_key) || 'wanderer', side: 'R', color: enColor });
        }
        SFX.ult(); addShake(12, 560); addFlash(enColor, 0.2, 280);
      }
      if (myUlt && enUlt) {
        // 양쪽 필살기 격돌 — 동시에 예비동작 → 공중 돌진 → 중앙 충돌 → 양쪽 넉백
        ['L', 'R'].forEach(function (sd) {
          rigScript(sd, [
            [0, {}],
            [170, { x: sdX(sd, HOME_U + 12), crouch: 0.44, lean: -0.10, rot: -0.04, charge: 0.9, aura: 0.8, ghost: 0, guard: 0, jump: 0, atk: 0, scale: 1.03 }, 'inout'],
            [420, { x: sdX(sd, HOME_U + 16), crouch: 0.50, lean: -0.10, rot: -0.04, charge: 1, aura: 0.9, jump: 0, atk: 0, scale: 1.05 }, 'inout'],
            [540, { x: sdX(sd, CLASH_U + 10), jump: 10, crouch: 0.20, lean: 0.13, rot: 0.06, charge: 0.35, aura: 0.9, ghost: 0.5, atk: 1, scale: 1.08 }, 'out'],
            [660, { x: sdX(sd, CLASH_U + 4), jump: 0, crouch: 0.34, lean: 0.11, rot: 0.07, charge: 0, aura: 0.8, ghost: 0.3, atk: 1, scale: 1.06 }, 'expo'],
            [820, { x: sdX(sd, CLASH_U + 2), crouch: 0.38, lean: 0.08, rot: 0.06, aura: 0.6, ghost: 0.15, atk: 1, scale: 1.02 }, 'out'],
            [1030, { x: sdX(sd, HOME_U + 34), jump: 2, crouch: 0.34, lean: -0.11, rot: -0.05, ghost: 0.35, aura: 0.3, atk: 1, flash: 0.3 }, 'out'],
            [1090, { flash: 0 }, 'sine'],
            [1320, { x: sdX(sd, HOME_U + 24), jump: 0, crouch: 0.22, lean: -0.07, rot: -0.03, ghost: 0, atk: 0 }, 'inout'],
            [1650, { x: sdX(sd, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, charge: 0, aura: 0.16, jump: 0, ghost: 0, atk: 0, scale: 1 }, 'sine']
          ]);
        });
        await waitUntil(T, 150);
        windupFx('L', myColor, true); windupFx('R', enColor, true);
        addRing(rigX('L'), G.groundY - 30 * k, 8, 70 * k, '#fde047', 500, 3.4);
        addRing(rigX('R'), G.groundY - 30 * k, 8, 70 * k, '#fde047', 500, 3.4);
        await waitUntil(T, 470);
        hitStop(25); addShake(6, 220);
        await waitUntil(T, 550);
        SFX.whoosh(); dashFx('L', myColor); dashFx('R', enColor);
        await waitUntil(T, 620);
        addSlash('L', 'ult', myColor, myEnh); addSlash('R', 'ult', enColor, enEnh);
        fireSig('L', { noMove: 1 }); fireSig('R', { noMove: 1 }); fireUlt('L', { noMove: 1 }); fireUlt('R', { noMove: 1 });
        await waitUntil(T, 680);
        addRing(cx, cy, 10, W * 0.32, '#fde047', 560, 3.0); addRing(cx, cy, 5, W * 0.20, '#fff7d6', 460, 1.6);
        addSparks(cx, cy, 22, '#fde68a', 420, 0, 520); addGlint(cx, cy, '#fff7d6', 240, 18);
        addFlash('#ffe9a8', 0.06, 120);
        addZoom(0.062, 0.5, 0.5, 440);
        hitStop(85); addShake(10, 520); SFX.clang(); SFX.boom();
        await waitUntil(T, 800);
        applyDuelNumbers(ev, newState);
        await waitUntil(T, 920);
        addDustAt(rigX('L'), G.groundY + 1, 9, 1, 1.3); addDustAt(rigX('R'), G.groundY + 1, 9, -1, 1.3);
        await waitUntil(T, 1220);
        if (finished) { finishAnim(ev); await waitUntil(T, 1600); }
        else { setNextCue(ev, newState); }
        return;
      }
      // 한쪽 필살기
      var us = myUlt ? 'L' : 'R', vs = other(us);
      var uCol = myUlt ? myColor : enColor, uEnh = myUlt ? myEnh : enEnh;
      rigScript(us, [
        [0, {}],
        [170, { x: sdX(us, HOME_U + 12), crouch: 0.44, lean: -0.10, rot: -0.04, charge: 0.9, aura: 0.8, ghost: 0, guard: 0, jump: 0, atk: 0, scale: 1.03 }, 'inout'],
        [450, { x: sdX(us, HOME_U + 18), crouch: 0.52, lean: -0.10, rot: -0.04, charge: 1, aura: 0.9, jump: 0, atk: 0, scale: 1.05 }, 'inout'],
        [560, { x: sdX(us, STRIKE_U + 12), jump: 8, crouch: 0.20, lean: 0.13, rot: 0.06, charge: 0.3, aura: 0.9, ghost: 0.5, atk: 1, scale: 1.08 }, 'out'],
        [660, { x: sdX(us, STRIKE_U + 8), jump: 0, crouch: 0.36, lean: 0.11, rot: 0.07, charge: 0, aura: 0.75, ghost: 0.3, atk: 1, scale: 1.05 }, 'expo'],
        [1000, { x: sdX(us, STRIKE_U + 10), jump: 0, crouch: 0.26, lean: 0.09, rot: 0.04, aura: 0.3, atk: 1, scale: 1.01 }, 'inout'],
        [1200, { x: sdX(us, HOME_U + 10), jump: 0, crouch: 0.14, lean: 0.04, rot: 0, ghost: 0, atk: 0, charge: 0, aura: 0.2, scale: 1 }, 'inout'],
        [1440, { x: sdX(us, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, charge: 0, aura: 0.16, jump: 0, ghost: 0, atk: 0, scale: 1 }, 'sine']
      ]);
      var defGuard = (us === 'L' ? enMove === '방비' : myMove === '방비');
      rigScript(vs, [
        [0, {}],
        [180, { x: sdX(vs, HOME_U), crouch: 0.30, lean: 0.045, guard: defGuard ? 0.95 : 0.4, charge: 0, ghost: 0, atk: 0 }, 'sine'],
        [480, { x: sdX(vs, HOME_U), crouch: 0.40, lean: 0.0, guard: defGuard ? 0.95 : 0.7, atk: 0 }, 'inout'],
        [650, { x: sdX(vs, HOME_U + 8), crouch: 0.34, lean: 0.02, guard: defGuard ? 0.85 : 0.45, atk: 0 }, 'out'],
        [720, { x: sdX(vs, HOME_U + 34), jump: 8, crouch: 0.42, lean: -0.12, rot: -0.06, guard: 0.05, ghost: 0.2, flash: 1, atk: 0 }, 'out'],
        [770, { flash: 0.3, lean: -0.2 }, 'sine'],
        [900, { x: sdX(vs, HOME_U + 52), jump: 0, crouch: 0.36, lean: -0.09, rot: -0.07, guard: 0, ghost: 0.35, flash: 0.2, atk: 0 }, 'out'],
        [1220, { x: sdX(vs, HOME_U + 40), crouch: 0.26, lean: -0.07, rot: -0.05, ghost: 0, flash: 0, atk: 0 }, 'inout'],
        [1560, { x: sdX(vs, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, guard: 0, ghost: 0, aura: 0.16, flash: 0, atk: 0 }, 'sine']
      ]);
      await waitUntil(T, 150);
      windupFx(us, uCol, true);
      addRing(rigX(us), G.groundY - 46 * k, 8, 74 * k, '#fde047', 520, 3.4);
      addSparks(rigX(us), G.groundY - 36 * k, 18, uCol, 210, 0, -30);
      await waitUntil(T, 470);
      hitStop(25); addShake(6, 220);
      var tpU = tipPoint(us); addGlint(tpU.x, tpU.y, '#fff7d6', 280, 28);
      await waitUntil(T, 560);
      SFX.whoosh(); dashFx(us, uCol);
      await waitUntil(T, 612);
      addSlash(us, 'ult', uCol, uEnh);
      fireSig(us, { noMove: 1 });
      await waitUntil(T, 660); fireUlt(us);
      await waitUntil(T, 720);
      var cp = contactPoint(vs, us);
      addCracks(rigX(vs), gy, '#fde68a', 560, 64 * k);
      addRing(cp.x, cp.y, 8, W * 0.30, '#fde047', 560, 3.0); addRing(cp.x, cp.y, 5, W * 0.18, '#fff7d6', 460, 1.6);
      addSparks(cp.x, cp.y, 20, '#fde68a', 420, 0, 520); addGlint(cp.x, cp.y, '#fff7d6', 240, 18);
      addFlash('#ffe9a8', 0.06, 110);
      addZoom(0.062, cp.x / W, 0.52, 440);
      hitStop(85); addShake(10, 520); SFX.clang(); SFX.boom();
      addDustAt(rigX(vs), G.groundY + 1, 14, vs === 'L' ? -1 : 1, 1.5);
      await waitUntil(T, 800);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 890);
      addDustAt(rigX(vs), G.groundY + 1, 9, vs === 'L' ? -1 : 1, 1.2);
      await waitUntil(T, 1240);
      if (finished) { finishAnim(ev); await waitUntil(T, 1580); }
      else { setNextCue(ev, newState); }
      return;
    }

    /* ─── 칼날 격돌 (같은 무공) — 쌍방 공격 포즈로 중앙 격돌 → 45Hz 진동 → 밀려남 ─── */
    if (ct === '격돌') {
      var lBack = ev.dmg_to_me > 0 ? 26 : 10, rBack = ev.dmg_to_enemy > 0 ? 26 : 10;
      ['L', 'R'].forEach(function (sd) {
        var back = sd === 'L' ? lBack : rBack;
        rigScript(sd, [
          [0, {}],
          [140, { x: sdX(sd, HOME_U + 10), crouch: 0.36, lean: -0.09, charge: 0.5, aura: 0.4, ghost: 0, jump: 0, atk: 0, scale: 1.03, rot: -0.04 }, 'inout'],
          [250, { x: sdX(sd, HOME_U + 16), crouch: 0.42, lean: -0.09, charge: 0.55, aura: 0.45, ghost: 0, jump: 0, atk: 0, scale: 1.04, rot: -0.04 }, 'inout'],
          [360, { x: sdX(sd, CLASH_U + 10), crouch: 0.20, lean: 0.115, charge: 0.2, aura: 0.5, ghost: 0.45, jump: 4, atk: 1, scale: 1.06, rot: 0.06 }, 'expo'],
          [420, { x: sdX(sd, CLASH_U + 14), crouch: 0.28, lean: 0.09, rot: 0.075, ghost: 0.2, flash: 0.35, atk: 1, scale: 1.04, jump: 0 }, 'out'],
          [480, { flash: 0, atk: 1 }, 'sine'],
          [740, { x: sdX(sd, CLASH_U + 16), crouch: 0.32, lean: 0.085, rot: 0.075, atk: 1 }, 'inout'],
          [900, { x: sdX(sd, CLASH_U + 20 + back), crouch: 0.28, lean: -0.12, rot: -0.06, ghost: 0.35, aura: 0, atk: 0, jump: 3 }, 'out'],
          [1100, { x: sdX(sd, CLASH_U + 20 + back + 8), crouch: 0.20, lean: -0.09, rot: -0.05, ghost: 0, jump: 0 }, 'oback'],
          [1460, { x: sdX(sd, HOME_U), crouch: 0.06, lean: 0.035, charge: 0, aura: 0.16, jump: 0, ghost: 0, rot: 0, atk: 0, scale: 1 }, 'sine']
        ]);
      });
      await waitUntil(T, 130);
      windupFx('L', myColor, false); windupFx('R', enColor, false);
      await waitUntil(T, 250);
      SFX.whoosh(); dashFx('L', myColor); dashFx('R', enColor);
      await waitUntil(T, 352);
      addSlash('L', myKind === 'ult' ? 'heavy' : myKind, myColor, myEnh);
      addSlash('R', enKind === 'ult' ? 'heavy' : enKind, enColor, enEnh);
      fireSig('L', { clash: 1 }); fireSig('R', { clash: 1 });
      await waitUntil(T, 420);
      playBasicVfx('clash_burst', { att: 'L', def: 'R', dur: 760 });
      RIG.L.tremorUntil = T + 760; RIG.L.tremorAmp = 1.5; RIG.R.tremorUntil = T + 760; RIG.R.tremorAmp = 1.5;
      SFX.clang(); hitStop(80); addShake(7, 320);
      addZoom(0.042, 0.5, 0.55, 340);
      var cpC = { x: cx, y: cy + H * 0.04 };
      addRing(cpC.x, cpC.y, 8, W * 0.22, '#e2e8f0', 420, 2.4); addRing(cpC.x, cpC.y, 5, W * 0.15, '#fde68a', 480, 1.6);
      addSparks(cpC.x, cpC.y, 16, '#f8fafc', 340, 0, 480); addGlint(cpC.x, cpC.y, '#ffffff', 220, 18);
      addFlash('#ffffff', 0.07, 80);
      floatText('격돌!', 50, 36, 'crit');
      await waitUntil(T, 500); addSparks(cpC.x, cpC.y, 8, '#fde68a', 300, 0, 480);
      await waitUntil(T, 620); addSparks(cpC.x, cpC.y, 7, '#fef3c7', 280, 0, 420); addRing(cpC.x, cpC.y, 5, W * 0.12, '#fde68a', 320, 1.6);
      await waitUntil(T, 740); addSparks(cpC.x, cpC.y, 6, '#fb923c', 240, 0, 420);
      await waitUntil(T, 880);
      addDustAt(rigX('L'), G.groundY + 1, 7, -1, 1.2); addDustAt(rigX('R'), G.groundY + 1, 7, 1, 1.2);
      await waitUntil(T, 920);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 1100);
      addDustAt(rigX('L'), G.groundY + 1, 5, 1, 0.9); addDustAt(rigX('R'), G.groundY + 1, 5, -1, 0.9);
      await waitUntil(T, 1340);
      if (finished) { finishAnim(ev); await waitUntil(T, 1620); }
      else { setNextCue(ev, newState); }
      return;
    }

    /* ─── 파쇄 (강격 vs 방비) — 깊은 예비동작 → 높은 포물선 도약 → 수직 내려찍기 ─── */
    if (ct === '파쇄') {
      var att = (myMove === '강격') ? 'L' : 'R', def = other(att);
      var aCol = att === 'L' ? myColor : enColor, aEnh = att === 'L' ? myEnh : enEnh;
      /* [v1.8.5] 예비동작(몸통 합계 -0.28 rad) → 전방 휘두르기(+0.26 rad · scale 1.18) → 오버슈트 후 복귀 — 큰 검기는 drawCrescent 가 담당, 몸통은 ±18° 이내 */
      rigScript(att, [
        [0, {}],
        [150, { x: sdX(att, HOME_U + 14), crouch: 0.42, lean: -0.10, charge: 0.7, aura: 0.5, ghost: 0, jump: 0, guard: 0, atk: 0, scale: 1.03, rot: -0.04 }, 'inout'],
        [270, { x: sdX(att, HOME_U + 22), crouch: 0.50, lean: -0.10, charge: 0.85, aura: 0.6, jump: 0, atk: 0, scale: 1.04, rot: -0.04 }, 'inout'],
        [360, { x: sdX(att, STRIKE_U + 16), jump: 12, crouch: 0.16, lean: 0.13, charge: 0.45, aura: 0.65, ghost: 0.45, atk: 1, scale: 1.06, rot: 0.055 }, 'out'],
        [420, { x: sdX(att, STRIKE_U + 10), jump: 0, crouch: 0.40, lean: 0.12, charge: 0.2, aura: 0.65, ghost: 0.3, atk: 1, scale: 1.07, rot: 0.07 }, 'inc'],
        [482, { x: sdX(att, STRIKE_U + 8), jump: 0, crouch: 0.48, lean: 0.10, aura: 0.55, ghost: 0.15, flash: 0.35, atk: 1, scale: 1.05, rot: 0.07 }, 'in'],
        [542, { flash: 0 }, 'sine'],
        [640, { x: sdX(att, STRIKE_U + 10), crouch: 0.40, lean: 0.09, ghost: 0, aura: 0.3, atk: 1, scale: 1.02, rot: 0.06 }, 'inout'],
        [980, { x: sdX(att, STRIKE_U + 16), crouch: 0.22, lean: 0.07, ghost: 0, aura: 0, atk: 1, rot: 0.03, scale: 1 }, 'inout'],
        [1180, { x: sdX(att, HOME_U + 8), crouch: 0.14, lean: 0.04, rot: 0, atk: 0, charge: 0, aura: 0.2 }, 'inout'],
        [1380, { x: sdX(att, HOME_U), crouch: 0.06, lean: 0.035, charge: 0, aura: 0.16, jump: 0, ghost: 0, rot: 0, atk: 0, scale: 1 }, 'sine']
      ]);
      var defHit = (def === 'R') ? dodgeEn : dodgeMe;
      var dKeys = [
        [0, {}],
        [130, { x: sdX(def, HOME_U), crouch: 0.30, lean: 0.045, guard: 1, ghost: 0, charge: 0, atk: 0 }, 'sine'],
        [400, { x: sdX(def, HOME_U), crouch: 0.38, lean: 0.0, guard: 1, atk: 0 }, 'inout']
      ];
      if (defHit) {
        dKeys.push([470, { x: sdX(def, DODGE_U), jump: 6, rot: -0.10, crouch: 0.30, lean: -0.15, guard: 0, ghost: 0.4, atk: 0 }, 'out']);
        dKeys.push([720, { jump: 0, rot: 0, x: sdX(def, DODGE_U), crouch: 0.22, lean: 0.05, ghost: 0, atk: 0 }, 'in']);
        dKeys.push([1060, { x: sdX(def, HOME_U), crouch: 0.06, lean: 0.035, guard: 0, ghost: 0, aura: 0.16, atk: 0 }, 'sine']);
      } else {
        dKeys.push([486, { x: sdX(def, HOME_U + 28), jump: 6, crouch: 0.42, lean: -0.115, rot: -0.06, guard: 0.1, flash: 1, ghost: 0, atk: 0 }, 'out']);
        dKeys.push([522, { flash: 0.3 }, 'sine']);
        dKeys.push([640, { x: sdX(def, HOME_U + 44), jump: 0, crouch: 0.44, lean: -0.095, rot: -0.065, flash: 0.2, ghost: 0.35, guard: 0, atk: 0 }, 'out']);
        dKeys.push([900, { x: sdX(def, HOME_U + 36), crouch: 0.30, lean: 0.02, rot: -0.04, flash: 0, ghost: 0, atk: 0 }, 'inout']);
        dKeys.push([1280, { x: sdX(def, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, guard: 0, aura: 0.16, atk: 0 }, 'sine']);
      }
      rigScript(def, dKeys);      rigScript(def, dKeys);

      await waitUntil(T, 150); windupFx(att, aCol, true);
      await waitUntil(T, 260);
      SFX.whoosh(); addDustAt(rigX(att), G.groundY + 1, 9, att === 'L' ? -0.85 : 0.85, 1.25);
      addRing(rigX(att), G.groundY - 6 * k, 8, 58 * k, '#fde047', 340, 2.6);
      await waitUntil(T, 332); addDustAt(rigX(att), G.groundY + 1, 6, att === 'L' ? -0.5 : 0.5, 1.0);
      await waitUntil(T, 432); SFX.whoosh();
      if (!defHit) { playBasicVfx('guard_parry', { att: att, def: def, dur: 360, alpha: 0.82 }); }
      await waitUntil(T, 474); addSlash(att, 'heavy', aCol, aEnh); fireSig(att); playBasicVfx('heavy_cleave', { att: att, def: def, dur: 840 });
      await waitUntil(T, 482);
      if (defHit) {
        SFX.whoosh(); addDustAt(rigX(def), G.groundY + 1, 8, def === 'L' ? -0.85 : 0.85, 1.2);
        floatText('회피!', def === 'L' ? 30 : 70, 28, 'miss');
        addSparks(rigX(att), gy, 16, '#fbbf24', 300, 0, 620); addDustAt(rigX(att), gy, 10, 0, 1.4);
      } else {
        var cp1 = contactPoint(def, att);
        addRing(cp1.x, gy, 10, W * 0.26, '#fb923c', 440, 3.0); addRing(cp1.x, cp1.y, 5, 84 * k, '#fb923c', 440, 2.4);
        addCracks(cp1.x, gy, '#fdba74', 620, 88 * k);
        addSparks(cp1.x, cp1.y, 18, '#fbbf24', 420, 0, 620);
        addDustAt(cp1.x, gy, 16, 0, 1.6); addDustAt(cp1.x - 26 * k, gy, 10, -0.8, 1.4); addDustAt(cp1.x + 26 * k, gy, 10, 0.8, 1.4);
        addGlint(cp1.x, cp1.y, '#fff7d6', 280, 26);
        addFlash('#f97316', 0.06, 100); hitStop(85); addShake(9, 400);
        addZoom(0.060, cp1.x / W, 0.55, 400);
        SFX.clang(); SFX.hit(); SFX.boom(); floatText('방비 파쇄!', 50, 34, 'crit');
      }
      await waitUntil(T, 570); applyDuelNumbers(ev, newState);
      await waitUntil(T, 700); addDustAt(rigX(def), G.groundY + 1, 14, def === 'L' ? -1 : 1, 1.4);
      await waitUntil(T, 820); addDustAt(rigX(def), G.groundY + 1, 9, def === 'L' ? -1 : 1, 1.1);
      await waitUntil(T, 1120);
      if (finished) { finishAnim(ev); await waitUntil(T, 1580); }
      else { setNextCue(ev, newState); }
      return;
    }

    /* ─── 선수 필중 (속격 vs 강격) — 낮게 웅크린 예비동작 → 초고속 돌진 → 연속 참격 ─── */
    if (ct === '선수') {
      var qs = (myMove === '속격') ? 'L' : 'R', hs = other(qs);
      var qCol = qs === 'L' ? myColor : enColor, qEnh = qs === 'L' ? myEnh : enEnh;
      var hsHit = (hs === 'R') ? dodgeEn : dodgeMe;
      rigScript(qs, [
        [0, {}],
        [110, { x: sdX(qs, HOME_U + 12), crouch: 0.40, lean: -0.09, charge: 0.6, aura: 0.45, ghost: 0, jump: 0, guard: 0, atk: 0, scale: 1.04, rot: -0.04 }, 'inout'],
        [200, { x: sdX(qs, HOME_U + 20), crouch: 0.46, lean: -0.09, charge: 0.7, aura: 0.5, jump: 0, atk: 0, rot: -0.04 }, 'inout'],
        [300, { x: sdX(qs, STRIKE_U + 14), crouch: 0.18, lean: 0.12, charge: 0.2, aura: 0.6, ghost: 0.4, jump: 3, atk: 1, scale: 1.06, rot: 0.055 }, 'expo'],
        [380, { x: sdX(qs, STRIKE_U + 10), crouch: 0.26, lean: 0.10, charge: 0, ghost: 0.3, jump: 0, atk: 1, scale: 1.04, rot: 0.065 }, 'inout'],
        [520, { x: sdX(qs, STRIKE_U + 16), jump: 4, crouch: 0.32, lean: -0.13, ghost: 0.25, atk: 1, rot: -0.045 }, 'out'],
        [700, { x: sdX(qs, HOME_U + 12), jump: 0, crouch: 0.18, lean: 0.04, ghost: 0, aura: 0, atk: 0, rot: 0 }, 'inout'],
        [1060, { x: sdX(qs, HOME_U), crouch: 0.06, lean: 0.035, aura: 0.16, ghost: 0, atk: 0, scale: 1, rot: 0 }, 'sine']
      ]);
      var hKeys = [
        [0, {}],
        [150, { x: sdX(hs, HOME_U), crouch: 0.36, lean: -0.10, charge: 0.65, aura: 0.45, ghost: 0, atk: 0, guard: 0 }, 'inout'],
        [260, { x: sdX(hs, HOME_U + 6), crouch: 0.46, lean: -0.15, charge: 0.75, aura: 0.5, ghost: 0, atk: 0, rot: -0.05 }, 'inout']
      ];
      if (hsHit) {
        hKeys.push([335, { x: sdX(hs, DODGE_U), jump: 6, rot: -0.10, crouch: 0.30, lean: -0.15, ghost: 0.4, aura: 0, atk: 0 }, 'out']);
        hKeys.push([615, { jump: 0, rot: 0, x: sdX(hs, DODGE_U), crouch: 0.22, lean: 0.04, ghost: 0, atk: 0 }, 'in']);
        hKeys.push([940, { x: sdX(hs, HOME_U), crouch: 0.06, lean: 0.035, charge: 0, aura: 0.16, ghost: 0, atk: 0 }, 'sine']);
      } else {
        hKeys.push([332, { x: sdX(hs, HOME_U + 12), flash: 1, lean: -0.12, rot: -0.055, crouch: 0.40, charge: 0, jump: 5, ghost: 0.15, atk: 0 }, 'out']);
        hKeys.push([372, { flash: 0.25 }, 'sine']);
        hKeys.push([436, { x: sdX(hs, HOME_U + 42), jump: 0, lean: -0.10, rot: -0.06, crouch: 0.42, flash: 0.2, ghost: 0.3, atk: 0 }, 'out']);
        hKeys.push([720, { x: sdX(hs, HOME_U + 32), crouch: 0.24, lean: 0.03, rot: -0.03, flash: 0, ghost: 0, atk: 0 }, 'inout']);
        hKeys.push([1080, { x: sdX(hs, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, aura: 0.16, ghost: 0, charge: 0, atk: 0 }, 'sine']);
      }
      rigScript(hs, hKeys);      rigScript(hs, hKeys);

      await waitUntil(T, 120); windupFx(qs, qCol, false);
      await waitUntil(T, 215); SFX.whoosh(); dashFx(qs, qCol);
      await waitUntil(T, 285); addSlash(qs, 'quick', qCol, qEnh); fireSig(qs); SFX.whoosh();
      await waitUntil(T, 332);
      if (hsHit) {
        SFX.whoosh(); addDustAt(rigX(hs), G.groundY + 1, 8, hs === 'L' ? -0.85 : 0.85, 1.2);
        floatText('회피!', hs === 'L' ? 30 : 70, 28, 'miss');
      } else {
        var cp2 = contactPoint(hs, qs);
        addSparks(cp2.x, cp2.y, 16, '#67e8f9', 340, 0, 480); addSparks(cp2.x, cp2.y, 6, '#ffffff', 280, 0, 420);
        addRing(cp2.x, cp2.y, 5, 68 * k, '#67e8f9', 320, 2.2);
        addGlint(cp2.x, cp2.y, '#a5f3fc', 200, 13);
        hitStop(70); addShake(6, 280); addFlash('#ffffff', 0.07, 80);
        addZoom(0.048, cp2.x / W, 0.55, 320);
        SFX.hit(); SFX.clang(); floatText('선수 필중!', 50, 34, 'crit');
        addDustAt(rigX(hs), G.groundY + 1, 13, hs === 'L' ? -1 : 1, 1.35);
        playBasicVfx('quick_flurry', { att: qs, def: hs, dur: 740 });
      }
      await waitUntil(T, 420); applyDuelNumbers(ev, newState);
      await waitUntil(T, 560); addDustAt(rigX(hs), G.groundY + 1, 8, hs === 'L' ? -1 : 1, 1.05);
      await waitUntil(T, 1000);
      if (finished) { finishAnim(ev); await waitUntil(T, 1540); }
      else { setNextCue(ev, newState); }
      return;
    }

    /* ─── 반격 (방비 vs 속격) — 곡선 에너지 방패로 받아내기 → 전진 반격 돌진·관통 검기 ─── */
    if (ct === '반격') {
      var gsr = (myMove === '방비') ? 'L' : 'R', qa = other(gsr);
      var gCol = gsr === 'L' ? myColor : enColor, gEnh = gsr === 'L' ? myEnh : enEnh;
      var qaDodgedByGuard = (gsr === 'R') ? dodgeEn : dodgeMe;
      var qaCol = qa === 'L' ? myColor : enColor, qaEnh = qa === 'L' ? myEnh : enEnh;
      rigScript(qa, [
        [0, {}],
        [120, { x: sdX(qa, HOME_U + 10), crouch: 0.40, lean: -0.08, charge: 0.6, aura: 0.45, ghost: 0, jump: 0, guard: 0, atk: 0, scale: 1.03, rot: -0.05 }, 'inout'],
        [210, { x: sdX(qa, HOME_U + 18), crouch: 0.46, lean: -0.085, charge: 0.7, aura: 0.5, ghost: 0, atk: 0, rot: -0.045 }, 'inout'],
        [300, { x: sdX(qa, STRIKE_U + 14), crouch: 0.20, lean: 0.12, charge: 0.2, aura: 0.55, ghost: 0.4, jump: 3, atk: 1, scale: 1.06, rot: 0.055 }, 'expo'],
        [372, qaDodgedByGuard ? { x: sdX(qa, STRIKE_U + 16), crouch: 0.26, lean: 0.10, charge: 0, ghost: 0.25, jump: 0, atk: 1, rot: 0.06 } : { x: sdX(qa, STRIKE_U + 14), jump: 4, crouch: 0.30, lean: -0.12, rot: -0.06, charge: 0, ghost: 0.25, atk: 1 }, 'out'],
        [500, { x: sdX(qa, HOME_U + 14), jump: 0, crouch: 0.32, lean: -0.13, rot: -0.04, flash: qaDodgedByGuard ? 0 : 0.4, ghost: 0.15, atk: 0 }, 'out'],
        [578, { x: sdX(qa, HOME_U + 44), jump: 3, crouch: 0.42, lean: -0.11, rot: -0.065, flash: 1, ghost: 0.25, atk: 0 }, 'out'],
        [618, { flash: 0.3 }, 'sine'],
        [730, { x: sdX(qa, HOME_U + 56), jump: 0, crouch: 0.38, lean: -0.09, rot: -0.06, flash: 0.2, ghost: 0.3, atk: 0 }, 'out'],
        [1010, { x: sdX(qa, HOME_U + 44), crouch: 0.24, lean: 0.02, rot: -0.03, flash: 0, ghost: 0, atk: 0 }, 'inout'],
        [1380, { x: sdX(qa, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, aura: 0.16, ghost: 0, atk: 0, scale: 1 }, 'sine']
      ]);
      var gKeys = [
        [0, {}],
        [100, { x: sdX(gsr, HOME_U), crouch: 0.32, lean: 0.045, guard: 1, ghost: 0, charge: 0, atk: 0 }, 'sine'],
        [330, { x: sdX(gsr, HOME_U - 6), crouch: 0.40, lean: -0.02, guard: 1, atk: 0 }, 'out']
      ];
      if (qaDodgedByGuard) {
        gKeys.push([372, { x: sdX(gsr, HOME_U + 8), jump: 6, rot: -0.10, crouch: 0.32, lean: -0.12, guard: 0.3, ghost: 0.3, atk: 0 }, 'out']);
        gKeys.push([560, { x: sdX(gsr, HOME_U), jump: 0, rot: 0, crouch: 0.30, lean: 0.04, guard: 0.5, ghost: 0, atk: 0 }, 'in']);
      } else {
        gKeys.push([378, { x: sdX(gsr, HOME_U - 10), crouch: 0.42, lean: -0.06, guard: 0.7, ghost: 0, atk: 0 }, 'out']);
      }
      gKeys.push([420, { x: sdX(gsr, HOME_U + 10), crouch: 0.46, lean: -0.09, rot: -0.045, charge: 0.55, guard: 0.2, ghost: 0, atk: 0, jump: 0 }, 'inout']);
      gKeys.push([478, { x: sdX(gsr, HOME_U + 18), crouch: 0.50, lean: -0.095, rot: -0.045, charge: 0.65, guard: 0, atk: 0 }, 'inout']);
      gKeys.push([560, { x: sdX(gsr, STRIKE_U + 12), jump: 4, crouch: 0.20, lean: 0.12, rot: 0.06, charge: 0.15, guard: 0, ghost: 0.45, aura: 0.55, atk: 1, scale: 1.07 }, 'expo']);
      gKeys.push([625, { x: sdX(gsr, STRIKE_U + 10), jump: 0, crouch: 0.28, lean: 0.10, rot: 0.06, ghost: 0.2, atk: 1, scale: 1.04 }, 'out']);
      gKeys.push([920, { x: sdX(gsr, HOME_U + 14), crouch: 0.20, lean: 0.06, rot: 0.03, charge: 0, ghost: 0, aura: 0, atk: 1 }, 'inout']);
      gKeys.push([1320, { x: sdX(gsr, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, guard: 0, aura: 0.16, ghost: 0, atk: 0, scale: 1 }, 'sine']);
      rigScript(gsr, gKeys);      rigScript(gsr, gKeys);

      await waitUntil(T, 120); windupFx(qa, qaCol, false);
      await waitUntil(T, 210); SFX.whoosh(); dashFx(qa, qaCol);
      await waitUntil(T, 278); addSlash(qa, 'quick', qaCol, qaEnh); SFX.whoosh();
      await waitUntil(T, 358);
      if (qaDodgedByGuard) {
        SFX.whoosh(); addDustAt(rigX(gsr), G.groundY + 1, 8, gsr === 'L' ? -0.85 : 0.85, 1.2);
        floatText('회피!', gsr === 'L' ? 30 : 70, 28, 'miss');
      } else {
        var pcp = contactPoint(gsr, qa);
        addSlash(gsr, 'guard', '#3b82f6', gEnh);
        playBasicVfx('guard_parry', { att: qa, def: gsr, dur: 640 });
        addRing(pcp.x, pcp.y, 8, 66 * k, '#93c5fd', 360, 2.2);
        addSparks(pcp.x, pcp.y, 12, '#bfdbfe', 300, 0, 460); addSparks(pcp.x, pcp.y, 5, '#ffffff', 340, 0, 300);
        addGlint(pcp.x, pcp.y, '#bfdbfe', 220, 14);
        addFlash('#93c5fd', 0.06, 90); SFX.parry(); hitStop(65); addShake(4, 220);
        floatText('받아냈다!', gsr === 'L' ? 30 : 70, 30, 'skill');
      }
      await waitUntil(T, 420); windupFx(gsr, gCol, true);
      await waitUntil(T, 482); SFX.whoosh(); dashFx(gsr, gCol);
      await waitUntil(T, 548); addSlash(gsr, 'thrust', gCol, gEnh); fireSig(gsr); SFX.whoosh();
      await waitUntil(T, 578);
      var cp4 = contactPoint(qa, gsr);
      addSparks(cp4.x, cp4.y, 14, '#bfdbfe', 330, 0, 480); addSparks(cp4.x, cp4.y, 6, '#ffffff', 300, 0, 420);
      addRing(cp4.x, cp4.y, 5, 72 * k, '#93c5fd', 360, 2.2);
      SFX.clang(); SFX.hit(); hitStop(75); addShake(7, 300); addFlash('#93c5fd', 0.06, 100);
      addZoom(0.056, cp4.x / W, 0.52, 380);
      floatText('반격!', 50, 34, 'skill');
      addDustAt(rigX(qa), G.groundY + 1, 14, qa === 'L' ? -1 : 1, 1.4);
      await waitUntil(T, 660);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 780); addDustAt(rigX(qa), G.groundY + 1, 10, qa === 'L' ? -1 : 1, 1.15);
      await waitUntil(T, 820); addDustAt(rigX(qa), G.groundY + 1, 7, qa === 'L' ? -1 : 1, 0.95);
      await waitUntil(T, 1180);
      if (finished) { finishAnim(ev); await waitUntil(T, 1600); }
      else { setNextCue(ev, newState); }
      return;
    }

    /* ─── 일반 타격 (안전망) ─── */
    var atkSide = (myMove === '강격' || myMove === '속격' || myMove === '필살기') ? 'L' : 'R';
    var dSide = other(atkSide);
    var atkCol = atkSide === 'L' ? myColor : enColor;
    rigScript(atkSide, [
      [0, {}],
      [130, { x: sdX(atkSide, HOME_U + 12), crouch: 0.38, lean: -0.09, charge: 0.65, aura: 0.5, ghost: 0, jump: 0, guard: 0, atk: 0, scale: 1.03, rot: -0.04 }, 'inout'],
      [240, { x: sdX(atkSide, HOME_U + 20), crouch: 0.44, lean: -0.09, charge: 0.75, aura: 0.55, jump: 0, atk: 0, rot: -0.04 }, 'inout'],
      [340, { x: sdX(atkSide, STRIKE_U + 14), crouch: 0.20, lean: 0.12, charge: 0, aura: 0.6, jump: 4, ghost: 0.4, atk: 1, scale: 1.05, rot: 0.055 }, 'expo'],
      [420, { x: sdX(atkSide, STRIKE_U + 10), crouch: 0.28, lean: 0.10, rot: 0.065, jump: 0, ghost: 0.25, atk: 1, scale: 1.03 }, 'out'],
      [560, { x: sdX(atkSide, STRIKE_U + 12), crouch: 0.34, lean: 0.08, rot: 0.05, ghost: 0.1, atk: 1 }, 'out'],
      [840, { x: sdX(atkSide, HOME_U + 14), crouch: 0.22, lean: 0.04, rot: 0.02, ghost: 0, aura: 0, atk: 1 }, 'inout'],
      [1220, { x: sdX(atkSide, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, charge: 0, aura: 0.16, jump: 0, ghost: 0, atk: 0, scale: 1 }, 'sine']
    ]);
    var dodgeDef2 = (dSide === 'R') ? dodgeEn : dodgeMe;
    if (dodgeDef2) {
      rigScript(dSide, [
        [0, {}],
        [250, { x: sdX(dSide, HOME_U), crouch: 0.30, lean: 0.04, guard: 0.6, charge: 0, ghost: 0, atk: 0 }, 'sine'],
        [345, { x: sdX(dSide, DODGE_U), jump: 6, rot: -0.10, crouch: 0.30, lean: -0.15, guard: 0, ghost: 0.4, atk: 0 }, 'out'],
        [610, { jump: 0, rot: 0, x: sdX(dSide, DODGE_U), crouch: 0.22, lean: 0.04, ghost: 0, atk: 0 }, 'in'],
        [940, { x: sdX(dSide, HOME_U), crouch: 0.06, lean: 0.035, ghost: 0, aura: 0.16, atk: 0 }, 'sine']
      ]);
    } else {
      rigScript(dSide, [
        [0, {}],
        [250, { x: sdX(dSide, HOME_U), crouch: 0.30, lean: 0.04, guard: 0.6, charge: 0, ghost: 0, atk: 0 }, 'sine'],
        [345, { x: sdX(dSide, HOME_U + 8), crouch: 0.42, lean: -0.115, rot: -0.06, guard: 0.1, flash: 1, ghost: 0, atk: 0 }, 'out'],
        [385, { flash: 0.25 }, 'sine'],
        [460, { x: sdX(dSide, HOME_U + 42), jump: 0, crouch: 0.40, lean: -0.095, rot: -0.065, flash: 0.2, ghost: 0.3, guard: 0, atk: 0 }, 'out'],
        [740, { x: sdX(dSide, HOME_U + 32), crouch: 0.24, lean: 0.04, rot: -0.03, flash: 0, ghost: 0, atk: 0 }, 'inout'],
        [1060, { x: sdX(dSide, HOME_U), crouch: 0.06, lean: 0.035, rot: 0, guard: 0, aura: 0.16, ghost: 0, atk: 0 }, 'sine']
      ]);
    }
    await waitUntil(T, 130); windupFx(atkSide, atkCol, true);
    await waitUntil(T, 250); SFX.whoosh(); dashFx(atkSide, atkCol);
    await waitUntil(T, 320); addSlash(atkSide, myMove === '속격' || enMove === '속격' ? 'quick' : 'heavy', atkCol, atkSide === 'L' ? myEnh : enEnh); fireSig(atkSide);
    var basicMv = atkSide === 'L' ? myMove : enMove;
    if (basicMv === '강격') { playBasicVfx('heavy_cleave', { att: atkSide, def: dSide, dur: 800 }); }
    else if (basicMv === '속격') { playBasicVfx('quick_flurry', { att: atkSide, def: dSide, dur: 720 }); }
    else if (basicMv === '방비') { playBasicVfx('guard_parry', { att: atkSide, def: dSide, dur: 640 }); }
    await waitUntil(T, 348);
    if (dodgeDef2) { SFX.whoosh(); addDustAt(rigX(dSide), G.groundY + 1, 8, dSide === 'L' ? -0.85 : 0.85, 1.2); }
    else {
      var cp5 = contactPoint(dSide, atkSide);
      addSparks(cp5.x, cp5.y, 16, '#fca5a5', 330, 0, 480); addRing(cp5.x, cp5.y, 5, 66 * k, '#fca5a5', 320, 2.2);
      hitStop(70); addShake(6, 280); addFlash('#ffffff', 0.07, 80); addZoom(0.050, cp5.x / W, 0.55, 340); SFX.hit(); SFX.clang();
      addDustAt(rigX(dSide), G.groundY + 1, 12, dSide === 'L' ? -1 : 1, 1.3);
    }
    await waitUntil(T, 430); applyDuelNumbers(ev, newState);
    await waitUntil(T, 1020);
    if (finished) { finishAnim(ev); await waitUntil(T, 1560); }
    else { setNextCue(ev, newState); }
  }

  async function doDuelStart(tier, opponent) {
    if (S.busy) { return; }
    S.busy = true; ac();
    var d = await api('/전장/duel/start', { tier: tier || '', opponent: opponent || '' });
    S.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || '도전할 수 없습니다.'; SFX.tick(); return; }
    S.state = d.state; S.base = d.state; clearVFX(); resetRigsForNewDuel(); renderAll();
    $('duelLog').textContent = (d.state.duel.enemy_cue || '적이 검을 뽑아 들었습니다…') + '\\n무공을 고르십시오: 강격 / 방비 / 속격';
    $('duelEnd').classList.add('hidden');
    var G = geom(Wpx(), Hpx());
    SFX.whoosh();
    addRing(G.w * 0.5, G.groundY - Hpx() * 0.2, 10, Hpx() * 0.32, '#fbbf24', 560, 3);
    addDustAt(rigX('L'), G.groundY + 1, 6, 1, 0.8);
    addDustAt(rigX('R'), G.groundY + 1, 6, -1, 0.8);
  }
  async function doDuelMove(move) {
    if (S.busy) { return; }
    S.busy = true; ac();
    var d = await api('/전장/duel/move', { move: move });
    if (!d.ok) { S.busy = false; $('duelLog').textContent = d.error || '지금은 쓸 수 없습니다.'; SFX.tick(); return; }
    await playDuelEvent(d.event, d.state);
    S.busy = false;
    renderHeader();
    if (d.state.duel.finished) { renderDuel(); }
    else { syncRigs(); }
  }
  async function doDuelForfeit() {
    if (S.busy) { return; }
    S.busy = true;
    var d = await api('/전장/duel/forfeit', {});
    S.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || ''; return; }
    if (d.event) { await playDuelEvent(d.event, d.state); S.base = d.state; renderAll(); }
    else { S.state = d.state; S.base = d.state; renderAll(); }
  }

  async function doSummon() {
    if (S.busy) { return; }
    S.busy = true;
    var d = await api('/전장/summon', {});
    S.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || ''; return; }
    S.state = d.state; S.base = d.state; renderAll(); $('duelLog').textContent = d.message || '';
    SFX.win(); addFlash('#fde68a', 0.35, 400);
  }


  /* ══════════ [v1.8.4] ⚡ 실시간 유저 대결 방 — 생성/입장/수 제출/1.2s 폴링/30초 타이머 ══════════ */
  var PVP = { code: null, room: null, duel: null, phase: 'lobby', lastPlayedRound: 0, playing: false,
              fetching: false, busy: false, lockedMove: null, timerEnd: 0, poll: null, lobbyPoll: null,
              oppName: '' };

  function pvpLive() { return !!PVP.code && !!PVP.room && PVP.room.status === 'active'; }

  function buildPvpView(d) {
    var vs = {};
    if (S.base) { for (var k in S.base) { vs[k] = S.base[k]; } }
    vs.duel = d || {};
    if (!vs.me && S.state && S.state.me) { vs.me = S.state.me; }
    return vs;
  }

  function pvpStopPoll() { if (PVP.poll) { clearInterval(PVP.poll); PVP.poll = null; } }
  function pvpStartPoll() { pvpStopPoll(); PVP.poll = setInterval(pvpPollTick, 1200); }

  function pvpPollTick() {
    if (!PVP.code || document.hidden || PVP.playing || PVP.fetching || PVP.busy) { return; }
    if (PVP.room && PVP.room.status === 'finished') { return; }
    PVP.fetching = true;
    fetch('/전장/pvp/state?code=' + encodeURIComponent(PVP.code), { credentials: 'same-origin' })
      .then(function (r) { if (r.status === 401) { location.reload(); return null; } return r.json().catch(function () { return { ok: false, error: 'bad_json' }; }); })
      .then(function (d) { PVP.fetching = false; if (d) { return pvpApply(d); } })
      .catch(function () { PVP.fetching = false; });
  }

  async function pvpApply(d) {
    if (!d || !d.ok) {
      if (d && (d.error === 'room_not_found' || d.error === 'not_participant')) {
        $('duelLog').textContent = d.message || '방이 종료되었습니다.';
        pvpLeaveRoom();
      }
      return;
    }
    if (d.csrf) { S.csrf = d.csrf; }
    if (d.state) { S.base = d.state; }
    var prevStatus = PVP.room ? PVP.room.status : '';
    var rm = d.room || null;
    PVP.room = rm;
    if (rm && rm.status === 'waiting') {
      PVP.phase = 'waiting';
      PVP.duel = null;
      if (S.base) { S.state = S.base; renderHeader(); }
      renderPvp();
      return;
    }
    PVP.phase = (rm && rm.status === 'finished') ? 'finished' : 'live';
    if (d.duel) { PVP.duel = d.duel; }
    if (PVP.duel) { S.state = buildPvpView(PVP.duel); if (S.base) { S.base.duel = PVP.duel; } }
    if (PVP.duel && PVP.duel.opp_name) { PVP.oppName = PVP.duel.opp_name; }
    if ((prevStatus === 'waiting' || !prevStatus) && rm && rm.status === 'active') {
      // 대결 시작 순간 — 리그 초기화 + 시작 연출 (호스트 대기 → 게스트 입장 감지 포함)
      resetRigsForNewDuel();
      syncRigs();
      PVP.lastPlayedRound = Math.max(0, (rm.round || 1) - 1);
      var G0 = geom(Wpx(), Hpx());
      SFX.whoosh();
      addRing(G0.w * 0.5, G0.groundY - Hpx() * 0.2, 10, Hpx() * 0.32, '#38bdf8', 560, 3);
      addDustAt(rigX('L'), G0.groundY + 1, 6, 1, 0.8);
      addDustAt(rigX('R'), G0.groundY + 1, 6, -1, 0.8);
    } else {
      syncRigs();
    }
    if (rm) { PVP.timerEnd = performance.now() + Math.max(0, Math.round((rm.turn_remaining || 0) * 1000)); }
    if (S.base) { renderHeader(); }
    var ev = d.event;
    if (ev && ev.round != null && ev.round > PVP.lastPlayedRound && !PVP.playing) {
      PVP.playing = true;
      PVP.lastPlayedRound = ev.round;
      if (PVP.duel) { S.state = buildPvpView(PVP.duel); }
      try { await playDuelEvent(ev, S.state); } catch (e) {}
      PVP.playing = false;
      PVP.lockedMove = null;
      if (PVP.room && PVP.room.status === 'finished') { PVP.phase = 'finished'; }
    }
    renderPvp();
    if (PVP.room && PVP.room.status === 'finished') { pvpStopPoll(); }
    else if (PVP.room && PVP.room.status === 'active') { if (!PVP.poll) { pvpStartPoll(); } }
  }

  function pvpTimerText(rm) {
    var left = Math.max(0, (PVP.timerEnd - performance.now()) / 1000);
    return { left: left, text: '⏱ ' + Math.ceil(left) + '초' + (rm.my_submitted ? ' · 선택 완료' : '') };
  }

  function updatePvpTimer() {
    var rm = PVP.room;
    if (!rm || rm.status !== 'active') {
      if ($('pvpTimerBar')) { $('pvpTimerBar').style.width = '0%'; }
      if ($('pvpTimerTxt')) { $('pvpTimerTxt').textContent = ''; }
      return;
    }
    var tt = pvpTimerText(rm);
    $('pvpTimerBar').style.width = clamp(tt.left / 30 * 100, 0, 100).toFixed(1) + '%';
    $('pvpTimerTxt').textContent = tt.text;
  }

  function renderPvpLobby() {
    var rooms = (S.base && S.base.pvp_rooms) || [];
    var countEl = $('pvpRoomCount');
    if (countEl) { countEl.textContent = rooms.length ? '(' + rooms.length + ')' : ''; }
    var listEl = $('pvpRoomList');
    if (!listEl) { return; }
    if (!rooms.length) {
      listEl.innerHTML = '<div class="mini">열린 대기방이 없습니다 — 방을 만들어 상대를 기다려 보십시오.</div>';
      return;
    }
    var h = '';
    rooms.forEach(function (r) {
      h += '<div class="pvpRoom">' +
        '<span class="pr-code">' + esc(r.code) + '</span>' +
        '<span class="pr-info"><b>' + esc(r.host_name) + '</b> <small>[' + esc(r.host_faction || '') + ']</small><br>' +
        esc(r.general) + ' · ' + esc(r.weapon) + ' +' + (r.enhance || 0) + '강</span>' +
        (r.mine ? '<span class="pr-mine">내 방</span>' : '<button data-pvpjoin="' + esc(r.code) + '">참가</button>') +
        '</div>';
    });
    listEl.innerHTML = h;
  }

  function applyPvpCards(d, rm) {
    setHp('l', d.my_hp || 0, d.my_max_hp || 1);
    setHp('r', d.enemy_hp || 0, d.enemy_max_hp || 1);
    $('lQi').innerHTML = orbHtml(d.my_qi || 0, 3);
    $('rQi').innerHTML = orbHtml(d.enemy_qi || 0, 3);
    $('lName').textContent = d.my_name || '';
    $('rName').textContent = d.opp_name || '적장';
    $('lGen').textContent = String(d.my_label || '무명 도객').replace(/ Lv\\.[0-9]+/, '').replace(' ⭐공명', ' ⭐');
    $('lGen').style.color = d.my_color || '#86efac';
    $('lGen').title = d.my_label || '';
    $('rGen').textContent = String(d.opp_label || '무명 도객').replace(/ Lv\\.[0-9]+/, '').replace(' ⭐공명', ' ⭐');
    $('rGen').style.color = d.enemy_color || '#fca5a5';
    $('rGen').title = d.opp_label || '';
    $('lWeapon').textContent = (d.my_weapon || '') + ' +' + (d.my_enhance || 0) + '강';
    $('rWeapon').textContent = (d.enemy_weapon || '') + ' +' + (d.enemy_enhance || 0) + '강';
    $('lSkill').textContent = '🗡 ' + (d.my_ws_skill || '') + (d.my_skill ? ' · 👑 ' + d.my_skill : '');
    $('lSkill').style.color = d.my_ws_color || '#93c5fd';
    $('rSkill').textContent = (d.enemy_ws_skill ? '🗡 ' + d.enemy_ws_skill + ' · ' : '') + (d.enemy_skill ? '👑 ' + d.enemy_skill : '');
    $('rSkill').style.color = '#fca5a5';
  }

  function renderPvpEnd(d, rm) {
    var res = d.result;
    var title = res === 'win' ? '🏆 승리!' : (res === 'forfeit' ? '🏳️ 기권' : (res === 'draw' ? '🤝 무승부' : '💀 패배…'));
    var rw = d.reward || {};
    var html = '<div class="endBox"><b>' + title + '</b> — ' + esc(d.opp_name || '') + '와의 실시간 대결';
    if (res === 'forfeit') { html += ' · (기권 — 검·영지·병력 손실 없음)'; }
    if (rw.gold) { html += ' · +' + esc(fmtWon(rw.gold)); }
    if (rw.xp) { html += '<br>장군 XP +' + rw.xp + (rw.level_ups ? ' · 레벨업 +' + rw.level_ups : ''); }
    if (rw.week_score) { html += ' · 주간 3국 점수 +' + rw.week_score; }
    html += ratingCardHtml(rw);
    html += '<div class="pvpEndRow">' +
      '<button class="btn go" data-pvpback="1">↩️ 대기실로</button>' +
      '<button class="btn ghost" data-pvprematch="1">🔁 같은 상대 한 판 더</button></div></div>';
    $('pvpEndBox').innerHTML = html;
    $('duelLog').textContent = (res === 'win' ? '🏆 승리! ' : (res === 'draw' ? '🤝 무승부. ' : (res === 'forfeit' ? '🏳️ 기권. ' : '💀 패배… '))) +
      (d.opp_name || '') + '와의 실시간 대결이 끝났습니다.';
  }

  function renderPvp() {
    if (!$('pvpPanel')) { return; }
    var inRoom = !!PVP.code && !!PVP.room;
    if (!inRoom) {
      $('pvpLobby').classList.remove('hidden');
      $('pvpWaiting').classList.add('hidden');
      $('pvpLiveInfo').classList.add('hidden');
      $('pvpEndBox').classList.add('hidden');
      $('pvpEndBox').innerHTML = '';
      renderPvpLobby();
      return;
    }
    var rm = PVP.room, d = PVP.duel || {};
    var st = rm.status;
    $('pvpLobby').classList.add('hidden');
    $('pvpWaiting').classList.toggle('hidden', st !== 'waiting');
    $('pvpLiveInfo').classList.toggle('hidden', st === 'waiting' || st === 'finished');
    $('pvpEndBox').classList.toggle('hidden', st !== 'finished');
    if (st === 'waiting') {
      $('pvpWaitCodeVal').textContent = rm.code;
      $('pvpWaitInfo').textContent = '코드를 상대에게 알려 주거나 초대 링크를 보내십시오. 상대가 입장하면 바로 시작됩니다. (하루 10회는 대결 시작 시 1회 차감)';
      $('duelLog').textContent = '⏳ 방 ' + rm.code + ' — 상대 주군 입장 대기 중...';
      $('duelPicker').classList.add('hidden');
      $('duelControls').classList.add('hidden');
      $('duelEnd').classList.add('hidden');
      return;
    }
    if (!PVP.duel) { return; }
    $('duelPicker').classList.add('hidden');
    var active = st === 'active';
    $('duelControls').classList.toggle('hidden', !active);
    $('duelEnd').classList.add('hidden');
    applyPvpCards(d, rm);
    updatePvpTimer();
    if (active) {
      var locked = !!rm.my_submitted || PVP.playing;
      var qi = d.my_qi || 0;
      $('bHeavy').disabled = locked; $('bGuard').disabled = locked; $('bQuick').disabled = locked;
      $('bUlt').disabled = locked || qi < 3;
      $('bUlt').classList.toggle('ready', !locked && qi >= 3);
      ['bHeavy', 'bGuard', 'bQuick', 'bUlt'].forEach(function (id) { $(id).classList.remove('locked'); });
      if (rm.my_submitted && rm.my_move) {
        var mid = rm.my_move === '강격' ? 'bHeavy' : (rm.my_move === '방비' ? 'bGuard' : (rm.my_move === '속격' ? 'bQuick' : 'bUlt'));
        $(mid).classList.add('locked');
      }
      $('pvpRoundTxt').textContent = 'ROUND ' + (rm.round || 1);
      var badge = $('pvpOppBadge');
      if (rm.opp_submitted) { badge.textContent = '상대 선택 완료!'; badge.classList.add('ready'); }
      else { badge.textContent = '상대가 수를 고르는 중...'; badge.classList.remove('ready'); }
      $('cueBox').textContent = rm.my_submitted ? ('선택 완료: ' + (rm.my_move || '') + ' — 상대를 기다리는 중...') : '무공을 고르십시오 — 양쪽 선택이 끝나면 합이 판정됩니다.';
      $('cueBox').className = 'cueBox';
      $('roundBadge').textContent = 'ROUND ' + (rm.round || 1);
      $('pvpNearTxt').innerHTML = '실시간 대결 중 · <b>' + esc(d.my_name || '') + '</b> vs <b>' + esc(d.opp_name || '') + '</b> · 코드 <b>' + esc(rm.code) + '</b>';
    } else if (st === 'finished') {
      $('cueBox').textContent = '';
      $('roundBadge').textContent = d.result === 'win' ? '승리!' : (d.result === 'forfeit' ? '기권' : (d.result === 'draw' ? '무승부' : '패배…'));
      renderPvpEnd(d, rm);
    }
  }

  function pvpLobbyTick() {
    if (PVP.code || document.hidden || S.tab !== 'duel' || PVP.busy) { return; }
    fetch('/전장/pvp/rooms', { credentials: 'same-origin' })
      .then(function (r) { if (r.status === 401) { return null; } return r.json().catch(function () { return null; }); })
      .then(function (d) {
        if (d && d.ok && S.base && !PVP.code) {
          S.base.pvp_rooms = d.rooms || [];
          S.base.pvp_my_room = d.my_room || null;
          renderPvpLobby();
        }
      }).catch(function () {});
  }

  function pvpCopyFallback(text) {
    try {
      var ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta);
    } catch (e) {}
  }
  function pvpCopy(text, msg) {
    if (!text) { return; }
    var done = function () { $('duelLog').textContent = '📋 ' + msg + (msg.indexOf(text) >= 0 ? '' : ' ' + text); SFX.tick(); };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(function () { pvpCopyFallback(text); done(); });
        return;
      }
    } catch (e) {}
    pvpCopyFallback(text); done();
  }

  function pvpEnterRoom(code) {
    PVP.code = code; PVP.phase = 'waiting'; PVP.lockedMove = null; PVP.lastPlayedRound = 0;
    PVP.room = null; PVP.duel = null;
    PVP.fetching = true;
    fetch('/전장/pvp/state?code=' + encodeURIComponent(code), { credentials: 'same-origin' })
      .then(function (r) { if (r.status === 401) { location.reload(); return null; } return r.json().catch(function () { return { ok: false, error: 'bad_json' }; }); })
      .then(function (d) { PVP.fetching = false; if (d) { return pvpApply(d); } })
      .catch(function () { PVP.fetching = false; });
    pvpStartPoll();
  }

  function pvpLeaveRoom() {
    pvpStopPoll();
    PVP.code = null; PVP.room = null; PVP.duel = null; PVP.phase = 'lobby';
    PVP.lockedMove = null; PVP.lastPlayedRound = 0; PVP.timerEnd = 0;
    $('pvpEndBox').classList.add('hidden');
    $('pvpEndBox').innerHTML = '';
    $('duelLog').textContent = '대결을 시작하십시오.';
    loadState();
  }

  async function pvpCreate() {
    if (PVP.busy) { return; }
    PVP.busy = true; ac();
    var d = await api('/전장/pvp/create', {});
    PVP.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || '방을 만들 수 없습니다.'; SFX.tick(); return; }
    if (d.csrf) { S.csrf = d.csrf; }
    if (d.state) { S.base = d.state; S.state = S.base; renderHeader(); }
    PVP.code = d.room.code; PVP.room = null; PVP.duel = null; PVP.phase = 'waiting';
    PVP.lastPlayedRound = 0; PVP.lockedMove = null;
    await pvpApply(d);
    pvpStartPoll();
  }

  async function pvpJoin(code) {
    code = String(code || '').trim().toUpperCase();
    if (!/^[A-Z0-9]{4}$/.test(code)) { $('duelLog').textContent = '방 코드는 영문 대문자/숫자 4자리입니다.'; SFX.tick(); return; }
    if (PVP.busy) { return; }
    PVP.busy = true; ac();
    var d = await api('/전장/pvp/join', { code: code });
    PVP.busy = false;
    if (!d.ok) {
      if (d.reason === 'self_join') { pvpEnterRoom(code); return; }
      $('duelLog').textContent = d.error || '입장할 수 없습니다.'; SFX.tick(); return;
    }
    if (d.csrf) { S.csrf = d.csrf; }
    if (d.state) { S.base = d.state; }
    PVP.code = d.room.code; PVP.room = null; PVP.duel = null; PVP.phase = 'live';
    PVP.lastPlayedRound = 0; PVP.lockedMove = null;
    pvpStopPoll();
    await pvpApply(d);
    pvpStartPoll();
  }

  async function pvpCancel() {
    if (!PVP.code || PVP.busy) { return; }
    PVP.busy = true;
    var d = await api('/전장/pvp/cancel', { code: PVP.code });
    PVP.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || ''; return; }
    if (d.csrf) { S.csrf = d.csrf; }
    if (d.state) { S.base = d.state; }
    pvpLeaveRoom();
  }

  async function pvpMove(move) {
    if (!PVP.code || PVP.busy || PVP.playing) { return; }
    if (!PVP.room || PVP.room.status !== 'active' || PVP.room.my_submitted) { return; }
    PVP.busy = true; ac();
    var d = await api('/전장/pvp/move', { code: PVP.code, move: move });
    PVP.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || '지금은 쓸 수 없습니다.'; SFX.tick(); return; }
    if (d.csrf) { S.csrf = d.csrf; }
    if (d.state) { S.base = d.state; }
    PVP.lockedMove = move;
    await pvpApply(d);
  }

  async function pvpForfeit() {
    if (!PVP.code || PVP.busy) { return; }
    PVP.busy = true;
    var d = await api('/전장/pvp/forfeit', { code: PVP.code });
    PVP.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || ''; return; }
    await pvpApply(d);
  }

  function pvpRematch() {
    var opp = PVP.oppName || '';
    PVP.oppName = opp;
    pvpLeaveRoom();
    setTimeout(function () {
      var rooms = (S.base && S.base.pvp_rooms) || [];
      var target = '';
      for (var i = 0; i < rooms.length; i++) { if (rooms[i].host_name === opp && !rooms[i].mine) { target = rooms[i].code; break; } }
      if (target) { pvpJoin(target); } else { pvpCreate(); }
    }, 350);
  }

  function pvpBootRestore() {
    try { var pin = $('pvpCodeInput'); if (pin) { pin.setAttribute('place' + 'hol' + 'der', '방 코드 4자리'); } } catch (e) {}
    var q = '';
    try { q = (new URLSearchParams(location.search).get('room') || '').trim().toUpperCase(); } catch (e) { q = ''; }
    if (!/^[A-Z0-9]{4}$/.test(q)) { q = ''; }
    var my = (S.base && S.base.pvp_my_room) || null;
    if (q) {
      $('pvpCodeInput').value = q;
      if (my && my.code === q) { pvpEnterRoom(q); return; }
      pvpJoin(q);
      return;
    }
    if (my && my.code) { pvpEnterRoom(my.code); }
  }

  /* ── 이벤트 바인딩 ── */
  function bind() {
    document.querySelectorAll('.tab').forEach(function (t) { t.addEventListener('click', function () { showTab(t.getAttribute('data-tab')); }); });
    $('bHeavy').addEventListener('click', function () { if (pvpLive()) { pvpMove('강격'); } else { doDuelMove('강격'); } });
    $('bGuard').addEventListener('click', function () { if (pvpLive()) { pvpMove('방비'); } else { doDuelMove('방비'); } });
    $('bQuick').addEventListener('click', function () { if (pvpLive()) { pvpMove('속격'); } else { doDuelMove('속격'); } });
    $('bUlt').addEventListener('click', function () { if (pvpLive()) { pvpMove('필살기'); } else { doDuelMove('필살기'); } });
    $('bForfeit').addEventListener('click', function () { if (pvpLive()) { pvpForfeit(); } else { doDuelForfeit(); } });
    $('bNewDuel').addEventListener('click', function () {
      if (PVP.code) { pvpLeaveRoom(); return; }
      $('duelPicker').classList.remove('hidden'); $('duelControls').classList.add('hidden');
    });
    document.addEventListener('click', function (e) {
      var rs = e.target.closest ? e.target.closest('[data-rank-sub]') : null;
      if (rs) { showRankSub(rs.getAttribute('data-rank-sub')); return; }
      var t = e.target.closest ? e.target.closest('[data-tier]') : null;
      if (t) { doDuelStart(t.getAttribute('data-tier'), ''); return; }
      var o = e.target.closest ? e.target.closest('[data-opp]') : null;
      if (o) { doDuelStart('', o.getAttribute('data-opp')); return; }
      var pj = e.target.closest ? e.target.closest('[data-pvpjoin]') : null;
      if (pj) { ac(); pvpJoin(pj.getAttribute('data-pvpjoin')); return; }
      var pb = e.target.closest ? e.target.closest('[data-pvpback]') : null;
      if (pb) { pvpLeaveRoom(); return; }
      var pr = e.target.closest ? e.target.closest('[data-pvprematch]') : null;
      if (pr) { pvpRematch(); return; }
    });
    if ($('bPvpCreate')) {
      $('bPvpCreate').addEventListener('click', pvpCreate);
      $('bPvpRefresh').addEventListener('click', function () { renderPvpLobby(); loadState(); });
      $('bPvpJoin').addEventListener('click', function () { pvpJoin($('pvpCodeInput').value); });
      $('pvpCodeInput').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); pvpJoin($('pvpCodeInput').value); } });
      $('bPvpCopyCode').addEventListener('click', function () { if (PVP.room) { pvpCopy(PVP.room.code, '방 코드를 복사했습니다:'); } });
      $('bPvpCopyLink').addEventListener('click', function () { if (PVP.room) { pvpCopy(location.origin + PVP.room.invite_url, '초대 링크를 복사했습니다.'); } });
      $('bPvpCancel').addEventListener('click', pvpCancel);
    }
    setInterval(updatePvpTimer, 200);
    PVP.lobbyPoll = setInterval(pvpLobbyTick, 2500);
    document.addEventListener('visibilitychange', function () { if (!document.hidden && PVP.code && !PVP.playing && !PVP.fetching) { pvpPollTick(); } });
    var bs = $('bSummon');
    if (bs) { bs.addEventListener('click', doSummon); }
    $('sndBtn').addEventListener('click', function () { S.sound = !S.sound; $('sndBtn').textContent = S.sound ? '🔊' : '🔇'; if (S.sound) { ac(); SFX.tick(); } });
    window.addEventListener('resize', function () { lastCssW = 0; ARENA_BG.cv = null; syncRigs(); });
  }

  function boot() {
    initRigs();
    preloadSprites();
    duelCv = $('duelCanvas'); duelCtx = duelCv.getContext('2d');
    bind();
    requestAnimationFrame(loop);
    loadState().then(function () {
      if (S.state && S.state.duel && S.state.duel.active) {
        var d = S.state.duel;
        $('duelLog').textContent = (d.enemy_cue || '') + '\\nROUND ' + (d.round || 1) + ' — 무공을 고르십시오.';
      }
      pvpBootRestore();
    });
  }
  window.__arenaV200 = {
    playSkillVfx: playSkillVfx, playUltVfx: playUltVfx, choreoSkill: choreoSkill, choreoUlt: choreoUlt,
    skillNames: function () { return ['청룡 파천참', '흑사 연환돌', '화극 파쇄격', '뇌정 반격파', '태양 삼연광']; },
    ultNames: function () { return ['천하무쌍격', '단기구주', '적벽화검', '청룡언월참']; }
  };
  window.__arenaV210 = {
    spriteKeys: VFX_SPRITE_LIST,
    sigSprite: SIG_SPRITE,
    spriteLoaded: function () {
      var o = {};
      for (var i = 0; i < VFX_SPRITE_LIST.length; i++) { var k = VFX_SPRITE_LIST[i]; o[k] = !!(VFX_IMG[k] && VFX_IMG[k].naturalWidth); }
      return o;
    },
    playSkillVfx: playSkillVfx, playUltVfx: playUltVfx, drawVfxSprite: drawVfxSprite
  };
  window.__arenaV220 = {
    spriteKeys: SPRITE_KEYS,
    vfxKeys: VFX_SPRITE_LIST,
    stageSrc: STAGE_SCENE_SRC,
    sigSprite: SIG_SPRITE,
    stage: function () { return { key: ARENA_STAGE.key, label: ARENA_STAGE.label, imgLoaded: !!(ARENA_SCENE_IMGS[ARENA_STAGE.key] && ARENA_SCENE_IMGS[ARENA_STAGE.key].naturalWidth) }; },
    spriteLoaded: function () {
      var o = { idle: {}, atk: {} };
      for (var i = 0; i < SPRITE_KEYS.length; i++) { o.idle[SPRITE_KEYS[i]] = !!(SPRITE_IMG[SPRITE_KEYS[i]] && SPRITE_IMG[SPRITE_KEYS[i]].naturalWidth); }
      for (var j = 0; j < SPRITE_ATK_KEYS.length; j++) { o.atk[SPRITE_ATK_KEYS[j]] = !!(SPRITE_IMG[SPRITE_ATK_KEYS[j]] && SPRITE_IMG[SPRITE_ATK_KEYS[j]].naturalWidth); }
      return o;
    },
    vfxLoaded: function () {
      var o = {};
      for (var i = 0; i < VFX_SPRITE_LIST.length; i++) { var k = VFX_SPRITE_LIST[i]; o[k] = !!(VFX_IMG[k] && VFX_IMG[k].naturalWidth); }
      return o;
    },
    stageLoaded: function () {
      var o = {};
      for (var b in STAGE_SCENE_SRC) { o[b] = !!(ARENA_SCENE_IMGS[b] && ARENA_SCENE_IMGS[b].naturalWidth); }
      return o;
    },
    queueLeft: function () { return BG_PRELOAD_QUEUE.items.length; },
    playBasicVfx: playBasicVfx, playSkillVfx: playSkillVfx, playUltVfx: playUltVfx,
    setFighter: function (side, meta) { applyRigMeta(side, meta, ''); if (meta && meta.sprite_key) { ensureFighterSprites(meta.sprite_key); } paintPortraits(); },
    setStage: function (k) { ARENA_STAGE.key = STAGE_SCENE_SRC[k] ? k : 'duel'; ensureStageBg(ARENA_STAGE.key); ARENA_BG.cv = null; },
    paintPortraits: paintPortraits
  };
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', boot); } else { boot(); }
})();

</script>
</body>
</html>"""
# [v2.4.0] 얼굴 포커스 초상화 맵을 /전장 템플릿 JS 에 주입 (스프라이트 키 → 얼굴 중심 정규화 좌표)
ARENA_PAGE_TEMPLATE = ARENA_PAGE_TEMPLATE.replace(
    "__SPRITE_PORTRAIT_POS_JSON__", json.dumps(SPRITE_PORTRAIT_POS, ensure_ascii=False))


def _arena_html_login(msg=None, name_value="", room_value=""):
    html_text = ARENA_LOGIN_TEMPLATE
    if msg:
        html_text = html_text.replace("{% if msg %}<div class=\"flash err\">{{ msg }}</div>{% endif %}",
                                      f"<div class=\"flash err\">{html_lib.escape(str(msg))}</div>")
    else:
        html_text = html_text.replace("{% if msg %}<div class=\"flash err\">{{ msg }}</div>{% endif %}", "")
    html_text = html_text.replace("{{ name_value }}", html_lib.escape(str(name_value or "")))
    html_text = html_text.replace("{{ room_value }}", html_lib.escape(str(room_value or "")))
    return html_text


def _arena_handle(fn):
    """전장 API 공통 처리 — 군령 세션 쿠키(거래소와 공유) · CSRF(JSON/헤더) · DB_LOCK 저장."""
    now = now_ts()
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        token = request.cookies.get(TRADE_COOKIE_NAME, "")
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return jsonify({"ok": False, "error": "login_required"}), 401
        uid, _raw_player = session
        secret = _get_trade_secret(db, create=False)
        body = request.get_json(silent=True) or {}
        sent = (request.headers.get("X-CSRF-Token") or "").strip() or str(body.get("csrf") or "").strip()
        if not secret or not token or not sent or not hmac.compare_digest(sent, trade_csrf_token(secret, token)):
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return jsonify({"ok": False, "error": "csrf_failed"}), 400
        refresh_weeks(db, now)
        ensure_imperial_seal(db, now)
        player = normalize_player(db[uid], now)
        status, payload = fn(db, uid, player, now, body)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
        return jsonify(payload), status
    return jsonify({"ok": False, "error": "server_error"}), 500


def _arena_state_payload(db, uid, player, now, event=None, message=""):
    state = _arena_public_state(db, uid, player, now)
    csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
    state["csrf"] = csrf
    return {"ok": True, "csrf": csrf, "state": state, "event": event, "message": message}


@app.route(ARENA_PATH, methods=["GET"])
def arena_home():
    now = now_ts()
    token = request.cookies.get(TRADE_COOKIE_NAME, "")
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            msg = "세션이 만료되었습니다. 다시 입장하십시오." if token else None
            room_q = (request.args.get("room") or "").strip().upper()[:4]
            if not (len(room_q) == 4 and all(c in PVP_ROOM_CODE_ALPHABET for c in room_q)):
                room_q = ""
            return Response(_arena_html_login(msg=msg, room_value=room_q), mimetype="text/html",
                            headers={"Cache-Control": "no-store"})
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    html_text = ARENA_PAGE_TEMPLATE
    # 사용자 이름이 그대로 HTML 에 박히지 않도록 이름은 /전장/state 로만 채운다
    return Response(html_text, mimetype="text/html", headers={"Cache-Control": "no-store"})


@app.route(ARENA_PATH + "/login", methods=["POST"])
def arena_login():
    now = now_ts()
    name = (request.form.get("name") or "").strip()[:40]
    pw = request.form.get("password") or ""
    key = f"{_trade_rate_ip()}|{_normalize_name_compact(name)}"
    if _trade_login_blocked(key, now):
        return Response(_arena_html_login("로그인 시도가 너무 많습니다. 잠시 후 다시 시도하십시오.", name),
                        status=429, mimetype="text/html", headers={"Cache-Control": "no-store"})
    ok = False
    msg = "주군 이름 또는 군령 비밀번호가 올바르지 않습니다."
    token = ""
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        found = find_player_by_name(db, name)
        if found is not None:
            uid, player = found
            if not (player.get("gunryeong_hash") or ""):
                msg = "아직 군령이 등록되지 않았습니다. 카카오톡에서 '군령 <비밀번호>'로 먼저 정하십시오."
            elif verify_gunryeong(player, pw):
                ok = True
                token = make_trade_session_token(db, uid)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    if not ok:
        _trade_login_record_fail(key, now)
        return Response(_arena_html_login(msg, name), status=401, mimetype="text/html",
                        headers={"Cache-Control": "no-store"})
    _trade_login_clear(key)
    room_q = (request.form.get("room") or "").strip().upper()[:4]
    if not (len(room_q) == 4 and all(c in PVP_ROOM_CODE_ALPHABET for c in room_q)):
        room_q = ""
    resp = redirect(f"{ARENA_PATH}?room={room_q}" if room_q else ARENA_PATH, code=302)
    resp.set_cookie(TRADE_COOKIE_NAME, token, max_age=TRADE_COOKIE_MAX_AGE, httponly=True,
                    samesite="Lax", secure=_is_https_request(), path="/")
    return resp


@app.route(ARENA_PATH + "/logout", methods=["POST"])
def arena_logout():
    resp = redirect(ARENA_PATH, code=302)
    resp.delete_cookie(TRADE_COOKIE_NAME, path="/")
    return resp


@app.route(ARENA_PATH + "/state", methods=["GET"])
def arena_state():
    now = now_ts()
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        token = request.cookies.get(TRADE_COOKIE_NAME, "")
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return jsonify({"ok": False, "error": "login_required"}), 401
        uid, _raw = session
        refresh_weeks(db, now)
        player = normalize_player(db[uid], now)
        payload = _arena_state_payload(db, uid, player, now)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    return jsonify(payload), 200


@app.route(ARENA_PATH + "/duel/start", methods=["POST"])
def arena_duel_start():
    def _fn(db, uid, player, now, body):
        tier = str(body.get("tier") or "").strip()
        opp = str(body.get("opponent") or "").strip()
        ok, res = start_duel(db, player, uid, now, tier_key=tier, opp_name=opp)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/duel/move", methods=["POST"])
def arena_duel_move():
    def _fn(db, uid, player, now, body):
        move = str(body.get("move") or "").strip()
        ok, res = duel_round(player, move, now, db=db)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, event=res)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/duel/forfeit", methods=["POST"])
def arena_duel_forfeit():
    def _fn(db, uid, player, now, body):
        ok, res = duel_forfeit(player, now, db=db)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, event=res)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/create", methods=["POST"])
def arena_pvp_create():
    def _fn(db, uid, player, now, body):
        csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
        ok, res, _code = _pvp_create_room(db, uid, player, now)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": csrf, "state": _arena_public_state(db, uid, player, now)}
        room = res
        return 200, {"ok": True, "csrf": csrf, "room": _pvp_room_public(room, uid, now),
                     "duel": _pvp_duel_view(room, "host"), "event": None,
                     "state": _arena_public_state(db, uid, player, now)}
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/join", methods=["POST"])
def arena_pvp_join():
    def _fn(db, uid, player, now, body):
        csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
        code = str(body.get("code") or "").strip()
        ok, res, reason = _pvp_join_room(db, uid, player, now, code)
        if not ok:
            return 200, {"ok": False, "error": res, "reason": reason, "csrf": csrf,
                         "state": _arena_public_state(db, uid, player, now)}
        room = res
        role = _pvp_role(room, uid)
        return 200, {"ok": True, "csrf": csrf, "room": _pvp_room_public(room, uid, now),
                     "duel": _pvp_duel_view(room, role), "event": None,
                     "state": _arena_public_state(db, uid, player, now)}
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/cancel", methods=["POST"])
def arena_pvp_cancel():
    def _fn(db, uid, player, now, body):
        csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
        ok, res, reason = _pvp_cancel_room(db, uid, now, str(body.get("code") or "").strip())
        if not ok:
            return 200, {"ok": False, "error": res, "reason": reason, "csrf": csrf,
                         "state": _arena_public_state(db, uid, player, now)}
        return 200, {"ok": True, "csrf": csrf, "cancelled": True, "room": _pvp_room_public(res, uid, now),
                     "duel": None, "event": None, "state": _arena_public_state(db, uid, player, now)}
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/move", methods=["POST"])
def arena_pvp_move():
    def _fn(db, uid, player, now, body):
        csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
        code = str(body.get("code") or "").strip()
        move = str(body.get("move") or "").strip()
        ok, err, status, room = _pvp_submit_move(db, uid, player, now, code, move)
        if not ok:
            return 200, {"ok": False, "error": err, "reason": status, "csrf": csrf,
                         "room": _pvp_room_public(room, uid, now) if isinstance(room, dict) else None,
                         "state": _arena_public_state(db, uid, player, now)}
        role = _pvp_role(room, uid)
        ev = _pvp_event_for(room, role) if status == "resolved" else None
        return 200, {"ok": True, "csrf": csrf, "status": status,
                     "waiting_opponent": status in ("waiting_opponent", "already_submitted"),
                     "room": _pvp_room_public(room, uid, now),
                     "duel": _pvp_duel_view(room, role), "event": ev,
                     "state": _arena_public_state(db, uid, player, now)}
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/forfeit", methods=["POST"])
def arena_pvp_forfeit():
    def _fn(db, uid, player, now, body):
        csrf = trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, ""))
        code = str(body.get("code") or "").strip()
        ok, err, status, room = _pvp_forfeit_room(db, uid, now, code)
        if not ok:
            return 200, {"ok": False, "error": err, "reason": status, "csrf": csrf,
                         "state": _arena_public_state(db, uid, player, now)}
        role = _pvp_role(room, uid)
        return 200, {"ok": True, "csrf": csrf, "status": status,
                     "room": _pvp_room_public(room, uid, now),
                     "duel": _pvp_duel_view(room, role), "event": _pvp_event_for(room, role),
                     "state": _arena_public_state(db, uid, player, now)}
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/pvp/state", methods=["GET"])
def arena_pvp_state():
    """실시간 방 상태 폴링 — 수 선택 비밀 유지(내 수만), 마지막 합 이벤트는 내 시점으로 미러."""
    now = now_ts()
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        token = request.cookies.get(TRADE_COOKIE_NAME, "")
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return jsonify({"ok": False, "error": "login_required"}), 401
        uid, _raw = session
        refresh_weeks(db, now)
        ensure_imperial_seal(db, now)
        player = normalize_player(db[uid], now)
        code = (request.args.get("code") or "").strip().upper()
        status, payload = _pvp_state_payload(db, uid, player, now, code)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    return jsonify(payload), status


@app.route(ARENA_PATH + "/pvp/rooms", methods=["GET"])
def arena_pvp_rooms():
    """열린 대기방 목록 — 로그인 필수(401)."""
    now = now_ts()
    with DB_LOCK:
        db = load_db()
        before = json.dumps(db, ensure_ascii=False, sort_keys=True)
        token = request.cookies.get(TRADE_COOKIE_NAME, "")
        session = verify_trade_session_token(db, token) if token else None
        if session is None:
            after = json.dumps(db, ensure_ascii=False, sort_keys=True)
            if after != before:
                save_db(db)
            return jsonify({"ok": False, "error": "login_required"}), 401
        uid, _raw = session
        refresh_weeks(db, now)
        ensure_imperial_seal(db, now)
        player = normalize_player(db[uid], now)
        payload = _pvp_rooms_payload(db, uid, player, now)
        after = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after != before:
            save_db(db)
    return jsonify(payload), 200


@app.route(ARENA_PATH + "/summon", methods=["POST"])
def arena_summon():
    def _fn(db, uid, player, now, body):
        tickets = max(0, _safe_int(player.get("general_tickets", 0), 0))
        if tickets <= 0:
            return 200, {"ok": False, "error": "장군 소환권이 없습니다 — 2티어 +20강 달성 후 '환생' 시 1장 획득합니다.", "state": _arena_public_state(db, uid, player, now)}
        player["general_tickets"] = tickets - 1
        gname = _roll_general_name()
        g = GENERALS[gname]
        gens = player.setdefault("generals", {})
        if gname in gens:
            cur_stars = max(0, min(GENERAL_STAR_MAX, _safe_int(gens[gname].get("stars", 0), 0)))
            if cur_stars >= GENERAL_STAR_MAX:
                player["gold"] = _safe_int(player.get("gold", 0), 0) + GENERAL_DUPLICATE_MAX_GOLD
                msg = f"[{g['grade']}] {gname} +{GENERAL_STAR_MAX}돌 중복 — {fmt_gold_full(GENERAL_DUPLICATE_MAX_GOLD)} 보상!"
            else:
                gens[gname]["stars"] = cur_stars + 1
                msg = f"💥 [{g['grade']}] {gname} 돌파! +{cur_stars + 1}돌 달성 (능력치 +12%)"
            if active_general_name(player):
                msg += " · 보유 중첩 20% 자동 합산!"
        else:
            gens[gname] = {"stars": 0, "level": 1, "xp": 0}
            had_active = bool(active_general_name(player))
            if not had_active:
                player["active_general"] = gname
            msg = f"👑 [{g['grade']}] {gname} 소환! 전용 스킬 「{g['skill']}」 — {g['skill_desc']}"
            if had_active:
                msg += " · 보유 중첩 20% 자동 합산!"
        return 200, _arena_state_payload(db, uid, player, now, message=msg)
    return _arena_handle(_fn)


@app.route("/img/duel/<token>.jpg", methods=["GET"])
def img_duel_frame(token):
    """천하비무 동적 전투 프레임 — 캐시에 있으면 그 이미지를, 없으면(재시작 등) 원본 duel.jpg 를 200 으로 돌려준다."""
    data = _duel_frame_get(str(token or ""))
    if data:
        return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})
    path = os.path.join(SCENE_IMG_DIR, "duel.jpg")
    if os.path.isfile(path):
        return send_file(path, mimetype="image/jpeg", conditional=True, max_age=60)
    return Response(b"", status=404, mimetype="image/jpeg")



FALLBACK_TEXT = "주군, 정해지지 않은 군령입니다."  # [v2.7.0] 이상한/알 수 없는 명령은 이 한 줄만

REMOVED_FEATURE_TEXT = "해당 기능은 간소화 업데이트로 정리되었습니다. '도움말' 또는 '튜토리얼'을 확인해 주십시오."


def _removed_feature_reply():
    """[v2.5.0] 정리된 기능(의뢰소·토벌·화계·철강화·보급 + 전쟁·약탈·보급로·병종 분배·채굴·대장간·현철) 입력 시 짧은 안내 한 줄."""
    return kakao_text(REMOVED_FEATURE_TEXT, [qr("튜토리얼"), qr("내정보"), qr("천하비무"), qr("기록")])


def _is_removed_feature_cmd(compact: str) -> bool:
    """[v2.4.0 → v2.5.0] 간소화로 정리된 명령 계열 판별(공백 제거된 compact 입력)."""
    ct = compact or ""
    if not ct:
        return False
    # ── [v2.5.0] 2차 간소화 — 전쟁·연습전·약탈·보급로·병종 분배·채굴·대장간·현철 ──
    if ct == "전쟁" or ct.startswith("전쟁"):
        return True
    if ct in ("연습전", "연습"):
        return True
    if ct.startswith("약탈"):
        return True
    if ct.startswith("보급로") or ct.startswith("보급선") or ct == "수송로":
        return True
    if ct in ("병종", "편성", "병력현황", "병력재배치", "재배치", "병종초기화", "병력초기화"):
        return True
    if ct.startswith(("병종", "편성", "병력재배치", "병력현황", "병종초기화", "병력초기화")):
        return True
    if any(_cls in ct for _cls in ("창병", "방패병", "궁수")):
        return True
    if ct in ("채굴", "광산", "제련", "대장간", "현철"):
        return True
    if ct.startswith(("채굴", "광산", "제련", "현철")):
        return True
    if ct.startswith("대장간") and not ct.startswith("대장간파방"):
        return True
    # ── v2.4.0 1차 간소화 ──
    if ct in ("연환계", "위장퇴각", "기우제", "수공", "매복", "화공", "화계추가", "화계추가하기", "적벽추가",
              "군량의뢰", "군량토벌", "군량환전", "무료강화", "연마", "대장간숫돌", "보스", "던전", "토벌메뉴"):
        return True
    if ct.startswith(("의뢰", "일일의뢰", "순찰", "수주", "토벌", "화계", "적벽", "군량의뢰", "군량토벌", "군량환전",
                      "숫돌", "철강화", "현철강화", "철파방강화", "파방철강화", "무료강화", "연마",
                      "보스", "던전")):
        return True
    if ct in ("보급", "일일보급", "군량보급", "군자금", "무료보급", "보급받기"):
        return True
    if ct.startswith("보급"):
        return True
    return False


def _cmd_record(db: dict, player: dict, now: int):
    """[v2.4.0] '기록' — 내 최근 5전 전적 + 천하 속보 최신 5줄. 비밀 정보 없음 · 1,000자 이내."""
    recent = _duel_recent_public(player)
    feed = _arena_feed_read(db, limit=5)
    lines = ["📜 [기록 — 최근 전적 · 천하 속보]"]
    if recent:
        lines.append("")
        lines.append("⚔️ 내 최근 5전")
        for it in recent[:DUEL_RECENT_MAX]:
            res = "무" if it["draw"] else ("승" if it["won"] else "패")
            d_txt = f"{it['delta']:+d}" if it["delta"] else "0"
            tag = " ⚡하극상" if it["is_upset"] else ""
            when = f" · {it['time_text']}" if it["time_text"] else ""
            lines.append(f"• {res} vs {it['opp_name']}({it['opp_general']}) {d_txt}{tag}{when}")
    else:
        lines.append("")
        lines.append("⚔️ 아직 유저 대결 기록이 없습니다 — '천하비무'로 첫 대결을 시작하십시오.")
    lines.append("")
    lines.append("📰 천하 속보")
    if feed:
        for it in feed[:5]:
            lines.append("• " + str(it.get("text", ""))[:72])
    else:
        lines.append("• 아직 천하에 울린 속보가 없습니다.")
    lines.append("")
    lines.append("더 보기: '내정보' · '천하비무 랭킹' · '/전장'")
    text = "\n".join(lines)
    if len(text) > 1000:
        text = text[:999] + "…"
    return kakao_text(text, [qr("내정보"), qr("천하비무 랭킹"), qr("천하비무"), qr("/전장")])


def daily_tasks_status(db: dict, player: dict, now: int) -> dict:
    """[v2.7.0] 📋 국가업무 — 오늘(v2.7.0 기준 살아 있는 일임 7종)의 남은 횟수 상태 (읽기 전용 · 상태 변경 0).
    KST 오늘 날짜(today)와 각 날짜 필드가 다르면 미사용(0회)으로 자동 계산한다."""
    today = today_kst(now)
    # 1) 출석
    att_done = player.get("attendance_last_date") == today
    att_streak = max(0, _safe_int(player.get("attendance_streak", 0), 0))
    # 2) 둔전 (서량 준마 자동 반영)
    farm_limit = farm_daily_limit(player)
    farm_left = farm_remaining_today(player, now)
    # 3) 모병 (천하 랭킹 1~4위 5회 · 5위 이하 10회)
    draft_limit = draft_daily_limit(db, player)
    draft_used = _safe_int(player.get("draft_count", 0), 0) if player.get("draft_date") == today else 0
    draft_left = max(0, draft_limit - draft_used)
    rank = player_power_rank(db, player)
    # 4) 명마 소환
    horse_limit = HORSE_SUMMON_DAILY_LIMIT
    horse_used = _safe_int(player.get("horse_count", 0), 0) if player.get("horse_date") == today else 0
    horse_left = max(0, horse_limit - horse_used)
    # 5) 영지쟁탈 (적토마 자동 반영)
    contest_limit = contest_daily_limit(player)
    contest_used = _safe_int(player.get("contest_count", 0), 0) if player.get("contest_date") == today else 0
    contest_left = max(0, contest_limit - contest_used)
    # 6) 천하비무 유저 대결 · 7) 연습 수련 (+ 여포 파방 남은 장수)
    pvp_left = duel_remaining(player, now)
    ai_left = duel_ai_remaining(player, now)
    boss_tickets = _duel_boss_tickets_today(player, today) if player.get("duel_boss_ticket_date") == today else 0
    boss_left = max(0, DUEL_AI_DAILY_TICKET_CAP - boss_tickets)
    items = [
        {"key": "attendance", "done": bool(att_done), "left": 0 if att_done else 1, "limit": 1, "cmd": "출석"},
        {"key": "farm", "done": farm_left <= 0, "left": farm_left, "limit": farm_limit, "cmd": "둔전"},
        {"key": "draft", "done": draft_left <= 0, "left": draft_left, "limit": draft_limit, "cmd": "모병"},
        {"key": "horse", "done": horse_left <= 0, "left": horse_left, "limit": horse_limit, "cmd": "명마 소환"},
        {"key": "contest", "done": contest_left <= 0, "left": contest_left, "limit": contest_limit, "cmd": "영지쟁탈"},
        {"key": "pvp", "done": pvp_left <= 0, "left": pvp_left, "limit": DAILY_DUEL_LIMIT, "cmd": "천하비무"},
        {"key": "ai", "done": ai_left <= 0, "left": ai_left, "limit": DUEL_AI_DAILY_LIMIT, "cmd": "천하비무 초급"},
    ]
    return {
        "today": today, "attendance_done": bool(att_done), "attendance_streak": att_streak,
        "rank": rank, "draft_limit": draft_limit, "draft_left": draft_left,
        "boss_tickets": boss_tickets, "boss_left": boss_left,
        "items": items, "done_count": sum(1 for it in items if it["done"]),
    }


def _cmd_daily_tasks(db: dict, player: dict, now: int):
    """[v2.7.0] '국가업무' · '업무' · '할일' · '오늘할일' · '일일업무' · '숙제' — 오늘 할 일 체크리스트 (읽기 전용).
    살아 있는 일임 7종(출석·둔전·모병·명마 소환·영지쟁탈·천하비무 유저 대결·연습 수련)만 표시한다."""
    st = daily_tasks_status(db, player, now)
    today = st["today"]
    mmdd = f"{today[5:7]}/{today[8:10]}" if len(today) >= 10 else today
    rank = st["rank"]
    rank_txt = f"{rank}위" if rank else "미집계"
    lines = [
        f"📋 [국가업무 — 오늘 할 일 ({mmdd})]",
        f"💰 골드 {fmt_gold_full(_safe_int(player.get('gold', 0), 0))} · 🌾 군량 {_safe_int(player.get('food', 0), 0):,}석 · "
        f"⚔️ 병력 {_safe_int(player.get('troops', 0), 0):,}명 · 🏆 천하 랭킹 {rank_txt}",
        f"📊 완료 {st['done_count']}/7 · 남은 항목 {7 - st['done_count']}개 · KST 자정 초기화",
        "",
    ]
    items = st["items"]
    att = items[0]
    if att["done"]:
        lines.append(f"✅ 출석 — 완료 · 연속 {st['attendance_streak']}일차")
    else:
        streak_txt = f" (연속 {st['attendance_streak']}일차)" if st["attendance_streak"] else ""
        lines.append(f"⬜ 출석 — 미완료 · 0/1회 (영지 세금 · 천자 하사 자동 청원){streak_txt} · '출석'")
    mark = lambda it: "✅" if it["done"] else "⬜"
    lines.append(f"{mark(items[1])} 둔전 — {items[1]['left']}/{items[1]['limit']}회 · '둔전'")
    if rank and rank > DAILY_DRAFT_TOP_RANK:
        draft_rule = f"5위 이하 {DAILY_DRAFT_LIMIT_CATCHUP}회"
    else:
        draft_rule = f"1~{DAILY_DRAFT_TOP_RANK}위 {DAILY_DRAFT_LIMIT_TOP}회"
    lines.append(f"{mark(items[2])} 모병 — {items[2]['left']}/{items[2]['limit']}회 (천하 랭킹 {rank_txt} · {draft_rule}) · '모병'")
    lines.append(f"{mark(items[3])} 명마 소환 — {items[3]['left']}/{items[3]['limit']}회 (군량 {HORSE_SUMMON_FOOD_COST}석) · '명마 소환'")
    lines.append(f"{mark(items[4])} 영지쟁탈 — {items[4]['left']}/{items[4]['limit']}회 · '영지쟁탈'")
    lines.append(f"{mark(items[5])} 천하비무 (유저 대결) — {items[5]['left']}/{items[5]['limit']}회 · '천하비무'")
    lines.append(
        f"{mark(items[6])} 연습 수련 — {items[6]['left']}/{items[6]['limit']}회 · '천하비무 초급'"
    )
    # 퀵리플라이 — 미완료 업무 명령어 우선(최대 7개) + 마지막 '내정보' (총 8개 이하)
    qrs = []
    seen = set()
    for it in items:
        cmd = it["cmd"]
        if it["done"] or cmd in seen:
            continue
        seen.add(cmd)
        qrs.append(qr(cmd))
    qrs = qrs[:7] + [qr("내정보")]
    return kakao_text("\n".join(lines), qrs)


def handle_utterance(db: dict, player: dict, uid: str, utterance: str, now: int):
    """발화 → 카카오 v2.0 응답. 모든 상태 변화는 이 함수 안에서 끝난다."""
    raw = (utterance or "").strip()
    if raw.startswith("/") and raw[1:].strip().lower() not in ("지도", "map"):
        raw = raw.lstrip("/").strip()  # '/내정보' 같은 슬래시 입력도 허용
    u = raw
    low = u.lower()

    # ── [v1.5.0] 웹 거래소 — '군령' 상태 · '군령설정 <비밀번호>' / '군령 <비밀번호>' 설정·변경 ──
    if u == "군령" or u == "군령설정":
        return _cmd_gunryeong(db, player, uid, now, "", False)
    if u.startswith("군령설정"):
        arg = u[len("군령설정"):].strip()
        return _cmd_gunryeong(db, player, uid, now, arg, bool(arg))
    if u.startswith("군령") and len(u) > 2 and u[2].isspace():
        arg = u[2:].strip()
        return _cmd_gunryeong(db, player, uid, now, arg, True)

    compact_top = "".join(u.split())
    # ── [v2.8.0] 👑 천자 하사 자정 정산(멱등) · 현황 조회 전용 (청원 등록은 오직 '출석' 성공 순간 자동 1장) ──
    _settle_royal_grant_if_needed(db, now)
    if compact_top in ROYAL_GRANT_ALIASES:
        return _cmd_royal_grant(db, player, uid, now)
    # ── [v2.9.0] ⏳ 녹봉 — 시간 적립형 골드 수급 (읽기/수령 통합 · 1단어) ──
    if compact_top in STIPEND_ALIASES:
        return _cmd_stipend(db, player, now)
    # ── [v2.4.0] 간소화 업데이트 — 정리된 기능은 짧은 안내 한 줄(절대 광고하지 않는다) ──
    if _is_removed_feature_cmd(compact_top):
        return _removed_feature_reply()

    # ── [v1.8.0] ⚔️ 천하비무 · 👑 명장 · 환생 · 🏆 천하비무 시즌 랭킹 ──
    # 진행 중인 천하비무의 무공 — 대결이 활성일 때만 최우선 처리
    if _duel_active(player.get("duel_session")) and compact_top in ("강격", "방비", "속격", "필살기", "검기"):
        ok, res = duel_round(player, compact_top, now, db=db)
        if ok:
            return _duel_status_reply(player, player["duel_session"], res, now)
        return kakao_text(res, _duel_quick_replies(player["duel_session"], False), scene="duel")
    # 천하비무 허브·도전·포기·랭킹 (조용한 별칭 '일기토'도 허용)
    if compact_top in ("천하비무", "비무", "일기토"):
        return _cmd_duel(db, player, uid, now, "")
    for _prefix in ("천하비무", "비무", "일기토"):
        if u.startswith(_prefix) and len(u.strip()) > len(_prefix):
            return _cmd_duel(db, player, uid, now, u.strip()[len(_prefix):].strip())
    if compact_top in ("무장랭킹", "장군랭킹", "결투랭킹", "천하비무시즌랭킹"):
        return _cmd_duel_ranking(db, player, now)
    if compact_top in ("기록", "속보", "전장기록", "이력", "활동기록"):
        return _cmd_record(db, player, now)
    # ── [v2.7.0] 📋 국가업무 — 오늘 할 일 (읽기 전용) ──
    if compact_top in ("국가업무", "업무", "할일", "오늘할일", "일일업무", "숙제"):
        return _cmd_daily_tasks(db, player, now)
    # 👑 명장 22인 — 소환·장착·훈련·환생
    if compact_top in ("장군", "장군목록", "명장", "장군정보"):
        return _cmd_generals(db, player, now)
    if compact_top in ("장군소환", "소환"):
        return _cmd_general_summon(db, player, now)
    if compact_top in ("장군훈련", "훈련"):
        return _cmd_general_train(db, player, now, use_gold=False)
    if compact_top in ("장군훈련골드", "훈련골드"):
        return _cmd_general_train(db, player, now, use_gold=True)
    for _prefix in ("장군 장착", "장군장착", "장군 선택", "장군선택"):
        if u.startswith(_prefix):
            return _cmd_general_equip(db, player, now, u[len(_prefix):].strip())
    if compact_top in ("환생", "각성", "소환권교환"):
        return _cmd_rebirth(db, player, now)

    # ── [v2.6.0] 🐎 명마 — 소환·장착·마구간 (명마 소환 → 명마 장착 → 명마 순으로 판별) ──
    if compact_top in ("명마소환", "말소환", "말뽑기", "명마뽑기"):
        return _cmd_horse_summon(db, player, now)
    for _prefix in ("명마장착", "말장착", "명마선택", "탑승"):
        if compact_top == _prefix or compact_top.startswith(_prefix):
            return _cmd_horse_equip(db, player, now, compact_top[len(_prefix):])
    if compact_top in ("명마", "마구간", "말", "내명마", "명마목록"):
        return _cmd_horse(db, player, now)

    # ── 기본/도움말 ──
    if u == "" or u in ("튜토리얼", "도움말", "가이드", "시작", "처음", "help", "tutorial"):
        return _cmd_tutorial(player, now)

    if u in ("내정보", "정보", "내 정보", "상태"):
        return _cmd_info(db, player, now)

    if u in ("검강화", "무기강화", "강화검"):
        return _cmd_enhance(db, player, now)

    if u in ("검판매", "판매"):
        return _cmd_sell(db, player, now)

    if u in ("진급", "승급", "검진급", "무기승급"):
        return _cmd_promote(db, player, now)

    if u == "모병" or u.startswith("모병 "):
        return _cmd_draft(db, player, now, u[2:].strip())

    if u in ("영지목록", "영지", "영지 목록", "땅"):
        _current_uid["value"] = uid
        try:
            return _cmd_territory_list(db, player, now)
        finally:
            _current_uid["value"] = None

    if u == "영지점령" or u.startswith("영지점령 ") or u == "점령" or u.startswith("점령 "):
        if u.startswith("영지점령"):
            arg = u[len("영지점령"):].strip()
        elif u.startswith("점령"):
            arg = u[len("점령"):].strip()
        else:
            arg = ""
        return _cmd_capture(db, player, uid, now, arg)

    if u == "영지강화" or u.startswith("영지강화 ") or u == "강화" or u.startswith("강화 "):
        if u.startswith("영지강화"):
            arg = u[len("영지강화"):].strip()
        elif u.startswith("강화"):
            arg = u[len("강화"):].strip()
        else:
            arg = ""
        return _cmd_upgrade(db, player, now, arg)

    if u in ("미션", "3국", "삼국", "3국미션", "삼국미션"):
        return _cmd_mission(db, player, now)

    if u in ("확률표", "확률", "강화확률", "확률표시"):
        return _cmd_rates(db, player, now)

    if u in ("랭킹", "순위", "ranking", "랭크"):
        return _cmd_ranking(db, player, now)

    # ── v1.1.0 수급처 확장 명령 (출석 · 의뢰/순찰 · 토벌 · 방지권) ──
    compact = "".join(u.split())

    # ── [v2.5.0] 병력은 단일 정수 — '병력' 현황만. 병종 분배 계열은 위 정리 안내로 ──
    if compact == "병력":
        return _cmd_troops_simple(db, player, now)

    # ── [v1.6.0] 명장 공방 — 공방·제작·도감 계열 + (세션 활성 시만) 맨몸 단축 명령 (대장간과 별개) ──
    ws_resp = _route_workshop(player, compact, now)
    if ws_resp is not None:
        return ws_resp

    # ── [v1.5.0] 웹 거래소 안내 명령 (/거래소 · 상단 · 시장) ──
    if compact in ("거래소", "상단", "시장"):
        return _cmd_trade(db, player, uid, now)
    if compact in ("출석", "출석체크", "출첵", "일일출석"):
        return _cmd_attendance(db, player, now)

    # ── v1.1.1 파방 수동 전환: '파방강화'(원할 때만 방어 1회) · '파방' 별칭 ──
    PA_STRENGTHEN_ALIASES = (
        "파방강화", "방지강화", "보호강화", "검강화파방", "검강화방지권", "검강화보호",
    )
    if compact in PA_STRENGTHEN_ALIASES:
        return _cmd_enhance(db, player, now, use_protection=True)

    # ── v1.2.0 군량(둔전) · 현철(채굴·대장간) 명령 (공백·슬래시 유무 무관) ──
    if compact in ("둔전", "수확", "농사"):
        return _cmd_farm(db, player, now)
    if compact in ("군량", "군량상점", "식량"):
        return _cmd_food_menu(db, player, now)
    if compact in ("군량병력", "둔전모병"):
        return _cmd_food_troops(db, player, now)

    if compact in ("파방제작", "방지권제작", "대장간파방"):
        return _cmd_craft_ticket(db, player, now)

    if compact in ("방지권", "파괴방지권", "파괴방지", "보호권", "파방"):
        return _cmd_protect(db, player, now, "")
    for prefix in ("파괴방지권", "방지권", "파괴방지", "보호권", "파방"):
        if compact.startswith(prefix) and len(compact) > len(prefix):
            return _cmd_protect(db, player, now, compact[len(prefix):])

    # ── [v1.4.0] 전국옥새 이스터에그 — 비밀 명령은 비보유자에게는 평범한 미지의 군령(폴백)으로 보인다 ──
    #    (옥새 쟁탈/인장 쟁탈을 영지쟁탈보다 먼저 라우팅해야 '쟁탈'과 섞이지 않는다)
    if compact in ("흔적추적", "추적도전", "인장쟁탈", "옥새쟁탈"):
        return _cmd_seal_challenge(db, player, uid, now, instant=False)
    if compact in ("군량추적", "흔적즉시추적", "즉시추적"):
        return _cmd_seal_challenge(db, player, uid, now, instant=True)
    if compact in ("옥새", "옥새확인", "인장", "인장확인"):
        return _cmd_seal_status(db, player, uid, now)
    for prefix in ("옥새은닉", "인장은닉", "옥새숨기기", "인장숨기기"):
        if compact.startswith(prefix):
            return _cmd_seal_hide(db, player, uid, now, compact[len(prefix):])
    # 대장간 '낡은 지도' 제작·펼치기 (비밀 — '옥새'라는 말은 어디에도 쓰지 않는다)
    if compact in ("지도제작", "낡은지도", "낡은지도제작", "비도제작", "고서지도", "비도"):
        return _cmd_craft_mystery_map(db, player, now)
    if compact in ("지도펼치기", "비도해독", "봉인해제", "지도확인"):
        return _cmd_open_mystery_map(db, player, uid, now)

    # ── [v1.4.0] 영지쟁탈 — 점령된 타 주군 영지 공성 (v1.4.1부터 같은 세력 포함 · 기존 '전쟁'과 별개) ──
    if compact in ("영지쟁탈", "쟁탈", "공성"):
        return _cmd_contest_list(db, player, uid, now)
    for prefix in ("영지쟁탈", "쟁탈", "공성"):
        if compact.startswith(prefix) and len(compact) > len(prefix):
            return _cmd_contest(db, player, uid, now, compact[len(prefix):])

    if u in ("/지도", "/map", "지도", "맵", "천하지도", "웹지도"):
        return _cmd_map(db, player, now)

    return kakao_text(FALLBACK_TEXT, default_quick_replies())


# ──────────────────────────────────────────────────────────────────────────────
# 9. 카카오 웹훅 (/webhook)
# ──────────────────────────────────────────────────────────────────────────────
@app.route("/webhook", methods=["POST"])
def webhook():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        body = {}
    user_req = body.get("userRequest") or {}
    if not isinstance(user_req, dict):
        user_req = {}
    utterance = user_req.get("utterance")
    if utterance is None:
        utterance = ""
    if not isinstance(utterance, str):
        utterance = str(utterance)
    user = user_req.get("user") or {}
    if not isinstance(user, dict):
        user = {}
    uid = user.get("id") or user.get("userKey") or "guest"
    if not isinstance(uid, str):
        uid = str(uid)
    uid = uid.strip()[:128] or "guest"

    now = now_ts()
    with DB_LOCK:  # 동시 요청 직렬화 → 데이터 유실 없음
        db = load_db()
        before_json = json.dumps(db, ensure_ascii=False, sort_keys=True)
        refresh_weeks(db, now)
        player = get_or_create_player(db, uid, now)
        ensure_imperial_seal(db, now)  # 첫 플레이어 생성 직후에도 1회 지연 초기화 (재추첨 없음)
        expire_trade_offers(db, now)  # [v1.5.0] 24시간 지난 거래 제안 만료·보관 자산 반환 (다음 명령 때 알림 전달)
        resp = handle_utterance(db, player, uid, utterance, now)
        # [v1.4.0] 다음 명령 때 1회만 보여 줄 비밀 통지(최초 보유·주간 결산·탈취 당함·방어 성공)를 맨 앞에 붙이고 지운다
        notices = _consume_player_notices(player)
        if notices:
            resp = _prepend_notices(resp, notices)
        after_json = json.dumps(db, ensure_ascii=False, sort_keys=True)
        if after_json != before_json:
            save_db(db)  # 상태가 실제로 바뀐 요청만 저장 (읽기 전용 명령은 Upstash SET 생략)
    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
