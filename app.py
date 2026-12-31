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
APP_VERSION = "1.8.1"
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
        "description": "아침 햇살 아래 황금빛 벼 이삭이 물결칩니다. 군량으로 병력을 모으고 의뢰·토벌 한도를 늘리십시오.",
    },
    "mine": {
        "title": "⛏️ 채굴 — 산악 광산",
        "description": "등불이 밝힌 깊은 갱도, 푸른 용린석과 금빛 광맥이 반짝입니다. 현철과 용린석을 캐내십시오.",
    },
    "forge": {
        "title": "⚒️ 대장간 — 현철 · 용린석",
        "description": "용광로 불빛 아래 벼려지는 창날 — 철강화·파방제작·숫돌로 신물을 단련하십시오.",
    },
    "war": {
        "title": "⚔️ 천하 전쟁 — 총력전",
        "description": "불화살이 쏟아지는 황혼의 평원 — 전쟁·보급·약탈·모병의 군령이 펼쳐집니다.",
    },
    "tutorial": {
        "title": "📜 삼국의 서막 입문 안내",
        "description": "검강화·영지 점령·전쟁에 더해\n골드 없이도 군량·현철로 성장하는 삼국지 RPG!",
    },
    "trade": {
        "title": "🏪 웹 거래소 — 삼국의 서막",
        "description": "달빛 아래 등불이 밝혀진 성시의 야시장 — 용린석·현철·군량·파괴방지권을 주군끼리 거래하십시오.",
    },
    "workshop": {
        "title": "🔨 명장 공방 — 천하제일 대장공방",
        "description": "노을 깃든 장인의 대장간 — 화로와 모루, 벽에 걸린 망치가 명품을 기다립니다. 턴제로 온도·조합을 맞춰 납품하십시오.",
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
IRON_TICKET_COST = 8              # 파방제작 — 현철 8개 + 용린석 2개 → 파괴방지권 1장
TICKET_DRAGON_STONE_COST = 2
WHETSTONE_IRON_COST = 4           # 숫돌 — 현철 4개 → 다음 강화 1회 성공률 +3.0%p
WHETSTONE_BONUS = 3.0

# [v1.6.0] 명장 공방 — 솔로 턴제 제작 미니게임 (대장간과 완전 별개 · 장인 등급·도감·일일 납품 한도)
WORKSHOP_DAILY_GOLD_CAP = 50_000_000        # 하루 납품 수익 상한 (5,000만 G · KST 자정 초기화)
WORKSHOP_LEVEL_MIN_XP = (0, 80, 200, 380, 600, 900)  # Lv.1~Lv.6(명장) 최소 숙련 XP
WORKSHOP_MAX_LEVEL = len(WORKSHOP_LEVEL_MIN_XP)
WORKSHOP_FIRST_CRAFT_BONUS = 1_000_000      # 도감 최초 완성 보너스 (일일 한도와 별도 · 도안당 1회)
WORKSHOP_FIRST_LEGEND_BONUS = 5_000_000     # 도감 첫 전설 보너스 (일일 한도와 별도 · 도안당 1회)
WORKSHOP_IRON_XP_BONUS = 15                 # 현철 도안 완성 시 추가 XP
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
    {"id": 1, "name": "청동 단도", "req_level": 1, "cost_iron": 0, "temp_min": 680, "temp_max": 760,
     "target_progress": 100, "quench": "찬물", "max_turns": 12, "mult": 1.0, "legend_bonus": 0,
     "hint": "우물에서 막 길어 올린 얼음처럼 찬 샘물이 푸른 김을 내뿜습니다."},
    {"id": 2, "name": "철제 창끝", "req_level": 1, "cost_iron": 0, "temp_min": 720, "temp_max": 800,
     "target_progress": 105, "quench": "기름", "max_turns": 12, "mult": 1.0, "legend_bonus": 0,
     "hint": "참기름을 가득 채운 나무 통이 매끄러운 윤기를 흘립니다."},
    {"id": 3, "name": "철갑 투구", "req_level": 2, "cost_iron": 0, "temp_min": 750, "temp_max": 820,
     "target_progress": 115, "quench": "소금물", "max_turns": 13, "mult": 1.15, "legend_bonus": 0,
     "hint": "굵은 천일염을 녹여 만든 간수가 든 큰 독이 소금 결정으로 반짝입니다."},
    {"id": 4, "name": "백은 방패", "req_level": 3, "cost_iron": 0, "temp_min": 780, "temp_max": 850,
     "target_progress": 125, "quench": "찬물", "max_turns": 13, "mult": 1.25, "legend_bonus": 0,
     "hint": "깊은 산골 우물에서 길어 올린 차가운 물동이가 서늘한 기운을 풍깁니다."},
    {"id": 5, "name": "쌍룡 장검", "req_level": 4, "cost_iron": 0, "temp_min": 820, "temp_max": 880,
     "target_progress": 135, "quench": "기름", "max_turns": 14, "mult": 1.40, "legend_bonus": 0,
     "hint": "아마씨 기름을 데워 둔 항아리에서 고소한 기름 내음이 번집니다."},
    {"id": 6, "name": "청동 보정", "req_level": 5, "cost_iron": 0, "temp_min": 840, "temp_max": 900,
     "target_progress": 140, "quench": "소금물", "max_turns": 14, "mult": 1.55, "legend_bonus": 0,
     "hint": "소금을 가득 녹인 짠 독이 표면에 하얀 소금막을 띄웁니다."},
    {"id": 7, "name": "현철 장궁", "req_level": 1, "cost_iron": 1, "temp_min": 860, "temp_max": 920,
     "target_progress": 145, "quench": "기름", "max_turns": 14, "mult": 1.80, "legend_bonus": 8,
     "hint": "들기름을 붓고 불에 데워 둔 기름 항아리가 윤기 있게 번쩍입니다."},
    {"id": 8, "name": "칠성 보검", "req_level": 3, "cost_iron": 1, "temp_min": 900, "temp_max": 950,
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
NON_PLAYER_DB_KEYS = (IMPERIAL_SEAL_KEY, TERRITORY_SHIELDS_KEY, TRADE_SECRET_KEY, TRADE_OFFERS_KEY, DUEL_RANKING_STATE_KEY)
TRADE_CONDITIONS = {
    "1": {"id": "1", "item_type": "dragon_stone", "item_amount": 1, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "용린석 1개 ↔ 1,000만 골드"},
    "2": {"id": "2", "item_type": "iron", "item_amount": 10, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "현철 10개 ↔ 1,000만 골드"},
    "3": {"id": "3", "item_type": "food", "item_amount": 10, "pay_type": "gold", "pay_amount": 5_000_000, "is_gold": True,
          "label": "군량 10석 ↔ 500만 골드"},
    "4": {"id": "4", "item_type": "protect_tickets", "item_amount": 1, "pay_type": "gold", "pay_amount": 10_000_000, "is_gold": True,
          "label": "파괴방지권 1장 ↔ 1,000만 골드"},
    "5": {"id": "5", "item_type": "iron", "item_amount": 5, "pay_type": "food", "pay_amount": 10, "is_gold": False,
          "label": "현철 5개 ↔ 군량 10석"},
}
TRADE_CONDITION_ORDER = ("1", "2", "3", "4", "5")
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
SEAL_MAP_GOLD_COST = 20_000_000    # 낡은 지도 제작 — 골드 2,000만
SEAL_MAP_STONE_COST = 2            # + 용린석 2개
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
DAILY_CONTEST_LIMIT = 3
CONTEST_ENTRY_COST = 10_000_000    # 참전비 1,000만 G (시도 시 차감)
CONTEST_MIN_TROOPS = 10            # 최소 병력 10명 (소모 없음)
CONTEST_SHIELD_SECONDS = 3600      # 쟁탈로 주인이 바뀐 영지 1시간 재쟁탈 보호
CONTEST_BASE_MIN = 25.0            # 전투력 비율 기본 승률 25% ~ 85%
CONTEST_BASE_MAX = 85.0
CONTEST_FORTIFY_PER_LEVEL = 3.0    # 수비 영지 (Lv-1)×3%p 차감
CONTEST_FINAL_MIN = 20.0           # 최종 승률 20% ~ 80%
CONTEST_FINAL_MAX = 80.0
CONTEST_WIN_WEEK_SCORE = 20        # 승리 시 주간 3국 점수 +20

# ──────────────────────────────────────────────────────────────────────────────
# [v1.8.0] 👑 명장 22인 · 4등급 · ⚔️ 사선 일기토 · 🔥 적벽 화계 · 일기토 3주 시즌 랭킹
# ──────────────────────────────────────────────────────────────────────────────
GENERAL_GRADES = ["천하무쌍", "일품 명장", "절세 맹장", "선봉 무장"]
GENERAL_GACHA_RATES = {"천하무쌍": 5, "일품 명장": 12, "절세 맹장": 28, "선봉 무장": 55}
# 등급별 기본 능력 — 전투력은 calc_power 1:1 기준(병사 1명 = 10 전투력)에 맞춘 체감 병력 보너스
#   천하무쌍 = +120명분, 일품 명장 = +70명분, 절세 맹장 = +45명분, 선봉 무장 = +25명분
GENERAL_GRADE_INFO = {
    "천하무쌍": {"color": "#fbbf24", "power": 1200, "hp": 1350, "atk": 155, "def": 70, "icon": "👑"},
    "일품 명장": {"color": "#a855f7", "power": 700, "hp": 1180, "atk": 132, "def": 62, "icon": "💜"},
    "절세 맹장": {"color": "#38bdf8", "power": 450, "hp": 1060, "atk": 118, "def": 56, "icon": "💠"},
    "선봉 무장": {"color": "#94a3b8", "power": 250, "hp": 960, "atk": 104, "def": 52, "icon": "🗡"},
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
TIER2_ASCEND_TICKET = 1            # 2티어 +20강 달성 → 장군 소환권 1장 + 1티어 +0강 초기화

# 명장 22인 — 등급·세력·칭호·전속 병기·전용 스킬(효과 수치는 duel/전투력에 실제 반영)
GENERALS = {
    # ── 천하무쌍 (1명) ──
    "여포": {
        "grade": "천하무쌍", "faction": "군웅", "title": "천하무쌍의 무신", "favored": "방천화극",
        "skill": "천하무쌍격", "skill_desc": "기본 공격 +28%, 강격 파쇄 +20%, 수련 골드 +25%",
        "fx": {"basic_atk_pct": 28, "heavy_break_pct": 20, "train_gold_pct": 25},
    },
    # ── 일품 명장 (8명) ──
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
    "조운": {
        "grade": "일품 명장", "faction": "촉", "title": "오호대장군", "favored": "철척사모",
        "skill": "단기구주", "skill_desc": "회피 +15%p, 속격 피해 +25%",
        "fx": {"dodge_pct": 15, "quick_pct": 25},
    },
    "조조": {
        "grade": "일품 명장", "faction": "위", "title": "위의 패왕", "favored": "청룡언월도",
        "skill": "난세의 간웅", "skill_desc": "적 방어 20% 무시, 시작 검기 +1, 영지쟁탈·전쟁 보너스",
        "fx": {"ignore_def_pct": 20, "start_qi": 1, "contest_bonus": 2.0, "war_bonus": 2.0},
    },
    "하후돈": {
        "grade": "일품 명장", "faction": "위", "title": "조조 측근", "favored": "철척사모",
        "skill": "발아담청참", "skill_desc": "받는 피해 -15%, 방비 반격 +30%",
        "fx": {"dmg_taken_pct": 15, "guard_counter_pct": 30},
    },
    "장료": {
        "grade": "일품 명장", "faction": "위", "title": "조조 측근", "favored": "청룡언월도",
        "skill": "합비야습", "skill_desc": "첫 합 강타 ×1.6, 적 스킬 억제",
        "fx": {"first_clash_mult": 1.6, "suppress_enemy": 1},
    },
    "손권": {
        "grade": "일품 명장", "faction": "오", "title": "오의 주공", "favored": "삼첨도",
        "skill": "자염의 군령", "skill_desc": "받는 피해 -12%, 필살기 계수 +20%, 시작 검기 +1",
        "fx": {"dmg_taken_pct": 12, "ult_coeff_pct": 20, "start_qi": 1},
    },
    "주유": {
        "grade": "일품 명장", "faction": "오", "title": "적벽의 도독", "favored": "삼첨도",
        "skill": "적벽화검", "skill_desc": "적 방어 50% 무시 + 화상 추가 피해",
        "fx": {"ignore_def_pct": 50, "burn_pct": 8},
    },
    # ── 절세 맹장 (7명) ──
    "마초": {
        "grade": "절세 맹장", "faction": "촉", "title": "오호대장군", "favored": "방천화극",
        "skill": "서량철기돌격", "skill_desc": "방어 22% 무시, 영지쟁탈 보정",
        "fx": {"ignore_def_pct": 22, "contest_bonus": 2.0},
    },
    "황충": {
        "grade": "절세 맹장", "faction": "촉", "title": "오호대장군", "favored": "삼첨도",
        "skill": "백발백중 노강격", "skill_desc": "치명타 피해 +40%",
        "fx": {"crit_dmg_pct": 40},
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
    "위연": {
        "grade": "선봉 무장", "faction": "촉", "title": "반골의 기습", "favored": "방천화극",
        "skill": "반골의 기습", "skill_desc": "속격 피해 +18%, 치명타 +8%p",
        "fx": {"quick_pct": 18, "crit_pct": 8},
    },
}

# ── ⚔️ 사선 일기토 ──
DAILY_DUEL_LIMIT = 10              # 하루 10회 (KST 자정 리셋)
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

# ── 일기토 3주 시즌 랭킹 (영지·국가 주간 점수와 완전 별개) ──
DUEL_SEASON_ANCHOR_DATE = "2026-12-28"   # 기준 월요일 00:00 KST
DUEL_SEASON_DAYS = 21                     # 3주(21일) 시즌제
DUEL_RANKING_STATE_KEY = "duel_ranking_state"
DUEL_RANK_REWARD_TABLE = (
    {"rank": 1, "title": "천하제일 무장", "tickets": 25, "gold": 1_500_000_000, "food": 600},
    {"rank": 2, "title": "천하아성", "tickets": 18, "gold": 1_000_000_000, "food": 450},
    {"rank": 3, "title": "만인지적", "tickets": 12, "gold": 700_000_000, "food": 300},
    {"rank": 4, "title": "용맹 맹장", "tickets": 7, "gold": 350_000_000, "food": 200},   # 4~5위
    {"rank": 6, "title": "참가상", "tickets": 3, "gold": 100_000_000, "food": 100},      # 6위 이하(출전 1회 이상)
)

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

# 검 판매가 (1티어) — 19강까지 완만히 증가 → 20강 2억 골드 (은우님 확정: 20강 2억, DEFAULT 곡선)
SELL_PRICES = {
    0: 0,
    1: 300_000,
    2: 600_000,
    3: 1_000_000,
    4: 1_500_000,
    5: 2_200_000,
    6: 3_000_000,
    7: 4_000_000,
    8: 5_200_000,
    9: 6_600_000,
    10: 8_200_000,
    11: 10_000_000,
    12: 12_000_000,
    13: 14_500_000,
    14: 17_500_000,
    15: 21_000_000,
    16: 25_000_000,
    17: 30_000_000,
    18: 36_000_000,
    19: 45_000_000,
    20: 200_000_000,  # 2억 골드 (은우님 확정)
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
TIER2_SELL_MULT = 2.5  # DEFAULT — 20강 2억 × 2.5 = 5억 골드 (턴 39·41 제안치 기준)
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
    with DB_LOCK:
        _db_cache = None
        _loaded_from_remote = False
        _last_load_failed = False
        _last_storage_error = None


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


def load_db() -> dict:
    """DB 로드.
    - file 모드: 기존처럼 매번 SAVE_FILE을 읽는다(동작 변화 없음).
    - upstash 모드: 첫 호출에 GET 1회 → _db_cache 보관(이후 요청은 GET 없이 캐시 복사본).
      GET이 일시적으로 실패하면 기존 데이터를 빈 DB로 덮어쓰지 않고 직전 캐시(또는 로컬 파일)를
      반환하며, _last_load_failed=True 로 표시해 이후 save_db가 원격 SET을 건너뛰게 한다.
    """
    url, token, key = _upstash_settings()
    if not (url and token):
        return _load_local_file()

    global _db_cache, _loaded_from_remote, _last_load_failed, _last_storage_error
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
        return copy.deepcopy(db)


def save_db(db: dict) -> None:
    """원자적 저장 (호출자가 DB_LOCK을 잡고 있을 수 있으므로 RLock).
    - file 모드: 기존처럼 로컬 SAVE_FILE 원자적 저장만.
    - upstash 모드: ① _db_cache 갱신 ② 로컬 SAVE_FILE에도 원자적 저장(백업/폴백)
      ③ _last_load_failed가 아니면 원격 SET 1회. 원격 실패해도 서버는 죽지 않는다.
    """
    url, token, key = _upstash_settings()
    with DB_LOCK:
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
        "duel_wins": 0,
        "duel_losses": 0,
        "duel_streak": 0,
        "duel_session": None,
        "duel_boss_ticket_date": "",
        "fire_date": "",
        "fire_count": 0,
        "fire_extra_used": 0,
        "fire_solved": 0,
        "fire_session": None,
        "duel_season_key": kst_duel_season_info(now)[0],
        "duel_season_score": 0,
        "duel_season_plays": 0,
        "duel_reward_notices": [],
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
    for _dk in ("duel_date", "duel_boss_ticket_date", "fire_date"):
        if not isinstance(p.get(_dk), str):
            p[_dk] = ""
    for _ik in ("duel_count", "duel_wins", "duel_losses", "duel_streak", "fire_count", "fire_extra_used", "fire_solved"):
        p[_ik] = max(0, _safe_int(p.get(_ik, 0), 0))
    p["fire_extra_used"] = min(FIRE_EXTRA_DAILY_LIMIT, p["fire_extra_used"])
    if not isinstance(p.get("duel_session"), dict):
        p["duel_session"] = None
    if not isinstance(p.get("fire_session"), dict):
        p["fire_session"] = None
    _cur_season = kst_duel_season_info(now)[0]
    if not isinstance(p.get("duel_season_key"), str) or not p.get("duel_season_key"):
        p["duel_season_key"] = _cur_season
    elif p["duel_season_key"] != _cur_season:
        # 시즌이 바뀌었으면(결산은 refresh_weeks의 _settle_duel_season이 먼저 지급) 개인 점수만 새 시즌으로 초기화
        p["duel_season_key"] = _cur_season
        p["duel_season_score"] = 0
        p["duel_season_plays"] = 0
    p["duel_season_score"] = max(0, _safe_int(p.get("duel_season_score", 0), 0))
    p["duel_season_plays"] = max(0, _safe_int(p.get("duel_season_plays", 0), 0))
    if not isinstance(p.get("duel_reward_notices"), list):
        p["duel_reward_notices"] = []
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
    """db["duel_ranking_state"] — 천하비무 시즌 결산 기록. 처음 보는 기존 DB라면 현재 시즌으로 초기화(소급 결산 금지)."""
    cur_key = kst_duel_season_info(now)[0]
    st = db.get(DUEL_RANKING_STATE_KEY)
    if not isinstance(st, dict):
        st = {"last_settled_season": cur_key, "last_results": []}
        db[DUEL_RANKING_STATE_KEY] = st
    if not isinstance(st.get("last_settled_season"), str) or not st.get("last_settled_season"):
        st["last_settled_season"] = cur_key
    if not isinstance(st.get("last_results"), list):
        st["last_results"] = []
    return st


def _duel_ranked_rows(db: dict) -> list:
    """천하비무 시즌 순위 — (-시즌점수, -천하비무 승리, -출전, 이름). 참가(출전 1회 이상 또는 점수 > 0)한 주군만."""
    rows = []
    for uid, p in player_items(db):
        if not isinstance(p, dict):
            continue
        plays = max(0, _safe_int(p.get("duel_season_plays", 0), 0))
        score = max(0, _safe_int(p.get("duel_season_score", 0), 0))
        if plays <= 0 and score <= 0:
            continue
        rows.append({
            "uid": uid,
            "player": p,
            "name": str(p.get("name", "무명")),
            "faction": str(p.get("faction", "")),
            "score": score,
            "wins": max(0, _safe_int(p.get("duel_wins", 0), 0)),
            "plays": plays,
        })
    rows.sort(key=lambda r: (-r["score"], -r["wins"], -r["plays"], r["name"]))
    return rows


def _settle_duel_season(db: dict, now: int) -> bool:
    """천하비무 3주 시즌 결산 — 시즌이 바뀐 첫 요청 때 1회만 보상 지급(파괴방지권+골드+군량) 후 새 시즌 점수 초기화.
    같은 시즌에 다시 불러도 아무것도 지급하지 않는다(멱등). 반환: 실제로 무언가 바뀌었으면 True."""
    cur_key = kst_duel_season_info(now)[0]
    st = _duel_ranking_state(db, now)
    last = str(st.get("last_settled_season") or cur_key)
    if cur_key <= last:
        return False
    rows = _duel_ranked_rows(db)
    results = []
    for rank, row in enumerate(rows, 1):
        p = row["player"]
        rw = duel_rank_reward(rank)
        p["protect_tickets"] = max(0, _safe_int(p.get("protect_tickets", 0), 0)) + rw["tickets"]
        p["gold"] = _safe_int(p.get("gold", 0), 0) + rw["gold"]
        p["food"] = max(0, _safe_int(p.get("food", 0), 0)) + rw["food"]
        notice = (
            f"🏆 천하비무 시즌 {last} 결산 — {rank}위 ({rw['title']}) 보상: "
            f"파괴방지권 {rw['tickets']}장 + {fmt_gold_full(rw['gold'])} + 군량 {rw['food']}석 하사!"
        )
        dn = p.get("duel_reward_notices")
        if not isinstance(dn, list):
            dn = []
        dn.append(notice)
        p["duel_reward_notices"] = dn
        if rank <= 10:
            results.append({
                "uid": row["uid"],
                "name": row["name"],
                "faction": row["faction"],
                "rank": rank,
                "score": row["score"],
                "reward_text": f"파괴방지권 {rw['tickets']}장 + {fmt_gold(rw['gold'])} + 군량 {rw['food']}석",
            })
    st["last_results"] = results
    st["last_settled_season"] = cur_key
    for p in player_values(db):
        if not isinstance(p, dict):
            continue
        p["duel_season_key"] = cur_key
        p["duel_season_score"] = 0
        p["duel_season_plays"] = 0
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
    had_seal = isinstance(db.get(IMPERIAL_SEAL_KEY), dict)
    seal = ensure_imperial_seal(db, now)
    if seal is not None and not had_seal:
        changed = True  # 첫 1회 랜덤 보유자 지정 (이후 절대 재추첨 없음)
    # ── ① 옥새 주간 결산 (영지 초기화보다 먼저 — 일요일 밤까지 지켜낸 보유자 기준) ──
    if seal is not None and wk > str(seal.get("last_reward_week") or ""):
        _grant_seal_weekly_reward(db, seal, wk)
        changed = True
    territory_reset_on = wk >= TERRITORY_RESET_START_WEEK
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
    """검 판매가: 1티어 20강 2억 골드, 2티어는 ×2.5(기본값 → 20강 5억)"""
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


def general_power_bonus(player: dict) -> int:
    """대표 장군의 전투력 보너스 — 대표 장군이 없으면 0(기존 13명 전투력 100% 보존).
    등급 기본(천하무쌍 1200 / 일품 700 / 절세 450 / 선봉 250) × 레벨(1+0.05×(Lv-1)) × 돌파(1+0.12×돌) × 공명(×1.15) × 관우 검 강화(+35%)."""
    gname = active_general_name(player)
    if not gname:
        return 0
    st = (player.get("generals") or {}).get(gname) or {}
    info = GENERAL_GRADE_INFO[GENERALS[gname]["grade"]]
    stars = max(0, min(GENERAL_STAR_MAX, _safe_int(st.get("stars", 0), 0)))
    level = max(1, min(GENERAL_LEVEL_MAX, _safe_int(st.get("level", 1), 1)))
    mult = (1.0 + (level - 1) * GENERAL_LEVEL_BONUS) * (1.0 + stars * GENERAL_STAR_BONUS)
    if weapon_resonates(player, gname):
        mult *= GENERAL_RESONANCE_MULT
    fx = general_effects(gname)
    if fx.get("sword_power_pct"):
        mult *= 1.0 + float(fx["sword_power_pct"]) / 100.0
    return int(round(info["power"] * mult))


def general_troop_equiv(player: dict) -> int:
    """체감 병력 환산 — calc_power 기준 1명 = 10 전투력에 정확히 1:1 대응. 장군 없으면 0."""
    bonus = general_power_bonus(player)
    return int(round(bonus / 10.0)) if bonus > 0 else 0


def general_matchup_bonus(attacker: dict, defender: dict, mode: str = "contest") -> float:
    """장군 대결 보정(%p, ±6.0 상한) — 양측 모두 대표 장군이 없으면 0.0(기존 규칙 100% 동일).
    전투력 차이 비율 ×12(±6%p) + 지휘 스킬(영지쟁탈/전쟁 +2%p, 조인 수비 보정 -2%p)."""
    ag = active_general_name(attacker)
    dg = active_general_name(defender)
    if not ag and not dg:
        return 0.0
    ap = general_power_bonus(attacker)
    dp = general_power_bonus(defender)
    total = ap + dp
    base = ((ap - dp) / total * 12.0) if total > 0 else 0.0
    afx = general_effects(ag)
    dfx = general_effects(dg)
    extra = float(afx.get(mode + "_bonus", 0.0) or 0.0) - float(dfx.get("defense_bonus", 0.0) or 0.0)
    return round(max(-6.0, min(6.0, base + extra)), 1)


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
    return f"• {label} [{g['grade']}] {gname} Lv.{lv} +{stars}돌{res} — 전투력 +{bonus:,} (병력 +{equiv}명 체감!)"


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
    """삼각상성(창병 > 방패병 > 궁수 > 창병) 승률 보정 %p — -10.0 ~ +10.0.
    배치 병력(창병·방패병·궁수) 비율로만 계산하며 미배치 예비 병력은 제외한다.
    어느 한 쪽이라도 배치 병력이 0이면 0.0%p."""
    a = troop_counts(attacker)
    d = troop_counts(defender)
    av = (a["창병"], a["방패병"], a["궁수"])
    dv = (d["창병"], d["방패병"], d["궁수"])
    tot_a = sum(av)
    tot_d = sum(dv)
    if tot_a <= 0 or tot_d <= 0:
        return 0.0
    net = 0.0
    for i in range(3):
        for j in range(3):
            sign = TROOP_COUNTER_MATRIX[i][j]
            if sign:
                net += (av[i] / tot_a) * (dv[j] / tot_d) * sign
    return round(net * TROOP_MATCHUP_MAX_PCT, 1)


def troop_matchup_line(attacker: dict, defender: dict) -> str:
    """결과 화면용 한 줄 — '병종 상성: +X.X%p (내 주력 창병 vs 상대 주력 방패병)'."""
    bonus = troop_matchup_bonus_pct(attacker, defender)
    sign = "+" if bonus >= 0 else ""
    if deployed_troops(attacker) <= 0 or deployed_troops(defender) <= 0:
        return f"병종 상성: {sign}{bonus:.1f}%p (배치 병력 없음 — 미배치 병력은 상성 제외)"
    my_p = primary_troop_class(attacker) or "없음"
    opp_p = primary_troop_class(defender) or "없음"
    return f"병종 상성: {sign}{bonus:.1f}%p (내 주력 {my_p} vs 상대 주력 {opp_p})"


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
    """오늘 남은 둔전 횟수 (읽기 전용)."""
    used = _safe_int(player.get("farm_count", 0), 0) if player.get("farm_date") == today_kst(now) else 0
    return max(0, FOOD_FARM_DAILY_LIMIT - used)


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
    """기본 퀵리플라이 10개 (v1.2.0 — 핵심 9종 + /지도 바로가기)."""
    return [
        qr("내정보"),
        qr("검강화"),
        qr("둔전"),
        qr("채굴"),
        qr("군량"),
        qr("대장간"),
        qr("출석"),
        qr("의뢰"),
        qr("토벌"),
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
    """[v1.3.0] 씬 아트워크 800×400 JPEG — SCENE_ASSETS 화이트리스트만 허용(경로 이탈 불가), 하루 캐시."""
    filename = SCENE_ASSETS.get(name)
    if not filename:
        return Response("존재하지 않는 씬 이미지입니다.", status=404, mimetype="text/plain; charset=utf-8")
    path = os.path.join(SCENE_IMG_DIR, filename)
    if not os.path.isfile(path):
        return Response("씬 이미지 파일이 없습니다.", status=404, mimetype="text/plain; charset=utf-8")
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
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; padding:14px 12px 40px; background:#0b1020; color:#e2e8f0;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif; }
  .wrap { max-width: 980px; margin: 0 auto; }
  h1 { font-size: 22px; margin: 4px 0 4px; color:#fbbf24; }
  .sub { color:#94a3b8; font-size: 13px; margin: 0 0 12px; }
  .factions { display:grid; grid-template-columns: repeat(3, 1fr); gap:8px; margin-bottom:14px; }
  .faction { border-radius:12px; padding:10px 8px; background:#111a33; border:1px solid #26304d; text-align:center; }
  .faction .fname { font-weight:800; font-size:15px; margin-bottom:4px; }
  .faction .fnum { font-size:12px; color:#cbd5e1; line-height:1.45; }
  .faction.lead { outline: 2px solid #fbbf24; }
  .grid { display:grid; grid-template-columns: 1fr; gap:10px; }
  @media (min-width: 560px) { .grid { grid-template-columns: repeat(2, 1fr); } }
  @media (min-width: 900px) { .grid { grid-template-columns: repeat(3, 1fr); } }
  .card { background:#111a33; border:1px solid #26304d; border-radius:14px; overflow:hidden; }
  .card .art { position:relative; }
  .card img { width:100%; height:auto; display:block; background:#0b1020; aspect-ratio: 800 / 400; object-fit:cover; }
  .badge { position:absolute; top:8px; left:8px; font-size:11px; font-weight:800; padding:3px 8px; border-radius:99px; color:#0b1020; }
  .lv { position:absolute; top:8px; right:8px; font-size:12px; font-weight:800; padding:3px 8px; border-radius:99px; background:#0b1020cc; color:#fde68a; border:1px solid #fbbf2455; }
  .body { padding:10px 12px 12px; }
  .name { font-size:17px; font-weight:800; display:flex; align-items:center; justify-content:space-between; }
  .name small { font-size:12px; color:#94a3b8; font-weight:500; }
  .meta { font-size:13px; color:#cbd5e1; margin-top:5px; }
  .meta b { color:#f8fafc; }
  .empty { color:#94a3b8; }
  .owner-w { color:#93c5fd; } .owner-s { color:#86efac; } .owner-o { color:#fca5a5; }
  footer { margin-top:18px; font-size:12px; color:#64748b; text-align:center; line-height:1.6; }
</style>
</head>
<body>
<div class="wrap">
  <h1>🗺️ 삼국의 서막 — 천하 영지 지도</h1>
  <p class="sub">총 15개 영지 (산 &lt; 일반영지 &lt; 궁) · 점령 세력 · 영지 강화 +Lv 실시간 현황</p>

  <div class="factions">
    {% for f in factions %}
    <div class="faction {% if f.lead %}lead{% endif %}">
      <div class="fname" style="color: {{ f.color }};">{{ f.name }}</div>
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
        <div class="meta">영지 보급 기여: <b>{{ c.supply }}</b></div>
      </div>
    </div>
    {% endfor %}
  </div>

  <footer>
    삼국의 서막 · 갱신 시각 {{ updated }} (KST)<br>
    보급 기본 500만 골드 + 영지 보너스 · 영지 강화 1회 1,000만 골드 고정 (최대 +10강)<br>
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
    for f in FACTIONS:
        v = totals[f]
        factions.append({
            "name": f,
            "color": FACTION_COLORS.get(f, "#fbbf24"),
            "score": v["score"],
            "players": v["players"],
            "territories": v["territories"],
            "lead": best_score > 0 and v["score"] == best_score,
        })

    rank_color = {"산": "#64748b", "일반영지": "#2563eb", "궁": "#d97706"}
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
    now = now_ts()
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
    iron = max(0, _safe_int(player.get("iron", 0), 0))
    lines = ["🔨 [명장 공방 — 천하제일 대장공방]"]
    if note:
        lines.append(f"• {note}")
    lines.append(f"• 장인 등급: {_workshop_level_text(xp)} · 보유 현철 {iron:,}개")
    lines.append(f"• 오늘 납품 수익: {fmt_gold(used)} / 5,000만 G · 도감 {registered}/{len(WORKSHOP_BLUEPRINTS)}")
    for bp in WORKSHOP_BLUEPRINTS:
        lock = "" if lv >= bp["req_level"] else f" 🔒Lv.{bp['req_level']} 필요"
        cost = f" · 현철 {bp['cost_iron']}개" if bp["cost_iron"] > 0 else ""
        bonus = f" · 전설 보너스 +{bp['legend_bonus']}" if bp["legend_bonus"] > 0 else ""
        lines.append(
            f"{bp['id']}) {bp['name']}{lock} · Lv.{bp['req_level']} · {bp['temp_min']}~{bp['temp_max']}℃ · "
            f"{bp['max_turns']}턴 · ×{_ws_mult_label(bp['mult'])}{cost}{bonus}"
        )
    lines.append("• 턴마다 화로가 식습니다(-20~35℃). 적정 온도에서 '강타'·'정밀'로 진척을 올리고, 검신이 완성되면 담금질 재료를 고르십시오.")
    lines.append("• 명령: '제작 1'~'제작 8' 또는 '제작 청동 단도' · '공방 도감' (※ 현철 강화·파방제작은 '대장간')")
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
            cost = f" · 현철 {bp['cost_iron']}개" if bp["cost_iron"] > 0 else ""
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

    xp_gain = xp_base + (WORKSHOP_IRON_XP_BONUS if bp.get("cost_iron", 0) > 0 else 0)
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
    """제작 시작 — 등급 잠금 · 현철 즉시 차감(환불 없음 경고) · 초기 세션 생성."""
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
    cost_iron = max(0, _safe_int(bp.get("cost_iron", 0), 0))
    iron = max(0, _safe_int(player.get("iron", 0), 0))
    if cost_iron > 0 and iron < cost_iron:
        return kakao_text(
            f"⛏️ [명장 공방 — {bp['name']} · 현철 부족]\n"
            f"• {bp['name']} 제작에는 현철 {cost_iron}개가 필요합니다 (보유 {iron:,}개).\n"
            "• '채굴'(하루 3회 · 0 G)로 현철을 캐거나, 현철이 들지 않는 도안을 고르십시오.",
            [qr("채굴"), qr("공방"), qr("공방 도감"), qr("내정보")], scene="workshop",
        )
    if cost_iron > 0:
        player["iron"] = iron - cost_iron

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
    if cost_iron > 0:
        lines.append(
            f"• ⚠️ 현철 {cost_iron}개를 즉시 투입했습니다 — '공방 포기'·하품으로 끝나도 환불되지 않습니다. "
            f"(남은 현철 {player['iron']:,}개)"
        )
    else:
        lines.append("• 현철 소모 없음 — 대금은 담금질까지 마친 뒤 등급에 따라 받습니다.")
    lines.append(f"🔥 온도 [{_ws_temp_bar(WORKSHOP_START_TEMP)}] {WORKSHOP_START_TEMP}℃ · 적정 {bp['temp_min']}~{bp['temp_max']}℃")
    lines.append(f"⚒️ 진척 [{_ws_bar(0, bp['target_progress'])}] 0/{bp['target_progress']}")
    lines.append(f"🛡️ 내구 [{_ws_bar(100, 100)}] 100/100")
    lines.append(f"💎 품질 {start_q}/100 · 🔥 콤보 0 · ⏳ 남은 턴 {bp['max_turns']}/{bp['max_turns']}")
    lines.append("• '공방 풀무'로 열을 올리고, 적정 온도에서 '공방 강타'·'공방 정밀'로 두드리십시오.")
    return kakao_text("\n".join(lines), _ws_forge_qrs(), scene="workshop")


def _cmd_workshop_abandon(player, now):
    """공방 포기 — 세션만 정리. 대금·XP·도감 없음, 투입 현철 환불 없음."""
    s, bp = _workshop_session_view(player)
    if s is None:
        return kakao_text(
            "🚪 진행 중인 제작이 없습니다. '공방'에서 명장 공방을 여십시오.",
            [qr("공방"), qr("공방 도감"), qr("내정보")], scene="workshop",
        )
    player["workshop_session"] = None
    lines = [f"🚪 [명장 공방 — {bp['name']} 제작 포기]"]
    lines.append("• 진행 중이던 제작을 접었습니다. 납품 대금·숙련 XP·도감 기록은 없습니다.")
    if bp.get("cost_iron", 0) > 0:
        lines.append(f"• ⚠️ 투입했던 현철 {bp['cost_iron']}개는 환불되지 않습니다.")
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
    """[v1.3.0→v1.8.0] 입문 튜토리얼 본문 2개(각 950자 이내) — tutorial.jpg basicCard 와 함께 outputs 3개.
    [1/2] 기본 성장 · 일일 수급 · 파방·명장·천하비무 / [2/2] 0원 서브경제(군량·현철)·거래소·공방·천하비무·적벽 화계·천하비무 랭킹."""
    part_a = (
        "주군, 이 안내만 읽으면 바로 출진하실 수 있습니다.\n\n"
        "📌 [1/2] 기본 성장 · 일일 수급 · 파방\n"
        "⚔️ 보급 — 기본 500만 골드+영지 공물(일 3회) · 검강화 +20강(실패: 유지/파괴, 2티어 유지)\n"
        "· 검판매 20강 2억 G · 진급(2티어) · 확률표\n"
        "🛡️ 파방: 수동 (파방강화) — 최초 파괴 방어 1회+토벌·파방제작 파괴방지권\n"
        "· '파방강화'는 파괴 판정 때만 1회 소모 · 자동: '파방 켬'·'파방 18'·'방지권 10/15/19'·'파방 끔'\n"
        "📅 출석(1,000만~3,000만, 7일+5,000만) · 의뢰 [의뢰소]→의뢰 1~5(일 3회, 900만~4,500만)\n"
        "· 토벌 초급·중급·상급(일 1회, 골드+파괴방지권)\n"
        "🏰 모병·병력(창병·방패병·궁수 삼각상성)·영지점령·영지강화(산 < 일반영지 < 궁)·약탈(일 3회)\n"
        "· 전쟁 2일에 3회 — 전투력은 전쟁 승패에 일절 반영되지 않으며 항상 일정 · /지도\n"
        "👑 명장: 2티어 +20강 달성 → 장군 소환권 +1장+1티어 +0강 환생 · 장착 시 병력 +N명 체감!\n"
        "⚔️ 천하비무(하루 10회) · 🔥 적벽 화계(파괴방지권) · /전장(웹 이펙트 전장)\n"
    )
    part_b = (
        "📌 [2/2] 0원 서브경제(군량·현철) · 거래소·공방·천하비무\n"
        "🌾 둔전→군량(일 3회·0원): 30~60석+영지 보너스(곡창 형주·익주·강하 +15, 상한 100석), 15% 풍년 ×1.5\n"
        "· 군량: 군량 병력(20석)·군량 의뢰(60석)·군량 토벌(100석)·군량 환전(40석→1,000만 G)\n"
        "⚒️ 채굴→대장간(일 3회·0원): 현철 2~5개, 25% 용린석\n"
        "· 철강화(현철 5→0원 강화)·철파방강화·파방제작(현철 8+용린석 2→파괴방지권)·숫돌(현철 4→+3.0%p, 파괴율 불변)\n"
        "🏰 병력: 창병·방패병·궁수 분배('창병 10')·삼각상성(창>방>궁>창 ±10%p)\n"
        "🔨 명장 공방('공방'): '제작 1'~'제작 8' 턴제 제작·납품, 하루 5,000만 G 한도, Lv.6 명장\n"
        "🏪 거래소: '군령 <비밀번호>'→'거래소'→/거래소 (양방향 5종·0~10% 할인)\n"
        "👑 장군 22인(천하무쌍·일품 명장·절세 맹장·선봉 무장): '장군 소환'·'장군 훈련'·'환생'\n"
        "⚔️ 천하비무: '천하비무 초급/중급/상급/여포/<유저>' → 강격·방비·속격·필살기 수읽기(하루 10회)\n"
        "🔥 적벽 화계: '화계'(하루 3회+군량 40석 추가 2회) → 1턴 포석(연환계·위장퇴각·기우제)→2턴(화공·수공·매복) → 승리 시 파괴방지권 +1장\n"
        "🏆 '천하비무 랭킹': 3주 시즌 랭킹(1위 파방 25장+15억 G+군량 600석)\n"
        "🚀 첫 접속 추천 3수: 1) 출석 → 2) 모병 → 3) 의뢰 1~5 ('내정보'·'랭킹'·'미션'·'보급로'·'영지목록')\n"
    )
    return [part_a, part_b]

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
    weapon = _weapon_name(player)
    lv = player["enhance_level"]
    tier = int(player.get("tier", 1))
    if lv < MAX_ENHANCE_LEVEL:
        ws_active = float(player.get("whetstone_bonus", 0.0) or 0.0) > 0
        s, k, d, ws_applied = whetstone_rates(lv, ws_active)
        ws_txt = f" (🪨 숫돌 +{WHETSTONE_BONUS:.1f}%p 적용)" if ws_applied else ""
        nxt = f"+{lv + 1}강 도전: 성공 {s:g}% / 유지 {k:g}% / 파괴 {d:g}% · 비용 {fmt_gold_full(enhance_cost(lv))}{ws_txt}"
    else:
        nxt = "최고 경지 +20강 달성 — '검판매'(2억 골드) 또는 '진급'(2티어 승병기)을 명하십시오."
    ters = player["territories"]
    if ters:
        ter_txt = ", ".join(f"{n}(+{int(l)}강)" for n, l in ters.items())
    else:
        ter_txt = "없음"
    sup_left = DAILY_SUPPLY_LIMIT - player["supply_count"] if player.get("supply_date") == kst_date_str(now) else DAILY_SUPPLY_LIMIT
    pil_left = DAILY_PILLAGE_LIMIT - player["pillage_count"] if player.get("pillage_date") == kst_date_str(now) else DAILY_PILLAGE_LIMIT
    war_left, _ = war_remaining(player, now)
    today = today_kst(now)
    comm_limit = commission_daily_limit(player, now)
    raid_limit = raid_daily_limit(player, now)
    patrol_left = (
        comm_limit - int(player.get("patrol_count", 0) or 0)
        if player.get("patrol_date") == today else comm_limit
    )
    patrol_left = max(0, patrol_left)
    raid_done = player.get("raid_date") == today and int(player.get("raid_count", 0) or 0) >= raid_limit
    food_now = int(player.get("food", 0) or 0)
    iron_now = int(player.get("iron", 0) or 0)
    stone_now = int(player.get("dragon_stone", 0) or 0)
    food_line = f"🌾 군량 {food_now:,}석 · 현철 {iron_now:,}개 · 용린석 {stone_now:,}개"
    if float(player.get("whetstone_bonus", 0.0) or 0.0) > 0:
        food_line += f" · 숫돌 +{WHETSTONE_BONUS:.1f}%p"

    _ag = active_general_name(player)
    _wsk = player_weapon_skill(player)
    if _ag:
        GENERAL_INFO = (
            f"🎖️ 대표 장군: {_general_label(player, _ag)} — 전투력 +{general_power_bonus(player):,} (병력 +{general_troop_equiv(player)}명 체감!)"
            f" · 스킬 {GENERALS[_ag]['skill']}"
        )
    else:
        GENERAL_INFO = f"🎖️ 대표 장군: 없음 (무명 도객) · 장군 소환권 {int(player.get('general_tickets', 0) or 0)}장 — '장군'으로 명장을 부르십시오"
    WEAPON_SKILL_LINE = f"🗡️ 무기 스킬: {_wsk['skill_name']} {_wsk.get('scale_label', '')} — {_wsk['desc']}" + (" ⭐전속병기 공명" if _wsk.get("resonance") else "")
    _season_key = kst_duel_season_info(now)[0]
    ARENA_LINE = (
        f"⚔️ 천하비무 {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회 · 🔥 적벽 화계 {fire_remaining_total(player, now)}회 남음"
        f" · 🏆 천하비무 시즌 {_season_key} {int(player.get('duel_season_score', 0) or 0)}점 — '천하비무'·'화계'·'/전장'"
    )
    lines = [
        f"⚔️ [{player['name']}] — 세력 {player['faction']}",
        f"💰 보유 자금: {fmt_gold_full(player['gold'])}",
        f"🗡️ 주력 무기: {weapon} +{lv}강 ({tier}티어)",
        f"   · 판매가: {fmt_gold_full(sell_price(tier, lv)) if lv > 0 else '판매 불가(+1강 이상)'}",
        f"   · {nxt}",
        f"💪 전투력: {calc_power(player):,} (일정 유지 · 전쟁 승패에는 미반영)",
        f"🛡️ 보유 병력: {player['troops']:,}명",
        f"   · {troop_breakdown_text(player)}",
        f"🏰 보유 영지 {len(ters)}곳: {ter_txt}",
        f"   · 다음 영지 강화 비용: {fmt_gold_full(TERRITORY_UPGRADE_COST)} (최대 +{TERRITORY_MAX_LEVEL}강)",
        f"📅 오늘 보급: {max(0, sup_left)}/{DAILY_SUPPLY_LIMIT}회 남음 · 오늘 약탈: {max(0, pil_left)}/{DAILY_PILLAGE_LIMIT}회 남음",
        f"🎁 출석: {'완료' if player.get('attendance_last_date') == today else '가능'} · 의뢰: {patrol_left}/{comm_limit}회 남음 · 토벌: {'완료' if raid_done else '가능'} (하루 {raid_limit}회)",
        f"🛡️ {protection_summary(player)}",
        food_line,
        f"⚔️ 전쟁: {war_left}/{WAR_MAX_PER_WINDOW}회 남음 (2일에 3회 · 48시간 창)",
        f"🏳️ 주간 3국 기여: {int(player.get('week_score', 0))}점",
        GENERAL_INFO, WEAPON_SKILL_LINE, ARENA_LINE,
    ]
    text = "\n".join(lines)
    if len(text) > 1000:
        return kakao_text([text[:1000], text[1000:2000]], default_quick_replies())
    return kakao_text(text, default_quick_replies())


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
            description=f"더 이상 강화할 수 없는 신기의 경지입니다. '검판매'로 2억 골드를 챙기시거나 '진급'으로 2티어 신병기를 여십시오.\n🛡️ {protection_summary(player)}",
            image_url=get_sword_image_url(tier, weapon, lv),
            buttons=[btn("검판매", "검판매"), btn("진급", "진급")],
            quick_replies=enhance_quick_replies(player),
        )

    manual_note = ""
    if use_protection:
        # [v1.1.1] 수단 확인이 먼저! 없으면 골드도 차감하지 않고 주사위도 굴리지 않는다.
        if not can_manual_protect(player):
            return kakao_text(
                "사용 가능한 최초 파괴 방어 또는 파괴방지권이 없습니다. 토벌로 파괴방지권을 얻거나 일반 검강화를 이용해 주세요.",
                [qr("토벌"), qr("검강화"), qr("내정보"), qr("방지권")],
            )
        if lv < 10:
            # +0~+9강은 파괴 확률 0% — 방어 수단을 쓰지 않고 일반 강화한다.
            manual_note = f"현재 +{lv}강은 파괴 확률이 0%라 파방을 쓰지 않고 일반 강화합니다.\n"
            use_protection = False

    cost = 0 if free_with_iron else enhance_cost(lv)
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
            f"'보급'·'약탈'·'의뢰'로 군자금을 모으십시오.\n🛡️ {protection_summary(player)}",
            enhance_quick_replies(player),
        )

    base_success, base_keep, base_destroy = enhance_rates(lv)
    ws_on = float(player.get("whetstone_bonus", 0.0) or 0.0) > 0
    success, keep, destroy, ws_applied = whetstone_rates(lv, ws_on)
    if free_with_iron:
        player["iron"] = int(player.get("iron", 0) or 0) - IRON_ENHANCE_COST
    else:
        player["gold"] -= cost
    result = resolve_enhance_rates(success, keep)
    if ws_applied:
        player["whetstone_bonus"] = 0.0  # 1회 판정 후 소모 (성공·유지·파괴 무관)
    rates_txt = f"확률: 성공 {success:g}% / 유지 {keep:g}% / 파괴 {destroy:g}%"
    whet_txt = (
        f"🪨 숫돌 연마 효과(+{WHETSTONE_BONUS:.1f}%p) 발동! "
        f"(성공 {base_success:g}%→{success:g}% / 유지 {base_keep:g}%→{keep:g}% / 파괴 {destroy:g}%)\n"
        if ws_applied else ""
    )
    cost_txt = (
        f"현철 {IRON_ENHANCE_COST}개 차감 (0 G)" if free_with_iron
        else f"강화 비용 {fmt_gold_full(cost)} 차감"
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
        retry_btn = btn("철파방강화", "철파방강화") if free_with_iron else btn("파방강화", "파방강화")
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
        # ── [v1.8.0] 👑 2티어 +20강 달성 → 장군 소환권 +1장 자동 획득 + 1티어 +0강 초기화 ──
        if tier >= 2 and new_lv == MAX_ENHANCE_LEVEL:
            old_weapon = weapon
            player["general_tickets"] = max(0, _safe_int(player.get("general_tickets", 0), 0)) + TIER2_ASCEND_TICKET
            player["tier2_ascensions"] = max(0, _safe_int(player.get("tier2_ascensions", 0), 0)) + 1
            new_weapon = random.choice(WEAPONS_T1)
            player["tier"] = 1
            player["enhance_level"] = 0
            player["weapon"] = new_weapon
            intro = (
                f"{manual_note}{action_tag} {rates_txt}\n"
                f"{whet_txt}"
                f"· {cost_txt} — 2티어 {old_weapon} +{new_lv}강 달성!!\n"
                f"👑 2티어 +20강 달성 보상: 장군 소환권 +{TIER2_ASCEND_TICKET}장 자동 획득!\n"
                f"· 신병기 {old_weapon} +20강 → 1티어 {new_weapon} +0강으로 환생(초기화)합니다.\n"
                f"· 보유 장군 소환권: {player['general_tickets']}장 · 누적 환생: {player['tier2_ascensions']}회\n"
                f"· {remain_txt}"
            )
            return kakao_card(
                title=f"👑 2티어 +20강 달성! 소환권 +{TIER2_ASCEND_TICKET}장",
                description=(
                    f"장군 소환권을 {player['general_tickets']}장 보유 중입니다. '장군 소환'으로 천하의 명장을 부르십시오.\n"
                    f"새 검이 지급되었습니다: {new_weapon} +0강 (1티어)"
                ),
                image_url=scene_image_url("general_summon") or get_sword_image_url(1, new_weapon, 0),
                intro_text=intro,
                buttons=[btn("장군 소환", "장군 소환"), btn("내정보", "내정보")],
                quick_replies=enhance_quick_replies(player),
            )
        asc_note = ""
        if tier >= 2 and new_lv >= 18:
            asc_note = f"\n👑 2티어 +20강 달성 시 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강 환생!"
        intro = (
            f"{manual_note}{action_tag} {rates_txt}\n"
            f"{whet_txt}"
            f"· {cost_txt} · {tier}티어 {weapon} +{new_lv}강\n"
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
        keep_asc_note = f"\n👑 2티어 +20강 달성 시 장군 소환권 +{TIER2_ASCEND_TICKET}장 + 1티어 +0강 환생!" if (tier >= 2 and lv >= 18) else ""
        intro = (
            f"{manual_note}{action_tag} {rates_txt}\n"
            f"{whet_txt}"
            f"· {cost_txt} — 단계 하락은 없습니다.\n"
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
    auto_threshold = protect_threshold(player)
    if use_protection or auto_threshold is not None:
        if player.get("first_destroy_shield", True):
            player["first_destroy_shield"] = False
            lead = "🛡️ 파방강화 발동 — 최초 파괴 방어 발동!" if use_protection else "🛡️ 최초 파괴 방어 발동!"
            intro = (
                f"{action_tag} 💥 {rates_txt}\n"
                f"{whet_txt}"
                f"· {cost_txt} — '파괴' 판정!\n"
                f"{lead} 생애 첫 파괴를 막고 +{lv}강을 지켜냈습니다! "
                f"(이후 파괴는 토벌에서 얻은 파괴방지권으로 방어할 수 있습니다.)\n"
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
                buttons=[retry_btn, btn("토벌", "토벌")],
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
                buttons=[retry_btn, btn("토벌", "토벌")],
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
        f"· {after_txt}{manual_keep_note}\n"
        f"🛡️ {protection_summary(player)}"
    )
    return kakao_card(
        title=f"💥 무기 파괴! +{lv}강 도전 실패",
        description=desc,
        image_url=get_sword_image_url(tier, weapon, 0),
        intro_text=intro,
        buttons=[btn("다시 시작", again_cmd), btn("보급 받기", "보급")],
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
    price = sell_price(tier, lv)
    old_name = weapon
    old_lv = lv
    player["gold"] += price
    # 판매 후 새 1티어 검 지급
    player["tier"] = 1
    player["enhance_level"] = 0
    new_weapon = random.choice(WEAPONS_T1)
    player["weapon"] = new_weapon
    intro = f"💰 {old_name} +{old_lv}강 ({tier}티어) 판매 완료!\n· 판매금 {fmt_gold_full(price)} 입금 → 보유 자금 {fmt_gold(player['gold'])}"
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
            f"· '검강화'로 +20강을 이루시면 '검판매'(2억 골드) 또는 '진급'(2티어 신병기)을 선택하실 수 있습니다.",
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
        f"· 2티어 신병기는 파괴·전쟁 패배에도 1티어로 강등되지 않고 2티어 +0강을 유지합니다.\n"
        f"· 👑 2티어 +20강을 달성하면 장군 소환권 +{TIER2_ASCEND_TICKET}장을 얻고 1티어 +0강으로 환생합니다!\n"
        f"· 진급 수수료: {fmt_gold_full(PROMOTE_COST)} (기본값)"
    )
    desc = f"{lore}\n2티어 판매가: 20강 5억 골드 (기본값) · 강화는 다시 +1강부터"
    return kakao_card(
        title=f"🐉 2티어 진급 완료! {new_weapon} +0강",
        description=desc,
        image_url=get_sword_image_url(2, new_weapon, 0),
        intro_text=intro,
        buttons=[btn("검강화", "검강화"), btn("내정보", "내정보")],
        quick_replies=default_quick_replies(),
    )


def _cmd_draft(db, player, now, arg: str):
    arg = (arg or "").strip()
    reply = scene_reply("war")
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
            f"· 비용: {TROOP_BATCH}명당 {fmt_gold_full(TROOP_BATCH_COST)}",
            default_quick_replies(),
        )
    cost = count // TROOP_BATCH * TROOP_BATCH_COST
    if player["gold"] < cost:
        return reply(
            f"💸 모병 자금이 부족합니다.\n· 필요 비용: {fmt_gold_full(cost)} ({count}명)\n· 보유 자금: {fmt_gold_full(player['gold'])}",
            default_quick_replies(),
        )
    player["gold"] -= cost
    # [v1.7.0] 새로 모은 병사는 '미배치'로 들어온다 (군량 병력과 동일)
    player["troops_reserve"] = max(0, _safe_int(player.get("troops_reserve", 0), 0)) + count
    sync_troops_total(player)
    return reply(
        f"🛡️ 모병 완료! 군사 {count:,}명을 모았습니다.\n"
        f"• 소모 자금: {fmt_gold_full(cost)} ({TROOP_BATCH}명당 {fmt_gold(TROOP_BATCH_COST)})\n"
        f"• {TROOP_RESERVE_LABEL} +{count:,}명 → {TROOP_RESERVE_LABEL} {player['troops_reserve']:,}명\n"
        f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})\n"
        f"• 분배: '창병 10' · '방패병 10' · '궁수 10' · '창병 전부' ('병력'으로 현황)\n"
        f"• 남은 자금: {fmt_gold_full(player['gold'])}",
        [qr("병력"), qr("창병 10"), qr("방패병 10"), qr("궁수 10"), qr("내정보")],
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
    return kakao_text("\n".join(lines), [qr("영지점령"), qr("영지강화"), qr("영지쟁탈"), qr("/지도"), qr("내정보")])


_current_uid = {"value": None}  # _cmd_territory_list 에서 '주군' 표시용 (요청 처리 중에만 설정)


def _cmd_capture(db, player, uid, now, target_name: str):
    owners = all_territory_owners(db)
    if not target_name:
        unclaimed = [t for t in TERRITORIES if t["name"] not in owners]
        if not unclaimed:
            return kakao_text(
                "주군, 천하 15개 영지가 모두 누군가의 깃발 아래에 있습니다. '전쟁 [상대이름]'으로 빼앗으십시오.",
                [qr("전쟁"), qr("영지목록"), qr("내정보"), qr("/지도")],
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
            f"'전쟁 {own['name']}'으로 빼앗으십시오.",
            [qr(f"전쟁 {own['name']}"), qr("전쟁"), qr("영지목록")],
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
            [qr("보급"), qr("약탈"), qr("내정보")],
        )

    player["gold"] -= need_gold
    player["territories"][target_name] = 1
    intro = (
        f"🚩 {target_name}({rank}) 무주지 점령 성공!\n"
        f"· 투입 비용 {fmt_gold_full(need_gold)} 차감 · 출병 병력 {need_troops}명 이상 충족\n"
        f"· 영지 강화 +1강 → 매일 보급 시 보너스 {fmt_gold(territory_supply_value(target_name, 1))}"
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
        f"영지 보급 기여: {fmt_gold(territory_supply_value(target_name, new_lv))} / 1회 보급\n"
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


def _cmd_supply(db, player, now):
    today = kst_date_str(now)
    reply = scene_reply("war")
    if player.get("supply_date") != today:
        player["supply_date"] = today
        player["supply_count"] = 0
    if int(player.get("supply_count", 0)) >= DAILY_SUPPLY_LIMIT:
        return reply(
            f"⏳ 주군, 오늘의 보급 {DAILY_SUPPLY_LIMIT}회를 모두 마쳤습니다. 자정(KST)에 새 보급 마차가 출발합니다.\n"
            f"• 보유 자금: {fmt_gold_full(player['gold'])}",
            default_quick_replies(),
        )
    bonus = supply_bonus(player)
    gained = SUPPLY_BASE_GOLD + bonus
    player["gold"] += gained
    player["supply_count"] = int(player.get("supply_count", 0)) + 1
    left = DAILY_SUPPLY_LIMIT - player["supply_count"]
    return reply(
        f"📦 군량·군자금 보급 완료!\n"
        f"• 획득 자금: +{fmt_gold_full(gained)}\n"
        f"   └ 기본 {fmt_gold(SUPPLY_BASE_GOLD)} + 영지 보너스 {fmt_gold(bonus)}\n"
        f"• 오늘 보급: {player['supply_count']}/{DAILY_SUPPLY_LIMIT}회 사용 (남은 {left}회 · KST 자정 초기화)\n"
        f"• 현재 자금: {fmt_gold_full(player['gold'])}",
        default_quick_replies(),
    )


def _cmd_routes(db, player, now):
    lines = [f"🛣️ [삼국지 보급로 — {len(SUPPLY_ROUTES)}개 노선]", ""]
    for r in SUPPLY_ROUTES:
        lines.append(f"{r['id']:>2}. {route_label(r)} — 노획 {fmt_gold(route_value(r))}")
    lines.append("")
    lines.append("'약탈' = 무작위 노선 · '약탈 3' = 3번 노선 · '약탈 형주' = 형주가 낀 노선 (하루 3회)")
    return kakao_text("\n".join(lines), [qr("약탈"), qr("약탈 3"), qr("내정보"), qr("보급")])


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
        return reply("\n".join(lines), [qr("전쟁"), qr("연습전"), qr("내정보"), qr("랭킹"), qr("보급")])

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
            [qr("연습전"), qr("내정보"), qr("보급")],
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
    # [v1.7.0] 삼각상성 보정(±10.0%p) + [v1.8.0] 장군 대결 보정(±6.0%p)을 가산 후 10~90% 클램프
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
        [qr("전쟁"), qr("내정보"), qr("모병"), qr("보급")],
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
    for name, _key, pts in MISSION_TABLE:
        lines.append(f"• {name}: +{pts}점")
    lines.append("")
    lines.append("【이번 주 3국 순위】")
    for i, f in enumerate(ranked, 1):
        v = totals[f]
        lines.append(f"{i}위 {f} — {v['score']}점 (주군 {v['players']}명 · 영지 {v['territories']}곳)")
    lines.append("")
    lines.append("※ 매주 월요일 00:00 (KST) 주간 점수가 새로 시작됩니다.")
    return kakao_text("\n".join(lines), [qr("랭킹"), qr("내정보"), qr("전쟁"), qr("/지도")])


def build_rates_bubbles() -> list:
    head = "⚔️ [삼국의 서막] 검 강화 확률표 (+0 → +20)\n형식: 성공 / 유지 / 파괴 · 비용\n"
    rows_lo = []
    for lv in range(0, 10):
        s, k, d = ENHANCE_TABLE[lv]
        rows_lo.append(f"+{lv}→+{lv + 1} : {s:g}% / {k:g}% / {d:g}% · {fmt_man_short(enhance_cost(lv))}")
    rows_hi = []
    for lv in range(10, 20):
        s, k, d = ENHANCE_TABLE[lv]
        rows_hi.append(f"+{lv}→+{lv + 1} : {s:g}% / {k:g}% / {d:g}% · {fmt_man_short(enhance_cost(lv))}")
    b1 = head + "\n".join(rows_lo) + "\n(+10→+11 부터 파괴 등장)"
    foot = (
        "※ 실패 시 단계 하락 없음 — '유지' 또는 '파괴'뿐\n"
        "※ 파괴 시 +0강 초기화 (2티어는 2티어 자격 유지 · +0강)\n"
        "※ 강화 비용 최대 400만 골드 상한\n"
        "※ +19→+20: 성공 5% / 유지 75% / 파괴 20%\n"
        "※ 판매가(1티어): 19강 4,500만 → 20강 2억 골드 (2티어 ×2.5)\n"
        "※ 영지 강화: 1회 1,000만 골드 고정 · 최대 +10강\n"
        "※ 보급 기본 500만 · 하루 3회 / 약탈·의뢰 하루 3회 / 출석·토벌 하루 1회 / 전쟁 2일에 3회"
    )
    b2 = "\n".join(rows_hi) + "\n\n" + foot
    return [b1, b2]


def _cmd_rates(db, player, now):
    return kakao_text(build_rates_bubbles(), [qr("검강화"), qr("내정보"), qr("튜토리얼")])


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
    lines.append("⚔️ 천하비무 시즌 랭킹은 '천하비무 랭킹'으로 확인하십시오 — 파괴방지권+골드+군량을 더 크게 드립니다.")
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
    """출석 — 하루 1회 (KST 자정 리셋). 연속 출석일수에 따라 1,000만~3,000만, 7일마다 +5,000만."""
    reply = scene_reply("attendance")
    today = today_kst(now)
    if player.get("attendance_last_date") == today:
        streak = int(player.get("attendance_streak", 0) or 0)
        total_days = int(player.get("attendance_total", 0) or 0)
        return reply(
            "📅 주군, 오늘의 출석은 이미 마치셨습니다.\n"
            f"• 연속 출석: {streak}일차 · 누적 출석: {total_days}일\n"
            f"• 보유 자금: {fmt_gold_full(player['gold'])}\n"
            f"• 자정(KST)이 지나면 내일 출석({streak + 1}일차)을 다시 하실 수 있습니다.",
            [qr("의뢰"), qr("토벌"), qr("방지권"), qr("내정보"), qr("보급")],
        )
    if player.get("attendance_last_date") == yesterday_kst(now):
        streak = int(player.get("attendance_streak", 0) or 0) + 1
    else:
        streak = 1
    base, bonus, reward = attendance_reward(streak)
    player["attendance_last_date"] = today
    player["attendance_streak"] = streak
    player["attendance_total"] = int(player.get("attendance_total", 0) or 0) + 1
    player["gold"] += reward
    if bonus:
        reward_detail = f"기본 {fmt_gold(base)} + {ATTENDANCE_MILESTONE_EVERY}일 연속 보너스 {fmt_gold(bonus)}"
    else:
        reward_detail = f"연속 {streak}일차"
    nxt_streak = streak + 1
    _nb, nxt_bonus, nxt_total = attendance_reward(nxt_streak)
    nxt_txt = fmt_gold(nxt_total) + (f" ({ATTENDANCE_MILESTONE_EVERY}일 보너스 포함)" if nxt_bonus else "")
    lines = [
        "📅 [일일 출석 — 군자금 하사]",
        f"• 연속 출석: {streak}일차{' 🎉' if bonus else ''} (누적 {player['attendance_total']}일)",
        f"• 오늘 획득: +{fmt_gold_full(reward)} ({reward_detail})",
        f"• 보유 자금: {fmt_gold_full(player['gold'])}",
        f"• 내일({nxt_streak}일차) 보상: {nxt_txt}",
        f"• 하루 1회 · KST 자정 초기화 · {ATTENDANCE_MILESTONE_EVERY}일마다 +{fmt_gold(ATTENDANCE_MILESTONE_BONUS)} 보너스!",
    ]
    return reply("\n".join(lines), [qr("의뢰"), qr("토벌"), qr("방지권"), qr("내정보"), qr("보급")])


def _commission_day_state(player, now):
    """(오늘 완료 횟수, 오늘 완료한 의뢰 id 목록) — 날짜가 다르면 0/[]로 간주 (읽기 전용)."""
    if player.get("patrol_date") != today_kst(now):
        return 0, []
    used = int(player.get("patrol_count", 0) or 0)
    done = []
    for x in (player.get("commission_done_ids") or []):
        try:
            done.append(int(x))
        except Exception:
            pass
    return used, done


def _cmd_patrol(db, player, now, arg: str = ""):
    """[의뢰소] 게시판 · 의뢰 수주 — 하루 총 3회 · 각 의뢰 하루 1회.
    성공: 보상 + 영지 1곳당 +10%(최대 +100%) / 실패: 위로금(20%, 최소 200만) · 병력·무기·영지 피해 없음."""
    reply = scene_reply("commission")
    arg_raw = (arg or "").strip()
    today = today_kst(now)
    used, done_ids = _commission_day_state(player, now)
    limit = commission_daily_limit(player, now)  # v1.2.0: 기본 3회 + '군량 의뢰' 추가분(최대 2회)
    extra_comm = limit - DAILY_PATROL_LIMIT
    left = max(0, limit - used)
    troops = int(player.get("troops", 0) or 0)
    ter_count = len(player.get("territories") or {})
    pct = patrol_bonus_percent(ter_count)

    if not arg_raw:
        lines = [
            "[의뢰소]",
            f"오늘 의뢰 {used}/{limit}회 · 남은 {left}회 · 영지 보너스 +{pct}% · 보유 병력 {troops:,}명",
        ]
        for c in COMMISSIONS:
            if c["id"] in done_ids:
                state = "완료"
            elif used >= limit:
                state = "오늘 횟수 소진"
            elif troops < c["troops"]:
                state = f"병력 부족 ({troops}/{c['troops']}명)"
            else:
                state = "가능"
            lines.extend([
                "",
                f"[{c['id']}]",
                f"의뢰 : {c['name']}",
                f"랭크 : {c['rank']}",
                f"보상 : {fmt_gold(c['reward']).replace(' 골드', ' G')}",
                f"기한 : {c['deadline']}",
                f"출정인원 : {c['troops']}명",
                f"조건 : {c['condition']}",
                f"성공률 : {c['success_rate']:g}%",
                f"상태 : {state}",
            ])
        lines.extend([
            "",
            f"명령: '의뢰 1' ~ '의뢰 5' (각 의뢰 하루 1회 · 하루 총 {limit}회 · 병력은 소모되지 않음)",
        ])
        if extra_comm < FOOD_COMMISSION_EXTRA_MAX and used >= limit:
            lines.append(f"• '군량 의뢰'({FOOD_COMMISSION_COST}석)로 오늘 의뢰를 최대 {FOOD_COMMISSION_EXTRA_MAX}회 더 늘릴 수 있습니다.")
        qrs = [qr(f"의뢰 {c['id']}") for c in COMMISSIONS]
        if troops < max(c["troops"] for c in COMMISSIONS):
            qrs.append(qr("모병"))
        qrs.extend([qr("의뢰소"), qr("출석"), qr("토벌")])
        return reply("\n".join(lines), qrs[:10])

    # ── 의뢰 수주 (의뢰 1 ~ 의뢰 5) ──
    a = arg_raw.replace(" ", "").replace("#", "")
    if not (a.isdigit() and int(a) in COMMISSION_MAP):
        return reply(
            f"❌ '{arg_raw}'은(는) 없는 의뢰 번호입니다. [의뢰소]의 1~5번 중에서 골라 주십시오. (예: '의뢰 3')",
            [qr(f"의뢰 {c['id']}") for c in COMMISSIONS] + [qr("의뢰소")],
        )
    cid = int(a)
    c = COMMISSION_MAP[cid]

    if cid in done_ids:
        return reply(
            f"⏳ 주군, [{cid}] {c['name']} 의뢰는 오늘 이미 완료하셨습니다. 다른 의뢰를 선택하시거나 자정(KST)에 다시 오십시오.\n"
            f"• 오늘 의뢰: {used}/{limit}회 (남은 {max(0, limit - used)}회)",
            [qr(f"의뢰 {x['id']}") for x in COMMISSIONS if x["id"] not in done_ids][:5] + [qr("의뢰소"), qr("모병")],
        )
    if used >= limit:
        extra_note = ""
        if extra_comm < FOOD_COMMISSION_EXTRA_MAX:
            extra_note = f"\n• '군량 의뢰'({FOOD_COMMISSION_COST}석)로 오늘 의뢰를 1회 더 늘릴 수 있습니다. (최대 {FOOD_COMMISSION_EXTRA_MAX}회 추가)"
        return reply(
            f"⏳ 주군, 오늘의 의뢰 {limit}회를 모두 마치셨습니다. 자정(KST)에 새 의뢰가 걸립니다.{extra_note}\n"
            f"• 보유 병력: {troops:,}명 · 보유 자금: {fmt_gold_full(player['gold'])}",
            [qr("출석"), qr("토벌"), qr("방지권"), qr("내정보"), qr("보급")],
        )
    if troops < c["troops"]:
        return reply(
            f"🛡️ [{cid}] {c['name']} 의뢰 — 병력이 부족합니다.\n"
            f"• 출정인원: {c['troops']}명 (현재 {troops:,}명)\n"
            f"• '모병'은 10명당 500만 골드이며, 병력은 의뢰에 소모되지 않습니다.\n"
            f"• '출석'으로 군자금을 모아 '모병'을 명하십시오.",
            [qr("모병"), qr("출석"), qr("의뢰소"), qr("내정보")],
        )

    # 상태 반영: 날짜가 바뀌었으면 일일 상태를 먼저 초기화한 뒤 1회 소모
    if player.get("patrol_date") != today:
        player["patrol_date"] = today
        player["patrol_count"] = 0
        player["commission_done_ids"] = []
        used, done_ids = 0, []
    player["patrol_count"] = used + 1
    player["commission_done_ids"] = done_ids + [cid]
    remaining = max(0, limit - player["patrol_count"])
    success = _rng() * 100.0 < c["success_rate"]
    bonus = patrol_bonus_gold(c["reward"], ter_count)
    if success:
        gained = c["reward"] + bonus
        player["gold"] += gained
        if ter_count > 0:
            bonus_txt = (
                f"+{fmt_gold(bonus)} (영지 {ter_count}곳 → 최대 +{PATROL_TERRITORY_BONUS_CAP}% 적용)"
                if ter_count > 10 else f"+{fmt_gold(bonus)} (영지 {ter_count}곳 × {PATROL_TERRITORY_BONUS_STEP}%)"
            )
        else:
            bonus_txt = "없음"
        lines = [
            f"🏆 [의뢰 성공 — {cid}. {c['name']} ({c['rank']})]",
            c["success_line"],
            "",
            f"• 기본 보상: +{fmt_gold(c['reward'])}",
            f"• 영지 보너스: {bonus_txt}",
            f"• 합계 획득: +{fmt_gold_full(gained)}",
            f"• 오늘 의뢰: {player['patrol_count']}/{limit}회 (남은 {remaining}회 · KST 자정 초기화)",
            f"• 보유 자금: {fmt_gold_full(player['gold'])}",
        ]
        return reply("\n".join(lines), [qr("의뢰소"), qr("출석"), qr("토벌"), qr("방지권"), qr("내정보")])

    consolation = commission_consolation(c["reward"])
    player["gold"] += consolation
    lines = [
        f"💨 [의뢰 실패 — {cid}. {c['name']} ({c['rank']})]",
        c["fail_line"],
        "",
        "• 병력·무기·영지 피해 없음 (병력은 소모되지 않습니다)",
        f"• 위로금: +{fmt_gold_full(consolation)} (기본 보상의 {COMMISSION_CONSOLATION_RATE}%)",
        f"• 오늘 의뢰: {player['patrol_count']}/{limit}회 (남은 {remaining}회 · KST 자정 초기화)",
        f"• 보유 자금: {fmt_gold_full(player['gold'])}",
    ]
    return reply("\n".join(lines), [qr("의뢰소"), qr("출석"), qr("토벌"), qr("방지권"), qr("내정보")])


def _raid_done_text(player, now=None, scene: str = "raid_hard"):
    tickets = int(player.get("protect_tickets", 0) or 0)
    reply = scene_reply(scene)
    shield_txt = "보유" if player.get("first_destroy_shield", True) else "사용 완료"
    extra_note = ""
    if now is not None:
        extra_used = _extra_food_used_today(player, "food_extra_raid_date", "food_extra_raid_used", now)
        if extra_used < FOOD_RAID_EXTRA_MAX:
            extra_note = (
                f"\n• '군량 토벌'({FOOD_RAID_COST}석)로 오늘 토벌을 1회 더 늘릴 수 있습니다. "
                f"(하루 최대 {FOOD_RAID_EXTRA_MAX}회 추가)"
            )
    return reply(
        "⏳ 주군, 오늘의 토벌은 이미 마치셨습니다. 내일 자정(KST)에 새 토벌군이 출정합니다.\n"
        f"• 보유 파괴방지권: {tickets}장 · 최초 파괴 방어: {shield_txt}\n"
        f"• 보유 자금: {fmt_gold_full(player['gold'])}{extra_note}",
        [qr("방지권"), qr("검강화"), qr("출석"), qr("의뢰"), qr("내정보")],
    )


def _cmd_raid_menu(db, player, now):
    """토벌 메뉴 — 3개 보스의 내 승률·보상·보유 파괴방지권 안내."""
    reply = scene_reply("raid_hard")
    today = today_kst(now)
    raid_limit = raid_daily_limit(player, now)  # v1.2.0: 기본 1회 + '군량 토벌' 추가분(최대 1회)
    extra_raid = raid_limit - DAILY_RAID_LIMIT
    if player.get("raid_date") == today and int(player.get("raid_count", 0) or 0) >= raid_limit:
        return _raid_done_text(player, now, scene="raid_hard")
    power = calc_power(player)
    tickets = int(player.get("protect_tickets", 0) or 0)
    pity = int(player.get("raid_pity", 0) or 0)
    header_extra = f" (군량 토벌 +{extra_raid}회 포함)" if extra_raid else ""
    lines = [
        f"🏹 [일일 토벌 — 하루 {raid_limit}회{header_extra} · KST 자정 초기화]",
        f"• 주군의 전투력: {power:,} · 보유 파괴방지권: {tickets}장"
        + (f" · 초급 연속 무득: {pity}회 (다음 초급 승리 확정)" if pity else ""),
        "",
    ]
    for tier in RAID_TIER_ORDER:
        cfg = RAID_TIERS[tier]
        ch = raid_win_chance(player, tier)
        if tier == "초급":
            reward = f"+{fmt_gold(cfg['win_gold'])} + 파괴방지권 1장 ({int(RAID_TICKET_DROP_RATE)}%, 연속 무득 시 다음 승리 확정)"
        elif tier == "중급":
            reward = f"+{fmt_gold(cfg['win_gold'])} + 파괴방지권 1장 확정"
        else:
            reward = f"+{fmt_gold(cfg['win_gold'])} + 파괴방지권 1장 확정 + {int(RAID_TOP_EXTRA_TICKET_RATE)}% 추가 1장(최대 2장)"
        lines.append(f"◈ {tier} — {cfg['name']} (추천 {cfg['recommend']})")
        lines.append(f"   승률 {ch:g}% · 승리: {reward}")
        lines.append(f"   패배: 위로금 +{fmt_gold(cfg['lose_gold'])} (무기·영지 피해 없음)")
    lines.append("")
    lines.append(f"명령: '토벌 초급' · '토벌 중급' · '토벌 상급' — 하루 {raid_limit}회만 도전할 수 있습니다.")
    lines.append("• 파괴방지권 더 얻기: '화계'(적벽 화계) 승리 +1장 · '천하비무 여포' 첫 승리 +1장")
    if extra_raid < FOOD_RAID_EXTRA_MAX:
        lines.append(f"• 한도 추가: '군량 토벌'({FOOD_RAID_COST}석)로 오늘 토벌 {FOOD_RAID_EXTRA_MAX}회를 더 늘릴 수 있습니다.")
    return reply(
        "\n".join(lines),
        [qr("토벌 초급"), qr("토벌 중급"), qr("토벌 상급"), qr("방지권"), qr("검강화"), qr("내정보")],
    )


def _cmd_raid(db, player, now, tier: str):
    """토벌 도전 — 하루 1회(+군량 토벌 최대 1회 추가). 패배해도 무기·영지 피해 없음. 승리 시 골드 + 파괴방지권."""
    scene_key = RAID_TIER_SCENES.get(tier, "raid_hard")
    reply = scene_reply(scene_key)
    if tier not in RAID_TIERS:
        return reply(
            f"❌ '{tier}' 토벌 대상이 없습니다. '초급' · '중급' · '상급' 중에서 선택해 주십시오.",
            [qr("토벌 초급"), qr("토벌 중급"), qr("토벌 상급"), qr("토벌")],
        )
    today = today_kst(now)
    raid_limit = raid_daily_limit(player, now)
    if player.get("raid_date") != today:
        player["raid_date"] = today
        player["raid_count"] = 0
    if int(player.get("raid_count", 0) or 0) >= raid_limit:
        return _raid_done_text(player, now, scene=scene_key)

    cfg = RAID_TIERS[tier]
    power = calc_power(player)
    chance = raid_win_chance(player, tier)
    player["raid_count"] = int(player.get("raid_count", 0) or 0) + 1
    old_tickets = int(player.get("protect_tickets", 0) or 0)
    old_pity = int(player.get("raid_pity", 0) or 0)
    won = _rng() * 100.0 < chance

    if won:
        player["gold"] += cfg["win_gold"]
        if tier == "초급":
            if old_pity >= 1:
                player["protect_tickets"] = old_tickets + 1
                player["raid_pity"] = 0
                ticket_note = "파괴방지권 +1장 (연속 무득 보정 — 확정 지급!)"
            elif _rng() * 100.0 < RAID_TICKET_DROP_RATE:
                player["protect_tickets"] = old_tickets + 1
                player["raid_pity"] = 0
                ticket_note = "파괴방지권 +1장 획득!"
            else:
                player["raid_pity"] = old_pity + 1
                ticket_note = f"파괴방지권은 나오지 않았습니다 (연속 무득 {player['raid_pity']}회 → 다음 초급 승리 시 확정)"
        elif tier == "중급":
            player["protect_tickets"] = old_tickets + 1
            player["raid_pity"] = 0
            ticket_note = "파괴방지권 +1장 확정 획득!"
        else:  # 상급
            extra = _rng() * 100.0 < RAID_TOP_EXTRA_TICKET_RATE
            player["protect_tickets"] = old_tickets + (2 if extra else 1)
            player["raid_pity"] = 0
            ticket_note = (
                "파괴방지권 +2장 획득! (확정 1장 + 추가 1장 대박!)" if extra
                else "파괴방지권 +1장 확정 획득!"
            )
        lines = [
            f"🏆 [토벌 승리 — {tier} · {cfg['name']}]",
            f"• 전투력 {power:,} · 승률 {chance:g}% → 승리!",
            f"• 획득 골드: +{fmt_gold_full(cfg['win_gold'])}",
            f"• {ticket_note}",
            f"• 보유 파괴방지권: {player['protect_tickets']}장 · 🛡️ {protection_summary(player)}",
            f"• 오늘 토벌: {player['raid_count']}/{raid_limit}회 (내일 KST 자정 초기화)",
            f"• 현재 자금: {fmt_gold_full(player['gold'])}",
        ]
        return reply("\n".join(lines), [qr("방지권"), qr("검강화"), qr("출석"), qr("의뢰"), qr("내정보")])

    # 패배: 무기 파괴·영지 상실 등 피해 없음. 위로금 지급 (초급은 pity 누적)
    player["gold"] += cfg["lose_gold"]
    lines = [
        f"💨 [토벌 패배 — {tier} · {cfg['name']}]",
        f"• 전투력 {power:,} · 승률 {chance:g}% → 패배…",
        "• 무기 파괴·영지 상실 등 피해는 일절 없습니다.",
        f"• 위로금: +{fmt_gold_full(cfg['lose_gold'])}",
    ]
    if tier == "초급":
        player["raid_pity"] = old_pity + 1
        lines.append(f"• 연속 무득 {player['raid_pity']}회 → 다음 초급 승리 시 파괴방지권 확정")
    lines.extend([
        f"• 보유 파괴방지권: {old_tickets}장",
        f"• 오늘 토벌: {player['raid_count']}/{raid_limit}회 (내일 KST 자정 초기화)",
        f"• 현재 자금: {fmt_gold_full(player['gold'])}",
    ])
    return reply("\n".join(lines), [qr("방지권"), qr("검강화"), qr("출석"), qr("의뢰"), qr("내정보")])


def _cmd_protect(db, player, now, arg: str = ""):
    """방지권/파방 — 파괴방지권 보유량·파방 모드 조회/설정.
    [v1.1.1] 기본은 수동(off) — '파방강화'로 원할 때만 사용. '파방 켬'/'방지권 18' 등으로 자동 보호를 명시적으로 켤 수 있다."""
    reply = scene_reply("forge")
    arg_raw = (arg or "").strip()
    tickets = int(player.get("protect_tickets", 0) or 0)
    shield_on = bool(player.get("first_destroy_shield", True))
    shield_txt = "보유 (생애 1회 — '파방강화' 또는 자동 보호 시 사용)" if shield_on else "사용 완료"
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
            "• 획득: '토벌' 승리 (하루 1회) · '화계'(적벽 화계) 승리 · '천하비무 여포' 첫 승리",
        ]
        return reply(
            "\n".join(lines),
            [qr("파방강화"), qr("파방 켬"), qr("방지권 18"), qr("방지권 끔"), qr("토벌"), qr("검강화"), qr("내정보")],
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
            [qr("파방강화"), qr("방지권"), qr("검강화"), qr("토벌"), qr("내정보")],
        )
    if a in ("켬", "켜기", "키기", "on", "all", "전체", "자동"):
        player["protect_mode"] = "all"
        return reply(
            "✅ 파괴방지권 자동 보호를 켰습니다 (파방: 전체 자동).\n"
            "• 이제 일반 '검강화'에서 +10강 이상 '파괴' 판정 시 최초 파괴 방어 → 파괴방지권 1장 순서로 자동 소모하여 단계를 지켜냅니다.\n"
            f"• 보유 파괴방지권: {tickets}장",
            [qr("파방강화"), qr("방지권"), qr("검강화"), qr("토벌"), qr("내정보")],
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
    """둔전 — 하루 3회 · 0 G. 기본 30~60석 + 영지별 식량 보너스(곡창 +15·궁 +12·평야 +10·산 +3, 상한 +100석), 15% 풍년 ×1.5."""
    reply = scene_reply("farm")
    today = today_kst(now)
    used = _safe_int(player.get("farm_count", 0), 0) if player.get("farm_date") == today else 0
    if used >= FOOD_FARM_DAILY_LIMIT:
        return reply(
            f"🌾 주군, 오늘의 둔전 수확은 모두 마치셨습니다. ({used}/{FOOD_FARM_DAILY_LIMIT}회)\n"
            f"• 보유 군량: {int(player.get('food', 0) or 0):,}석\n"
            f"• 자정(KST)이 지나면 내일 다시 {FOOD_FARM_DAILY_LIMIT}회 수확할 수 있습니다.\n"
            f"• '군량'에서 사용처를 보시고, '채굴'로 현철을 캐실 수 있습니다.",
            [qr("군량"), qr("채굴"), qr("대장간"), qr("내정보"), qr("둔전")],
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
    remaining = max(0, FOOD_FARM_DAILY_LIMIT - player["farm_count"])

    flavor = FARM_FLAVOR_LINES[(player["farm_count"] - 1) % len(FARM_FLAVOR_LINES)]
    bonus_detail = territory_food_bonus_text(breakdown)
    if raw_bonus > bonus:
        bonus_detail += f" (상한 {FOOD_TERRITORY_BONUS_CAP}석 적용)"
    lines = [
        f"🌾 [둔전 수확 — 하루 {FOOD_FARM_DAILY_LIMIT}회 · 0 G]",
        flavor,
        f"• 수확: +{gained}석 (기본 {base}석 + 영지 보너스 {bonus}석)",
        f"• 영지 보너스 +{bonus}석 — {bonus_detail}",
    ]
    if bounty:
        lines.append(f"• ✨ 풍년(대풍)! {subtotal}석 × {FOOD_FARM_BOUNTY_MULT:g} = +{gained}석!")
    lines.extend([
        f"• 보유 군량: {player['food']:,}석",
        f"• 오늘 남은 둔전: {remaining}/{FOOD_FARM_DAILY_LIMIT}회 (KST 자정 초기화)",
    ])
    return reply("\n".join(lines), [qr("둔전"), qr("군량"), qr("채굴"), qr("내정보")])


def _cmd_food_menu(db, player, now):
    """군량 메뉴 — 읽기 전용(상태 변경 없음 → Upstash SET 생략)."""
    reply = scene_reply("farm")
    food = int(player.get("food", 0) or 0)
    left = farm_remaining_today(player, now)
    extra_comm = _extra_food_used_today(player, "food_extra_commission_date", "food_extra_commission_used", now)
    extra_raid = _extra_food_used_today(player, "food_extra_raid_date", "food_extra_raid_used", now)
    lines = [
        "🌾 [군량 — 둔전 · 사용처]",
        f"• 보유 군량: {food:,}석",
        f"• 오늘 남은 둔전: {left}/{FOOD_FARM_DAILY_LIMIT}회 (하루 3회 · 0 G · KST 자정 초기화)",
        "• 영지 보너스: 곡창(형주·익주·강하) +15석 / 궁 +12석 / 평야 +10석 / 산 +3석 (상한 100석)",
        "",
        f"1) 군량 병력 — {FOOD_TROOP_COST}석 → 병력 +{FOOD_TROOP_GAIN}명",
        f"2) 군량 의뢰 — {FOOD_COMMISSION_COST}석 → 오늘 의뢰 +1회 (하루 최대 {FOOD_COMMISSION_EXTRA_MAX}회 추가 · 오늘 {extra_comm}/{FOOD_COMMISSION_EXTRA_MAX})",
        f"3) 군량 토벌 — {FOOD_RAID_COST}석 → 오늘 토벌 +1회 (하루 최대 {FOOD_RAID_EXTRA_MAX}회 추가 · 오늘 {extra_raid}/{FOOD_RAID_EXTRA_MAX})",
        f"4) 군량 환전 — {FOOD_EXCHANGE_COST}석 → {fmt_gold_full(FOOD_EXCHANGE_GOLD)}",
        "",
        "명령: '둔전' · '군량 병력' · '군량 의뢰' · '군량 토벌' · '군량 환전'",
    ]
    return reply(
        "\n".join(lines),
        [qr("둔전"), qr("군량 병력"), qr("군량 의뢰"), qr("군량 토벌"), qr("군량 환전"), qr("내정보")],
    )


def _food_lack_text(player, need: int, what: str):
    food = int(player.get("food", 0) or 0)
    reply = scene_reply("farm")
    return reply(
        f"💸 군량이 부족합니다 — {what}에는 {need}석이 필요합니다. (보유 {food}석)\n"
        f"• '둔전'으로 군량을 수확하십시오. (하루 {FOOD_FARM_DAILY_LIMIT}회 · 0 G · KST 자정 초기화)",
        [qr("둔전"), qr("군량"), qr("내정보")],
    )


def _cmd_food_troops(db, player, now):
    """군량 병력 — 20석 → 병력 +10명 (0 G). [v1.7.0] 새 병사는 미배치로."""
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
        f"• {TROOP_RESERVE_LABEL} +{FOOD_TROOP_GAIN}명 → {TROOP_RESERVE_LABEL} {player['troops_reserve']:,}명\n"
        f"• 보유 병력: {player['troops']:,}명 ({troop_breakdown_text(player)})\n"
        f"• 분배: '창병 10' · '방패병 10' · '궁수 10' · '창병 전부' ('병력'으로 현황)\n"
        f"• 남은 군량: {player['food']:,}석 · 보유 자금: {fmt_gold_full(player['gold'])}",
        [qr("병력"), qr("창병 10"), qr("방패병 10"), qr("궁수 10"), qr("내정보")],
    )


def _cmd_food_commission(db, player, now):
    """군량 의뢰 — 60석 → 오늘 [의뢰소] 한도 +1회 (하루 최대 2회 추가). 각 의뢰 1일 1회 제한은 그대로."""
    reply = scene_reply("farm")
    today = today_kst(now)
    food = int(player.get("food", 0) or 0)
    used_extra = _extra_food_used_today(player, "food_extra_commission_date", "food_extra_commission_used", now)
    if used_extra >= FOOD_COMMISSION_EXTRA_MAX:
        return reply(
            f"⏳ 주군, 오늘의 '군량 의뢰' 추가 횟수({FOOD_COMMISSION_EXTRA_MAX}회)를 모두 쓰셨습니다.\n"
            f"• 오늘 의뢰 한도: {DAILY_PATROL_LIMIT + used_extra}회 (기본 {DAILY_PATROL_LIMIT} + 군량 보충 {used_extra})\n"
            f"• 보유 군량: {food:,}석 · 자정(KST)에 초기화됩니다.",
            [qr("의뢰소"), qr("둔전"), qr("군량"), qr("내정보")],
        )
    if food < FOOD_COMMISSION_COST:
        return _food_lack_text(player, FOOD_COMMISSION_COST, "군량 의뢰")
    if player.get("food_extra_commission_date") != today:
        player["food_extra_commission_date"] = today
        player["food_extra_commission_used"] = 0
    player["food_extra_commission_used"] = int(player.get("food_extra_commission_used", 0) or 0) + 1
    player["food"] = food - FOOD_COMMISSION_COST
    new_extra = player["food_extra_commission_used"]
    limit = DAILY_PATROL_LIMIT + new_extra
    used_today = int(player.get("patrol_count", 0) or 0) if player.get("patrol_date") == today else 0
    left = max(0, limit - used_today)
    return reply(
        "📜 [군량 의뢰 — 오늘 의뢰 한도 +1회]\n"
        f"• 군량 {FOOD_COMMISSION_COST}석을 지급하여 오늘 [의뢰소] 한도를 늘렸습니다.\n"
        f"• 오늘 의뢰 한도: {DAILY_PATROL_LIMIT} + {new_extra} = {limit}회 (오늘 사용 {used_today}/{limit}회 · 남은 {left}회)\n"
        f"• 추가 오늘: {new_extra}/{FOOD_COMMISSION_EXTRA_MAX}회 · 각 의뢰 1일 1회 제한은 그대로 (의뢰 5종 중 최대 5회)\n"
        f"• 남은 군량: {player['food']:,}석",
        [qr("의뢰소"), qr("의뢰 4"), qr("의뢰 5"), qr("군량"), qr("내정보")],
    )


def _cmd_food_raid(db, player, now):
    """군량 토벌 — 100석 → 오늘 토벌 한도 +1회 (하루 최대 1회 추가)."""
    reply = scene_reply("farm")
    today = today_kst(now)
    food = int(player.get("food", 0) or 0)
    used_extra = _extra_food_used_today(player, "food_extra_raid_date", "food_extra_raid_used", now)
    if used_extra >= FOOD_RAID_EXTRA_MAX:
        return reply(
            f"⏳ 주군, 오늘의 '군량 토벌' 추가 횟수({FOOD_RAID_EXTRA_MAX}회)를 이미 쓰셨습니다.\n"
            f"• 오늘 토벌 한도: {DAILY_RAID_LIMIT + used_extra}회 · 보유 군량: {food:,}석\n"
            f"• 자정(KST)에 초기화됩니다.",
            [qr("토벌"), qr("둔전"), qr("군량"), qr("내정보")],
        )
    if food < FOOD_RAID_COST:
        return _food_lack_text(player, FOOD_RAID_COST, "군량 토벌")
    if player.get("food_extra_raid_date") != today:
        player["food_extra_raid_date"] = today
        player["food_extra_raid_used"] = 0
    player["food_extra_raid_used"] = int(player.get("food_extra_raid_used", 0) or 0) + 1
    player["food"] = food - FOOD_RAID_COST
    new_extra = player["food_extra_raid_used"]
    limit = DAILY_RAID_LIMIT + new_extra
    used_today = int(player.get("raid_count", 0) or 0) if player.get("raid_date") == today else 0
    left = max(0, limit - used_today)
    return reply(
        "🏹 [군량 토벌 — 오늘 토벌 한도 +1회]\n"
        f"• 군량 {FOOD_RAID_COST}석을 군사들에게 지급하여 오늘 토벌 출정을 한 번 더 준비했습니다.\n"
        f"• 오늘 토벌 한도: {DAILY_RAID_LIMIT} + {new_extra} = {limit}회 (오늘 사용 {used_today}/{limit}회 · 남은 {left}회)\n"
        f"• 추가 오늘: {new_extra}/{FOOD_RAID_EXTRA_MAX}회 · '토벌 초급/중급/상급'으로 출정\n"
        f"• 남은 군량: {player['food']:,}석",
        [qr("토벌"), qr("토벌 초급"), qr("토벌 상급"), qr("군량"), qr("내정보")],
    )


def _cmd_food_exchange(db, player, now):
    """군량 환전 — 40석 → 1,000만 골드 (비상 군자금)."""
    reply = scene_reply("farm")
    food = int(player.get("food", 0) or 0)
    if food < FOOD_EXCHANGE_COST:
        return _food_lack_text(player, FOOD_EXCHANGE_COST, "군량 환전")
    player["food"] = food - FOOD_EXCHANGE_COST
    player["gold"] = int(player.get("gold", 0) or 0) + FOOD_EXCHANGE_GOLD
    return reply(
        "💰 [군량 환전 — 비상 군자금]\n"
        f"• 군량 {FOOD_EXCHANGE_COST}석을 상인에게 넘기고 {fmt_gold_full(FOOD_EXCHANGE_GOLD)}을 받았습니다.\n"
        f"• 남은 군량: {player['food']:,}석\n"
        f"• 보유 자금: {fmt_gold_full(player['gold'])}",
        [qr("군량 환전"), qr("둔전"), qr("군량"), qr("보급"), qr("내정보")],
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
            f"• '대장간'에서 철강화·파방제작·숫돌을 만드십시오.",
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
    """대장간 메뉴 — 읽기 전용(상태 변경 없음 → Upstash SET 생략)."""
    reply = scene_reply("forge")
    iron = int(player.get("iron", 0) or 0)
    stone = int(player.get("dragon_stone", 0) or 0)
    ws_on = float(player.get("whetstone_bonus", 0.0) or 0.0) > 0
    left = mine_remaining_today(player, now)
    ws_txt = f"활성 (+{WHETSTONE_BONUS:.1f}%p — 다음 강화 1회에 적용)" if ws_on else "없음 (숫돌로 연마 가능)"
    lines = [
        "⚒️ [대장간 — 현철 · 용린석 · 제작]",
        f"• 보유 현철: {iron:,}개 · 용린석: {stone:,}개",
        f"• 숫돌 연마 효과: {ws_txt}",
        f"• 오늘 남은 채굴: {left}/{MINE_DAILY_LIMIT}회 (하루 3회 · 0 G · KST 자정 초기화)",
        "• 산악 영지(태항산·무릉산·검각산·왕옥산·회계산) 보유 시 채굴 현철 +1",
        "",
        f"1) 철강화 — 현철 {IRON_ENHANCE_COST}개 → 0 G 검강화 1회 ('철파방강화'는 파방 보호)",
        f"2) 파방제작 — 현철 {IRON_TICKET_COST}개 + 용린석 {TICKET_DRAGON_STONE_COST}개 → 파괴방지권 1장",
        f"3) 숫돌 — 현철 {WHETSTONE_IRON_COST}개 → 다음 강화 1회 성공률 +{WHETSTONE_BONUS:.1f}%p (유지 확률에서 차감 · 파괴 확률 불변)",
        f"4) 낡은 지도 — 골드 2,000만 + 용린석 {SEAL_MAP_STONE_COST}개",
        "    └ 용도가 적히지 않은 빛바랜 비단지도. 펼치면 무언가 보일지도 모른다.",
        "",
        "명령: '채굴' · '철강화' · '파방제작' · '숫돌' · '지도 제작' · '지도 펼치기'",
        "• 파괴방지권은 '토벌'·'화계'(적벽 화계)·'천하비무 여포'·'장군 소환'으로도 얻습니다.",
    ]
    return reply(
        "\n".join(lines),
        [qr("채굴"), qr("철강화"), qr("파방제작"), qr("숫돌"), qr("지도 제작"), qr("지도 펼치기"), qr("내정보")],
    )


def _cmd_craft_ticket(db, player, now):
    """파방제작 — 현철 8개 + 용린석 2개 → 파괴방지권 1장."""
    reply = scene_reply("forge")
    iron = int(player.get("iron", 0) or 0)
    stone = int(player.get("dragon_stone", 0) or 0)
    if iron < IRON_TICKET_COST or stone < TICKET_DRAGON_STONE_COST:
        lack = []
        if iron < IRON_TICKET_COST:
            lack.append(f"현철 {IRON_TICKET_COST - iron}개 부족 (필요 {IRON_TICKET_COST}·보유 {iron})")
        if stone < TICKET_DRAGON_STONE_COST:
            lack.append(f"용린석 {TICKET_DRAGON_STONE_COST - stone}개 부족 (필요 {TICKET_DRAGON_STONE_COST}·보유 {stone})")
        return reply(
            "⛏️ 파방제작 재료가 부족합니다.\n"
            f"• {' / '.join(lack)}\n"
            f"• '채굴'(하루 {MINE_DAILY_LIMIT}회·0 G)로 현철과 용린석({MINE_DRAGON_STONE_RATE:g}%)을 캐십시오.",
            [qr("채굴"), qr("대장간"), qr("내정보")],
        )
    player["iron"] = iron - IRON_TICKET_COST
    player["dragon_stone"] = stone - TICKET_DRAGON_STONE_COST
    player["protect_tickets"] = int(player.get("protect_tickets", 0) or 0) + 1
    return reply(
        "🛡️ [파방제작 — 파괴방지권 1장 완성!]\n"
        f"• 현철 {IRON_TICKET_COST}개 + 용린석 {TICKET_DRAGON_STONE_COST}개를 대장간에 넣어 파괴방지권 1장을 벼렸습니다.\n"
        f"• 보유 파괴방지권: {player['protect_tickets']}장\n"
        f"• 남은 현철: {player['iron']:,}개 · 용린석: {player['dragon_stone']:,}개\n"
        f"• 🛡️ {protection_summary(player)}",
        [qr("파방강화"), qr("채굴"), qr("대장간"), qr("방지권"), qr("내정보")],
    )


def _cmd_whetstone(db, player, now):
    """숫돌 — 현철 4개 → 다음 강화 1회 성공률 +3.0%p (유지 확률에서 먼저 차감, 파괴 확률 불변)."""
    reply = scene_reply("forge")
    lv = int(player.get("enhance_level", 0) or 0)
    iron = int(player.get("iron", 0) or 0)
    ws_on = float(player.get("whetstone_bonus", 0.0) or 0.0) > 0
    if ws_on:
        return reply(
            f"🪨 이미 숫돌 연마 효과가 활성화되어 있습니다 (+{WHETSTONE_BONUS:.1f}%p).\n"
            "• 중첩되지 않습니다 — 다음 강화 1회에 적용되어 소모된 뒤 다시 사용하실 수 있습니다.\n"
            f"• 보유 현철: {iron:,}개",
            [qr("검강화"), qr("대장간"), qr("내정보")],
        )
    if lv <= 0:
        return reply(
            "🪨 현재 +0강은 성공률 100%라 숫돌을 아낄 수 있습니다.\n"
            f"• +1강 이상에서 '숫돌'을 명하시면 다음 강화 성공률이 +{WHETSTONE_BONUS:.1f}%p 올라갑니다. (소모 없음)\n"
            f"• 보유 현철: {iron:,}개",
            [qr("검강화"), qr("대장간"), qr("내정보")],
        )
    if lv >= MAX_ENHANCE_LEVEL:
        return reply(
            "🪨 이미 최고 경지 +20강입니다. 더 강화할 수 없어 숫돌을 쓰지 않았습니다.\n"
            f"• 보유 현철: {iron:,}개",
            [qr("검판매"), qr("진급"), qr("대장간"), qr("내정보")],
        )
    if iron < WHETSTONE_IRON_COST:
        return reply(
            f"⛏️ 현철이 부족합니다 — 숫돌에는 현철 {WHETSTONE_IRON_COST}개가 필요합니다. (보유 {iron}개)\n"
            f"• '채굴'(하루 {MINE_DAILY_LIMIT}회 · 0 G)로 현철을 캐십시오.",
            [qr("채굴"), qr("대장간"), qr("내정보")],
        )
    player["iron"] = iron - WHETSTONE_IRON_COST
    player["whetstone_bonus"] = WHETSTONE_BONUS
    b_s, b_k, b_d = enhance_rates(lv)
    s, k, d, _applied = whetstone_rates(lv, True)
    nxt = lv + 1
    return reply(
        f"🪨 [숫돌 — 다음 강화 1회 성공률 +{WHETSTONE_BONUS:.1f}%p]\n"
        f"• 현철 {WHETSTONE_IRON_COST}개로 숫돌을 갈았습니다. 다음 '검강화'·'파방강화'·'철강화' 1회에 적용됩니다.\n"
        f"• +{lv}→+{nxt}: 성공 {b_s:g}% / 유지 {b_k:g}% / 파괴 {b_d:g}% → 성공 {s:g}% / 유지 {k:g}% / 파괴 {d:g}%\n"
        "• 유지 확률에서 먼저 차감하며 파괴 확률은 오르지 않습니다. 1회 판정 후 소모됩니다.\n"
        f"• 남은 현철: {player['iron']:,}개",
        [qr("검강화"), qr("파방강화"), qr("대장간"), qr("내정보")],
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
    """(최종%, 기본%, 피로도%) — 전투력 비율 20~85% + 방어 피로도 min(30, 횟수×5)%p + 병종 상성(±10%p), 최종 상한 95%."""
    a = max(0, calc_power(challenger))
    d = max(0, calc_power(holder))
    total = a + d
    ratio = (a / total) if total > 0 else 0.5
    base = max(SEAL_CHANCE_MIN, min(SEAL_CHANCE_MAX, ratio * 100.0))
    bonus = min(SEAL_FATIGUE_CAP, max(0, _safe_int(fatigue_defenses, 0)) * SEAL_FATIGUE_STEP)
    matchup = troop_matchup_bonus_pct(challenger, holder)
    return min(SEAL_CHANCE_TOTAL_CAP, base + bonus + matchup), base, bonus


def _cmd_craft_mystery_map(db, player, now):
    """대장간 4번 — 낡은 지도 제작: 골드 2,000만 + 용린석 2개 → mystery_maps +1 (여전히 정체 불명)."""
    reply = scene_reply("forge")
    gold = _safe_int(player.get("gold", 0), 0)
    stone = _safe_int(player.get("dragon_stone", 0), 0)
    lack = []
    if gold < SEAL_MAP_GOLD_COST:
        lack.append(f"골드 {SEAL_MAP_GOLD_COST - gold:,} 부족 (필요 {SEAL_MAP_GOLD_COST:,}·보유 {gold:,})")
    if stone < SEAL_MAP_STONE_COST:
        lack.append(f"용린석 {SEAL_MAP_STONE_COST - stone}개 부족 (필요 {SEAL_MAP_STONE_COST}·보유 {stone})")
    if lack:
        return reply(
            "📜 낡은 지도를 만들 재료가 부족합니다.\n"
            f"• {' / '.join(lack)}\n"
            f"• '채굴'(하루 {MINE_DAILY_LIMIT}회 · 0 G · 용린석 {MINE_DRAGON_STONE_RATE:g}%)로 용린석을 모으십시오.",
            [qr("대장간"), qr("채굴"), qr("내정보")],
        )
    player["gold"] = gold - SEAL_MAP_GOLD_COST
    player["dragon_stone"] = stone - SEAL_MAP_STONE_COST
    player["mystery_maps"] = _safe_int(player.get("mystery_maps", 0), 0) + 1
    return reply(
        "📜 오래된 비단지도를 손에 넣었습니다. 붉은 실로 봉인된 채 알아볼 수 없는 문양만 희미하게 비칩니다.\n"
        "• '지도 펼치기'로 봉인을 풀어 보십시오.",
        [qr("지도 펼치기"), qr("대장간"), qr("내정보")],
    )


def _cmd_open_mystery_map(db, player, uid, now):
    """지도 펼치기 — 낡은 지도 1장 소모, 붉은 인장의 흔적(은닉 영지 + 주인)을 비공개로 확인.
    '옥새'라는 말은 여기서도 쓰지 않는다. 보유자가 자기 지도를 열면 소모하지 않고 놀려 준다."""
    maps = _safe_int(player.get("mystery_maps", 0), 0)
    if maps < 1:
        return kakao_text(
            "📜 보유한 낡은 지도가 없습니다. 대장간에서 만들 수 있습니다.",
            [qr("대장간"), qr("내정보")],
        )
    seal = ensure_imperial_seal(db, now)
    if seal is None:
        return kakao_text("📜 지도가 아무것도 가리키지 않습니다.", [qr("대장간"), qr("내정보")])
    holder_uid = seal.get("holder_uid") or ""
    if uid == holder_uid:
        # 보유자 본인 — 지도는 소모되지 않는다
        return kakao_text(
            "🗺️ …이 붉은 인장의 기운은 바로 주군 자신의 품에서 나오고 있습니다!",
            [qr("내정보"), qr("대장간")],
        )
    holder = db.get(holder_uid) if holder_uid not in NON_PLAYER_DB_KEYS else None
    holder_name = holder.get("name", "???") if isinstance(holder, dict) else "???"
    player["mystery_maps"] = maps - 1
    prev = seal["discoveries"].get(uid) if isinstance(seal.get("discoveries"), dict) else None
    retry_after = 0
    if isinstance(prev, dict) and _safe_int(prev.get("location_version", 0), 0) == seal["location_version"]:
        if _safe_int(prev.get("retry_after", 0), 0) > now:
            retry_after = _safe_int(prev.get("retry_after", 0), 0)  # 같은 버전이면 재시도 대기 유지
    seal["discoveries"][uid] = {
        "location_version": seal["location_version"],
        "revealed_at": now,
        "retry_after": retry_after,
    }
    ter = seal.get("territory") or ""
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
    return kakao_text(text, [qr("흔적 추적"), qr("내정보"), qr("대장간")])


def _cmd_seal_status(db, player, uid, now):
    """'옥새'/'옥새 확인'/'인장'/'인장 확인' — 보유자에게만 최소한의 문구. 비보유자는 평범한 폴백."""
    seal = _seal_get(db)
    if seal is None or seal.get("holder_uid") != uid:
        return kakao_text(FALLBACK_TEXT, default_quick_replies())
    lines = ["옥새를 보유중입니다."]
    ter = seal.get("territory") or ""
    if ter:
        lines.append(f"위치: {ter}")
    return kakao_text("\n".join(lines), [qr("옥새"), qr("내정보")])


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
        return kakao_text("아직 옮길 수 없습니다.", [qr("옥새"), qr("내정보")])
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
        return kakao_text("🌫️ 현재 따라갈 수 있는 지도의 흔적이 없습니다.", [qr("대장간"), qr("내정보")])
    if seal.get("holder_uid") == uid:
        return kakao_text("옥새를 보유중입니다.", [qr("내정보")])
    discoveries = seal.get("discoveries") if isinstance(seal.get("discoveries"), dict) else {}
    disco = discoveries.get(uid)
    if not isinstance(disco, dict):
        return kakao_text("🌫️ 현재 따라갈 수 있는 지도의 흔적이 없습니다.", [qr("대장간"), qr("내정보")])
    if _safe_int(disco.get("location_version", 0), 0) != seal["location_version"]:
        return kakao_text(
            "🌫️ 지도에 남았던 붉은 흔적이 흩어졌습니다… 그곳엔 아무것도 없습니다. 새 지도로 다시 찾아야 합니다.",
            [qr("대장간"), qr("내정보")],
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
        f"🛡️ 수호자에게 막혔습니다. {fmt_duration(SEAL_RETRY_COOLDOWN)} 뒤 같은 흔적을 다시 추적할 수 있습니다.",
        [qr("내정보"), qr("대장간")],
    )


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
    """(최종%, 기본%, 요새 차감%p) — 전투력 비율 25~85% − (Lv-1)×3%p + 병종 상성(±10%p) + 장군 대결(±6%p), 최종 20~80% 클램프.
    [v1.8.0] 장군이 없으면 장군 보정은 0이라 기존 수치와 100% 동일."""
    a = max(0, calc_power(attacker))
    d = max(0, calc_power(defender))
    total = a + d
    ratio = (a / total) if total > 0 else 0.5
    base = max(CONTEST_BASE_MIN, min(CONTEST_BASE_MAX, ratio * 100.0))
    fort = max(0, _safe_int(ter_lv, 1) - 1) * CONTEST_FORTIFY_PER_LEVEL
    matchup = troop_matchup_bonus_pct(attacker, defender)
    gen_bonus = general_matchup_bonus(attacker, defender, "contest")
    final = max(CONTEST_FINAL_MIN, min(CONTEST_FINAL_MAX, base - fort + matchup + gen_bonus))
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
    left = max(0, DAILY_CONTEST_LIMIT - used)
    owners = all_territory_owners(db)
    lines = [
        "⚔️ [영지쟁탈 — 점령된 영지 공성 (같은 세력 포함)]",
        f"• 오늘 남은 쟁탈: {left}/{DAILY_CONTEST_LIMIT}회 · 참전비 {fmt_gold(CONTEST_ENTRY_COST)} · 최소 병력 {CONTEST_MIN_TROOPS}명",
        f"• 승리: 해당 영지 획득(+Lv 유지) + 3국 점수 +{CONTEST_WIN_WEEK_SCORE} · 패배: 참전비만 소모(검·영지·병력 손실 없음)",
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
    if used >= DAILY_CONTEST_LIMIT:
        return reply(
            f"⏳ 주군, 오늘의 영지쟁탈 {DAILY_CONTEST_LIMIT}회를 모두 마치셨습니다. 자정(KST)에 다시 출정할 수 있습니다.",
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
            [qr("보급"), qr("약탈"), qr("영지쟁탈"), qr("내정보")],
        )
    old_owner = db.get(own["uid"])
    if not isinstance(old_owner, dict):
        return reply(f"❌ {ter_name}의 주인 정보를 찾지 못했습니다.", [qr("영지쟁탈")])
    lv = int(own["level"])
    chance, _base, fort = territory_contest_chance(player, old_owner, lv)
    matchup_line = troop_matchup_line(player, old_owner)
    gen_line = general_battle_line(player)
    gen_line = (gen_line + "\n") if gen_line else ""
    player["gold"] = my_gold - CONTEST_ENTRY_COST
    player["contest_count"] = used + 1
    used_after = used + 1
    left_after = max(0, DAILY_CONTEST_LIMIT - used_after)
    won = _rng() * 100.0 < chance
    if won:
        old_ters = old_owner.get("territories") or {}
        lv_now = int(old_ters.pop(ter_name, lv))
        player.setdefault("territories", {})[ter_name] = lv_now
        _add_week_points(player, CONTEST_WIN_WEEK_SCORE, now)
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
            f"· 승률 {chance:.1f}% (전투력 {calc_power(player):,} vs {calc_power(old_owner):,} · 수비 +{lv_now}강 보정 -{fort:g}%p)\n"
            f"· {matchup_line}\n"
            f"{gen_line}"
            f"· 참전비 {fmt_gold(CONTEST_ENTRY_COST)} 차감 · 3국 미션 점수 +{CONTEST_WIN_WEEK_SCORE}점\n"
            f"· 🛡️ {ter_name}은(는) {CONTEST_SHIELD_SECONDS // 60}분간 재쟁탈 보호됩니다.\n"
            f"· 오늘 남은 쟁탈: {left_after}/{DAILY_CONTEST_LIMIT}회 · 보유 자금: {fmt_gold(player['gold'])}"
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
    intro = (
        f"🛡️ 영지쟁탈 패배 — {own['name']}[{own['faction']}]의 {ter_name}({rank}) +{lv}강 수비를 뚫지 못했습니다.\n"
        f"· 승률 {chance:.1f}% (전투력 {calc_power(player):,} vs {calc_power(old_owner):,} · 수비 +{lv}강 보정 -{fort:g}%p)\n"
        f"· {matchup_line}\n"
        f"{gen_line}"
        f"· 손실: 참전비 {fmt_gold(CONTEST_ENTRY_COST)}뿐 — 검·영지·병력은 그대로입니다.\n"
        f"· 오늘 남은 쟁탈: {left_after}/{DAILY_CONTEST_LIMIT}회 · 보유 자금: {fmt_gold(player['gold'])}"
    )
    desc = f"검·영지·병력 손실 없음 · 보유 영지 {len(player['territories'])}곳 그대로 · 남은 자금 {fmt_gold(player['gold'])}"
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
    cond = TRADE_CONDITIONS.get(str(cond_id or ""))
    return cond["label"] if cond else "알 수 없는 조건"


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
    """제안 생성 — 에스크로 즉시 차감. 반환: (ok, code, offer)."""
    if direction not in ("sell", "buy"):
        return False, "bad_direction", None
    cond = TRADE_CONDITIONS.get(str(cond_id or "").strip())
    if cond is None:
        return False, "bad_cond", None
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
        "📜 거래 규칙 5종 (모두 양방향 — 사고팔기 모두 가능)",
        "① 용린석 1개 ↔ 1,000만 골드",
        "② 현철 10개 ↔ 1,000만 골드",
        "③ 군량 10석 ↔ 500만 골드",
        "④ 파괴방지권 1장 ↔ 1,000만 골드",
        "⑤ 현철 5개 ↔ 군량 10석 (물물교환 · 할인 없음)",
        "• 할인: 판매자가 골드 거래(①~④)에서 0~10% 지정 가능 · 수수료 없음",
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
    "bad_cond": ("err", "거래 조건(1~5)을 선택하십시오."),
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
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; padding:14px 12px 40px; background:radial-gradient(120% 60% at 50% 0%, #14203c 0%, #0b1020 55%, #070b16 100%); color:#e2e8f0;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif; min-height:100vh; }
  .wrap { max-width: 560px; margin: 0 auto; }
  .hero { position:relative; border-radius:18px; overflow:hidden; border:1px solid #2a3554; margin-bottom:14px;
          box-shadow:0 14px 34px rgba(0,0,0,.45), inset 0 0 0 1px rgba(251,191,36,.08); }
  .hero-img { display:block; width:100%; aspect-ratio:2/1; object-fit:cover; }
  .hero-scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(7,11,22,.06) 0%, rgba(7,11,22,.18) 40%, rgba(7,11,22,.82) 78%, #0b1020 100%); }
  .hero-text { position:absolute; left:0; right:0; bottom:0; padding:14px 16px 12px; }
  .hero-kicker { font-size:11px; letter-spacing:.14em; color:#fcd34d; opacity:.9; margin-bottom:4px; }
  .hero-text h1 { font-size:23px; line-height:1.2; margin:0 0 5px; color:#fbbf24;
                  text-shadow:0 2px 14px rgba(0,0,0,.75), 0 0 22px rgba(251,191,36,.25); }
  .hero-text p { margin:0; font-size:12.5px; color:#dbe4f3; line-height:1.5; text-shadow:0 1px 6px rgba(0,0,0,.8); }
  .hero-text p b { color:#fde68a; }
  .panel { background:rgba(17,26,51,.92); border:1px solid #26304d; border-radius:16px; padding:15px; margin-bottom:12px;
           box-shadow:0 8px 22px rgba(0,0,0,.28); }
  .panel-title { font-size:14px; font-weight:800; color:#fbbf24; margin:0 0 4px; }
  label { display:block; font-size:13px; color:#cbd5e1; margin:12px 0 6px; font-weight:600; }
  input[type=text], input[type=password] { width:100%; padding:12px 13px; font-size:16px; border-radius:11px;
         background:#0b1020; color:#f8fafc; border:1px solid #334155; outline:none; }
  input:focus { border-color:#fbbf24; box-shadow:0 0 0 3px rgba(251,191,36,.16); }
  .hint { margin:7px 2px 0; font-size:12px; color:#94a3b8; line-height:1.55; }
  .hint b { color:#fde68a; }
  button { width:100%; margin-top:16px; padding:14px; font-size:16px; font-weight:800; border-radius:12px;
           border:0; background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; cursor:pointer;
           box-shadow:0 6px 18px rgba(245,158,11,.28); }
  .flash { padding:11px 13px; border-radius:11px; margin-bottom:12px; font-size:14px; line-height:1.5; }
  .flash.err { background:#3b1219; border:1px solid #7f1d1d; color:#fecaca; }
  .flash.ok { background:#10281c; border:1px solid #166534; color:#bbf7d0; }
  .item-strip { display:grid; grid-template-columns:repeat(5, 1fr); gap:7px; margin-top:8px; }
  .item-chip { display:flex; flex-direction:column; align-items:center; gap:4px; padding:7px 3px 6px; border-radius:11px;
               background:#0b1020; border:1px solid #26304d; }
  .item-chip img { width:44px; height:44px; border-radius:9px; display:block; border:1px solid #334155; object-fit:cover; }
  .item-chip span { font-size:10.5px; color:#cbd5e1; white-space:nowrap; }
  ul.rules { margin:4px 0 0; padding-left:18px; font-size:13px; color:#cbd5e1; line-height:1.75; }
  .note { font-size:12px; color:#94a3b8; line-height:1.6; margin-top:9px; }
  a { color:#fbbf24; }
  footer { text-align:center; font-size:12px; margin-top:16px; }
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <img class="hero-img" src="/img/scene/trade.jpg" alt="달빛 아래 열린 삼국 시대 야시장">
    <div class="hero-scrim"></div>
    <div class="hero-text">
      <div class="hero-kicker">달빛 야시장 · 주군간 1:1 거래</div>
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
    <div class="panel-title">💎 거래 가능한 자산 5종</div>
    <div class="item-strip">
      <div class="item-chip"><img src="/img/trade/gold.jpg" alt="골드" width="44" height="44"><span>골드</span></div>
      <div class="item-chip"><img src="/img/trade/food.jpg" alt="군량" width="44" height="44"><span>군량</span></div>
      <div class="item-chip"><img src="/img/trade/iron.jpg" alt="현철" width="44" height="44"><span>현철</span></div>
      <div class="item-chip"><img src="/img/trade/dragon_stone.jpg" alt="용린석" width="44" height="44"><span>용린석</span></div>
      <div class="item-chip"><img src="/img/trade/protect_ticket.jpg" alt="파괴방지권" width="44" height="44"><span>파괴방지권</span></div>
    </div>
  </div>
  <div class="panel">
    <div class="panel-title">📜 거래 규칙 5종 (모두 양방향 — 사고팔기 모두 가능)</div>
    <ul class="rules">
      <li>① 용린석 1개 ↔ 1,000만 골드</li>
      <li>② 현철 10개 ↔ 1,000만 골드</li>
      <li>③ 군량 10석 ↔ 500만 골드</li>
      <li>④ 파괴방지권 1장 ↔ 1,000만 골드</li>
      <li>⑤ 현철 5개 ↔ 군량 10석 (물물교환 · 할인 없음)</li>
    </ul>
    <p class="note">판매자는 골드 거래(①~④)에서 0~10% 할인 지정 가능 · 수수료 없음 · 제안은 24시간 후 자동 만료(보관 자산 반환)</p>
  </div>
  <footer><a href="{{ map_path }}">🗺️ 천하 영지 지도 열기</a></footer>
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
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; padding:12px 12px 44px; background:radial-gradient(120% 55% at 50% 0%, #14203c 0%, #0b1020 55%, #070b16 100%); color:#e2e8f0;
         font-family:"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif; min-height:100vh; }
  .wrap { max-width: 880px; margin: 0 auto; }
  .hero { position:relative; border-radius:18px; overflow:hidden; border:1px solid #2a3554; margin-bottom:12px;
          box-shadow:0 14px 34px rgba(0,0,0,.45); }
  .hero-img { display:block; width:100%; aspect-ratio:2/1; max-height:260px; object-fit:cover; }
  .hero-scrim { position:absolute; inset:0; background:linear-gradient(180deg, rgba(7,11,22,.35) 0%, rgba(7,11,22,.1) 35%, rgba(7,11,22,.78) 76%, #0b1020 100%); }
  .hero-top { position:absolute; top:0; left:0; right:0; display:flex; align-items:center; justify-content:space-between;
              gap:8px; padding:10px 12px; }
  .who { font-size:14px; color:#f8fafc; font-weight:800; padding:6px 11px; border-radius:99px;
         background:rgba(7,11,22,.62); border:1px solid rgba(51,65,85,.9); }
  .who small { color:#fcd34d; font-weight:600; margin-left:5px; }
  .logout-form { margin:0; }
  button.small { margin:0; padding:7px 13px; font-size:13px; font-weight:700; border-radius:99px;
                 border:1px solid #334155; background:rgba(17,26,51,.82); color:#cbd5e1; cursor:pointer; }
  .hero-text { position:absolute; left:0; right:0; bottom:0; padding:12px 16px 11px; }
  .hero-kicker { font-size:11px; letter-spacing:.14em; color:#fcd34d; opacity:.92; margin-bottom:3px; }
  .hero-text h1 { font-size:23px; line-height:1.2; margin:0; color:#fbbf24; text-shadow:0 2px 14px rgba(0,0,0,.75); }
  .flash { padding:11px 13px; border-radius:11px; margin-bottom:12px; font-size:14px; line-height:1.5; }
  .flash.err { background:#3b1219; border:1px solid #7f1d1d; color:#fecaca; }
  .flash.ok { background:#10281c; border:1px solid #166534; color:#bbf7d0; }
  .balances { display:grid; grid-template-columns: repeat(2, 1fr); gap:8px; margin-bottom:14px; }
  @media (min-width: 700px) { .balances { grid-template-columns: repeat(5, 1fr); } }
  .bal { display:flex; align-items:center; gap:9px; background:rgba(17,26,51,.92); border:1px solid #26304d; border-radius:14px; padding:9px 10px; min-width:0; }
  .bal-ico { width:40px; height:40px; border-radius:10px; object-fit:cover; border:1px solid #334155; flex:0 0 auto; }
  .bal-body { min-width:0; }
  .bal .bl { font-size:11.5px; color:#94a3b8; line-height:1.2; }
  .bal .bv { font-size:14px; font-weight:800; color:#f8fafc; margin-top:2px; word-break:keep-all; line-height:1.25; }
  .panel { background:rgba(17,26,51,.92); border:1px solid #26304d; border-radius:16px; padding:15px; margin-bottom:12px; box-shadow:0 8px 22px rgba(0,0,0,.28); }
  .panel h2 { font-size:16px; margin:0 0 6px; color:#fbbf24; }
  h2.sec { font-size:16px; margin:20px 2px 9px; color:#fde68a; display:flex; align-items:baseline; gap:6px; }
  h2.sec small { font-size:12px; color:#94a3b8; font-weight:500; }
  label { display:block; font-size:13px; color:#cbd5e1; margin:12px 0 6px; font-weight:600; }
  .lab-note { font-size:11px; color:#64748b; font-weight:500; margin-left:5px; }
  select, input[type=text], input[type=password] { width:100%; padding:11px 12px; font-size:16px; border-radius:11px;
         background:#0b1020; color:#f8fafc; border:1px solid #334155; outline:none; }
  select:focus, input:focus { border-color:#fbbf24; box-shadow:0 0 0 3px rgba(251,191,36,.16); }
  .cond-native { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); border:0; }
  .cond-grid { display:grid; grid-template-columns: repeat(2, 1fr); gap:7px; margin-top:2px; }
  @media (min-width: 560px) { .cond-grid { grid-template-columns: repeat(5, 1fr); } }
  .cond-card { position:relative; display:flex; flex-direction:column; align-items:center; gap:5px; padding:12px 5px 8px;
               border-radius:12px; border:1px solid #2b3757; background:#0b1020; color:#cbd5e1; cursor:pointer;
               font-family:inherit; text-align:center; transition:border-color .15s, background .15s, box-shadow .15s; }
  .cond-card.active { border-color:#fbbf24; background:linear-gradient(180deg, rgba(251,191,36,.16), rgba(11,16,32,.9));
                      box-shadow:0 0 0 2px rgba(251,191,36,.22), 0 6px 16px rgba(0,0,0,.3); }
  .cond-icons { display:flex; align-items:center; gap:4px; }
  .cond-icons img { width:32px; height:32px; border-radius:8px; border:1px solid #334155; object-fit:cover; display:block; }
  .cond-arrow { font-size:14px; color:#fbbf24; font-weight:800; }
  .cond-id { position:absolute; top:5px; left:6px; font-size:10px; font-weight:800; color:#fbbf24; opacity:.9; }
  .cond-label { font-size:11px; line-height:1.35; color:#e2e8f0; word-break:keep-all; }
  .dirs { display:grid; grid-template-columns: 1fr; gap:6px; }
  @media (min-width: 560px) { .dirs { grid-template-columns: 1fr 1fr; } }
  .radio { display:flex; align-items:center; gap:7px; margin:0; padding:10px 11px; border:1px solid #334155;
           border-radius:11px; background:#0b1020; font-size:12.5px; color:#e2e8f0; cursor:pointer; font-weight:500; }
  .radio input { width:auto; accent-color:#fbbf24; }
  .preview { margin-top:10px; padding:10px 12px; border-radius:11px; background:#0b1020; border:1px dashed #334155;
             font-size:13px; line-height:1.6; color:#cbd5e1; }
  .preview b { color:#fde68a; }
  .pv-icons { display:inline-flex; align-items:center; gap:4px; vertical-align:middle; margin-right:3px; }
  .pv-icons img { width:24px; height:24px; border-radius:6px; border:1px solid #334155; vertical-align:middle; }
  button.big { width:100%; margin-top:12px; padding:14px; font-size:16px; font-weight:800; border-radius:12px;
               border:0; background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; cursor:pointer;
               box-shadow:0 6px 18px rgba(245,158,11,.28); }
  button.ok-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:800; border-radius:10px; border:0;
                  background:linear-gradient(180deg,#22c55e,#16a34a); color:#f0fdf4; cursor:pointer; flex:1; }
  button.no-btn { margin:0; padding:11px 16px; font-size:14px; font-weight:800; border-radius:10px; border:1px solid #7f1d1d;
                  background:#2a1216; color:#fecaca; cursor:pointer; }
  button.cancel-btn { margin:0; padding:10px 15px; font-size:13px; font-weight:700; border-radius:10px; border:1px solid #334155;
                      background:#111a33; color:#cbd5e1; cursor:pointer; }
  .offer { background:rgba(17,26,51,.92); border:1px solid #26304d; border-radius:16px; padding:13px 14px; margin-bottom:10px;
           box-shadow:0 6px 18px rgba(0,0,0,.22); }
  .offer .otitle { font-size:14px; font-weight:800; color:#f8fafc; display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
  .offer .otitle .cond { display:inline-block; padding:2px 9px; border-radius:99px; background:#0b1020;
                         border:1px solid #334155; color:#fde68a; font-size:11.5px; font-weight:700; }
  .swap { display:flex; align-items:stretch; gap:7px; margin-top:10px; }
  .swap-side { flex:1; min-width:0; display:flex; align-items:center; gap:8px; padding:9px 10px; border-radius:12px; background:#0b1020; border:1px solid #26304d; }
  .swap-side .ico { width:42px; height:42px; border-radius:10px; border:1px solid #334155; object-fit:cover; flex:0 0 auto; }
  .swap-meta { min-width:0; }
  .swap-meta .k { display:block; font-size:11px; color:#94a3b8; }
  .swap-meta b { display:block; font-size:13.5px; color:#f8fafc; line-height:1.35; word-break:keep-all; }
  .swap-arrow { display:flex; align-items:center; justify-content:center; flex:0 0 auto; width:26px; border-radius:99px;
                background:linear-gradient(180deg,#fcd34d,#f59e0b); color:#0b1020; font-size:15px; font-weight:900;
                box-shadow:0 4px 10px rgba(245,158,11,.3); }
  .pills { display:flex; flex-wrap:wrap; gap:6px; margin-top:9px; }
  .pill { display:inline-flex; align-items:center; gap:4px; padding:3px 9px; border-radius:99px; font-size:11.5px; font-weight:700; }
  .pill.time { background:rgba(11,16,32,.9); border:1px solid #334155; color:#cbd5e1; }
  .pill.disc { background:rgba(251,191,36,.14); border:1px solid rgba(251,191,36,.45); color:#fde68a; }
  .acts { display:flex; gap:8px; align-items:flex-end; margin-top:11px; flex-wrap:wrap; }
  .acts form { margin:0; display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap; width:100%; }
  .accept-form { flex:1; }
  .dl { margin:0; font-size:12px; color:#cbd5e1; display:flex; align-items:center; gap:6px; }
  .dl select { width:auto; padding:8px 10px; font-size:14px; }
  .hist { background:rgba(17,26,51,.92); border:1px solid #26304d; border-radius:13px; padding:10px 12px; margin-bottom:8px; font-size:13px; color:#cbd5e1; }
  .hist .hl { display:flex; justify-content:space-between; gap:8px; font-weight:700; color:#f8fafc; }
  .hist .ht { font-size:12px; color:#94a3b8; font-weight:500; }
  .hist-swap { display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:6px; line-height:1.5; }
  .hist-swap .ico-sm { width:24px; height:24px; border-radius:6px; border:1px solid #334155; object-fit:cover; }
  .hist-swap .hv { color:#e2e8f0; }
  .hist-arrow { color:#fbbf24; font-weight:800; }
  .note { font-size:12px; color:#94a3b8; line-height:1.6; margin-top:8px; }
  footer { margin-top:20px; font-size:12px; color:#64748b; text-align:center; line-height:1.7; }
  a { color:#fbbf24; }
</style>
</head>
<body>
<div class="wrap">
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
      <div class="hero-kicker">달빛 야시장 · 주군간 1:1 거래</div>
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
        {% for c in conditions %}<option value="{{ c.id }}">{{ c.id }}. {{ c.label }}</option>{% endfor %}
      </select>
      <div class="cond-grid" id="cond-grid">
        {% for c in conditions %}
        <button type="button" class="cond-card{% if loop.first %} active{% endif %}" data-cond="{{ c.id }}">
          <span class="cond-id">{{ c.id }}</span>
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
        <label for="discount-select">판매자 할인 (골드 거래 ①~④ · 0~10%)</label>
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
    <a href="{{ map_path }}">🗺️ 천하 영지 지도</a>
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
            {"key": "iron", "label": "현철", "value": f"{_asset_balance(player, 'iron'):,}개", "icon": _trade_icon_url("iron")},
            {"key": "dragon_stone", "label": "용린석", "value": f"{_asset_balance(player, 'dragon_stone'):,}개", "icon": _trade_icon_url("dragon_stone")},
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
        f"• 보유 장군 소환권: {tickets}장 (2티어 +20강 달성 시 +{TIER2_ASCEND_TICKET}장 자동 획득)",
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
                "2티어 신병기를 +20강까지 달성하면 장군 소환권 1장을 자동으로 받고 1티어 +0강으로 환생합니다. "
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
        return kakao_card(
            title=title,
            description=desc[:230],
            image_url=scene_image_url("general_summon"),
            intro_text=intro,
            buttons=[btn("장군", "장군"), btn("내정보", "내정보")],
            quick_replies=[qr("장군 소환"), qr("장군 훈련"), qr("장군"), qr("내정보")],
        )
    gens[gname] = {"stars": 0, "level": 1, "xp": 0}
    if not active_general_name(player):
        player["active_general"] = gname
    is_active = player.get("active_general") == gname
    res = weapon_resonates(player, gname)
    bonus = general_power_bonus(player) if is_active else 0
    equiv = general_troop_equiv(player) if is_active else 0
    title = f"👑 [{g['grade']}] {gname} 소환!"
    desc = (
        f"{g['title']} {gname}이(가) 주군의 부름에 응답했습니다! "
        f"전용 스킬 「{g['skill']}」 — {g['skill_desc']}"
        + (f" · {gname}을(를) 자동 장착했습니다." if is_active else "")
        + (f" · 전속 병기 공명 ⭐!" if res else "")
    )
    intro = (
        f"👑 장군 소환 성공 — [{g['grade']}] {gname} ({g['faction']} · {g['title']})\n"
        f"· 전용 스킬: {g['skill']} — {g['skill_desc']}\n"
        f"· 전속 병기: {g['favored']} ({'공명 ⭐' if res else '장착 시 공명'})\n"
        + (f"· 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!)\n" if is_active else f"· '장군 장착 {gname}'으로 대표 장군으로 세우십시오.\n")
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
        f"• 체감 효과: 전투력 +{bonus:,} (병력 +{equiv}명 체감!) — 전쟁·영지쟁탈·천하비무에 반영",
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
                [qr("보급"), qr("장군 훈련"), qr("장군"), qr("내정보")], scene="general_summon",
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
    """[v1.8.0] 2티어 +20강 달성 보상 — 장군 소환권 +1장 지급 + 1티어 +0강(새 일품검) 초기화. 반환: 새 검 이름."""
    player["general_tickets"] = max(0, _safe_int(player.get("general_tickets", 0), 0)) + TIER2_ASCEND_TICKET
    player["tier2_ascensions"] = max(0, _safe_int(player.get("tier2_ascensions", 0), 0)) + 1
    new_weapon = random.choice(WEAPONS_T1)
    player["tier"] = 1
    player["enhance_level"] = 0
    player["weapon"] = new_weapon
    return new_weapon


def _cmd_rebirth(db, player, now):
    """'환생' / '각성' / '소환권 교환' — 2티어 +20강이면 소환권 +1장 지급 후 1티어 +0강 환생 (기존 플레이어 안전망)."""
    tier = int(player.get("tier", 1) or 1)
    lv = int(player.get("enhance_level", 0) or 0)
    if tier < 2:
        return kakao_text(
            "👑 환생은 2티어 신병기 +20강에 이르러야 가능합니다.\n"
            f"• 현재: {_weapon_name(player)} +{lv}강 ({tier}티어)\n"
            f"• 2티어 +20강을 달성하면 장군 소환권 +{TIER2_ASCEND_TICKET}장을 얻고 1티어 +0강으로 환생합니다.",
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


# ── 🔥 적벽 화계 — 2턴 삼국지 전술 (결정론적 진리표) ──────────────────────────
def _fire_ensure_day(player: dict, now: int) -> None:
    today = kst_date_str(now)
    if player.get("fire_date") != today:
        player["fire_date"] = today
        player["fire_count"] = 0
        player["fire_extra_used"] = 0
        player["fire_session"] = None


def fire_remaining_free(player: dict, now: int) -> int:
    today = kst_date_str(now)
    used = _safe_int(player.get("fire_count", 0), 0) if player.get("fire_date") == today else 0
    return max(0, FIRE_FREE_DAILY_LIMIT - used)


def fire_remaining_extra(player: dict, now: int) -> int:
    today = kst_date_str(now)
    used = _safe_int(player.get("fire_extra_used", 0), 0) if player.get("fire_date") == today else 0
    return max(0, FIRE_EXTRA_DAILY_LIMIT - used)


def fire_remaining_total(player: dict, now: int) -> int:
    today = kst_date_str(now)
    used = _safe_int(player.get("fire_count", 0), 0) if player.get("fire_date") == today else 0
    extra = _safe_int(player.get("fire_extra_used", 0), 0) if player.get("fire_date") == today else 0
    return max(0, FIRE_FREE_DAILY_LIMIT + min(FIRE_EXTRA_DAILY_LIMIT, extra) - used)


def resolve_fire_turn1(wind: str, terrain: str, formation: str, move: str) -> dict:
    """1턴 포석 — 연환계 / 위장퇴각 / 기우제. 반환: 1턴 후 상태 + 서술."""
    state = {"wind": wind, "terrain": terrain, "formation": formation, "lured": False, "prep": move}
    if move == "기우제":
        state["wind"] = "동남풍"
        if wind == "동남풍":
            note = "제단에 분향하고 기우제를 올리니 동남풍이 더욱 거세게 불어옵니다 — 바람은 이미 아군의 편!"
        else:
            note = f"{wind}이던 바람이 제단의 향연과 함께 동남풍으로 돌변합니다! 강가의 깃발이 일제히 적진 쪽으로 휘날립니다."
        state["note"] = note
        return state
    if move == "연환계":
        if terrain == "장강 수상":
            state["formation"] = "연환선"
            note = "간첩이 밤을 틈타 적 함선을 쇠사슬로 묶었습니다 — 적 수군이 연환선이 되어 꼼짝도 못 합니다!"
        else:
            state["formation"] = "밀집진"
            note = "적 진영을 속여 한곳에 밀집시켰습니다 — 적병이 밀집진으로 옹기종기 뭉쳤습니다!"
        state["note"] = note
        return state
    if move == "위장퇴각":
        if formation == "연환선":
            state["note"] = "쇠사슬로 묶인 적 함선은 퇴각하는 척해도 꼼짝도 하지 않습니다 — 유인이 통하지 않았습니다!"
        else:
            state["lured"] = True
            state["terrain"] = "협곡"
            state["formation"] = "밀집진"
            state["note"] = "아군이 병기를 버리고 달아나는 척하자, 적이 협곡으로 마구 몰려들어 밀집진이 되었습니다!"
        return state
    # 알 수 없는 포석
    state["note"] = "포석이 흐트러졌습니다."
    return state


def resolve_fire_turn2(state: dict, move: str) -> dict:
    """2턴 결행 — 화공 / 수공 / 매복. 결정론적 승패 판정 + 전장 서술."""
    wind = state.get("wind", "")
    terrain = state.get("terrain", "")
    formation = state.get("formation", "")
    lured = bool(state.get("lured"))
    bunched = formation in ("연환선", "밀집진")
    if move == "화공":
        if wind == "동남풍" and bunched:
            return {"win": True, "effect": "fire",
                    "narrative": "동남풍을 타고 불화살이 쏟아지니 연달아 붙은 적 함선과 진영이 순식간에 불바다가 됩니다! 적벽의 화공 대성공!"}
        if wind == "서북풍":
            return {"win": False, "effect": "fire_back",
                    "narrative": "불화살이 서북풍에 밀려 아군 함선으로 되돌아옵니다… 역풍에 화염이 꺾이고 말았습니다."}
        if wind == "무풍":
            return {"win": False, "effect": "fire_smoke",
                    "narrative": "바람이 멎어 불길이 퍼지지 못하고 연기만 자욱합니다… 바람을 일으킬 포석이 필요했습니다."}
        return {"win": False, "effect": "fire_fail",
                "narrative": "적이 흩어져 있어 불길이 번지지 못하고 허공만 태웁니다… 적을 뭉치게 할 포석이 필요했습니다."}
    if move == "수공":
        if terrain in ("장강 수상", "협곡") and bunched and wind != "서북풍":
            return {"win": True, "effect": "water",
                    "narrative": "둑을 터뜨리니 기세등등한 물줄기가 뭉친 적진을 덮칩니다! 적 수군이 허둥지둥 물에 잠깁니다 — 수공 대성공!"}
        if terrain == "갈대 평야":
            return {"win": False, "effect": "water_fail",
                    "narrative": "물길이라곤 없는 갈대 평야 — 수공은 흙먼지만 일으키고 말았습니다."}
        if wind == "서북풍":
            return {"win": False, "effect": "water_back",
                    "narrative": "역풍이 물줄기를 꺾어 아군 진영까지 밀려옵니다… 서북풍을 잠재울 포석이 필요했습니다."}
        return {"win": False, "effect": "water_fail",
                "narrative": "적이 흩어져 있어 물길을 피합니다… 적을 뭉치게 할 포석이 필요했습니다."}
    if move == "매복":
        if lured:
            return {"win": True, "effect": "ambush",
                    "narrative": "협곡 양쪽 절벽에서 복병이 일제히 쏟아집니다! 좁은 길에 몰린 적이 순식간에 궤멸합니다 — 매복 대성공!"}
        return {"win": False, "effect": "ambush_fail",
                "narrative": "복병이 매복할 좁은 길목을 만들지 못했습니다 — 적이 그대로 늠름히 진을 지킵니다."}
    return {"win": False, "effect": "none", "narrative": "어떤 계책도 펼치지 못했습니다."}


def resolve_fire_tactic(wind: str, terrain: str, formation: str, t1: str, t2: str) -> bool:
    """(풍향, 지형, 적 진형, 1턴 포석, 2턴 결행) → 승리 여부. 모든 27조합에 승리 경로가 있음을 테스트로 검증."""
    st = resolve_fire_turn1(wind, terrain, formation, t1)
    return bool(resolve_fire_turn2(st, t2)["win"])


def _fire_scenario_pick() -> dict:
    wind = FIRE_WINDS[int(_rng() * len(FIRE_WINDS)) % len(FIRE_WINDS)]
    terrain = FIRE_TERRAINS[int(_rng() * len(FIRE_TERRAINS)) % len(FIRE_TERRAINS)]
    formation = FIRE_FORMATIONS[int(_rng() * len(FIRE_FORMATIONS)) % len(FIRE_FORMATIONS)]
    return {"wind": wind, "terrain": terrain, "formation": formation}


def _fire_scenario_text(sc: dict) -> str:
    wind, terrain, formation = sc["wind"], sc["terrain"], sc["formation"]
    lines = [
        "🔥 [적벽 화계 — 2턴 전술]",
        f"• 풍향: {wind} · 지형: {terrain} · 적 진형: {formation}",
        "",
        "── 전장의 징조 ──",
    ]
    if wind == "동남풍":
        lines.append("• 동남풍이 불어옵니다 — 화공이 적진을 그대로 덮을 수 있는 바람입니다.")
    elif wind == "서북풍":
        lines.append("• 서북풍이 거세게 붑니다 — 이대로 불을 지르면 화염이 아군 쪽으로 되돌아옵니다. '기우제'로 바람을 돌려야 합니다.")
    else:
        lines.append("• 바람이 멎은 무풍 — 불길이 퍼지지 않습니다. '기우제'로 동남풍을 불러올 수 있습니다.")
    if terrain == "장강 수상":
        lines.append("• 장강 수상 — 적 수군이 배 위에 있습니다. '연환계'로 쇠사슬을 묶으면 불도 물도 통합니다.")
    elif terrain == "협곡":
        lines.append("• 협곡 — 길이 좁아 적을 몰아넣으면 물과 복병 모두 위력적입니다.")
    else:
        lines.append("• 갈대 평야 — 물길이 없어 수공은 통하지 않습니다. 갈대는 불을 잘 먹습니다.")
    if formation == "연환선":
        lines.append("• 적 진형: 연환선 — 배가 쇠사슬로 묶여 있어 '화공'에 극도로 취약합니다. 묶인 배는 퇴각 유인에 속지 않습니다.")
    elif formation == "밀집진":
        lines.append("• 적 진형: 밀집진 — 한곳에 뭉쳐 있어 '화공'과 '수공' 모두 통합니다.")
    else:
        lines.append("• 적 진형: 산개진 — 적이 흩어져 있어 화공·수공이 잘 통하지 않습니다. '위장퇴각'으로 유인해야 합니다.")
    lines.append("")
    lines.append("── 1턴 포석 (하나 선택) ──")
    lines.append("• 연환계 — 적을 쇠사슬로 묶어 연환선(수상)/밀집진으로 뭉치게 합니다")
    lines.append("• 위장퇴각 — 달아나는 척해 적을 협곡으로 유인합니다 (연환선에는 통하지 않음)")
    lines.append("• 기우제 — 바람을 동남풍으로 돌립니다")
    return "\n".join(lines)


def _fire_public_state(player: dict, now: int) -> dict:
    _fire_ensure_day(player, now)
    fs = player.get("fire_session") if isinstance(player.get("fire_session"), dict) else None
    sc = None
    if fs and fs.get("turn"):
        sc = {
            "turn": int(fs.get("turn", 1)),
            "wind": fs.get("wind", ""),
            "terrain": fs.get("terrain", ""),
            "formation": fs.get("formation", ""),
            "lured": bool(fs.get("lured")),
            "prep": fs.get("prep", ""),
            "prep_note": fs.get("prep_note", ""),
            "effect": fs.get("effect", ""),
            "narrative": fs.get("narrative", ""),
            "t1_hint": fs.get("t1_hint", ""),
        }
    last_result = None
    if fs and not fs.get("turn") and fs.get("my_move"):
        last_result = {
            "my_move": fs.get("my_move", ""),
            "win": bool(fs.get("win")),
            "effect": fs.get("effect", ""),
            "narrative": fs.get("narrative", ""),
            "win_gold": FIRE_WIN_GOLD,
            "consolation_gold": FIRE_CONSOLATION_GOLD,
            "win_tickets": FIRE_WIN_TICKETS,
        }
    return {
        "active": bool(sc),
        "scenario": sc,
        "last_result": last_result,
        "free_left": fire_remaining_free(player, now),
        "extra_left": fire_remaining_extra(player, now),
        "total_left": fire_remaining_total(player, now),
        "solved": _safe_int(player.get("fire_solved", 0), 0),
        "food": _safe_int(player.get("food", 0), 0),
        "extra_food_cost": FIRE_EXTRA_FOOD_COST,
        "win_gold": FIRE_WIN_GOLD,
        "consolation_gold": FIRE_CONSOLATION_GOLD,
        "win_tickets": FIRE_WIN_TICKETS,
    }


def fire_start(player: dict, now: int) -> tuple:
    """화계 시작 — 남은 횟수(무료 3 + 추가 2) 1회 차감하고 새 전장을 연다. 반환: (ok, error_msg|view)."""
    _fire_ensure_day(player, now)
    cur = player.get("fire_session")
    if isinstance(cur, dict) and cur.get("turn") == 2:
        return False, "이미 포석을 세운 전장이 있습니다 — 이제 2턴 결행(화공 · 수공 · 매복)을 명하십시오."
    used = _safe_int(player.get("fire_count", 0), 0)
    extra = min(FIRE_EXTRA_DAILY_LIMIT, _safe_int(player.get("fire_extra_used", 0), 0))
    if used >= FIRE_FREE_DAILY_LIMIT + extra:
        return False, (
            f"⏳ 오늘의 적벽 화계를 모두 마치셨습니다 ({FIRE_FREE_DAILY_LIMIT}회 무료 + 추가 {extra}회).\n"
            f"• '화계 추가' — 군량 {FIRE_EXTRA_FOOD_COST}석으로 오늘 {FIRE_EXTRA_DAILY_LIMIT}회까지 더 열 수 있습니다 (보유 군량 {_safe_int(player.get('food', 0), 0)}석)."
        )
    player["fire_count"] = used + 1
    sc = _fire_scenario_pick()
    player["fire_session"] = {
        "turn": 1,
        "wind": sc["wind"],
        "terrain": sc["terrain"],
        "formation": sc["formation"],
        "lured": False,
        "prep": "",
        "prep_note": "",
        "effect": "",
        "narrative": "",
        "started_at": int(now),
    }
    return True, _fire_public_state(player, now)


def fire_buy_extra(player: dict, now: int) -> tuple:
    """'화계 추가' — 군량 40석으로 오늘 추가 시도 +1 (하루 최대 2회)."""
    _fire_ensure_day(player, now)
    extra = min(FIRE_EXTRA_DAILY_LIMIT, _safe_int(player.get("fire_extra_used", 0), 0))
    if extra >= FIRE_EXTRA_DAILY_LIMIT:
        return False, f"오늘의 화계 추가({FIRE_EXTRA_DAILY_LIMIT}회)를 모두 쓰셨습니다. 내일 자정(KST)에 다시 열립니다."
    food = _safe_int(player.get("food", 0), 0)
    if food < FIRE_EXTRA_FOOD_COST:
        return False, f"🌾 군량이 부족합니다 — 화계 추가에는 군량 {FIRE_EXTRA_FOOD_COST}석이 필요합니다. (보유 {food}석)"
    player["food"] = food - FIRE_EXTRA_FOOD_COST
    player["fire_extra_used"] = extra + 1
    left = fire_remaining_total(player, now)
    return True, (
        f"🔥 화계 추가 완료! 군량 {FIRE_EXTRA_FOOD_COST}석을 써서 오늘의 화계를 1회 더 열었습니다.\n"
        f"• 남은 화계 도전: {left}회 (오늘 추가 {extra + 1}/{FIRE_EXTRA_DAILY_LIMIT}) · 보유 군량 {player['food']}석\n"
        f"• '화계'로 새 전장을 여십시오."
    )


def fire_move(player: dict, move: str, now: int) -> tuple:
    """화계 1턴(연환계·위장퇴각·기우제) 또는 2턴(화공·수공·매복) 진행. 반환: (ok, error|event)."""
    _fire_ensure_day(player, now)
    fs = player.get("fire_session")
    if not isinstance(fs, dict) or not fs.get("turn"):
        return False, "먼저 '화계'로 전장을 여십시오."
    turn = int(fs.get("turn", 1))
    if turn == 1:
        if move not in FIRE_T1_MOVES:
            return False, "1턴 포석은 '연환계' · '위장퇴각' · '기우제' 중 하나입니다."
        st = resolve_fire_turn1(fs.get("wind", ""), fs.get("terrain", ""), fs.get("formation", ""), move)
        fs.update({
            "turn": 2,
            "wind": st["wind"], "terrain": st["terrain"], "formation": st["formation"],
            "lured": bool(st["lured"]), "prep": move, "prep_note": st["note"],
        })
        hint_lines = [
            f"🔥 적벽 화계 — 1턴 포석: {move}",
            f"· {st['note']}",
            f"· 현재 전장: 풍향 {st['wind']} · 지형 {st['terrain']} · 적 진형 {st['formation']}",
            "",
            "── 2턴 결행 (하나 선택) ──",
        ]
        if st["wind"] == "동남풍" and st["formation"] in ("연환선", "밀집진"):
            hint_lines.append("• 지금이 기회입니다 — 바람은 동남풍, 적은 뭉쳐 있습니다. '화공'이 천지를 덮을 듯합니다!")
        elif st["formation"] == "산개진":
            hint_lines.append("• 적이 아직 흩어져 있습니다. '수공'·'화공'이 통하지 않을 수 있습니다.")
        if st["lured"]:
            hint_lines.append("• 적이 협곡으로 유인되었습니다 — '매복'으로 일거에 궤멸시킬 수 있습니다!")
        if st["terrain"] in ("장강 수상", "협곡") and st["formation"] in ("연환선", "밀집진") and st["wind"] != "서북풍":
            hint_lines.append("• 물길과 지형이 갖춰졌습니다 — '수공'도 통합니다.")
        hint_lines.append("명령: '화공' · '수공' · '매복'")
        fs["t1_hint"] = "\n".join(hint_lines)
        return True, {
            "turn": 1, "my_move": move, "done": False, "effect": "",
            "log_lines": hint_lines,
            "state": _fire_public_state(player, now),
        }
    if turn == 2:
        if move not in FIRE_T2_MOVES:
            return False, "2턴 결행은 '화공' · '수공' · '매복' 중 하나입니다."
        res = resolve_fire_turn2(fs, move)
        win = bool(res["win"])
        reward = {}
        if win:
            player["protect_tickets"] = max(0, _safe_int(player.get("protect_tickets", 0), 0)) + FIRE_WIN_TICKETS
            player["gold"] = _safe_int(player.get("gold", 0), 0) + FIRE_WIN_GOLD
            player["fire_solved"] = max(0, _safe_int(player.get("fire_solved", 0), 0)) + 1
            reward = {"win": True, "gold": FIRE_WIN_GOLD, "tickets": FIRE_WIN_TICKETS}
            log_lines = [
                f"🔥 적벽 화계 — 2턴 결행: {move}",
                f"· {res['narrative']}",
                f"· 🎉 대성공! 보상: 파괴방지권 +{FIRE_WIN_TICKETS}장 + {fmt_gold_full(FIRE_WIN_GOLD)}",
                f"· 보유 파괴방지권: {player['protect_tickets']}장 · 보유 자금: {fmt_gold(player['gold'])}",
            ]
        else:
            player["gold"] = _safe_int(player.get("gold", 0), 0) + FIRE_CONSOLATION_GOLD
            reward = {"win": False, "gold": FIRE_CONSOLATION_GOLD, "tickets": 0}
            log_lines = [
                f"🔥 적벽 화계 — 2턴 결행: {move}",
                f"· {res['narrative']}",
                f"· 아쉽습니다… 위로금 {fmt_gold_full(FIRE_CONSOLATION_GOLD)}을 드렸습니다. (파괴방지권은 획득하지 못했습니다)",
                f"· 보유 자금: {fmt_gold(player['gold'])}",
            ]
        player["fire_session"] = {
            "turn": 0, "wind": fs.get("wind", ""), "terrain": fs.get("terrain", ""), "formation": fs.get("formation", ""),
            "prep": fs.get("prep", ""), "prep_note": fs.get("prep_note", ""),
            "my_move": move, "win": win, "effect": res["effect"], "narrative": res["narrative"],
            "finished_at": int(now),
        }
        return True, {
            "turn": 2, "my_move": move, "done": True, "win": win, "effect": res["effect"],
            "narrative": res["narrative"], "reward": reward, "log_lines": log_lines,
            "state": _fire_public_state(player, now),
        }
    return False, "'화계'로 새 전장을 여십시오."


def _cmd_fire(db, player, now, action: str = ""):
    """'화계' · '적벽' · '화공' · '연환계' · '위장퇴각' · '기우제' · '수공' · '매복' · '화계 추가'."""
    _fire_ensure_day(player, now)
    action = (action or "").strip()
    if action == "추가":
        ok, msg = fire_buy_extra(player, now)
        return kakao_text(msg, [qr("화계"), qr("둔전"), qr("내정보")], scene="fire_attack")
    fs = player.get("fire_session") if isinstance(player.get("fire_session"), dict) else None
    if action in FIRE_T1_MOVES:
        ok, res = fire_move(player, action, now)
        if not ok:
            return kakao_text(res, [qr("화계"), qr("내정보")], scene="fire_attack")
        return kakao_text(res["log_lines"], [qr("화공"), qr("수공"), qr("매복"), qr("내정보")], scene="fire_attack")
    if action in ("수공", "매복") or (action == "화공" and fs and fs.get("turn") == 2):
        ok, res = fire_move(player, action, now)
        if not ok:
            return kakao_text(res, [qr("화계"), qr("내정보")], scene="fire_attack")
        return _fire_result_reply(player, res)
    # 화계 · 적벽 · 화공(세션 없음/1턴) → 허브 또는 새 전장 시작
    if fs and fs.get("turn") == 2:
        return kakao_text(fs.get("t1_hint") or _fire_scenario_text(fs), [qr("화공"), qr("수공"), qr("매복"), qr("내정보")], scene="fire_attack")
    if fs and fs.get("turn") == 1:
        return kakao_text(_fire_scenario_text(fs), [qr("연환계"), qr("위장퇴각"), qr("기우제"), qr("내정보")], scene="fire_attack")
    ok, res = fire_start(player, now)
    if not ok:
        qrs = [qr("화계 추가"), qr("둔전"), qr("내정보")]
        if fs and fs.get("turn") == 0:
            # 직전 결과 표시 뒤 안내
            return kakao_text(
                f"{res}\n\n── 직전 화계 결과: {fs.get('my_move','')} — {'대성공!' if fs.get('win') else '실패…'}\n· {fs.get('narrative','')}",
                qrs, scene="fire_attack",
            )
        return kakao_text(res, qrs, scene="fire_attack")
    sc = res["scenario"]
    text = _fire_scenario_text(sc)
    text += (
        f"\n\n• 오늘 남은 화계: {res['total_left']}회 (무료 {res['free_left']}/{FIRE_FREE_DAILY_LIMIT} · 추가 {res['extra_left']}/{FIRE_EXTRA_DAILY_LIMIT})\n"
        f"• 승리: 파괴방지권 +{FIRE_WIN_TICKETS}장 + {fmt_gold(FIRE_WIN_GOLD)} · 패배 위로금 {fmt_gold(FIRE_CONSOLATION_GOLD)}\n"
        f"• 웹 전장 /전장 에서도 같은 판을 이어서 두실 수 있습니다."
    )
    return kakao_text(text, [qr("연환계"), qr("위장퇴각"), qr("기우제"), qr("내정보"), qr("/전장")], scene="fire_attack")


def _fire_result_reply(player, res: dict):
    lines = res["log_lines"]
    if res.get("win"):
        text = "\n".join(lines)
        return kakao_card(
            title=f"🔥 적벽 화계 대성공! 파괴방지권 +{FIRE_WIN_TICKETS}장",
            description=(res["narrative"] + f" · {fmt_gold(FIRE_WIN_GOLD)} + 파괴방지권 {FIRE_WIN_TICKETS}장 획득!")[:230],
            image_url=scene_image_url("fire_attack"),
            intro_text=text[:1000],
            buttons=[btn("화계", "화계"), btn("내정보", "내정보")],
            quick_replies=[qr("화계"), qr("화계 추가"), qr("천하비무"), qr("내정보")],
        )
    return kakao_text(lines, [qr("화계"), qr("화계 추가"), qr("둔전"), qr("내정보")], scene="fire_attack")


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
    today = kst_date_str(now)
    if player.get("duel_date") != today:
        player["duel_date"] = today
        player["duel_count"] = 0


def duel_remaining(player: dict, now: int) -> int:
    today = kst_date_str(now)
    used = _safe_int(player.get("duel_count", 0), 0) if player.get("duel_date") == today else 0
    return max(0, DAILY_DUEL_LIMIT - used)


def _duel_season_reset_check(player: dict, now: int) -> None:
    cur = kst_duel_season_info(now)[0]
    if player.get("duel_season_key") != cur:
        player["duel_season_key"] = cur
        player["duel_season_score"] = 0
        player["duel_season_plays"] = 0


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
    """플레이어의 천하비무 전투 능력치 — 검 강화(+티어)×무기 스킬 + 대표 장군(등급·레벨·돌파·공명·전용 스킬)."""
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
        hp = int(round(info["hp"] * mult)) + sword["hp"]
        atk = info["atk"] * mult + sword["atk"]
        df = info["def"] * mult + sword["def"]
        if fx.get("def_pct"):
            df *= 1.0 + float(fx["def_pct"]) / 100.0
        if fx.get("atk_pct"):
            atk *= 1.0 + float(fx["atk_pct"]) / 100.0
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
        resonance=bool(s.get("my_resonance")),
    )
    en_rig = _arena_fighter_rig(
        s.get("enemy_faction", ""), s.get("enemy_general", ""), en_st.get("grade", ""),
        s.get("enemy_weapon", ""), en_st.get("tier", 1), s.get("enemy_enhance", 0),
        name=s.get("opp_name", ""), label=s.get("enemy_label", ""),
        level=en_st.get("level", 0), stars=en_st.get("stars", 0),
        resonance=bool(en_st.get("resonance")),
    )
    if not s.get("finished"):
        en_rig["cue_kind"] = s.get("enemy_intent", "") or ""
        my_rig["cue_kind"] = "필살기" if int(s.get("my_qi", 0)) >= DUEL_QI_MAX else ""
    out["fighters"] = {"left": my_rig, "right": en_rig}
    return out


def start_duel(db: dict, player: dict, uid: str, now: int, tier_key: str = "", opp_name: str = "") -> tuple:
    """천하비무 시작. tier_key ∈ 초급/중급/상급/여포(보스) 또는 opp_name(유저 이름). 반환: (ok, error|session_view)."""
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    if duel_remaining(player, now) <= 0:
        return False, f"⏳ 오늘의 천하비무 {DAILY_DUEL_LIMIT}회를 모두 마치셨습니다. 자정(KST)에 다시 검을 들 수 있습니다."
    my = duel_player_stats(player)
    mode = "ai"
    enemy = None
    enemy_faction = ""
    if opp_name:
        found = find_player_by_name(db, opp_name, exclude_uid=uid)
        if found is None:
            return False, f"❌ '{opp_name}'이라는 주군을 찾지 못했습니다. '천하비무'로 상대 목록을 확인하십시오."
        ouid, opp = found
        mode = "pvp"
        enemy = _duel_pvp_stats(opp)
        enemy_faction = str(opp.get("faction", "") or "")
        tier_key = "pvp"
        opp_key = ouid
    else:
        if tier_key not in DUEL_AI_TIERS:
            return False, "도전할 상대를 고르십시오: '천하비무 초급' · '천하비무 중급' · '천하비무 상급' · '천하비무 여포'"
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
    player["duel_count"] = _safe_int(player.get("duel_count", 0), 0) + 1
    player["duel_season_plays"] = _safe_int(player.get("duel_season_plays", 0), 0) + 1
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


def duel_round(player: dict, move: str, now: int) -> tuple:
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
        reward = _duel_finish(player, s, result == "win", now)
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


def _duel_finish(player: dict, s: dict, won: bool, now: int) -> dict:
    """천하비무 정산 — 보상(골드·XP·현철·파괴방지권) + 천하비무 시즌 점수 + 전적. 검·영지·병력 손실 없음."""
    today = kst_date_str(now)
    _duel_season_reset_check(player, now)
    reward = {"win": won, "gold": 0, "xp": 0, "iron": 0, "tickets": 0, "week_score": 0, "season_score": 0, "level_ups": 0, "ticket_note": ""}
    if won:
        player["duel_wins"] = _safe_int(player.get("duel_wins", 0), 0) + 1
    else:
        player["duel_losses"] = _safe_int(player.get("duel_losses", 0), 0) + 1
        player["duel_streak"] = 0
    if s.get("mode") == "pvp":
        if won:
            streak_before = _safe_int(player.get("duel_streak", 0), 0)
            gold = DUEL_PVP_WIN_GOLD
            xp = DUEL_PVP_WIN_XP
            season_pts = DUEL_PVP_WIN_SCORE + min(DUEL_PVP_WIN_STREAK_CAP, DUEL_PVP_WIN_STREAK_BONUS * streak_before)
            player["duel_streak"] = streak_before + 1
            _add_week_points(player, DUEL_PVP_WIN_WEEK_SCORE, now)
            reward["week_score"] = DUEL_PVP_WIN_WEEK_SCORE
        else:
            gold = DUEL_PVP_LOSE_GOLD
            xp = DUEL_PVP_LOSE_XP
            season_pts = DUEL_PVP_LOSE_SCORE
        mode_txt = f"유저 대결 — {s.get('opp_name', '')}"
    else:
        tier_key = s.get("tier_key", "초급")
        cfg = DUEL_AI_TIERS.get(tier_key, DUEL_AI_TIERS["초급"])
        if won:
            gold = cfg["win_gold"]
            xp = cfg["win_xp"]
            season_pts = cfg["win_score"]
            if cfg.get("win_iron"):
                reward["iron"] = int(cfg["win_iron"])
                player["iron"] = _safe_int(player.get("iron", 0), 0) + reward["iron"]
            if tier_key == "여포":
                first_today = player.get("duel_boss_ticket_date") != today
                if first_today:
                    reward["tickets"] = 1
                    player["duel_boss_ticket_date"] = today
                    reward["ticket_note"] = "오늘 첫 여포 격파 보상!"
                elif _rng() * 100.0 < float(cfg.get("boss_ticket_rate", 35.0)):
                    reward["tickets"] = 1
                    reward["ticket_note"] = "35% 확률 추가 획득!"
                if reward["tickets"]:
                    player["protect_tickets"] = max(0, _safe_int(player.get("protect_tickets", 0), 0)) + reward["tickets"]
            player["duel_streak"] = _safe_int(player.get("duel_streak", 0), 0) + 1
        else:
            gold = cfg["lose_gold"]
            xp = cfg["lose_xp"]
            season_pts = cfg["lose_score"]
        mode_txt = f"{tier_key} — {cfg['name']}"
    player["gold"] = _safe_int(player.get("gold", 0), 0) + gold
    _duel_add_season_score(player, season_pts, now)
    gname = active_general_name(player)
    if gname and xp > 0:
        reward["level_ups"] = _general_add_xp(player, gname, xp)
    reward.update({"gold": gold, "xp": xp, "season_score": season_pts, "mode_txt": mode_txt,
                   "general": gname or "무명 도객"})
    return reward


def duel_forfeit(player: dict, now: int) -> tuple:
    """'천하비무 포기' — 깔끔하게 기권 (검·영지·병력 손실 없음 · 시즌 점수 0 · 승리 아님)."""
    s = player.get("duel_session")
    if not _duel_active(s):
        return False, "진행 중인 천하비무가 없습니다."
    s["finished"] = True
    s["result"] = "forfeit"
    player["duel_streak"] = 0
    player["duel_losses"] = _safe_int(player.get("duel_losses", 0), 0) + 1
    event = {
        "round": int(s.get("round", 1)), "my_move": "포기", "enemy_move": "", "clash_type": "포기",
        "dmg_to_enemy": 0, "dmg_to_me": 0, "crit": False, "enemy_crit": False, "dodge": False, "enemy_dodge": False,
        "skill_banner": "", "log_lines": [f"🏳️ 천하비무 포기 — {s.get('opp_name', '적')}에게 검을 거두었습니다. (검·영지·병력 손실 없음 · 시즌 점수 0)"],
        "my_hp": int(s.get("my_hp", 0)), "my_max_hp": int(s.get("my_max_hp", 1)),
        "enemy_hp": int(s.get("enemy_hp", 0)), "enemy_max_hp": int(s.get("enemy_max_hp", 1)),
        "my_qi": int(s.get("my_qi", 0)), "enemy_qi": int(s.get("enemy_qi", 0)),
        "finished": True, "result": "forfeit", "reward": {"win": False, "gold": 0, "xp": 0, "iron": 0, "tickets": 0,
                                                           "week_score": 0, "season_score": 0, "level_ups": 0, "ticket_note": ""},
        "enemy_intent": "", "enemy_cue": "",
    }
    s["last_event"] = event
    s["reward"] = event["reward"]
    token = _store_duel_frame(s, event)
    s["frame_token"] = token
    event["frame_url"] = f"/img/duel/{token}.jpg"
    return True, event


def _duel_hub_text(db: dict, player: dict, uid: str, now: int) -> str:
    _duel_ensure_day(player, now)
    _duel_season_reset_check(player, now)
    left = duel_remaining(player, now)
    gname = active_general_name(player)
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    lines = [
        "⚔️ [천하비무 — 달빛 아래 사선 검무]",
        f"• 오늘 남은 천하비무: {left}/{DAILY_DUEL_LIMIT}회 (KST 자정 초기화)",
        f"• 대표 장군: {_general_label(player, gname)}" + (f" — 전투력 +{general_power_bonus(player):,} (병력 +{general_troop_equiv(player)}명 체감!)" if gname else " — '장군'에서 명장을 세우면 훨씬 강해집니다"),
        f"• 현재 검: {_weapon_name(player)} +{int(player.get('enhance_level', 0))}강 ({int(player.get('tier', 1))}티어)",
        f"• 천하비무 시즌 {season_key} — {start_s} ~ {end_s} (남은 {fmt_duration(remain)}) · 내 점수 {_safe_int(player.get('duel_season_score', 0), 0)}점",
        "",
        "── 수읽기 (상성) ──",
        "• 강격 > 방비(방비 파쇄!) · 방비 > 속격(반격!) · 속격 > 강격(선수 필중!)",
        "• 같은 무공 = 칼날 격돌! (검 강화·장군이 강한 쪽이 밀어냄)",
        "• 강격·방비로 검기 +1 (순욱 +2) → 검기 3이 차면 '필살기'!",
        "• 적의 검 예고를 읽으십시오 — 강격 72%·방비 72%·속격 72%·필살기 경계!",
        "",
        "── 도전 상대 ──",
    ]
    for key in DUEL_AI_ORDER:
        cfg = DUEL_AI_TIERS[key]
        lines.append(
            f"• 천하비무 {key} — {cfg['name']} ({cfg['desc']}) · 승리 {fmt_gold(cfg['win_gold'])} + 장군 XP {cfg['win_xp']}"
            + (f" + 현철 {cfg['win_iron']}개" if cfg.get("win_iron") else "")
            + (" + 파괴방지권 1장(첫 승리)" if cfg.get("win_ticket") else "")
            + f" · 패배 {fmt_gold(cfg['lose_gold'])}"
        )
    others = [p.get("name", "") for ouid, p in player_items(db) if ouid != uid and p.get("name")]
    if others:
        lines.append("")
        lines.append("── 유저 대결 (이름으로 도전) ──")
        lines.append("• " + ", ".join(others[:12]))
        lines.append(f"명령: '천하비무 {others[0]}' — 승리 {fmt_gold(DUEL_PVP_WIN_GOLD)} + 주간 점수 +{DUEL_PVP_WIN_WEEK_SCORE} + 천하비무 점수 +{DUEL_PVP_WIN_SCORE}~")
    lines.append("")
    lines.append("명령: '천하비무 초급/중급/상급/여포' · '천하비무 <이름>' · '천하비무 랭킹' · '천하비무 포기' · 웹 /전장")
    return "\n".join(lines)


def _cmd_duel(db, player, uid, now, arg: str = ""):
    """'천하비무' 명령 라우터 — 허브 · 도전 · 포기 · 랭킹 · 인듀얼 무공은 handle_utterance에서 직접 처리."""
    arg = (arg or "").strip()
    if arg in ("랭킹", "순위", "시즌랭킹", "시즌 랭킹"):
        return _cmd_duel_ranking(db, player, now)
    if arg in ("포기", "항복", "기권"):
        ok, res = duel_forfeit(player, now)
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
            description="달빛 아래 두 장수가 검을 맞부딪칩니다. 강격·방비·속격의 수읽기와 검기 필살기로 승부하십시오! (하루 10회)",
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
    lines = []
    if event and event.get("log_lines"):
        lines.extend(str(x) for x in event["log_lines"])
        lines.append("")
    my_ws = player_weapon_skill(player)
    lines.append(f"⚔️ ROUND {round_no} — {session.get('my_name', '주군')} vs {session.get('opp_name', '적')}")
    lines.append(
        f"· 주군: {session.get('my_label', '무명 도객')} · {session.get('my_weapon', '')} +{int(session.get('my_enhance', 0))}강"
        + (" ⭐공명" if session.get("my_resonance") else "")
        + f" · 무기 스킬 {session.get('my_ws_label', '') or my_ws['skill_name']}"
    )
    lines.append(
        f"· 적장: {session.get('enemy_label', '무명 도객')} · {session.get('enemy_weapon', '')} +{int(session.get('enemy_enhance', 0))}강"
        + (f" · 무기 스킬 {session.get('enemy_ws_label', '')}" if session.get("enemy_ws_label") else "")
    )
    lines.append(f"· 체력: 나 {my_hp:,}/{my_max:,} ({int(my_hp * 100 / my_max)}%) · 적 {en_hp:,}/{en_max:,} ({int(en_hp * 100 / en_max)}%)")
    lines.append(f"· 검기: 나 {_orb(my_qi)} {my_qi}/{DUEL_QI_MAX} · 적 {_orb(en_qi)} {en_qi}/{DUEL_QI_MAX}")
    if finished:
        result = session.get("result")
        reward = session.get("reward") or {}
        if result == "win":
            gain = f"🏆 승리 보상: +{fmt_gold_full(reward.get('gold', 0))}"
            if reward.get("iron"):
                gain += f" · 현철 +{reward['iron']}개"
            if reward.get("tickets"):
                gain += f" · 파괴방지권 +{reward['tickets']}장 ({reward.get('ticket_note', '')})"
            lines.append("")
            lines.append(gain)
            if reward.get("xp"):
                lines.append(
                    f"· 장군 XP +{reward.get('xp')} ({reward.get('general', '대표 장군')}"
                    + (f" · 레벨업 +{reward['level_ups']}" if reward.get("level_ups") else "") + ")"
                )
            if reward.get("week_score"):
                lines.append(f"· 주간 3국 점수 +{reward['week_score']}점")
            lines.append(f"· 천하비무 시즌 점수 +{reward.get('season_score', 0)}점 (현재 {_safe_int(player.get('duel_season_score', 0), 0)}점)")
            lines.append(f"· 오늘 남은 천하비무: {duel_remaining(player, now)}/{DAILY_DUEL_LIMIT}회")
            title = f"🏆 천하비무 승리! {session.get('opp_name', '적')} 격파"
        elif result == "forfeit":
            title = "🏳️ 천하비무 포기"
        else:
            lines.append("")
            lines.append(
                f"💀 패배 위로금: +{fmt_gold_full(reward.get('gold', 0))} · 장군 XP +{reward.get('xp', 0)}"
                f" · 천하비무 시즌 점수 +{reward.get('season_score', 0)}점"
            )
            lines.append("· 검·영지·병력 손실은 없습니다. '천하비무'로 다시 도전하십시오.")
            title = f"💀 천하비무 패배… {session.get('opp_name', '적')}"
        desc = f"나 {my_hp:,}/{my_max:,} · 적 {en_hp:,}/{en_max:,} · 검기 {my_qi}/{DUEL_QI_MAX} · 무기 스킬 {my_ws['skill_name']}"
        return kakao_card(
            title=title,
            description=desc[:230],
            image_url=img,
            intro_text="\n".join(lines)[:1000],
            buttons=[btn("천하비무", "천하비무"), btn("내정보", "내정보")],
            quick_replies=_duel_quick_replies(session, finished=True),
        )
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


def _cmd_duel_ranking(db: dict, player: dict, now: int):
    """'천하비무 랭킹' — 천하비무 3주 시즌 랭킹 (영지·국가 주간 랭킹과 별개)."""
    _duel_season_reset_check(player, now)
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    rows = _duel_ranked_rows(db)
    my_rank = 0
    for i, r in enumerate(rows, 1):
        if r["uid"] == _current_uid["value"] or r["player"] is player:
            my_rank = i
            break
    lines = [
        f"🏆 [천하비무 시즌 {season_key} 랭킹 — 3주 시즌제]",
        f"• 기간: {start_s} ~ {end_s} (남은 시간 {fmt_duration(remain)})",
        f"• 내 순위: {my_rank if my_rank else '-'}위 · 내 점수: {_safe_int(player.get('duel_season_score', 0), 0)}점 · 출전 {_safe_int(player.get('duel_season_plays', 0), 0)}회 · 연승 {_safe_int(player.get('duel_streak', 0), 0)}",
        "",
        "── 현재 순위 (상위 10명) ──",
    ]
    if rows:
        for i, r in enumerate(rows[:10], 1):
            p = r["player"]
            rw = duel_rank_reward(i)
            gen_txt = _general_label(p, active_general_name(p)) if isinstance(p, dict) else "무명 도객"
            lines.append(
                f"{i}. {r['name']}[{r['faction']}] · {gen_txt} — {r['score']}점 · 예상 보상: 파방 {rw['tickets']}장+{fmt_gold(rw['gold'])}+군량 {rw['food']}석"
            )
    else:
        lines.append("아직 이번 시즌에 검을 든 주군이 없습니다 — 첫 승리를 거두면 1위입니다!")
    lines.append("")
    lines.append("── 시즌 보상 (영지·국가 랭킹보다 훨씬 큼!) ──")
    lines.append(f"• 1위 ({DUEL_RANK_REWARD_TABLE[0]['title']}): 파괴방지권 {DUEL_RANK_REWARD_TABLE[0]['tickets']}장 + {fmt_gold(DUEL_RANK_REWARD_TABLE[0]['gold'])} + 군량 {DUEL_RANK_REWARD_TABLE[0]['food']}석")
    lines.append(f"• 2위 ({DUEL_RANK_REWARD_TABLE[1]['title']}): 파괴방지권 {DUEL_RANK_REWARD_TABLE[1]['tickets']}장 + {fmt_gold(DUEL_RANK_REWARD_TABLE[1]['gold'])} + 군량 {DUEL_RANK_REWARD_TABLE[1]['food']}석")
    lines.append(f"• 3위 ({DUEL_RANK_REWARD_TABLE[2]['title']}): 파괴방지권 {DUEL_RANK_REWARD_TABLE[2]['tickets']}장 + {fmt_gold(DUEL_RANK_REWARD_TABLE[2]['gold'])} + 군량 {DUEL_RANK_REWARD_TABLE[2]['food']}석")
    lines.append(f"• 4~5위 ({DUEL_RANK_REWARD_TABLE[3]['title']}): 파괴방지권 {DUEL_RANK_REWARD_TABLE[3]['tickets']}장 + {fmt_gold(DUEL_RANK_REWARD_TABLE[3]['gold'])} + 군량 {DUEL_RANK_REWARD_TABLE[3]['food']}석")
    lines.append(f"• 6위 이하 참가상: 파괴방지권 {DUEL_RANK_REWARD_TABLE[4]['tickets']}장 + {fmt_gold(DUEL_RANK_REWARD_TABLE[4]['gold'])} + 군량 {DUEL_RANK_REWARD_TABLE[4]['food']}석 (출전 1회 이상)")
    lines.append("• 점수: 초급 승10/패3 · 중급 20/5 · 상급 35/8 · 여포 60/12 · 유저 대결 승50(+연승×10 최대+30)/패10")
    st = db.get(DUEL_RANKING_STATE_KEY) if isinstance(db.get(DUEL_RANKING_STATE_KEY), dict) else {}
    last_results = st.get("last_results") if isinstance(st.get("last_results"), list) else []
    if last_results:
        lines.append("")
        lines.append(f"── 지난 시즌 결산 (상위 3명) ──")
        for r in last_results[:3]:
            lines.append(f"• {r.get('rank')}위 {r.get('name')}[{r.get('faction','')}] {r.get('score')}점 — {r.get('reward_text','')}")
    text = "\n".join(lines)
    payload = [text[:1000], text[1000:2000]] if len(text) > 1000 else text
    return kakao_text(
        payload,
        [qr("천하비무"), qr("천하비무 랭킹"), qr("장군"), qr("내정보"), qr("/전장")],
        scene="duel",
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
            gain = f"보상: +{int(rw.get('gold', 0)):,} G"
            if rw.get("iron"):
                gain += f" · 현철 +{rw['iron']}"
            if rw.get("tickets"):
                gain += f" · 파괴방지권 +{rw['tickets']}"
            _txt((18, 372), _clip(gain + f" · 시즌 +{int(rw.get('season_score', 0))}점", 72), f_small, (253, 224, 71))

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
                       name="", label="", level=0, stars=0, resonance=False) -> dict:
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
    return {
        "name": str(name or ""),
        "label": str(label or ""),
        "faction": _arena_fighter_faction(faction, general_name or ""),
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
    season_key, season_num, start_s, end_s, remain = kst_duel_season_info(now)
    rows = _duel_ranked_rows(db)
    out_rows = []
    my_rank = 0
    for i, r in enumerate(rows, 1):
        if r["uid"] == uid:
            my_rank = i
        if i <= 10:
            rw = duel_rank_reward(i)
            p = r["player"]
            out_rows.append({
                "rank": i,
                "name": r["name"],
                "faction": r["faction"],
                "general": _general_label(p, active_general_name(p)),
                "score": r["score"],
                "reward_text": f"파괴방지권 {rw['tickets']}장 + {fmt_gold(rw['gold'])} + 군량 {rw['food']}석",
                "reward_title": rw["title"],
            })
    st = db.get(DUEL_RANKING_STATE_KEY) if isinstance(db.get(DUEL_RANKING_STATE_KEY), dict) else {}
    last_results = st.get("last_results") if isinstance(st.get("last_results"), list) else []
    last_public = [
        {"rank": r.get("rank"), "name": r.get("name"), "faction": r.get("faction"),
         "score": r.get("score"), "reward_text": r.get("reward_text", "")}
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
         "gold": DUEL_RANK_REWARD_TABLE[4]["gold"], "food": DUEL_RANK_REWARD_TABLE[4]["food"], "label": "6위 이하"},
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
        "my_score": _safe_int(player.get("duel_season_score", 0), 0),
        "my_plays": _safe_int(player.get("duel_season_plays", 0), 0),
        "rewards": rewards,
        "last_results": last_public,
    }


def _arena_public_state(db: dict, uid: str, player: dict, now: int) -> dict:
    """전장 프런트엔드용 공개 상태 — 화이트리스트 필드만 담아 어떤 비밀도 새지 않는다."""
    _duel_ensure_day(player, now)
    _fire_ensure_day(player, now)
    _duel_season_reset_check(player, now)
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
            "win_score": cfg["win_score"], "lose_score": cfg["lose_score"],
        })
    players = []
    for ouid, op in player_items(db):
        if ouid == uid or not isinstance(op, dict) or not op.get("name"):
            continue
        og = active_general_name(op) if isinstance(op.get("generals"), dict) else ""
        players.append({
            "name": str(op.get("name", ""))[:40],
            "faction": str(op.get("faction", "")),
            "general": _general_label(op, og) if og else "무명 도객",
            "ws_label": player_weapon_skill(op).get("skill_name", "") if isinstance(op.get("generals"), dict) else "",
        })
    players.sort(key=lambda x: x["name"])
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
            "duel_wins": _safe_int(player.get("duel_wins", 0), 0),
            "duel_losses": _safe_int(player.get("duel_losses", 0), 0),
            "duel_streak": _safe_int(player.get("duel_streak", 0), 0),
            "duel_season_score": _safe_int(player.get("duel_season_score", 0), 0),
            "active_general": gname,
            "general": gen_pub,
            "generals": owned,
            "weapon": _arena_weapon_public(player),
            "fire_free_left": fire_remaining_free(player, now),
            "fire_extra_left": fire_remaining_extra(player, now),
            "fire_total_left": fire_remaining_total(player, now),
            "fire_solved": _safe_int(player.get("fire_solved", 0), 0),
            "rig": _arena_fighter_rig(
                player.get("faction", ""), gname,
                (gen_pub or {}).get("grade", ""), _weapon_name(player),
                int(player.get("tier", 1) or 1), int(player.get("enhance_level", 0) or 0),
                name=str(player.get("name", "")),
                label=_general_label(player, gname) if gname else "무명 도객",
                level=int((gen_pub or {}).get("level", 0) or 0),
                stars=int((gen_pub or {}).get("stars", 0) or 0),
                resonance=bool((gen_pub or {}).get("resonance")),
            ),
        },
        "duel": _duel_public_session(player),
        "fire": _fire_public_state(player, now),
        "tiers": tiers,
        "players": players[:40],
        "leaderboard": _arena_leaderboard(db, player, now, uid),
    }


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
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <img class="hero-img" src="/img/scene/duel.jpg" alt="달빛 아래 검을 맞부딪치는 두 장수">
    <div class="hero-scrim"></div>
    <div class="hero-text">
      <div class="hero-kicker">달빛 검무 · 적벽 화공 · 천하비무 랭킹</div>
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

  /* ══ [v1.8.1] 캔버스 무장 아레나 · 상단 코너 HUD ══ */
  #duelStage { aspect-ratio: 1/1; background:#070b18; }
  #duelStage .fighter { position:absolute; top:5px; bottom:auto; width:31.5%; max-width:176px; transition:none; will-change:auto; z-index:4; pointer-events:none; }
  #duelStage #fLeft { left:5px; right:auto; }
  #duelStage #fRight { right:5px; left:auto; }
  #duelStage .fighter .fcard { background:linear-gradient(180deg, rgba(7,11,24,.93) 0%, rgba(8,13,28,.8) 100%); border:1px solid rgba(148,163,184,.26); border-radius:11px; padding:5px 6px 4px; box-shadow:0 6px 18px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.09); }
  #duelStage #fLeft .fcard { border-left:3px solid #38bdf8; }
  #duelStage #fRight .fcard { border-right:3px solid #f87171; }
  #duelStage .fighter .fname { font-size:11.5px; line-height:1.25; letter-spacing:-.01em; color:#f8fafc; text-shadow:0 1px 4px rgba(0,0,0,.8); }
  #duelStage .fighter .fgen { font-size:9.5px; line-height:1.32; }
  #duelStage .fighter .fweapon { font-size:9.5px; line-height:1.32; }
  #duelStage .fighter .fskill { font-size:8.6px; line-height:1.28; white-space:normal; word-break:keep-all; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
  #duelStage .hpbar { height:8px; margin-top:3px; border-color:rgba(148,163,184,.42); }
  #duelStage .hp-txt { font-size:9px; margin-top:1px; line-height:1.25; opacity:.94; }
  #duelStage .qis { margin-top:2px; gap:3px; }
  #duelStage .qi { width:9px; height:9px; }
  #duelStage .roundBadge { top:5px; font-size:11px; padding:2px 9px; z-index:5; background:rgba(6,10,22,.72); }
  #duelStage .cueBox { top:auto; bottom:5px; left:50%; width:94%; font-size:10.5px; line-height:1.35; padding:3px 8px; border-radius:9px; z-index:5; background:rgba(26,9,14,.8); border-color:rgba(248,113,113,.35); }
  #duelStage .wsBanner { top:26px; font-size:12px; padding:2px 9px; }
  @media (min-width: 700px) {
    #duelStage { aspect-ratio: 2/1; }
    #duelStage .fighter { width:19%; max-width:200px; }
    #duelStage .fighter .fname { font-size:13px; }
    #duelStage .fighter .fgen, #duelStage .fighter .fweapon { font-size:11px; }
    #duelStage .fighter .fskill { font-size:10.5px; }
    #duelStage .cueBox { font-size:12px; bottom:8px; width:72%; }
    #duelStage .roundBadge { font-size:12.5px; top:8px; }
    #duelStage .wsBanner { top:36px; font-size:14px; }
  }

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
  <div class="tabs">
    <div class="tab on" data-tab="duel" id="tabDuel">⚔️ 천하비무</div>
    <div class="tab" data-tab="fire" id="tabFire">🔥 적벽 화계</div>
    <div class="tab" data-tab="rank" id="tabRank">🏆 랭킹</div>
  </div>

  <!-- ══ 천하비무 탭 ══ -->
  <section id="secDuel">
    <div class="stage" id="duelStage">
      <canvas id="duelCanvas"></canvas>
      <div class="roundBadge" id="roundBadge">천하비무</div>
      <div class="cueBox" id="cueBox"></div>
      <div class="fighter" id="fLeft">
        <div class="fcard">
          <div class="fname" id="lName">주군</div>
          <div class="fgen" id="lGen">무명 도객</div>
          <div class="fweapon" id="lWeapon">—</div>
          <div class="fskill" id="lSkill">—</div>
          <div class="hpbar"><div class="hp-trail" id="lTrail"></div><div class="hp-fill" id="lFill"></div></div>
          <div class="hp-txt" id="lHp">—</div>
          <div class="qis" id="lQi"></div>
        </div>
      </div>
      <div class="fighter" id="fRight">
        <div class="fcard">
          <div class="fname" id="rName">적장</div>
          <div class="fgen" id="rGen">—</div>
          <div class="fweapon" id="rWeapon">—</div>
          <div class="fskill" id="rSkill">—</div>
          <div class="hpbar"><div class="hp-trail" id="rTrail"></div><div class="hp-fill" id="rFill"></div></div>
          <div class="hp-txt" id="rHp">—</div>
          <div class="qis" id="rQi"></div>
        </div>
      </div>
      <div class="wsBanner" id="wsBanner"></div>
      <div class="cutin" id="cutin"><div class="k" id="cutinK"></div><div class="big" id="cutinBig"></div><div class="sub" id="cutinSub"></div></div>
      <div class="resultBanner" id="resultBanner"></div>
      <div class="floatLayer" id="duelFloat"></div>
    </div>
    <div class="panel">
      <div id="duelPicker">
        <div class="row" style="margin-bottom:8px">
          <button class="btn go hidden" id="bSummon">👑 장군 소환</button>
        </div>
        <div style="font-weight:900;font-size:14px;color:#fbbf24;margin-bottom:6px">⚔️ 도전할 상대</div>
        <div id="tierList"></div>
        <div style="font-weight:900;font-size:13px;color:#93c5fd;margin:10px 0 6px">유저 대결 — 이름을 누르면 도전</div>
        <div class="pList" id="pList"></div>
        <div class="mini" style="margin-top:8px">상성: <b>강격 &gt; 방비(파쇄) · 방비 &gt; 속격(반격) · 속격 &gt; 강격(선수)</b> · 같으면 칼날 격돌 · 강격/방비로 검기 +1 → 검기 3에 필살기 · 적의 예고를 읽으십시오.</div>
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
    <div class="panel"><div style="font-weight:900;font-size:13px;color:#fbbf24;margin-bottom:5px">전투 기록</div><div class="log" id="duelLog">대결을 시작하십시오.</div></div>
  </section>

  <!-- ══ 적벽 화계 탭 ══ -->
  <section id="secFire" class="hidden">
    <div class="stage" id="fireStage">
      <img class="bg" src="/img/scene/fire_attack.jpg" alt="">
      <canvas id="fireCanvas"></canvas>
      <div class="scrim"></div>
      <div class="roundBadge" id="fireBadge">적벽 화계</div>
      <div class="resultBanner" id="fireResult"></div>
    </div>
    <div class="panel">
      <div class="chips" id="fireChips"></div>
      <div class="log" id="fireLog" style="margin-top:4px">'화계 시작'으로 전장을 여십시오.</div>
      <div class="row" id="fireT1" style="margin-top:8px">
        <button class="btn heavy" data-fire="연환계">⛓️ 연환계</button>
        <button class="btn guard" data-fire="위장퇴각">🏃 위장퇴각</button>
        <button class="btn quick" data-fire="기우제">🌧️ 기우제</button>
      </div>
      <div class="row hidden" id="fireT2" style="margin-top:8px">
        <button class="btn heavy" data-fire="화공">🔥 화공</button>
        <button class="btn quick" data-fire="수공">🌊 수공</button>
        <button class="btn guard" data-fire="매복">🗡️ 매복</button>
      </div>
      <div class="row" id="fireStartRow" style="margin-top:8px">
        <button class="btn go" id="bFireStart">🔥 화계 시작</button>
        <button class="btn ghost" id="bFireExtra">🌾 화계 추가 (군량 40석)</button>
      </div>
      <div class="mini" id="fireInfo" style="margin-top:7px"></div>
    </div>
  </section>

  <!-- ══ 랭킹 탭 ══ -->
  <section id="secRank" class="hidden">
    <div class="panel">
      <div style="font-weight:900;font-size:15px;color:#fbbf24">🏆 천하비무 시즌 랭킹</div>
      <div class="mini" id="rankHead"></div>
      <div style="overflow-x:auto;margin-top:8px"><table class="lb" id="rankTable"></table></div>
    </div>
    <div class="panel">
      <div style="font-weight:900;font-size:14px;color:#fbbf24;margin-bottom:6px">시즌 보상 (영지·국가 랭킹과 별개!)</div>
      <div id="rankRewards"></div>
    </div>
    <div class="panel">
      <div style="font-weight:900;font-size:14px;color:#fbbf24;margin-bottom:6px">지난 시즌 결산</div>
      <div id="rankLast" class="mini">아직 결산된 시즌이 없습니다.</div>
    </div>
  </section>

  <footer>천하의 전장 · 삼국의 서막 v1.8.1 — 카카오톡과 같은 판을 이어서 두실 수 있습니다.<br>군령 로그인은 거래소와 공유됩니다.</footer>
</div>

<script>
(function () {
  'use strict';
  var S = { csrf: '', state: null, tab: 'duel', busy: false, sound: true };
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
    gust: function () { noise(0.5, 0.08, 420, 0.5); tone(180, 0.5, 'sine', 0.03, 90); }
  };

  /* ══════════ 캔버스 & VFX 엔진 ══════════ */
  var duelCv, duelCtx, fireCv, fireCtx, lastCssW = 0;
  var VFX = { sparks: [], rings: [], slashes: [], flashes: [], embers: [], rain: [], arrows: [], waves: [], blades: [], dust: [], skids: [], shake: 0, shakeEnd: 0, stopUntil: 0, frozenAt: 0 };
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
      VFX.sparks.push({ x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 40, g: grav == null ? 520 : grav, t0: performance.now(), life: rnd(0.28, 0.7), color: color || '#fde68a', size: rnd(1.2, 3.2), spread: spread || 0 });
    }
  }
  function addRing(x, y, r0, r1, color, dur, width) { VFX.rings.push({ x: x, y: y, r0: r0, r1: r1, color: color || '#fde68a', t0: performance.now(), dur: dur || 420, width: width || 3 }); }
  function addSlash(side, kind, color, enhance) {
    var enh = Number(enhance || 0);
    var w = 6 + enh * 0.55 + (enh >= 10 ? 3 : 0) + (enh >= 15 ? 5 : 0);
    var dur = kind === 'quick' ? 210 : (kind === 'heavy' ? 340 : (kind === 'ult' ? 520 : 300));
    if (kind === 'ult') { w = 5 + enh * 0.32 + (enh >= 15 ? 3 : 0); }
    VFX.slashes.push({ side: side, kind: kind, color: color || '#22d3ee', t0: performance.now(), dur: dur, width: w, enhance: enh, glow: 8 + enh * 1.0 + (enh >= 15 ? 8 : 0) });
    if (enh >= 15) { var rg = RIG[side]; addSparks(rg && rg.cx ? rg.cx + (side === 'L' ? 20 : -20) : (side === 'L' ? 0.62 : 0.38) * 800, 0.5, 14, color, 240); }
  }
  function addFlash(color, alpha, dur) { VFX.flashes.push({ color: color || '#fff', alpha: alpha || 0.55, t0: performance.now(), dur: dur || 140 }); }
  function addDustAt(x, y, n, dirX, power, warm) {
    for (var i = 0; i < n; i++) {
      VFX.dust.push({ x: x + rnd(-7, 7), y: y + rnd(-2, 2), vx: (dirX || 0) * rnd(10, 70) * (power || 1) + rnd(-24, 24), vy: -rnd(4, 36), r: rnd(4, 9), vr: rnd(8, 26), t0: performance.now(), life: rnd(380, 760), warm: !!warm });
    }
  }
  function clearVFX() { VFX.sparks.length = 0; VFX.rings.length = 0; VFX.slashes.length = 0; VFX.flashes.length = 0; VFX.arrows.length = 0; VFX.waves.length = 0; VFX.blades.length = 0; VFX.rain.length = 0; VFX.dust.length = 0; VFX.skids.length = 0; }

  function drawSlash(ctx, w, h, s, now) {
    var p = clamp((now - s.t0) / s.dur, 0, 1);
    if (p >= 1) { return; }
    var rg = RIG[s.side];
    var G = geom(w, h);
    var cx = rg && rg.px ? rg.px : (s.side === 'L' ? w * 0.34 : w * 0.66), cy = rg && rg.cy ? rg.cy : h * 0.52;
    cx += (s.side === 'L' ? 1 : -1) * G.k * 12;
    var r = G.k * 82 + s.enhance * 0.9;
    var dir = s.side === 'L' ? 1 : -1;
    var a0, a1, sweep;
    if (s.kind === 'quick') { a0 = -0.9 * dir; a1 = 0.7 * dir; }
    else if (s.kind === 'heavy') { a0 = -1.7 * dir; a1 = 1.1 * dir; }
    else if (s.kind === 'guard') { a0 = -1.25 * Math.PI; a1 = 1.25 * Math.PI; }
    else { a0 = -1.9 * dir; a1 = 1.9 * dir; }
    sweep = a0 + (a1 - a0) * (1 - Math.pow(1 - p, 2));
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';
    function arc(color, width, blur) {
      ctx.beginPath();
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.shadowColor = s.color; ctx.shadowBlur = blur;
      ctx.arc(cx, cy, r, Math.min(a0, sweep), Math.max(a0, sweep));
      ctx.stroke();
    }
    var fade = 1 - p;
    if (s.kind === 'guard') {
      ctx.globalAlpha = fade * 0.9;
      arc('rgba(147,197,253,0.85)', s.width, s.glow);
      arc('rgba(255,255,255,0.9)', Math.max(1.5, s.width * 0.35), s.glow * 1.3);
      ctx.globalAlpha = fade * 0.5;
      ctx.beginPath(); ctx.arc(cx, cy, r * 0.86, 0, 6.283); ctx.strokeStyle = 'rgba(191,219,254,.8)'; ctx.lineWidth = 2; ctx.stroke();
    } else if (s.kind === 'ult') {
      ctx.globalAlpha = fade;
      ctx.translate(cx, cy); ctx.rotate(-0.62 * dir);
      var sw = Math.min(1, p * 2.6);
      var ex = r * (0.35 + p * 0.75);
      for (var k = -1; k <= 1; k += 2) {
        var x0 = -ex * sw, x1 = ex * sw, cy0 = -k * 30 - 16, cy1 = k * 62 + 8;
        ctx.beginPath(); ctx.moveTo(x0, cy0 * sw); ctx.quadraticCurveTo(0, -k * 4, x1, cy1 * sw);
        ctx.lineCap = 'round';
        ctx.strokeStyle = k === 1 ? hexA('#fde68a', 0.85) : hexA('#fb7185', 0.85);
        ctx.lineWidth = s.width * 0.85 * (1 - p * 0.35); ctx.shadowColor = k === 1 ? '#fde047' : '#fb7185'; ctx.shadowBlur = s.glow * 0.9;
        ctx.stroke();
        ctx.strokeStyle = 'rgba(255,255,255,0.95)'; ctx.lineWidth = Math.max(1.2, s.width * 0.26); ctx.shadowBlur = 0;
        ctx.beginPath(); ctx.moveTo(x0, cy0 * sw); ctx.quadraticCurveTo(0, -k * 4, x1, cy1 * sw); ctx.stroke();
      }
    } else {
      ctx.globalAlpha = fade * 0.85;
      arc(s.color, s.width * (1 - p * 0.4), s.glow);
      ctx.globalAlpha = fade;
      arc('rgba(255,255,255,0.95)', Math.max(1.4, s.width * 0.32), s.glow * 1.2);
    }
    ctx.restore();
  }

  function drawEffects(ctx, w, h, now) {
    var i;
    VFX.slashes = VFX.slashes.filter(function (s) { return now - s.t0 < s.dur; });
    for (i = 0; i < VFX.slashes.length; i++) { drawSlash(ctx, w, h, VFX.slashes[i], now); }
    VFX.rings = VFX.rings.filter(function (r) { return now - r.t0 < r.dur; });
    for (i = 0; i < VFX.rings.length; i++) {
      var rr = VFX.rings[i]; var p = clamp((now - rr.t0) / rr.dur, 0, 1);
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = (1 - p) * 0.55;
      ctx.strokeStyle = rr.color; ctx.lineWidth = rr.width * 0.8 * (1 - p * 0.6); ctx.shadowColor = rr.color; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.arc(rr.x, rr.y, rr.r0 + (rr.r1 - rr.r0) * (1 - Math.pow(1 - p, 2)), 0, 6.283); ctx.stroke(); ctx.restore();
    }
    VFX.sparks = VFX.sparks.filter(function (s) { return now - s.t0 < s.life; });
    for (i = 0; i < VFX.sparks.length; i++) {
      var sp = VFX.sparks[i]; var p2 = clamp((now - sp.t0) / sp.life, 0, 1);
      sp.vy += sp.g * 0.016;
      sp.x += sp.vx * 0.016; sp.y += sp.vy * 0.016;
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = Math.max(0, 1 - p2) * 0.5;
      ctx.fillStyle = sp.color;
      ctx.beginPath(); ctx.arc(sp.x, sp.y, Math.max(0.3, sp.size * (1 - p2 * 0.5)) * 1.9, 0, 6.283); ctx.fill();
      ctx.globalAlpha = Math.max(0, 1 - p2);
      ctx.fillStyle = '#fff7e0';
      ctx.beginPath(); ctx.arc(sp.x, sp.y, Math.max(0.3, sp.size * (1 - p2 * 0.5)), 0, 6.283); ctx.fill(); ctx.restore();
    }
    VFX.flashes = VFX.flashes.filter(function (f) { return now - f.t0 < f.dur; });
    for (i = 0; i < VFX.flashes.length; i++) {
      var fl = VFX.flashes[i]; var p3 = clamp((now - fl.t0) / fl.dur, 0, 1);
      ctx.save(); ctx.globalAlpha = fl.alpha * (1 - p3); ctx.fillStyle = fl.color; ctx.fillRect(0, 0, w, h); ctx.restore();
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

  /* ══════════ 무대 기하 & 배경 (달빛 성채 courtyard) ══════════ */
  function geom(w, h) {
    return { w: w, h: h, hz: h * 0.44, groundY: h * 0.9, k: (h * 0.5) / 150, moonX: w * 0.5, moonY: h * 0.15, moonR: Math.min(w * 0.105, h * 0.13) };
  }
  var ARENA_BG = { cv: null, w: 0, h: 0, dpr: 0 };
  var HOME_U = 70, CLASH_U = 40, STRIKE_U = 34, DODGE_U = 88, KNOCK_U = 96;

  function buildArenaBg(w, h, dpr) {
    var c = document.createElement('canvas');
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    var x = c.getContext('2d');
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    var G = geom(w, h);
    // 밤하늘
    var sky = x.createLinearGradient(0, 0, 0, G.hz * 1.1);
    sky.addColorStop(0, '#050814'); sky.addColorStop(0.42, '#0d1230'); sky.addColorStop(0.76, '#241743'); sky.addColorStop(1, '#472a56');
    x.fillStyle = sky; x.fillRect(0, 0, w, G.hz + 2);
    // 별
    for (var i = 0; i < 110; i++) {
      var sx = prand(i * 3 + 1) * w, sy = prand(i * 7 + 2) * G.hz * 0.92, sr = 0.35 + prand(i * 11) * 1.15;
      x.globalAlpha = 0.18 + prand(i * 5) * 0.7;
      x.fillStyle = i % 7 === 0 ? '#fde68a' : '#dbeafe';
      x.beginPath(); x.arc(sx, sy, sr, 0, 6.283); x.fill();
    }
    x.globalAlpha = 1;
    // 달 광휘 + 달
    var halo = x.createRadialGradient(G.moonX, G.moonY, G.moonR * 0.4, G.moonX, G.moonY, G.moonR * 5.2);
    halo.addColorStop(0, 'rgba(226,232,240,.44)'); halo.addColorStop(0.25, 'rgba(180,190,235,.17)'); halo.addColorStop(0.6, 'rgba(120,110,210,.06)'); halo.addColorStop(1, 'rgba(80,70,160,0)');
    x.fillStyle = halo; x.fillRect(0, 0, w, G.hz * 1.7);
    var md = x.createRadialGradient(G.moonX - G.moonR * 0.3, G.moonY - G.moonR * 0.35, G.moonR * 0.1, G.moonX, G.moonY, G.moonR);
    md.addColorStop(0, '#fffdf3'); md.addColorStop(0.55, '#f1ead2'); md.addColorStop(1, '#c6bfa8');
    x.fillStyle = md; x.beginPath(); x.arc(G.moonX, G.moonY, G.moonR, 0, 6.283); x.fill();
    x.save(); x.globalAlpha = 0.15; x.fillStyle = '#8b8776';
    for (var k = 0; k < 7; k++) { var a = prand(k * 13) * 6.283, rr = prand(k * 17) * G.moonR * 0.62; x.beginPath(); x.arc(G.moonX + Math.cos(a) * rr, G.moonY + Math.sin(a) * rr, G.moonR * (0.07 + prand(k * 19) * 0.15), 0, 6.283); x.fill(); }
    x.restore();
    // 원경 산맥
    function ridge(baseY, amp, seed, col) {
      x.beginPath(); x.moveTo(0, baseY);
      for (var u = 0; u <= 26; u++) {
        var xx = u / 26 * w;
        var yy = baseY - (Math.abs(Math.sin(u * 0.85 + seed)) * 0.55 + Math.abs(Math.sin(u * 2.3 + seed * 2)) * 0.28 + prand(u + seed) * 0.14) * amp;
        x.lineTo(xx, yy);
      }
      x.lineTo(w, G.hz + 4); x.lineTo(0, G.hz + 4); x.closePath(); x.fillStyle = col; x.fill();
    }
    ridge(G.hz - 2, h * 0.17, 1.7, 'rgba(30,33,76,.9)');
    ridge(G.hz + 1, h * 0.105, 5.3, 'rgba(17,20,48,.96)');
    // 성채 성벽 · 망루
    drawFortressSil(x, w, h, G);
    // 지면
    var gnd = x.createLinearGradient(0, G.hz, 0, h);
    gnd.addColorStop(0, '#1b2140'); gnd.addColorStop(0.28, '#252c50'); gnd.addColorStop(0.62, '#1a2040'); gnd.addColorStop(1, '#0a0e22');
    x.fillStyle = gnd; x.fillRect(0, G.hz, w, h - G.hz);
    // 달빛 웅덩이
    var pool = x.createRadialGradient(w * 0.5, G.groundY - h * 0.16, 4, w * 0.5, G.groundY - h * 0.14, w * 0.62);
    pool.addColorStop(0, 'rgba(165,185,245,.34)'); pool.addColorStop(0.35, 'rgba(110,130,215,.15)'); pool.addColorStop(1, 'rgba(20,30,80,0)');
    x.fillStyle = pool; x.fillRect(0, G.hz, w, h - G.hz);
    // 원근 석판 이음선
    var vx = w * 0.5, vy = G.hz + h * 0.012;
    x.save(); x.lineCap = 'round';
    for (var j2 = 1; j2 <= 8; j2++) {
      var tt = j2 / 8, yy2 = G.hz + (h - G.hz) * Math.pow(tt, 1.75);
      x.strokeStyle = 'rgba(176,194,248,' + (0.05 + tt * 0.09).toFixed(3) + ')'; x.lineWidth = 1 + tt * 1.2;
      x.beginPath(); x.moveTo(0, yy2); x.quadraticCurveTo(vx, yy2 - h * 0.012 * tt, w, yy2); x.stroke();
    }
    for (var cc = -7; cc <= 7; cc++) {
      x.strokeStyle = 'rgba(176,194,248,' + (0.06 + 0.04 * (7 - Math.abs(cc)) / 7) + ')'; x.lineWidth = 1.1;
      x.beginPath(); x.moveTo(vx + cc * w * 0.022, vy); x.lineTo(vx + cc * w * 0.185, h + 4); x.stroke();
    }
    x.restore();
    // 석판 하이라이트 몇 조각
    x.save();
    for (var q = 0; q < 14; q++) {
      var qx = prand(q * 5.3) * w, qy = G.hz + (0.25 + prand(q * 9.1) * 0.7) * (h - G.hz);
      var qw = w * (0.04 + prand(q * 2.2) * 0.07), qh = qw * 0.22;
      x.globalAlpha = 0.05 + prand(q * 4.4) * 0.07;
      x.fillStyle = '#c7d6ff'; x.beginPath(); x.moveTo(qx, qy); x.lineTo(qx + qw, qy - qh * 0.3); x.lineTo(qx + qw * 1.08, qy + qh); x.lineTo(qx + qw * 0.06, qy + qh * 1.15); x.closePath(); x.fill();
    }
    x.restore();
    // 성벽 그림자 띠 + 비네트
    var hzShade = x.createLinearGradient(0, G.hz, 0, G.hz + h * 0.09);
    hzShade.addColorStop(0, 'rgba(4,6,16,.65)'); hzShade.addColorStop(1, 'rgba(4,6,16,0)');
    x.fillStyle = hzShade; x.fillRect(0, G.hz, w, h * 0.09);
    var vig = x.createRadialGradient(w * 0.5, h * 0.52, h * 0.28, w * 0.5, h * 0.52, h * 0.82);
    vig.addColorStop(0, 'rgba(0,0,0,0)'); vig.addColorStop(1, 'rgba(2,4,12,.62)');
    x.fillStyle = vig; x.fillRect(0, 0, w, h);
    return c;
  }

  function drawFortressSil(x, w, h, G) {
    var wallTop = G.hz - h * 0.085;
    var sil = '#0b1024', silHi = 'rgba(120,140,220,.35)';
    // 성벽 본체
    x.fillStyle = sil; x.fillRect(0, wallTop, w, G.hz - wallTop + 2);
    // 성가퀴(총안)
    var mw = w * 0.032, gap = w * 0.026;
    for (var mx = 0; mx < w; mx += mw + gap) { x.fillRect(mx, wallTop - h * 0.016, mw, h * 0.02); }
    x.fillStyle = silHi; x.fillRect(0, wallTop, w, 1.2);
    // 좌우 망루
    function tower(cx, scale) {
      var tw = w * 0.115 * scale, tx = cx - tw / 2, base = wallTop + h * 0.02, th = h * 0.135 * scale;
      x.fillStyle = '#0a0e20'; x.fillRect(tx, base - th, tw, th + 4);
      x.fillStyle = silHi; x.fillRect(tx, base - th, tw, 1);
      // 창문 불빛
      x.save(); x.fillStyle = 'rgba(251,191,36,.75)'; x.shadowColor = '#f59e0b'; x.shadowBlur = 8;
      x.fillRect(tx + tw * 0.28, base - th * 0.66, tw * 0.14, th * 0.2);
      x.fillRect(tx + tw * 0.58, base - th * 0.66, tw * 0.14, th * 0.2);
      x.restore();
      // 팔작지붕 2단
      for (var tier = 0; tier < 2; tier++) {
        var ry = base - th - tier * h * 0.036 * scale;
        var rw = tw * (1.34 - tier * 0.22), rh = h * 0.038 * scale, rx = cx - rw / 2;
        x.fillStyle = tier === 0 ? '#0d1228' : '#111735';
        x.beginPath();
        x.moveTo(rx - rw * 0.12, ry);
        x.quadraticCurveTo(rx + rw * 0.1, ry - rh * 0.5, cx, ry - rh);
        x.quadraticCurveTo(rx + rw * 0.9, ry - rh * 0.5, rx + rw * 1.12, ry);
        x.closePath(); x.fill();
        x.strokeStyle = 'rgba(140,160,235,.4)'; x.lineWidth = 1; x.beginPath(); x.moveTo(rx - rw * 0.12, ry); x.quadraticCurveTo(rx + rw * 0.1, ry - rh * 0.5, cx, ry - rh); x.stroke();
      }
    }
    tower(w * 0.12, 1.0); tower(w * 0.88, 1.0);
    // 중앙 원문(아치) + 위쪽 작은 문루
    var gw = w * 0.085, gx = w * 0.5 - gw / 2, gy = G.hz;
    x.fillStyle = '#060a18';
    x.beginPath(); x.moveTo(gx, gy); x.lineTo(gx, gy - h * 0.055); x.quadraticCurveTo(w * 0.5, gy - h * 0.105, gx + gw, gy - h * 0.055); x.lineTo(gx + gw, gy); x.closePath(); x.fill();
    x.fillStyle = '#0c1126'; x.fillRect(gx - w * 0.045, gy - h * 0.118, gw + w * 0.09, h * 0.012);
    x.beginPath(); x.moveTo(gx - w * 0.06, gy - h * 0.118); x.quadraticCurveTo(w * 0.5, gy - h * 0.165, gx + gw + w * 0.06, gy - h * 0.118); x.closePath(); x.fill();
    // 멀리 계단 (달빛)
    x.save(); x.globalAlpha = 0.16; x.strokeStyle = '#c7d6ff'; x.lineWidth = 1;
    for (var st = 0; st < 4; st++) { x.beginPath(); x.moveTo(gx - w * 0.01 - st * w * 0.008, gy - st * h * 0.008); x.lineTo(gx + gw + w * 0.01 + st * w * 0.008, gy - st * h * 0.008); x.stroke(); }
    x.restore();
    // 군기(旗) 몇 개
    x.save();
    for (var f = 0; f < 6; f++) {
      var fx = w * (0.19 + f * 0.12) + (f % 2) * w * 0.012, fh = h * (0.075 + (f % 3) * 0.012);
      x.strokeStyle = '#1b2444'; x.lineWidth = 1.4; x.beginPath(); x.moveTo(fx, G.hz); x.lineTo(fx, G.hz - fh); x.stroke();
      x.fillStyle = f % 3 === 0 ? 'rgba(153,27,27,.8)' : (f % 3 === 1 ? 'rgba(30,58,95,.85)' : 'rgba(120,53,15,.8)');
      x.beginPath(); x.moveTo(fx, G.hz - fh); x.quadraticCurveTo(fx + w * 0.02, G.hz - fh + 2, fx + w * 0.036, G.hz - fh * 0.78 + 4); x.lineTo(fx, G.hz - fh * 0.62); x.closePath(); x.fill();
    }
    x.restore();
  }

  function drawBrazier(ctx, x, y, r, now, seed) {
    var t = now * 0.001;
    ctx.save();
    // 기둥
    ctx.fillStyle = '#0b0f1f'; ctx.fillRect(x - r * 0.16, y - r * 0.1, r * 0.32, r * 2.0);
    ctx.fillStyle = '#2b3350'; ctx.fillRect(x - r * 0.16, y - r * 0.1, r * 0.08, r * 2.0);
    // 화로
    ctx.fillStyle = '#141a30'; ctx.beginPath(); ctx.ellipse(x, y - r * 0.22, r * 0.95, r * 0.4, 0, 0, 6.283); ctx.fill();
    ctx.strokeStyle = 'rgba(251,191,36,.5)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.ellipse(x, y - r * 0.22, r * 0.95, r * 0.4, 0, 0, 6.283); ctx.stroke();
    ctx.globalCompositeOperation = 'lighter';
    var fl = 0.82 + 0.18 * Math.sin(t * 9 + seed * 2.3) + 0.08 * Math.sin(t * 17 + seed);
    var gg = ctx.createRadialGradient(x, y - r * 0.9, 1, x, y - r * 0.9, r * 4.2);
    gg.addColorStop(0, 'rgba(255,170,70,' + (0.34 * fl) + ')'); gg.addColorStop(0.4, 'rgba(255,120,40,' + (0.12 * fl) + ')'); gg.addColorStop(1, 'rgba(255,90,20,0)');
    ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(x, y - r * 0.9, r * 4.2, 0, 6.283); ctx.fill();
    for (var i = 0; i < 3; i++) {
      var fh = r * (1.25 + i * 0.35) * fl, sw = Math.sin(t * 8 + i * 1.7 + seed) * r * 0.2;
      ctx.fillStyle = i === 0 ? 'rgba(255,214,130,.92)' : (i === 1 ? 'rgba(251,146,60,.75)' : 'rgba(239,68,68,.55)');
      ctx.beginPath(); ctx.moveTo(x - r * 0.3 + i * r * 0.06, y - r * 0.2);
      ctx.quadraticCurveTo(x - r * 0.2 + sw, y - r * 0.2 - fh * 0.6, x + sw * 1.2, y - r * 0.2 - fh);
      ctx.quadraticCurveTo(x + r * 0.25 + sw, y - r * 0.2 - fh * 0.5, x + r * 0.3 - i * r * 0.05, y - r * 0.2);
      ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }

  function drawEmbers(ctx, w, h, now, t) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 18; i++) {
      var bx = prand(i * 3.1) * w;
      var sp = 0.018 + prand(i * 7.7) * 0.05;
      var u = ((prand(i * 5.5) + now * sp * 0.001) % 1);
      var ey = h * (1.02 - u * 0.95);
      var ex = bx + Math.sin(now * 0.0012 * (0.6 + prand(i * 2.2)) + i * 2.1) * w * 0.03 * u;
      var al = Math.sin(u * Math.PI) * (0.45 + 0.4 * Math.abs(Math.sin(now * 0.002 + i)));
      var er = (0.7 + prand(i * 9.3) * 1.5) * (i % 5 === 0 ? 1.8 : 1);
      ctx.globalAlpha = al * 0.75;
      ctx.fillStyle = i % 4 === 0 ? '#fde68a' : (i % 4 === 1 ? '#fb923c' : '#fca5a5');
      ctx.beginPath(); ctx.arc(ex, ey, er, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }

  /* ══════════ 장수 무장 리그 (관절 · 병기 · 망토 · 갑주) ══════════ */
  var RIG_KEYS = ['x', 'jump', 'lean', 'crouch', 'kneel', 'rot', 'alpha', 'wa', 'hx', 'hy', 'ox', 'oy', 'two', 'guard', 'charge', 'aura', 'ghost', 'stride', 'flash', 'tilt'];
  var INK = '#060912';
  var WCOL = { '청룡언월도': '#22d3ee', '장팔사모': '#a855f7', '방천화극': '#ef4444', '철척사모': '#f97316', '삼첨도': '#eab308' };
  var WTIP = { '청룡언월도': 101, '장팔사모': 109, '방천화극': 107, '철척사모': 100, '삼첨도': 108 };
  var GRADE_AURA = { '천하무쌍': ['#fbbf24', '#ef4444'], '일품 명장': ['#c084fc', '#fbbf24'], '절세 맹장': ['#38bdf8', '#bae6fd'], '선봉 무장': ['#94a3b8', '#cbd5e1'] };

  var RIG = {};
  function makeRig(side) {
    return {
      side: side, dir: side === 'L' ? 1 : -1, home: side === 'L' ? 0.27 : 0.73,
      meta: null, look: null, sig: '', cue: '', result: '',
      kf: [], kfEnd: 0, endPose: null,
      idle: null, emPhase: side === 'L' ? 0.7 : 2.9,
      capeLift: 0, capeVel: 0, plumeLag: 0, plumeVel: 0, tassel: 0, tasselVel: 0,
      vx: 0, lastPx: null, _lT: 0,
      tipTrail: [], px: 0, py: 0, cx: 0, cy: 0, tipX: 0, tipY: 0,
      emberT: 0, stepT: 0, wind: 1, tremorUntil: 0, tremorAmp: 0, sparkT: 0
    };
  }
  function initRigs() { RIG = { L: makeRig('L'), R: makeRig('R') }; }

  function buildLook(meta) {
    var gen = meta.general_name || '', fac = meta.faction || '', grade = meta.general_grade || '';
    var L = {
      armor: '#3d4759', armorHi: '#aebbd0', armorLo: '#161c2a', trim: '#cbd5e1',
      cloth: '#334155', clothLo: '#1a2333', cape: '#475569', capeLo: '#1b2333', capeHi: '#a8b4c8',
      sash: '#64748b', skin: '#edbd96', skinLo: '#a8765a', hair: '#111521', beard: '',
      helm: 'wanderer', plume: '#94a3b8', plume2: '#cbd5e1', pauld: 'std', hasCape: true,
      gradeCol: GRADE_AURA[grade] ? GRADE_AURA[grade][0] : '', gradeCol2: GRADE_AURA[grade] ? GRADE_AURA[grade][1] : '',
      wcol: WCOL[meta.weapon_base] || '#94a3b8', base: meta.weapon_base || '청룡언월도', isT2: !!meta.is_t2, enh: meta.enhance_level || 0
    };
    var facPal = {
      '촉': { armor: '#1f5a42', armorHi: '#6ee7b7', armorLo: '#0a2a1d', trim: '#e5c06a', cloth: '#0f5132', clothLo: '#07281a', cape: '#0b5c3e', capeLo: '#02281a', capeHi: '#34d399', sash: '#10b981', plume: '#34d399', plume2: '#a7f3d0' },
      '위': { armor: '#232a4a', armorHi: '#a5b4fc', armorLo: '#0a0e20', trim: '#a8b3c8', cloth: '#1e1b4b', clothLo: '#0d0b26', cape: '#1e1b4b', capeLo: '#080722', capeHi: '#818cf8', sash: '#6366f1', plume: '#c7d2fe', plume2: '#eef2ff' },
      '오': { armor: '#74181a', armorHi: '#fca5a5', armorLo: '#2c0708', trim: '#f5b942', cloth: '#7f1d1d', clothLo: '#3b0a0a', cape: '#991b1b', capeLo: '#3a0808', capeHi: '#f87171', sash: '#f59e0b', plume: '#fbbf24', plume2: '#fde68a' },
      '군웅': { armor: '#2e2616', armorHi: '#facc15', armorLo: '#120d05', trim: '#d4a017', cloth: '#4a1a12', clothLo: '#200a06', cape: '#7c2d12', capeLo: '#2a0e05', capeHi: '#fb923c', sash: '#b91c1c', plume: '#ef4444', plume2: '#fca5a5' }
    };
    var pal = facPal[fac];
    if (gen && pal && !/(여포|관우|장비|조운|조조|손권|주유)/.test(gen)) { for (var k in pal) { L[k] = pal[k]; } L.helm = 'std'; }
    if (gen === '여포') {
      L.armor = '#262a38'; L.armorHi = '#f3c85a'; L.armorLo = '#080a12'; L.trim = '#f5c542'; L.cloth = '#5a1218'; L.clothLo = '#290609';
      L.cape = '#9b1c1c'; L.capeLo = '#360709'; L.capeHi = '#ffb347'; L.sash = '#f5c542'; L.helm = 'lubu'; L.plume = '#f5c542'; L.plume2 = '#ff8a3c';
      L.hair = '#0b0d14'; L.pauld = 'spiked'; L.beard = 'goatee'; L.skin = '#f0c39b'; L.capeGlow = '#fbbf24';
    } else if (gen === '관우') {
      L.armor = '#24543d'; L.armorHi = '#7dd3a4'; L.armorLo = '#0c2418'; L.trim = '#e2c275'; L.cloth = '#1d7a4f'; L.clothLo = '#0a3621';
      L.cape = '#15803d'; L.capeLo = '#06301c'; L.capeHi = '#4ade80'; L.sash = '#e2c275'; L.helm = 'guanyu'; L.plume = '#e2c275'; L.beard = 'long';
      L.pauld = 'std'; L.skin = '#e8b48c'; L.hair = '#0e1218';
    } else if (gen === '장비') {
      L.armor = '#33343c'; L.armorHi = '#9aa3b8'; L.armorLo = '#101116'; L.trim = '#a16207'; L.cloth = '#3d2417'; L.clothLo = '#1a0f09';
      L.cape = '#3b2318'; L.capeLo = '#160c07'; L.capeHi = '#c2853a'; L.sash = '#991b1b'; L.helm = 'zhangfei'; L.plume = '#1c1d24';
      L.pauld = 'spiked'; L.beard = 'wild'; L.hair = '#0b0d13'; L.skin = '#d9a47e';
    } else if (gen === '조운') {
      L.armor = '#c3cfe2'; L.armorHi = '#ffffff'; L.armorLo = '#5c6b84'; L.trim = '#60a5fa'; L.cloth = '#e2e8f4'; L.clothLo = '#8fa0bd';
      L.cape = '#e8eefb'; L.capeLo = '#7f92b5'; L.capeHi = '#ffffff'; L.sash = '#3b82f6'; L.helm = 'zhaoyun'; L.plume = '#f8fafc'; L.plume2 = '#bfdbfe';
      L.hair = '#1f2937'; L.skin = '#f1c7a4'; L.trimLo = '#1d4ed8';
    } else if (gen === '조조') {
      L.armor = '#1d1940'; L.armorHi = '#8b8ff5'; L.armorLo = '#080714'; L.trim = '#fbbf24'; L.cloth = '#2e1065'; L.clothLo = '#12062c';
      L.cape = '#3b1d6e'; L.capeLo = '#120728'; L.capeHi = '#a78bfa'; L.sash = '#fbbf24'; L.helm = 'caocao'; L.beard = 'goatee';
      L.hair = '#0e1018'; L.skin = '#ecc09b'; L.pauld = 'royal';
    } else if (gen === '손권') {
      L.armor = '#7a1c1c'; L.armorHi = '#fca5a5'; L.armorLo = '#2e0707'; L.trim = '#f5b942'; L.cloth = '#991b1b'; L.clothLo = '#3d0a0a';
      L.cape = '#b91c1c'; L.capeLo = '#3f0808'; L.capeHi = '#fca5a5'; L.sash = '#fbbf24'; L.helm = 'sunquan'; L.plume = '#fbbf24'; L.beard = 'goatee';
      L.hair = '#131722'; L.skin = '#eec19c';
    } else if (gen === '주유') {
      L.armor = '#f1ece0'; L.armorHi = '#ffffff'; L.armorLo = '#b7a98e'; L.trim = '#fbbf24'; L.cloth = '#f7efe4'; L.clothLo = '#c7b49a';
      L.cape = '#b91c1c'; L.capeLo = '#4a0c0c'; L.capeHi = '#fecaca'; L.sash = '#dc2626'; L.helm = 'zhouyu'; L.plume = '#fbbf24'; L.beard = '';
      L.hair = '#141824'; L.pauld = 'robe'; L.skin = '#f2c9a8';
    }
    return L;
  }

  /* ── 자세(포즈) ── */
  function ease(u, kind) {
    u = clamp(u, 0, 1);
    if (kind === 'in') { return u * u * u; }
    if (kind === 'out') { return 1 - Math.pow(1 - u, 3); }
    if (kind === 'inout') { return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; }
    if (kind === 'back') { var c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2); }
    if (kind === 'soft') { return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2; }
    return 1 - Math.pow(1 - u, 3);
  }

  function idlePose(side, now) {
    var rg = RIG[side], t = now * 0.001, ph = rg.emPhase;
    var br = Math.sin(t * 1.7 + ph);
    var p = { x: rg.home, jump: 0, lean: 0.06 + br * 0.012, crouch: 0.16 + br * 0.014, kneel: 0, rot: 0, alpha: 1, wa: -0.78 + Math.sin(t * 1.7 + ph + 0.5) * 0.035, hx: 20, hy: 10 + br * 1.3, ox: 4, oy: 14, two: 1, guard: 0, charge: 0, aura: 0, ghost: 0, stride: 0, flash: 0, tilt: 0 };
    if (rg.result === 'win') {
      p.wa = -1.92 + Math.sin(t * 1.6 + ph) * 0.045; p.hx = 6; p.hy = -22 + Math.sin(t * 1.6 + ph) * 1.5; p.two = 0; p.ox = -10; p.oy = -13;
      p.crouch = 0.06; p.lean = -0.05; p.aura = 0.45; p.tilt = -0.07;
      return p;
    }
    if (rg.result === 'lose') {
      p.kneel = 1; p.crouch = 1; p.lean = 0.34; p.wa = 0.42 + Math.sin(t * 1.4 + ph) * 0.02; p.hx = 19; p.hy = 5; p.two = 0.35; p.ox = 4; p.oy = 18; p.tilt = 0.3 + Math.sin(t * 1.6 + ph) * 0.02; p.aura = 0; p.x = rg.home + rg.dir * 0.012;
      return p;
    }
    if (rg.result === 'bow') {
      p.wa = 1.2; p.hx = 13; p.hy = 15; p.two = 0; p.ox = 2; p.oy = 18; p.lean = 0.2; p.crouch = 0.2; p.tilt = 0.14;
      return p;
    }
    var cue = rg.cue;
    if (cue === '강격') { p.wa = -2.12 + Math.sin(t * 1.5 + ph) * 0.05; p.hx = 13; p.hy = -20; p.two = 1; p.lean = -0.1; p.crouch = 0.27 + br * 0.012; }
    else if (cue === '방비') { p.wa = -1.02; p.hx = 18; p.hy = 7; p.two = 1; p.crouch = 0.34 + br * 0.01; p.lean = 0.12; p.guard = 0.42 + 0.1 * Math.sin(t * 3 + ph); }
    else if (cue === '속격') { p.crouch = 0.55 + br * 0.01; p.lean = 0.36; p.wa = 0.62; p.hx = 12; p.hy = 16; p.two = 0; p.ox = 20; p.oy = 12; }
    else if (cue === '필살기') { p.wa = -1.72 + Math.sin(t * 2.4 + ph) * 0.05; p.hx = 8; p.hy = -14; p.two = 1; p.crouch = 0.3; p.lean = -0.04; p.charge = 0.78 + 0.16 * Math.sin(t * 5 + ph); p.aura = 0.45; }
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

  /* ── IK & 기하 도우미 ── */
  function solveJoint(ax, ay, bx, by, L1, L2, bend) {
    var dx = bx - ax, dy = by - ay, d = Math.sqrt(dx * dx + dy * dy) || 0.001;
    var maxd = L1 + L2 - 0.4, mind = Math.abs(L1 - L2) + 2;
    if (d > maxd) { dx *= maxd / d; dy *= maxd / d; d = maxd; }
    if (d < mind) { dx = (dx / d) * mind; dy = (dy / d) * mind; d = mind; }
    var a = Math.atan2(dy, dx);
    var cosA = (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d);
    var ang = Math.acos(clamp(cosA, -1, 1));
    var ja = a + bend * ang;
    return { j: { x: ax + Math.cos(ja) * L1, y: ay + Math.sin(ja) * L1 }, e: { x: ax + dx, y: ay + dy } };
  }
  function rot2(x, y, a) { var c = Math.cos(a), s = Math.sin(a); return { x: x * c - y * s, y: x * s + y * c }; }
  function lerpPt(a, b, t) { return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t }; }
  function traceClosed(ctx, pts) {
    var n = pts.length;
    ctx.beginPath();
    ctx.moveTo((pts[n - 1].x + pts[0].x) / 2, (pts[n - 1].y + pts[0].y) / 2);
    for (var i = 0; i < n; i++) {
      var a = pts[i], b = pts[(i + 1) % n];
      ctx.quadraticCurveTo(a.x, a.y, (a.x + b.x) / 2, (a.y + b.y) / 2);
    }
    ctx.closePath();
  }
  function traceOpen(ctx, pts) {
    var n = pts.length;
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (var i = 1; i < n - 1; i++) {
      var a = pts[i], b = pts[i + 1];
      ctx.quadraticCurveTo(a.x, a.y, (a.x + b.x) / 2, (a.y + b.y) / 2);
    }
    ctx.lineTo(pts[n - 1].x, pts[n - 1].y);
  }

  function buildSkeleton(p, rg, t) {
    var lean = p.lean, cr = p.crouch, kn = p.kneel;
    var br = Math.sin(t * 1.9 + rg.emPhase), br2 = Math.sin(t * 1.9 + rg.emPhase - 0.75);
    var s = p.stride;
    var hipY = -66 + cr * 20 - br2 * 0.7;
    var hip = { x: -lean * 5 + s * 3, y: hipY };
    var chest = { x: hip.x + Math.sin(lean) * 36, y: hip.y - Math.cos(lean) * 36 - br * 0.6 };
    var neck = { x: chest.x + Math.sin(lean) * 5.4, y: chest.y - Math.cos(lean) * 5.4 - br * 0.8 };
    var tilt = lean * 0.4 + (p.tilt || 0) - br * 0.02;
    var head = { x: neck.x + Math.sin(tilt) * 12.4, y: neck.y - Math.cos(tilt) * 12.4 };
    var spread = 1 + cr * 0.18;
    var run = Math.min(1, Math.abs(s) * 4);
    var lift = (1 - Math.min(1, Math.abs(s))) * 9 * run;
    var footF = { x: 17 * spread + 25 * s, y: -lift };
    var footB = { x: -19 * spread + 11 * s, y: -lift * 0.8 };
    var hipF = { x: hip.x + 1.5, y: hip.y + 0.5 }, hipB = { x: hip.x - 2.6, y: hip.y + 0.5 };
    var legF = solveJoint(hipF.x, hipF.y, footF.x, footF.y, 32, 34, -1);
    var legB = solveJoint(hipB.x, hipB.y, footB.x, footB.y, 32, 34, -1);
    var hipPts = { F: hipF, B: hipB };
    if (kn > 0.001) {
      var kHip = { x: -3, y: -32 };
      var kChest = { x: kHip.x + Math.sin(0.44) * 33, y: kHip.y - Math.cos(0.44) * 33 };
      var kNeck = { x: kChest.x + 2.4, y: kChest.y - 4.8 };
      var kTilt = 0.62;
      var kHead = { x: kNeck.x + Math.sin(kTilt) * 12.2, y: kNeck.y - Math.cos(kTilt) * 12.2 };
      hip = lerpPt(hip, kHip, kn); chest = lerpPt(chest, kChest, kn); neck = lerpPt(neck, kNeck, kn); head = lerpPt(head, kHead, kn);
      tilt = lerp(tilt, kTilt, kn); lean = lerp(lean, 0.44, kn);
      var kHipF = { x: 2, y: -31 }, kKneeF = { x: 20, y: -28 }, kFootF = { x: 24, y: -1 };
      var kHipB = { x: -5, y: -31 }, kKneeB = { x: -11, y: -3 }, kFootB = { x: -32, y: -1 };
      hipPts.F = lerpPt(hipPts.F, kHipF, kn); hipPts.B = lerpPt(hipPts.B, kHipB, kn);
      legF.j = lerpPt(legF.j, kKneeF, kn); legF.e = lerpPt(legF.e, kFootF, kn);
      legB.j = lerpPt(legB.j, kKneeB, kn); legB.e = lerpPt(legB.e, kFootB, kn);
    }
    var nx = Math.cos(lean), ny = Math.sin(lean);
    var shF = { x: chest.x + nx * 4.6 + Math.sin(lean) * 1.6, y: chest.y + ny * 4.6 + 3.4 };
    var shB = { x: chest.x - nx * 5.6 + Math.sin(lean) * 0.8, y: chest.y - ny * 5.6 + 2.8 };
    var mt = rot2(p.hx, p.hy, lean * 0.7);
    var armF = solveJoint(shF.x, shF.y, shF.x + mt.x, shF.y + mt.y, 17, 18, 1);
    var hand = armF.e;
    var wa = p.wa;
    var sdx = Math.cos(wa), sdy = Math.sin(wa);
    var freeOff = rot2(p.ox, p.oy, lean * 0.5);
    var twoOff = { x: hand.x - sdx * 17 - shB.x, y: hand.y - sdy * 17 - shB.y };
    var ogx = lerp(freeOff.x, twoOff.x, clamp(p.two, 0, 1)), ogy = lerp(freeOff.y, twoOff.y, clamp(p.two, 0, 1));
    var armB = solveJoint(shB.x, shB.y, shB.x + ogx, shB.y + ogy, 17, 18, 1);
    var tipLen = WTIP[rg.look ? rg.look.base : '청룡언월도'] || 100;
    return {
      hip: hip, chest: chest, neck: neck, head: head, tilt: tilt, lean: lean,
      shF: shF, shB: shB, elbowF: armF.j, handF: hand, elbowB: armB.j, handB: armB.e,
      hipF: hipPts.F, hipB: hipPts.B, kneeF: legF.j, footF: legF.e, kneeB: legB.j, footB: legB.e,
      wa: wa, hand: hand, shaftDir: { x: sdx, y: sdy },
      tip: { x: hand.x + sdx * tipLen, y: hand.y + sdy * tipLen }, tipLen: tipLen
    };
  }
  function limb(ctx, a, b, w, col, hi, inkW) {
    ctx.lineCap = 'round';
    ctx.strokeStyle = INK; ctx.lineWidth = w + (inkW == null ? 3 : inkW);
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    ctx.strokeStyle = col; ctx.lineWidth = w;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    if (hi) {
      ctx.save(); ctx.globalAlpha *= 0.5; ctx.strokeStyle = hi; ctx.lineWidth = Math.max(1, w * 0.28);
      ctx.beginPath(); ctx.moveTo(a.x - 1.1, a.y - 1.3); ctx.lineTo(b.x - 1.1, b.y - 1.3); ctx.stroke(); ctx.restore();
    }
  }
  function fillStroke(ctx, fill, ink, lw) {
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (ink !== false) { ctx.strokeStyle = INK; ctx.lineWidth = lw || 2; ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.stroke(); }
  }

  /* ── 망토 (다중 리본 + 스프링 물리) ── */
  function drawCape(ctx, rg, L, sk, p, t, now) {
    if (!L.hasCape) { return; }
    var B = { x: sk.chest.x - 6.4, y: sk.chest.y + 2.4 };
    var lift = clamp(rg.capeLift, -0.5, 1.3);
    var wind = Math.sin(t * 0.7 + rg.emPhase) * 0.05;
    var N = 8, total = 64;
    function ribbon(scaleLen, liftK, phaseOff, cMid, cHi, cLo, widthBase, alpha) {
      var pts = [B], prev = B;
      var segLen = (total * scaleLen) / N;
      for (var i = 1; i <= N; i++) {
        var u = i / N;
        var th = (1.12 - lift * liftK) * (1 - 0.2 * u) + Math.sin(t * 3.1 - u * 2.4 + phaseOff + rg.emPhase) * (0.07 + u * 0.075) + wind;
        prev = { x: prev.x - Math.cos(th) * segLen, y: prev.y + Math.sin(th) * segLen };
        pts.push(prev);
      }
      var up = [], dn = [];
      for (var j = 0; j <= N; j++) {
        var a = pts[Math.max(0, j - 1)], b = pts[Math.min(N, j + 1)];
        var dx = b.x - a.x, dy = b.y - a.y, dl = Math.sqrt(dx * dx + dy * dy) || 1;
        var nx = -dy / dl, ny = dx / dl;
        if (ny > 0) { nx = -nx; ny = -ny; }
        var uu = j / N;
        var wv = (widthBase * (0.78 + uu * 1.15) + Math.sin(t * 5.2 - j * 0.9 + rg.emPhase) * uu * 1.6) * 0.5;
        up.push({ x: pts[j].x + nx * wv, y: pts[j].y + ny * wv });
        dn.push({ x: pts[j].x - nx * wv, y: pts[j].y - ny * wv });
      }
      ctx.save(); ctx.globalAlpha *= alpha;
      ctx.beginPath(); ctx.moveTo(up[0].x, up[0].y);
      for (var q = 1; q <= N; q++) { var pa = up[q - 1], pb = up[q]; ctx.quadraticCurveTo(pa.x, pa.y, (pa.x + pb.x) / 2, (pa.y + pb.y) / 2); }
      ctx.lineTo(up[N].x, up[N].y);
      var e0 = up[N], e1 = dn[N], midx = (e0.x + e1.x) / 2, midy = (e0.y + e1.y) / 2;
      var tw = Math.sin(t * 4.2 + phaseOff + rg.emPhase) * 2.2;
      ctx.quadraticCurveTo(midx + tw, midy + 3.4, e1.x, e1.y);
      for (var r = N - 1; r >= 0; r--) { var pc = dn[r + 1], pd = dn[r]; ctx.quadraticCurveTo(pc.x, pc.y, (pc.x + pd.x) / 2, (pc.y + pd.y) / 2); }
      ctx.closePath();
      var gr = ctx.createLinearGradient(up[0].x, up[0].y, dn[N].x, dn[N].y);
      gr.addColorStop(0, cHi); gr.addColorStop(0.32, cMid); gr.addColorStop(0.78, cMid); gr.addColorStop(1, cLo);
      ctx.fillStyle = gr; ctx.fill();
      ctx.strokeStyle = INK; ctx.lineWidth = 2.1; ctx.lineJoin = 'round'; ctx.stroke();
      ctx.globalAlpha *= 0.5; ctx.strokeStyle = cLo; ctx.lineWidth = 1.2; ctx.lineCap = 'round';
      for (var f = 2; f < N - 1; f += 2) { ctx.beginPath(); ctx.moveTo(pts[f].x - 1, pts[f].y); ctx.quadraticCurveTo(pts[f + 1].x, pts[f + 1].y, pts[f + 2].x, pts[f + 2].y); ctx.stroke(); }
      ctx.globalAlpha = alpha * 0.55; ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.1;
      ctx.beginPath(); ctx.moveTo(up[1].x, up[1].y); for (var h = 2; h <= N; h++) { ctx.lineTo(up[h].x, up[h].y); } ctx.stroke();
      if (L.capeGlow) {
        ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = alpha * 0.35; ctx.strokeStyle = L.capeGlow; ctx.lineWidth = 3.2; ctx.shadowColor = L.capeGlow; ctx.shadowBlur = 8;
        ctx.beginPath(); ctx.moveTo(up[1].x, up[1].y); for (var h2 = 2; h2 <= N; h2++) { ctx.lineTo(up[h2].x, up[h2].y); } ctx.stroke();
      }
      ctx.restore();
    }
    ribbon(1.0, 0.95, 0.0, L.cape, L.capeHi, L.capeLo, 17, 1);
    ribbon(0.72, 0.82, 1.15, L.capeLo, L.cape, '#05070f', 12.5, 0.95);
  }
  function drawLeg(ctx, L, hipPt, knee, foot, back) {
    limb(ctx, hipPt, knee, 12, back ? L.clothLo : L.cloth, null, 3.4);
    var th = lerpPt(hipPt, knee, 0.45);
    ctx.save(); ctx.translate(th.x, th.y); ctx.rotate(Math.atan2(knee.y - hipPt.y, knee.x - hipPt.x) - Math.PI / 2);
    ctx.beginPath(); ctx.moveTo(-6.2, -6); ctx.lineTo(6.2, -6); ctx.lineTo(5.2, 6); ctx.lineTo(-5.2, 6); ctx.closePath();
    var tg = ctx.createLinearGradient(-6, -6, 6, 6); tg.addColorStop(0, back ? L.armorLo : L.armorHi); tg.addColorStop(0.5, back ? L.armorLo : L.armor); tg.addColorStop(1, L.armorLo);
    fillStroke(ctx, tg, true, 1.9);
    ctx.restore();
    var ankle = { x: foot.x - 1.6, y: foot.y - 4.0 };
    var acol = back ? L.armorLo : L.armor;
    limb(ctx, knee, ankle, 9.6, acol, L.armorHi, 3.2);
    var g1 = lerpPt(knee, ankle, 0.3), g2 = lerpPt(knee, ankle, 0.8);
    ctx.save(); ctx.globalAlpha *= 0.95;
    ctx.strokeStyle = back ? L.armorLo : L.armorHi; ctx.lineWidth = 2.0; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(g1.x - 2.2, g1.y - 0.5); ctx.lineTo(g2.x - 2.0, g2.y); ctx.stroke();
    ctx.strokeStyle = L.trim; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(g2.x - 3.6, g2.y - 1); ctx.lineTo(g2.x + 3.4, g2.y - 1); ctx.stroke();
    ctx.restore();
    ctx.save(); ctx.translate(knee.x, knee.y);
    ctx.beginPath(); ctx.moveTo(-5.8, -3.4); ctx.lineTo(-1.8, -6.2); ctx.lineTo(3.2, -5.8); ctx.lineTo(6.2, -1.4); ctx.lineTo(4.4, 4.2); ctx.lineTo(-1.6, 5.4); ctx.lineTo(-5.6, 2.2); ctx.closePath();
    var kg = ctx.createLinearGradient(-5, -6, 4, 5); kg.addColorStop(0, L.armorHi); kg.addColorStop(0.5, back ? L.armorLo : L.armor); kg.addColorStop(1, L.armorLo);
    fillStroke(ctx, kg, true, 2.0);
    ctx.fillStyle = L.trim; ctx.beginPath(); ctx.arc(0.4, -0.6, 1.5, 0, 6.283); ctx.fill();
    ctx.globalAlpha *= 0.6; ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.ellipse(-1.8, -3.0, 1.9, 0.9, -0.4, 0, 6.283); ctx.fill();
    ctx.restore();
    ctx.save(); ctx.translate(foot.x, foot.y);
    ctx.beginPath(); ctx.moveTo(-8.6, -6.4); ctx.lineTo(2.4, -6.8); ctx.lineTo(7.6, -4.4); ctx.quadraticCurveTo(13.4, -3.2, 16.4, 0.2); ctx.lineTo(16, 2.2); ctx.lineTo(-9, 2.2); ctx.lineTo(-10, -1.6); ctx.closePath();
    fillStroke(ctx, back ? '#1c2332' : '#2e3849', true, 2.2);
    ctx.beginPath(); ctx.moveTo(-3.8, -5.4); ctx.lineTo(2.4, -5.6); ctx.lineTo(7.0, -3.6); ctx.quadraticCurveTo(12.2, -2.6, 14.8, 0.0); ctx.lineTo(2.2, 0.2); ctx.lineTo(-4.2, 0.4); ctx.closePath();
    var bg = ctx.createLinearGradient(0, -6, 0, 1); bg.addColorStop(0, back ? '#2a3346' : '#566279'); bg.addColorStop(1, back ? '#131926' : '#1d2534');
    fillStroke(ctx, bg, false);
    ctx.strokeStyle = L.trim; ctx.lineWidth = 1.4; ctx.beginPath(); ctx.moveTo(-3.4, -0.4); ctx.lineTo(13.4, -0.6); ctx.stroke();
    ctx.globalAlpha *= 0.6; ctx.strokeStyle = '#dbeafe'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(-3.2, -5.6); ctx.lineTo(2.2, -5.8); ctx.lineTo(6.6, -3.8); ctx.stroke();
    ctx.restore();
  }
  function drawTorso(ctx, rg, L, sk, p, t) {
    var lean = sk.lean, hip = sk.hip, chest = sk.chest;
    var nx = Math.cos(lean), ny = Math.sin(lean);
    function pt(u, off) { return { x: lerp(hip.x, chest.x, u) + nx * off, y: lerp(hip.y, chest.y, u) + ny * off }; }
    var style = L.helm === 'zhouyu' ? 0.86 : (L.helm === 'guanyu' ? 0.92 : 1);
    // ── 옷자락 (허리 아래) ──
    var sway = Math.sin(t * 3.0 + rg.emPhase) * 1.5 + clamp(rg.capeLift, -0.5, 1) * 3.2;
    ctx.save();
    // 뒤 자락
    ctx.beginPath(); ctx.moveTo(pt(0.02, -7.4).x, pt(0.02, -7.4).y); ctx.lineTo(pt(0.02, -1).x, pt(0.02, -1).y);
    ctx.lineTo(hip.x - 3.5 + sway * 0.5, hip.y + 25); ctx.lineTo(hip.x - 13 + sway, hip.y + 21); ctx.closePath();
    fillStroke(ctx, L.clothLo, true, 2);
    // 옆 갑편 (tasset)
    if (L.pauld !== 'robe') {
      ctx.beginPath(); ctx.moveTo(hip.x - 5.6, hip.y + 0.5); ctx.lineTo(hip.x + 2.2, hip.y + 0.5); ctx.lineTo(hip.x + 3.4 + sway * 0.6, hip.y + 17); ctx.lineTo(hip.x - 1.6 + sway * 0.5, hip.y + 20.5); ctx.lineTo(hip.x - 6 + sway * 0.4, hip.y + 16); ctx.closePath();
      var tg = ctx.createLinearGradient(hip.x - 6, hip.y, hip.x + 4, hip.y + 20); tg.addColorStop(0, L.armorHi); tg.addColorStop(0.45, L.armor); tg.addColorStop(1, L.armorLo);
      fillStroke(ctx, tg, true, 2);
      ctx.strokeStyle = L.trim; ctx.lineWidth = 1.3; ctx.beginPath(); ctx.moveTo(hip.x - 5.6 + sway * 0.4, hip.y + 15); ctx.lineTo(hip.x - 1.4 + sway * 0.5, hip.y + 19.2); ctx.lineTo(hip.x + 3 + sway * 0.55, hip.y + 16); ctx.stroke();
    }
    // 앞 옷자락 (robe)
    ctx.beginPath(); ctx.moveTo(hip.x + 0.5, hip.y - 0.5); ctx.lineTo(hip.x + 8.4, hip.y - 0.5); ctx.lineTo(hip.x + 10.8 + sway * 0.9, hip.y + 21.5); ctx.lineTo(hip.x + 3.6 + sway * 0.75, hip.y + 25.5); ctx.closePath();
    var fg = ctx.createLinearGradient(hip.x + 2, hip.y, hip.x + 10, hip.y + 25); fg.addColorStop(0, L.cloth); fg.addColorStop(1, L.clothLo);
    fillStroke(ctx, fg, true, 2);
    ctx.strokeStyle = L.trim; ctx.lineWidth = 1.4; ctx.globalAlpha *= 0.9; ctx.beginPath(); ctx.moveTo(hip.x + 3.8 + sway * 0.75, hip.y + 24.6); ctx.lineTo(hip.x + 10.4 + sway * 0.9, hip.y + 20.8); ctx.stroke();
    ctx.restore();

    // ── 흉갑 본체 ──
    var pts = [pt(0.0, -7.6), pt(0.22, -9.4), pt(0.56, -11.8), pt(0.84, -13.8), pt(1.03, -10.2), pt(1.04, 9.6), pt(0.86, 14.2), pt(0.56, 12.2), pt(0.22, 9.8), pt(0.0, 7.8)];
    traceClosed(ctx, pts);
    var gr = ctx.createLinearGradient(chest.x - 12, chest.y - 13, hip.x + 8, hip.y + 7);
    gr.addColorStop(0, L.armorHi); gr.addColorStop(0.34, L.armor); gr.addColorStop(1, L.armorLo);
    fillStroke(ctx, gr, true, 2.4);
    ctx.save();
    // 판금 단 열 (사슬·찰갑 표현)
    ctx.globalAlpha *= 0.55; ctx.strokeStyle = L.armorLo; ctx.lineWidth = 1.2;
    for (var la = 0; la < 3; la++) {
      var u = 0.26 + la * 0.13;
      var a1 = pt(u, -8 + la * 0.8), a2 = pt(u - 0.02, 0), a3 = pt(u, 8.6 - la * 0.9);
      ctx.beginPath(); ctx.moveTo(a1.x, a1.y); ctx.quadraticCurveTo(a2.x, a2.y + 1.8, a3.x, a3.y); ctx.stroke();
    }
    // 흉판 중심 융기 · 광택
    ctx.globalAlpha = 0.85; ctx.strokeStyle = L.armorHi; ctx.lineWidth = 1.5;
    var r1 = pt(0.48, 0.5), r2 = pt(0.97, 0.5);
    ctx.beginPath(); ctx.moveTo(r1.x, r1.y); ctx.lineTo(r2.x, r2.y); ctx.stroke();
    var sp = pt(0.72, 6.2);
    var sg = ctx.createRadialGradient(sp.x, sp.y, 0.4, sp.x, sp.y, 7.5);
    sg.addColorStop(0, 'rgba(255,255,255,.72)'); sg.addColorStop(0.45, 'rgba(255,255,255,.18)'); sg.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.globalAlpha = 0.9; ctx.fillStyle = sg; ctx.beginPath(); ctx.ellipse(sp.x, sp.y, 4.2, 6.6, lean - 0.15, 0, 6.283); ctx.fill();
    // 왼쪽(달빛) 림라이트
    ctx.globalAlpha = 0.62; ctx.strokeStyle = 'rgba(203,221,255,.85)'; ctx.lineWidth = 1.3;
    traceOpen(ctx, [pt(0.05, -7.6), pt(0.24, -9.6), pt(0.56, -12.0), pt(0.83, -14.0)]); ctx.stroke();
    // 무기 빛 반사(따뜻/차가운 바운스 라이트)
    ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = 0.35 + 0.2 * (p.aura || 0); ctx.strokeStyle = L.wcol; ctx.lineWidth = 2.2; ctx.shadowColor = L.wcol; ctx.shadowBlur = 8;
    traceOpen(ctx, [pt(0.9, 13.6), pt(0.6, 12.2), pt(0.28, 9.8)]); ctx.stroke();
    ctx.restore();
    // ── 허리띠(사시) ──
    var b1 = pt(0.02, -8.0), b2 = pt(0.19, -8.8), b3 = pt(0.19, 10.2), b4 = pt(0.02, 8.0);
    ctx.beginPath(); ctx.moveTo(b1.x, b1.y); ctx.lineTo(b2.x, b2.y); ctx.lineTo(b3.x, b3.y); ctx.lineTo(b4.x, b4.y); ctx.closePath();
    fillStroke(ctx, L.sash, true, 1.9);
    ctx.save(); ctx.globalAlpha *= 0.5; ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(b1.x, b1.y + 1.4); ctx.lineTo(b2.x, b2.y + 1.4); ctx.stroke(); ctx.restore();
    // 띠 버클
    var bk = pt(0.11, 7.2);
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(bk.x, bk.y, 3.4, 0, 6.283); ctx.fill();
    ctx.fillStyle = L.trim; ctx.beginPath(); ctx.arc(bk.x, bk.y, 2.5, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#fff7d6'; ctx.beginPath(); ctx.arc(bk.x - 0.7, bk.y - 0.8, 0.8, 0, 6.283); ctx.fill();
  }

  function drawPauldron(ctx, L, cx, cy, sc, front, t) {
    ctx.save(); ctx.translate(cx, cy); ctx.scale(sc, sc); ctx.rotate(-0.2);
    if (L.pauld === 'robe') {
      ctx.beginPath(); ctx.moveTo(-8.6, 0.4); ctx.quadraticCurveTo(-6.4, -7.6, 1.4, -8.0); ctx.quadraticCurveTo(8.6, -7.2, 9.8, -0.6); ctx.quadraticCurveTo(6.4, 4.8, 0.4, 4.4); ctx.quadraticCurveTo(-5.4, 4.8, -8.6, 0.4); ctx.closePath();
      var rgd = ctx.createLinearGradient(-8, -7, 7, 5); rgd.addColorStop(0, L.armorHi); rgd.addColorStop(0.55, L.cloth); rgd.addColorStop(1, L.clothLo);
      fillStroke(ctx, rgd, true, 2.0);
      ctx.strokeStyle = L.trim; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(-7.4, 1.6); ctx.quadraticCurveTo(-1, 5.8, 8.2, 0.6); ctx.stroke();
      ctx.restore(); return;
    }
    if (L.pauld === 'spiked' || L.pauld === 'royal') {
      for (var i = 0; i < 3; i++) {
        var bx = -7 + i * 5.6, tipY = -15.6 - (i % 2) * 4.2, tipX = bx - 2.8;
        ctx.beginPath(); ctx.moveTo(bx - 1.6, -3.2); ctx.lineTo(tipX, tipY); ctx.lineTo(bx + 4.2, -5.0); ctx.closePath();
        fillStroke(ctx, L.pauld === 'royal' ? L.trim : L.armorLo, true, 1.8);
      }
    }
    ctx.beginPath(); ctx.moveTo(-7.8, 1.6); ctx.lineTo(-1, 4.6); ctx.lineTo(8.4, 2.2); ctx.lineTo(8.2, 6.6); ctx.lineTo(1.6, 9.0); ctx.lineTo(-6.2, 6.4); ctx.closePath();
    var lg = ctx.createLinearGradient(-7, 1, 7, 8); lg.addColorStop(0, L.armor); lg.addColorStop(1, L.armorLo);
    fillStroke(ctx, lg, true, 2.1);
    ctx.beginPath(); ctx.moveTo(-9.2, 0.8); ctx.quadraticCurveTo(-8.8, -6.6, -1.2, -8.6); ctx.quadraticCurveTo(6.6, -8.4, 9.8, -1.6); ctx.quadraticCurveTo(6.2, 2.6, 0.4, 2.0); ctx.quadraticCurveTo(-5.6, 2.8, -9.2, 0.8); ctx.closePath();
    var pg = ctx.createLinearGradient(-8, -8, 7, 4); pg.addColorStop(0, L.armorHi); pg.addColorStop(0.42, L.armor); pg.addColorStop(1, L.armorLo);
    fillStroke(ctx, pg, true, 2.2);
    ctx.strokeStyle = L.trim; ctx.lineWidth = 1.4; ctx.beginPath(); ctx.moveTo(-8.2, 0.2); ctx.quadraticCurveTo(-1, 3.0, 8.6, -1.0); ctx.stroke();
    ctx.globalAlpha *= 0.65; ctx.fillStyle = '#ffffff'; ctx.beginPath(); ctx.ellipse(-2.6, -4.4, 3.4, 1.3, -0.35, 0, 6.283); ctx.fill();
    ctx.restore();
  }
  function helmDome(ctx, L, r, flat) {
    ctx.beginPath();
    ctx.moveTo(-r * 1.12, -0.6);
    ctx.bezierCurveTo(-r * 1.14, -r * (flat ? 0.78 : 0.95), -r * 0.35, -r * (flat ? 1.15 : 1.4), r * 0.18, -r * (flat ? 1.12 : 1.34));
    ctx.bezierCurveTo(r * 0.84, -r * (flat ? 1.05 : 1.28), r * 1.08, -r * 0.6, r * 1.0, -0.9);
    ctx.lineTo(r * 0.45, -2.1); ctx.lineTo(-r * 0.35, -1.1); ctx.closePath();
    var g = ctx.createLinearGradient(-r, -r * 1.3, r * 0.8, 0.4);
    g.addColorStop(0, L.armorHi); g.addColorStop(0.45, L.armor); g.addColorStop(1, L.armorLo);
    fillStroke(ctx, g, true, 2.2);
  }
  function browBand(ctx, L, r, h) {
    ctx.beginPath(); ctx.moveTo(-r * 1.12, -2.9); ctx.quadraticCurveTo(0, -3.9, r * 1.04, -2.5); ctx.lineTo(r * 1.04, -0.9 - (h || 0)); ctx.quadraticCurveTo(0, -2.2, -r * 1.12, -1.2); ctx.closePath();
    fillStroke(ctx, L.trim, true, 1.6);
  }
  function noseGuard(ctx, L, r) {
    ctx.beginPath(); ctx.moveTo(r * 0.46, -2.6); ctx.lineTo(r * 0.66, -2.2); ctx.lineTo(r * 0.7, 5.2); ctx.lineTo(r * 0.5, 5.8); ctx.closePath();
    fillStroke(ctx, L.trim, true, 1.4);
  }
  function plumeStd(ctx, L, rg, t, len) {
    var lag = rg.plumeLag * 0.5 + Math.sin(t * 2.2 + rg.emPhase) * 0.06;
    var p0 = { x: 0.6, y: -11.2 }, c1 = { x: -4 - lag * 6, y: -11 - len * 0.62 }, p1 = { x: -len * 0.92 - lag * 12, y: -11 - len * 0.38 + Math.sin(t * 2.5 + rg.emPhase) * 2.2 };
    ctx.save(); ctx.lineCap = 'round';
    ctx.strokeStyle = INK; ctx.lineWidth = 4.6; ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.quadraticCurveTo(c1.x, c1.y, p1.x, p1.y); ctx.stroke();
    ctx.strokeStyle = L.plume; ctx.lineWidth = 2.8; ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.quadraticCurveTo(c1.x, c1.y, p1.x, p1.y); ctx.stroke();
    ctx.strokeStyle = L.plume2; ctx.lineWidth = 1.1; ctx.beginPath(); ctx.moveTo(p0.x - 0.5, p0.y - 0.8); ctx.quadraticCurveTo(c1.x, c1.y - 0.8, p1.x + 1, p1.y); ctx.stroke();
    ctx.restore();
    // 금 장식 구슬
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(0.2, -11.6, 2.6, 0, 6.283); ctx.fill();
    ctx.fillStyle = L.trim; ctx.beginPath(); ctx.arc(0.2, -11.6, 1.7, 0, 6.283); ctx.fill();
  }
  function drawBeard(ctx, L, rg, t, kind) {
    ctx.save();
    var sw = rg.plumeLag * 0.6 + Math.sin(t * 2.0 + rg.emPhase) * 0.05;
    if (kind === 'long') {
      // 관우 — 가슴까지 흐르는 긴 수염
      var pts = [{ x: 4.6, y: 6.2 }];
      var x0 = 4.6, y0 = 6.2;
      for (var i = 1; i <= 5; i++) {
        var u = i / 5;
        x0 += (i === 1 ? 2.4 : 0.6 + sw * 2.2 * u);
        y0 += 9.6 - u * 1.4;
        pts.push({ x: x0, y: y0 });
      }
      var wd = [3.4, 4.4, 4.2, 3.6, 2.4, 0.6];
      ctx.beginPath();
      ctx.moveTo(pts[0].x - 3.4, pts[0].y);
      for (var a = 1; a <= 5; a++) { ctx.lineTo(pts[a].x - wd[a], pts[a].y); }
      for (var b = 5; b >= 0; b--) { ctx.lineTo(pts[b].x + wd[b] + 1.6, pts[b].y); }
      ctx.closePath();
      var bg = ctx.createLinearGradient(0, 6, 6, 54); bg.addColorStop(0, '#1e2634'); bg.addColorStop(1, '#070a10');
      fillStroke(ctx, bg, true, 1.7);
      ctx.globalAlpha = 0.5; ctx.strokeStyle = '#7d8aa3'; ctx.lineWidth = 0.9;
      ctx.beginPath(); ctx.moveTo(pts[1].x, pts[1].y); ctx.lineTo(pts[4].x - 0.8, pts[4].y); ctx.stroke();
    } else if (kind === 'wild') {
      // 장비 — 푸른 흑염 같은 부챗수염
      for (var k = -1; k <= 1; k++) {
        ctx.beginPath(); ctx.moveTo(2.5 + k * 2.5, 4.8);
        ctx.quadraticCurveTo(7 + k * 4 - sw * 5, 11, 3.4 + k * 5.2 + sw * 6, 16.5 + (k === 0 ? 2.5 : 0));
        ctx.quadraticCurveTo(4.5 + k * 2.5, 9.5, 6.6 + k * 2.2, 4.4); ctx.closePath();
        fillStroke(ctx, '#0b0d13', true, 1.5);
      }
    } else if (kind === 'goatee') {
      ctx.beginPath(); ctx.moveTo(4.4, 6.2); ctx.quadraticCurveTo(7.4 + sw * 1.6, 9, 5.4 + sw * 2.4, 13.6); ctx.quadraticCurveTo(4.2, 9.4, 2.8, 6.4); ctx.closePath();
      fillStroke(ctx, '#0d1018', true, 1.4);
    }
    ctx.restore();
  }
  function drawHead(ctx, rg, L, sk, p, t, now) {
    ctx.save();
    ctx.translate(sk.head.x, sk.head.y); ctx.rotate(sk.tilt);
    var r = 8.0;
    // 머리카락(뒤통수)
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(-2.6, -0.8, r + 1.4, 0, 6.283); ctx.fill();
    ctx.fillStyle = L.hair; ctx.beginPath(); ctx.arc(-2.4, -0.7, r + 0.6, 0, 6.283); ctx.fill();
    if (L.helm === 'zhouyu') {
      // 주유 — 어깨로 흐르는 긴 흑발
      ctx.save(); ctx.lineCap = 'round';
      ctx.strokeStyle = INK; ctx.lineWidth = 7.6; ctx.beginPath(); ctx.moveTo(-6, 0); ctx.quadraticCurveTo(-12 - rg.plumeLag * 4, 8, -12 + Math.sin(t * 2 + rg.emPhase) * 1.6, 22); ctx.stroke();
      ctx.strokeStyle = L.hair; ctx.lineWidth = 5.2; ctx.beginPath(); ctx.moveTo(-6, 0); ctx.quadraticCurveTo(-12 - rg.plumeLag * 4, 8, -12 + Math.sin(t * 2 + rg.emPhase) * 1.6, 22); ctx.stroke();
      ctx.strokeStyle = 'rgba(148,163,184,.4)'; ctx.lineWidth = 1.1; ctx.beginPath(); ctx.moveTo(-7.4, 1); ctx.quadraticCurveTo(-12.6, 8, -12.6, 20); ctx.stroke();
      ctx.restore();
    }
    // 머리통
    var fg = ctx.createRadialGradient(-1.6, -3.2, 1, 0.6, 0.6, 10);
    fg.addColorStop(0, '#ffe6c9'); fg.addColorStop(0.55, L.skin); fg.addColorStop(1, L.skinLo);
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(0.6, 0.7, r + 1.0, 0, 6.283); ctx.fill();
    ctx.fillStyle = fg; ctx.beginPath(); ctx.arc(0.6, 0.7, r, 0, 6.283); ctx.fill();
    // 귀
    ctx.fillStyle = L.skinLo; ctx.beginPath(); ctx.ellipse(-0.8, 1.2, 1.6, 2.4, 0.1, 0, 6.283); ctx.fill();
    // 눈 · 눈썹 (부릅뜬 매서운 눈매)
    ctx.fillStyle = '#0a0d16'; ctx.beginPath(); ctx.moveTo(2.2, -0.9); ctx.quadraticCurveTo(4.9, -2.7, 7.4, -1.2); ctx.quadraticCurveTo(5.2, 0.9, 2.7, 0.2); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#e0f2fe'; ctx.beginPath(); ctx.arc(5.3, -1.1, 0.78, 0, 6.283); ctx.fill();
    ctx.strokeStyle = L.hair; ctx.lineWidth = 1.8; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(1.7, -3.4); ctx.lineTo(7.6, -2.4); ctx.stroke();
    // 코 · 입
    ctx.strokeStyle = L.skinLo; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(7.6, -0.4); ctx.quadraticCurveTo(9.2, 1.6, 7.6, 2.5); ctx.stroke();
    ctx.strokeStyle = '#5b2a1e'; ctx.lineWidth = 1.3; ctx.beginPath(); ctx.moveTo(4.4, 4.6); ctx.lineTo(6.8, 4.3); ctx.stroke();
    // 턱 수염
    if (L.beard) { drawBeard(ctx, L, rg, t, L.beard); }

    // ── 투구 ──
    if (L.helm === 'lubu') {
      // 여포 — 흑금 투구 + 황금 뿔 + 화려한 면류식 관 + 쌍 치미(꿩꼬리)
      drawLubuPlumes(ctx, L, rg, t);
      helmDome(ctx, L, r, true);
      browBand(ctx, L, r, 0.3);
      noseGuard(ctx, L, r);
      // 황금 뿔 2개
      ctx.fillStyle = L.trim; ctx.strokeStyle = INK; ctx.lineWidth = 1.8;
      ctx.beginPath(); ctx.moveTo(2.6, -8.6); ctx.quadraticCurveTo(9.6, -14.5, 10.6, -22); ctx.quadraticCurveTo(7.4, -16, 0.8, -10.4); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.8);
      ctx.beginPath(); ctx.moveTo(-3.4, -9.4); ctx.quadraticCurveTo(-8.8, -16, -7.6, -22.6); ctx.quadraticCurveTo(-4.6, -16, 1.4, -10.8); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.8);
      // 관(왕관) 삼지 장식
      ctx.beginPath(); ctx.moveTo(-4.4, -10.8); ctx.lineTo(-5.4, -17.4); ctx.lineTo(-1.4, -13.4); ctx.lineTo(0.2, -19.6); ctx.lineTo(1.8, -13.4); ctx.lineTo(5.6, -17.2); ctx.lineTo(4.4, -10.8); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.7);
      ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(0.2, -14.4, 1.2, 0, 6.283); ctx.fill();
    } else if (L.helm === 'guanyu') {
      // 관우 — 녹색 두건 + 금 봉황 문양 + 옥색 갓끈
      ctx.beginPath(); ctx.moveTo(-9.8, -1.2); ctx.bezierCurveTo(-10.4, -10.6, -2.4, -13.4, 3.4, -11.4); ctx.bezierCurveTo(8.6, -9.8, 9.8, -5, 8.6, -1.4); ctx.quadraticCurveTo(0, -4.4, -9.8, -1.2); ctx.closePath();
      var gg = ctx.createLinearGradient(-9, -12, 7, 0); gg.addColorStop(0, '#3fbf82'); gg.addColorStop(0.5, L.cloth); gg.addColorStop(1, L.clothLo);
      fillStroke(ctx, gg, true, 2.2);
      ctx.strokeStyle = 'rgba(187,247,208,.5)'; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(-7.8, -6.4); ctx.quadraticCurveTo(-2, -10.8, 4.6, -8.6); ctx.stroke();
      // 두건 매듭 꼬리 (뒤로 펄럭)
      var lag = rg.plumeLag * 0.6 + Math.sin(t * 3 + rg.emPhase) * 0.08;
      ctx.save(); ctx.lineCap = 'round';
      for (var k = 0; k < 2; k++) {
        ctx.strokeStyle = INK; ctx.lineWidth = 4.2; ctx.beginPath(); ctx.moveTo(-8.6, -3.2); ctx.quadraticCurveTo(-15.5, -1.5 + k * 2.6, -21 - lag * 5, 2.5 + k * 4.2 + lag * 7); ctx.stroke();
        ctx.strokeStyle = k === 0 ? L.cloth : L.clothLo; ctx.lineWidth = 2.6; ctx.beginPath(); ctx.moveTo(-8.6, -3.2); ctx.quadraticCurveTo(-15.5, -1.5 + k * 2.6, -21 - lag * 5, 2.5 + k * 4.2 + lag * 7); ctx.stroke();
      }
      ctx.restore();
      // 금 봉황 이마 장식
      ctx.beginPath(); ctx.moveTo(0.4, -9.8); ctx.lineTo(2.4, -14.8); ctx.lineTo(4.4, -10.8); ctx.lineTo(6.6, -13.2); ctx.lineTo(6.2, -8.4); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.5);
      ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(3.6, -9.8, 1.1, 0, 6.283); ctx.fill();
      // 이마 띠
      ctx.strokeStyle = L.trim; ctx.lineWidth = 1.7; ctx.beginPath(); ctx.moveTo(-9.4, -2.2); ctx.quadraticCurveTo(0, -5.2, 8.4, -2.4); ctx.stroke();
    } else if (L.helm === 'zhangfei') {
      // 장비 — 흑철 투구 + 거친 갈기 볏 + 어깨 가시
      var tuft = [];
      for (var s = 0; s < 9; s++) {
        var u = s / 8;
        var ang = -2.55 + u * 1.75;  // 위-뒤로 퍼지는 각도
        var len = 15 + (s % 2) * 6 + Math.sin(t * 4 + s) * 1.2;
        tuft.push({ bx: -2 + u * 5, by: -9.4 + u * 1.0, tx: -2 + u * 5 + Math.cos(ang) * len - rg.plumeLag * 4, ty: -9.4 + u * 1.0 + Math.sin(ang) * len });
      }
      for (var q = 0; q < tuft.length; q++) {
        var tf = tuft[q];
        ctx.strokeStyle = INK; ctx.lineWidth = 5.2; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(tf.bx, tf.by); ctx.quadraticCurveTo((tf.bx + tf.tx) / 2 + 2, (tf.by + tf.ty) / 2, tf.tx, tf.ty); ctx.stroke();
      }
      for (var q2 = 0; q2 < tuft.length; q2++) {
        var tf2 = tuft[q2];
        ctx.strokeStyle = q2 % 2 ? '#1c1f2a' : '#2f3342'; ctx.lineWidth = 3.0;
        ctx.beginPath(); ctx.moveTo(tf2.bx, tf2.by); ctx.quadraticCurveTo((tf2.bx + tf2.tx) / 2 + 2, (tf2.by + tf2.ty) / 2, tf2.tx, tf2.ty); ctx.stroke();
      }
      helmDome(ctx, L, r, true);
      browBand(ctx, L, r, 0.2);
      noseGuard(ctx, L, r);
      // 이마 철판 + 청동 문장
      ctx.beginPath(); ctx.moveTo(-2.4, -10.2); ctx.lineTo(0.4, -14.2); ctx.lineTo(3.2, -10.2); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.6);
      // 볼 장식(호랑이 수염 같은 철편)
      ctx.fillStyle = L.armorLo; ctx.strokeStyle = INK; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(2.6, 2.2); ctx.lineTo(7.4, 3.2); ctx.lineTo(3.2, 6.6); ctx.closePath(); fillStroke(ctx, L.armorLo, true, 1.5);
    } else if (L.helm === 'zhaoyun') {
      // 조운 — 백은룡 투구 + 은빛 뿔 + 흰 깃털
      var lag = rg.plumeLag * 0.55 + Math.sin(t * 2.4 + rg.emPhase) * 0.06;
      var p0 = { x: -0.4, y: -11.4 };
      var c1 = { x: -6 - lag * 6, y: -24 }, p1 = { x: -20 - lag * 13, y: -17 + Math.sin(t * 2.8 + rg.emPhase) * 2 };
      ctx.save(); ctx.lineCap = 'round';
      ctx.strokeStyle = INK; ctx.lineWidth = 5.4; ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.quadraticCurveTo(c1.x, c1.y, p1.x, p1.y); ctx.stroke();
      ctx.strokeStyle = L.plume; ctx.lineWidth = 3.5; ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.quadraticCurveTo(c1.x, c1.y, p1.x, p1.y); ctx.stroke();
      ctx.strokeStyle = '#93c5fd'; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(p0.x, p0.y - 1); ctx.quadraticCurveTo(c1.x, c1.y - 1, p1.x + 1, p1.y); ctx.stroke();
      ctx.restore();
      helmDome(ctx, L, r, false);
      browBand(ctx, L, r, 0.2);
      noseGuard(ctx, L, r);
      // 은빛 용 뿔 (뒤로 휘어짐)
      ctx.beginPath(); ctx.moveTo(1.4, -10.8); ctx.quadraticCurveTo(8.4, -16.8, 2.6, -20.4); ctx.quadraticCurveTo(6.0, -15.4, -1.6, -11.6); ctx.closePath(); fillStroke(ctx, '#e2e8f0', true, 1.7);
      // 이마 보석
      ctx.fillStyle = '#3b82f6'; ctx.beginPath(); ctx.moveTo(0.4, -9.4); ctx.lineTo(2.2, -7.2); ctx.lineTo(0.4, -5.0); ctx.lineTo(-1.4, -7.2); ctx.closePath(); ctx.fill();
    } else if (L.helm === 'caocao') {
      // 조조 — 위왕 흑금관 + 면류(구슬 줄)
      helmDome(ctx, L, r, true);
      browBand(ctx, L, r, 0.2);
      noseGuard(ctx, L, r);
      // 관판(평평한 면류관 판)
      ctx.save(); ctx.translate(0.8, -13.4); ctx.rotate(-0.1);
      ctx.beginPath(); ctx.rect(-11.5, -2.2, 23, 4.0);
      var cg = ctx.createLinearGradient(0, -2.4, 0, 2); cg.addColorStop(0, '#2b2f4a'); cg.addColorStop(1, '#0a0c18');
      fillStroke(ctx, cg, true, 1.9);
      ctx.strokeStyle = L.trim; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(-11, -1.6); ctx.lineTo(11, -1.6); ctx.stroke();
      // 앞뒤 구슬 줄 (면류)
      for (var k = 0; k < 3; k++) {
        var bx = 6.4 + k * 2.4, wob = Math.sin(t * 2.6 + k + rg.emPhase) * 0.8;
        ctx.strokeStyle = 'rgba(251,191,36,.8)'; ctx.lineWidth = 0.9; ctx.beginPath(); ctx.moveTo(bx, 1.8); ctx.lineTo(bx + wob, 6.4 + k * 0.5); ctx.stroke();
        ctx.fillStyle = '#fde68a'; ctx.beginPath(); ctx.arc(bx + wob, 7.2 + k * 0.5, 0.95, 0, 6.283); ctx.fill();
        ctx.fillStyle = '#f97316'; ctx.beginPath(); ctx.arc(bx + wob, 9.2 + k * 0.5, 0.85, 0, 6.283); ctx.fill();
      }
      ctx.restore();
      // 금 관 장식
      ctx.beginPath(); ctx.moveTo(-3.4, -10.4); ctx.lineTo(0.2, -15.2); ctx.lineTo(3.6, -10.4); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.6);
    } else if (L.helm === 'sunquan') {
      // 손권 — 동오 적금 투구 + 해 일출 장식 + 적금 깃
      plumeStd(ctx, L, rg, t, 24);
      helmDome(ctx, L, r, false);
      browBand(ctx, L, r, 0.25);
      noseGuard(ctx, L, r);
      // 해 장식 (반원 + 광선)
      ctx.save(); ctx.translate(1.2, -10.4);
      ctx.beginPath(); ctx.arc(0, 0, 4.4, Math.PI, 0); ctx.closePath(); fillStroke(ctx, L.trim, true, 1.6);
      for (var k = -2; k <= 2; k++) {
        var ang = -Math.PI / 2 + k * 0.5;
        ctx.strokeStyle = L.trim; ctx.lineWidth = 1.6; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(Math.cos(ang) * 5.6, Math.sin(ang) * 5.6); ctx.lineTo(Math.cos(ang) * 8.6, Math.sin(ang) * 8.6); ctx.stroke();
      }
      ctx.restore();
    } else if (L.helm === 'zhouyu') {
      // 주유 — 금관(머리띠) + 옥비녀
      ctx.strokeStyle = INK; ctx.lineWidth = 3.8; ctx.beginPath(); ctx.moveTo(-9, -2.6); ctx.quadraticCurveTo(0, -6.4, 8.6, -2.8); ctx.stroke();
      ctx.strokeStyle = L.trim; ctx.lineWidth = 2.2; ctx.beginPath(); ctx.moveTo(-9, -2.6); ctx.quadraticCurveTo(0, -6.4, 8.6, -2.8); ctx.stroke();
      ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(1.6, -4.6, 1.5, 0, 6.283); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(1.2, -5.1, 0.5, 0, 6.283); ctx.fill();
      ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1.3; ctx.beginPath(); ctx.moveTo(-3.6, -7.4); ctx.lineTo(-11.4, -9.6); ctx.stroke();
    } else if (L.helm === 'wanderer') {
      // 무명 도객 — 삿갓 + 머리띠 꼬리
      var lag = rg.plumeLag * 0.5 + Math.sin(t * 3.2 + rg.emPhase) * 0.1;
      ctx.save(); ctx.lineCap = 'round';
      for (var k = 0; k < 2; k++) {
        ctx.strokeStyle = INK; ctx.lineWidth = 3.6; ctx.beginPath(); ctx.moveTo(-7.6, 0.6); ctx.quadraticCurveTo(-14, 3 + k * 3, -19 - lag * 5, 6 + k * 3.6 + lag * 6); ctx.stroke();
        ctx.strokeStyle = k ? L.sash : L.capeHi; ctx.lineWidth = 2.1; ctx.beginPath(); ctx.moveTo(-7.6, 0.6); ctx.quadraticCurveTo(-14, 3 + k * 3, -19 - lag * 5, 6 + k * 3.6 + lag * 6); ctx.stroke();
      }
      ctx.restore();
      // 삿갓 (원뿔형 대나무 갓)
      ctx.beginPath(); ctx.moveTo(-19.5, -2.4); ctx.quadraticCurveTo(-8, -19.6, 1.2, -18.6); ctx.quadraticCurveTo(10.4, -17.2, 19.8, -2.8); ctx.quadraticCurveTo(0, -6.6, -19.5, -2.4); ctx.closePath();
      var hg = ctx.createLinearGradient(-14, -16, 8, -1); hg.addColorStop(0, '#6b7890'); hg.addColorStop(0.5, '#3a4559'); hg.addColorStop(1, '#1a2130');
      fillStroke(ctx, hg, true, 2.2);
      ctx.strokeStyle = 'rgba(203,213,225,.45)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(-13, -5.2); ctx.quadraticCurveTo(0, -12.6, 13, -5.4); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-7, -7.6); ctx.quadraticCurveTo(0.6, -15.4, 8.2, -7.8); ctx.stroke();
      ctx.strokeStyle = 'rgba(226,232,240,.65)'; ctx.lineWidth = 1.3; ctx.beginPath(); ctx.moveTo(-19, -3.0); ctx.quadraticCurveTo(-8, -19.4, 1.2, -18.4); ctx.stroke();
    } else {
      // 기본 팔각 철투구 + 갈기 깃
      plumeStd(ctx, L, rg, t, 24);
      helmDome(ctx, L, r, false);
      browBand(ctx, L, r, 0.2);
      noseGuard(ctx, L, r);
      ctx.fillStyle = L.armorLo; ctx.strokeStyle = INK; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(2.2, 1.6); ctx.lineTo(7.2, 2.4); ctx.lineTo(2.6, 6.2); ctx.closePath(); fillStroke(ctx, L.armorLo, true, 1.5);
    }
    ctx.restore();
  }
  function drawLubuPlumes(ctx, L, rg, t) {
    // 여포 — 쌍 치미 (꿩꼬리 두 자루)
    for (var k = 0; k < 2; k++) {
      var lag = rg.plumeLag * (k === 0 ? 0.7 : 0.5) + Math.sin(t * 2.4 + k * 1.4 + rg.emPhase) * 0.07;
      var base = { x: -2.6 - k * 1.6, y: -10.8 - k * 0.8 };
      var a0 = -2.0 - k * 0.1 - lag * 0.35;
      var L1 = k === 0 ? 26 : 23, L2 = k === 0 ? 26 : 22;
      var p1 = { x: base.x + Math.cos(a0) * L1, y: base.y + Math.sin(a0) * L1 };
      var a1 = -1.62 - k * 0.12 - lag * 0.6 + Math.sin(t * 2.9 + k * 2 + rg.emPhase) * 0.07;
      var p2 = { x: p1.x + Math.cos(a1) * L2, y: p1.y + Math.sin(a1) * L2 };
      var cx = p1.x + Math.cos(a1 + 0.5) * L2 * 0.4, cy = p1.y + Math.sin(a1 + 0.5) * L2 * 0.4;
      ctx.save(); ctx.lineCap = 'round';
      ctx.strokeStyle = INK; ctx.lineWidth = 5.4; ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.quadraticCurveTo(cx, cy, p2.x, p2.y); ctx.stroke();
      var fg = ctx.createLinearGradient(base.x, base.y, p2.x, p2.y);
      fg.addColorStop(0, '#6a1a10'); fg.addColorStop(0.3, L.plume); fg.addColorStop(0.72, '#ffe08a'); fg.addColorStop(1, '#ff9a3c');
      ctx.strokeStyle = fg; ctx.lineWidth = 3.3; ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.quadraticCurveTo(cx, cy, p2.x, p2.y); ctx.stroke();
      // 깃 줄무늬
      ctx.strokeStyle = 'rgba(90,20,10,.75)'; ctx.lineWidth = 1.1;
      for (var s = 1; s <= 4; s++) {
        var u = s / 5;
        var qx = (1 - u) * (1 - u) * base.x + 2 * (1 - u) * u * cx + u * u * p2.x;
        var qy = (1 - u) * (1 - u) * base.y + 2 * (1 - u) * u * cy + u * u * p2.y;
        ctx.beginPath(); ctx.moveTo(qx - 1.6, qy - 1.2); ctx.lineTo(qx + 1.6, qy + 1.2); ctx.stroke();
      }
      ctx.fillStyle = '#ffca6a'; ctx.beginPath(); ctx.arc(p2.x, p2.y, 1.9, 0, 6.283); ctx.fill();
      ctx.restore();
    }
  }

  /* ── 병기 드로잉 (5종 · 2티어 · 강화 오라) ── */
  function bandPath(ctx, pts, hw) {
    var n = pts.length, up = [], dn = [];
    for (var i = 0; i < n; i++) {
      var a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
      var dx = b.x - a.x, dy = b.y - a.y, dl = Math.sqrt(dx * dx + dy * dy) || 1;
      var nx = -dy / dl, ny = dx / dl;
      up.push({ x: pts[i].x + nx * hw[i], y: pts[i].y + ny * hw[i] });
      dn.push({ x: pts[i].x - nx * hw[i], y: pts[i].y - ny * hw[i] });
    }
    ctx.beginPath(); ctx.moveTo(up[0].x, up[0].y);
    for (var j = 1; j < n; j++) { ctx.lineTo(up[j].x, up[j].y); }
    for (var k = n - 1; k >= 0; k--) { ctx.lineTo(dn[k].x, dn[k].y); }
    ctx.closePath();
  }
  function shaftBand(ctx, L, x, w) {
    ctx.fillStyle = INK; ctx.fillRect(x - 2.4, -3.5, 4.8, 7);
    ctx.fillStyle = L.trim; ctx.fillRect(x - 1.5, -2.7, 3, 5.4);
    ctx.fillStyle = 'rgba(255,255,255,.5)'; ctx.fillRect(x - 1.3, -2.4, 0.9, 4.4);
  }
  function drawWeaponShaft(ctx, L, endX, hi, mid) {
    var sg = ctx.createLinearGradient(0, -3.2, 0, 3.2);
    sg.addColorStop(0, hi); sg.addColorStop(0.5, mid); sg.addColorStop(1, '#0e0908');
    ctx.lineCap = 'round';
    ctx.strokeStyle = INK; ctx.lineWidth = 5.6; ctx.beginPath(); ctx.moveTo(-17, 0); ctx.lineTo(endX, 0); ctx.stroke();
    ctx.strokeStyle = sg; ctx.lineWidth = 3.5; ctx.beginPath(); ctx.moveTo(-17, 0); ctx.lineTo(endX, 0); ctx.stroke();
    ctx.strokeStyle = 'rgba(226,232,240,.35)'; ctx.lineWidth = 0.9; ctx.beginPath(); ctx.moveTo(-14, -1.2); ctx.lineTo(endX - 3, -1.2); ctx.stroke();
    // 자루 끝 장식
    ctx.fillStyle = INK; ctx.beginPath(); ctx.moveTo(-16, -3.2); ctx.lineTo(-22.5, 0); ctx.lineTo(-16, 3.2); ctx.closePath(); ctx.fill();
    ctx.fillStyle = L.trim; ctx.beginPath(); ctx.moveTo(-16.4, -1.9); ctx.lineTo(-20.6, 0); ctx.lineTo(-16.4, 1.9); ctx.closePath(); ctx.fill();
    shaftBand(ctx, L, -7, 1.0);
    shaftBand(ctx, L, 16, 1.0);
  }
  function t2Collar(ctx, L, x, gemCol) {
    // 2티어 신병기 — 화려한 황금 접시 + 보석
    ctx.save();
    ctx.beginPath(); ctx.moveTo(x - 7, -4.0); ctx.lineTo(x - 2.2, -5.4); ctx.lineTo(x - 0.6, -2.4); ctx.lineTo(x + 1.4, -5.0); ctx.lineTo(x + 4.6, -3.4); ctx.lineTo(x + 3.4, 0); ctx.lineTo(x + 4.6, 3.4); ctx.lineTo(x + 1.4, 5.0); ctx.lineTo(x - 0.6, 2.4); ctx.lineTo(x - 2.2, 5.4); ctx.lineTo(x - 7, 4.0); ctx.closePath();
    var cg = ctx.createLinearGradient(x - 6, -5, x + 4, 5); cg.addColorStop(0, '#fff4c2'); cg.addColorStop(0.5, '#f5c542'); cg.addColorStop(1, '#8a5a12');
    fillStroke(ctx, cg, true, 1.7);
    ctx.fillStyle = gemCol || '#ef4444'; ctx.beginPath(); ctx.arc(x - 1.6, 0, 1.6, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(x - 2.1, -0.6, 0.6, 0, 6.283); ctx.fill();
    ctx.restore();
  }
  function edgeStroke(ctx, L, pathFn, baseW, colOverride) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    var col = colOverride || L.wcol;
    ctx.strokeStyle = hexA(col, 0.85); ctx.lineWidth = baseW + (L.isT2 ? 0.5 : 0); ctx.shadowColor = col; ctx.shadowBlur = 5 + (L.isT2 ? 3 : 0) + L.enh * 0.18;
    pathFn(ctx); ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,.85)'; ctx.lineWidth = baseW * 0.4; ctx.shadowBlur = 0;
    pathFn(ctx); ctx.stroke();
    ctx.restore();
  }
  function drawTassel(ctx, sk, x, t, rg, col, len) {
    ctx.save(); ctx.translate(x, 0);
    ctx.rotate(1.32 - sk.wa + Math.sin(t * 5.5 + rg.emPhase) * 0.12 + rg.tassel * 0.55);
    ctx.lineCap = 'round';
    for (var i = 0; i < 5; i++) {
      var sw = Math.sin(t * 7 + i * 1.3) * 1.8;
      ctx.strokeStyle = INK; ctx.lineWidth = 2.6; ctx.beginPath(); ctx.moveTo(0, (i - 2) * 0.9); ctx.quadraticCurveTo(len * 0.55, (i - 2) * 1.2 + sw, len, (i - 2) * 2.2 + sw); ctx.stroke();
      ctx.strokeStyle = i % 2 ? col : '#b91c1c'; ctx.lineWidth = 1.35; ctx.beginPath(); ctx.moveTo(0, (i - 2) * 0.9); ctx.quadraticCurveTo(len * 0.55, (i - 2) * 1.2 + sw, len, (i - 2) * 2.2 + sw); ctx.stroke();
    }
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(0, 0, 2.8, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#f5c542'; ctx.beginPath(); ctx.arc(0, 0, 1.9, 0, 6.283); ctx.fill();
    ctx.restore();
  }
  function drawGuandaoBlade(ctx, L, sk, rg, t, now) {
    // 청룡언월도 — 넓은 용의 칼날 + 용머리 접시
    ctx.beginPath();
    ctx.moveTo(55, -3.4); ctx.lineTo(84, -4.4);
    ctx.quadraticCurveTo(97, -3.8, 103.5, 5.4);
    ctx.quadraticCurveTo(92, 9.0, 80, 8.4);
    ctx.quadraticCurveTo(66, 7.6, 56.5, 4.0);
    ctx.closePath();
    var bg = ctx.createLinearGradient(58, -5, 72, 9);
    bg.addColorStop(0, '#f8fafc'); bg.addColorStop(0.35, '#cbd5e1'); bg.addColorStop(0.72, '#64748b'); bg.addColorStop(1, '#2f3c52');
    fillStroke(ctx, bg, true, 2.1);
    // 칼등 작은 고리(용 꼬리)
    ctx.beginPath(); ctx.moveTo(82, -4.4); ctx.lineTo(91.5, -9.2); ctx.lineTo(89.5, -3.9); ctx.closePath(); fillStroke(ctx, '#94a3b8', true, 1.6);
    // 칼홈
    ctx.save(); ctx.globalAlpha *= 0.55; ctx.strokeStyle = '#3f4c63'; ctx.lineWidth = 1.1; ctx.beginPath(); ctx.moveTo(60, -0.4); ctx.quadraticCurveTo(78, -1.5, 95, 1.3); ctx.stroke(); ctx.restore();
    edgeStroke(ctx, L, function (c) { c.beginPath(); c.moveTo(56.5, 4.0); c.quadraticCurveTo(66, 7.8, 80, 8.5); c.quadraticCurveTo(92, 9.0, 103.5, 5.4); }, 2.2);
    // 용머리 접시
    ctx.beginPath();
    ctx.moveTo(50.5, -4.8); ctx.lineTo(56, -6.8); ctx.lineTo(63, -4.6); ctx.lineTo(67.6, -2.0); ctx.lineTo(63.2, -0.2); ctx.lineTo(67.6, 3.2); ctx.lineTo(61.5, 5.6); ctx.lineTo(54.5, 5.0); ctx.lineTo(50.5, 3.0); ctx.closePath();
    var dg = ctx.createLinearGradient(50, -6, 64, 5); dg.addColorStop(0, '#fff2b8'); dg.addColorStop(0.45, '#f5c542'); dg.addColorStop(1, '#8a5a12');
    fillStroke(ctx, dg, true, 1.9);
    ctx.beginPath(); ctx.moveTo(55, -6.4); ctx.lineTo(59.6, -11.0); ctx.lineTo(61.6, -6.2); ctx.closePath(); fillStroke(ctx, dg, true, 1.4);
    ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(59.6, -1.7, 1.2, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(59.1, -2.1, 0.42, 0, 6.283); ctx.fill();
    if (L.isT2) { t2Collar(ctx, L, 66.5, '#22d3ee'); }
  }
  function drawSpearBlade(ctx, L, sk, rg, t, now) {
    // 장팔사모 — 뱀처럼 굽이치는 사인 검 + 흑보라 날
    var sp = [{ x: 72, y: 0 }, { x: 79, y: -4.8 }, { x: 86, y: 0.4 }, { x: 93, y: 4.8 }, { x: 99.5, y: 0.2 }, { x: 109.5, y: -1.8 }];
    var hw = [3.0, 2.8, 2.4, 2.0, 1.3, 0.1];
    bandPath(ctx, sp, hw);
    var bg = ctx.createLinearGradient(74, -6, 96, 6);
    bg.addColorStop(0, '#f5f3ff'); bg.addColorStop(0.4, '#c4b5fd'); bg.addColorStop(0.8, '#7c3aed'); bg.addColorStop(1, '#3b1a80');
    fillStroke(ctx, bg, true, 2.0);
    ctx.save(); ctx.globalAlpha *= 0.6; ctx.strokeStyle = '#2e1065'; ctx.lineWidth = 1.0;
    ctx.beginPath(); ctx.moveTo(74, 0); ctx.quadraticCurveTo(80, -4.2, 86, 0.4); ctx.quadraticCurveTo(92, 4.5, 100, 0.2); ctx.stroke(); ctx.restore();
    edgeStroke(ctx, L, function (c) { bandPath(c, sp, hw); }, 1.6);
    // 접시 · 보석
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(71.6, 0, 4.2, 0, 6.283); ctx.fill();
    var cg = ctx.createRadialGradient(70.4, -1.4, 0.4, 71.6, 0, 4.2); cg.addColorStop(0, '#e9d5ff'); cg.addColorStop(0.6, '#7c3aed'); cg.addColorStop(1, '#2e1065');
    ctx.fillStyle = cg; ctx.beginPath(); ctx.arc(71.6, 0, 3.3, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#f0abfc'; ctx.beginPath(); ctx.arc(71.2, -0.5, 0.9, 0, 6.283); ctx.fill();
    if (L.isT2) { t2Collar(ctx, L, 66, '#a855f7'); }
    drawTassel(ctx, sk, 68.4, t, rg, '#dc2626', 13);
  }
  function drawHalberdBlade(ctx, L, sk, rg, t, now) {
    // 방천화극 — 중앙 창날 + 좌우 초승달 날 + 붉은 술
    var crescents = [
      [{ x: 71, y: -2.6 }, { x: 77, y: -11.8 }, { x: 86, y: -15.2 }, { x: 97, y: -12.0 }],
      [{ x: 71, y: 2.6 }, { x: 77, y: 11.8 }, { x: 86, y: 15.2 }, { x: 97, y: 12.0 }]
    ];
    for (var k = 0; k < 2; k++) {
      var hp = crescents[k], hh = [1.3, 2.5, 2.1, 0.1];
      bandPath(ctx, hp, hh);
      var cg = ctx.createLinearGradient(72, k ? 14 : -14, 94, 0);
      cg.addColorStop(0, '#f8fafc'); cg.addColorStop(0.55, '#cbd5e1'); cg.addColorStop(1, k ? '#ef4444' : '#f97316');
      fillStroke(ctx, cg, true, 1.9);
      ctx.save(); ctx.globalAlpha *= 0.6; ctx.strokeStyle = '#7f1d1d'; ctx.lineWidth = 0.9;
      ctx.beginPath(); ctx.moveTo(hp[1].x, hp[1].y + (k ? -1 : 1)); ctx.quadraticCurveTo(hp[2].x, hp[2].y + (k ? -1.4 : 1.4), hp[3].x, hp[3].y + (k ? -0.8 : 0.8)); ctx.stroke(); ctx.restore();
      edgeStroke(ctx, L, (function (hp2, hh2) { return function (c) { bandPath(c, hp2, hh2); }; })(hp, hh), 1.4);
    }
    var sp = [{ x: 70, y: 0 }, { x: 80, y: 0 }, { x: 94, y: 0 }, { x: 112, y: 0 }];
    var hw = [2.6, 3.4, 2.4, 0.1];
    bandPath(ctx, sp, hw);
    var sg = ctx.createLinearGradient(74, -4, 92, 4);
    sg.addColorStop(0, '#f8fafc'); sg.addColorStop(0.5, '#e2e8f0'); sg.addColorStop(0.82, '#fca5a5'); sg.addColorStop(1, '#dc2626');
    fillStroke(ctx, sg, true, 2.0);
    ctx.save(); ctx.globalAlpha *= 0.65; ctx.strokeStyle = '#7f1d1d'; ctx.lineWidth = 1.0; ctx.beginPath(); ctx.moveTo(74, 0); ctx.lineTo(108, 0); ctx.stroke(); ctx.restore();
    edgeStroke(ctx, L, function (c) { bandPath(c, sp, hw); }, 1.3, '#ef4444');
    // 접시
    ctx.beginPath(); ctx.moveTo(66, -3.4); ctx.lineTo(71.5, -4.6); ctx.lineTo(72.8, 0); ctx.lineTo(71.5, 4.6); ctx.lineTo(66, 3.4); ctx.lineTo(64.6, 0); ctx.closePath();
    var dg = ctx.createLinearGradient(64, -5, 73, 5); dg.addColorStop(0, '#fff2b8'); dg.addColorStop(0.5, '#f5c542'); dg.addColorStop(1, '#8a5a12');
    fillStroke(ctx, dg, true, 1.8);
    ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(69.2, 0, 1.35, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(68.7, -0.5, 0.42, 0, 6.283); ctx.fill();
    if (L.isT2) { t2Collar(ctx, L, 61.5, '#f97316'); }
    drawTassel(ctx, sk, 62.8, t, rg, '#dc2626', 14);
  }
  function drawHeavyBlade(ctx, L, sk, rg, t, now) {
    // 철척사모 — 톱니 초승달 + 번개 아크
    ctx.beginPath();
    ctx.moveTo(55, -3.2);
    ctx.quadraticCurveTo(68, -12.0, 83, -11.6);
    ctx.quadraticCurveTo(95, -10.6, 101.5, -2.0);
    ctx.quadraticCurveTo(92, 8.6, 78, 9.8);
    ctx.quadraticCurveTo(65, 9.6, 57, 4.6);
    ctx.closePath();
    var bg = ctx.createLinearGradient(60, -12, 80, 10);
    bg.addColorStop(0, '#e2e8f0'); bg.addColorStop(0.4, '#94a3b8'); bg.addColorStop(0.75, '#475569'); bg.addColorStop(1, '#1e293b');
    fillStroke(ctx, bg, true, 2.1);
    // 톱니(철척) 날
    var teeth = [[62, -8.4, 66, -16.2, 69, -9.6], [70, -11.4, 75.5, -18.4, 78.5, -11.6], [80, -11.8, 86, -17.2, 88.6, -10.4], [89.5, -10.2, 95.5, -14.2, 96.2, -7.6]];
    for (var i = 0; i < teeth.length; i++) {
      var td = teeth[i];
      ctx.beginPath(); ctx.moveTo(td[0], td[1]); ctx.lineTo(td[2], td[3]); ctx.lineTo(td[4], td[5]); ctx.closePath(); fillStroke(ctx, '#64748b', true, 1.7);
    }
    edgeStroke(ctx, L, function (c) { c.beginPath(); c.moveTo(57, 4.6); c.quadraticCurveTo(65, 9.6, 78, 9.8); c.quadraticCurveTo(92, 8.6, 101.5, -2.0); }, 2.3, '#f97316');
    // 칼등 홈
    ctx.save(); ctx.globalAlpha *= 0.55; ctx.strokeStyle = '#334155'; ctx.lineWidth = 1.1; ctx.beginPath(); ctx.moveTo(60, -0.6); ctx.quadraticCurveTo(76, -2.6, 94, 0.8); ctx.stroke(); ctx.restore();
    // 번개 아크
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    var seed = Math.floor(now / 65);
    for (var k = 0; k < 2; k++) {
      ctx.beginPath(); ctx.moveTo(58, 0);
      for (var s = 1; s <= 6; s++) {
        var u = s / 6;
        var lx = 58 + u * 42;
        var ly = (prand(seed * 3.1 + s * 7.7 + k * 31) - 0.5) * 16 * (k === 0 ? 1 : -0.7);
        ctx.lineTo(lx, ly);
      }
      ctx.strokeStyle = k === 0 ? 'rgba(253,224,71,.95)' : 'rgba(251,146,60,.85)';
      ctx.lineWidth = k === 0 ? 1.6 : 1.1; ctx.shadowColor = '#fbbf24'; ctx.shadowBlur = 10;
      ctx.stroke();
    }
    ctx.restore();
    // 접시
    ctx.beginPath(); ctx.moveTo(51, -4.2); ctx.lineTo(58, -6.2); ctx.lineTo(62.5, -3.4); ctx.lineTo(62, 0); ctx.lineTo(62.5, 3.4); ctx.lineTo(58, 5.8); ctx.lineTo(51, 4.0); ctx.lineTo(49.6, 0); ctx.closePath();
    var dg = ctx.createLinearGradient(50, -6, 62, 5); dg.addColorStop(0, '#e5e7eb'); dg.addColorStop(0.45, '#64748b'); dg.addColorStop(1, '#1e293b');
    fillStroke(ctx, dg, true, 1.9);
    ctx.fillStyle = '#f97316'; ctx.beginPath(); ctx.arc(56.4, 0, 1.3, 0, 6.283); ctx.fill();
    if (L.isT2) { t2Collar(ctx, L, 56, '#f97316'); }
  }
  function drawTridentBlade(ctx, L, sk, rg, t, now) {
    // 삼첨도 — 태양 금빛 세 갈래 창날
    var prongs = [
      { p: [{ x: 61, y: -2.2 }, { x: 69, y: -8.8 }, { x: 79, y: -10.8 }, { x: 94, y: -9.2 }], w: [2.0, 2.2, 1.8, 0.1] },
      { p: [{ x: 61, y: 2.2 }, { x: 69, y: 8.8 }, { x: 79, y: 10.8 }, { x: 94, y: 9.2 }], w: [2.0, 2.2, 1.8, 0.1] },
      { p: [{ x: 60, y: 0 }, { x: 74, y: 0 }, { x: 92, y: 0 }, { x: 110, y: 0 }], w: [2.8, 3.5, 2.4, 0.1] }
    ];
    for (var k = 0; k < 3; k++) {
      var pr = prongs[k];
      bandPath(ctx, pr.p, pr.w);
      var pg = ctx.createLinearGradient(64, -10, 86, 10);
      pg.addColorStop(0, '#fffbdc'); pg.addColorStop(0.4, '#fde047'); pg.addColorStop(0.78, '#eab308'); pg.addColorStop(1, '#92400e');
      fillStroke(ctx, pg, true, 1.9);
      edgeStroke(ctx, L, (function (pr2) { return function (c) { bandPath(c, pr2.p, pr2.w); }; })(pr), 1.3, '#facc15');
    }
    // 접시 · 홍옥
    ctx.beginPath(); ctx.moveTo(56.4, -3.8); ctx.lineTo(62.5, -5.4); ctx.lineTo(67, -2.6); ctx.lineTo(66.4, 0); ctx.lineTo(67, 2.6); ctx.lineTo(62.5, 5.4); ctx.lineTo(56.4, 3.8); ctx.lineTo(55, 0); ctx.closePath();
    var dg = ctx.createLinearGradient(55, -5, 66, 5); dg.addColorStop(0, '#fff7cc'); dg.addColorStop(0.45, '#facc15'); dg.addColorStop(1, '#78350f');
    fillStroke(ctx, dg, true, 1.9);
    ctx.fillStyle = '#dc2626'; ctx.beginPath(); ctx.arc(61.4, 0, 1.8, 0, 6.283); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(60.8, -0.6, 0.55, 0, 6.283); ctx.fill();
    if (L.isT2) { t2Collar(ctx, L, 60, '#fde047'); }
  }
  function drawWeaponAura(ctx, L, t, now, rg, dim) {
    var e = L.enh, col = L.wcol;
    var pulse = 0.75 + 0.25 * Math.sin(t * 3.4 + rg.emPhase);
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha *= dim;
    if (e < 5) {
      // +0~4: 날카로운 강철 광채
      var gl = 0.5 + 0.5 * Math.abs(Math.sin(t * 2.6 + rg.emPhase));
      ctx.globalAlpha *= gl * 0.8; ctx.strokeStyle = 'rgba(255,255,255,.9)'; ctx.lineWidth = 1.2; ctx.shadowColor = '#ffffff'; ctx.shadowBlur = 6;
      ctx.beginPath(); ctx.moveTo(64, 2.4); ctx.lineTo(80, 2.8); ctx.stroke();
      ctx.restore(); return;
    }
    var strength = e >= 20 ? 1.35 : e >= 15 ? 1.1 : e >= 10 ? 0.8 : 0.5;
    ctx.lineCap = 'round';
    ctx.shadowColor = col; ctx.shadowBlur = 8 + e * 0.3;
    ctx.strokeStyle = hexA(col, 0.10 * strength * pulse); ctx.lineWidth = 10 + (e >= 15 ? 4 : 0);
    ctx.beginPath(); ctx.moveTo(60, 0); ctx.lineTo(98, 0); ctx.stroke();
    if (e >= 10) {
      ctx.strokeStyle = hexA(col, 0.2 * pulse); ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(62, 0); ctx.lineTo(102, 0); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,.45)'; ctx.lineWidth = 1.4; ctx.shadowBlur = 0;
      ctx.beginPath(); ctx.moveTo(64, 0); ctx.lineTo(100, 0); ctx.stroke();
    }
    if (e >= 15) {
      for (var i = 0; i < 6; i++) {
        var u = i / 5, x = 62 + u * 38;
        var h = (7 + 9 * Math.abs(Math.sin(t * 9 + i * 1.7 + rg.emPhase))) * (1 - u * 0.35);
        var sway = Math.sin(t * 11 + i * 2.1) * 2.2;
        ctx.fillStyle = hexA(i % 2 ? '#ffffff' : col, 0.34 * pulse);
        ctx.beginPath(); ctx.moveTo(x - 3, 0); ctx.quadraticCurveTo(x + sway, -h * 1.45, x + 2 + sway, -h); ctx.quadraticCurveTo(x + 3, -h * 0.4, x + 3, 0); ctx.closePath(); ctx.fill();
        ctx.beginPath(); ctx.moveTo(x - 3, 0); ctx.quadraticCurveTo(x + sway, h * 1.45, x + 2 + sway, h); ctx.quadraticCurveTo(x + 3, h * 0.4, x + 3, 0); ctx.closePath(); ctx.fill();
      }
    }
    if (e >= 20) {
      var cxr = 80;
      for (var r = 0; r < 2; r++) {
        var ph = t * (r === 0 ? 2.6 : -2.1) + r * 1.2;
        ctx.save(); ctx.translate(cxr, 0); ctx.scale(1, 0.36);
        ctx.strokeStyle = hexA(r === 0 ? '#fde047' : col, 0.62); ctx.lineWidth = 2.2 + Math.sin(t * 4 + r) * 0.5; ctx.shadowColor = '#fde047'; ctx.shadowBlur = 10;
        ctx.beginPath(); ctx.arc(0, 0, 30, ph, ph + 4.4); ctx.stroke();
        ctx.restore();
      }
      for (var k = 0; k < 6; k++) {
        var a = t * 2.7 + k * 1.05, rad = 16 + 10 * Math.sin(t * 1.3 + k);
        ctx.fillStyle = hexA('#fde68a', 0.85); ctx.beginPath(); ctx.arc(78 + Math.cos(a) * 25, Math.sin(a) * 12, 1.7, 0, 6.283); ctx.fill();
      }
    }
    ctx.restore();
  }
  function drawWeaponMotes(ctx, L, t, rg) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha *= 0.7;
    for (var i = 0; i < 4; i++) {
      var u = (t * (0.35 + i * 0.09) + i * 0.27) % 1;
      var mx = 58 + u * 46, my = Math.sin(t * 2.2 + i * 1.9) * (5 + i * 1.6);
      ctx.fillStyle = hexA(L.wcol, (0.75 - u * 0.5)); ctx.shadowColor = L.wcol; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.arc(mx, my, 1.4 + (i % 2) * 0.7, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }
  function drawWeapon(ctx, rg, L, sk, p, t, now, dim) {
    ctx.save();
    ctx.translate(sk.hand.x, sk.hand.y);
    ctx.rotate(sk.wa);
    drawWeaponAura(ctx, L, t, now, rg, dim);
    var base = L.base;
    if (base === '장팔사모') { drawWeaponShaft(ctx, L, 74, '#4b3b56', '#221a2a'); drawSpearBlade(ctx, L, sk, rg, t, now); }
    else if (base === '방천화극') { drawWeaponShaft(ctx, L, 70, '#5e2a26', '#2a1212'); drawHalberdBlade(ctx, L, sk, rg, t, now); }
    else if (base === '철척사모') { drawWeaponShaft(ctx, L, 58, '#4c4138', '#231d18'); drawHeavyBlade(ctx, L, sk, rg, t, now); }
    else if (base === '삼첨도') { drawWeaponShaft(ctx, L, 60, '#5c4622', '#2c2010'); drawTridentBlade(ctx, L, sk, rg, t, now); }
    else { drawWeaponShaft(ctx, L, 60, '#5b2e2c', '#2a1416'); drawGuandaoBlade(ctx, L, sk, rg, t, now); }
    if (L.enh >= 10) { drawWeaponMotes(ctx, L, t, rg); }
    ctx.restore();
  }

  /* ── 등급 오라 · 가드 · 차지 · 피격 플래시 ── */
  function drawGradeBehind(ctx, rg, L, sk, p, t, dead) {
    var pulse = 0.6 + 0.4 * Math.sin(t * 2.6 + rg.emPhase);
    var gr = rg.meta.general_grade;
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha *= dead;
    var cx = sk.chest.x - 2, cy = sk.chest.y + 4;
    var g = ctx.createRadialGradient(cx, cy, 2, cx, cy, 36);
    g.addColorStop(0, hexA(L.gradeCol, 0.30 * pulse)); g.addColorStop(0.5, hexA(L.gradeCol, 0.10 * pulse)); g.addColorStop(1, hexA(L.gradeCol, 0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, 36, 0, 6.283); ctx.fill();
    if (gr === '천하무쌍') {
      for (var i = 0; i < 5; i++) {
        var u = i / 4, bx = sk.chest.x - 16 + u * 24;
        var fh = (18 + 13 * Math.abs(Math.sin(t * 5 + i * 1.4 + rg.emPhase))) * (1 - Math.abs(u - 0.45) * 0.7);
        ctx.fillStyle = hexA(i % 2 ? L.gradeCol2 : L.gradeCol, 0.42 * pulse);
        var sx = bx + Math.sin(t * 6 + i) * 5;
        ctx.beginPath(); ctx.moveTo(bx - 5, sk.chest.y + 14); ctx.quadraticCurveTo(sx, sk.chest.y + 14 - fh * 1.4, sx, sk.chest.y + 14 - fh); ctx.quadraticCurveTo(bx + 4, sk.chest.y + 14 - fh * 0.5, bx + 5, sk.chest.y + 14); ctx.closePath(); ctx.fill();
      }
    } else if (gr === '일품 명장') {
      ctx.strokeStyle = hexA(L.gradeCol, 0.3 * pulse); ctx.lineWidth = 1.6; ctx.shadowColor = L.gradeCol; ctx.shadowBlur = 6;
      ctx.beginPath(); ctx.arc(cx, cy, 28 + pulse * 1.5, t * 1.2, t * 1.2 + 1.6); ctx.stroke();
      ctx.beginPath(); ctx.arc(cx, cy, 28 + pulse * 1.5, t * 1.2 + Math.PI, t * 1.2 + Math.PI + 1.6); ctx.stroke();
    } else if (gr === '절세 맹장') {
      ctx.strokeStyle = hexA(L.gradeCol, 0.26 * pulse); ctx.lineWidth = 1.4; ctx.shadowColor = L.gradeCol; ctx.shadowBlur = 5;
      ctx.beginPath(); ctx.arc(cx, cy, 27, t * 1.1, t * 1.1 + 2.0); ctx.stroke();
    } else if (gr === '선봉 무장') {
      ctx.strokeStyle = hexA(L.gradeCol, 0.2 * pulse); ctx.lineWidth = 1.2; ctx.shadowColor = L.gradeCol; ctx.shadowBlur = 4;
      ctx.beginPath(); ctx.arc(cx, cy, 26, t * 0.9, t * 0.9 + 1.4); ctx.stroke();
    }
    ctx.restore();
  }
  function drawGuardFx(ctx, L, sk, p, t) {
    var a = clamp(p.guard, 0, 1);
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha *= a;
    var cx = sk.chest.x + 22, cy = sk.chest.y + 2;
    ctx.lineCap = 'round';
    for (var i = 0; i < 2; i++) {
      var r = 27 - i * 5;
      ctx.strokeStyle = i === 0 ? hexA('#93c5fd', 0.8) : hexA('#ffffff', 0.95);
      ctx.lineWidth = i === 0 ? 4.4 : 1.8; ctx.shadowColor = '#60a5fa'; ctx.shadowBlur = 14;
      ctx.beginPath(); ctx.arc(cx, cy, r, -1.15, 0.85); ctx.stroke();
    }
    var gg = ctx.createRadialGradient(cx + 6, cy, 0.5, cx + 6, cy, 15);
    gg.addColorStop(0, hexA('#dbeafe', 0.6)); gg.addColorStop(1, hexA('#3b82f6', 0));
    ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(cx + 6, cy, 15, 0, 6.283); ctx.fill();
    ctx.restore();
  }
  function drawChargeWorld(ctx, rg, p, px, groundY, k, now) {
    var t = now * 0.001, ch = clamp(p.charge, 0, 1);
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha *= ch;
    for (var i = 0; i < 3; i++) {
      var a = t * (2.6 + i * 0.7) + i * 2.1;
      var rxx = (30 + i * 4) * k, ryy = (9 + i * 1.2) * k, cyy = groundY - 62 * k;
      ctx.strokeStyle = i === 1 ? 'rgba(253,224,71,.8)' : 'rgba(248,113,113,.8)';
      ctx.lineWidth = 2.2 * k; ctx.shadowColor = i === 1 ? '#fde047' : '#ef4444'; ctx.shadowBlur = 14;
      ctx.beginPath(); ctx.ellipse(px, cyy, rxx, ryy, 0, a, a + 2.5); ctx.stroke();
      ctx.beginPath(); ctx.ellipse(px, cyy, rxx, ryy, 0, a + Math.PI, a + Math.PI + 2.0); ctx.stroke();
    }
    for (var j = 0; j < 5; j++) {
      var u = ((t * 1.3 + j * 0.21) % 1);
      var ex = px + Math.sin(j * 2.1 + t * 2) * 24 * k, ey = groundY - u * 110 * k;
      ctx.fillStyle = hexA(j % 2 ? '#fbbf24' : '#f87171', 0.85 * (1 - u));
      ctx.beginPath(); ctx.arc(ex, ey, 2.2 * k, 0, 6.283); ctx.fill();
    }
    ctx.restore();
  }
  function drawFlashOverlay(ctx, L, sk, fl) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = clamp(fl, 0, 1) * 0.42;
    ctx.fillStyle = '#ffffff';
    ctx.beginPath(); ctx.ellipse((sk.hip.x + sk.chest.x) / 2, (sk.hip.y + sk.chest.y) / 2, 14, 22, sk.lean, 0, 6.283); ctx.fill();
    ctx.beginPath(); ctx.arc(sk.head.x, sk.head.y, 10.5, 0, 6.283); ctx.fill();
    ctx.strokeStyle = '#fff'; ctx.lineCap = 'round'; ctx.lineWidth = 9;
    ctx.beginPath(); ctx.moveTo(sk.hipF.x, sk.hipF.y); ctx.lineTo(sk.kneeF.x, sk.kneeF.y); ctx.lineTo(sk.footF.x, sk.footF.y); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(sk.hipB.x, sk.hipB.y); ctx.lineTo(sk.kneeB.x, sk.kneeB.y); ctx.lineTo(sk.footB.x, sk.footB.y); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(sk.shF.x, sk.shF.y); ctx.lineTo(sk.elbowF.x, sk.elbowF.y); ctx.lineTo(sk.handF.x, sk.handF.y); ctx.stroke();
    ctx.restore();
  }
  function drawGroundFx(ctx, rg, p, px, groundY, k, w, h, now) {
    var L = rg.look; if (!L) return;
    var t = now * 0.001;
    var jf = clamp(p.jump / 60, 0, 1);
    ctx.save();
    var rx = (31 - jf * 8) * k, ry = (8.4 - jf * 2.4) * k;
    var sg = ctx.createRadialGradient(px, groundY + 1, 1, px, groundY + 1, rx);
    sg.addColorStop(0, 'rgba(0,0,0,' + (0.64 * (1 - jf * 0.65)).toFixed(2) + ')');
    sg.addColorStop(0.62, 'rgba(0,0,0,' + (0.36 * (1 - jf * 0.65)).toFixed(2) + ')');
    sg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = sg; ctx.beginPath(); ctx.ellipse(px, groundY + 1, rx, ry, 0, 0, 6.283); ctx.fill();
    // 젖은 석판에 비치는 검기 · 오라 반사
    ctx.globalCompositeOperation = 'lighter';
    var rf = ctx.createRadialGradient(px, groundY + 7 * k, 1, px, groundY + 7 * k, 30 * k);
    rf.addColorStop(0, hexA(L.gradeCol || L.wcol, 0.16)); rf.addColorStop(1, hexA(L.gradeCol || L.wcol, 0));
    ctx.fillStyle = rf; ctx.beginPath(); ctx.ellipse(px, groundY + 7 * k, 30 * k, 10 * k, 0, 0, 6.283); ctx.fill();
    if (L.gradeCol) {
      var pulse = 0.65 + 0.35 * Math.sin(t * 3 + rg.emPhase);
      ctx.globalCompositeOperation = 'lighter';
      ctx.strokeStyle = hexA(L.gradeCol, 0.55 * pulse * (rg.result === 'lose' ? 0.2 : 1)); ctx.lineWidth = 2 * k; ctx.shadowColor = L.gradeCol; ctx.shadowBlur = 12;
      ctx.beginPath(); ctx.ellipse(px, groundY + 1, (34 + 2 * pulse) * k, (9.5 + pulse) * k, 0, 0, 6.283); ctx.stroke();
      if (rg.meta.general_grade === '천하무쌍') {
        ctx.strokeStyle = hexA(L.gradeCol2, 0.34 * pulse); ctx.lineWidth = 1.2 * k;
        ctx.beginPath(); ctx.ellipse(px, groundY + 1, (41 + 3 * pulse) * k, (11.5 + pulse) * k, 0, 0, 6.283); ctx.stroke();
      }
    }
    ctx.restore();
  }

  /* ── 리그 최종 합성 ── */
  function drawRigBody(ctx, rg, p, now, w, h, opt) {
    var L = rg.look, meta = rg.meta;
    if (!L || !meta) { return; }
    var G = geom(w, h), k = G.k, t = now * 0.001;
    var px = p.x * w, baseY = G.groundY, jumpPx = p.jump * k;
    var sk = buildSkeleton(p, rg, t);
    var dead = (rg.result === 'lose' || rg.result === 'bow') ? 0.28 : 1;
    var ghost = !!(opt && opt.ghost);
    if (!ghost) { rg.tipX = px + sk.tip.x * rg.dir * k; rg.tipY = (baseY - jumpPx) + sk.tip.y * k; }
    ctx.save();
    ctx.globalAlpha = ghost ? opt.alpha : clamp(p.alpha == null ? 1 : p.alpha, 0, 1);
    if (ghost) { ctx.globalAlpha *= 0.9; }
    ctx.translate(px, baseY - jumpPx);
    ctx.scale(rg.dir * k, k);
    if (p.rot) { ctx.translate(sk.hip.x, sk.hip.y); ctx.rotate(p.rot); ctx.translate(-sk.hip.x, -sk.hip.y); }
    if (L.gradeCol && !ghost) { drawGradeBehind(ctx, rg, L, sk, p, t, dead); }
    drawCape(ctx, rg, L, sk, p, t, now);
    // 뒤쪽 팔
    limb(ctx, sk.shB, sk.elbowB, 7.6, L.armorLo, null, 3);
    limb(ctx, sk.elbowB, sk.handB, 6.8, L.armorLo, ghost ? null : L.armor, 2.8);
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(sk.handB.x, sk.handB.y, 3.9, 0, 6.283); ctx.fill();
    ctx.fillStyle = L.armorLo; ctx.beginPath(); ctx.arc(sk.handB.x, sk.handB.y, 3.0, 0, 6.283); ctx.fill();
    // 뒤쪽 다리
    drawLeg(ctx, L, sk.hipB, sk.kneeB, sk.footB, true);
    // 몸통
    drawTorso(ctx, rg, L, sk, p, t);
    // 뒤 어깨 갑편
    drawPauldron(ctx, L, sk.shB.x - 1.2, sk.shB.y - 1.2, 0.86, false, t);
    // 앞 다리
    drawLeg(ctx, L, sk.hipF, sk.kneeF, sk.footF, false);
    // 앞 어깨 갑편
    drawPauldron(ctx, L, sk.shF.x + 0.6, sk.shF.y - 1.0, 1.0, true, t);
    // 앞팔
    limb(ctx, sk.shF, sk.elbowF, 8.2, L.armor, L.armorHi, 3);
    limb(ctx, sk.elbowF, sk.handF, 7.2, L.armor, L.armorHi, 2.8);
    // 손목 갑
    var wr = lerpPt(sk.elbowF, sk.handF, 0.84);
    ctx.save(); ctx.translate(wr.x, wr.y); ctx.rotate(sk.wa); ctx.fillStyle = INK; ctx.fillRect(-2.2, -4.2, 4.4, 8.4); ctx.fillStyle = L.trim; ctx.fillRect(-1.4, -3.4, 2.8, 6.8); ctx.restore();
    // 무기
    if (!ghost) { drawWeapon(ctx, rg, L, sk, p, t, now, dead); }
    else { ctx.save(); ctx.translate(sk.hand.x, sk.hand.y); ctx.rotate(sk.wa); ctx.strokeStyle = 'rgba(180,220,255,.9)'; ctx.lineWidth = 4; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(-10, 0); ctx.lineTo(sk.tipLen - 6, 0); ctx.stroke(); ctx.restore(); }
    // 앞손 (자루를 감싼다)
    ctx.fillStyle = INK; ctx.beginPath(); ctx.arc(sk.handF.x, sk.handF.y, 4.1, 0, 6.283); ctx.fill();
    ctx.fillStyle = L.armor; ctx.beginPath(); ctx.arc(sk.handF.x, sk.handF.y, 3.1, 0, 6.283); ctx.fill();
    // 머리 · 투구 · 수염 (어깨 갑편과 무기 위에)
    drawHead(ctx, rg, L, sk, p, t, now);
    if (!ghost) {
      if (p.guard > 0.02) { drawGuardFx(ctx, L, sk, p, t); }
      if (p.flash > 0.02) { drawFlashOverlay(ctx, L, sk, p.flash); }
    }
    ctx.restore();
  }

  function drawTipTrail(ctx, rg, now) {
    var tr = rg.tipTrail, L = rg.look;
    if (!L || tr.length < 4) { return; }
    var span = tr[tr.length - 1].t - tr[0].t;
    var d = Math.hypot(tr[tr.length - 1].x - tr[0].x, tr[tr.length - 1].y - tr[0].y);
    if (span < 30 || d / span * 1000 < 170) { return; }
    var sm = [], step = Math.max(1, Math.floor(tr.length / 6));
    for (var k = 0; k < tr.length; k += step) { sm.push(tr[k]); }
    sm.push(tr[tr.length - 1]);
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (var pass = 0; pass < 2; pass++) {
      for (var i = 1; i < sm.length; i++) {
        var f = i / sm.length;
        ctx.strokeStyle = pass === 0 ? hexA(L.wcol, 0.3 * f) : 'rgba(255,255,255,' + (0.45 * f).toFixed(2) + ')';
        ctx.lineWidth = pass === 0 ? 1.5 + f * 6.0 : 0.8 + f * 1.5;
        ctx.beginPath(); ctx.moveTo(sm[i - 1].x, sm[i - 1].y); ctx.lineTo(sm[i].x, sm[i].y); ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawFighter(ctx, side, now, w, h) {
    var rg = RIG[side]; if (!rg.meta || !rg.look) { return; }
    var G = geom(w, h), k = G.k;
    var p = poseAt(rg, now, true);
    var px = p.x * w, groundY = G.groundY, jumpPx = p.jump * k;
    if (now < rg.tremorUntil) {
      px += Math.sin(now * 0.283) * rg.tremorAmp * k;
      if (now - rg.sparkT > 26) {
        rg.sparkT = now;
        var mx = Wpx() * 0.5 + (side === 'L' ? 1 : -1) * rnd(2, 12) * k, my = groundY - (72 + rnd(-18, 18)) * k;
        addSparks(mx, my, 3, Math.random() < 0.5 ? '#fef3c7' : '#fde68a', 280, 0, 520);
      }
    }
    rg.cx = px; rg.cy = groundY - 86 * k - jumpPx;
    var dt = Math.min(0.04, Math.max(0.004, (now - (rg._lT || now)) / 1000));
    rg._lT = now;
    if (rg.lastPx == null) { rg.lastPx = px; }
    var vpx = (px - rg.lastPx) / dt;
    rg.lastPx = px; rg.vx = vpx;
    var targetLift = clamp(vpx / (260 * k), -0.55, 1.15) + (p.ghost ? 0.28 : 0) + (p.aura || 0) * 0.3 + (p.rot ? 0.4 : 0);
    rg.capeVel += ((targetLift - rg.capeLift) * 46 - rg.capeVel * 9.2) * dt;
    rg.capeLift += rg.capeVel * dt;
    var targetPl = clamp(-vpx / (1000 * k), -0.5, 0.5);
    rg.plumeVel += ((targetPl - rg.plumeLag) * 52 - rg.plumeVel * 7) * dt;
    rg.plumeLag += rg.plumeVel * dt;
    rg.tasselVel += ((-clamp(vpx / (520 * k), -1, 1) * 0.5 - rg.tassel) * 60 - rg.tasselVel * 8) * dt;
    rg.tassel += rg.tasselVel * dt;

    drawGroundFx(ctx, rg, p, px, groundY, k, w, h, now);
    if (p.charge > 0.02) { drawChargeWorld(ctx, rg, p, px, groundY - jumpPx, k, now); }
    drawTipTrail(ctx, rg, now);

    if (p.ghost > 0.05 && rg.kf.length) {
      for (var gi = 2; gi >= 1; gi--) {
        var gt = now - gi * 52;
        if (gt < rg.kf[0].t) { continue; }
        var gp = evalKF(rg.kf, gt);
        if (gp.ghost > 0.06) { drawRigBody(ctx, rg, gp, gt, w, h, { ghost: true, alpha: p.ghost * (0.34 / gi) * 1.3 }); }
      }
    }
    drawRigBody(ctx, rg, p, now, w, h, {});

    rg.tipTrail.push({ x: rg.tipX, y: rg.tipY, t: now });
    while (rg.tipTrail.length > 12 || (rg.tipTrail.length && now - rg.tipTrail[0].t > 230)) { rg.tipTrail.shift(); }

    if (p.jump < 5 && Math.abs(vpx) > 260 * k && now - rg.stepT > 42) {
      rg.stepT = now;
      addDustAt(px - rg.dir * 8 * k, groundY + 1, 2, -Math.sign(vpx) * 0.6, 1);
      if (Math.abs(vpx) > 480 * k) { addSparks(px - rg.dir * 6 * k + rnd(-4, 4), groundY - 1, 2, '#e2e8f0', 130, 0, 380); }
    }
    if (rg.result === 'win' && now - rg.emberT > 90) {
      rg.emberT = now;
      VFX.sparks.push({ x: px + rnd(-36, 36) * k, y: groundY - rnd(6, 130) * k, vx: rnd(-16, 16), vy: -rnd(24, 60), g: -16, t0: now, life: rnd(900, 1700), color: Math.random() < 0.5 ? '#fde68a' : '#fbbf24', size: rnd(1.4, 3.0), spread: 0 });
    }
  }

  /* ── 무대 동적 레이어 ── */
  function drawArenaDynBack(ctx, w, h, t, now) {
    var G = geom(w, h);
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var pulse = 0.5 + 0.5 * Math.sin(t * 0.0012);
    var gl = ctx.createRadialGradient(G.moonX, G.moonY, G.moonR * 0.6, G.moonX, G.moonY, G.moonR * 3.6);
    gl.addColorStop(0, 'rgba(220,230,255,' + (0.14 + pulse * 0.07).toFixed(3) + ')'); gl.addColorStop(1, 'rgba(160,170,255,0)');
    ctx.fillStyle = gl; ctx.fillRect(G.moonX - G.moonR * 4, G.moonY - G.moonR * 4, G.moonR * 8, G.moonR * 8);
    ctx.restore();
    // 구름 조각
    ctx.save(); ctx.globalAlpha = 0.24;
    for (var i = 0; i < 3; i++) {
      var cw = w * (0.34 + i * 0.08);
      var cx = ((t * (6 + i * 3) + i * 0.37 * w) % (w + cw * 2)) - cw;
      var cy = G.hz * (0.24 + i * 0.17);
      var cg = ctx.createLinearGradient(cx, 0, cx + cw, 0);
      cg.addColorStop(0, 'rgba(40,46,86,0)'); cg.addColorStop(0.5, 'rgba(78,86,136,.6)'); cg.addColorStop(1, 'rgba(40,46,86,0)');
      ctx.fillStyle = cg; ctx.beginPath(); ctx.ellipse(cx + cw / 2, cy, cw / 2, h * 0.026, 0, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    // 수평선 안개
    ctx.save();
    var mg = ctx.createLinearGradient(0, G.hz - h * 0.05, 0, G.hz + h * 0.11);
    mg.addColorStop(0, 'rgba(140,160,220,0)'); mg.addColorStop(0.5, 'rgba(140,160,220,.17)'); mg.addColorStop(1, 'rgba(140,160,220,0)');
    ctx.fillStyle = mg; ctx.fillRect(0, G.hz - h * 0.05, w, h * 0.16);
    ctx.restore();
    drawBrazier(ctx, w * 0.105, G.hz + h * 0.085, h * 0.05, t, 0);
    drawBrazier(ctx, w * 0.895, G.hz + h * 0.085, h * 0.05, t, 1.7);
  }
  function drawArenaFore(ctx, w, h, t, now) {
    var G = geom(w, h);
    ctx.save();
    for (var i = 0; i < 4; i++) {
      var mw = w * (0.5 + i * 0.1);
      var dir = i % 2 ? -1 : 1;
      var mx = ((t * (9 + i * 4) * dir + i * 0.41 * w) % (w + mw * 2) + (w + mw * 2)) % (w + mw * 2) - mw;
      var my = G.groundY + i * h * 0.03 - h * 0.01;
      var gg = ctx.createRadialGradient(mx + mw / 2, my, 2, mx + mw / 2, my, mw / 2);
      gg.addColorStop(0, 'rgba(170,190,240,.11)'); gg.addColorStop(1, 'rgba(170,190,240,0)');
      ctx.fillStyle = gg; ctx.beginPath(); ctx.ellipse(mx + mw / 2, my, mw / 2, h * 0.038, 0, 0, 6.283); ctx.fill();
    }
    ctx.restore();
    drawEmbers(ctx, w, h, now, t);
  }

  function drawDuelScene(ctx, w, h, now, t) {
    if (!ARENA_BG.cv || ARENA_BG.w !== w || ARENA_BG.h !== h) {
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      ARENA_BG.cv = buildArenaBg(w, h, dpr); ARENA_BG.w = w; ARENA_BG.h = h; ARENA_BG.dpr = dpr;
    }
    ctx.drawImage(ARENA_BG.cv, 0, 0, w, h);
    drawArenaDynBack(ctx, w, h, now, now);
    var hasL = !!(RIG.L.meta && RIG.L.look), hasR = !!(RIG.R.meta && RIG.R.look);
    if (hasL && hasR) {
      if (RIG.L.px <= RIG.R.px) { drawFighter(ctx, 'L', now, w, h); drawFighter(ctx, 'R', now, w, h); }
      else { drawFighter(ctx, 'R', now, w, h); drawFighter(ctx, 'L', now, w, h); }
    } else if (hasL) { drawFighter(ctx, 'L', now, w, h); }
    else if (hasR) { drawFighter(ctx, 'R', now, w, h); }
    drawEffects(ctx, w, h, t);
    drawArenaFore(ctx, w, h, now, now);
  }

  /* ── 적벽 화계 바람 줄기 ── */
  var FIRE_WIND = { angle: -0.35, strength: 1, target: -0.35 };
  function drawFireWind(ctx, w, h, now) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    FIRE_WIND.angle += (FIRE_WIND.target - FIRE_WIND.angle) * 0.04;
    if (FIRE_WIND.strength <= 0.05) { ctx.restore(); return; }
    ctx.strokeStyle = 'rgba(186,230,253,0.35)'; ctx.lineWidth = 1.6; ctx.lineCap = 'round';
    for (var i = 0; i < 14; i++) {
      var ph = (now * 0.00012 * (0.6 + (i % 5) * 0.15) + i * 0.13) % 1;
      var y = ((i * 53) % 100) / 100 * h;
      var x = ph * (w + 160) - 80;
      var len = 26 + (i % 4) * 14;
      var dx = Math.cos(FIRE_WIND.angle) * len, dy = Math.sin(FIRE_WIND.angle) * len;
      ctx.globalAlpha = 0.25 + 0.35 * Math.sin(ph * Math.PI);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + dx, y + dy); ctx.stroke();
    }
    ctx.restore();
  }
  function setFireWind(wind) {
    if (wind === '동남풍') { FIRE_WIND.target = -0.42; FIRE_WIND.strength = 1; }
    else if (wind === '서북풍') { FIRE_WIND.target = Math.PI - 0.42; FIRE_WIND.strength = 1; }
    else { FIRE_WIND.target = -1.2; FIRE_WIND.strength = 0.0; }
  }

  var lastT = performance.now();
  function loop(now) {
    requestAnimationFrame(loop);
    var t = now < VFX.stopUntil ? VFX.frozenAt : now;
    if (now >= VFX.stopUntil) { VFX.frozenAt = now; }
    var isFire = S.tab === 'fire';
    var cv = isFire ? fireCv : duelCv;
    var ctx = isFire ? fireCtx : duelCtx;
    if (!cv || !ctx) { return; }
    var secId = 'sec' + (isFire ? 'Fire' : (S.tab === 'rank' ? 'Rank' : 'Duel'));
    var sec = $(secId);
    if (sec && sec.classList.contains('hidden')) { return; }
    var dim = fit(cv);
    ctx.setTransform(dim.dpr, 0, 0, dim.dpr, 0, 0);
    ctx.clearRect(0, 0, dim.w, dim.h);
    if (isFire) {
      drawAmbient(ctx, AMB.fire, dim.w, dim.h, t, true);
      drawFireWind(ctx, dim.w, dim.h, t);
      drawEffects(ctx, dim.w, dim.h, t);
    } else if (S.tab === 'duel') {
      drawDuelScene(ctx, dim.w, dim.h, now, t);
    }
    var st = isFire ? $('fireStage') : duelCv;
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
      .then(function (d) { if (d && d.ok && d.state) { S.csrf = d.csrf || d.state.csrf || S.csrf; S.state = d.state; renderAll(); } return d; });
  }

  /* ══════════ 리그 메타 동기화 ══════════ */
  function X(u) {
    var G = geom(Wpx(), Hpx());
    return clamp(0.5 + u * G.k / G.w, 0.06, 0.94);
  }
  function Wpx() { return $('duelStage').clientWidth || 370; }
  function Hpx() { return $('duelStage').clientHeight || 370; }

  function applyRigMeta(side, meta, result) {
    var rg = RIG[side];
    if (!meta) {
      if (rg.meta) { rg.meta = null; rg.look = null; rg.sig = ''; clearScript(rg); rg.tipTrail.length = 0; }
      rg.result = ''; rg.cue = '';
      return;
    }
    var sig = [meta.general_name, meta.general_grade, meta.faction, meta.weapon_base, meta.is_t2 ? 1 : 0, meta.enhance_level, meta.name].join('|');
    if (rg.sig !== sig) {
      rg.sig = sig; rg.meta = meta; rg.look = buildLook(meta);
      clearScript(rg); rg.idle = null; rg.tipTrail.length = 0; rg.lastPx = null; rg.capeLift = 0; rg.plumeLag = 0; rg.tassel = 0;
    }
    rg.meta = meta;
    rg.home = X(side === 'L' ? -HOME_U : HOME_U);
    if (rg.look) {
      rg.look.wcol = WCOL[meta.weapon_base] || meta.color || '#94a3b8';
      rg.look.enh = meta.enhance_level || 0;
      rg.look.isT2 = !!meta.is_t2;
      rg.look.base = meta.weapon_base || '청룡언월도';
    }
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
  }
  function resetRigsForNewDuel() {
    ['L', 'R'].forEach(function (sd) {
      var rg = RIG[sd];
      clearScript(rg); rg.idle = null; rg.tipTrail.length = 0; rg.lastPx = null; rg.capeLift = 0; rg.capeVel = 0; rg.plumeLag = 0; rg.tassel = 0; rg.result = ''; rg.cue = ''; rg.tremorUntil = 0;
    });
  }

  /* ══════════ 상단/공통 렌더 ══════════ */
  function renderHeader() {
    var me = S.state.me, w = me.weapon;
    $('meLine').innerHTML =
      '<span class="chip">👤 <b>' + esc(me.name) + '</b> [' + esc(me.faction) + ']</span>' +
      '<span class="chip">💰 <b>' + esc(fmtWon(me.gold)) + '</b></span>' +
      '<span class="chip">🌾 <b>' + me.food + '</b>석</span>' +
      '<span class="chip">🛡️ 파방 <b>' + me.protect_tickets + '</b>장</span>' +
      '<span class="chip">🎫 소환권 <b>' + me.general_tickets + '</b>장</span>' +
      '<span class="chip">⚔️ 천하비무 <b>' + me.duel_remaining + '</b>/' + me.duel_limit + '</span>' +
      '<span class="chip">🏆 시즌 <b>' + me.duel_season_score + '</b>점</span>';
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
        th += '<div class="tierCard"><div><b>천하비무 ' + esc(t.key) + '</b> — ' + esc(t.name) +
          '<small>' + esc(t.desc) + ' · 승리 ' + esc(fmtWon(t.win_gold)) + ' + XP ' + t.win_xp + (t.win_iron ? ' + 현철 ' + t.win_iron : '') + (t.win_ticket ? ' + 파방 1장(첫 승)' : '') +
          ' · 패배 ' + esc(fmtWon(t.lose_gold)) + ' · 점수 +' + t.win_score + '</small></div>' +
          '<button data-tier="' + esc(t.key) + '">도전</button></div>';
      });
      $('tierList').innerHTML = th;
      var ph = '';
      (S.state.players || []).forEach(function (p) {
        ph += '<span class="pChip" data-opp="' + esc(p.name) + '">' + esc(p.name) + ' <small>' + esc(p.general) + '</small></span>';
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
      if (rw.gold) { html += ' · +' + esc(fmtWon(rw.gold)); }
      if (rw.iron) { html += ' · 현철 +' + rw.iron + '개'; }
      if (rw.tickets) { html += ' · 파괴방지권 +' + rw.tickets + '장 (' + esc(rw.ticket_note || '') + ')'; }
      if (rw.xp) { html += '<br>장군 XP +' + rw.xp + (rw.level_ups ? ' · 레벨업 +' + rw.level_ups : ''); }
      if (rw.week_score) { html += ' · 주간 3국 점수 +' + rw.week_score; }
      if (rw.season_score != null) { html += ' · 시즌 점수 +' + rw.season_score; }
      html += '</div>';
      $('duelEnd').innerHTML = html;
    } else { $('duelEnd').innerHTML = ''; }
    syncRigs();
  }

  function renderFire() {
    var f = S.state.fire, sc = f.scenario, lr = f.last_result;
    var chips = '';
    if (sc) {
      chips += '<span class="sc wind">풍향 ' + esc(sc.wind) + '</span><span class="sc terrain">지형 ' + esc(sc.terrain) + '</span><span class="sc form">적 진형 ' + esc(sc.formation) + '</span>';
      if (sc.lured) { chips += '<span class="sc form">협곡 유인됨</span>'; }
      $('fireBadge').textContent = 'ROUND ' + sc.turn + '/2 — ' + esc(sc.turn === 1 ? '1턴 포석' : '2턴 결행');
      setFireWind(sc.wind);
    } else {
      chips += '<span class="sc">전장 대기 중</span>';
      $('fireBadge').textContent = '적벽 화계';
      setFireWind('');
    }
    $('fireChips').innerHTML = chips;
    $('fireT1').classList.toggle('hidden', !(sc && sc.turn === 1));
    $('fireT2').classList.toggle('hidden', !(sc && sc.turn === 2));
    $('bFireStart').disabled = !!sc && sc.turn === 2;
    $('bFireExtra').disabled = f.extra_left <= 0 || f.food < f.extra_food_cost;
    $('fireInfo').innerHTML = '오늘 남은 화계: <b>' + f.total_left + '회</b> (무료 ' + f.free_left + '/3 · 추가 ' + f.extra_left + '/2) · 보유 군량 ' + f.food + '석 · 승리: 파괴방지권 +' + f.win_tickets + '장 + ' + esc(fmtWon(f.win_gold)) + ' · 패배 위로금 ' + esc(fmtWon(f.consolation_gold)) + ' · 누적 성공 ' + f.solved + '회';
    var logEl = $('fireLog');
    if (sc && sc.turn === 1) {
      logEl.textContent = '🔥 풍향 ' + sc.wind + ' · 지형 ' + sc.terrain + ' · 적 진형 ' + sc.formation + '\\n1턴 포석을 고르십시오: 연환계 / 위장퇴각 / 기우제';
    } else if (sc && sc.turn === 2) {
      logEl.textContent = '1턴 포석: ' + sc.prep + '\\n' + (sc.prep_note || '') + '\\n현재 전장: 풍향 ' + sc.wind + ' · 지형 ' + sc.terrain + ' · 적 진형 ' + sc.formation + '\\n2턴 결행을 고르십시오: 화공 / 수공 / 매복';
    } else if (lr) {
      logEl.textContent = '직전 결과: ' + lr.my_move + ' — ' + (lr.win ? '대성공!' : '실패…') + '\\n' + lr.narrative;
    } else if (!logEl.textContent || logEl.textContent.indexOf("'화계 시작'") >= 0) {
      logEl.textContent = "'화계 시작'으로 전장을 여십시오.";
    }
  }

  function renderRank() {
    var lb = S.state.leaderboard;
    $('rankHead').innerHTML = '시즌 <b>' + esc(lb.season_key) + ' (S' + lb.season_num + ')</b> · ' + esc(lb.start) + ' ~ ' + esc(lb.end) + ' · 남은 시간 <b>' + esc(lb.remaining_text) + '</b><br>내 순위 <b>' + (lb.my_rank ? (lb.my_rank + '위') : '-') + '</b> · 내 점수 <b>' + lb.my_score + '점</b> · 출전 ' + lb.my_plays + '회';
    var rows = '<tr><th>순위</th><th>주군</th><th>대표 장군</th><th>점수</th><th>예상 보상</th></tr>';
    if (!lb.rows.length) { rows += '<tr><td colspan="5" class="mini">아직 이번 시즌에 검을 든 주군이 없습니다 — 첫 승리로 1위를 차지하십시오!</td></tr>'; }
    lb.rows.forEach(function (r) {
      rows += '<tr class="' + (lb.my_rank === r.rank ? 'me-row' : '') + '"><td class="rk">' + r.rank + '</td><td>' + esc(r.name) + ' <small style="color:#94a3b8">[' + esc(r.faction) + ']</small></td><td>' + esc(r.general) + '</td><td class="sc">' + r.score + '</td><td class="mini">' + esc(r.reward_text) + '</td></tr>';
    });
    $('rankTable').innerHTML = rows;
    var rh = '';
    lb.rewards.forEach(function (w) {
      rh += '<div class="reward"><span><b>' + esc(w.label) + ' · ' + esc(w.title) + '</b></span><span>파방 ' + w.tickets + '장 + ' + esc(fmtWon(w.gold)) + ' + 군량 ' + w.food + '석</span></div>';
    });
    $('rankRewards').innerHTML = rh + '<div class="mini" style="margin-top:6px">점수: 초급 승10/패3 · 중급 20/5 · 상급 35/8 · 여포 60/12 · 유저 대결 승50(+연승×10 최대+30)/패10 · 시즌 21일마다 월요일 00:00 KST 결산 (참가상은 출전 1회 이상)</div>';
    if (lb.last_results && lb.last_results.length) {
      var lh = '';
      lb.last_results.slice(0, 3).forEach(function (r) {
        lh += '• ' + r.rank + '위 ' + esc(r.name) + '[' + esc(r.faction || '') + '] ' + r.score + '점 — ' + esc(r.reward_text) + '<br>';
      });
      $('rankLast').innerHTML = lh;
    } else { $('rankLast').textContent = '아직 결산된 시즌이 없습니다. (S1 결산: 2027-01-18 00:00 KST)'; }
  }
  function renderAll() { if (!S.state) { return; } renderHeader(); renderDuel(); renderFire(); renderRank(); }

  function showTab(tab) {
    S.tab = tab;
    ['duel', 'fire', 'rank'].forEach(function (t) {
      $('sec' + t.charAt(0).toUpperCase() + t.slice(1)).classList.toggle('hidden', t !== tab);
      $('tab' + t.charAt(0).toUpperCase() + t.slice(1)).classList.toggle('on', t === tab);
    });
    if (tab === 'rank') { loadState(); }
  }

  /* ══════════ 천하비무 연출 (무장 리그 안무 + VFX) ══════════ */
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
  function showCutin(kicker, big, sub) {
    $('cutinK').textContent = kicker; $('cutinBig').textContent = big; $('cutinSub').textContent = sub || '';
    var c = $('cutin'); c.classList.remove('show'); void c.offsetWidth; c.classList.add('show');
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
  function homePoseFull(sd, extra) {
    var o = { x: sdX(sd, HOME_U), jump: 0, lean: 0.06, crouch: 0.16, kneel: 0, rot: 0, wa: -0.78, hx: 20, hy: 10, ox: 4, oy: 14, two: 1, guard: 0, charge: 0, aura: 0, ghost: 0, stride: 0, flash: 0, tilt: 0, alpha: 1 };
    if (extra) { for (var k in extra) { o[k] = extra[k]; } }
    return o;
  }
  function rigX(sd) {
    var rg = RIG[sd];
    if (rg.px) { return rg.px; }
    var G = geom(Wpx(), Hpx());
    return G.w * 0.5 + (sd === 'L' ? -1 : 1) * HOME_U * G.k;
  }
  function contactPoint(defSd) {
    var G = geom(Wpx(), Hpx());
    return { x: rigX(defSd), y: G.groundY - 78 * G.k };
  }

  function winScript(sd, delay) {
    var d = delay || 0;
    var hx = sdX(sd, HOME_U - 2);
    rigScript(sd, [
      [d, {}],
      [d + 230, { x: hx, crouch: 0.3, lean: 0.1, wa: -2.1, hx: 6, hy: -18, two: 1, aura: 0.5, jump: 14, ghost: 0, guard: 0, charge: 0 }, 'out'],
      [d + 420, { x: hx, jump: 0, crouch: 0.06, lean: -0.05, wa: -1.92, hx: 6, hy: -22, two: 0, ox: -10, oy: -13, aura: 0.45, tilt: -0.07 }, 'inout'],
      [d + 760, { wa: -1.98, hy: -24, tilt: -0.09 }, 'inout']
    ]);
  }
  function loseScript(sd, delay) {
    var d = delay || 0;
    var x0 = sdX(sd, HOME_U + 10);
    rigScript(sd, [
      [d, {}],
      [d + 360, { x: x0, kneel: 1, crouch: 1, lean: 0.34, wa: 0.42, hx: 19, hy: 5, two: 0.35, ox: 4, oy: 18, tilt: 0.3, aura: 0, charge: 0, guard: 0, ghost: 0, flash: 0.5, rot: 0, stride: 0, jump: 0 }, 'in'],
      [d + 500, { flash: 0, tilt: 0.34 }, 'out']
    ]);
    setTimeout(function () {
      var G = geom(Wpx(), Hpx());
      addDustAt(rigX(sd), G.groundY + 1, 8, 0, 0.8);
    }, Math.max(0, d + 270));
  }
  function bowScript(sd) {
    rigScript(sd, [
      [0, {}],
      [260, { wa: 1.15, hx: 12, hy: 16, two: 0, ox: 2, oy: 18, lean: 0.2, crouch: 0.22, tilt: 0.12, ghost: 0, guard: 0, charge: 0, aura: 0 }, 'inout'],
      [520, { wa: 1.25, tilt: 0.16 }, 'inout']
    ]);
  }

  function applyDuelNumbers(ev, st) {
    var d = st.duel;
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

  function finishAnim(ev) {
    var res = ev.result;
    if (res === 'win') {
      winScript('L', 0); loseScript('R', 140);
      showResultBanner('승리!', '#fde047'); SFX.win(); addFlash('#fde68a', 0.3, 260);
    } else if (res === 'forfeit') {
      bowScript('L'); winScript('R', 220);
      showResultBanner('포기', '#94a3b8');
    } else {
      loseScript('L', 140); winScript('R', 0);
      showResultBanner('패배…', '#f87171'); SFX.lose();
    }
    $('roundBadge').textContent = res === 'win' ? '승리!' : (res === 'forfeit' ? '포기' : '패배…');
  }

  async function playDuelEvent(ev, newState) {
    S.state = newState;
    syncRigs();
    var G = geom(Wpx(), Hpx()), W = G.w, H = G.h, k = G.k;
    var cx = W * 0.5, cy = G.groundY - H * 0.2;
    var d = newState.duel || {};
    var myMove = ev.my_move || '', enMove = ev.enemy_move || '';
    var ct = ev.clash_type || '일반';
    var myKind = moveKind(myMove), enKind = moveKind(enMove);
    var myColor = moveColor(myMove, S.state.me.weapon.color);
    var enColor = '#f87171';
    if (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'me') { myColor = ev.weapon_skill_fx.color || myColor; }
    var myEnh = ev.my_enhance || 0, enEnh = ev.enemy_enhance || 0;
    var dodgeMe = !!ev.dodge, dodgeEn = !!ev.enemy_dodge;
    var T = performance.now();
    var finished = !!ev.finished;

    if (ev.weapon_skill_fx) { showWsBanner(ev.weapon_skill_fx.name, ev.weapon_skill_fx.color || '#fde68a'); }

    if (ct === '포기' || myMove === '포기') {
      SFX.tick();
      bowScript('L'); winScript('R', 220);
      $('duelLog').innerHTML = (ev.log_lines || []).map(esc).join('\\n');
      await waitUntil(T, 460);
      finishAnim(ev);
      return;
    }

    var myUlt = myMove === '필살기', enUlt = enMove === '필살기';

    /* ─── 필살기 (한쪽 또는 양쪽) ─── */
    if (myUlt || enUlt) {
      var ultL = myUlt, ultR = enUlt;
      if (myUlt) {
        var g = S.state.me.general;
        showCutin((g ? ('[' + g.grade + '] ' + g.name) : '무명 도객') + ' · 필살기', ev.skill_banner || '필살기!', '🗡 ' + S.state.me.weapon.skill_name + ' ' + S.state.me.weapon.scale_label);
        SFX.ult(); addShake(13, 560); addFlash('#fde68a', 0.28, 220);
      }
      if (enUlt) {
        showCutin(myUlt ? '필살기 격돌!' : ('적장 ' + (d.opp_name || '')), ev.skill_banner || '필살기!', myUlt ? '두 필살기가 하늘을 가릅니다!' : '적의 검기가 끓어오릅니다!');
        SFX.ult(); addShake(12, 540); addFlash('#f87171', 0.28, 220);
      }
      if (myUlt && enUlt) {
        // 양쪽 필살기 격돌 — 동시에 차지 → 공중 충돌 → 양쪽 넉백
        [['L', myEnh, myColor], ['R', enEnh, enColor]].forEach(function (it) {
          var sd = it[0];
          rigScript(sd, [
            [0, {}],
            [110, { x: sdX(sd, HOME_U), crouch: 0.56, lean: 0.14, wa: -1.85, hx: 6, hy: -14, two: 1, charge: 1, aura: 1 }, 'out'],
            [430, { crouch: 0.64, lean: 0.2, wa: -2.35, hx: 9, hy: -23, charge: 1, aura: 1 }, 'inout'],
            [520, { x: sdX(sd, 16), jump: 46, crouch: 0.08, lean: 0.52, wa: -1.4, hx: 14, hy: -16, charge: 0.3, aura: 1, ghost: 1, stride: 0.85, rot: 0 }, 'out'],
            [635, { x: sdX(sd, 14), jump: 4, crouch: 0.42, lean: 0.46, wa: 0.85, hx: 26, hy: 8, charge: 0, aura: 0.9, ghost: 0.4, rot: -6.283, stride: 0.3 }, 'in'],
            [640, { rot: 0 }, 'lin'],
            [780, { crouch: 0.48, lean: 0.36, wa: 0.65, hx: 24, hy: 10, jump: 0, aura: 0.6, ghost: 0 }, 'out'],
            [960, { x: sdX(sd, HOME_U + 6), crouch: 0.42, lean: -0.26, wa: -0.5, hx: 14, hy: 8, stride: -0.4, ghost: 0.3 }, 'out'],
            [1240, { x: sdX(sd, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0, aura: 0 }, 'inout']
          ]);
        });
        await waitUntil(T, 240);
        addRing(cx, G.groundY - 20 * k, 12, W * 0.3, '#fde047', 520, 4);
        addSparks(cx, G.groundY - 70 * k, 24, '#fde68a', 240, 0, 0);
        await waitUntil(T, 520);
        SFX.whoosh(); addDustAt(rigX('L'), G.groundY + 1, 6, 0.4, 1); addDustAt(rigX('R'), G.groundY + 1, 6, -0.4, 1);
        await waitUntil(T, 630);
        addSlash('L', 'ult', myColor, myEnh); addSlash('R', 'ult', enColor, enEnh);
        addRing(cx, cy, 10, W * 0.46, '#fde047', 620, 4.4); addRing(cx, cy, 6, W * 0.28, '#fff7d6', 500, 2);
        addSparks(cx, cy, 44, '#fde68a', 440, 0, 520); addFlash('#fff3c4', 0.3, 180);
        hitStop(95); addShake(16, 620); SFX.clang(); SFX.boom();
        await waitUntil(T, 720);
        applyDuelNumbers(ev, newState);
        await waitUntil(T, 860);
        addDustAt(rigX('L'), G.groundY + 1, 8, -(1), 1.3); addDustAt(rigX('R'), G.groundY + 1, 8, 1, 1.3);
        await waitUntil(T, 1150);
        if (finished) { finishAnim(ev); await waitUntil(T, 1500); } else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
        return;
      }
      // 한쪽 필살기
      var us = myUlt ? 'L' : 'R', vs = other(us);
      var uCol = myUlt ? myColor : enColor, uEnh = myUlt ? myEnh : enEnh, uSnd = myUlt ? 'L' : 'R';
      rigScript(us, [
        [0, {}],
        [110, { x: sdX(us, HOME_U), crouch: 0.56, lean: 0.12, wa: -1.85, hx: 6, hy: -14, two: 1, charge: 1, aura: 1, ghost: 0, guard: 0 }, 'out'],
        [430, { crouch: 0.64, lean: 0.2, wa: -2.35, hx: 9, hy: -23, charge: 1, aura: 1, jump: 0 }, 'inout'],
        [520, { x: sdX(us, STRIKE_U + 24), jump: 46, crouch: 0.08, lean: 0.52, wa: -1.4, hx: 14, hy: -16, charge: 0.3, aura: 1, ghost: 1, stride: 0.85, rot: 0 }, 'out'],
        [635, { x: sdX(us, STRIKE_U - 2), jump: 4, crouch: 0.42, lean: 0.46, wa: 0.85, hx: 26, hy: 8, charge: 0, aura: 0.9, ghost: 0.4, rot: -6.283, stride: 0.3 }, 'in'],
        [640, { rot: 0 }, 'lin'],
        [770, { crouch: 0.48, lean: 0.38, wa: 0.65, hx: 24, hy: 10, jump: 0, aura: 0.6, ghost: 0 }, 'out'],
        [1120, { x: sdX(us, STRIKE_U - 2), crouch: 0.3, lean: 0.1, wa: -0.2, hx: 20, hy: 10, stride: 0, aura: 0.15, two: 1 }, 'inout'],
        [1480, { x: sdX(us, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0, aura: 0 }, 'inout']
      ]);
      var defGuard = (us === 'L' ? enMove === '방비' : myMove === '방비');
      var defKeys = [[0, {}]];
      if (defGuard) {
        defKeys.push([150, { x: sdX(vs, HOME_U), crouch: 0.44, lean: 0.1, wa: -1.08, hx: 16, hy: 2, two: 1, guard: 1, charge: 0, ghost: 0 }, 'out']);
        defKeys.push([560, { crouch: 0.52, lean: 0.14, wa: -1.12, guard: 1 }, 'inout']);
      } else {
        defKeys.push([150, { x: sdX(vs, HOME_U), crouch: 0.34, lean: 0.1, wa: -1.0, hx: 16, hy: 6, two: 1, guard: 0.35, charge: 0, ghost: 0 }, 'out']);
        defKeys.push([560, { crouch: 0.5, lean: 0.05, wa: -1.2, guard: 0.7 }, 'inout']);
      }
      defKeys.push([640, { x: sdX(vs, HOME_U + 2), crouch: 0.56, lean: -0.42, wa: -0.6, hx: 8, hy: 8, guard: 0.05, flash: 1, stride: -0.3 }, 'out']);
      defKeys.push([780, { x: sdX(vs, KNOCK_U), crouch: 0.46, lean: -0.34, wa: -0.7, flash: 0.3, stride: -0.6, ghost: 0.4 }, 'out']);
      defKeys.push([1010, { x: sdX(vs, KNOCK_U - 3), crouch: 0.36, lean: -0.1, wa: -0.72, stride: 0, ghost: 0, flash: 0 }, 'out']);
      defKeys.push([1350, { x: sdX(vs, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, guard: 0, stride: 0, ghost: 0, aura: 0 }, 'inout']);
      rigScript(vs, defKeys);

      await waitUntil(T, 120);
      addRing(rigX(us), G.groundY - 60 * k, 8, 70 * k, '#fde047', 560, 4);
      addSparks(rigX(us), G.groundY - 40 * k, 22, '#fde68a', 200, 0, -40);
      await waitUntil(T, 430);
      hitStop(30); addShake(6, 200);
      await waitUntil(T, 520);
      SFX.whoosh(); addDustAt(rigX(us), G.groundY + 1, 8, us === 'L' ? 0.6 : -0.6, 1.2);
      addSlash(us, 'ult', uCol, uEnh);
      await waitUntil(T, 630);
      var cp = contactPoint(vs);
      addRing(cp.x, cp.y, 10, W * 0.42, '#fde047', 620, 4.4); addRing(cp.x, cp.y, 6, W * 0.26, '#fff7d6', 500, 2);
      addSparks(cp.x, cp.y, 36, '#fde68a', 440, 0, 520); addFlash('#fff3c4', 0.3, 180);
      hitStop(90); addShake(15, 600); SFX.clang(); SFX.boom();
      addDustAt(rigX(vs), G.groundY + 1, 14, vs === 'L' ? -1 : 1, 1.5);
      await waitUntil(T, 730);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 1050);
      if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
      else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
      return;
    }

    /* ─── 칼날 격돌 (같은 무공) ─── */
    if (ct === '격돌') {
      var lBack = ev.dmg_to_me > 0 ? 26 : 8, rBack = ev.dmg_to_enemy > 0 ? 26 : 8;
      rigScript('L', [
        [0, {}],
        [110, { x: sdX('L', HOME_U - 4), crouch: 0.32, lean: -0.1, wa: -2.05, hx: 13, hy: -19, two: 1, stride: -0.5, ghost: 0 }, 'out'],
        [250, { x: sdX('L', CLASH_U), crouch: 0.26, lean: 0.3, wa: -0.62, hx: 23, hy: 0, stride: 0.9, ghost: 1, aura: 0.3 }, 'in'],
        [335, { x: sdX('L', CLASH_U), crouch: 0.36, lean: 0.26, wa: -0.66, hx: 24, hy: -1, stride: 0.55, ghost: 0.3 }, 'out'],
        [640, { crouch: 0.4, lean: 0.24, wa: -0.64, stride: 0.4 }, 'inout'],
        [760, { x: sdX('L', CLASH_U + lBack), crouch: 0.34, lean: -0.24, wa: -0.8, hx: 16, hy: 4, stride: -0.5, ghost: 0.5, aura: 0 }, 'out'],
        [940, { x: sdX('L', CLASH_U + lBack + 12), crouch: 0.26, lean: -0.1, wa: -0.78, stride: 0, ghost: 0 }, 'out'],
        [1260, { x: sdX('L', HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0, aura: 0 }, 'inout']
      ]);
      rigScript('R', [
        [0, {}],
        [110, { x: sdX('R', HOME_U - 4), crouch: 0.32, lean: -0.1, wa: -2.05, hx: 13, hy: -19, two: 1, stride: -0.5, ghost: 0 }, 'out'],
        [250, { x: sdX('R', CLASH_U), crouch: 0.26, lean: 0.3, wa: -0.62, hx: 23, hy: 0, stride: 0.9, ghost: 1, aura: 0.3 }, 'in'],
        [335, { x: sdX('R', CLASH_U), crouch: 0.36, lean: 0.26, wa: -0.66, hx: 24, hy: -1, stride: 0.55, ghost: 0.3 }, 'out'],
        [640, { crouch: 0.4, lean: 0.24, wa: -0.64, stride: 0.4 }, 'inout'],
        [760, { x: sdX('R', CLASH_U + rBack), crouch: 0.34, lean: -0.24, wa: -0.8, hx: 16, hy: 4, stride: -0.5, ghost: 0.5, aura: 0 }, 'out'],
        [940, { x: sdX('R', CLASH_U + rBack + 12), crouch: 0.26, lean: -0.1, wa: -0.78, stride: 0, ghost: 0 }, 'out'],
        [1260, { x: sdX('R', HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0, aura: 0 }, 'inout']
      ]);
      await waitUntil(T, 250);
      SFX.whoosh(); addSlash('L', myKind === 'ult' ? 'heavy' : myKind, myColor, myEnh); addSlash('R', enKind === 'ult' ? 'heavy' : enKind, enColor, enEnh);
      await waitUntil(T, 335);
      // 칼날 격돌 — 45Hz 진동 + 격렬한 불똥
      RIG.L.tremorUntil = T + 650; RIG.L.tremorAmp = 1.3; RIG.R.tremorUntil = T + 650; RIG.R.tremorAmp = 1.3;
      SFX.clang(); hitStop(80); addShake(8, 320);
      addRing(cx, cy, 6, W * 0.26, '#e2e8f0', 400, 3.4); addRing(cx, cy, 4, W * 0.18, '#fde68a', 500, 2);
      addSparks(cx, cy, 28, '#f8fafc', 340, 0, 520); addFlash('#ffffff', 0.32, 110);
      floatText('격돌!', 50, 36, 'crit');
      await waitUntil(T, 430); addSparks(cx, cy, 14, '#fde68a', 300, 0, 520);
      await waitUntil(T, 540); addSparks(cx, cy, 12, '#fef3c7', 280, 0, 460); addRing(cx, cy, 4, W * 0.15, '#fde68a', 360, 2);
      await waitUntil(T, 650); addSparks(cx, cy, 10, '#fb923c', 240, 0, 460);
      await waitUntil(T, 760);
      addDustAt(rigX('L'), G.groundY + 1, 6, -1, 1.2); addDustAt(rigX('R'), G.groundY + 1, 6, 1, 1.2);
      await waitUntil(T, 790);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 960);
      addDustAt(rigX('L'), G.groundY + 1, 4, 1, 0.8); addDustAt(rigX('R'), G.groundY + 1, 4, -1, 0.8);
      await waitUntil(T, 1180);
      if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
      else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
      return;
    }

    /* ─── 파쇄 (강격 vs 방비) ─── */
    if (ct === '파쇄') {
      var att = (myMove === '강격') ? 'L' : 'R', def = other(att);
      var aCol = att === 'L' ? myColor : enColor, aEnh = att === 'L' ? myEnh : enEnh;
      rigScript(att, [
        [0, {}],
        [130, { x: sdX(att, HOME_U - 2), crouch: 0.46, lean: -0.12, wa: -2.55, hx: 11, hy: -21, two: 1, stride: -0.35, aura: 0.2, ghost: 0 }, 'out'],
        [215, { x: sdX(att, HOME_U - 30), crouch: 0.22, lean: 0.34, wa: -2.2, hx: 6, hy: -20, jump: 13, stride: 0.85, ghost: 1, aura: 0.4 }, 'in'],
        [290, { x: sdX(att, STRIKE_U), jump: 27, crouch: 0.16, lean: 0.42, wa: -1.85, hx: 8, hy: -18, stride: 0.9, ghost: 1 }, 'lin'],
        [350, { x: sdX(att, STRIKE_U), jump: 0, crouch: 0.54, lean: 0.46, wa: 0.82, hx: 25, hy: 8, stride: 0.6, ghost: 0.3, aura: 0.6 }, 'in'],
        [400, { crouch: 0.46, lean: 0.34, wa: 0.6, hx: 24, hy: 9, stride: 0.5, aura: 0.3 }, 'out'],
        [455, { crouch: 0.48, lean: 0.3, wa: 0.68 }, 'inout'],
        [820, { x: sdX(att, STRIKE_U + 22), crouch: 0.3, lean: 0.14, wa: 0.1, hx: 20, hy: 10, stride: 0, ghost: 0, aura: 0 }, 'inout'],
        [1180, { x: sdX(att, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0, aura: 0 }, 'inout']
      ]);
      var defHit = (def === 'R') ? dodgeEn : dodgeMe;
      var dKeys = [
        [0, {}],
        [100, { x: sdX(def, HOME_U), crouch: 0.42, lean: 0.1, wa: -1.08, hx: 16, hy: 2, two: 1, guard: 1, ghost: 0 }, 'out'],
        [340, { crouch: 0.44, lean: 0.12, wa: -1.1, guard: 1 }, 'inout']
      ];
      if (defHit) {
        dKeys.push([360, { x: sdX(def, DODGE_U), jump: 32, rot: -6.283, crouch: 0.6, lean: -0.2, wa: -0.4, two: 1, guard: 0, ghost: 1, flash: 0 }, 'out']);
        dKeys.push([620, { jump: 0, rot: 0, x: sdX(def, DODGE_U), crouch: 0.34, lean: 0.05, wa: -0.7, ghost: 0, stride: 0 }, 'in']);
        dKeys.push([920, { x: sdX(def, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, guard: 0, ghost: 0 }, 'inout']);
      } else {
        dKeys.push([355, { x: sdX(def, HOME_U + 4), crouch: 0.58, lean: -0.3, wa: -0.6, hx: 8, hy: 8, guard: 0.1, flash: 1, stride: -0.5 }, 'out']);
        dKeys.push([520, { x: sdX(def, HOME_U + 16), crouch: 0.46, lean: -0.18, wa: -0.52, flash: 0.25, stride: -0.4, ghost: 0.35 }, 'out']);
        dKeys.push([760, { x: sdX(def, HOME_U + 10), crouch: 0.3, lean: 0.05, wa: -0.72, flash: 0, stride: 0, ghost: 0 }, 'inout']);
        dKeys.push([1080, { x: sdX(def, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, guard: 0, stride: 0 }, 'inout']);
      }
      rigScript(def, dKeys);

      await waitUntil(T, 130);
      SFX.whoosh(); addDustAt(rigX(att), G.groundY + 1, 6, att === 'L' ? -0.6 : 0.6, 1);
      await waitUntil(T, 215);
      addDustAt(rigX(att), G.groundY + 1, 8, att === 'L' ? -0.9 : 0.9, 1.3);
      await waitUntil(T, 290);
      addSlash(att, 'heavy', aCol, aEnh);
      await waitUntil(T, 350);
      if (defHit) {
        SFX.whoosh(); addDustAt(rigX(def), G.groundY + 1, 8, def === 'L' ? -0.8 : 0.8, 1.2);
      } else {
        var cp1 = contactPoint(def);
        addSparks(cp1.x, cp1.y, 34, '#fbbf24', 430, 0, 620); addRing(cp1.x, cp1.y, 6, 130 * k, '#fb923c', 460, 5);
        addFlash('#f97316', 0.3, 120); hitStop(85); addShake(10, 340);
        addDustAt(rigX(def), G.groundY + 1, 12, def === 'L' ? -1 : 1, 1.4);
        SFX.clang(); SFX.hit(); SFX.boom(); floatText('방비 파쇄!', 50, 34, 'crit');
      }
      await waitUntil(T, 420);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 1000);
      if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
      else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
      return;
    }

    /* ─── 선수 필중 (속격 vs 강격) ─── */
    if (ct === '선수') {
      var qs = (myMove === '속격') ? 'L' : 'R', hs = other(qs);
      var qCol = qs === 'L' ? myColor : enColor, qEnh = qs === 'L' ? myEnh : enEnh;
      var hsHit = (hs === 'R') ? dodgeEn : dodgeMe;   // quick 공격을 강격 쪽이 회피?
      rigScript(qs, [
        [0, {}],
        [110, { x: sdX(qs, HOME_U), crouch: 0.62, lean: 0.32, wa: 0.55, hx: 6, hy: 16, two: 0, ox: 20, oy: 12, stride: -0.3, ghost: 0, aura: 0.2 }, 'out'],
        [195, { x: sdX(qs, HOME_U - 34), crouch: 0.44, lean: 0.5, wa: 0.2, hx: 14, hy: 8, two: 0, ox: -12, oy: 10, ghost: 1, stride: 0.9, aura: 0.4 }, 'in'],
        [255, { x: sdX(qs, STRIKE_U), crouch: 0.34, lean: 0.52, wa: 0.02, hx: 31, hy: 2, two: 0, ox: -14, oy: 8, ghost: 1, stride: 0.6, aura: 0.5 }, 'out'],
        [305, { x: sdX(qs, STRIKE_U), crouch: 0.34, lean: 0.5, wa: 0.03, hx: 31, hy: 2, ghost: 0.7 }, 'inout'],
        [375, { x: sdX(qs, STRIKE_U + 14), jump: 15, crouch: 0.5, lean: -0.12, wa: 0.25, hx: 22, hy: 8, ghost: 0.6, stride: 0 }, 'out'],
        [500, { x: sdX(qs, HOME_U - 14), jump: 0, crouch: 0.24, lean: 0.06, wa: -0.4, hx: 20, hy: 10, two: 1, ox: 4, oy: 14, ghost: 0, aura: 0 }, 'in'],
        [800, { x: sdX(qs, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']
      ]);
      var hKeys = [
        [0, {}],
        [120, { x: sdX(hs, HOME_U), crouch: 0.44, lean: -0.12, wa: -2.5, hx: 11, hy: -21, two: 1, stride: -0.3, ghost: 0 }, 'out']
      ];
      if (hsHit) {
        hKeys.push([255, { x: sdX(hs, DODGE_U), jump: 32, rot: -6.283, crouch: 0.6, lean: -0.2, wa: -0.4, two: 1, ghost: 1, flash: 0, stride: 0 }, 'out']);
        hKeys.push([540, { jump: 0, rot: 0, x: sdX(hs, DODGE_U), crouch: 0.34, lean: 0.05, wa: -0.7, ghost: 0 }, 'in']);
        hKeys.push([840, { x: sdX(hs, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']);
      } else {
        hKeys.push([250, { flash: 1, lean: -0.42, crouch: 0.36, wa: -2.7, hx: 6, hy: -14, stride: -0.4, jump: 0 }, 'out']);
        hKeys.push([345, { x: sdX(hs, HOME_U + 12), lean: -0.32, crouch: 0.44, wa: -2.4, flash: 0.2, stride: -0.5, ghost: 0.3 }, 'out']);
        hKeys.push([580, { x: sdX(hs, HOME_U + 6), crouch: 0.3, lean: 0.05, wa: -1.0, flash: 0, stride: 0, ghost: 0 }, 'inout']);
        hKeys.push([920, { x: sdX(hs, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']);
      }
      rigScript(hs, hKeys);

      await waitUntil(T, 100); SFX.whoosh();
      await waitUntil(T, 195); addDustAt(rigX(qs), G.groundY + 1, 8, qs === 'L' ? -1 : 1, 1.3);
      await waitUntil(T, 235); addSlash(qs, 'quick', qCol, qEnh); SFX.whoosh();
      await waitUntil(T, 262);
      if (hsHit) {
        SFX.whoosh(); addDustAt(rigX(hs), G.groundY + 1, 8, hs === 'L' ? -0.8 : 0.8, 1.2);
      } else {
        var cp2 = contactPoint(hs);
        addSparks(cp2.x, cp2.y, 24, '#67e8f9', 340, 0, 520); addRing(cp2.x, cp2.y, 5, 80 * k, '#67e8f9', 320, 3);
        hitStop(70); addShake(8, 280); addFlash('#ffffff', 0.3, 100);
        SFX.hit(); SFX.clang(); floatText('선수 필중!', 50, 34, 'crit');
        addDustAt(rigX(hs), G.groundY + 1, 8, hs === 'L' ? -1 : 1, 1.1);
      }
      await waitUntil(T, 330); applyDuelNumbers(ev, newState);
      await waitUntil(T, 380); addDustAt(rigX(qs), G.groundY + 1, 4, qs === 'L' ? -0.6 : 0.6, 1);
      await waitUntil(T, 900);
      if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
      else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
      return;
    }

    /* ─── 반격 (방비 vs 속격) ─── */
    if (ct === '반격') {
      var gsr = (myMove === '방비') ? 'L' : 'R', qa = other(gsr);
      var gCol = gsr === 'L' ? myColor : enColor, gEnh = gsr === 'L' ? myEnh : enEnh;
      var qaDodgedByGuard = (gsr === 'R') ? dodgeEn : dodgeMe;  // 방비 쪽이 속격을 회피
      rigScript(qa, [
        [0, {}],
        [110, { x: sdX(qa, HOME_U), crouch: 0.6, lean: 0.3, wa: 0.55, hx: 6, hy: 16, two: 0, ox: 20, oy: 12, stride: -0.3, ghost: 0, aura: 0.2 }, 'out'],
        [200, { x: sdX(qa, HOME_U - 30), crouch: 0.44, lean: 0.5, wa: 0.2, hx: 14, hy: 8, ox: -12, oy: 10, ghost: 1, stride: 0.9 }, 'in'],
        [270, { x: sdX(qa, STRIKE_U), crouch: 0.34, lean: 0.5, wa: 0.05, hx: 31, hy: 2, ghost: 1, stride: 0.6, aura: 0.4 }, 'out'],
        [335, { x: sdX(qa, STRIKE_U + 10), crouch: 0.4, lean: -0.3, wa: -0.4, hx: 14, hy: 8, ghost: 0.4, stride: -0.4 }, 'out'],
        [565, { x: sdX(qa, HOME_U + 16), crouch: 0.42, lean: -0.5, wa: -0.9, hx: 10, hy: 10, flash: 1, stride: -0.5, ghost: 0.4 }, 'out'],
        [680, { x: sdX(qa, HOME_U + 24), lean: -0.3, crouch: 0.5, wa: -0.8, flash: 0.25, stride: -0.5, ghost: 0.2 }, 'out'],
        [920, { x: sdX(qa, HOME_U + 12), lean: 0.02, crouch: 0.3, wa: -0.78, flash: 0, stride: 0, ghost: 0 }, 'inout'],
        [1260, { x: sdX(qa, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']
      ]);
      var gKeys = [
        [0, {}],
        [90, { x: sdX(gsr, HOME_U), crouch: 0.44, lean: 0.1, wa: -1.08, hx: 16, hy: 2, two: 1, guard: 1, ghost: 0 }, 'out'],
        [270, { crouch: 0.5, lean: -0.04, wa: -1.15, hx: 16, hy: 2, guard: 1 }, 'out']
      ];
      if (qaDodgedByGuard) {
        gKeys.push([300, { x: sdX(gsr, HOME_U + 10), jump: 26, rot: -6.283, crouch: 0.55, lean: -0.15, wa: -0.5, guard: 0.3, ghost: 1 }, 'out']);
        gKeys.push([480, { x: sdX(gsr, HOME_U), jump: 0, rot: 0, crouch: 0.46, lean: 0.02, wa: -1.5, hx: 8, hy: -8, guard: 0.4, two: 1, ghost: 0 }, 'in']);
      } else {
        gKeys.push([330, { x: sdX(gsr, HOME_U), crouch: 0.52, lean: -0.12, wa: -1.6, hx: 8, hy: -8, two: 1, guard: 0.5, stride: -0.3 }, 'out']);
      }
      gKeys.push([430, { x: sdX(gsr, HOME_U + 4), crouch: 0.5, lean: -0.16, wa: -1.9, hx: 11, hy: -17, guard: 0.25, stride: -0.4, ghost: 0 }, 'out']);
      gKeys.push([540, { x: sdX(gsr, HOME_U - 40), jump: 6, crouch: 0.3, lean: 0.46, wa: 0.55, hx: 26, hy: 6, ox: -8, oy: 10, guard: 0, stride: 0.9, ghost: 1, aura: 0.4 }, 'in']);
      gKeys.push([600, { crouch: 0.34, lean: 0.4, wa: 0.75, jump: 0, stride: 0.55, ghost: 0.3 }, 'out']);
      gKeys.push([860, { x: sdX(gsr, HOME_U - 26), crouch: 0.28, lean: 0.1, wa: -0.1, hx: 20, hy: 10, stride: 0, ghost: 0, aura: 0 }, 'inout']);
      gKeys.push([1180, { x: sdX(gsr, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']);
      rigScript(gsr, gKeys);

      await waitUntil(T, 100); SFX.whoosh();
      await waitUntil(T, 200); addDustAt(rigX(qa), G.groundY + 1, 8, qa === 'L' ? -1 : 1, 1.2);
      await waitUntil(T, 250); addSlash(qa, 'quick', qa === 'L' ? myColor : enColor, qa === 'L' ? myEnh : enEnh);
      await waitUntil(T, 275);
      if (qaDodgedByGuard) {
        SFX.whoosh(); addDustAt(rigX(gsr), G.groundY + 1, 8, gsr === 'L' ? -0.8 : 0.8, 1.2);
        floatText('회피!', gsr === 'L' ? 30 : 70, 28, 'miss');
      } else {
        var cp3 = contactPoint(gsr);
        SFX.parry(); hitStop(60); addShake(5, 220); addRing(cp3.x, cp3.y, 6, 70 * k, '#93c5fd', 340, 3);
        addSparks(cp3.x, cp3.y, 18, '#bfdbfe', 280, 0, 480); addFlash('#93c5fd', 0.22, 100);
      }
      await waitUntil(T, 500); addSlash(gsr, 'heavy', gCol, gEnh); SFX.whoosh();
      await waitUntil(T, 560);
      var cp4 = contactPoint(qa);
      addSparks(cp4.x, cp4.y, 22, '#bfdbfe', 340, 0, 520); addRing(cp4.x, cp4.y, 5, 90 * k, '#93c5fd', 360, 3);
      SFX.clang(); SFX.hit(); hitStop(70); addShake(8, 280); addFlash('#93c5fd', 0.26, 120);
      floatText('반격!', 50, 34, 'skill');
      addDustAt(rigX(qa), G.groundY + 1, 8, qa === 'L' ? -1 : 1, 1.2);
      await waitUntil(T, 640);
      applyDuelNumbers(ev, newState);
      await waitUntil(T, 1000);
      if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
      else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
      return;
    }

    /* ─── 안전망: 일반 타격 ─── */
    var atkSide = (myMove === '강격' || myMove === '속격' || myMove === '필살기') ? 'L' : 'R';
    var dSide = other(atkSide);
    var atkCol = atkSide === 'L' ? myColor : enColor;
    rigScript(atkSide, [
      [0, {}],
      [120, { x: sdX(atkSide, HOME_U - 2), crouch: 0.46, lean: -0.1, wa: -2.3, hx: 11, hy: -20, two: 1, stride: -0.3 }, 'out'],
      [220, { x: sdX(atkSide, HOME_U - 30), crouch: 0.24, lean: 0.34, wa: -2.0, hx: 6, hy: -18, jump: 10, stride: 0.85, ghost: 1, aura: 0.4 }, 'in'],
      [300, { x: sdX(atkSide, STRIKE_U), crouch: 0.4, lean: 0.46, wa: 0.6, hx: 25, hy: 8, jump: 0, stride: 0.6, ghost: 0.3 }, 'out'],
      [380, { crouch: 0.46, lean: 0.32, wa: 0.66, hx: 24, hy: 9, aura: 0.3 }, 'out'],
      [520, { x: sdX(atkSide, STRIKE_U + 8), crouch: 0.44, lean: 0.28, wa: 0.36, hx: 24, hy: 9, stride: 0.45, ghost: 0.3 }, 'out'],
      [800, { x: sdX(atkSide, STRIKE_U + 22), crouch: 0.3, lean: 0.14, wa: 0.1, hx: 20, hy: 10, stride: 0, ghost: 0, aura: 0 }, 'inout'],
      [1150, { x: sdX(atkSide, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']
    ]);
    var dodgeDef2 = (dSide === 'R') ? dodgeEn : dodgeMe;
    if (dodgeDef2) {
      rigScript(dSide, [
        [0, {}],
        [230, { x: sdX(dSide, HOME_U), crouch: 0.4, lean: 0.08, wa: -1.0, hx: 16, hy: 6, two: 1, guard: 0.5 }, 'out'],
        [300, { x: sdX(dSide, DODGE_U), jump: 32, rot: -6.283, crouch: 0.6, lean: -0.2, wa: -0.4, two: 1, ghost: 1, guard: 0 }, 'out'],
        [560, { jump: 0, rot: 0, x: sdX(dSide, DODGE_U), crouch: 0.34, lean: 0.05, wa: -0.7, ghost: 0 }, 'in'],
        [880, { x: sdX(dSide, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, stride: 0, ghost: 0 }, 'inout']
      ]);
    } else {
      rigScript(dSide, [
        [0, {}],
        [230, { x: sdX(dSide, HOME_U), crouch: 0.4, lean: 0.08, wa: -1.0, hx: 16, hy: 6, two: 1, guard: 0.5 }, 'out'],
        [300, { x: sdX(dSide, HOME_U + 4), crouch: 0.52, lean: -0.34, wa: -0.62, hx: 10, hy: 8, guard: 0.1, flash: 1, stride: -0.4 }, 'out'],
        [420, { x: sdX(dSide, HOME_U + 14), crouch: 0.44, lean: -0.2, wa: -0.6, flash: 0.2, stride: -0.4, ghost: 0.3 }, 'out'],
        [700, { x: sdX(dSide, HOME_U + 8), crouch: 0.3, lean: 0.05, wa: -0.72, flash: 0, stride: 0, ghost: 0 }, 'inout'],
        [1000, { x: sdX(dSide, HOME_U), crouch: 0.16, lean: 0.06, wa: -0.78, hx: 20, hy: 10, two: 1, guard: 0, stride: 0, ghost: 0 }, 'inout']
      ]);
    }
    await waitUntil(T, 120); SFX.whoosh();
    await waitUntil(T, 220); addDustAt(rigX(atkSide), G.groundY + 1, 8, atkSide === 'L' ? -0.9 : 0.9, 1.2);
    await waitUntil(T, 290); addSlash(atkSide, myMove === '속격' || enMove === '속격' ? 'quick' : 'heavy', atkCol, atkSide === 'L' ? myEnh : enEnh);
    await waitUntil(T, 330);
    if (dodgeDef2) { SFX.whoosh(); addDustAt(rigX(dSide), G.groundY + 1, 8, dSide === 'L' ? -0.8 : 0.8, 1.2); }
    else {
      var cp5 = contactPoint(dSide);
      addSparks(cp5.x, cp5.y, 24, '#fca5a5', 340, 0, 520); addRing(cp5.x, cp5.y, 5, 90 * k, '#fca5a5', 340, 3);
      hitStop(70); addShake(8, 280); addFlash('#ffffff', 0.28, 100); SFX.hit();
    }
    await waitUntil(T, 420); applyDuelNumbers(ev, newState);
    await waitUntil(T, 980);
    if (finished) { finishAnim(ev); await waitUntil(T, 1500); }
    else { $('cueBox').textContent = ev.enemy_cue || ''; $('roundBadge').textContent = 'ROUND ' + (newState.duel.round || (ev.round + 1)); }
  }

  async function doDuelStart(tier, opponent) {
    if (S.busy) { return; }
    S.busy = true; ac();
    var d = await api('/전장/duel/start', { tier: tier || '', opponent: opponent || '' });
    S.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || '도전할 수 없습니다.'; SFX.tick(); return; }
    S.state = d.state; clearVFX(); resetRigsForNewDuel(); renderAll();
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
    if (d.event) { await playDuelEvent(d.event, d.state); renderAll(); }
    else { S.state = d.state; renderAll(); }
  }

  /* ── 적벽 화계 애니메이션 ── */
  function showFireResult(text, color) {
    var el = $('fireResult'); el.textContent = text; el.style.color = color;
    el.classList.remove('show'); void el.offsetWidth; el.classList.add('show');
  }
  async function fireAnim(ev) {
    var w = $('fireStage').clientWidth || 400, h = $('fireStage').clientHeight || 200;
    if (ev.turn === 1) {
      var mv = ev.my_move;
      if (mv === '기우제') {
        SFX.rain();
        for (var i = 0; i < 46; i++) { VFX.rain.push({ x: rnd(0, w), y: rnd(0, h), t0: performance.now() + rnd(0, 300), dur: rnd(600, 1100) }); }
        FIRE_WIND.target = -0.42; FIRE_WIND.strength = 1;
        addRing(w / 2, h * 0.3, 8, 130, '#7dd3fc', 700, 3);
        addFlash('#38bdf8', 0.18, 240);
        await sleep(520);
      } else if (mv === '연환계') {
        SFX.clang();
        for (var k = 0; k < 6; k++) { addRing(w * (0.15 + k * 0.14), h * (0.55 + (k % 2) * 0.08), 4, 44, '#fbbf24', 520 + k * 60, 3); }
        addSparks(w / 2, h * 0.62, 24, '#fbbf24', 220);
        await sleep(480);
      } else {
        SFX.whoosh();
        for (var b = 0; b < 5; b++) { addSparks(w * (0.2 + b * 0.16), h * (0.55 + (b % 2) * 0.1), 8, '#a5b4fc', 150); }
        addFlash('#6366f1', 0.12, 200);
        await sleep(380);
      }
      return;
    }
    var eff = ev.effect;
    if (ev.win && eff === 'fire') {
      SFX.arrow(); setFireWind('동남풍');
      for (var a = 0; a < 36; a++) {
        VFX.arrows.push({
          x0: w * rnd(-0.3, 0.25), y0: h * rnd(-0.1, 0.2), x1: w * rnd(0.45, 1.02), y1: h * rnd(0.5, 0.98),
          arc: rnd(60, 150), t0: performance.now() + a * 32, dur: rnd(320, 520), boomed: false
        });
      }
      for (var e2 = 0; e2 < 26; e2++) { addSparks(rnd(w * 0.35, w), rnd(h * 0.5, h), 10, '#fdba74', 200); }
      for (var r2 = 0; r2 < 5; r2++) { addRing(rnd(w * 0.4, w * 0.95), rnd(h * 0.5, h * 0.95), 6, rnd(70, 150), '#fb923c', 600 + r2 * 120, 4); }
      addShake(9, 600); addFlash('#f97316', 0.28, 300); SFX.boom();
      await sleep(1900);
      showFireResult('파괴방지권 +1장!', '#fde047');
      if (ev.reward && ev.reward.win) { SFX.win(); }
    } else if (ev.win && eff === 'water') {
      SFX.wave(); addFlash('#22d3ee', 0.22, 220);
      for (var wv = 0; wv < 3; wv++) { VFX.waves.push({ t0: performance.now() + wv * 180, dur: 1100 + wv * 80, dir: 1 }); }
      for (var sp2 = 0; sp2 < 22; sp2++) { addSparks(rnd(0, w), rnd(h * 0.4, h), 10, '#67e8f9', 220); }
      addShake(7, 520);
      await sleep(1400);
      showFireResult('수공 대성공!', '#67e8f9'); SFX.win();
    } else if (ev.win && eff === 'ambush') {
      SFX.ambush();
      for (var bl = 0; bl < 9; bl++) {
        VFX.blades.push({ x0: rnd(w * 0.3, w * 0.9), y0: rnd(h * 0.2, h * 0.6), x1: rnd(w * 0.3, w * 0.9), y1: rnd(h * 0.45, h * 0.85), color: bl % 2 ? '#c084fc' : '#f472b6', t0: performance.now() + bl * 70, dur: 480 });
      }
      addFlash('#a855f7', 0.2, 200); addShake(6, 380);
      await sleep(1200);
      showFireResult('매복 대성공!', '#c084fc'); SFX.win();
    } else {
      if (eff === 'fire_back' || eff === 'fire_smoke') { SFX.arrow(); addFlash('#7f1d1d', 0.25, 260); addSparks(w * 0.2, h * 0.6, 14, '#f87171', 140); }
      else if (eff === 'water_back' || eff === 'water_fail') { SFX.wave(); addFlash('#475569', 0.2, 240); }
      else if (eff === 'ambush_fail') { addFlash('#334155', 0.2, 200); }
      else { addFlash('#334155', 0.2, 200); }
      addShake(4, 260);
      await sleep(700);
      showFireResult('실패…', '#94a3b8'); SFX.lose();
    }
  }
  async function doFireStart() {
    if (S.busy) { return; }
    S.busy = true; ac();
    var d = await api('/전장/fire/start', {});
    S.busy = false;
    if (!d.ok) { $('fireLog').textContent = d.error || ''; SFX.tick(); return; }
    S.state = d.state; renderAll(); SFX.whoosh();
  }
  async function doFireMove(move) {
    if (S.busy) { return; }
    S.busy = true; ac();
    var d = await api('/전장/fire/move', { move: move });
    S.busy = false;
    if (!d.ok) { $('fireLog').textContent = d.error || ''; SFX.tick(); return; }
    await fireAnim(d.event);
    S.state = d.state; renderAll();
    if (d.event && d.event.log_lines) { $('fireLog').textContent = d.event.log_lines.join('\\n'); }
  }
  async function doFireExtra() {
    if (S.busy) { return; }
    S.busy = true;
    var d = await api('/전장/fire/extra', {});
    S.busy = false;
    if (!d.ok) { $('fireLog').textContent = d.error || ''; return; }
    S.state = d.state; renderAll(); $('fireLog').textContent = d.message || ''; SFX.tick();
  }
  async function doSummon() {
    if (S.busy) { return; }
    S.busy = true;
    var d = await api('/전장/summon', {});
    S.busy = false;
    if (!d.ok) { $('duelLog').textContent = d.error || ''; return; }
    S.state = d.state; renderAll(); $('duelLog').textContent = d.message || '';
    SFX.win(); addFlash('#fde68a', 0.35, 400);
  }

  /* ── 이벤트 바인딩 ── */
  function bind() {
    document.querySelectorAll('.tab').forEach(function (t) { t.addEventListener('click', function () { showTab(t.getAttribute('data-tab')); }); });
    $('bHeavy').addEventListener('click', function () { doDuelMove('강격'); });
    $('bGuard').addEventListener('click', function () { doDuelMove('방비'); });
    $('bQuick').addEventListener('click', function () { doDuelMove('속격'); });
    $('bUlt').addEventListener('click', function () { doDuelMove('필살기'); });
    $('bForfeit').addEventListener('click', doDuelForfeit);
    $('bNewDuel').addEventListener('click', function () { $('duelPicker').classList.remove('hidden'); $('duelControls').classList.add('hidden'); });
    document.addEventListener('click', function (e) {
      var t = e.target.closest ? e.target.closest('[data-tier]') : null;
      if (t) { doDuelStart(t.getAttribute('data-tier'), ''); return; }
      var o = e.target.closest ? e.target.closest('[data-opp]') : null;
      if (o) { doDuelStart('', o.getAttribute('data-opp')); return; }
      var f = e.target.closest ? e.target.closest('[data-fire]') : null;
      if (f) { ac(); doFireMove(f.getAttribute('data-fire')); return; }
    });
    $('bFireStart').addEventListener('click', doFireStart);
    var bs = $('bSummon');
    if (bs) { bs.addEventListener('click', doSummon); }
    $('bFireExtra').addEventListener('click', doFireExtra);
    $('sndBtn').addEventListener('click', function () { S.sound = !S.sound; $('sndBtn').textContent = S.sound ? '🔊' : '🔇'; if (S.sound) { ac(); SFX.tick(); } });
    window.addEventListener('resize', function () { lastCssW = 0; ARENA_BG.cv = null; });
  }

  function boot() {
    initRigs();
    duelCv = $('duelCanvas'); duelCtx = duelCv.getContext('2d');
    fireCv = $('fireCanvas'); fireCtx = fireCv.getContext('2d');
    initAmbient(AMB.fire, 56);
    bind();
    requestAnimationFrame(loop);
    loadState().then(function () {
      if (S.state && S.state.duel && S.state.duel.active) {
        var d = S.state.duel;
        $('duelLog').textContent = (d.enemy_cue || '') + '\\nROUND ' + (d.round || 1) + ' — 무공을 고르십시오.';
      }
      if (S.state && S.state.fire && S.state.fire.scenario) {
        setFireWind(S.state.fire.scenario.wind);
      }
    });
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', boot); } else { boot(); }
})();

</script>
</body>
</html>"""


def _arena_html_login(msg=None, name_value=""):
    html_text = ARENA_LOGIN_TEMPLATE
    if msg:
        html_text = html_text.replace("{% if msg %}<div class=\"flash err\">{{ msg }}</div>{% endif %}",
                                      f"<div class=\"flash err\">{html_lib.escape(str(msg))}</div>")
    else:
        html_text = html_text.replace("{% if msg %}<div class=\"flash err\">{{ msg }}</div>{% endif %}", "")
    html_text = html_text.replace("{{ name_value }}", html_lib.escape(str(name_value or "")))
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
            return Response(_arena_html_login(msg=msg), mimetype="text/html",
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
    resp = redirect(ARENA_PATH, code=302)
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
        ok, res = duel_round(player, move, now)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, event=res)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/duel/forfeit", methods=["POST"])
def arena_duel_forfeit():
    def _fn(db, uid, player, now, body):
        ok, res = duel_forfeit(player, now)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, event=res)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/fire/start", methods=["POST"])
def arena_fire_start():
    def _fn(db, uid, player, now, body):
        ok, res = fire_start(player, now)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/fire/move", methods=["POST"])
def arena_fire_move():
    def _fn(db, uid, player, now, body):
        move = str(body.get("move") or "").strip()
        ok, res = fire_move(player, move, now)
        if not ok:
            return 200, {"ok": False, "error": res, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, event=res)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/fire/extra", methods=["POST"])
def arena_fire_extra():
    def _fn(db, uid, player, now, body):
        ok, msg = fire_buy_extra(player, now)
        if not ok:
            return 200, {"ok": False, "error": msg, "csrf": trade_csrf_token(_get_trade_secret(db, create=True), request.cookies.get(TRADE_COOKIE_NAME, "")), "state": _arena_public_state(db, uid, player, now)}
        return 200, _arena_state_payload(db, uid, player, now, message=msg)
    return _arena_handle(_fn)


@app.route(ARENA_PATH + "/summon", methods=["POST"])
def arena_summon():
    def _fn(db, uid, player, now, body):
        tickets = max(0, _safe_int(player.get("general_tickets", 0), 0))
        if tickets <= 0:
            return 200, {"ok": False, "error": "장군 소환권이 없습니다 — 2티어 +20강 달성 시 1장 획득합니다.", "state": _arena_public_state(db, uid, player, now)}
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
        else:
            gens[gname] = {"stars": 0, "level": 1, "xp": 0}
            if not active_general_name(player):
                player["active_general"] = gname
            msg = f"👑 [{g['grade']}] {gname} 소환! 전용 스킬 「{g['skill']}」 — {g['skill_desc']}"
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



FALLBACK_TEXT = (
    "주군, 아직 정해지지 않은 군령입니다. '튜토리얼'을 명하시면 천하 경영의 도리를 아뢰겠습니다.\n\n"
    "주요 군령: 튜토리얼 · 내정보 · 검강화 · 파방강화 · 검판매 · 진급 · 모병 · 영지목록 · 영지점령 · 영지강화 · 영지쟁탈 · 보급 · 보급로 · 약탈 · 출석 · 의뢰 · 토벌 · 방지권 · 파방 · 둔전 · 군량 · 채굴 · 대장간 · 명장 공방 · 전쟁 · 미션 · 확률표 · 랭킹 · 거래소 · 군령 · /지도"
    "\n"
    "신규 군령: 장군(명장 22인) · 장군 소환 · 장군 훈련 · 환생 · 천하비무(천하비무 초급/중급/상급/여포/유저이름) · 천하비무 랭킹 · 화계(적벽 화계) · /전장"
)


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

    # ── [v1.8.0] ⚔️ 천하비무 · 🔥 적벽 화계 · 👑 명장 · 환생 · 🏆 천하비무 시즌 랭킹 ──
    compact_top = "".join(u.split())
    # 진행 중인 천하비무의 무공 — 대결이 활성일 때만 최우선 처리
    if _duel_active(player.get("duel_session")) and compact_top in ("강격", "방비", "속격", "필살기", "검기"):
        ok, res = duel_round(player, compact_top, now)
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
    # 🔥 적벽 화계 — 2턴 전술
    if compact_top in ("화계", "적벽", "적벽화계"):
        return _cmd_fire(db, player, now, "")
    if compact_top in ("화계추가", "화계추가하기", "적벽추가"):
        return _cmd_fire(db, player, now, "추가")
    if compact_top in ("연환계", "위장퇴각", "기우제", "수공", "매복", "화공"):
        return _cmd_fire(db, player, now, compact_top)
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

    if u in ("보급", "군량보급", "군자금"):
        return _cmd_supply(db, player, now)

    if u in ("보급로", "보급선", "수송로"):
        return _cmd_routes(db, player, now)

    if u == "약탈" or u.startswith("약탈 "):
        return _cmd_pillage(db, player, now, u[2:].strip())

    if u in ("연습전", "전쟁 연습", "연습"):
        return _cmd_practice(db, player, now)

    if u == "전쟁" or u.startswith("전쟁 "):
        rest = u[2:].strip()
        return _cmd_war(db, player, uid, now, rest.split() if rest else [])

    if u in ("미션", "3국", "삼국", "3국미션", "삼국미션"):
        return _cmd_mission(db, player, now)

    if u in ("확률표", "확률", "강화확률", "확률표시"):
        return _cmd_rates(db, player, now)

    if u in ("랭킹", "순위", "ranking", "랭크"):
        return _cmd_ranking(db, player, now)

    # ── v1.1.0 수급처 확장 명령 (출석 · 의뢰/순찰 · 토벌 · 방지권) ──
    compact = "".join(u.split())

    # ── [v1.7.0] 병종 분배·삼각상성 — '병력' 현황 · '창병/방패병/궁수 <수|전부>' · '병력 재배치' ──
    if compact in ("병력", "병종", "편성", "병력현황"):
        return _cmd_troops_menu(db, player, now)
    if compact in ("병력재배치", "재배치", "병종초기화", "병력초기화"):
        return _cmd_troop_reset(db, player, now)
    troop_assign = _parse_troop_assign(u)
    if troop_assign is not None:
        return _cmd_troop_assign(db, player, now, troop_assign[0], troop_assign[1])

    # ── [v1.6.0] 명장 공방 — 공방·제작·도감 계열 + (세션 활성 시만) 맨몸 단축 명령 (대장간과 별개) ──
    ws_resp = _route_workshop(player, compact, now)
    if ws_resp is not None:
        return ws_resp

    # ── [v1.5.0] 웹 거래소 안내 명령 (/거래소 · 상단 · 시장) ──
    if compact in ("거래소", "상단", "시장"):
        return _cmd_trade(db, player, uid, now)
    if compact in ("출석", "출석체크", "출첵", "일일출석"):
        return _cmd_attendance(db, player, now)

    if compact in ("의뢰", "의뢰소", "일일의뢰", "순찰", "순찰의뢰"):
        return _cmd_patrol(db, player, now, "")
    for prefix in ("의뢰소", "의뢰", "수주", "순찰"):
        if compact.startswith(prefix) and len(compact) > len(prefix):
            return _cmd_patrol(db, player, now, compact[len(prefix):])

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
    if compact == "군량의뢰":
        return _cmd_food_commission(db, player, now)
    if compact == "군량토벌":
        return _cmd_food_raid(db, player, now)
    if compact == "군량환전":
        return _cmd_food_exchange(db, player, now)

    if compact in ("채굴", "광산", "제련"):
        return _cmd_mine(db, player, now)
    if compact in ("대장간", "현철"):
        return _cmd_smith_menu(db, player, now)
    if compact in ("철파방강화", "파방철강화"):
        return _cmd_enhance(db, player, now, use_protection=True, free_with_iron=True)
    if compact in ("철강화", "현철강화", "무료강화"):
        return _cmd_enhance(db, player, now, free_with_iron=True)
    if compact in ("파방제작", "방지권제작", "대장간파방"):
        return _cmd_craft_ticket(db, player, now)
    if compact in ("숫돌", "연마", "대장간숫돌"):
        return _cmd_whetstone(db, player, now)

    if compact in ("방지권", "파괴방지권", "파괴방지", "보호권", "파방"):
        return _cmd_protect(db, player, now, "")
    for prefix in ("파괴방지권", "방지권", "파괴방지", "보호권", "파방"):
        if compact.startswith(prefix) and len(compact) > len(prefix):
            return _cmd_protect(db, player, now, compact[len(prefix):])

    if compact in ("토벌", "보스", "던전", "토벌메뉴"):
        return _cmd_raid_menu(db, player, now)
    for prefix in ("토벌", "보스", "던전"):
        if compact.startswith(prefix) and len(compact) > len(prefix):
            tier = compact[len(prefix):]
            return _cmd_raid(db, player, now, tier)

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
