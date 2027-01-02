#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
삼국의 서막 — 자동 검증 스크립트 (표준 라이브러리 unittest만 사용)

실행:  python3 samguk-bot/test_app.py      (또는  cd samguk-bot && python3 test_app.py)

검증 항목 (플랜 2·4단계 전체):
  영지 15개·위계 / 무기 5종·설명 100개 중복 없음 / 확률 합계 100·19→20 5/75/20·하락 없음
  보급 500만·하루 3회(KST 자정) / 약탈 3회+보급로 / 강화 비용 최대 400만 / 판매가 20강 4억(v2.10.1 2배)
  영지 강화 1,000만 고정·최대 10강 / 모병 10명 500만 / 2티어 강등 없음
  전쟁 2일 3회·승리 영지+1억·패배 영지 상실+검 파괴·전투력 무관·가짜 유저 없음·연습전 분리
  3국 미션 점수 / 랜덤 이름 중복 없음·조합 수 / 모든 basicCard 썸네일 https(2461 방지)
  /img/*.png · /territory-img/*.svg · /map-banner.svg · /지도 · /health · /
  game_save.json 원자적 저장(임시파일→replace) · 스레드 락 동시성 · 재로딩
  일부 명령어 별칭 · 슬래시 입력 · 카카오 v2.0 응답 한도(outputs≤3, 제목≤50, 설명≤230 등)
"""

import copy
import datetime
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

os.environ["DISABLE_FONT_DOWNLOAD"] = "1"  # 테스트 중 외부 다운로드 금지
import app as samguk  # noqa: E402

KST = samguk.KST
BASE_HEADERS = {
    "X-Forwarded-Proto": "https",
    "X-Forwarded-Host": "samguk-bot-1.onrender.com",
}
ENV_KEYS_TO_CLEAR = [
    "PUBLIC_BASE_URL", "SWORD_IMAGE_URL", "MAP_IMAGE_URL", "KOREAN_FONT_PATH",
    "KOREAN_FONT_URL", "DISABLE_FONT_DOWNLOAD",
    "UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "UPSTASH_DB_KEY",
] + [t["env_key"] for t in samguk.TERRITORIES]


def fixed_ts(y=2026, m=12, d=26, hh=12, mm=0):
    return int(datetime.datetime(y, m, d, hh, mm, tzinfo=KST).timestamp())


class SamgukTestCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="samguk_test_")
        self._orig_save = samguk.SAVE_FILE
        self._orig_rng = samguk._rng
        self._orig_now = samguk.now_ts
        self._orig_state = dict(samguk._FONT_STATE)
        self._orig_env = {k: os.environ.get(k) for k in ENV_KEYS_TO_CLEAR}

        for k in ENV_KEYS_TO_CLEAR:
            os.environ.pop(k, None)
        os.environ["DISABLE_FONT_DOWNLOAD"] = "1"

        samguk.SAVE_FILE = os.path.join(self.tmpdir, "game_save.json")
        samguk.reset_storage_state()
        self.now = fixed_ts()
        samguk.now_ts = lambda: self.now
        self.client = samguk.app.test_client()

    def tearDown(self):
        samguk.reset_storage_state()
        samguk.SAVE_FILE = self._orig_save
        samguk._rng = self._orig_rng
        samguk.now_ts = self._orig_now
        samguk._FONT_STATE.clear()
        samguk._FONT_STATE.update(self._orig_state)
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # ── 도우미 ──────────────────────────────────────────────────────────────
    def assert_skill_format(self, data):
        """카카오 i OpenBuilder v2.0 + 공식 한도 + 2461(thumbnail 필수) 방어 검증"""
        self.assertEqual(data.get("version"), "2.0")
        template = data.get("template")
        self.assertIsInstance(template, dict)
        outputs = template.get("outputs")
        self.assertIsInstance(outputs, list)
        self.assertTrue(1 <= len(outputs) <= 3, f"outputs 1~3개여야 함: {len(outputs)}")
        for o in outputs:
            self.assertEqual(len(o), 1, f"output은 컴포넌트 1개: {o.keys()}")
            kind = next(iter(o))
            body = o[kind]
            if kind == "simpleText":
                self.assertIn("text", body)
                self.assertTrue(0 < len(body["text"]) <= 1000, "simpleText 1,000자 제한")
            elif kind == "basicCard":
                self.assertIn("title", body)
                self.assertLessEqual(len(body.get("title", "")), 50, "basicCard title ≤ 50자")
                self.assertLessEqual(len(body.get("description", "")), 230, "basicCard description ≤ 230자")
                thumb = body.get("thumbnail")
                self.assertIsInstance(thumb, dict, "basicCard.thumbnail 필수 (2461 오류 방지)")
                url = thumb.get("imageUrl")
                self.assertIsInstance(url, str)
                self.assertTrue(url.startswith("https://"), f"thumbnail.imageUrl 은 https 여야 함: {url!r}")
                self.assertGreater(len(url), 12)
                for b in body.get("buttons", []):
                    self.assertLessEqual(len(b.get("label", "")), 8)
                    if b.get("action") == "webLink":
                        self.assertTrue(b.get("webLinkUrl", "").startswith("https://"))
            else:
                self.fail(f"예상치 못한 컴포넌트: {kind}")
        qrs = template.get("quickReplies") or []
        self.assertLessEqual(len(qrs), 10)
        for q in qrs:
            self.assertEqual(q.get("action"), "message")
            self.assertTrue(q.get("label"))
            self.assertLessEqual(len(q["label"]), 14)

    def post(self, text, uid="user-1", headers=None, expect_ok=True):
        h = dict(BASE_HEADERS)
        if headers is not None:
            h = headers
        r = self.client.post(
            "/webhook",
            json={"userRequest": {"utterance": text, "user": {"id": uid}}},
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertIsNotNone(data)
        self.assert_skill_format(data)
        return data

    @staticmethod
    def all_text(data) -> str:
        out = []
        for o in data["template"]["outputs"]:
            if "simpleText" in o:
                out.append(o["simpleText"]["text"])
            elif "basicCard" in o:
                c = o["basicCard"]
                out.append(c.get("title", ""))
                out.append(c.get("description", ""))
                out.extend(b.get("label", "") for b in c.get("buttons", []))
        return "\n".join(out)

    @staticmethod
    def cards(data):
        return [o["basicCard"] for o in data["template"]["outputs"] if "basicCard" in o]

    def load_save(self):
        with open(samguk.SAVE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def edit_db(self, fn):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            fn(db)
            samguk.save_db(db)

    def set_player(self, uid, **fields):
        def _mut(db):
            self.assertIn(uid, db)
            db[uid].update(fields)
        self.edit_db(_mut)

    def get_player(self, uid):
        return self.load_save()[uid]

    def ensure_player(self, uid):
        if uid not in self.load_save():
            self.post("내정보", uid)
        return self.get_player(uid)

    def rng(self, value):
        samguk._rng = lambda: value

    @staticmethod
    def ts(y, m, d, hh=0, mm=0, ss=0):
        return int(datetime.datetime(y, m, d, hh, mm, ss, tzinfo=KST).timestamp())

    def freeze_seal_reward(self, until_week="2027-W02"):
        """[v1.4.0] 옥새 주간 결산 보상(+파괴방지권 10장 + 3억 골드)이 테스트 중 자산 수치를 바꾸지 않도록
        last_reward_week를 미래 주차로 미뤄 격리한다. (보상 자체는 TestV140ImperialSeal에서 검증)"""
        def _mut(db):
            seal = db.get("imperial_seal")
            if isinstance(seal, dict):
                seal["last_reward_week"] = until_week
        self.edit_db(_mut)


# ══════════════════════════════════════════════════════════════════════════════
class TestSpecData(SamgukTestCase):

    def test_01_territory_spec(self):
        self.assertEqual(len(samguk.TERRITORIES), 15)
        ranks = [t["rank"] for t in samguk.TERRITORIES]
        self.assertEqual(ranks.count("산"), 5)
        self.assertEqual(ranks.count("일반영지"), 8)
        self.assertEqual(ranks.count("궁"), 2)
        self.assertEqual(
            {t["name"] for t in samguk.TERRITORIES if t["rank"] == "궁"},
            {"낙양궁", "업성궁"},
        )
        self.assertEqual(
            {t["name"] for t in samguk.TERRITORIES if t["rank"] == "일반영지"},
            {"형주", "익주", "여남", "남양", "강하", "장안", "수춘", "북평"},
        )
        self.assertEqual(
            {t["name"] for t in samguk.TERRITORIES if t["rank"] == "산"},
            {"태항산", "무릉산", "검각산", "왕옥산", "회계산"},
        )
        self.assertEqual(len({t["name"] for t in samguk.TERRITORIES}), 15)
        self.assertEqual(len({t["env_key"] for t in samguk.TERRITORIES}), 15)
        # 위계: 산 < 일반영지 < 궁
        self.assertLess(samguk.RANK_ORDER["산"], samguk.RANK_ORDER["일반영지"])
        self.assertLess(samguk.RANK_ORDER["일반영지"], samguk.RANK_ORDER["궁"])
        self.assertGreater(samguk.TERRITORY_CAPTURE_COST["궁"], samguk.TERRITORY_CAPTURE_COST["일반영지"])
        self.assertGreater(samguk.TERRITORY_CAPTURE_COST["일반영지"], samguk.TERRITORY_CAPTURE_COST["산"])
        self.assertGreater(samguk.TERRITORY_CAPTURE_TROOPS["궁"], samguk.TERRITORY_CAPTURE_TROOPS["일반영지"])
        self.assertGreater(samguk.TERRITORY_CAPTURE_TROOPS["일반영지"], samguk.TERRITORY_CAPTURE_TROOPS["산"])
        # 영지 강화: 최대 +10강, 1회 1,000만 골드 고정
        self.assertEqual(samguk.TERRITORY_MAX_LEVEL, 10)
        self.assertEqual(samguk.TERRITORY_UPGRADE_COST, 10_000_000)

    def test_02_weapon_lore_100_unique(self):
        self.assertEqual(len(samguk.WEAPONS_T1), 5)
        self.assertEqual(samguk.WEAPONS_T1, ["청룡언월도", "장팔사모", "방천화극", "철척사모", "삼첨도"])
        all_lore = []
        for w in samguk.WEAPONS_T1:
            lore = samguk.WEAPON_LORE[w]
            self.assertEqual(sorted(lore.keys()), list(range(1, 21)), f"{w} 1~20강 전부 필요")
            for lv, sentence in lore.items():
                self.assertTrue(sentence.startswith("장군님, 이 검은"), sentence)
                self.assertTrue(sentence.endswith("입니다."), sentence)
                self.assertIn(f"+{lv}강", sentence)
                self.assertIn(w, sentence)
            all_lore.extend(lore.values())
        self.assertEqual(len(all_lore), 100)
        self.assertEqual(len(set(all_lore)), 100, "무기 설명 100개는 중복이 없어야 함")

    def test_03_probability_table(self):
        table = samguk.ENHANCE_TABLE
        self.assertEqual(sorted(table.keys()), list(range(20)))
        for lv in range(20):
            s, k, d = table[lv]
            self.assertAlmostEqual(s + k + d, 100.0, places=6, msg=f"lv{lv} 합계 100")
            self.assertGreaterEqual(min(s, k, d), 0.0)
        # 성공 확률: 100%에서 5%까지 5%p씩 매끄럽게 감소 (16~18 누락 없음)
        expected_success = [100 - 5 * lv for lv in range(20)]
        self.assertEqual([table[lv][0] for lv in range(20)], expected_success)
        # +0→+9 구간 파괴 0, +10→+11부터 파괴 서서히 도입
        self.assertTrue(all(table[lv][2] == 0 for lv in range(10)))
        self.assertGreater(table[10][2], 0)
        destroys = [table[lv][2] for lv in range(10, 20)]
        self.assertEqual(destroys, sorted(destroys), "파괴 확률은 단조 증가")
        # 은우님 확정 지점
        self.assertEqual(table[18], (10.0, 72.0, 18.0))  # +18→+19
        self.assertEqual(table[19], (5.0, 75.0, 20.0))  # +19→+20 : 5 / 75 / 20 (40% 금지!)
        self.assertNotEqual(table[19][2], 40.0)
        # 실패 시 하락 없음 — resolve_enhance 결과는 3가지뿐
        seen = set()
        for lv in range(20):
            for roll in (0.0, 1.0, 49.999, 50.0, 79.999, 80.0, 97.0, 99.999):
                r = samguk.resolve_enhance(lv, roll)
                self.assertIn(r, ("success", "keep", "destroy"))
                seen.add(r)
        self.assertEqual(seen, {"success", "keep", "destroy"})

    def test_04_enhance_cost_cap(self):
        costs = [samguk.enhance_cost(lv) for lv in range(20)]
        self.assertLessEqual(max(costs), 4_000_000, "강화 비용 최대 400만 골드 상한")
        self.assertEqual(costs[0], 350_000, "0→1강은 35만 골드부터 서서히")
        self.assertEqual(costs[-1], 4_000_000)
        for i in range(1, 20):
            self.assertGreaterEqual(costs[i], costs[i - 1])
        self.assertGreater(costs[5], costs[0])
        self.assertGreater(costs[10], costs[5])

    def test_05_sell_prices(self):
        prices = [samguk.sell_price(1, lv) for lv in range(21)]
        self.assertEqual(samguk.sell_price(1, 20), 400_000_000, "20강 판매가 4억 골드 (v2.10.1 2배)")
        self.assertEqual(samguk.sell_price(1, 0), 0)
        for lv in range(1, 20):
            self.assertGreater(prices[lv], prices[lv - 1], "완만히 증가")
        self.assertGreater(prices[20], prices[19] * 3, "20강에서 확 뛰어야 함")
        self.assertEqual(samguk.sell_price(2, 20), 1_000_000_000, "2티어 20강 판매가 기본값 10억 (v2.10.1 2배)")
        self.assertEqual(samguk.sell_price(2, 19), int(samguk.sell_price(1, 19) * samguk.TIER2_SELL_MULT))

    def test_06_supply_routes_network(self):
        self.assertEqual(len(samguk.SUPPLY_ROUTES), 20)
        names = set(samguk.TERRITORY_NAMES)
        covered = set()
        ids = set()
        for r in samguk.SUPPLY_ROUTES:
            self.assertIn(r["a"], names)
            self.assertIn(r["b"], names)
            self.assertNotEqual(r["a"], r["b"])
            ids.add(r["id"])
            covered.add(r["a"]); covered.add(r["b"])
            val = samguk.route_value(r)
            self.assertGreaterEqual(val, 10_000_000)
            self.assertLessEqual(val, 14_000_000)
        self.assertEqual(len(ids), 20)
        self.assertEqual(covered, names, "15개 영지 모두 보급로에 연결")
        self.assertTrue(samguk.supply_routes_connected(), "보급로 연결망이 하나로 이어져야 함")

    def test_07_random_name_pool(self):
        self.assertGreaterEqual(samguk.name_pool_size(), 2000, "수천 개 이상 조합 가능해야 함")
        existing = set()
        for _ in range(1000):
            n = samguk.generate_unique_name(existing)
            self.assertNotIn(n, existing)
            existing.add(n)
        self.assertEqual(len(existing), 1000)


# ══════════════════════════════════════════════════════════════════════════════
class TestEconomyAndGrowth(SamgukTestCase):

    def test_10_supply_base_500man_and_daily_3_limit(self):
        """[v2.4.0] 보급 명령 삭제 — 입력하면 짧은 정리 안내 한 줄, 골드·supply_* 데이터는 그대로 보존."""
        self.post("내정보", "u-supply")
        self.assertEqual(self.get_player("u-supply")["gold"], 5_000_000, "시작 자금 500만")
        self.assertEqual(samguk.SUPPLY_BASE_GOLD, 5_000_000, "보급 상수·영지 보너스 계산은 데이터로 보존")
        self.assertEqual(samguk.DAILY_SUPPLY_LIMIT, 3)
        g0 = self.get_player("u-supply")["gold"]
        for cmd in ("보급", "일일보급", "군량보급", "군자금", "보급 받기"):
            r = self.post(cmd, "u-supply")
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertNotIn("보급 완료", t)
            self.assertEqual(len(self.cards(r)), 0, cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(self.get_player("u-supply")["gold"], g0, "보급 삭제 후 골드 변화 없음")
        # [v2.5.0] 보급로 목록 명령도 정리 안내 — 20개 노선 데이터는 /health·호환용으로 보존
        for route_cmd in ("보급로", "보급선", "수송로"):
            self.assertEqual(self.all_text(self.post(route_cmd, "u-supply")), samguk.REMOVED_FEATURE_TEXT, route_cmd)
        self.assertEqual(len(samguk.SUPPLY_ROUTES), 20, "보급로 20개 노선 데이터 보존")
        self.assertEqual(samguk.territory_supply_value("태항산", 1), samguk.TERRITORY_SUPPLY_BASE["산"])

    def test_11_pillage_daily_limit_and_routes(self):
        """[v2.5.0] 약탈·보급로 삭제 — 어떤 약탈 명령도 정리 안내 한 줄, 상태 불변, 상수·보급로 데이터 보존."""
        self.post("내정보", "u-pil")
        self.assertEqual(samguk.DAILY_PILLAGE_LIMIT, 3, "보존 상수")
        self.assertEqual(len(samguk.SUPPLY_ROUTES), 20, "보급로 20개 노선 데이터 보존")
        self.assertEqual(samguk.MISSION_POINTS["pillage"], 15, "기존 점수 상수 보존")
        before = json.dumps(self.get_player("u-pil"), sort_keys=True)
        for cmd in ("약탈", "약탈 3", "약탈 형주", "/약탈 1", "약탈 999", "보급로", "보급선", "수송로"):
            r = self.post(cmd, "u-pil")
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self.cards(r), [], cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(json.dumps(self.get_player("u-pil"), sort_keys=True), before, "약탈 입력은 상태를 바꾸지 않는다")

    def test_12_draft_10_for_500man(self):
        self.assertEqual(samguk.TROOP_BATCH, 10)
        self.assertEqual(samguk.TROOP_BATCH_COST, 5_000_000)
        self.post("내정보", "u-army")
        t = self.all_text(self.post("모병", "u-army"))
        p = self.get_player("u-army")
        self.assertEqual(p["troops"], 10)
        self.assertEqual(p["gold"], 5_000_000 - 5_000_000)
        self.assertIn("500만 골드", t)

        # 부족하면 거절
        t2 = self.all_text(self.post("모병 10", "u-army"))
        self.assertIn("부족", t2)
        self.assertEqual(self.get_player("u-army")["troops"], 10)

        # 10명 단위가 아니면 거절
        self.set_player("u-army", gold=100_000_000)
        t3 = self.all_text(self.post("모병 15", "u-army"))
        self.assertIn("10명 단위", t3)
        self.assertEqual(self.get_player("u-army")["troops"], 10)

        # 모병 30 → 1,500만 골드, +30명
        self.post("모병 30", "u-army")
        p = self.get_player("u-army")
        self.assertEqual(p["troops"], 40)
        self.assertEqual(p["gold"], 100_000_000 - 15_000_000)

    def test_13_territory_capture_cost_conditions_hierarchy(self):
        self.post("내정보", "u-cap")
        self.rng(0.5)  # 점령은 난수 무관 (조건 충족 시 확정)

        # 병력 부족 (19명 < 산 20명)
        self.set_player("u-cap", gold=300_000_000, troops=19)
        t = self.all_text(self.post("영지점령 태항산", "u-cap"))
        self.assertIn("병력이 부족", t)
        self.assertEqual(self.get_player("u-cap")["territories"], {})

        # 병력 20명, 자금 300M → 산 1,000만
        self.set_player("u-cap", gold=300_000_000, troops=100)
        r = self.post("영지점령 태항산", "u-cap")
        p = self.get_player("u-cap")
        self.assertEqual(p["territories"].get("태항산"), 1)
        self.assertEqual(p["gold"], 300_000_000 - 10_000_000)
        self.assertEqual(len(self.cards(r)), 1, "점령 시 영지 이미지 카드")
        self.assertIn("태항산", urllib_unquote(self.cards(r)[0]["thumbnail"]["imageUrl"]))

        # 일반영지 3,000만
        self.post("영지점령 남양", "u-cap")
        self.assertEqual(self.get_player("u-cap")["gold"], 300_000_000 - 10_000_000 - 30_000_000)
        # 궁 8,000만
        self.post("영지점령 업성궁", "u-cap")
        self.assertEqual(self.get_player("u-cap")["gold"], 300_000_000 - 120_000_000)
        self.assertEqual(self.get_player("u-cap")["territories"], {"태항산": 1, "남양": 1, "업성궁": 1})

        # 이미 내 영지
        t_mine = self.all_text(self.post("영지점령 태항산", "u-cap"))
        self.assertIn("이미 주군의 영지", t_mine)

        # 다른 유저 점령지 → 전쟁 안내
        self.post("내정보", "u-other")
        self.set_player("u-other", troops=500, gold=100_000_000)
        self.post("영지점령 형주", "u-other")
        t_other = self.all_text(self.post("영지점령 형주", "u-cap"))
        self.assertIn("영지쟁탈", t_other)
        self.assertNotIn("전쟁", t_other)
        self.assertEqual(self.get_player("u-cap")["territories"].get("형주"), None)

        # 없는 영지
        t_bad = self.all_text(self.post("영지점령 아틀란티스", "u-cap"))
        self.assertIn("없습니다", t_bad)

        # 영지점령 (인자 없음) → 무주지 목록 안내
        t_list = self.all_text(self.post("영지점령", "u-cap"))
        self.assertIn("무주지", t_list)
        self.assertIn("1,000만 골드", t_list)

    def test_14_territory_upgrade_fixed_10m_max10(self):
        self.post("내정보", "u-up")
        self.set_player("u-up", gold=95_000_000, territories={"태항산": 1})
        for expect_lv in range(2, 11):
            before = self.get_player("u-up")["gold"]
            r = self.post(f"영지강화 태항산", "u-up")
            p = self.get_player("u-up")
            self.assertEqual(p["territories"]["태항산"], expect_lv)
            self.assertEqual(before - p["gold"], 10_000_000, "1회 1,000만 골드 고정 (지수식 금지)")
            self.assertIn(f"+{expect_lv}강", self.all_text(r))
        self.assertEqual(self.get_player("u-up")["gold"], 95_000_000 - 9 * 10_000_000)
        self.assertEqual(self.get_player("u-up")["week_score"], 9 * samguk.MISSION_POINTS["territory_upgrade"])

        # +10강에서 더 강화 불가
        t_max = self.all_text(self.post("영지강화 태항산", "u-up"))
        self.assertIn("최고 단계", t_max)
        self.assertEqual(self.get_player("u-up")["gold"], 5_000_000)

        # 자금 부족
        self.set_player("u-up", gold=9_999_999, territories={"낙양궁": 1})
        t_no = self.all_text(self.post("영지강화 낙양궁", "u-up"))
        self.assertIn("부족", t_no)
        self.assertEqual(self.get_player("u-up")["territories"]["낙양궁"], 1)

        # 보유 영지 없음
        self.set_player("u-up", territories={})
        t_none = self.all_text(self.post("영지강화", "u-up"))
        self.assertIn("영지가 없습니다", t_none)


# ══════════════════════════════════════════════════════════════════════════════
class TestSwordSystem(SamgukTestCase):

    def _seed_sword_user(self, uid="u-sword", **kw):
        self.post("내정보", uid)
        # v1.1.0: 기존 파괴 규칙(+0강 초기화) 검증용 시드 — '최초 파괴 방어'·방지권을 끄고 시작
        base = dict(gold=500_000_000, troops=0, tier=1, weapon="청룡언월도", enhance_level=0,
                    territories={}, week_key=samguk.kst_week_key(self.now), week_score=0,
                    first_destroy_shield=False, protect_tickets=0, protect_mode="18")
        base.update(kw)
        self.set_player(uid, **base)

    def test_20_enhance_success_keep_destroy_no_downgrade(self):
        self._seed_sword_user()

        # 성공: 0 → 1, 비용 350,000 차감, 설명 문구에 +1강 청룡언월도
        self.rng(0.0)
        r = self.post("검강화", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 1)
        self.assertEqual(p["gold"], 500_000_000 - 350_000)
        self.assertIn(samguk.WEAPON_LORE["청룡언월도"][1], self.all_text(r))
        self.assertEqual(len(self.cards(r)), 1)
        self.assertIn("lv=1", urllib_unquote(self.cards(r)[0]["thumbnail"]["imageUrl"]))

        # 유지: +5강에서 roll 80 → 성공(75)도 파괴(0)도 아님 → 유지 (하락 없음)
        self.set_player("u-sword", enhance_level=5)
        self.rng(0.80)
        r = self.post("검강화", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 5, "실패 시 단계 하락 없음")
        self.assertIn("유지", self.all_text(r))
        self.assertEqual(p["gold"], 500_000_000 - 350_000 - samguk.enhance_cost(5))

        # +19 → +20 경계: 0.049 → 성공(5%), 0.05 → 유지, 0.799 → 유지, 0.80 → 파괴(20%)
        self.set_player("u-sword", enhance_level=19, gold=100_000_000)
        self.rng(0.05)
        r = self.post("검강화", "u-sword")
        self.assertEqual(self.get_player("u-sword")["enhance_level"], 19, "5% 경계: 0.05*100=5.0 은 유지")
        self.assertIn("유지", self.all_text(r))
        self.rng(0.799)
        self.post("검강화", "u-sword")
        self.assertEqual(self.get_player("u-sword")["enhance_level"], 19)
        self.rng(0.80)
        r = self.post("검강화", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 0, "파괴 시 0강 초기화 (하락 아님 — 18강이 아님)")
        self.assertNotEqual(p["enhance_level"], 18)
        self.assertIn("파괴", self.all_text(r))
        self.assertEqual(p["tier"], 1)

        # +19 → +20 성공 (roll 4.9 < 5)
        self.set_player("u-sword", enhance_level=19, gold=100_000_000, week_score=0)
        self.rng(0.049)
        r = self.post("검강화", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 20)
        self.assertEqual(p["week_score"], samguk.MISSION_POINTS["enhance_20"])
        self.assertIn(samguk.WEAPON_LORE["청룡언월도"][20], self.all_text(r))

        # +20에서 더 강화 → 안내 카드 (검판매/진급)
        r20 = self.post("검강화", "u-sword")
        self.assertIn("검판매", self.all_text(r20))

    def test_21_destroy_at_level10_and_tier2_no_demotion(self):
        self._seed_sword_user()
        # +10 → +11: 파괴 2% (98 이상에서 파괴)
        self.set_player("u-sword", enhance_level=10, gold=100_000_000)
        self.rng(0.97)  # 97 < 98 → 유지
        self.post("검강화", "u-sword")
        self.assertEqual(self.get_player("u-sword")["enhance_level"], 10)
        self.rng(0.98)  # 98 ≥ 98 → 파괴
        r = self.post("검강화", "u-sword")
        self.assertEqual(self.get_player("u-sword")["enhance_level"], 0)
        self.assertIn("파괴", self.all_text(r))

        # 2티어: 파괴돼도 2티어 +0강 유지 (1티어로 강등 금지)
        self.set_player("u-sword", tier=2, weapon="청룡신월도", enhance_level=19, gold=100_000_000)
        self.rng(0.999)
        r = self.post("검강화", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 0)
        self.assertEqual(p["tier"], 2, "2티어는 1티어로 강등되지 않음")
        self.assertEqual(p["weapon"], "청룡신월도")
        txt = self.all_text(r)
        self.assertIn("2티어", txt)
        self.assertIn("1티어로 강등되지 않습니다", txt)
        self.assertIn("2티어 자격은 그대로 유지", txt)
        # [v2.7.0 변경] 2티어 +19강 → +20강 달성: 자동 초기화 없음 — 2티어 +20강·검 그대로 유지
        self.set_player("u-sword", enhance_level=19, tier=2, weapon="청룡신월도", gold=100_000_000,
                        general_tickets=0, tier2_ascensions=0)
        self.rng(0.049)
        r20 = self.post("검강화", "u-sword")
        p20 = self.get_player("u-sword")
        self.assertEqual(p20["tier"], 2, "2티어 유지 — 자동 환생 없음")
        self.assertEqual(p20["enhance_level"], 20, "+20강 그대로")
        self.assertEqual(p20["weapon"], "청룡신월도", "검 유지")
        self.assertEqual(p20["general_tickets"], 0, "소환권 자동 지급 없음")
        self.assertEqual(p20["tier2_ascensions"], 0, "자동 환생 없음")
        t20 = self.all_text(r20)
        self.assertIn("+20강", t20)
        self.assertIn("환생", t20)

    def test_22_sell_20_for_400m_and_promote(self):
        self._seed_sword_user()
        # +0강은 판매 불가
        self.assertIn("팔 수 없는", self.all_text(self.post("검판매", "u-sword")))
        # 19강 판매
        self.set_player("u-sword", enhance_level=19, gold=0)
        self.post("검판매", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["gold"], samguk.SELL_PRICES[19])
        self.assertEqual(p["enhance_level"], 0)
        self.assertIn(p["weapon"], samguk.WEAPONS_T1)

        # 20강 판매 = 4억 골드 [v2.10.1 2배]
        self.set_player("u-sword", enhance_level=20, gold=1000, tier=1, weapon="장팔사모")
        r = self.post("검판매", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["gold"], 1000 + 400_000_000, "20강 판매가 4억 골드")
        self.assertEqual(p["enhance_level"], 0)
        self.assertEqual(p["tier"], 1)
        self.assertIn("4억", self.all_text(r))

        # 진급: +19강에서는 거절
        self.set_player("u-sword", enhance_level=19, tier=1, weapon="장팔사모", gold=0)
        t = self.all_text(self.post("진급", "u-sword"))
        self.assertIn("+20강", t)
        self.assertEqual(self.get_player("u-sword")["tier"], 1)

        # +20강에서 진급 → 2티어 +0강, 1티어→2티어 매핑 이름
        self.set_player("u-sword", enhance_level=20, tier=1, weapon="장팔사모", gold=777)
        r = self.post("진급", "u-sword")
        p = self.get_player("u-sword")
        self.assertEqual(p["tier"], 2)
        self.assertEqual(p["enhance_level"], 0)
        self.assertEqual(p["weapon"], samguk.TIER2_WEAPON_MAP["장팔사모"])
        self.assertEqual(p["gold"], 777, "진급 수수료 기본값 0원")
        self.assertIn("2티어", self.all_text(r))

        # 승급 별칭도 동작 & 이미 2티어면 안내
        t2 = self.all_text(self.post("승급", "u-sword"))
        self.assertIn("이미 2티어", t2)
        # 1티어 판매가와 2티어 판매가 [v2.10.1 2배 → 10억]
        self.assertEqual(samguk.sell_price(2, 20), 1_000_000_000)

    def test_23_enhance_insufficient_gold(self):
        self._seed_sword_user(gold=100_000)
        t = self.all_text(self.post("검강화", "u-sword"))
        self.assertIn("자금이 부족", t)
        p = self.get_player("u-sword")
        self.assertEqual(p["enhance_level"], 0)
        self.assertEqual(p["gold"], 100_000)


def urllib_unquote(s):
    import urllib.parse
    return urllib.parse.unquote(str(s))


# ══════════════════════════════════════════════════════════════════════════════
class TestWarAndMissions(SamgukTestCase):

    def _setup_two(self):
        self.post("내정보", "ua")
        self.post("내정보", "ub")
        self.a_name = self.get_player("ua")["name"]
        self.b_name = self.get_player("ub")["name"]
        self.assertNotEqual(self.a_name, self.b_name)
        wk = samguk.kst_week_key(self.now)
        self.set_player("ua", gold=0, troops=50, enhance_level=7, tier=1,
                        territories={"태항산": 2, "검각산": 1}, war_times=[], week_score=0, week_key=wk)
        self.set_player("ub", gold=0, troops=50, enhance_level=3, tier=1,
                        territories={"형주": 3, "낙양궁": 1}, war_times=[], week_score=0, week_key=wk)

    def test_30_war_list_and_no_fake_opponent(self):
        """[v2.5.0] 전쟁·연습전 삭제 — 정리 안내 한 줄, 가짜 유저·상태 변화 0."""
        self.post("내정보", "solo")
        before = json.dumps(self.get_player("solo"), sort_keys=True)
        for cmd in ("전쟁", "전쟁 아무개", "연습전", "전쟁 연습", "연습", "/전쟁"):
            r = self.post(cmd, "solo")
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self.cards(r), [], cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(samguk.player_count(self.load_save()), 1, "가짜 유저를 DB에 만들지 않는다")
        self.assertEqual(json.dumps(self.get_player("solo"), sort_keys=True), before, "전쟁 입력은 상태 불변")

    def test_31_war_win_reward_territory_and_1eok(self):
        """[v2.5.0] 전쟁 보상 경로 제거 — 상수·데이터 보존, 명령은 안내만(영지·골드 불변)."""
        self._setup_two()
        before_a, before_b = self.get_player("ua"), self.get_player("ub")
        self.rng(0.0)
        r = self.post(f"전쟁 {self.b_name} 형주", "ua")
        self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.cards(r), [])
        self.assertEqual(self.get_player("ua")["territories"], before_a["territories"])
        self.assertEqual(self.get_player("ub")["territories"], before_b["territories"])
        self.assertEqual(self.get_player("ua")["gold"], before_a["gold"])
        self.assertEqual(samguk.WAR_WIN_GOLD, 100_000_000, "보존 상수")
        self.assertEqual(samguk.WAR_MAX_PER_WINDOW, 3, "보존 상수")
        self.assertEqual(samguk.MISSION_POINTS["war_win"], 100, "보존 상수")

    def test_32_war_lose_loses_territory_and_breaks_sword(self):
        """[v2.5.0] 전쟁 패배 경로 제거 — 어떤 전쟁 명령에도 검·영지·티어 불변."""
        self._setup_two()
        before = self.get_player("ua")
        self.rng(0.999)
        r = self.post(f"전쟁 {self.b_name}", "ua")
        self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT)
        pa = self.get_player("ua")
        self.assertEqual(pa["territories"], before["territories"])
        self.assertEqual(pa["enhance_level"], before["enhance_level"], "전쟁 삭제 — 검 파괴 없음")
        self.assertEqual(pa["tier"], 1)
        self.assertEqual(pa["war_times"], [], "출전 기록 없음")
        # 2티어 데이터는 그대로 보존
        self.set_player("ua", tier=2, weapon="청룡신월도", enhance_level=14, territories={"태항산": 1})
        self.post(f"전쟁 {self.b_name}", "ua")
        pa = self.get_player("ua")
        self.assertEqual(pa["tier"], 2)
        self.assertEqual(pa["enhance_level"], 14, "전쟁 삭제 후 강화 단계 불변")

    def test_33_war_2_days_3_tries(self):
        """[v2.5.0] 전쟁 한도(2일 3회) 로직은 내부 호환으로 보존하되 명령으로는 실행되지 않는다."""
        self._setup_two()
        self.post("내정보", "ua")  # 정규화 1회 반영 후 스냅샷
        self.rng(0.0)
        before = json.dumps(self.get_player("ua"), sort_keys=True)
        for _ in range(4):
            t = self.all_text(self.post(f"전쟁 {self.b_name}", "ua"))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(json.dumps(self.get_player("ua"), sort_keys=True), before)
        p = self.get_player("ua")
        self.assertEqual(samguk.war_attempts_used(p, self.now), 0)
        remaining, _ = samguk.war_remaining(p, self.now)
        self.assertEqual(remaining, 3, "내부 한도 계산은 3회 그대로")
        self.assertEqual(samguk.WAR_WINDOW_SECONDS, 48 * 3600)

    def test_34_power_is_constant_and_not_used_in_war(self):
        """[v2.5.0] 전투력 일정·war_win_chance 내부 함수 보존 — 전쟁 명령은 정리 안내."""
        self._setup_two()
        p = self.get_player("ua")
        powers = {samguk.calc_power(p) for _ in range(50)}
        self.assertEqual(len(powers), 1, "전투력은 항상 일정 (랜덤 난수 없음)")
        # 같은 병력이면 강화·티어·영지 강화가 달라도 승률이 동일 (전투력 미반영)
        self.assertEqual(samguk.war_win_chance(50, 50), 0.5)
        self.assertNotEqual(samguk.calc_power(dict(p, enhance_level=20, tier=2)), samguk.calc_power(p))
        self.assertGreaterEqual(min(samguk.war_win_chance(a, d) for a in range(0, 200, 25) for d in range(0, 200, 25)), 0.2)
        self.assertLessEqual(max(samguk.war_win_chance(a, d) for a in range(0, 200, 25) for d in range(0, 200, 25)), 0.8)
        # 전쟁 명령은 승률을 계산하지 않는다 (정리 안내 한 줄 · war_times 변동 없음)
        self.set_player("ua", enhance_level=20, tier=2, weapon="청룡신월도",
                        territories={"태항산": 10}, troops=50)
        self.rng(0.0)
        t = self.all_text(self.post(f"전쟁 {self.b_name}", "ua"))
        self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.get_player("ua")["war_times"], [])
        self.assertEqual(self.get_player("ua")["enhance_level"], 20)

    def test_35_missions_and_weekly_scores(self):
        """[v2.5.0] 3국 미션 표 — 활성 미션만(영지 강화·20강·영지쟁탈·천하비무), 약탈·전쟁 표기 제거."""
        self.post("내정보", "um")
        t = self.all_text(self.post("미션", "um"))
        for label in ("영지 강화 성공", "20강 검 달성", "영지쟁탈 승리", "천하비무 승리"):
            self.assertIn(label, t)
        for pts in ("+10점", "+50점", "+20점", "+8점"):
            self.assertIn(pts, t)
        for gone in ("약탈", "전쟁"):
            self.assertNotIn(gone, t)
        self.assertIn("위(魏)", t); self.assertIn("촉(蜀)", t); self.assertIn("오(吳)", t)

        # 영지 강화 +10
        self.set_player("um", gold=50_000_000, territories={"태항산": 1}, week_score=0,
                        week_key=samguk.kst_week_key(self.now))
        self.post("영지강화 태항산", "um")
        self.assertEqual(self.get_player("um")["week_score"], 10)
        # 약탈 명령은 삭제 — 점수 변화 없음
        self.rng(0.0)
        self.assertEqual(self.all_text(self.post("약탈 1", "um")), samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.get_player("um")["week_score"], 10)
        # 20강 달성 +50
        self.set_player("um", gold=50_000_000, enhance_level=19, tier=1, weapon="삼첨도")
        self.rng(0.0)
        self.post("검강화", "um")
        self.assertEqual(self.get_player("um")["week_score"], 60)

        # 미션 응답에 주군 점수 반영 확인
        t2 = self.all_text(self.post("미션", "um"))
        self.assertIn("주간 기여: 60점", t2)

        # 주간 리셋 (KST 기준 다음 주)
        self.now += 8 * 24 * 3600
        t3 = self.all_text(self.post("미션", "um"))
        self.assertIn("주간 기여: 0점", t3)
        self.assertEqual(self.get_player("um")["week_score"], 0)


# ══════════════════════════════════════════════════════════════════════════════
class TestCommandsCardsAndImages(SamgukTestCase):

    def test_40_all_commands_and_aliases(self):
        self.post("내정보", "uc")
        self.set_player("uc", gold=300_000_000, troops=100)
        self.rng(0.0)

        tutorial = self.all_text(self.post("튜토리얼", "uc"))
        self.assertIn("주군", tutorial)
        # [v2.8.1] 은우님 원문 튜토리얼 — 카드 + 말풍선 2개(1️⃣~3️⃣ / 4️⃣~6️⃣)
        self.assertIn("삼국의 서막 입문 안내", tutorial)
        for cmd in ("출석", "둔전", "국가 업무", "군량", "검강화", "파방강화", "파괴방지권", "검판매",
                    "확률표", "진급", "모병", "영지", "영지점령", "영지쟁탈", "환생",
                    "장군 소환", "장군", "장군 훈련", "천하비무"):
            self.assertIn(cmd, tutorial, f"튜토리얼에 '{cmd}' 안내")
        for gone in ("의뢰", "토벌", "화계", "보급", "철강화", "숫돌", "군량 환전",
                     "전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(gone, tutorial, f"삭제 기능 '{gone}' 이 튜토리얼에 남으면 안 됨")

        for alias in ("도움말", "가이드", "시작"):
            self.assertEqual(self.all_text(self.post(alias, "uc")), tutorial, f"별칭 {alias}")

        # 모든 필수 명령어가 정상 응답 (200 + v2.0 + 카카오 한도)
        for cmd in ("내정보", "검강화", "검판매", "진급", "모병", "영지목록", "영지점령", "영지강화",
                    "기록", "천하비무 랭킹", "군량", "병력", "파방제작", "영지쟁탈", "미션", "확률표", "랭킹", "/지도"):
            r = self.post(cmd, "uc")
            self.assertTrue(self.all_text(r).strip(), f"'{cmd}' 응답이 비어 있음")

        # 별칭·변형
        r_alias = self.post("무기강화", "uc")
        self.assertTrue(self.cards(r_alias), "'무기강화' 별칭도 검강화로 동작")
        self.assertEqual(self.all_text(self.post("3국", "uc")), self.all_text(self.post("미션", "uc")))
        self.assertEqual(self.all_text(self.post("확률", "uc")), self.all_text(self.post("확률표", "uc")))
        self.assertEqual(self.all_text(self.post("순위", "uc")), self.all_text(self.post("랭킹", "uc")))
        self.assertIn("무주지", self.all_text(self.post("영지", "uc")))
        self.assertIn("무주지", self.all_text(self.post("점령", "uc")))
        self.assertIn("골드", self.all_text(self.post("/내정보", "uc")), "슬래시 입력 허용")
        self.assertTrue(self.cards(self.post("지도", "uc")), "'지도' 별칭도 /지도 카드")

        # 알 수 없는 발화 → 폴백 안내
        fb = self.all_text(self.post("김치찌개", "uc"))
        self.assertEqual(fb, "주군, 정해지지 않은 군령입니다.")

    def test_41_rates_table_content(self):
        self.post("내정보", "ur")
        t = self.all_text(self.post("확률표", "ur"))
        self.assertIn("+19→+20 : 5% / 75% / 20%", t)
        self.assertIn("+18→+19 : 10% / 72% / 18%", t)
        self.assertIn("+0→+1 : 100% / 0% / 0%", t)
        self.assertIn("+9→+10 : 55% / 45% / 0%", t)
        self.assertIn("+10→+11 : 50% / 48% / 2%", t)
        self.assertIn("단계 하락 없음", t)
        self.assertIn("최대 400만", t)
        self.assertIn("1,000만 골드 고정", t)
        self.assertIn("최대 +10강", t)
        self.assertIn("20강 4억", t)
        self.assertIn("2티어 자격 유지", t)
        self.assertNotIn("하락 시", t)
        # 20개 구간 모두 표기
        for lv in range(20):
            self.assertIn(f"+{lv}→+{lv + 1}", t, f"+{lv}→+{lv+1} 확률 누락")

    def test_42_basic_card_thumbnail_always_https_and_2461_prevention(self):
        self.post("내정보", "uk")
        self.set_player("uk", gold=500_000_000, troops=100)
        self.rng(0.0)
        collected = []
        collected.append(self.post("검강화", "uk"))
        self.set_player("uk", enhance_level=5)
        self.rng(0.8)
        collected.append(self.post("검강화", "uk"))  # 유지 카드
        self.rng(0.999)
        self.set_player("uk", enhance_level=19)
        collected.append(self.post("검강화", "uk"))  # 파괴 카드
        self.set_player("uk", enhance_level=20)
        collected.append(self.post("검강화", "uk"))  # 최고 경지 카드
        collected.append(self.post("검판매", "uk"))  # 판매 카드
        self.set_player("uk", enhance_level=20)
        collected.append(self.post("진급", "uk"))  # 진급 카드
        collected.append(self.post("영지점령 태항산", "uk"))
        collected.append(self.post("영지강화 태항산", "uk"))
        collected.append(self.post("/지도", "uk"))
        total_cards = 0
        for data in collected:
            for card in self.cards(data):
                total_cards += 1
                self.assertTrue(card["thumbnail"]["imageUrl"].startswith("https://samguk-bot-1.onrender.com/"))
        self.assertGreaterEqual(total_cards, 9, "카드 응답마다 basicCard 존재")

        # 이미지 URL 이 https 가 아니면 card 자체를 만들지 않고 simpleText 로 폴백 → 2461 원인 제거
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        r_http = self.post("검강화", "uk", headers=h_http)
        self.assertEqual(self.cards(r_http), [], "https가 아니면 basicCard 금지")
        self.assertTrue(self.all_text(r_http))

        # safe_https_url 검증
        self.assertEqual(samguk.safe_https_url("http://a.com/x.png"), "")
        self.assertEqual(samguk.safe_https_url(""), "")
        self.assertEqual(samguk.safe_https_url("javascript:alert(1)"), "")
        self.assertEqual(samguk.safe_https_url("https://a b.com/x.png"), "")
        self.assertEqual(samguk.safe_https_url("https://example.com/a.png"), "https://example.com/a.png")
        # kakao_card 직접 호출: 빈 URL → basicCard 없음
        with samguk.app.test_request_context("/webhook", headers=BASE_HEADERS):
            resp = samguk.kakao_card("제목", "설명", image_url="http://bad.png")
            data = json.loads(resp.get_data(as_text=True))
        self.assertEqual(self.cards(data), [])

        # 환경 변수 우선순위 (SWORD_IMAGE_URL / MAP_IMAGE_URL / PUBLIC_BASE_URL)
        os.environ["MAP_IMAGE_URL"] = "https://cdn.example.com/map.png"
        os.environ["PUBLIC_BASE_URL"] = "https://custom.example.com"
        r_map = self.post("/지도", "uk")
        self.assertEqual(self.cards(r_map)[0]["thumbnail"]["imageUrl"], "https://cdn.example.com/map.png")
        os.environ.pop("MAP_IMAGE_URL")
        r_map2 = self.post("/지도", "uk")
        self.assertEqual(self.cards(r_map2)[0]["thumbnail"]["imageUrl"], "https://custom.example.com/img/map.png")
        self.assertEqual(
            self.cards(r_map2)[0]["buttons"][0]["webLinkUrl"], "https://custom.example.com/지도"
        )
        os.environ["SWORD_IMAGE_URL"] = "https://cdn.example.com/sword.png"
        self.set_player("uk", enhance_level=0, tier=1, weapon="청룡언월도")
        r_sw = self.post("검강화", "uk")
        self.assertEqual(self.cards(r_sw)[0]["thumbnail"]["imageUrl"], "https://cdn.example.com/sword.png")
        # 잘못된(http) 환경 변수는 무시하고 내장 이미지 서버로
        os.environ["SWORD_IMAGE_URL"] = "http://bad.example.com/sword.png"
        r_sw2 = self.post("검강화", "uk")
        self.assertTrue(self.cards(r_sw2)[0]["thumbnail"]["imageUrl"].startswith("https://custom.example.com/img/sword.png"))
        os.environ.pop("SWORD_IMAGE_URL")
        os.environ.pop("PUBLIC_BASE_URL")

    def test_43_image_endpoints(self):
        c = self.client
        PNG_SIG = b"\x89PNG\r\n\x1a\n"
        r = c.get("/img/map.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        self.assertTrue(r.data.startswith(PNG_SIG))

        r = c.get("/img/sword.png?tier=1&weapon=청룡언월도&lv=5")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        self.assertTrue(r.data.startswith(PNG_SIG))
        r_t2 = c.get("/img/sword.png?tier=2&weapon=청룡신월도&lv=20")
        self.assertEqual(r_t2.status_code, 200)
        self.assertTrue(r_t2.data.startswith(PNG_SIG))
        self.assertNotEqual(r.data, r_t2.data, "티어·단계에 따라 이미지가 달라야 함")
        self.assertNotEqual(c.get("/img/sword.png?lv=1").data, c.get("/img/sword.png?lv=19").data)

        for name in samguk.TERRITORY_NAMES:
            r = c.get(f"/img/territory/{name}.png?lv=3")
            self.assertEqual(r.status_code, 200, name)
            self.assertEqual(r.mimetype, "image/png")
            self.assertTrue(r.data.startswith(PNG_SIG))
        self.assertEqual(c.get("/img/territory/없는땅.png").status_code, 404)

        for name in samguk.TERRITORY_NAMES:
            r = c.get(f"/territory-img/{name}.svg?lv=4")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.mimetype, "image/svg+xml")
            body = r.get_data(as_text=True)
            self.assertIn(name, body)
            self.assertIn("image/svg+xml", r.headers.get("Content-Type"))
            self.assertIn("max-age=", r.headers.get("Cache-Control", ""))

        r = c.get("/map-banner.svg")
        self.assertEqual(r.status_code, 200)
        self.assertIn("삼국의 서막", r.get_data(as_text=True))
        self.assertIn("image/svg+xml", r.headers.get("Content-Type"))

        # 한글 폰트가 없는 환경: 로마자 라벨로 안전하게 그려지고 PNG 자체는 정상
        saved = dict(samguk._FONT_STATE)
        samguk._FONT_STATE.clear()
        samguk._FONT_STATE.update({"done": True, "korean_path": "", "latin_path": "", "download_tried": True})
        try:
            self.assertFalse(samguk.korean_font_available())
            buf = samguk.render_sword_png(1, "청룡언월도", 7)
            self.assertTrue(buf.getvalue().startswith(PNG_SIG))
            buf2 = samguk.render_territory_png("형주", 4)
            self.assertTrue(buf2.getvalue().startswith(PNG_SIG))
            buf3 = samguk.render_map_png({})
            self.assertTrue(buf3.getvalue().startswith(PNG_SIG))
            r_nofont = c.get("/img/territory/형주.png?lv=2")
            self.assertEqual(r_nofont.status_code, 200)
            self.assertTrue(r_nofont.data.startswith(PNG_SIG))
        finally:
            samguk._FONT_STATE.clear()
            samguk._FONT_STATE.update(saved)

    def test_44_web_pages_health_and_webhook_parsing(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_data(as_text=True), "Samguk Bot Server is running!")

        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        h = r.get_json()
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["territories"], 15)
        self.assertEqual(h["weapons"], 5)
        self.assertEqual(h["weapon_lore"], 100)
        self.assertEqual(h["supply_routes"], 20)
        self.assertTrue(h["supply_routes_connected"])
        self.assertIn("version", h)
        self.assertIn("time_kst", h)

        # 영지 점령 후 /지도 페이지에 주인·강화단계 반영
        self.post("내정보", "u-map")
        name = self.get_player("u-map")["name"]
        self.set_player("u-map", gold=100_000_000, troops=100, territories={"형주": 4})
        r = self.client.get("/지도")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r.headers.get("Content-Type"))
        page = r.get_data(as_text=True)
        self.assertIn('name="viewport"', page)
        for t in samguk.TERRITORY_NAMES:
            self.assertIn(t, page)
        self.assertIn(name, page)
        self.assertIn("+4강", page)
        self.assertIn("무주지", page)
        for f in samguk.FACTIONS:
            self.assertIn(f, page)
        self.assertIn("/img/territory/", page)
        self.assertIn("위(魏)", page)

        # webhook 안전 파싱: 빈 본문 / 이상한 JSON / user 누락
        for payload in ({}, {"userRequest": {}}, {"userRequest": {"utterance": None}},
                        {"userRequest": {"utterance": "", "user": {"id": "par-1"}}},
                        {"userRequest": {"utterance": 12345, "user": {"id": "par-2"}}},
                        {"userRequest": {"utterance": "내정보", "user": {}}}):
            rr = self.client.post("/webhook", json=payload, headers=BASE_HEADERS)
            self.assertEqual(rr.status_code, 200, payload)
            data = rr.get_json()
            self.assertEqual(data["version"], "2.0")
            self.assert_skill_format(data)
        rr = self.client.post("/webhook", data="not json", content_type="text/plain")
        self.assertEqual(rr.status_code, 200)


# ══════════════════════════════════════════════════════════════════════════════
class TestStorageAndConcurrency(SamgukTestCase):

    def test_50_atomic_save_and_restore(self):
        self.post("내정보", "u-save")
        self.post("출석", "u-save")
        self.assertTrue(os.path.isfile(samguk.SAVE_FILE))
        db = self.load_save()
        self.assertIn("u-save", db)
        self.assertEqual(db["u-save"]["gold"], 15_000_000, "시작 500만 + 출석 1,000만")
        # 임시 파일 잔여물 없음
        leftovers = [f for f in os.listdir(self.tmpdir) if f.endswith(".tmp") or f.startswith(".game_save_")]
        self.assertEqual(leftovers, [])

        # 원자적 저장: tmp 파일에 쓰고 os.replace 로 교체하는지 확인
        calls = []
        real_replace = os.replace

        def spy_replace(src, dst):
            calls.append((src, dst))
            self.assertTrue(os.path.isfile(src), "replace 전에 tmp 파일 존재")
            self.assertEqual(os.path.abspath(dst), os.path.abspath(samguk.SAVE_FILE))
            self.assertTrue(src.endswith(".tmp"))
            return real_replace(src, dst)

        samguk.os.replace = spy_replace
        try:
            with samguk.DB_LOCK:
                d = samguk.load_db()
                d["u-save"]["gold"] = 12_345_678
                samguk.save_db(d)
        finally:
            samguk.os.replace = real_replace
        self.assertEqual(len(calls), 1, "os.replace 로 원자적 교체")
        self.assertEqual(self.get_player("u-save")["gold"], 12_345_678)

        # 재로딩(재시작 시뮬레이션): 모듈 캐시 없이 파일에서 그대로 복원
        db2 = samguk.load_db()
        self.assertIn("u-save", db2)
        self.post("둔전", "u-save")  # 재로딩 후 쓰기 — 골드는 변하지 않음(군량만)
        self.assertEqual(self.get_player("u-save")["gold"], 12_345_678)
        os.remove(samguk.SAVE_FILE)
        self.assertEqual(samguk.load_db(), {}, "세이브 파일이 없으면 빈 DB")

        # 파일이 깨진 경우에도 서버는 죽지 않고 새로 시작
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            f.write("{broken json")
        self.assertEqual(samguk.load_db(), {})
        rr = self.post("내정보", "u-save2")
        self.assertIn("관직", self.all_text(rr))
        self.assertIn("u-save2", self.load_save())

    def test_51_concurrency_thread_lock_no_lost_updates(self):
        # 같은 유저에게 동시 요청 40건 (8스레드 × 5회) → 하나도 유실 없어야 함
        # [v2.6.0] 모병은 하루 5회 제한이 생겼으므로, 횟수 제한 없는 '군량 병력'(20석→+10명)으로 동시성 검증
        self.post("내정보", "race-1")
        self.set_player("race-1", gold=0, food=40 * 20, troops=0)  # 딱 40회 군량 병력 가능
        errors = []

        def worker():
            c = samguk.app.test_client()
            try:
                for _ in range(5):
                    r = c.post("/webhook",
                               json={"userRequest": {"utterance": "군량 병력", "user": {"id": "race-1"}}},
                               headers=BASE_HEADERS)
                    if r.status_code != 200:
                        errors.append(r.status_code)
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        p = self.get_player("race-1")
        self.assertEqual(p["troops"], 8 * 5 * 10, "동시 요청에도 군사 수 유실 없음")
        self.assertEqual(p["food"], 0)
        self.assertEqual(p["troops"] // 10 + p["food"] // 20, 40, "총량 보존")

        # 서로 다른 유저 12명 동시 첫 접속 → 12명 모두 저장 (가짜 유실 없음)
        def worker2(i):
            c = samguk.app.test_client()
            try:
                r = c.post("/webhook",
                           json={"userRequest": {"utterance": "출석", "user": {"id": f"multi-{i}"}}},
                           headers=BASE_HEADERS)
                if r.status_code != 200:
                    errors.append(r.status_code)
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        threads = [threading.Thread(target=worker2, args=(i,)) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        db = self.load_save()
        for i in range(12):
            uid = f"multi-{i}"
            self.assertIn(uid, db)
            self.assertEqual(db[uid]["gold"], 15_000_000, "모든 유저가 출석 1회 반영")
        names = [db[f"multi-{i}"]["name"] for i in range(12)]
        self.assertEqual(len(set(names)), 12, "랜덤 이름 중복 없음")

    def test_52_old_save_format_migration(self):
        # 턴 171 Gemini 구버전 세이브 형식(sword_index, territories dict, enhance_level=1)과 호환
        legacy = {
            "legacy-1": {
                "name": "장수_1234", "faction": "위(魏)", "gold": 5_000_000,
                "sword_index": 2, "enhance_level": 7,
                "territories": {"낙양": 2, "업성": 1}, "last_supply": 0,
                "last_war": 0, "last_pillage": 0, "mission_count": 3,
            }
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(legacy, f, ensure_ascii=False)
        r = self.post("내정보", "legacy-1")
        t = self.all_text(r)
        self.assertIn("장수_1234", t)
        self.assertIn("+7강", t)
        p = self.get_player("legacy-1")
        self.assertEqual(p["enhance_level"], 7)
        self.assertEqual(p["tier"], 1)
        self.assertIn(p["weapon"], samguk.WEAPONS_T1)
        self.assertEqual(p["territories"], {"낙양궁": 2, "업성궁": 1})
        for obsolete in ("sword_index", "mission_count", "last_supply"):
            self.assertNotIn(obsolete, p)


class _MockUpstashRedis:
    """Upstash Redis REST 와 같은 형태의 로컬 mock.
    POST / body=["GET", key] / ["SET", key, value] (Authorization: Bearer <token>) → {"result": ...}
    """

    def __init__(self, token="tok-mock-secret-9f3a7c"):
        self.token = token
        self.data = {}
        self.commands = []
        self.fail_get = False
        self.fail_set = False
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, payload):
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0) or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    cmd = json.loads(raw.decode("utf-8"))
                except Exception:
                    cmd = None
                outer.commands.append(cmd)
                if self.headers.get("Authorization", "") != f"Bearer {outer.token}":
                    self._send(401, {"error": "UNAUTHORIZED"})
                    return
                op = str(cmd[0]).upper() if isinstance(cmd, list) and cmd else ""
                if op == "GET":
                    if outer.fail_get:
                        self._send(500, {"error": "mock failure"})
                        return
                    self._send(200, {"result": outer.data.get(cmd[1])})
                elif op == "SET":
                    if outer.fail_set:
                        self._send(500, {"error": "mock failure"})
                        return
                    outer.data[cmd[1]] = cmd[2]
                    self._send(200, {"result": "OK"})
                else:
                    self._send(400, {"error": "unsupported"})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def count(self, op):
        return sum(1 for c in self.commands if isinstance(c, list) and c and str(c[0]).upper() == op)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ══════════════════════════════════════════════════════════════════════════════
class TestUpstashStorage(SamgukTestCase):
    """무료 외부 DB — Upstash Redis REST 연동 검증 (mock HTTP 서버)."""

    def _start_mock(self):
        mock = _MockUpstashRedis()
        self.addCleanup(mock.close)
        return mock

    def test_60_env_unset_keeps_file_backend(self):
        self.assertEqual(samguk.storage_backend(), "file")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["storage_backend"], "file")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["storage_loaded"])
        self.assertIsNone(h["storage_error"])
        # 기존 로컬 파일 저장 동작 그대로
        self.post("내정보", "file-u")
        self.assertTrue(os.path.isfile(samguk.SAVE_FILE))
        self.assertIn("file-u", self.load_save())

        # 환경 변수 한쪽만 있으면 여전히 file 모드
        os.environ["UPSTASH_REDIS_REST_URL"] = "https://example.upstash.io"
        self.assertEqual(samguk.storage_backend(), "file")
        self.post("출석", "file-u")
        self.assertEqual(self.load_save()["file-u"]["gold"], 15_000_000)

    def test_61_upstash_save_restore_after_restart(self):
        mock = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url + "/"  # 끝 '/' 자동 제거 확인
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        self.assertEqual(samguk.storage_backend(), "upstash")

        # 첫 /health: 신규 빈 DB(result null) → players 0, 로드 완료
        h = self.client.get("/health").get_json()
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["storage_loaded"])
        self.assertIsNone(h["storage_error"])
        self.assertEqual(h["players"], 0)
        self.assertEqual(mock.count("GET"), 1)
        self.assertEqual(mock.commands[0], ["GET", "samguk:db:v1"])

        self.post("내정보", "up-1")
        self.post("출석", "up-1")
        self.assertEqual(mock.count("SET"), 2)
        self.assertEqual(mock.commands[-1][0], "SET")
        self.assertEqual(mock.commands[-1][1], "samguk:db:v1")
        self.assertEqual(json.loads(mock.commands[-1][2])["up-1"]["gold"], 15_000_000)

        # 캐시 로드 완료 후에는 추가 GET 없음 (매 요청마다 Redis 커맨드 낭비 금지)
        self.client.get("/health")
        self.post("모병 10", "up-1")
        self.assertEqual(mock.count("GET"), 1)

        # 재시작 시뮬레이션: 캐시 + 로컬 파일 모두 제거 → /health만으로 Upstash 복원 증명
        samguk.reset_storage_state()
        os.remove(samguk.SAVE_FILE)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["players"], 1)
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["storage_loaded"])
        db = samguk.load_db()
        self.assertIn("up-1", db)
        self.assertEqual(db["up-1"]["gold"], 10_000_000, "출석 15M → 모병 10명 -5M")
        self.assertEqual(db["up-1"]["troops"], 10)
        self.assertEqual(mock.count("GET"), 2, "재시작 후 GET 1회만")

        # 반환값은 깊은 복사본 → 외부 변조가 캐시를 오염시키지 않음
        db["up-1"]["gold"] = 1
        self.assertEqual(samguk.load_db()["up-1"]["gold"], 10_000_000)

        # /health 응답에 토큰·URL 미노출
        raw = self.client.get("/health").get_data(as_text=True)
        self.assertNotIn(mock.token, raw)
        self.assertNotIn(mock.url, raw)
        self.assertNotIn("127.0.0.1", raw)
        self.assertNotIn("upstash.io", raw)

    def test_62_custom_db_key_is_used(self):
        mock = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        os.environ["UPSTASH_DB_KEY"] = "samguk:custom:v2"
        self.post("내정보", "key-u")
        self.assertEqual(mock.commands[0], ["GET", "samguk:custom:v2"])
        self.assertEqual(mock.commands[-1][0], "SET")
        self.assertEqual(mock.commands[-1][1], "samguk:custom:v2")
        self.assertIn("key-u", json.loads(mock.data["samguk:custom:v2"]))

    def test_63_load_failure_never_overwrites_remote(self):
        mock = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        original = {"keep-1": {"name": "관우", "gold": 7_777_777, "troops": 30}}
        mock.data["samguk:db:v1"] = json.dumps(original, ensure_ascii=False)
        # 로컬 파일에는 다른(오래된) 데이터가 있다고 가정
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({"local-old": {"name": "장비", "gold": 1}}, f, ensure_ascii=False)

        mock.fail_get = True
        h = self.client.get("/health").get_json()
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertFalse(h["storage_ok"])
        self.assertFalse(h["storage_loaded"])
        self.assertTrue(str(h["storage_error"]).startswith("load_error:HTTP500"))
        self.assertEqual(h["players"], 1, "실패 시 직전 캐시가 없으면 로컬 파일 폴백")
        self.assertTrue(samguk._last_load_failed)

        # 실패 상태에서 저장 → 로컬 파일에는 안전 저장, 원격 SET은 반드시 생략
        with samguk.DB_LOCK:
            db = samguk.load_db()
            db["local-old"]["gold"] = 2
            samguk.save_db(db)
        self.assertEqual(mock.count("SET"), 0, "빈/오래된 DB로 원격 덮어쓰기 금지")
        self.assertEqual(json.loads(mock.data["samguk:db:v1"]), original)
        with open(samguk.SAVE_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["local-old"]["gold"], 2)

        # GET 복구 → 다음 load_db에서 원격 재시도 → 원격 데이터 복원 + 에러 해소
        mock.fail_get = False
        gets_before = mock.count("GET")
        h = self.client.get("/health").get_json()
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["storage_loaded"])
        self.assertIsNone(h["storage_error"])
        self.assertFalse(samguk._last_load_failed)
        self.assertEqual(mock.count("GET"), gets_before + 1)
        db = samguk.load_db()
        self.assertIn("keep-1", db)
        self.assertEqual(db["keep-1"]["gold"], 7_777_777)
        self.assertEqual(mock.count("SET"), 0, "장애 중 원격 SET 발생 없음")

    def test_64_save_failure_sets_error_and_recovers(self):
        mock = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        self.client.get("/health")  # 정상 로드
        mock.fail_set = True
        rr = self.post("내정보", "up-savefail")  # SET 500이어도 서버는 200 정상 응답
        self.assert_skill_format(rr)
        h = self.client.get("/health").get_json()
        self.assertFalse(h["storage_ok"])
        self.assertEqual(h["storage_error"], "save_error:HTTP500")
        self.assertTrue(h["storage_loaded"])
        self.assertEqual(h["players"], 1, "인메모리 캐시 유지")
        raw = self.client.get("/health").get_data(as_text=True)
        self.assertNotIn(mock.token, raw)

        # SET 복구 → 다음 저장에서 에러 해소 + 원격 반영
        mock.fail_set = False
        self.post("출석", "up-savefail")
        h = self.client.get("/health").get_json()
        self.assertTrue(h["storage_ok"])
        self.assertIsNone(h["storage_error"])
        stored = json.loads(mock.data["samguk:db:v1"])
        self.assertEqual(stored["up-savefail"]["gold"], 15_000_000)

    def test_65_wrong_token_401_no_secret_leak(self):
        mock = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = "wrong-token-ABCDEF"
        resp = self.client.get("/health")
        h = resp.get_json()
        self.assertEqual(h["storage_error"], "load_error:HTTP401")
        self.assertFalse(h["storage_ok"])
        self.assertFalse(h["storage_loaded"])
        raw = resp.get_data(as_text=True)
        self.assertNotIn("wrong-token-ABCDEF", raw)
        self.assertNotIn(mock.token, raw)
        self.assertNotIn(mock.url, raw)
        # 실패 상태의 save_db는 원격 요청 자체를 보내지 않음
        with samguk.DB_LOCK:
            samguk.save_db({"x": {"name": "y"}})
        self.assertEqual(mock.commands, [["GET", "samguk:db:v1"]])


# ══════════════════════════════════════════════════════════════════════════════
class TestV11Income(SamgukTestCase):
    """v1.1.0 수급처 확장 — 출석 · 의뢰소([의뢰소] 게시판 · 의뢰 1~5)"""

    def test_70_attendance_day1_and_same_day_reject(self):
        self.post("내정보", "att-1")
        r = self.post("출석", "att-1")
        t = self.all_text(r)
        self.assertIn("일일 출석", t)
        self.assertIn("1,000만", t)
        p = self.get_player("att-1")
        self.assertEqual(p["gold"], 5_000_000 + 10_000_000)
        self.assertEqual(p["attendance_streak"], 1)
        self.assertEqual(p["attendance_total"], 1)
        self.assertEqual(p["attendance_last_date"], samguk.today_kst(self.now))
        labels = [q["label"] for q in r["template"].get("quickReplies", [])]
        self.assertEqual(labels, ["검강화", "방지권", "내정보", "둔전"])
        for gone in ("의뢰", "토벌", "보급"):
            self.assertNotIn(gone, labels, "삭제 기능은 빠른 답장에도 없음")
        # 같은 날 재출석 거절
        t2 = self.all_text(self.post("출석", "att-1"))
        self.assertIn("이미", t2)
        p2 = self.get_player("att-1")
        self.assertEqual(p2["gold"], p["gold"])
        self.assertEqual(p2["attendance_total"], 1)
        # 별칭·슬래시도 같은 명령으로 동작
        for alias in ("출석체크", "/출석", "출석 체크"):
            ta = self.all_text(self.post(alias, "att-1"))
            self.assertIn("이미", ta)

    def test_71_attendance_streak_7_days_milestone_and_break(self):
        uid = "att-streak"
        self.post("내정보", uid)
        self.freeze_seal_reward()  # [v1.4.0] 옥새 주간 결산 보상 격리
        rewards = [10, 13, 16, 19, 22, 25, 80]  # 7일차 = 3,000만 + 7일 보너스 5,000만
        total = 0
        for day, rw in enumerate(rewards, 1):
            before = self.get_player(uid)["gold"]
            t = self.all_text(self.post("출석", uid))
            after = self.get_player(uid)["gold"]
            # [v2.8.0] 출석 시 천자 하사 자동 청원 — 하루 전 유일 청원자라 다음 날 출석에서 황은 +1억 G 정산
            rg = 100_000_000 if day > 1 else 0
            self.assertEqual(after - before, rw * 1_000_000 + rg, f"{day}일차 보상")
            p = self.get_player(uid)
            self.assertEqual(p["attendance_streak"], day)
            self.assertEqual(p["attendance_total"], day)
            if day == 7:
                self.assertIn("보너스", t)
                self.assertIn("5,000만", t)
            total += rw
            self.now += 24 * 3600
        self.assertEqual(self.get_player(uid)["gold"], 5_000_000 + total * 1_000_000 + 6 * 100_000_000)

        # 8일차(연속)는 3,000만 (보너스 없음) + 7일차 청원분 황은 1억
        before = self.get_player(uid)["gold"]
        self.post("출석", uid)
        self.assertEqual(self.get_player(uid)["gold"] - before, 30_000_000 + 100_000_000)
        self.assertEqual(self.get_player(uid)["attendance_streak"], 8)
        self.now += 24 * 3600

        # 하루 건너뛰면 연속 리셋 → 1일차 1,000만 (+ 8일차 청원분 황은 1억)
        self.now += 24 * 3600
        before = self.get_player(uid)["gold"]
        self.post("출석", uid)
        p = self.get_player(uid)
        self.assertEqual(p["gold"] - before, 10_000_000 + 100_000_000)
        self.assertEqual(p["attendance_streak"], 1)
        self.assertEqual(p["attendance_total"], 9)

    def test_72_attendance_kst_midnight_boundary(self):
        uid = "att-kst"
        self.post("내정보", uid)
        self.now = fixed_ts(2026, 12, 26, 23, 59)
        self.set_player(uid, attendance_last_date="", attendance_streak=0, attendance_total=0)
        self.post("출석", uid)
        self.assertEqual(self.get_player(uid)["attendance_last_date"], "2026-12-26")
        t_block = self.all_text(self.post("출석", uid))
        self.assertIn("이미", t_block)
        self.now = fixed_ts(2026, 12, 27, 0, 1)
        before = self.get_player(uid)["gold"]
        self.post("출석", uid)
        p = self.get_player(uid)
        # [v2.8.0] 전날 유일 청원자라 천자 하사 황은 1억 G 자동 정산 + 2일차 1,300만
        self.assertEqual(p["gold"] - before, 13_000_000 + 100_000_000)
        self.assertEqual(p["attendance_streak"], 2)
        self.assertEqual(p["attendance_last_date"], "2026-12-27")

    def test_73_commission_board_format_and_troop_gate(self):
        """[v2.4.0] 의뢰소 삭제 — 어떤 의뢰 명령도 짧은 정리 안내 한 줄만, 상태 변화 없음."""
        uid = "cm-board"
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("의뢰", "의뢰소", "일일의뢰", "/의뢰", "/의뢰소", "순찰", "수주", "의뢰 1", "의뢰 5", "군량 의뢰"):
            r = self.post(cmd, uid)
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertNotIn("의뢰소", t)
            self.assertEqual(len(self.cards(r)), 0, cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "삭제 기능 입력은 상태를 바꾸지 않는다")
        saved = self.get_player(uid)
        for k in ("patrol_count", "commission_done_ids", "patrol_date"):
            self.assertIn(k, saved, "기존 데이터 필드 보존")
        self.assertNotIn("의뢰", self.all_text(self.post("튜토리얼", uid)))
        self.assertNotIn("의뢰", self.all_text(self.post("알수없는명령", uid)))

    def test_74_commission_success_territory_bonus_and_duplicate(self):
        """[v2.4.0] 의뢰 보상·영지 보너스 경로 제거 — 기존 보유 데이터는 그대로 보존."""
        uid = "cm-ok"
        self.post("내정보", uid)
        self.set_player(uid, troops=4, gold=24_000_000, territories={"태항산": 1, "형주": 1},
                        patrol_count=1, patrol_date=samguk.today_kst(self.now), commission_done_ids=[1])
        self.post("내정보", uid)  # 정규화 1회 반영 후 스냅샷
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("의뢰 1", "의뢰 5", "/의뢰 4", "수주 2", "의뢰2"):
            t = self.all_text(self.post(cmd, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
        p = self.get_player(uid)
        self.assertEqual(json.dumps(p, sort_keys=True), before, "의뢰 입력으로 골드·병력·영지가 변하지 않는다")
        self.assertEqual(p["gold"], 24_000_000)
        self.assertEqual(p["troops"], 4)
        self.assertEqual(p["patrol_count"], 1)
        self.assertEqual(p["commission_done_ids"], [1])

    def test_75_commission_failure_consolation_and_territory_cap(self):
        """[v2.4.0] 의뢰 실패·위로금 경로 제거 — 보조 상수/데이터 보존 확인 + 잘못된 번호도 안내만."""
        uid = "cm-fail"
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("의뢰 9", "의뢰 4", "군량 의뢰", "의뢰"):
            t = self.all_text(self.post(cmd, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        self.assertEqual(samguk.commission_consolation(9_000_000), 2_000_000)
        self.assertEqual(samguk.commission_consolation(45_000_000), 9_000_000)

    def test_76_quick_replies_tutorial_fallback_scope(self):
        labels = [q["label"] for q in samguk.default_quick_replies()]
        self.assertEqual(
            labels,
            ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"],
        )
        self.assertEqual(len(labels), 10)
        for gone in ("의뢰", "토벌", "보급", "화계", "숫돌"):
            self.assertNotIn(gone, labels)
        self.post("내정보", "tut-v11")
        tut = self.all_text(self.post("튜토리얼", "tut-v11"))
        for cmd in ("출석", "파방강화", "검판매", "천하비무", "영지점령", "환생", "장군 훈련"):
            self.assertIn(cmd, tut)
        for gone in ("의뢰", "토벌", "화계", "보급", "철강화", "숫돌", "군량 환전"):
            self.assertNotIn(gone, tut)
        fb = self.all_text(self.post("알수없는명령", "tut-v11"))
        self.assertEqual(fb, "주군, 정해지지 않은 군령입니다.")
        self.assertEqual(self.all_text(self.post("퀴즈", "tut-v11")), "주군, 정해지지 않은 군령입니다.")
        self.assertEqual(self.all_text(self.post("업적", "tut-v11")), "주군, 정해지지 않은 군령입니다.")
        self.assertEqual(samguk.SUPPLY_BASE_GOLD, 5_000_000, "보급 상수는 데이터로 보존")



# ══════════════════════════════════════════════════════════════════════════════
class TestRaidAndProtectV11(SamgukTestCase):
    """v1.1.0 — 토벌(파괴방지권 획득) · 방지권 · 최초 파괴 방어 · 검강화 연동"""

    def _new(self, uid, **fields):
        self.post("내정보", uid)
        if fields:
            self.set_player(uid, **fields)
        return self.get_player(uid)

    def test_80_raid_menu_aliases_and_default_fields(self):
        self.post("내정보", "rd-menu")
        p = self.get_player("rd-menu")
        self.assertTrue(p["first_destroy_shield"], "기본: 최초 파괴 방어 보유")
        self.assertEqual(p["protect_tickets"], 0)
        # [v1.1.1 변경] 기본 protect_mode: "18"(v1.1.0 자동) → "off"(파방: 수동 (파방강화))
        self.assertEqual(p["protect_mode"], "off")
        self.assertTrue(p["protect_manual_v111"], "신규 플레이어는 v1.1.1 마이그레이션 완료 상태")
        self.assertEqual(p["raid_date"], "")
        self.assertEqual(p["raid_count"], 0)
        self.assertEqual(p["raid_pity"], 0)
        before = json.dumps(p, sort_keys=True)
        for cmd in ("토벌", "보스", "던전", "/토벌", "토벌 초급", "토벌 전설", "군량 토벌"):
            r = self.post(cmd, "rd-menu")
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(len(self.cards(r)), 0, cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(json.dumps(self.get_player("rd-menu"), sort_keys=True), before, "토벌 입력은 상태 변화 없음")
        for k in ("raid_date", "raid_count", "raid_pity"):
            self.assertIn(k, self.get_player("rd-menu"), "기존 토벌 데이터 필드 보존")

    def test_81_raid_win_chance_formula_and_clamps(self):
        cases = [
            (0, 0, 0, {"초급": 65.0, "중급": 35.0, "상급": 20.0}),
            (10, 20, 350, {"초급": 75.5, "중급": 63.0, "상급": 35.8}),
            (15, 40, 625, {"초급": 83.8, "중급": 85.0, "상급": 48.1}),
            (19, 100, 1285, {"초급": 90.0, "중급": 85.0, "상급": 75.0}),
            (20, 200, 2300, {"초급": 90.0, "중급": 85.0, "상급": 75.0}),
        ]
        for lv, troops, power, exp in cases:
            p = samguk.normalize_player({"enhance_level": lv, "tier": 1, "troops": troops, "territories": {}}, self.now)
            self.assertEqual(samguk.calc_power(p), power)
            for tier, val in exp.items():
                self.assertEqual(samguk.raid_win_chance(p, tier), val, (lv, troops, tier))
        for lv in range(21):
            for troops in (0, 20, 40, 100, 500):
                p = samguk.normalize_player({"enhance_level": lv, "tier": 1, "troops": troops, "territories": {}}, self.now)
                self.assertTrue(55.0 <= samguk.raid_win_chance(p, "초급") <= 90.0)
                self.assertTrue(30.0 <= samguk.raid_win_chance(p, "중급") <= 85.0)
                self.assertTrue(20.0 <= samguk.raid_win_chance(p, "상급") <= 75.0)

    def test_82_raid_easy_win_drop_pity_and_daily_limit(self):
        """[v2.4.0] 토벌 초급 삭제 — 안내 한 줄, 골드·파괴방지권·데이터 변화 없음."""
        uid = "rd-easy"
        self._new(uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("토벌 초급", "토벌", "보스"):
            t = self.all_text(self.post(cmd, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        self.assertEqual(self.get_player(uid)["protect_tickets"], 0)

    def test_83_raid_easy_lose_consolation_no_punish(self):
        """[v2.4.0] 토벌 패배/위로금 경로 제거 — 어떤 토벌 명령도 안내만."""
        uid = "rd-lose"
        self._new(uid)
        self.rng(0.99)
        for cmd in ("토벌 중급", "토벌 상급", "군량 토벌"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(self.get_player(uid)["gold"], 5_000_000)

    def test_84_raid_mid_win_guaranteed_ticket_and_lose(self):
        """[v2.4.0] 토벌 중급 삭제 — 파괴방지권 지급 경로 제거, 보유 파괴방지권은 보존."""
        uid = "rd-mid"
        self._new(uid, protect_tickets=2)
        t = self.all_text(self.post("토벌 중급", uid))
        self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.get_player(uid)["protect_tickets"], 2, "보유 파괴방지권 보존")
        self.assertEqual(self.get_player(uid)["gold"], 5_000_000)

    def test_85_raid_top_ticket_one_or_two_and_lose(self):
        """[v2.4.0] 토벌 상급 삭제 — 별칭 포함 안내만, 상태 변화 없음."""
        uid = "rd-top"
        self._new(uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("토벌 상급", "토벌상급", "/토벌 상급"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)

    def test_86_protect_command_view_and_mode_settings(self):
        uid = "pr-mode"
        self._new(uid)
        # [v1.1.1 변경] v1.1.0 기본값 "+18강 자동" → "파방: 수동 (파방강화)" (기본 off)
        v = self.all_text(self.post("방지권", uid))
        self.assertIn("파괴방지권", v)
        self.assertIn("최초 파괴 방어", v)
        self.assertIn("보유", v)
        self.assertIn("수동 (파방강화)", v)
        self.assertIn("0장", v)
        for mode in ("10", "15", "18", "19"):
            t = self.all_text(self.post(f"방지권 {mode}", uid))
            self.assertIn(f"+{mode}강", t)
            self.assertIn(f"+{mode}강~ 자동", t, "명시적으로 켜면 자동 모드 표시")
            self.assertEqual(self.get_player(uid)["protect_mode"], mode)
        self.post("/방지권 15", uid)
        self.assertEqual(self.get_player(uid)["protect_mode"], "15")
        self.post("방지권 18강", uid)
        self.assertEqual(self.get_player(uid)["protect_mode"], "18")
        for off in ("끔", "off", "해제", "끄기"):
            self.post("방지권 18", uid)
            t = self.all_text(self.post(f"방지권 {off}", uid))
            self.assertIn("해제", t)
            self.assertEqual(self.get_player(uid)["protect_mode"], "off")
        self.post("방지권 18", uid)
        self.assertIn("설정할 수 없습니다", self.all_text(self.post("방지권 12", uid)))
        self.assertEqual(self.get_player(uid)["protect_mode"], "18")
        self.assertIn("설정할 수 없습니다", self.all_text(self.post("방지권 abc", uid)))
        self.assertEqual(self.get_player(uid)["protect_mode"], "18")

    def test_87_first_destroy_shield_blocks_once_then_ticket_then_reset(self):
        uid = "sh-1"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  protect_tickets=2, protect_mode="18")
        p = self.get_player(uid)
        self.assertTrue(p["first_destroy_shield"])
        gold0 = p["gold"]
        self.rng(0.80)  # +19→+20: 80.0 → 파괴
        r = self.post("검강화", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("최초 파괴 방어 발동", t)
        self.assertIn("+19강", t)
        self.assertEqual(p["enhance_level"], 19, "최초 파괴 방어: 단계 유지 (0강 초기화 금지)")
        self.assertFalse(p["first_destroy_shield"])
        self.assertEqual(p["protect_tickets"], 2, "무료 최초 방어가 먼저 → 파괴방지권은 소모하지 않음")
        self.assertEqual(p["gold"], gold0 - samguk.enhance_cost(19))
        self.assertEqual(len(self.cards(r)), 1)

        # 두 번째 파괴: 파괴방지권 발동 (lv19 ≥ mode 18) → 1장 소모, 19강 유지
        self.rng(0.80)
        t2 = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("파괴방지권 발동", t2)
        self.assertIn("남은 파괴방지권: 1장", t2)
        self.assertEqual(p["enhance_level"], 19)
        self.assertEqual(p["protect_tickets"], 1)

        # 세 번째 파괴: 마지막 1장 소모 → 19강 유지
        self.rng(0.80)
        self.post("검강화", uid)
        p = self.get_player(uid)
        self.assertEqual(p["enhance_level"], 19)
        self.assertEqual(p["protect_tickets"], 0)

        # 네 번째 파괴: 방어 수단 없음 → 기존 규칙대로 +0강 초기화
        self.rng(0.80)
        t4 = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("파괴", t4)
        self.assertEqual(p["enhance_level"], 0, "방어 수단 소진 후에는 +0강 초기화")
        self.assertEqual(p["protect_tickets"], 0)

    def test_88_ticket_threshold_and_mode_off(self):
        uid = "sh-th"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=12,
                  first_destroy_shield=False, protect_tickets=2, protect_mode="18")
        self.rng(0.95)  # +12→+13: 40/54/6 → 95 ≥ 94 → 파괴
        r = self.post("검강화", uid)
        p = self.get_player(uid)
        self.assertIn("파괴", self.all_text(r))
        self.assertEqual(p["enhance_level"], 0)
        self.assertEqual(p["protect_tickets"], 2, "기준 미만에서는 방지권 소모 없음")

        uid2 = "sh-18"
        self._new(uid2, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=18,
                  first_destroy_shield=False, protect_tickets=1, protect_mode="18")
        self.rng(0.85)  # +18→+19: 10/72/18 → 85 ≥ 82 → 파괴
        t2 = self.all_text(self.post("검강화", uid2))
        p2 = self.get_player(uid2)
        self.assertIn("파괴방지권 발동", t2)
        self.assertEqual(p2["enhance_level"], 18)
        self.assertEqual(p2["protect_tickets"], 0)

        uid3 = "sh-off"
        self._new(uid3, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  first_destroy_shield=False, protect_tickets=3, protect_mode="off")
        self.rng(0.80)
        t3 = self.all_text(self.post("검강화", uid3))
        p3 = self.get_player(uid3)
        self.assertIn("파괴", t3)
        self.assertEqual(p3["enhance_level"], 0)
        self.assertEqual(p3["protect_tickets"], 3, "보호 꺼짐 → 방지권 미소모")

        uid4 = "sh-19"
        self._new(uid4, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=18,
                  first_destroy_shield=False, protect_tickets=1, protect_mode="19")
        self.rng(0.85)
        self.post("검강화", uid4)
        p4 = self.get_player(uid4)
        self.assertEqual(p4["enhance_level"], 0, "+19 기준에서는 +18이 보호되지 않음")
        self.assertEqual(p4["protect_tickets"], 1)

        uid5 = "sh-10"
        self._new(uid5, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=10,
                  first_destroy_shield=False, protect_tickets=1, protect_mode="10")
        self.rng(0.98)  # +10→+11: 50/48/2 → 98 ≥ 98 → 파괴
        t5 = self.all_text(self.post("검강화", uid5))
        p5 = self.get_player(uid5)
        self.assertIn("파괴방지권 발동", t5)
        self.assertEqual(p5["enhance_level"], 10)
        self.assertEqual(p5["protect_tickets"], 0)

    def test_89_success_and_keep_never_consume_ticket_or_shield(self):
        uid = "sh-keep"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  protect_tickets=2, protect_mode="18")
        self.rng(0.049)  # 성공 (4.9 < 5)
        t = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("강화 성공", t)
        self.assertEqual(p["enhance_level"], 20)
        self.assertEqual(p["protect_tickets"], 2)
        self.assertTrue(p["first_destroy_shield"])
        self.set_player(uid, enhance_level=19)
        self.rng(0.5)  # 유지 (50 < 5+75=80)
        t2 = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("강화 유지", t2)
        self.assertEqual(p["enhance_level"], 19)
        self.assertEqual(p["protect_tickets"], 2)
        self.assertTrue(p["first_destroy_shield"])
        self.assertIn("파괴방지권 2장", t2)
        self.assertIn("최초 파괴 방어: 보유", t2)

    def test_90_info_displays_protection_and_new_daily_status(self):
        """[v2.4.0] 내정보 초심플 — 현재 정보만. 다음 강화 비용·판매가·확률·안내 문구 없음."""
        uid = "sh-info"
        self._new(uid, protect_tickets=1, protect_mode="15", gold=12_345_678, food=32, iron=7,
                  dragon_stone=3, general_tickets=2, troops=45, week_score=77, territories={"형주": 2},
                  weapon="청룡언월도", tier=2, enhance_level=11)
        t = self.all_text(self.post("내정보", uid))
        for must in ("파괴방지권 1장", "골드", "군량 32석", "소환권 2장",
                     "병력 45명", "영지 1곳", "주간 점수 77점", "청룡언월도 (2티어 +11강)", "관직"):
            self.assertIn(must, t, must)
        for gone in ("현철", "용린석", "창병", "방패병", "궁수"):
            self.assertNotIn(gone, t, gone)
        for banned in ("다음 강화", "강화 비용", "강화비용", "판매 비용", "판매비용", "판매가", "판매 금액", "확률"):
            self.assertNotIn(banned, t, f"내정보에 '{banned}' 금지")
        for gone in ("파방:", "최초 파괴 방어:", "의뢰:", "토벌:", "오늘 보급", "숫돌"):
            self.assertNotIn(gone, t, f"내정보에 '{gone}' 금지")
        self.assertLessEqual(len(t), 1000)
        self.assertEqual(len(t.split("\n")), len([x for x in t.split("\n") if True]))
        self.assertGreaterEqual(len(t.split("\n")), 5)
        default_uid = "sh-info-def"
        self._new(default_uid)
        info_def = self.all_text(self.post("내정보", default_uid))
        self.assertIn("미배치", info_def)
        self.assertNotIn("다음 강화", info_def)



# ══════════════════════════════════════════════════════════════════════════════
class TestProtectManualV111(SamgukTestCase):
    """v1.1.1 — '파방 원할 때 쓰게': 기본 파방 수동(off) · 1회성 마이그레이션 · '파방강화' · 파방 별칭"""

    def _new(self, uid, **fields):
        self.post("내정보", uid)
        if fields:
            self.set_player(uid, **fields)
        return self.get_player(uid)

    @staticmethod
    def _labels(data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    def _write_raw_db(self, db):
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False)

    def test_93_legacy_v110_player_migrates_once_to_off_preserving_everything(self):
        wk = samguk.kst_week_key(self.now)
        legacy = {
            "name": "관운장", "faction": "촉(蜀)", "gold": 123_456_789, "troops": 40,
            "tier": 2, "weapon": "청룡신월도", "enhance_level": 17,
            "territories": {"형주": 4, "강하": 2}, "supply_date": "2026-12-27", "supply_count": 1,
            "pillage_date": "", "pillage_count": 0, "war_times": [], "week_key": wk, "week_score": 55,
            "created_at": 1_750_000_000,
            # v1.1.0에서 기본값 "18"이 저장된 상태 · protect_manual_v111 없음
            "first_destroy_shield": True, "protect_tickets": 3, "protect_mode": "18",
            "raid_date": "", "raid_count": 0, "raid_pity": 0,
        }
        self._write_raw_db({"legacy-v110": json.loads(json.dumps(legacy))})

        info = self.all_text(self.post("내정보", "legacy-v110"))
        p = self.get_player("legacy-v110")
        self.assertIn("관운장", info)
        self.assertIn("청룡신월도 (2티어 +17강)", info)
        self.assertIn("파괴방지권 3장", info)
        self.assertNotIn("다음 강화", info)
        self.assertEqual(p["protect_mode"], "off", "v1.1.0 기본 18 → v1.1.1 수동(off) 1회성 전환")
        self.assertIs(p["protect_manual_v111"], True)
        for k in ("gold", "troops", "tier", "weapon", "enhance_level", "territories",
                  "first_destroy_shield", "protect_tickets", "week_score"):
            self.assertEqual(p[k], legacy[k], f"기존 필드 보존: {k}")

        # 이후 플레이어 선택은 영구 유지 — '파방 18' 설정 → 재조회·재정규화에도 그대로
        self.assertIn("+18강~ 자동", self.all_text(self.post("파방 18", "legacy-v110")))
        self.assertEqual(self.get_player("legacy-v110")["protect_mode"], "18")
        again = self.all_text(self.post("내정보", "legacy-v110"))
        self.assertIn("관운장", again)
        self.assertNotIn("파방:", again, "내정보는 현재 자원·관직만")
        self.assertIn("파방 모드: +18강 이상 자동", self.all_text(self.post("방지권", "legacy-v110")))
        stored = self.get_player("legacy-v110")
        re_norm = samguk.normalize_player(json.loads(json.dumps(stored)), self.now)
        self.assertEqual(re_norm["protect_mode"], "18", "protect_manual_v111=True 이후 선택은 영구 유지")
        self.assertEqual(re_norm["protect_tickets"], 3)
        self.assertTrue(re_norm["first_destroy_shield"])
        # '파방 켬' → all 유지, '방지권 끔' → off
        self.post("파방 켬", "legacy-v110")
        self.assertEqual(self.get_player("legacy-v110")["protect_mode"], "all")
        self.post("방지권 끔", "legacy-v110")
        self.assertEqual(self.get_player("legacy-v110")["protect_mode"], "off")
        # 신규 플레이어는 처음부터 off + 플래그 True
        n = self._new("fresh-v111")
        self.assertEqual(n["protect_mode"], "off")
        self.assertIs(n["protect_manual_v111"], True)

    def test_94_plain_enhance_off_never_consumes_shield_or_tickets(self):
        uid = "pm-off"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  first_destroy_shield=True, protect_tickets=2, protect_mode="off")
        gold0 = self.get_player(uid)["gold"]
        self.rng(0.80)  # +19→+20: 80.0 → 파괴
        r = self.post("검강화", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("파괴", t)
        self.assertEqual(p["enhance_level"], 0, "기본(수동) 파괴 → 방어 수단 미소모 · +0강 초기화")
        self.assertTrue(p["first_destroy_shield"], "off에서는 최초 파괴 방어를 자동 소모하지 않음")
        self.assertEqual(p["protect_tickets"], 2, "off에서는 파괴방지권을 자동 소모하지 않음")
        self.assertEqual(p["gold"], gold0 - samguk.enhance_cost(19))
        self.assertIn("소모되지 않았습니다", t)
        self.assertIn("파방: 수동 (파방강화)", t)
        self.assertNotIn("파방강화", self._labels(r), "lv=0으로 초기화 → 파방강화 퀵리플라이 없음")
        self.assertEqual(len(self.cards(r)), 1)

    def test_95_pabang_strengthen_shield_first_then_ticket_then_no_consume_on_success_keep(self):
        uid = "pm-manual"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  first_destroy_shield=True, protect_tickets=2, protect_mode="off")
        gold0 = self.get_player(uid)["gold"]

        # 1) 파괴 → 최초 파괴 방어 먼저 소모, 파괴방지권은 그대로, +19강 유지
        self.rng(0.80)
        r1 = self.post("파방강화", uid)
        t1 = self.all_text(r1)
        p = self.get_player(uid)
        self.assertIn("파방강화", t1)
        self.assertIn("최초 파괴 방어 발동", t1)
        self.assertEqual(p["enhance_level"], 19, "파방강화: 단계 유지 (초기화 없음)")
        self.assertIs(p["first_destroy_shield"], False)
        self.assertEqual(p["protect_tickets"], 2, "최초 파괴 방어가 먼저 → 파괴방지권 미소모")
        self.assertEqual(p["gold"], gold0 - samguk.enhance_cost(19))
        self.assertEqual(len(self.cards(r1)), 1)
        labels = self._labels(r1)
        self.assertIn("파방강화", labels)
        self.assertEqual(labels.index("파방강화"), labels.index("검강화") + 1, "검강화 바로 옆에 파방강화")

        # 2) 파괴 → 이제 파괴방지권 1장 소모, +19강 유지 (슬래시 별칭 '/파방강화')
        self.rng(0.80)
        r2 = self.post("/파방강화", uid)
        t2 = self.all_text(r2)
        p = self.get_player(uid)
        self.assertIn("파괴방지권 발동", t2)
        self.assertIn("남은 파괴방지권: 1장", t2)
        self.assertEqual(p["enhance_level"], 19)
        self.assertIs(p["first_destroy_shield"], False)
        self.assertEqual(p["protect_tickets"], 1)
        self.assertIn("파방강화", self._labels(r2))

        # 3) 성공 → 방어 수단 소모 없음
        self.rng(0.049)  # 4.9 < 5 → 성공
        r3 = self.post("파방 강화", uid)
        t3 = self.all_text(r3)
        p = self.get_player(uid)
        self.assertIn("강화 성공", t3)
        self.assertIn("소모되지 않았습니다", t3)
        self.assertEqual(p["enhance_level"], 20)
        self.assertEqual(p["protect_tickets"], 1)
        self.assertIs(p["first_destroy_shield"], False)

        # 4) 유지 → 방어 수단 소모 없음
        self.set_player(uid, enhance_level=19)
        self.rng(0.5)  # 50 < 80 → 유지
        r4 = self.post("검강화 파방", uid)
        t4 = self.all_text(r4)
        p = self.get_player(uid)
        self.assertIn("강화 유지", t4)
        self.assertIn("소모되지 않았습니다", t4)
        self.assertEqual(p["enhance_level"], 19)
        self.assertEqual(p["protect_tickets"], 1)
        self.assertIs(p["first_destroy_shield"], False)

        # 남은 별칭도 모두 파방강화로 동작 (+12강처럼 기준 이하여도 수동이면 보호)
        for alias in ("방지강화", "보호강화", "검강화 방지권", "검강화 보호", "검강화파방"):
            self.set_player(uid, enhance_level=12, gold=100_000_000, protect_tickets=1,
                            first_destroy_shield=False)
            self.rng(0.95)  # +12→+13: 40/54/6 → 95 ≥ 94 → 파괴
            t = self.all_text(self.post(alias, uid))
            p = self.get_player(uid)
            self.assertIn("파괴방지권 발동", t, alias)
            self.assertEqual(p["enhance_level"], 12, alias)
            self.assertEqual(p["protect_tickets"], 0, alias)

    def test_96_pabang_strengthen_without_means_no_gold_no_roll(self):
        uid = "pm-none"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=19,
                  first_destroy_shield=False, protect_tickets=0, protect_mode="off")

        def _boom():
            raise AssertionError("파방강화 수단이 없으면 주사위를 굴리면 안 됩니다")

        samguk._rng = _boom
        r = self.post("파방강화", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn(
            "사용 가능한 최초 파괴 방어 또는 파괴방지권이 없습니다. '파방제작'으로 파괴방지권을 만들거나 일반 검강화를 이용해 주세요.",
            t,
        )
        self.assertEqual(self._labels(r), ["검강화", "파방제작", "내정보", "방지권"])
        self.assertEqual(self.cards(r), [])
        self.assertEqual(p["gold"], 100_000_000, "골드 미차감")
        self.assertEqual(p["enhance_level"], 19, "단계 변화 없음")
        self.assertEqual(p["protect_tickets"], 0)
        self.assertIs(p["first_destroy_shield"], False)

    def test_97_pabang_strengthen_below_10_warns_and_runs_normally_no_consumption(self):
        uid = "pm-low"
        self._new(uid, gold=100_000_000, tier=1, weapon="청룡언월도", enhance_level=5,
                  first_destroy_shield=True, protect_tickets=2, protect_mode="off")
        self.assertEqual(samguk.enhance_rates(9)[2], 0.0, "+9→+10 파괴 확률 0%")
        gold0 = self.get_player(uid)["gold"]
        self.rng(0.0)  # +5→+6: 75% 성공
        r = self.post("파방강화", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("현재 +5강은 파괴 확률이 0%라 파방을 쓰지 않고 일반 강화합니다.", t)
        self.assertIn("강화 성공", t)
        self.assertEqual(p["enhance_level"], 6)
        self.assertTrue(p["first_destroy_shield"])
        self.assertEqual(p["protect_tickets"], 2)
        self.assertEqual(p["gold"], gold0 - samguk.enhance_cost(5))
        self.assertEqual(len(self.cards(r)), 1)

        # +9강 유지에서도 경고 + 미소모
        self.set_player(uid, enhance_level=9, gold=100_000_000)
        self.rng(0.999)  # +9→+10: 55/45/0 → 유지 (roll < 100)
        t2 = self.all_text(self.post("파방강화", uid))
        p2 = self.get_player(uid)
        self.assertIn("현재 +9강은 파괴 확률이 0%라 파방을 쓰지 않고 일반 강화합니다.", t2)
        self.assertIn("강화 유지", t2)
        self.assertEqual(p2["enhance_level"], 9)
        self.assertTrue(p2["first_destroy_shield"])
        self.assertEqual(p2["protect_tickets"], 2)
        self.assertEqual(p2["gold"], 100_000_000 - samguk.enhance_cost(9))

    def test_98_pabang_aliases_modes_and_enhance_quick_replies(self):
        uid = "pm-alias"
        self._new(uid, gold=100_000_000, enhance_level=10, first_destroy_shield=True,
                  protect_tickets=0, protect_mode="off")
        # '파방' · '/파방' 현황 보기
        for cmd in ("파방", "/파방", "방지권", "파괴방지권"):
            v = self.all_text(self.post(cmd, uid))
            self.assertIn("파괴방지권", v, cmd)
            self.assertIn("파방 모드", v, cmd)
            self.assertIn("수동 (파방강화)", v, cmd)
            self.assertEqual(self.get_player(uid)["protect_mode"], "off", cmd)
        # 모드 전환 별칭
        for cmd, mode, expect in (
            ("파방 켬", "all", "전체 자동"),
            ("파방 on", "all", "전체 자동"),
            ("방지권 켬", "all", "전체 자동"),
            ("파방 18", "18", "+18강~ 자동"),
            ("파방 19강", "19", "+19강~ 자동"),
            ("방지권 15", "15", "+15강~ 자동"),
            ("파방 10", "10", "+10강~ 자동"),
            ("파방 끔", "off", "수동 (파방강화)"),
            ("파방 off", "off", "수동 (파방강화)"),
            ("방지권 끔", "off", "수동 (파방강화)"),
        ):
            t = self.all_text(self.post(cmd, uid))
            self.assertIn(expect, t, cmd)
            self.assertEqual(self.get_player(uid)["protect_mode"], mode, cmd)
        self.post("파방 18", uid)
        self.assertIn("설정할 수 없습니다", self.all_text(self.post("파방 12", uid)))
        self.assertEqual(self.get_player(uid)["protect_mode"], "18")
        self.post("파방 끔", uid)

        # 퀵리플라이: +10강 이상 & 방어 수단 보유 → '검강화' 바로 옆에 '파방강화'
        self.rng(0.5)  # +10→+11: 50/48/2 → roll 50 ≥ 50 → 유지
        r10 = self.post("검강화", uid)
        labels = self._labels(r10)
        self.assertIn("파방강화", labels)
        self.assertEqual(labels.index("파방강화"), labels.index("검강화") + 1)
        self.assertLessEqual(len(labels), 10)
        self.assertEqual(self.get_player(uid)["enhance_level"], 10)

        # +10강 미만이면 방어 수단이 있어도 노출 안 함 (내정보는 기본 목록 유지)
        self.set_player(uid, enhance_level=9)
        labels_info = self._labels(self.post("내정보", uid))
        self.assertEqual(labels_info, [q["label"] for q in samguk.default_quick_replies()])
        self.rng(0.6)  # +9→+10: 55/45/0 → 유지 (lv 9 그대로)
        r9 = self.post("검강화", uid)
        self.assertIn("강화 유지", self.all_text(r9))
        self.assertNotIn("파방강화", self._labels(r9))

        # +10강 이상이어도 방어 수단이 없으면 노출 안 함
        self.set_player(uid, enhance_level=10, first_destroy_shield=False, protect_tickets=0)
        self.rng(0.5)
        self.assertNotIn("파방강화", self._labels(self.post("검강화", uid)))
        # 파괴방지권만 있어도 노출
        self.set_player(uid, enhance_level=10, first_destroy_shield=False, protect_tickets=1)
        self.rng(0.5)
        self.assertIn("파방강화", self._labels(self.post("검강화", uid)))
        # +20강(최고 경지)에서는 노출 안 함
        self.set_player(uid, enhance_level=20, first_destroy_shield=True, protect_tickets=1)
        self.assertNotIn("파방강화", self._labels(self.post("검강화", uid)))

        # 자동 모드('전체 자동')를 명시적으로 켠 경우에만 일반 검강화가 자동 보호
        uid2 = "pm-all"
        self._new(uid2, gold=100_000_000, enhance_level=10, first_destroy_shield=True,
                  protect_tickets=0, protect_mode="all")
        self.rng(0.98)  # +10→+11: 98 ≥ 98 → 파괴
        t_all = self.all_text(self.post("검강화", uid2))
        p_all = self.get_player(uid2)
        self.assertIn("최초 파괴 방어 발동", t_all)
        self.assertEqual(p_all["enhance_level"], 10)
        self.assertIs(p_all["first_destroy_shield"], False)

    def test_99_version_111_and_rules_unchanged(self):
        # [v1.6.0] 버전 식별자만 갱신 — 확률표·보급·판매가·파방 기본값·영지 비용 등 규칙은 그대로
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["scenes"], 18)
        self.assertEqual(samguk.ENHANCE_TABLE[19], (5.0, 75.0, 20.0), "확률표 불변")
        self.assertEqual(samguk.ENHANCE_TABLE[18], (10.0, 72.0, 18.0), "확률표 불변")
        self.assertEqual(samguk.SUPPLY_BASE_GOLD, 5_000_000, "보급 기본 500만 불변")
        self.assertEqual(samguk.SELL_PRICES[20], 400_000_000, "20강 판매가 4억 (v2.10.1 2배)")
        tut = self.all_text(self.post("튜토리얼", "pm-doc"))
        for text in ("파방강화", "파괴방지권 제작", "천하비무"):
            self.assertIn(text, tut)
        self.assertNotIn("파방 켬", tut, "간소화 튜토리얼은 자동 파방 설정을 나열하지 않는다")
        fb = self.all_text(self.post("알수없는명령", "pm-doc"))
        self.assertEqual(fb, "주군, 정해지지 않은 군령입니다.")
        labels = [q["label"] for q in samguk.default_quick_replies()]
        self.assertEqual(
            labels,
            ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"],
        )


# ══════════════════════════════════════════════════════════════════════════════
class TestUpstashV11(SamgukTestCase):
    """v1.1.0 — 읽기 전용 저장 생략 · 기존 3명 samguk:db:v1 페이로드 무손실 마이그레이션"""

    def _start_mock(self):
        mock_srv = _MockUpstashRedis()
        self.addCleanup(mock_srv.close)
        return mock_srv

    def test_91_readonly_commands_skip_upstash_set(self):
        mock_srv = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        # 첫 플레이어 생성 → GET 1 · SET 1
        self.post("내정보", "ro-1")
        self.assertEqual(mock_srv.count("GET"), 1)
        self.assertEqual(mock_srv.count("SET"), 1)
        # 읽기 전용 명령들 → SET 추가 없음 (v1.1.1: '방지권 18'은 상태 변경이므로 아래에서 따로 검증)
        for cmd in ("내정보", "확률표", "튜토리얼", "랭킹", "미션", "보급로", "영지목록",
                    "방지권", "토벌", "의뢰소", "전쟁"):
            self.post(cmd, "ro-1")
        self.assertEqual(mock_srv.count("SET"), 1, "읽기 전용 명령은 Upstash SET 생략")
        self.assertEqual(mock_srv.count("GET"), 1)
        # [v1.1.1] 기본 off → '방지권 18'은 1회만 상태 변경(off→18)으로 SET +1, 같은 값 재설정은 변경 없음 → 생략
        self.post("방지권 18", "ro-1")
        self.assertEqual(mock_srv.count("SET"), 2)
        self.assertEqual(self.get_player("ro-1")["protect_mode"], "18")
        self.post("방지권 18", "ro-1")
        self.assertEqual(mock_srv.count("SET"), 2, "같은 모드 재설정은 DB 변화 없음 → SET 생략")
        # 상태를 바꾸는 명령 → SET +1 (삭제된 보급·의뢰·토벌은 안내만 → SET 없음)
        self.post("보급", "ro-1")
        self.assertEqual(mock_srv.count("SET"), 2, "삭제된 보급 — 상태 변화 없음")
        self.post("출석", "ro-1")
        self.assertEqual(mock_srv.count("SET"), 3)
        self.post("출석", "ro-1")  # 같은 날 재출석 거절 → 상태 변화 없음 → 저장 생략
        self.assertEqual(mock_srv.count("SET"), 3)
        self.post("의뢰 1", "ro-1")  # 삭제된 의뢰 — 안내만
        self.assertEqual(mock_srv.count("SET"), 3)
        self.post("모병", "ro-1")  # 병력 10명 → SET
        self.assertEqual(mock_srv.count("SET"), 4)
        self.post("토벌 초급", "ro-1")  # 삭제된 토벌 — 안내만
        self.assertEqual(mock_srv.count("SET"), 4)

    def test_92_legacy_three_player_upstash_load_and_migration_zero_loss(self):
        mock_srv = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        wk = samguk.kst_week_key(self.now)
        pre_update = {
            "old-a": {  # 턴171 구버전 형식 (sword_index, 옛 영지 이름)
                "name": "장수_1234", "faction": "위(魏)", "gold": 12_345_678,
                "sword_index": 2, "enhance_level": 7,
                "territories": {"낙양": 2, "업성": 1}, "last_supply": 0, "last_war": 0,
                "last_pillage": 0, "mission_count": 3,
            },
            "old-b": {  # 현재 형식 · 1티어 +20강 · 영지 없음
                "name": "관운장", "faction": "촉(蜀)", "gold": 250_000_000, "troops": 0,
                "tier": 1, "weapon": "청룡언월도", "enhance_level": 20, "territories": {},
                "supply_date": "2026-12-26", "supply_count": 2, "pillage_date": "2026-12-26",
                "pillage_count": 1, "war_times": [], "week_key": wk, "week_score": 75,
                "created_at": 1_750_000_000,
            },
            "old-c": {  # 현재 형식 · 2티어 +14강 · 영지·병력·전적 보유
                "name": "손중모", "faction": "오(吳)", "gold": 88_888_888, "troops": 40,
                "tier": 2, "weapon": "청룡신월도", "enhance_level": 14,
                "territories": {"형주": 5, "강하": 3}, "supply_date": "2026-12-27",
                "supply_count": 1, "pillage_date": "", "pillage_count": 0,
                "war_times": [self.now - 3600], "week_key": wk, "week_score": 40,
                "created_at": 1_750_000_001,
            },
        }
        mock_srv.data["samguk:db:v1"] = json.dumps(pre_update, ensure_ascii=False)

        def assert_preserved(orig, cur, skip=()):
            for k, v in orig.items():
                if k in skip:
                    continue
                self.assertEqual(cur[k], v, f"기존 필드 손실/변경: {k}")

        # 1) /health: 원격 GET 1회, players 3, 아직 SET 0
        h = self.client.get("/health").get_json()
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertEqual(h["players"], 3)
        self.assertEqual(mock_srv.count("GET"), 1)
        self.assertEqual(mock_srv.count("SET"), 0)

        # 2) old-c 내정보 조회 → 신규 필드 setdefault + 1회 저장
        t_info = self.all_text(self.post("내정보", "old-c"))
        self.assertIn("손중모", t_info)
        self.assertIn("+14강", t_info)
        self.assertEqual(mock_srv.count("SET"), 1)
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        c = stored["old-c"]
        assert_preserved(pre_update["old-c"], c)
        self.assertIs(c["first_destroy_shield"], True)
        self.assertEqual(c["protect_tickets"], 0)
        # [v1.1.1 변경] 기존 플레이어 마이그레이션: protect_mode "18" → "off" + protect_manual_v111 True
        self.assertEqual(c["protect_mode"], "off")
        self.assertIs(c["protect_manual_v111"], True)
        self.assertEqual(c["raid_date"], "")
        self.assertEqual(c["raid_count"], 0)
        self.assertEqual(c["raid_pity"], 0)
        self.assertEqual(c["attendance_last_date"], "")
        self.assertEqual(c["attendance_streak"], 0)
        self.assertEqual(c["attendance_total"], 0)
        self.assertEqual(c["patrol_date"], "")
        self.assertEqual(c["patrol_count"], 0)
        self.assertEqual(c["commission_done_ids"], [])
        # 아직 손대지 않은 플레이어도 기존 필드 무손실 (주간 롤오버 필드만 보완)
        assert_preserved(pre_update["old-b"], stored["old-b"])
        assert_preserved(pre_update["old-a"], stored["old-a"])
        self.assertEqual(set(stored["old-a"].keys()) - set(pre_update["old-a"].keys()) - {"seal_initial_notice"}, {"week_key", "week_score"})

        # 3) old-b(+20강) 출석 → 보상 1,000만 + 기존 값 보존
        gold_b = pre_update["old-b"]["gold"]
        self.post("출석", "old-b")
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        assert_preserved(pre_update["old-b"], stored["old-b"], skip=("gold",))
        self.assertEqual(stored["old-b"]["gold"], gold_b + 10_000_000)
        self.assertTrue(stored["old-b"]["first_destroy_shield"])
        self.assertEqual(stored["old-b"]["protect_tickets"], 0)
        # [v1.1.1 변경] 기존 플레이어 1회성 마이그레이션 → "off"
        self.assertEqual(stored["old-b"]["protect_mode"], "off")
        self.assertIs(stored["old-b"]["protect_manual_v111"], True)
        assert_preserved(pre_update["old-a"], stored["old-a"])
        self.assertEqual(stored["old-c"]["gold"], pre_update["old-c"]["gold"])

        # 4) 서버 재시작 시뮬레이션 → Upstash에서 3명 복원 + 신규 필드 유지
        samguk.reset_storage_state()
        os.remove(samguk.SAVE_FILE)
        db = samguk.load_db()
        self.assertEqual({k for k in db.keys() if k not in samguk.NON_PLAYER_DB_KEYS}, {"old-a", "old-b", "old-c"})
        assert_preserved(pre_update["old-a"], db["old-a"])
        self.assertEqual(db["old-b"]["gold"], gold_b + 10_000_000)
        self.assertEqual(db["old-b"]["attendance_streak"], 1)
        self.assertEqual(db["old-c"]["territories"], {"형주": 5, "강하": 3})
        self.assertTrue(db["old-c"]["first_destroy_shield"])
        self.assertEqual(db["old-c"]["weapon"], "청룡신월도")

        # 5) old-a도 첫 요청에서 구버전 마이그레이션 + 신규 필드 + 최초 방어 보유
        t_a = self.all_text(self.post("내정보", "old-a"))
        self.assertIn("장수_1234", t_a)
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        a = stored["old-a"]
        self.assertEqual(a["gold"], 12_345_678)
        self.assertEqual(a["enhance_level"], 7)
        self.assertEqual(a["territories"], {"낙양궁": 2, "업성궁": 1})
        self.assertTrue(a["first_destroy_shield"])
        self.assertEqual(a["protect_tickets"], 0)
        # [v1.1.1 변경] 기존 플레이어 1회성 마이그레이션 → "off"
        self.assertEqual(a["protect_mode"], "off")
        self.assertIs(a["protect_manual_v111"], True)
        for obsolete in ("sword_index", "mission_count", "last_supply"):
            self.assertNotIn(obsolete, a)
        self.assertEqual(stored["old-b"]["gold"], gold_b + 10_000_000)
        self.assertEqual(stored["old-c"]["gold"], pre_update["old-c"]["gold"])


# ══════════════════════════════════════════════════════════════════════════════
class TestV12FoodAndIron(SamgukTestCase):
    """v1.2.0 — 군량(둔전) · 현철(채굴·대장간) 이중 화폐 + 영지별 식량 보너스"""

    def _new(self, uid, **fields):
        self.post("내정보", uid)
        if fields:
            self.set_player(uid, **fields)
        return self.get_player(uid)

    @staticmethod
    def _labels(data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    # ── 영지별 식량 보너스 상수 ──────────────────────────────────────────────
    def test_100_territory_food_bonus_table_and_order(self):
        # 15개 영지 전부 1:1 매핑 · 요청한 등급(곡창 15 > 궁 12 > 평야 10 > 산 3)
        self.assertEqual(set(samguk.TERRITORY_FOOD_BONUS.keys()), set(samguk.TERRITORY_NAMES))
        for n in ("형주", "익주", "강하"):
            self.assertEqual(samguk.TERRITORY_FOOD_BONUS[n], 15, n)
        for n in ("낙양궁", "업성궁"):
            self.assertEqual(samguk.TERRITORY_FOOD_BONUS[n], 12, n)
        for n in ("여남", "남양", "수춘", "장안", "북평"):
            self.assertEqual(samguk.TERRITORY_FOOD_BONUS[n], 10, n)
        for n in ("태항산", "무릉산", "검각산", "왕옥산", "회계산"):
            self.assertEqual(samguk.TERRITORY_FOOD_BONUS[n], 3, n)
        self.assertGreater(samguk.TERRITORY_FOOD_BONUS["형주"], samguk.TERRITORY_FOOD_BONUS["여남"])
        self.assertGreater(samguk.TERRITORY_FOOD_BONUS["여남"], samguk.TERRITORY_FOOD_BONUS["태항산"])
        self.assertEqual(samguk.TERRITORY_FOOD_BONUS_FALLBACK, 5)
        self.assertEqual(samguk.FOOD_TERRITORY_BONUS_CAP, 100)

        p = samguk.normalize_player({"territories": {"형주": 1}}, self.now)
        self.assertEqual(samguk.territory_food_bonus(p)[0], 15, "형주 +15")
        p = samguk.normalize_player({"territories": {"여남": 1}}, self.now)
        self.assertEqual(samguk.territory_food_bonus(p)[0], 10, "여남 +10")
        p = samguk.normalize_player({"territories": {"태항산": 1}}, self.now)
        self.assertEqual(samguk.territory_food_bonus(p)[0], 3, "태항산 +3")
        p = samguk.normalize_player({"territories": {"낙양궁": 1}}, self.now)
        self.assertEqual(samguk.territory_food_bonus(p)[0], 12, "낙양궁 +12")
        # 알 수 없는 영지 키는 fallback 5 (정규화가 미지 영지를 거르므로 헬퍼 직접 호출)
        self.assertEqual(samguk.territory_food_bonus({"territories": {"미지의땅": 1}})[0], 5)

        # 15개 전부 보유: 원래 합 134 → 상한 100
        all_ters = {n: 1 for n in samguk.TERRITORY_NAMES}
        p = samguk.normalize_player({"territories": dict(all_ters)}, self.now)
        total, raw, breakdown = samguk.territory_food_bonus(p)
        self.assertEqual(raw, 134)
        self.assertEqual(total, samguk.FOOD_TERRITORY_BONUS_CAP)
        self.assertEqual(total, 100)
        bonuses = [b for _, b in breakdown]
        self.assertEqual(bonuses, sorted(bonuses, reverse=True), "보너스 높은 순 정렬")
        txt = samguk.territory_food_bonus_text(breakdown)
        self.assertIn("형주 +15", txt)
        self.assertIn("외 12곳", txt)
        self.assertLess(len(txt), 60, "영지 15곳도 짧게 유지")
        self.assertEqual(samguk.territory_food_bonus_text([]), "없음 (보유 영지 없음)")

    # ── 둔전 ────────────────────────────────────────────────────────────────
    def test_101_farm_zero_gold_territory_bonus_and_daily_limit(self):
        uid = "fm-1"
        self._new(uid, gold=1_000_000, territories={"형주": 1, "태항산": 1})
        self.rng(0.5)  # 풍년 아님 (50 >= 15)
        with mock.patch.object(samguk.random, "randint", return_value=40):
            r1 = self.post("둔전", uid)
        t1 = self.all_text(r1)
        self.assertIn("둔전 수확", t1)
        self.assertIn("+58석 (기본 40석 + 영지 보너스 18석)", t1)
        self.assertIn("영지 보너스 +18석 — 형주 +15, 태항산 +3", t1)
        self.assertIn("보유 군량: 58석", t1)
        self.assertIn("2/3회", t1)
        self.assertEqual(self._labels(r1), ["둔전", "군량", "파방제작", "내정보"])
        p = self.get_player(uid)
        self.assertEqual(p["food"], 58)
        self.assertEqual(p["gold"], 1_000_000, "둔전은 0 G")
        self.assertEqual(p["farm_count"], 1)
        self.assertEqual(p["farm_date"], samguk.today_kst(self.now))

        # 2·3회차 (별칭 '수확', '/농사') → 합계 3회
        self.rng(0.5)
        with mock.patch.object(samguk.random, "randint", return_value=30):
            t2 = self.all_text(self.post("수확", uid))
            t3 = self.all_text(self.post("/농사", uid))
        self.assertIn("+48석", t2, "30 + 18")
        self.assertIn("+48석", t3)
        self.assertIn("0/3회", t3)
        p = self.get_player(uid)
        self.assertEqual(p["food"], 58 + 48 + 48)
        self.assertEqual(p["farm_count"], 3)
        self.assertEqual(p["gold"], 1_000_000)

        # 4회째 거절 · 상태 변화 없음
        before = json.dumps(self.get_player(uid), sort_keys=True)
        t4 = self.all_text(self.post("둔전", uid))
        self.assertIn("모두 마치셨습니다", t4)
        self.assertIn("3/3회", t4)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "4회째 거절 — 변화 없음")

        # 다음 날(KST 자정) 리셋 → 다시 1회차부터
        self.now += 24 * 3600
        self.rng(0.5)
        with mock.patch.object(samguk.random, "randint", return_value=60):
            t5 = self.all_text(self.post("둔전", uid))
        p = self.get_player(uid)
        self.assertIn("+78석", t5, "60 + 18")
        self.assertIn("2/3회", t5)
        self.assertEqual(p["farm_count"], 1)
        self.assertEqual(p["farm_date"], samguk.today_kst(self.now))

    def test_102_farm_bounty_x1_5_and_cap_100(self):
        uid = "fm-2"
        all_ters = {n: 1 for n in samguk.TERRITORY_NAMES}
        self._new(uid, territories=all_ters)
        # 풍년: roll 0.0 < 15 → int((30 + 100) * 1.5) = 195석 (상한 100 적용)
        self.rng(0.0)
        with mock.patch.object(samguk.random, "randint", return_value=30):
            t = self.all_text(self.post("둔전", uid))
        self.assertIn("영지 보너스 +100석", t)
        self.assertIn("상한 100석 적용", t)
        self.assertIn("수확: +195석 (기본 30석 + 영지 보너스 100석)", t)
        self.assertIn("✨ 풍년(대풍)! 130석 × 1.5 = +195석!", t)
        self.assertIn("형주 +15", t)
        self.assertIn("외 12곳", t)
        self.assertLess(len(t), 1000, "영지 15곳 보유에도 1,000자 미만")
        self.assertEqual(self.get_player(uid)["food"], 195)

        # 풍년 경계: roll 0.15 → 15.0 >= 15 → 일반 수확
        self.rng(0.15)
        with mock.patch.object(samguk.random, "randint", return_value=30):
            t2 = self.all_text(self.post("둔전", uid))
        self.assertNotIn("풍년", t2)
        self.assertEqual(self.get_player(uid)["food"], 195 + 130)

        # 풍년 소수점 버림: (31 + 15) = 46 → int(46 * 1.5) = 69
        self.now += 24 * 3600
        self.set_player(uid, territories={"형주": 1})
        self.rng(0.0)
        with mock.patch.object(samguk.random, "randint", return_value=31):
            t3 = self.all_text(self.post("둔전", uid))
        self.assertIn("46석 × 1.5 = +69석!", t3)
        self.assertEqual(self.get_player(uid)["food"], 195 + 130 + 69)

    # ── 군량 메뉴 · 사용처 4종 ──────────────────────────────────────────────
    def test_103_food_menu_content_and_aliases(self):
        """[v2.5.0] 군량 메뉴 — 사용처는 '군량 병력' · '장군 훈련' · '파방제작' 셋뿐."""
        uid = "fm-menu"
        self._new(uid, food=77)
        r = self.post("군량", uid)
        t = self.all_text(r)
        for must in ("군량 — 둔전 · 사용처", "보유 군량: 77석", "오늘 남은 둔전: 3/3회",
                     "1) 군량 병력 — 20석 → 병력 +10명", "2) 장군 훈련 — 20석 → 대표 장군 XP",
                     "3) 파방제작 — 100석 → 파괴방지권 1장"):
            self.assertIn(must, t, must)
        for gone in ("군량 의뢰", "군량 토벌", "군량 환전", "의뢰", "토벌", "환전", "현철", "용린석", "채굴", "대장간"):
            self.assertNotIn(gone, t, "군량 메뉴에 삭제 사용처가 남으면 안 됨: " + gone)
        self.assertEqual(self._labels(r), ["둔전", "군량 병력", "장군 훈련", "파방제작", "내정보"])
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for alias in ("군량상점", "/군량", "식량"):
            self.assertIn("군량 — 둔전 · 사용처", self.all_text(self.post(alias, uid)), alias)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "군량 메뉴는 읽기 전용")

    def test_104_food_spend_troops_exchange_and_rejections(self):
        """[v2.4.0] 군량 사용처는 병력·장군 훈련뿐 — 환전은 삭제 안내, 병력 사용은 정상."""
        uid = "fm-spend"
        self._new(uid, food=20, gold=0, troops=0)
        # 20석 → 병력 +10명
        t = self.all_text(self.post("군량 병력", uid))
        self.assertIn("병력 +10명", t)
        p = self.get_player(uid)
        self.assertEqual(p["troops"], 10)
        self.assertEqual(p["food"], 0)
        self.assertEqual(p["gold"], 0)
        # 19석 < 20석 → 거절 · 상태 변화 없음
        self.set_player(uid, food=19)
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        t_lack = self.all_text(self.post("군량병력", uid))
        self.assertIn("군량이 부족합니다", t_lack)
        self.assertIn("20석이 필요", t_lack)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        # 군량 환전 — 삭제 안내 한 줄, 어떤 보유량에서도 상태 변화 없음
        self.set_player(uid, food=40, gold=10_000_000, troops=0)
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("군량 환전", "군량환전", "/군량 환전"):
            t_ex = self.all_text(self.post(cmd, uid))
            self.assertEqual(t_ex, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(len(self.cards(self.post(cmd, uid))), 0, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "환전 입력으로 골드·군량 불변")
        # 별칭 + 슬래시 + 공백: '/둔전 모병' 정상
        self.set_player(uid, food=60, gold=0, troops=0)
        t2 = self.all_text(self.post("/둔전 모병", uid))
        self.assertIn("병력 +10명", t2)
        self.assertEqual(self.get_player(uid)["troops"], 10)
        self.assertEqual(self.get_player(uid)["food"], 40)

    def test_105_food_commission_extra_limit_up_to_2_and_4th_5th_quest(self):
        """[v2.4.0] 군량 의뢰 삭제 — 의뢰 계열·군량 의뢰 모두 안내만, 군량·필드 보존."""
        uid = "fm-cm"
        self._new(uid, food=180, troops=10, gold=0)
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("군량 의뢰", "군량의뢰", "/군량 의뢰", "의뢰 1", "의뢰 4", "의뢰 5", "의뢰서"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "삭제 기능 입력은 상태 불변")
        p = self.get_player(uid)
        self.assertEqual(p["food"], 180)
        for k in ("food_extra_commission_used", "food_extra_commission_date", "patrol_count", "commission_done_ids"):
            self.assertIn(k, p, "기존 데이터 필드 보존")
        self.assertEqual(samguk.commission_daily_limit(p, self.now), 3, "내부 계산 함수는 데이터 호환으로 유지")

    def test_106_food_raid_extra_limit_up_to_1_and_second_raid(self):
        """[v2.4.0] 군량 토벌·토벌 삭제 — 어떤 토벌 명령도 안내만, 군량·필드 보존."""
        uid = "fm-rd"
        self._new(uid, food=200, gold=0, troops=0)
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("군량 토벌", "군량토벌", "토벌", "토벌 초급", "토벌 중급", "토벌 상급", "보스"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        p = self.get_player(uid)
        self.assertEqual(p["food"], 200)
        for k in ("raid_count", "raid_date", "raid_pity", "food_extra_raid_used"):
            self.assertIn(k, p, "기존 데이터 필드 보존")
        self.assertEqual(samguk.raid_daily_limit(p, self.now), 1)

    def test_107_mine_zero_gold_mountain_bonus_drop_limit_reset(self):
        """[v2.5.0] 채굴·광산·제련 삭제 — 정리 안내 한 줄, 상태 불변, 기존 현철·용린석 데이터 보존."""
        uid = "mn-1"
        self._new(uid, gold=1_000_000, iron=4, dragon_stone=2)
        self.assertEqual(samguk.MINE_DAILY_LIMIT, 3, "보존 상수")
        self.assertEqual(samguk.MINE_DRAGON_STONE_RATE, 25.0, "보존 상수")
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("채굴", "광산", "제련", "/채굴", "채굴 3"):
            r = self.post(cmd, uid)
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self._labels(r), ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
            self.assertEqual(self.cards(r), [], cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "채굴 입력은 상태 불변")
        p = self.get_player(uid)
        self.assertEqual(p["iron"], 4, "보유 현철 그대로 보존")
        self.assertEqual(p["dragon_stone"], 2, "보유 용린석 그대로 보존")
        self.assertEqual(p["gold"], 1_000_000)
        for k in ("mine_count", "mine_date"):
            self.assertIn(k, p, "기존 데이터 필드 보존")

    # ── 대장간 · 파방제작 ────────────────────────────────────────────────────
    def test_108_smith_menu_and_craft_ticket(self):
        """[v2.5.0] 대장간·현철 메뉴 삭제 · 파방제작은 군량 100석 → 파괴방지권 1장 (0 G, 현철·용린석 미소모)."""
        uid = "sm-1"
        self._new(uid, food=250, iron=10, dragon_stone=3, gold=50_000_000, protect_tickets=0)
        for alias in ("대장간", "현철", "/대장간", "대장간 메뉴", "채굴"):
            t = self.all_text(self.post(alias, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, alias)
            self.assertNotIn("현철", t)
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["iron"], p["dragon_stone"], p["gold"]), (250, 10, 3, 50_000_000),
                         "정리 명령은 상태 불변")
        # 파방제작: 군량 100석 → 파괴방지권 +1
        r_craft = self.post("파방제작", uid)
        t_craft = self.all_text(r_craft)
        p = self.get_player(uid)
        self.assertIn("파괴방지권 1장 완성", t_craft)
        self.assertIn("군량 100석", t_craft)
        self.assertIn("보유 파괴방지권: 1장", t_craft)
        self.assertIn("남은 군량: 150석", t_craft)
        self.assertNotIn("현철", t_craft); self.assertNotIn("용린석", t_craft); self.assertNotIn("대장간", t_craft)
        self.assertEqual(self._labels(r_craft), ["둔전", "군량", "파방제작", "내정보"])
        self.assertEqual(p["protect_tickets"], 1)
        self.assertEqual(p["food"], 150)
        self.assertEqual(p["gold"], 50_000_000, "파방제작은 0 G")
        self.assertEqual(p["iron"], 10, "현철 미소모")
        self.assertEqual(p["dragon_stone"], 3, "용린석 미소모")
        # 부족 거절 (99석 < 100석) — 변화 없음
        self.set_player(uid, food=99)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        t_lack = self.all_text(self.post("방지권제작", uid))
        self.assertIn("군량이 부족합니다", t_lack)
        self.assertIn("100석이 필요", t_lack)
        self.assertIn("부족 1석", t_lack)
        self.assertNotIn("현철", t_lack); self.assertNotIn("대장간", t_lack); self.assertNotIn("채굴", t_lack)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        # 정확히 100석으로 다시 성공 (별칭 '대장간파방') → +1장 (누적 2장)
        self.set_player(uid, food=100)
        t2 = self.all_text(self.post("대장간 파방", uid))
        self.assertIn("파괴방지권 1장 완성", t2)
        p = self.get_player(uid)
        self.assertEqual(p["protect_tickets"], 2)
        self.assertEqual(p["food"], 0)
        # 별칭 '대장간파방'·'방지권제작' 모두 정상 라우팅 유지
        for cmd in ("파방제작", "방지권제작", "대장간파방", "/파방제작"):
            r = self.post(cmd, uid)
            self.assertIn("군량이 부족합니다", self.all_text(r), cmd)

    # ── 철강화 ──────────────────────────────────────────────────────────────
    def test_109_iron_enhance_consumes_5_iron_zero_gold_manual_off(self):
        """[v2.4.0] 철강화 삭제 — 철강화·현철강화·무료강화 모두 안내 한 줄, 주사위 없음·현철 보존."""
        uid = "sm-2"
        self._new(uid, gold=0, iron=5, enhance_level=19, tier=1, weapon="청룡언월도",
                  first_destroy_shield=True, protect_tickets=2, protect_mode="off")
        before = json.dumps(self.get_player(uid), sort_keys=True)

        def _boom():
            raise AssertionError("삭제된 철강화는 주사위를 굴리면 안 됩니다")

        samguk._rng = _boom
        for cmd in ("철강화", "현철강화", "무료강화", "/철강화"):
            r = self.post(cmd, uid)
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self._labels(r), ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
            self.assertEqual(len(self.cards(r)), 0, cmd)
        p = self.get_player(uid)
        self.assertEqual(json.dumps(p, sort_keys=True), before, "철강화 입력으로 현철·골드·강화단계 불변")
        self.assertEqual(p["iron"], 5)
        self.assertEqual(p["enhance_level"], 19)

    def test_110_iron_enhance_insufficient_no_roll_and_max_level_no_consume(self):
        """[v2.4.0] 철파방강화·파방철강화 삭제 — 안내만, 주사위·현철 소모 없음, 기존 수단 보존."""
        uid = "sm-3"
        self._new(uid, gold=100_000_000, iron=4, enhance_level=19, protect_mode="off",
                  first_destroy_shield=True, protect_tickets=1)

        def _boom():
            raise AssertionError("삭제된 철파방강화는 주사위를 굴리면 안 됩니다")

        samguk._rng = _boom
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("철파방강화", "파방철강화", "/철파방강화"):
            t = self.all_text(self.post(cmd, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
        p = self.get_player(uid)
        self.assertEqual(json.dumps(p, sort_keys=True), before)
        self.assertEqual(p["iron"], 4)
        self.assertEqual(p["protect_tickets"], 1)
        self.assertTrue(p["first_destroy_shield"])
        self.assertEqual(p["enhance_level"], 19)

    def test_111_iron_pabang_enhance_and_auto_mode(self):
        """[v2.4.0] 철강화 계열 제거 — 골드 파방강화·검강화는 그대로 동작(현철 미소모)."""
        uid = "sm-4"
        self._new(uid, gold=10_000_000, iron=5, enhance_level=19, tier=1, weapon="청룡언월도",
                  first_destroy_shield=True, protect_tickets=1, protect_mode="off")
        for cmd in ("철파방강화", "파방철강화", "철강화"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(self.get_player(uid)["iron"], 5, "철광화 입력으로 현철 미소모")
        # 기존 골드 파방강화는 그대로: 파괴 시 최초 파괴 방어 발동, 단계 유지
        self.rng(0.80)
        t = self.all_text(self.post("파방강화", uid))
        p = self.get_player(uid)
        self.assertIn("최초 파괴 방어 발동", t)
        self.assertEqual(p["enhance_level"], 19)
        self.assertIs(p["first_destroy_shield"], False)
        self.assertEqual(p["protect_tickets"], 1)
        self.assertEqual(p["iron"], 5, "검강화 계열은 현철을 쓰지 않음")

    def test_112_whetstone_rules_rates_no_stack_and_blocks(self):
        """[v2.4.0] 숫돌 삭제 — 숫돌·연마·대장간숫돌 모두 안내만, 기존 연마 효과 데이터/계산은 보존."""
        # 순수 함수(기존 데이터 호환)는 그대로 유지
        self.assertEqual(samguk.whetstone_rates(19, True), (8.0, 72.0, 20.0, True))
        self.assertEqual(samguk.whetstone_rates(18, True), (13.0, 69.0, 18.0, True))
        self.assertEqual(samguk.whetstone_rates(0, True), (100.0, 0.0, 0.0, False))
        self.assertEqual(samguk.whetstone_rates(19, False), (5.0, 75.0, 20.0, False))
        uid = "ws-1"
        self._new(uid, iron=4, enhance_level=19, whetstone_bonus=0.0)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("숫돌", "연마", "대장간 숫돌", "/숫돌", "대장간숫돌"):
            r = self.post(cmd, uid)
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(len(self.cards(r)), 0, cmd)
        p = self.get_player(uid)
        self.assertEqual(json.dumps(p, sort_keys=True), before, "숫돌 입력으로 현철·연마효과 불변")
        self.assertEqual(p["iron"], 4)
        self.assertEqual(p["whetstone_bonus"], 0.0)

    def test_113_whetstone_effect_applies_and_consumes_after_one_roll(self):
        """[v2.4.0] 숫돌 명령은 삭제됐지만, 기존에 부여된 연마 효과(whetstone_bonus)는 다음 강화 1회에 적용·소모된다(데이터 보존)."""
        uid = "ws-2"
        self._new(uid, gold=10_000_000, iron=0, enhance_level=19, whetstone_bonus=3.0,
                  first_destroy_shield=False, protect_tickets=0, protect_mode="off")
        self.assertEqual(self.all_text(self.post("숫돌", uid)), samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.get_player(uid)["whetstone_bonus"], 3.0)
        self.rng(0.07)  # 숫돌로 성공률 8% → 성공
        t = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("강화 성공", t)
        self.assertIn("숫돌 연마 효과(+3.0%p) 발동!", t)
        self.assertEqual(p["enhance_level"], 20)
        self.assertEqual(p["whetstone_bonus"], 0.0)
        self.assertEqual(p["gold"], 10_000_000 - samguk.enhance_cost(19))
        # 자금 부족으로 굴리지 않으면 연마 효과 미소모
        self.set_player(uid, gold=0, enhance_level=19, whetstone_bonus=3.0)
        self.assertIn("자금이 부족", self.all_text(self.post("검강화", uid)))
        self.assertEqual(self.get_player(uid)["whetstone_bonus"], 3.0)

    def test_117_version_120_rules_unchanged_ux_and_text_limits(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["scenes"], 18)
        self.assertEqual(samguk.ENHANCE_TABLE[19], (5.0, 75.0, 20.0), "확률표 불변")
        self.assertEqual(samguk.ENHANCE_TABLE[18], (10.0, 72.0, 18.0), "확률표 불변")
        self.assertEqual(samguk.ENHANCE_TABLE[0], (100.0, 0.0, 0.0))
        self.assertEqual(samguk.SUPPLY_BASE_GOLD, 5_000_000, "보급 기본 500만 불변")
        self.assertEqual(samguk.SELL_PRICES[20], 400_000_000, "20강 판매가 4억 (v2.10.1 2배)")
        self.assertEqual(samguk.DAILY_PATROL_LIMIT, 3)
        self.assertEqual(samguk.DAILY_RAID_LIMIT, 1)
        self.assertEqual(samguk.PROTECT_DEFAULT_MODE, "off")
        newp = samguk.new_player("신규", self.now)
        self.assertEqual(newp["protect_mode"], "off")
        for k, v in (
            ("food", 0), ("farm_date", ""), ("farm_count", 0),
            ("food_extra_commission_date", ""), ("food_extra_commission_used", 0),
            ("food_extra_raid_date", ""), ("food_extra_raid_used", 0),
            ("iron", 0), ("dragon_stone", 0), ("mine_date", ""), ("mine_count", 0),
            ("whetstone_bonus", 0.0),
        ):
            self.assertEqual(newp[k], v, f"신규 기본값: {k}")
        labels = [q["label"] for q in samguk.default_quick_replies()]
        self.assertEqual(
            labels,
            ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"],
        )
        self.assertEqual(len(labels), 10)
        # 튜토리얼·폴백 안내 — [v2.8.1] 은우님 원문 2말풍선(각 1,000자 이내), 삭제 기능 언급 없음
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual(len(bubbles), 2)
        for b in bubbles:
            self.assertLessEqual(len(b), 1000)
        uid = "doc-v12"
        self.post("내정보", uid)
        tut = self.all_text(self.post("튜토리얼", uid))
        for text in ("둔전", "군량", "모병", "영지쟁탈", "파괴방지권 제작", "파방강화", "천하비무", "장군 훈련"):
            self.assertIn(text, tut, text)
        for gone in ("철강화", "숫돌", "의뢰", "토벌", "화계", "군량 환전", "보급",
                     "전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(gone, tut, "삭제 기능 금지: " + gone)
        fb = self.all_text(self.post("알수없는명령", uid))
        self.assertEqual(fb, "주군, 정해지지 않은 군령입니다.")
        for gone in ("의뢰", "토벌", "화계", "보급", "숫돌", "전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "창병"):
            self.assertNotIn(gone, fb)
        # 내정보 초심플 — 현재 정보만(비용·판매가·확률·안내 없음 · 4재화만)
        info = self.all_text(self.post("내정보", uid))
        self.assertIn("군량 0석", info); self.assertIn("파괴방지권", info)
        for gone in ("현철", "용린석", "창병", "방패병", "궁수"):
            self.assertNotIn(gone, info)
        for banned in ("다음 강화", "판매가", "확률", "숫돌"):
            self.assertNotIn(banned, info)
        self.set_player(uid, food=123, iron=7, dragon_stone=2, whetstone_bonus=3.0)
        info2 = self.all_text(self.post("내정보", uid))
        self.assertIn("군량 123석", info2)
        for gone in ("현철", "용린석", "창병", "방패병", "궁수"):
            self.assertNotIn(gone, info2)
        self.assertNotIn("숫돌 +3.0%p", info2)
        self.assertLessEqual(len(info2), 1000)
        # 삭제 명령도 응답은 정상(안내 한 줄, 카카오 한도 안)
        for cmd in ("둔전", "군량", "채굴", "대장간", "군량 병력", "파방제작", "군량 의뢰", "군량 토벌",
                    "군량 환전", "철강화", "숫돌", "철파방강화"):
            r = self.post(cmd, uid)
            self.assertTrue(self.all_text(r).strip(), cmd)
            if cmd in ("군량 의뢰", "군량 토벌", "군량 환전", "철강화", "숫돌", "철파방강화", "채굴", "대장간"):
                self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)


# ══════════════════════════════════════════════════════════════════════════════
class TestUpstashV12(SamgukTestCase):
    """v1.2.0 — 군량·대장간 메뉴 읽기 전용 SET 생략 · 기존 samguk:db:v1 무손실 마이그레이션 · 손상 값 정화"""

    def _start_mock(self):
        mock_srv = _MockUpstashRedis()
        self.addCleanup(mock_srv.close)
        return mock_srv

    def test_114_readonly_food_smith_menu_skip_upstash_set(self):
        mock_srv = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        self.post("내정보", "ro-v12")
        self.assertEqual(mock_srv.count("GET"), 1)
        self.assertEqual(mock_srv.count("SET"), 1)
        for cmd in ("군량", "군량상점", "대장간", "현철", "/군량", "/대장간", "내정보", "튜토리얼"):
            self.post(cmd, "ro-v12")
        self.assertEqual(mock_srv.count("SET"), 1, "군량 메뉴·정리 안내(대장간·현철)는 읽기 전용 → Upstash SET 생략")
        self.assertEqual(mock_srv.count("GET"), 1)
        # 보유량 0 거절도 상태 변화 없음 → SET 생략
        for cmd in ("군량 병력", "군량 의뢰", "군량 토벌", "군량 환전", "철강화", "파방제작", "숫돌", "채굴"):
            self.post(cmd, "ro-v12")
        self.assertEqual(mock_srv.count("SET"), 1, "보유량 0 거절·정리 안내도 SET 생략")
        # 상태를 바꾸는 명령 → SET +1
        self.post("둔전", "ro-v12")
        self.assertEqual(mock_srv.count("SET"), 2)
        self.post("출석", "ro-v12")
        self.assertEqual(mock_srv.count("SET"), 3)
        self.post("군량", "ro-v12")
        self.post("대장간", "ro-v12")
        self.assertEqual(mock_srv.count("SET"), 3, "상태 변경 후 메뉴 조회도 SET 생략")
        stored = json.loads(mock_srv.data["samguk:db:v1"])["ro-v12"]
        self.assertGreater(stored["food"], 0)
        self.assertEqual(stored["iron"], 0, "채굴 삭제 — 현철 미획득")
        self.assertEqual(stored["dragon_stone"], 0)
        self.assertEqual(stored["farm_count"], 1)
        self.assertEqual(stored["mine_count"], 0)
        self.assertGreaterEqual(stored["attendance_total"], 1)

    def test_115_legacy_pre_v120_player_migration_zero_loss_and_defaults(self):
        mock_srv = self._start_mock()
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        wk = samguk.kst_week_key(self.now)
        legacy = {
            "name": "관운장", "faction": "촉(蜀)", "gold": 123_456_789, "troops": 40,
            "tier": 1, "weapon": "청룡언월도", "enhance_level": 17,
            "territories": {"형주": 4, "태항산": 2},
            "supply_date": "2026-12-27", "supply_count": 1, "pillage_date": "", "pillage_count": 0,
            "war_times": [], "week_key": wk, "week_score": 55, "created_at": 1_750_000_000,
            "attendance_last_date": "2026-12-27", "attendance_streak": 3, "attendance_total": 3,
            "patrol_date": "2026-12-27", "patrol_count": 2, "commission_done_ids": [1, 4],
            "first_destroy_shield": False, "protect_tickets": 2, "protect_mode": "off",
            "protect_manual_v111": True, "raid_date": "2026-12-27", "raid_count": 1, "raid_pity": 1,
        }
        untouched = {
            "name": "손중모", "faction": "오(吳)", "gold": 88_888_888, "troops": 10,
            "tier": 1, "weapon": "삼첨도", "enhance_level": 3, "territories": {},
            "supply_date": "", "supply_count": 0, "pillage_date": "", "pillage_count": 0,
            "war_times": [], "week_key": wk, "week_score": 0, "created_at": 1_750_000_001,
            "attendance_last_date": "", "attendance_streak": 0, "attendance_total": 0,
            "patrol_date": "", "patrol_count": 0, "commission_done_ids": [],
            "first_destroy_shield": True, "protect_tickets": 0, "protect_mode": "off",
            "protect_manual_v111": True, "raid_date": "", "raid_count": 0, "raid_pity": 0,
        }
        mock_srv.data["samguk:db:v1"] = json.dumps(
            {"legacy-v120": legacy, "untouched-v120": untouched}, ensure_ascii=False
        )

        h = self.client.get("/health").get_json()
        self.assertEqual(h["players"], 2, "기존 플레이어 수 보존")
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertEqual(mock_srv.count("SET"), 0)

        # 첫 요청(내정보): v1.2.0 신규 필드 기본값 채움 + 기존 필드 무손실 + 1회 저장
        info = self.all_text(self.post("내정보", "legacy-v120"))
        self.assertIn("관운장", info)
        self.assertIn("군량 0석", info)
        self.assertIn("파괴방지권 2장", info)
        self.assertNotIn("현철", info); self.assertNotIn("용린석", info)
        self.assertEqual(mock_srv.count("SET"), 1)
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        cur = stored["legacy-v120"]
        for k, v in legacy.items():
            self.assertEqual(cur[k], v, f"기존 필드 손실/변경: {k}")
        self.assertEqual(cur["food"], 0)
        self.assertEqual(cur["farm_date"], "")
        self.assertEqual(cur["farm_count"], 0)
        self.assertEqual(cur["food_extra_commission_date"], "")
        self.assertEqual(cur["food_extra_commission_used"], 0)
        self.assertEqual(cur["food_extra_raid_date"], "")
        self.assertEqual(cur["food_extra_raid_used"], 0)
        self.assertEqual(cur["iron"], 0)
        self.assertEqual(cur["dragon_stone"], 0)
        self.assertEqual(cur["mine_date"], "")
        self.assertEqual(cur["mine_count"], 0)
        self.assertEqual(cur["whetstone_bonus"], 0.0)
        self.assertIsInstance(cur["food"], int)
        self.assertIsInstance(cur["whetstone_bonus"], float)
        stored_untouched = stored["untouched-v120"]
        for k, v in untouched.items():
            self.assertEqual(stored_untouched[k], v, f"미접촉 플레이어 보존: {k}")
        self.assertEqual(set(stored_untouched.keys()) - set(untouched.keys()) - {"seal_initial_notice"}, set(), "미접촉 플레이어는 새 필드조차 추가되지 않음 (v1.4.0 옥새 초기 보유 통지 1회 제외)")

        # 형주(4강)+태항산(2강) → 영지 보너스 +15 + 3 = 18석이 둔전에 반영
        saved_rng = samguk._rng
        samguk._rng = lambda: 0.5
        with mock.patch.object(samguk.random, "randint", return_value=40):
            t_farm = self.all_text(self.post("둔전", "legacy-v120"))
        samguk._rng = saved_rng
        self.assertIn("+58석 (기본 40석 + 영지 보너스 18석)", t_farm)
        self.assertIn("형주 +15, 태항산 +3", t_farm)
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        cur = stored["legacy-v120"]
        self.assertEqual(cur["food"], 58)
        self.assertEqual(cur["farm_count"], 1)
        self.assertEqual(cur["farm_date"], samguk.today_kst(self.now))
        for k in ("gold", "troops", "enhance_level", "territories", "protect_tickets", "commission_done_ids"):
            self.assertEqual(cur[k], legacy[k], f"둔전 후에도 기존 필드 보존: {k}")

        # 재시작 시뮬레이션 → Upstash에서 복원 · 신규 필드 유지
        samguk.reset_storage_state()
        os.remove(samguk.SAVE_FILE)
        db = samguk.load_db()
        self.assertEqual({k for k in db.keys() if k not in samguk.NON_PLAYER_DB_KEYS}, {"legacy-v120", "untouched-v120"})
        self.assertEqual(db["legacy-v120"]["food"], 58)
        self.assertEqual(db["legacy-v120"]["farm_count"], 1)
        self.assertEqual(db["legacy-v120"]["territories"], {"형주": 4, "태항산": 2})

    def test_116_corrupted_v120_fields_sanitized(self):
        p = {
            "name": "부패장수", "faction": "위(魏)", "gold": 100, "troops": 0, "tier": 1,
            "weapon": "삼첨도", "enhance_level": 1, "territories": {},
            "food": "abc", "farm_date": 12345, "farm_count": "2",
            "food_extra_commission_date": None, "food_extra_commission_used": 99,
            "food_extra_raid_date": ["x"], "food_extra_raid_used": -3,
            "iron": None, "dragon_stone": "7", "mine_date": {}, "mine_count": "bad",
            "whetstone_bonus": "nan",
        }
        n = samguk.normalize_player(p, self.now)
        self.assertEqual(n["food"], 0)
        self.assertEqual(n["farm_date"], "")
        self.assertEqual(n["farm_count"], 2)
        self.assertEqual(n["food_extra_commission_date"], "")
        self.assertEqual(n["food_extra_commission_used"], samguk.FOOD_COMMISSION_EXTRA_MAX)
        self.assertEqual(n["food_extra_raid_date"], "")
        self.assertEqual(n["food_extra_raid_used"], 0)
        self.assertEqual(n["iron"], 0)
        self.assertEqual(n["dragon_stone"], 7)
        self.assertEqual(n["mine_date"], "")
        self.assertEqual(n["mine_count"], 0)
        self.assertEqual(n["whetstone_bonus"], 0.0)
        # 음수·NaN·Inf도 안전
        for bad in (-50, float("nan"), float("inf"), "x", None):
            q = {"food": bad, "iron": bad, "whetstone_bonus": bad, "enhance_level": 5}
            n2 = samguk.normalize_player(dict(q), self.now)
            self.assertGreaterEqual(n2["food"], 0)
            self.assertGreaterEqual(n2["iron"], 0)
            self.assertEqual(n2["whetstone_bonus"], 0.0)
        # 정상 값은 그대로 유지
        good = {"food": 77, "iron": 9, "dragon_stone": 3, "mine_count": 2, "farm_count": 1, "whetstone_bonus": 3.0}
        n3 = samguk.normalize_player(dict(good), self.now)
        for k, v in good.items():
            self.assertEqual(n3[k], v)



# ══════════════════════════════════════════════════════════════════════════════
class TestV13SceneArtwork(SamgukTestCase):
    """v1.3.0 — 씬 아트워크 15종(800×400 JPEG, v1.6.0 명장 공방 4장 포함) · /img/scene/<name>.jpg · basicCard 헤더 + 본문 simpleText."""

    SCENE_KEYS = ["attendance", "commission", "raid_easy", "raid_mid", "raid_hard",
                  "farm", "mine", "forge", "war", "tutorial", "trade",
                  "workshop", "workshop_forge", "workshop_quench", "workshop_legend",
                  "fire_attack", "general_summon", "duel"]

    def _prepared(self, uid, **fields):
        self.post("내정보", uid)
        defaults = dict(gold=500_000_000, troops=100, food=500, iron=50, dragon_stone=10,
                        enhance_level=5, whetstone_bonus=0.0)
        defaults.update(fields)
        self.set_player(uid, **defaults)
        return uid

    def _assert_scene_card(self, data, scene_key, cmd):
        outputs = data["template"]["outputs"]
        self.assertTrue(1 <= len(outputs) <= 3, f"{cmd}: outputs 1~3개")
        self.assertIn("basicCard", outputs[0], f"{cmd}: 첫 출력은 basicCard")
        card = outputs[0]["basicCard"]
        self.assertEqual(
            card["thumbnail"]["imageUrl"],
            f"https://samguk-bot-1.onrender.com/img/scene/{scene_key}.jpg",
            f"{cmd}: 씬 썸네일 URL",
        )
        self.assertIs(card["thumbnail"].get("fixedRatio"), True, f"{cmd}: fixedRatio")
        self.assertLessEqual(len(card.get("title", "")), 50, f"{cmd}: title ≤ 50")
        self.assertLessEqual(len(card.get("description", "")), 200, f"{cmd}: description ≤ 200")
        self.assertTrue(card.get("description"), f"{cmd}: 카드 설명 존재")
        bodies = outputs[1:]
        self.assertGreaterEqual(len(bodies), 1, f"{cmd}: 본문 simpleText가 카드 뒤에 있어야 함")
        for o in bodies:
            self.assertIn("simpleText", o, f"{cmd}: 카드 뒤 출력은 simpleText")
            self.assertLessEqual(len(o["simpleText"]["text"]), 1000, f"{cmd}: simpleText ≤ 1,000")
            self.assertTrue(o["simpleText"]["text"].strip(), f"{cmd}: 본문 비어 있음")

    def test_118_scene_assets_files_exist_jpeg_800x400(self):
        self.assertEqual(sorted(samguk.SCENE_ASSETS.keys()), sorted(self.SCENE_KEYS))
        total = 0
        for key, filename in samguk.SCENE_ASSETS.items():
            self.assertEqual(filename, f"{key}.jpg", key)
            path = os.path.join(samguk.SCENE_IMG_DIR, filename)
            self.assertTrue(os.path.isfile(path), f"{key}: 파일 없음")
            size = os.path.getsize(path)
            self.assertGreater(size, 10_000, f"{key}: 10KB 이상")
            self.assertLess(size, 200 * 1024, f"{key}: 200KB 미만")
            total += size
            with open(path, "rb") as f:
                raw = f.read()
            self.assertTrue(raw.startswith(b"\xff\xd8\xff"), f"{key}: JPEG SOI 시그니처")
            self.assertTrue(raw.rstrip(b"\x00").endswith(b"\xff\xd9"), f"{key}: JPEG EOI 시그니처")
            if samguk.PIL_AVAILABLE:
                from PIL import Image
                with Image.open(path) as im:
                    self.assertEqual(im.format, "JPEG", key)
                    self.assertEqual(im.size, (800, 400), f"{key}: 800×400")
                with Image.open(path) as im2:
                    im2.verify()
        self.assertLess(total, 1_500_000, "scenes 폴더 총 용량 < 1.5MB")

    def test_119_scene_image_endpoint_200_and_404(self):
        c = self.client
        for key in self.SCENE_KEYS:
            r = c.get(f"/img/scene/{key}.jpg")
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/jpeg", key)
            cc = r.headers.get("Cache-Control", "")
            self.assertIn("public", cc, key)
            self.assertIn("max-age=86400", cc, key)
            self.assertTrue(r.data.startswith(b"\xff\xd8\xff"), key)
            self.assertGreater(len(r.data), 10_000, key)
            self.assertEqual(
                len(r.data),
                os.path.getsize(os.path.join(samguk.SCENE_IMG_DIR, samguk.SCENE_ASSETS[key])),
                f"{key}: 파일과 동일한 바이트",
            )
        for bad in ("/img/scene/unknown.jpg", "/img/scene/attendance.png", "/img/scene/",
                    "/img/scene/app.py", "/img/scene/../app.py", "/img/scene/../../app.py",
                    "/img/scene/%2e%2e%2fapp.py", "/img/scene/..%2Fapp.py", "/img/scene/farm.jpg/.."):
            r = c.get(bad)
            self.assertEqual(r.status_code, 404, bad)
            self.assertNotIn(b"APP_VERSION", r.data, bad)

    def test_120_scene_cards_on_commands_with_https(self):
        """[v2.4.0] 씬 카드 — 현존 명령만 basicCard, 삭제된 의뢰소·토벌·화계 등은 안내 한 줄(카드 없음)."""
        self.rng(0.0)
        cases = [
            ("attendance", "출석", "attendance", {}),
            ("farm", "둔전", "farm", {}),
            ("food-menu", "군량", "farm", {}),
            ("food-troops", "군량 병력", "farm", {}),
            ("craft", "파방제작", "forge", {}),
            ("protect", "방지권", "forge", {}),
            ("protect2", "파방", "forge", {}),
            ("contest", "영지쟁탈", "war", {}),
            ("draft", "모병", "war", {}),
            ("tutorial", "튜토리얼", "tutorial", {}),
            ("ranking", "랭킹", "tutorial", {}),
        ]
        for uid, cmd, scene_key, extra in cases:
            self._prepared(uid, **extra)
            r = self.post(cmd, uid)
            self._assert_scene_card(r, scene_key, cmd)
        # 삭제된 기능은 씬 카드조차 없이 안내 한 줄(광고 금지)
        b = self._prepared("body-check")
        for gone_cmd in ("의뢰소", "의뢰 1", "토벌", "토벌 초급", "화계", "철강화", "숫돌", "군량 환전", "보급",
                         "전쟁", "약탈", "보급로", "병종", "편성", "병력현황", "병력재배치", "재배치", "창병 10",
                         "방패병 10", "궁수 10", "채굴", "광산", "제련", "대장간", "현철", "연습전"):
            r_gone = self.post(gone_cmd, b)
            self.assertEqual(self.cards(r_gone), [], gone_cmd)
            self.assertEqual(self.all_text(r_gone), samguk.REMOVED_FEATURE_TEXT, gone_cmd)
        t3 = self.all_text(self.post("튜토리얼", "body-check"))
        for text in ("삼국의 서막 입문 안내", "둔전", "파방강화", "천하비무", "검판매", "영지쟁탈", "장군 훈련"):
            self.assertIn(text, t3)
        for gone in ("의뢰", "토벌", "화계", "보급", "숫돌", "철강화", "전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "창병"):
            self.assertNotIn(gone, t3)
        # [v2.8.1] 은우님 원문 튜토리얼은 카드 1 + 말풍선 2 = outputs 3개
        tut = self.post("튜토리얼", "body-check")
        self.assertEqual(len(tut["template"]["outputs"]), 3)
        self.assertEqual([list(o)[0] for o in tut["template"]["outputs"]], ["basicCard", "simpleText", "simpleText"])
        zero = self.post("내정보", "zero-v13")
        r_zero = self.post("군량 병력", "zero-v13")
        self._assert_scene_card(r_zero, "farm", "군량 병력(보유 0)")

    def test_121_scene_fallback_without_https(self):
        """[v2.4.0] https 없으면 basicCard 없이 simpleText만(≤3), [v2.8.1] 튜토리얼은 2개 말풍선."""
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        self.post("내정보", "nf")
        self.set_player("nf", gold=500_000_000, troops=100, food=500, iron=50, dragon_stone=10,
                        enhance_level=5, whetstone_bonus=0.0)
        self.rng(0.0)
        with samguk.app.test_request_context("/webhook", headers=h_http):
            self.assertEqual(samguk.scene_image_url("attendance"), "")
            self.assertEqual(samguk.scene_image_url("unknown"), "")
        for cmd in ("출석", "의뢰소", "토벌", "둔전", "군량", "채굴", "대장간", "전쟁", "보급", "모병", "튜토리얼", "랭킹"):
            r = self.post(cmd, "nf", headers=h_http)
            self.assertEqual(self.cards(r), [], f"{cmd}: https 없으면 basicCard 금지")
            outs = r["template"]["outputs"]
            self.assertTrue(1 <= len(outs) <= 3, cmd)
            self.assertTrue(all("simpleText" in o for o in outs), cmd)
            self.assertTrue(self.all_text(r).strip(), cmd)
        tut_http = self.post("튜토리얼", "nf", headers=h_http)
        self.assertEqual(len(tut_http["template"]["outputs"]), 2)
        self.assertEqual([list(o)[0] for o in tut_http["template"]["outputs"]], ["simpleText", "simpleText"])
        self.assertIn("둔전", self.all_text(tut_http))
        self.assertIn("파방강화", self.all_text(tut_http))
        with samguk.app.test_request_context("/webhook", headers=BASE_HEADERS):
            self.assertEqual(samguk.scene_image_url("nope"), "")
            self.assertEqual(samguk.scene_image_url("attendance"), "https://samguk-bot-1.onrender.com/img/scene/attendance.jpg")
        os.environ["PUBLIC_BASE_URL"] = "https://custom.example.com"
        with samguk.app.test_request_context("/webhook", headers=h_http):
            self.assertEqual(samguk.scene_image_url("farm"), "https://custom.example.com/img/scene/farm.jpg")
        os.environ.pop("PUBLIC_BASE_URL")
        with samguk.app.test_request_context("/webhook", headers=BASE_HEADERS):
            resp = samguk.kakao_text("본문", scene="does_not_exist")
            data = json.loads(resp.get_data(as_text=True))
        self.assertEqual(self.cards(data), [])
        self.assertEqual(self.all_text(data), "본문")

    def test_123_tutorial_rewrite_structure_and_content(self):
        """[v2.8.1] 은우님 원문 튜토리얼 — 카드 1 + 말풍선 2(1️⃣~3️⃣ / 4️⃣~6️⃣ · 각 1,000자 이내). 삭제 기능 언급 없음."""
        self.post("내정보", "tut-v13")
        r = self.post("튜토리얼", "tut-v13")
        outputs = r["template"]["outputs"]
        self.assertEqual(len(outputs), 3, "카드 1 + 말풍선 2 = outputs 3개")
        self.assertEqual([list(o)[0] for o in outputs], ["basicCard", "simpleText", "simpleText"])
        card = outputs[0]["basicCard"]
        self.assertEqual(card["title"], "📜 삼국의 서막 입문 안내")
        self.assertLessEqual(len(card["description"]), 230)
        self.assertEqual(card["thumbnail"]["imageUrl"], "https://samguk-bot-1.onrender.com/img/scene/tutorial.jpg")
        self.assertTrue(card["thumbnail"]["imageUrl"].endswith("/img/scene/tutorial.jpg"))
        self.assertIs(card["thumbnail"].get("fixedRatio"), True)
        part1 = outputs[1]["simpleText"]["text"]
        part2 = outputs[2]["simpleText"]["text"]
        self.assertLessEqual(len(part1), 1000)
        self.assertLessEqual(len(part2), 1000)
        self.assertTrue(part1.startswith("⚔️ [삼국의 서막 — 튜토리얼]"), "1번째 말풍선은 제목부터")
        self.assertTrue(part2.startswith("4️⃣ 천하 공략"), "2번째 말풍선은 4️⃣부터")
        self.assertTrue(part2.endswith("• [천하비무] 업뎃중"), "은우님 원문 마지막 줄 유지")
        full = self.all_text(r)
        for must in ("주군", "1️⃣ 군자금 확보", "2️⃣ 신물 단련", "3️⃣ 군사 양성", "4️⃣ 천하 공략",
                     "5️⃣ 새 시작", "6️⃣ 천하 제패", "출석", "둔전", "국가 업무", "군량", "검강화",
                     "파방강화", "검판매", "확률표", "진급", "모병", "영지", "영지점령", "영지쟁탈",
                     "환생", "장군 소환", "장군", "장군 훈련", "천하비무", "파괴방지권", "명마 소환",
                     "전투력 랭킹 1~4위", "사용됩니다.", "천하 제패"):
            self.assertIn(must, full, f"튜토리얼 누락: {must}")
        for gone in ("의뢰", "토벌", "화계", "적벽", "보급", "철강화", "철파방강화", "숫돌", "군량 환전", "퀴즈", "업적",
                     "약탈", "전쟁", "채굴", "대장간", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성",
                     "사용됩나다", "(6)", "천하 재패", "1~5위", "복권", "천하복권", "제비", "추첨"):
            self.assertNotIn(gone, full, f"튜토리얼에 남으면 안 될 표현: {gone}")
        for alias in ("도움말", "가이드", "시작", "처음", "help", "tutorial"):
            self.assertEqual(self.all_text(self.post(alias, "tut-v13")), full, alias)
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        r_fb = self.post("튜토리얼", "tut-v13", headers=h_http)
        self.assertEqual(self.cards(r_fb), [], "https 없으면 basicCard 금지")
        self.assertEqual(len(r_fb["template"]["outputs"]), 2)
        self.assertEqual(r_fb["template"]["outputs"][0]["simpleText"]["text"], part1)
        self.assertEqual(r_fb["template"]["outputs"][1]["simpleText"]["text"], part2)
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual(len(bubbles), 2)
        self.assertEqual(bubbles, [part1, part2])
        for b in bubbles:
            self.assertLessEqual(len(b), 1000)
            self.assertNotIn("옥새", b)

    def test_122_scene_readonly_commands_skip_upstash_set(self):
        mock_srv = _MockUpstashRedis()
        self.addCleanup(mock_srv.close)
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        self.post("내정보", "ro-v13")
        self.assertEqual(mock_srv.count("GET"), 1)
        self.assertEqual(mock_srv.count("SET"), 1)
        self.rng(0.0)
        for cmd in ("튜토리얼", "랭킹", "군량", "대장간", "방지권", "파방",
                    "전쟁", "보급로", "확률표", "미션", "/지도", "내정보",
                    "의뢰소", "토벌", "화계", "철강화", "숫돌", "보급", "군량 환전"):
            r = self.post(cmd, "ro-v13")
            self.assertTrue(self.all_text(r).strip(), cmd)
        self.assertEqual(mock_srv.count("SET"), 1, "읽기 전용 명령(삭제 안내 포함)은 Upstash SET 생략")
        self.assertEqual(mock_srv.count("GET"), 1)
        # 보유량 0 거절(군량·현철 부족)도 상태 변화 없음 → SET 생략
        for cmd in ("군량 병력", "파방제작"):
            r = self.post(cmd, "ro-v13")
            self.assertTrue(self.cards(r), f"{cmd}: 거절 응답에도 씬 카드")
        for cmd in ("군량 의뢰", "군량 토벌", "군량 환전", "숫돌", "철강화"):
            self.assertEqual(self.all_text(self.post(cmd, "ro-v13")), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(mock_srv.count("SET"), 1, "보유량 0 거절·삭제 안내도 SET 생략")
        # 상태를 바꾸는 명령 → SET +1
        self.post("출석", "ro-v13")
        self.assertEqual(mock_srv.count("SET"), 2)
        self.post("둔전", "ro-v13")
        self.assertEqual(mock_srv.count("SET"), 3)


# ══════════════════════════════════════════════════════════════════════════════
class TestV131WeeklyTerritoryReset(SamgukTestCase):
    """[v1.3.1] 매주 월요일 00:00 KST 주간 점수 + 영지 점령 초기화 (첫 영지 초기화: 2027-01-04 = 2027-W01)."""

    @staticmethod
    def ts(y, m, d, hh=0, mm=0, ss=0):
        return int(datetime.datetime(y, m, d, hh, mm, ss, tzinfo=KST).timestamp())

    def seed_veteran(self, uid="vet-1"):
        """2026-12-27 18:35 KST(2026-W52)에 다양한 자산을 보유한 기존 주군을 만든다."""
        self.now = fixed_ts(2026, 12, 27, 18, 35)
        self.post("내정보", uid)
        self.set_player(
            uid,
            gold=123_456_789,
            troops=321,
            tier=2,
            weapon="청룡언월도",
            enhance_level=17,
            territories={"태항산": 3, "형주": 5, "낙양궁": 2},
            week_key="2026-W52",
            week_score=460,
            territory_week_key="2026-W52",
            food=77,
            iron=41,
            dragon_stone=9,
            whetstone_bonus=samguk.WHETSTONE_BONUS,
            protect_tickets=4,
            first_destroy_shield=False,
        )
        return uid

    @staticmethod
    def _asset_snapshot(p):
        return {
            "name": p["name"], "faction": p["faction"], "created_at": p["created_at"],
            "weapon": p["weapon"], "enhance_level": p["enhance_level"], "tier": p["tier"],
            "gold": p["gold"], "troops": p["troops"], "food": p["food"], "iron": p["iron"],
            "dragon_stone": p["dragon_stone"], "whetstone_bonus": p["whetstone_bonus"],
            "protect_tickets": p["protect_tickets"], "first_destroy_shield": p["first_destroy_shield"],
            "protect_mode": p["protect_mode"],
        }

    def test_124_baseline_2026_w52_keeps_territories_and_score(self):
        self.assertEqual(samguk.TERRITORY_RESET_START_WEEK, "2027-W01")
        self.assertEqual(samguk.kst_week_key(fixed_ts(2026, 12, 27, 18, 35)), "2026-W52")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["territory_reset_start_week"], "2027-W01")
        uid = self.seed_veteran()
        p = self.get_player(uid)
        self.assertEqual(p["territory_week_key"], "2026-W52")
        r = self.post("내정보", uid)
        p = self.get_player(uid)
        self.assertEqual(p["territories"], {"태항산": 3, "형주": 5, "낙양궁": 2})
        self.assertEqual(p["week_score"], 460)
        self.assertEqual(p["week_key"], "2026-W52")
        self.assertEqual(p["territory_week_key"], "2026-W52")
        self.assertIn("영지 3곳", self.all_text(r))
        # 영지목록: 점령 영지가 있는 상태에서도 정상 응답(200) — '주군' 표시
        t_list = self.all_text(self.post("영지목록", uid))
        self.assertIn("태항산", t_list)
        self.assertIn("주군[", t_list)
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 12)
        self.assertIn(p["name"], page)
        self.assertIn(
            "매주 월요일 00시(KST) 주간 점수·영지 점령 초기화 (첫 영지 초기화: 2027-01-04)",
            page,
        )
        # 신규 플레이어 기본값
        self.assertEqual(samguk.new_player("신규", self.now)["territory_week_key"], "2026-W52")

    def test_125_2026_w53_monday_resets_only_week_score_and_keeps_territories(self):
        uid = self.seed_veteran()
        self.now = self.ts(2026, 12, 28, 0, 0, 1)  # 2026-W53 월 00:00:01 KST
        self.assertEqual(samguk.kst_week_key(self.now), "2026-W53")
        r = self.post("내정보", uid)
        p = self.get_player(uid)
        self.assertEqual(p["week_key"], "2026-W53")
        self.assertEqual(p["week_score"], 0, "주간 점수는 기존대로 매주 월요일 초기화")
        self.assertEqual(p["territory_week_key"], "2026-W53")
        self.assertEqual(p["territories"], {"태항산": 3, "형주": 5, "낙양궁": 2}, "2027-W01 전에는 영지 유지")
        self.assertIn("영지 3곳", self.all_text(r))
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 12, "/지도에도 점령 영지 3곳 그대로")
        self.assertIn("+5강", page)
        self.assertIn(p["name"], page)
        self.assertEqual(self.get_player(uid)["territories"], {"태항산": 3, "형주": 5, "낙양궁": 2})

    def test_126_2026_w53_sunday_still_keeps_territories(self):
        uid = self.seed_veteran()
        # W53 진입 후, 초기화 전날 밤(2027-01-03 23:59:59 KST)까지 영지 유지
        self.now = self.ts(2027, 1, 3, 23, 59, 59)
        self.assertEqual(samguk.kst_week_key(self.now), "2026-W53")
        self.post("내정보", uid)
        p = self.get_player(uid)
        self.assertEqual(p["territories"], {"태항산": 3, "형주": 5, "낙양궁": 2}, "첫 영지 초기화 전날까지 영지 유지")
        self.assertEqual(p["week_score"], 0)
        self.assertEqual(p["territory_week_key"], "2026-W53")
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 12)

        # W53 중간에 새로 점령한 영지도 그대로 유지
        self.set_player(uid, territories={"태항산": 3, "형주": 5, "낙양궁": 2, "남양": 1})
        self.now = fixed_ts(2027, 1, 3, 23, 50)
        self.post("내정보", uid)
        self.assertEqual(
            self.get_player(uid)["territories"],
            {"태항산": 3, "형주": 5, "낙양궁": 2, "남양": 1},
        )

    def test_127_2027_w01_resets_score_and_territories_preserving_all_other_assets(self):
        uid = self.seed_veteran()
        self.freeze_seal_reward()  # [v1.4.0] 옥새 주간 결산 보상 격리
        before = self._asset_snapshot(self.get_player(uid))
        self.now = self.ts(2027, 1, 4, 0, 0, 1)  # 2027-W01 월 00:00:01 KST
        self.assertEqual(samguk.kst_week_key(self.now), "2027-W01")
        r = self.post("내정보", uid)
        p = self.get_player(uid)
        self.assertEqual(p["week_key"], "2027-W01")
        self.assertEqual(p["territory_week_key"], "2027-W01")
        self.assertEqual(p["week_score"], 0)
        self.assertEqual(p["territories"], {}, "2027-01-04 00:00:01 KST 첫 영지 초기화")
        # [v2.10.0] 🏆 월요일 초기화 직전 주간 개인 순위 결산(1위 5억+파방10+군량250) + 🏴 주간 3국 결산(week_score 460 → 1위 2억+파방5+군량100)
        rw = samguk.territory_weekly_rank_reward(1)
        frw = samguk.faction_weekly_rank_reward(1)
        self.assertEqual((rw["gold"], rw["tickets"], rw["food"]), (500_000_000, 10, 250))
        self.assertEqual((frw["gold"], frw["tickets"], frw["food"]), (200_000_000, 5, 100))
        expected = dict(before)
        expected["gold"] = before["gold"] + rw["gold"] + frw["gold"]
        expected["protect_tickets"] = before["protect_tickets"] + rw["tickets"] + frw["tickets"]
        expected["food"] = before["food"] + rw["food"] + frw["food"]
        self.assertEqual(
            self._asset_snapshot(p), expected,
            "무기·강화단계·등급·병력·현철·용린석·숫돌·최초 파괴 방어는 100% 보존 (+ 주간 영지 순위 결산 + 3국 결산만 가산)",
        )
        self.assertIs(p["first_destroy_shield"], False)
        self.assertEqual(p["protect_tickets"], 19)
        self.assertEqual(p["whetstone_bonus"], 3.0)
        t = self.all_text(r)
        self.assertIn("주간 영지 순위 결산 (2026-W53)", t, "[v2.10.0] 주간 영지 순위 결산 1회 알림")
        self.assertIn("1위 (영지 3곳·병력 321·2티어 +17강)", t)
        self.assertIn("파방 +10장", t)
        self.assertIn("군량 +250석", t)
        self.assertIn("주간 3국 결산 (2026-W53)", t, "[v2.10.0] 주간 3국 세력 결산 1회 알림")
        self.assertIn("1위! → +200,000,000금 (2억 골드) · 파방 +5장 · 군량 +100석", t)
        self.assertIn("영지 0곳", t)
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 15, "미점령 15곳")
        self.assertNotIn("영지 +", page, "점령 영지 0곳 (+Lv 배지 없음)")
        self.assertNotIn(p["name"], page)
        self.assertIn("영지 0곳", page)
        self.assertIn(
            "매주 월요일 00시(KST) 주간 점수·영지 점령 초기화 (첫 영지 초기화: 2027-01-04)",
            page,
        )
        # 같은 주차 안에서는 다시 요청해도 아무 일 없음 (이미 빈 영지 그대로)
        self.post("내정보", uid)
        self.assertEqual(self.get_player(uid)["territories"], {})
        self.assertEqual(self.get_player(uid)["territory_week_key"], "2027-W01")

    def test_128_offline_legacy_v130_players_reset_on_first_return(self):
        # v1.3.0 세이브: territory_week_key 필드가 아예 없다
        legacy = {
            "leg-w53": {
                "name": "관우운장", "faction": "촉(蜀)", "gold": 50_000_000, "troops": 250,
                "tier": 1, "weapon": "장팔사모", "enhance_level": 12,
                "territories": {"형주": 4, "익주": 2}, "week_key": "2026-W52", "week_score": 300,
                "created_at": fixed_ts(2026, 12, 20, 12, 0),
                "food": 40, "iron": 12, "dragon_stone": 3, "protect_tickets": 1,
                "first_destroy_shield": True,
            },
            "leg-w53-only": {
                "name": "장비익덕", "faction": "촉(蜀)", "gold": 70_000_000, "troops": 310,
                "tier": 1, "weapon": "방천화극", "enhance_level": 9,
                "territories": {"수춘": 2}, "week_key": "2026-W53", "week_score": 150,
                "created_at": fixed_ts(2026, 12, 21, 12, 0),
                "food": 15, "iron": 7, "dragon_stone": 1, "protect_tickets": 2,
                "first_destroy_shield": False,
            },
            "leg-w01": {
                "name": "조조맹덕", "faction": "위(魏)", "gold": 80_000_000, "troops": 400,
                "tier": 2, "weapon": "청룡언월도", "enhance_level": 18,
                "territories": {"낙양궁": 3, "장안": 4}, "week_key": "2026-W52", "week_score": 220,
                "created_at": fixed_ts(2026, 12, 22, 12, 0),
                "food": 60, "iron": 20, "dragon_stone": 5, "protect_tickets": 3,
                "first_destroy_shield": True,
            },
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(legacy, f, ensure_ascii=False)

        # (a) 2026-W52에 마지막 접속한 v1.3.0 플레이어가 2026-W53 월요일에 첫 복귀 → 영지 유지, 점수만 초기화
        self.now = self.ts(2026, 12, 28, 0, 0, 1)
        self.post("내정보", "leg-w53")
        self.freeze_seal_reward()  # [v1.4.0] 옥새 주간 결산 보상 격리
        p = self.get_player("leg-w53")
        self.assertEqual(p["territories"], {"형주": 4, "익주": 2}, "legacy도 W53까지는 영지 유지")
        self.assertEqual(p["week_key"], "2026-W53")
        self.assertEqual(p["territory_week_key"], "2026-W53")
        self.assertEqual(p["week_score"], 0)

        # (b) 2027-01-04 12:00 KST(2027-W01)에 처음 돌아온 legacy 2명 → 영지 초기화, 자산 보존
        self.now = fixed_ts(2027, 1, 4, 12, 0)
        r = self.post("내정보", "leg-w01")
        p = self.get_player("leg-w01")
        self.assertEqual(p["territories"], {}, "v1.3.0 오프라인 플레이어도 2027-W01 첫 복귀 시 영지 초기화")
        self.assertEqual(p["territory_week_key"], "2027-W01")
        self.assertEqual(p["week_key"], "2027-W01")
        self.assertEqual(p["week_score"], 0)
        self.assertEqual(p["gold"], 130_000_000 + 500_000_000,
                         "[v2.5.1] 용린석 5개 → +5,000만 골드 정산 · [v2.10.0] 주간 영지 개인 순위 1위(영지 2곳·병력 400) +5억 G")
        self.assertEqual(p["troops"], 400)
        self.assertEqual(p["weapon"], "청룡언월도")
        self.assertEqual(p["enhance_level"], 18)
        self.assertEqual(p["tier"], 2)
        self.assertEqual(p["food"], 100 + 250, "[v2.5.1] 현철 20개 → +군량 40석 정산 · [v2.10.0] 1위 군량 +250석")
        self.assertEqual(p["iron"], 0, "현철 환산 후 0")
        self.assertEqual(p["dragon_stone"], 0, "용린석 환산 후 0")
        self.assertEqual(p["protect_tickets"], 3 + 10, "[v2.10.0] 주간 영지 개인 순위 1위 파방 +10장")
        self.assertIs(p["first_destroy_shield"], True)
        self.assertIn("영지 0곳", self.all_text(r))

        # 같은 요청으로 W53 플레이어도 W01에 처음 진입 → 영지 초기화
        p53 = self.get_player("leg-w53-only")
        self.assertEqual(p53["territories"], {}, "W53에만 주간키가 있던 legacy도 W01에 초기화")
        self.assertEqual(p53["territory_week_key"], "2027-W01")
        # 개인 3위(영지 1곳·병력 310) → 2억 G + 파방 5장 + 군량 100석
        # + 3국 결산: W53에 주간키가 같아 점수 150이 보존된 촉(蜀) 1위 → 2억 G + 파방 5장 + 군량 100석 중복 수령
        self.assertEqual(p53["gold"], 70_000_000 + 10_000_000 + 200_000_000 + 200_000_000)
        self.assertEqual(p53["protect_tickets"], 2 + 5 + 5)
        self.assertEqual(p53["food"], 15 + 14 + 100 + 100)
        self.assertIs(p53["first_destroy_shield"], False)
        # leg-w53도 이제 W01 진입으로 초기화됨
        self.assertEqual(self.get_player("leg-w53")["territories"], {})

        # normalize_player 단독 호출 시: legacy의 territory_week_key는 '현재 주차'가 아니라 마지막 주간키로 채운다
        p1 = samguk.normalize_player({"week_key": "2026-W53", "territories": {"수춘": 2}}, self.now)
        self.assertEqual(p1["territory_week_key"], "2026-W53")
        p2 = samguk.normalize_player({"territories": {"수춘": 2}}, self.now)
        self.assertEqual(p2["territory_week_key"], "2026-W52")
        # 따라서 normalize만 된 legacy도 다음 refresh_weeks에서 초기화된다
        db = {"x": p1}
        self.assertTrue(samguk.refresh_weeks(db, self.now))
        self.assertEqual(db["x"]["territories"], {})
        self.assertEqual(db["x"]["territory_week_key"], "2027-W01")

    def test_129_legacy_player_returning_via_map_page_is_reset_and_saved(self):
        legacy = {
            "leg-map": {
                "name": "손권중모", "faction": "오(吳)", "gold": 44_000_000, "troops": 180,
                "tier": 1, "weapon": "삼첨도", "enhance_level": 6,
                "territories": {"장안": 2}, "week_key": "2026-W52", "week_score": 120,
                "created_at": fixed_ts(2026, 12, 23, 12, 0),
                "food": 10, "iron": 5, "dragon_stone": 0, "protect_tickets": 1,
                "first_destroy_shield": True,
            },
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(legacy, f, ensure_ascii=False)
        self.now = self.ts(2027, 1, 4, 0, 0, 1)  # 2027-W01, 웹훅 없이 /지도 최초 요청
        r = self.client.get("/지도")
        self.assertEqual(r.status_code, 200)
        page = r.get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 15)
        self.assertNotIn("손권중모", page)
        saved = self.load_save()
        self.assertEqual(saved["leg-map"]["territories"], {}, "/지도 경로로도 영지 초기화")
        self.assertEqual(saved["leg-map"]["territory_week_key"], "2027-W01")
        self.assertEqual(saved["leg-map"]["week_key"], "2027-W01")
        self.assertEqual(saved["leg-map"]["week_score"], 0)
        self.assertEqual(saved["leg-map"]["gold"], 44_000_000 + 500_000_000 + 200_000_000,
                         "[v2.10.0] 주간 영지 개인 순위 1위 +5억 G + 3국 결산 1위(week_score 120) +2억 G")
        self.assertEqual(saved["leg-map"]["protect_tickets"], 1 + 10 + 5)
        self.assertEqual(saved["leg-map"]["food"], 10 + 10 + 250 + 100)
        self.assertEqual(saved["leg-map"]["weapon"], "삼첨도")
        self.assertEqual(saved["leg-map"]["enhance_level"], 6)

    def test_130_capture_in_w01_kept_through_sunday_then_reset_again_w02(self):
        self.now = fixed_ts(2027, 1, 5, 10, 0)  # 2027-W01 화요일
        self.post("내정보", "cap-w01")
        self.freeze_seal_reward()  # [v1.4.0] 옥새 주간 결산 보상 격리
        self.set_player("cap-w01", gold=100_000_000, troops=100)
        self.post("영지점령 태항산", "cap-w01")
        p = self.get_player("cap-w01")
        self.assertEqual(p["territories"], {"태항산": 1})
        self.assertEqual(p["territory_week_key"], "2027-W01")
        self.set_player("cap-w01", week_score=55)

        # 2027-01-10(일)까지는 그대로 유지
        self.now = self.ts(2027, 1, 10, 23, 59, 59)
        self.assertEqual(samguk.kst_week_key(self.now), "2027-W01")
        self.post("내정보", "cap-w01")
        p = self.get_player("cap-w01")
        self.assertEqual(p["territories"], {"태항산": 1})
        self.assertEqual(p["week_score"], 55)
        self.assertEqual(p["territory_week_key"], "2027-W01")
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 14)
        self.assertIn("+1강", page)

        # 2027-01-11 00:00:01(2027-W02 월) → 다시 영지·점수 초기화, 자산 보존
        self.now = self.ts(2027, 1, 11, 0, 0, 1)
        self.assertEqual(samguk.kst_week_key(self.now), "2027-W02")
        self.post("내정보", "cap-w01")
        p = self.get_player("cap-w01")
        self.assertEqual(p["territories"], {}, "2027-W02 월요일 재초기화")
        self.assertEqual(p["week_score"], 0)
        self.assertEqual(p["week_key"], "2027-W02")
        self.assertEqual(p["territory_week_key"], "2027-W02")
        self.assertEqual(p["gold"], 100_000_000 - 10_000_000 + 500_000_000 + 200_000_000,
                         "[v2.10.0] 2027-W02 초기화 직전 주간 영지 개인 순위 1위 +5억 G + 3국 결산 1위(week_score 55) +2억 G")
        self.assertEqual(p["protect_tickets"], 10 + 5)
        self.assertEqual(p["food"], 250 + 100)
        self.assertEqual(p["troops"], 100)
        page = self.client.get("/지도").get_data(as_text=True)
        self.assertEqual(page.count("무주지 (미점령)"), 15)

        # 초기화 후 같은 영지를 다시 점령할 수 있다
        self.post("영지점령 태항산", "cap-w01")
        self.assertEqual(self.get_player("cap-w01")["territories"], {"태항산": 1})
        self.assertEqual(self.get_player("cap-w01")["territory_week_key"], "2027-W02")

    def test_131_brand_new_player_on_2027_01_04_captures_and_keeps_during_w01(self):
        self.now = fixed_ts(2027, 1, 4, 9, 0)  # 2027-W01 월요일
        r = self.post("출석", "new-w01")
        self.assertIn("일일 출석", self.all_text(r))
        self.freeze_seal_reward()  # [v1.4.0] 옥새 주간 결산 보상 격리
        p = self.get_player("new-w01")
        self.assertEqual(p["territory_week_key"], "2027-W01", "신규 플레이어는 현재 주차로 시작")
        self.assertEqual(p["week_key"], "2027-W01")
        self.assertEqual(p["territories"], {})
        self.assertEqual(p["week_score"], 0)
        # 점령 → 같은 주차 내 유지 (1/5 점령 → 1/10까지)
        self.set_player("new-w01", gold=50_000_000, troops=60)
        self.now = fixed_ts(2027, 1, 5, 12, 0)
        t = self.all_text(self.post("영지점령 태항산", "new-w01"))
        self.assertIn("태항산", t)
        self.assertEqual(self.get_player("new-w01")["territories"], {"태항산": 1})
        self.now = fixed_ts(2027, 1, 10, 20, 0)
        self.post("내정보", "new-w01")
        self.assertEqual(self.get_player("new-w01")["territories"], {"태항산": 1})
        self.assertEqual(self.get_player("new-w01")["territory_week_key"], "2027-W01")
        # 다음 월요일에 초기화
        self.now = self.ts(2027, 1, 11, 0, 0, 1)
        self.post("내정보", "new-w01")
        p = self.get_player("new-w01")
        self.assertEqual(p["territories"], {})
        self.assertEqual(p["territory_week_key"], "2027-W02")
        # [v2.10.0] 주간 영지 개인 순위 1위 +5억 G · 전날(1/4) 자동 청원된 천자 하사 황은 +1억(1/5 정산)
        self.assertEqual(p["gold"], 50_000_000 - 10_000_000 + 500_000_000 + 100_000_000)

    def test_132_readonly_steady_state_skips_upstash_set_and_map_saves_only_on_week_change(self):
        mock_srv = _MockUpstashRedis()
        self.addCleanup(mock_srv.close)
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token
        self.now = fixed_ts(2026, 12, 27, 18, 35)  # 2026-W52
        self.post("내정보", "ro-v131")
        self.assertEqual(mock_srv.count("SET"), 1)
        # [v1.4.0] territories/week_score 설정과 함께 옥새 주간 결산 보상도 테스트 중 격리 (SET 1회에 합침)
        def _mut_ro(db):
            db["ro-v131"].update(territories={"형주": 2}, week_score=30)
            db["imperial_seal"]["last_reward_week"] = "2027-W02"
        self.edit_db(_mut_ro)
        self.assertEqual(mock_srv.count("SET"), 2)

        # 같은 주차 평시 /지도 · 읽기 전용 명령 → Upstash SET 없음
        self.assertEqual(self.client.get("/지도").status_code, 200)
        for cmd in ("내정보", "랭킹", "확률표", "미션", "영지목록", "/지도"):
            r = self.post(cmd, "ro-v131")
            self.assertTrue(self.all_text(r).strip(), cmd)
        self.assertEqual(mock_srv.count("SET"), 2, "평시 /지도·읽기 전용 명령은 Upstash SET 생략")

        # 2026-W53 전환: 영지 유지 + 주간 점수만 초기화 — 바뀐 /지도 요청이 1회 저장
        self.now = self.ts(2026, 12, 28, 0, 0, 1)
        self.assertEqual(self.client.get("/지도").status_code, 200)
        self.assertEqual(mock_srv.count("SET"), 3, "주차 전환을 감지한 /지도는 1회만 저장")
        saved = json.loads(mock_srv.data["samguk:db:v1"])
        self.assertEqual(saved["ro-v131"]["territories"], {"형주": 2}, "W53에는 영지 유지")
        self.assertEqual(saved["ro-v131"]["week_score"], 0)
        self.assertEqual(saved["ro-v131"]["territory_week_key"], "2026-W53")

        # 전환 직후 같은 주차 재조회 → 다시 SET 없음
        self.client.get("/지도")
        for cmd in ("내정보", "랭킹", "/지도"):
            self.post(cmd, "ro-v131")
        self.assertEqual(mock_srv.count("SET"), 3, "같은 주차 반복 조회는 SET 생략")

        # 2027-W01 전환: /지도가 영지 초기화까지 1회 저장
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        r = self.client.get("/지도")
        page = r.get_data(as_text=True)
        self.assertEqual(mock_srv.count("SET"), 4)
        saved = json.loads(mock_srv.data["samguk:db:v1"])
        self.assertEqual(saved["ro-v131"]["territories"], {}, "2027-W01 전환 시 영지 초기화 저장")
        self.assertEqual(saved["ro-v131"]["week_key"], "2027-W01")
        self.assertEqual(saved["ro-v131"]["territory_week_key"], "2027-W01")
        self.assertEqual(page.count("무주지 (미점령)"), 15)
        self.client.get("/지도")
        self.assertEqual(mock_srv.count("SET"), 4, "전환 직후 같은 주차 재조회는 SET 없음")

        # 읽기 전용 웹훅 명령도 같은 주차면 SET 없음 (기존 최적화 회귀 없음)
        # [v2.8.0] 단, 주간 영지 정산 1회 알림은 첫 웹훅 명령에서 전달·소모되며 1회 저장된다
        self.post("내정보", "ro-v131")
        self.assertEqual(mock_srv.count("SET"), 5, "[v2.8.0] 주간 영지 정산 알림 1회 전달 저장")
        for cmd in ("내정보", "랭킹", "확률표", "/지도"):
            self.post(cmd, "ro-v131")
        self.assertEqual(mock_srv.count("SET"), 5, "알림 소모 뒤에는 다시 평시처럼 SET 생략")


# ══════════════════════════════════════════════════════════════════════════════
class TestV132SmoothEnhanceCost(SamgukTestCase):
    """[v1.3.2] 검 강화 비용 곡선 A안 — 35만 시작 → +15 240만 → +19→+20 정확히 400만.

    기존 1.22 거듭제곱은 13강(380만)→14강(400만)부터 상한에 붙어 +13~+19가 전부 400만이었다.
    이제 상한/시작값에서 비율을 역산해 19→20이 정확히 400만에 닿고, 그 전까지 매끄럽게 오른다.
    """

    EXPECTED = (
        350_000, 400_000, 450_000, 510_000, 580_000,
        660_000, 760_000, 860_000, 980_000, 1_110_000,
        1_260_000, 1_430_000, 1_630_000, 1_850_000, 2_110_000,
        2_400_000, 2_720_000, 3_100_000, 3_520_000, 4_000_000,
    )

    def test_133_curve_values_monotonic_and_cap(self):
        costs = [samguk.enhance_cost(lv) for lv in range(20)]
        self.assertEqual(tuple(costs), self.EXPECTED, "0→1 … 19→20 전 구간 정확한 20개 값")
        self.assertEqual(samguk.enhance_cost(0), 350_000)
        self.assertEqual(samguk.enhance_cost(10), 1_260_000)
        self.assertEqual(samguk.enhance_cost(15), 2_400_000)
        self.assertEqual(samguk.enhance_cost(18), 3_520_000)
        self.assertEqual(samguk.enhance_cost(19), 4_000_000)
        # 0 <= lv < 19 는 엄격 증가
        for lv in range(19):
            self.assertLess(costs[lv], costs[lv + 1], f"+{lv}→+{lv + 1} < +{lv + 1}→+{lv + 2} 엄격 증가")
        # 19 이상은 상한 400만 고정, 음수는 0으로 간주
        for lv in range(19, 26):
            self.assertEqual(samguk.enhance_cost(lv), 4_000_000, f"lv={lv} 상한")
        self.assertEqual(samguk.enhance_cost(-3), 350_000)
        # 전부 정확히 1만 골드 배수
        for lv, v in enumerate(costs):
            self.assertEqual(v % 10_000, 0, f"lv={lv} 비용 {v:,}가 1만 배수 아님")
        # 조기 상한 수정 확인: +13·+15가 400만이 아니고, 19 미만에는 상한과 같은 값이 없다
        self.assertLess(samguk.enhance_cost(13), 4_000_000)
        self.assertLess(samguk.enhance_cost(15), 4_000_000)
        self.assertEqual([lv for lv in range(19) if samguk.enhance_cost(lv) >= 4_000_000], [])
        self.assertEqual([lv for lv in range(20) if samguk.enhance_cost(lv) == 4_000_000], [19])
        # 곡선 비율 = (상한/시작)^(1/19) ≈ 1.1368
        self.assertAlmostEqual(samguk.ENHANCE_COST_RATE, (4_000_000 / 350_000) ** (1 / 19), places=12)
        # 영지 강화 1,000만 고정은 그대로
        self.assertEqual(samguk.TERRITORY_UPGRADE_COST, 10_000_000, "영지 강화 1,000만 고정 불변")

    def test_134_webhook_deducts_exact_curve_at_15_and_19(self):
        uid = "v132-sword"
        self.post("내정보", uid)
        # v1.1.1 기본(파방 수동)처럼 방어 수단 없음 — 순수 비용만 본다
        self.set_player(uid, gold=10_000_000, troops=0, tier=1, weapon="청룡언월도",
                        enhance_level=15, territories={}, first_destroy_shield=False,
                        protect_tickets=0, protect_mode="off", whetstone_bonus=0.0)
        self.rng(0.0)  # +15→+16 성공(25%)
        r15 = self.post("검강화", uid)
        p15 = self.get_player(uid)
        self.assertEqual(p15["enhance_level"], 16)
        self.assertEqual(p15["gold"], 10_000_000 - 2_400_000, "+15→+16은 240만 차감 (400만이 아님!)")
        self.assertNotEqual(p15["gold"], 10_000_000 - 4_000_000)
        self.assertIn("2,400,000금 (240만 골드)", self.all_text(r15))

        self.set_player(uid, gold=10_000_000, enhance_level=19)
        self.rng(0.0)  # +19→+20 성공(5%)
        r19 = self.post("검강화", uid)
        p19 = self.get_player(uid)
        self.assertEqual(p19["enhance_level"], 20)
        self.assertEqual(p19["gold"], 10_000_000 - 4_000_000, "+19→+20은 정확히 400만 차감")
        self.assertIn("4,000,000금 (400만 골드)", self.all_text(r19))

    def test_135_rates_table_shows_smooth_curve(self):
        self.post("내정보", "v132-rates")
        t = self.all_text(self.post("확률표", "v132-rates"))
        self.assertIn("+0→+1 : 100% / 0% / 0% · 35만", t)
        self.assertIn("+10→+11 : 50% / 48% / 2% · 126만", t)
        self.assertIn("+13→+14 : 35% / 57% / 8% · 185만", t)
        self.assertIn("+15→+16 : 25% / 63% / 12% · 240만", t)
        self.assertIn("+18→+19 : 10% / 72% / 18% · 352만", t)
        self.assertIn("+19→+20 : 5% / 75% / 20% · 400만", t)
        self.assertIn("최대 400만", t)
        self.assertIn("1,000만 골드 고정", t)


# ══════════════════════════════════════════════════════════════════════
class TestV140ImperialSeal(SamgukTestCase):
    """[v1.4.0] 👑 전국옥새(傳國玉璽) 이스터에그 쟁탈전.

    - 최초 1회 랜덤 보유자(db["imperial_seal"]) · 재시작/재배포에도 절대 재추첨 없음
    - 절대 비밀: /health · /지도 · 랭킹 · 튜토리얼 · 비보유자 내정보 · 대장간에 '옥새' 0회
    - 최초 1회 고지 "옥새를 보유중입니다." (내정보 반복 고지 없음, 규칙·보상 스포일러 없음)
    - 대장간 '낡은 지도'(골드 2,000만 + 용린석 2개) → '지도 펼치기' 비공개 흔적 → '흔적 추적' 쟁탈
    - 패배: 손실 0 · 15분 대기(군량 30석 즉시) · 피로도 +5%p(최대 +30%p)
    - 승리: 보유자 골드 10% (최대 1,000만 G) 탈취 · 새 보유자 영지에 무작위 자동 은닉 · 10분 결계
    - 전쟁 탈취 시 소문 없이 재배치 · 주간 결산(초일요일 2026-W53→2027-W01) 보상 1회 · v1.3.2 10명 Upstash 무손실 마이그레이션
    """

    W53 = 0

    def setUp(self):
        super().setUp()
        self.now = fixed_ts(2026, 12, 28, 15, 0)  # 2026-W53 월요일
        self.assertEqual(samguk.kst_week_key(self.now), "2026-W53")

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _p(self, name, faction, gold=10_000_000, troops=100, territories=None,
           enhance_level=0, tier=1, weapon="청룡언월도"):
        return {
            "name": name, "faction": faction, "gold": gold, "troops": troops, "tier": tier,
            "weapon": weapon, "enhance_level": enhance_level, "territories": dict(territories or {}),
            "supply_date": "", "supply_count": 0, "pillage_date": "", "pillage_count": 0,
            "war_times": [], "week_key": "2026-W53", "week_score": 0,
            "territory_week_key": "2026-W53", "created_at": fixed_ts(2026, 12, 20, 12, 0),
            "attendance_last_date": "", "attendance_streak": 0, "attendance_total": 0,
            "patrol_date": "", "patrol_count": 0, "commission_done_ids": [],
            "first_destroy_shield": True, "protect_tickets": 0, "protect_mode": "off",
            "protect_manual_v111": True, "raid_date": "", "raid_count": 0, "raid_pity": 0,
            "food": 0, "farm_date": "", "farm_count": 0, "food_extra_commission_date": "",
            "food_extra_commission_used": 0, "food_extra_raid_date": "", "food_extra_raid_used": 0,
            "iron": 0, "dragon_stone": 0, "mine_date": "", "mine_count": 0, "whetstone_bonus": 0.0,
        }

    def _write_save(self, players):
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(players, f, ensure_ascii=False)

    def _seal(self):
        return self.load_save()["imperial_seal"]

    def _seal_json(self):
        return json.dumps(self._seal(), ensure_ascii=False, sort_keys=True)

    def _edit_seal(self, **fields):
        def _mut(db):
            db["imperial_seal"].update(fields)
        self.edit_db(_mut)

    def _edit_player(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _clear_notices(self):
        def _mut(db):
            for p in samguk.player_values(db):
                p["seal_initial_notice"] = False
                p["seal_reward_notice"] = False
                p["seal_lost_notice"] = None
                p["seal_defend_notice"] = False
        self.edit_db(_mut)

    def _seed_state(self, holder="held", territory="형주", **seal_extra):
        """기본 3인 상태: held(촉: 형주·익주), chall(위: 남양·장안), other(오: 수춘).
        옥새는 확정적으로 held/형주(version 1, 피로도 0, 결계 0, W53)에 둔 뒤 모든 통지를 지운다."""
        self.now = fixed_ts(2026, 12, 28, 15, 0)
        self._write_save({
            "held": self._p("관우운장", "촉(蜀)", gold=50_000_000, troops=100, territories={"형주": 2, "익주": 1}),
            "chall": self._p("조조맹덕", "위(魏)", gold=1_000_000, troops=100, territories={"남양": 1, "장안": 1}),
            "other": self._p("손권중모", "오(吳)", gold=20_000_000, troops=100, territories={"수춘": 1}),
        })
        self.post("내정보", "other")  # 첫 요청 → 옥새 지연 초기화
        assert "imperial_seal" in self.load_save()
        self._edit_seal(
            holder_uid=holder, territory=territory, location_version=1,
            acquired_at=self.now, last_moved_at=self.now, fatigue_defenses=0,
            shield_until=0, last_reward_week="2026-W53", history_count=0, discoveries={},
            **seal_extra,
        )
        self._clear_notices()

    def _give_discovery(self, uid, map_alias="지도 펼치기"):
        """uid에게 mystery_maps 1장을 지급하고 지도를 펼쳐 유효한 발견을 기록시킨다."""
        self._edit_player(uid, mystery_maps=1)
        return self.post(map_alias, uid)

    # ── 200: 랜덤 초기화 · 절대 재추첨 없음 ──
    def test_200_random_initial_pick_real_player_and_never_rerolls(self):
        players = {
            f"u{i}": self._p(
                f"장수{i}", samguk.FACTIONS[i % 3], gold=10_000_000 + i * 1_000_000,
                troops=100 + i, enhance_level=i,
                territories={"형주": 1 + (i % 2)} if i % 2 == 0 else {},
            ) for i in range(10)
        }
        self._write_save(players)
        r = self.post("내정보", "u0")
        db = self.load_save()
        self.assertIn("imperial_seal", db)
        seal = db["imperial_seal"]
        self.assertEqual(seal["initialized"], True)
        self.assertIn(seal["holder_uid"], players, "반드시 실제 기존 플레이어 1명이 보유자")
        holder = players[seal["holder_uid"]]
        if seal["territory"]:
            self.assertIn(seal["territory"], holder["territories"], "보유자의 점령 영지에 숨겨짐")
        else:
            self.assertEqual(holder["territories"], {}, "보유 영지가 0곳이면 품 안('')")
        self.assertEqual(seal["location_version"], 1)
        self.assertEqual(seal["acquired_at"], self.now)
        self.assertEqual(seal["last_moved_at"], self.now)
        self.assertEqual(seal["fatigue_defenses"], 0)
        self.assertEqual(seal["shield_until"], 0)
        self.assertEqual(seal["last_reward_week"], "2026-W53", "최초 보유자는 다음 주간 결산부터")
        self.assertEqual(seal["history_count"], 0)
        self.assertEqual(seal["discoveries"], {})
        # 최초 1회 고보 통지: 보유자가 요청자 본인이면 이 첫 응답에서 바로 보이고 소멸
        if seal["holder_uid"] == "u0":
            self.assertTrue(self.all_text(r).startswith("옥새를 보유중입니다.\n"))
            self.assertIs(db["u0"]["seal_initial_notice"], False)
        else:
            self.assertNotIn("옥새", self.all_text(r))
            self.assertIs(db[seal["holder_uid"]]["seal_initial_notice"], True)
        self.assertEqual(samguk.player_count(db), 10, "옥새 키는 플레이어로 세지 않음")

        # 재시작·재로딩·재요청에도 절대 재추첨/재초기화 없음
        snap = json.dumps(seal, ensure_ascii=False, sort_keys=True)
        samguk.reset_storage_state()
        db2 = samguk.load_db()
        seal2 = samguk.ensure_imperial_seal(db2, self.now + 100)
        self.assertEqual(seal2["holder_uid"], seal["holder_uid"])
        self.assertEqual(seal2["location_version"], 1)
        self.assertEqual(seal2["acquired_at"], seal["acquired_at"])
        self.assertEqual(json.dumps(db2["imperial_seal"], ensure_ascii=False, sort_keys=True), snap)
        self.post("랭킹", "u1")
        self.assertEqual(self._seal_json(), snap)
        self.assertFalse(samguk.refresh_weeks(samguk.load_db(), self.now))

        # 다수의 랜덤 초기화(복사본)에서 특정 1명에게만 몰리지 않는다 (공정한 추첨)
        seen = set()
        for _ in range(30):
            d = json.loads(json.dumps(players, ensure_ascii=False))
            s = samguk.ensure_imperial_seal(d, self.now)
            seen.add(s["holder_uid"])
            self.assertIn(s["holder_uid"], players)
            if s["territory"]:
                self.assertIn(s["territory"], d[s["holder_uid"]]["territories"])
        self.assertGreaterEqual(len(seen), 2, "30회 초기화에서 보유자가 다양한 플레이어로 나뉘어야 함")

    # ── 201: 절대 비밀 — 어디에도 누삜 없음 ──
    def test_201_absolute_secrecy_zero_leak_everywhere(self):
        self._seed_state(holder="held", territory="형주")
        self.assertEqual(self._seal()["location_version"], 1)

        # /health — 옥새 관련 필드·단어·보유자·은닉처 0
        h_raw = self.client.get("/health").get_data(as_text=True)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        for bad in ("옥새", "전국", "imperial", "holder", "seal", "discoveries", "fatigue"):
            self.assertNotIn(bad, h_raw)
        self.assertEqual(samguk.player_count(self.load_save()), h["players"])
        self.assertEqual(h["players"], 3)

        # /지도 — 옥새·봉인·인장·imperial 등 0
        page = self.client.get("/지도").get_data(as_text=True)
        for bad in ("옥새", "전국옥새", "봉인", "인장", "imperial_seal", "holder_uid", "낡은 지도", "discoveries"):
            self.assertNotIn(bad, page)

        # 랭킹 · 튜토리얼 — 0, 랭킹 인원에 옥새 키가 끼지 않는다
        t_rank = self.all_text(self.post("랭킹", "chall"))
        self.assertNotIn("옥새", t_rank)
        self.assertNotIn("봉인", t_rank)
        self.assertIn("총 3명의 주군", t_rank)
        t_tut = self.all_text(self.post("튜토리얼", "chall"))
        for bad in ("옥새", "봉인", "인장", "690"):
            self.assertNotIn(bad, t_tut)
        self.assertNotIn("옥새", "".join(samguk.build_tutorial_bubbles()))

        # 보유자 내정보 (최초 고보가 이미 소멸된 상태) · 비보유자 내정보 — 0
        t_holder = self.all_text(self.post("내정보", "held"))
        for bad in ("옥새", "인장", "봉인", "보유중입니다", "은밀한", "일요일"):
            self.assertNotIn(bad, t_holder)
        t_other = self.all_text(self.post("내정보", "chall"))
        for bad in ("옥새", "인장", "봉인", "형주", "관우운장"):
            self.assertNotIn(bad, t_other)

        # [v2.5.0] 대장간 메뉴 삭제 — 정리 안내에도 '옥새'·보유자·은닉처 누설 0, 공개 메뉴 어디에도 비밀 누설 0
        t_smith = self.all_text(self.post("대장간", "chall"))
        self.assertEqual(t_smith, samguk.REMOVED_FEATURE_TEXT)
        for bad in ("옥새", "전국", "관우운장", "형주", "보물", "도장", "지도"):
            self.assertNotIn(bad, t_smith)
        for pub_cmd in ("튜토리얼", "군량", "병력", "내정보", "파방제작", "확률표"):
            t_pub = self.all_text(self.post(pub_cmd, "chall"))
            for bad in ("옥새", "전국", "인장", "관우운장", "보물", "도장"):
                self.assertNotIn(bad, t_pub, f"{pub_cmd} 응답에 비밀 누설: {bad}")

        # 유저 요청으로는 보지 않음: 없는 발상이 아니면 폴백 안내로 위장 (비보유자 프로북 불가)
        seal_before = self._seal_json()
        for cmd in ("옥새", "옥새 확인", "인장", "인장 확인", "옥새 은닉 익주", "인장 은닉 익주",
                    "옥새 숨기기 남양", "인장 숨기기 남양"):
            t = self.all_text(self.post(cmd, "chall"))
            self.assertIn("정해지지 않은 군령", t, f"{cmd}: 비보유자는 평범한 폴백")
            self.assertNotIn("옥새", t, cmd)
            self.assertNotIn("인장", t, cmd)
        self.assertEqual(self._seal_json(), seal_before, "비보유자 프로북은 상태를 바꾸지 않는다")

    # ── 202: 최초 1회 "옥새를 보유중입니다." — 정확히 1번, 규칙·보상 스포일러 0 ──
    def test_202_first_notice_exactly_once_minimal_no_spoilers(self):
        # 단독 플레이어 → 옥새 초기 보유자확정
        self.now = fixed_ts(2026, 12, 28, 15, 0)
        self._write_save({
            "held": self._p("관우운장", "촉(蜀)", gold=50_000_000, troops=100, territories={"형주": 2}),
        })
        r1 = self.post("내정보", "held")  # 매우 첫 명령
        t1 = self.all_text(r1)
        self.assertTrue(t1.startswith("옥새를 보유중입니다.\n\n"), t1[:80])
        notice_line = t1.split("\n", 1)[0]
        self.assertEqual(notice_line, "옥새를 보유중입니다.")
        for spoiler in ("파괴방지권", "3억", "일요일", "결산", "은닉", "지도", "용린석", "피로",
                        "쿡타임", "10장", "영지", "👑", "🏮"):
            self.assertNotIn(spoiler, notice_line, f"최초 고지에 스포일러: {spoiler}")
        p = self.get_player("held")
        self.assertIs(p["seal_initial_notice"], False, "표시 즉시 소멸")
        self.assertIn("골드", t1, "고지 뒤에는 명령 본연의 응답")

        # 2번째 명령부터는 어떤 흔적도 없다 (반복 고지 없음)
        t2 = self.all_text(self.post("내정보", "held"))
        self.assertNotIn("옥새", t2)
        self.assertNotIn("보유중입니다", t2)
        t3 = self.all_text(self.post("랭킹", "held"))
        self.assertNotIn("옥새", t3)

        # 다른 플레이어가 들어와도 고지 없음 · 보유자 고지 플래그도 그대로 False
        t_new = self.all_text(self.post("내정보", "newbie"))
        self.assertNotIn("옥새", t_new)
        self.assertIs(self.get_player("held")["seal_initial_notice"], False)

        # 보유자의 첫 명령이 본인이 '옥새'일 때도 문구는 정확히 한 번만
        os.remove(samguk.SAVE_FILE)
        self._write_save({
            "solo": self._p("단독장수", "위(魏)", gold=5_000_000, troops=50, territories={"형주": 1}),
        })
        r = self.post("옥새", "solo")
        t = self.all_text(r)
        self.assertEqual(t.count("옥새를 보유중입니다."), 1)
        self.assertIn("위치: 형주", t)
        self.assertEqual(t.split("\n")[0], "옥새를 보유중입니다.")

    # ── 203: 낡은 지도 제작 — 정확한 차감 · 정체불명 문구 ──
    def test_203_craft_mystery_map_exact_cost_and_cryptic(self):
        """[v2.5.0] 낡은 지도 제작 — 골드 2,000만 + 군량 40석 (0 용린석) · 정체불명 문구 유지."""
        self._seed_state()
        # [v2.5.0] 대장간 메뉴는 삭제 — 정리 안내에 비밀('낡은 지도')을 광고하지 않는다
        menu_t = self.all_text(self.post("대장간", "chall"))
        self.assertEqual(menu_t, samguk.REMOVED_FEATURE_TEXT)
        self.assertNotIn("지도", menu_t)
        # 보유 골드·군량 정확히 차감, 기존 현철·용린석 데이터는 그대로
        self._edit_player("chall", gold=20_000_000, food=40, dragon_stone=2, iron=3, mystery_maps=0)
        r = self.post("지도 제작", "chall")
        t = self.all_text(r)
        p = self.get_player("chall")
        self.assertEqual(p["gold"], 0, "골드 정확히 2,000만 차감")
        self.assertEqual(p["food"], 0, "군량 정확히 40석 차감")
        self.assertEqual(p["dragon_stone"], 2, "용린석은 더 이상 소모하지 않는다")
        self.assertEqual(p["iron"], 3, "현철 데이터 보존")
        self.assertEqual(p["mystery_maps"], 1)
        self.assertIn("오래된 비단지도를 손에 넣었습니다", t)
        self.assertIn("지도 펼치기", t)
        labels = [q["label"] for q in r["template"].get("quickReplies", [])]
        self.assertEqual(labels, ["지도 펼치기", "둔전", "내정보"])
        for bad in ("옥새", "보물", "도장", "위치", "형주", "대장간", "채굴", "용린석", "현철"):
            self.assertNotIn(bad, t)

        # 별칭 모두 동일하게 제작
        for alias in ("낡은 지도", "비도 제작", "고서 지도", "낡은지도", "비도"):
            self._edit_player("chall", gold=20_000_000, food=40)
            before = self.get_player("chall")["mystery_maps"]
            ta = self.all_text(self.post(alias, "chall"))
            self.assertIn("오래된 비단지도를 손에 넣었습니다", ta, alias)
            self.assertNotIn("옥새", ta, alias)
            self.assertEqual(self.get_player("chall")["mystery_maps"], before + 1, alias)
            self.assertEqual(self.get_player("chall")["gold"], 0, alias)
            self.assertEqual(self.get_player("chall")["food"], 0, alias)
            self.assertEqual(self.get_player("chall")["dragon_stone"], 2, alias)

        # 골드 부족 — 실패, 변화 없음
        self._edit_player("chall", gold=19_999_999, food=40, dragon_stone=2, mystery_maps=5)
        t = self.all_text(self.post("지도 제작", "chall"))
        self.assertIn("부족", t)
        self.assertNotIn("옥새", t)
        self.assertNotIn("채굴", t); self.assertNotIn("대장간", t); self.assertNotIn("용린석", t)
        p = self.get_player("chall")
        self.assertEqual((p["gold"], p["food"], p["dragon_stone"], p["mystery_maps"]), (19_999_999, 40, 2, 5))

        # 군량 부족 — 실패, 변화 없음
        self._edit_player("chall", gold=50_000_000, food=39)
        t = self.all_text(self.post("지도 제작", "chall"))
        self.assertIn("군량 1석 부족 (필요 40·보유 39)", t)
        self.assertIn("부족", t)
        self.assertNotIn("옥새", t)
        p = self.get_player("chall")
        self.assertEqual((p["gold"], p["food"], p["dragon_stone"], p["mystery_maps"]), (50_000_000, 39, 2, 5))

        # '지도' 단독은 기존 /지도 카드 그대로
        r_map = self.post("지도", "chall")
        self.assertTrue(self.cards(r_map))
        self.assertIn("천하 영지 지도", self.all_text(r_map))

    # ── 204: 지도 펼치기 — 비공개 공개 · 별칭 · 보유자 환불 ──
    def test_204_open_map_privately_reveals_and_refunds_holder(self):
        self._seed_state(holder="held", territory="형주")
        self._edit_player("chall", mystery_maps=2)
        t = self.all_text(self.post("지도 펼치기", "chall"))
        p = self.get_player("chall")
        self.assertEqual(p["mystery_maps"], 1, "지도 1장 소모")
        self.assertIn("붉은 인장", t)
        self.assertIn("[형주]", t)
        self.assertIn("관우운장", t)
        for bad in ("옥새", "파괴방지권", "3억", "일요일", "결산"):
            self.assertNotIn(bad, t, "지도 공개에도 '옥새'·보상 스포일러 없음")
        seal = self._seal()
        self.assertIn("chall", seal["discoveries"])
        d = seal["discoveries"]["chall"]
        self.assertEqual(d["location_version"], 1)
        self.assertEqual(d["revealed_at"], self.now)
        self.assertEqual(d["retry_after"], 0)
        # 흔적 추적 퀵리플라이
        r_open = None
        self._edit_player("chall", mystery_maps=1)
        r_open = self.post("지도 펼치기", "chall")
        self.assertIn("흔적 추적", [q["label"] for q in r_open["template"].get("quickReplies", [])])

        # [v2.4.0] 같은 위치 버전의 흔적을 이미 쥐고 있으면 별칭으로 다시 열어도 낡은 지도를 소모하지 않는다
        for alias in ("비도 해독", "봉인 해제", "지도 확인"):
            self._edit_player("chall", mystery_maps=1)
            ta = self.all_text(self.post(alias, "chall"))
            self.assertIn("[형주]", ta, alias)
            self.assertIn("관우운장", ta, alias)
            self.assertNotIn("옥새", ta, alias)
            self.assertIn("소모되지 않았습니다", ta, alias)
            self.assertEqual(self.get_player("chall")["mystery_maps"], 1, alias + " — 중복 소모 금지")

        # 보유자가 영지를 하나도 소지하지 않았을 때(품안) 공개
        self._edit_seal(territory="")
        self._edit_player("chall", mystery_maps=1)
        t_empty = self.all_text(self.post("지도 펼치기", "chall"))
        self.assertIn("품속", t_empty)
        self.assertIn("관우운장", t_empty)
        self.assertNotIn("형주", t_empty)
        self.assertNotIn("옥새", t_empty)

        # 보유자가 자기 지도를 열면 소모되지 않고 놀려 준다
        self._edit_seal(territory="형주")
        self._edit_player("held", mystery_maps=1)
        before_disc = self._seal()["discoveries"]
        t_self = self.all_text(self.post("지도 펼치기", "held"))
        self.assertIn("주군 자신의 품", t_self)
        self.assertNotIn("옥새", t_self)
        self.assertEqual(self.get_player("held")["mystery_maps"], 1, "보유자 본인은 지도를 쓰지 않는다")
        self.assertEqual(self._seal()["discoveries"], before_disc, "보유자 본인은 발견 기록 없음")

        # 지도 없음
        self._edit_player("other", mystery_maps=0)
        t_none = self.all_text(self.post("지도 펼치기", "other"))
        self.assertIn("없습니다", t_none)
        self.assertNotIn("옥새", t_none)
        self.assertNotIn("other", self._seal()["discoveries"])

    # ── 205: 보유자 전용 은닉 — 소유 확인 · 6시간 쿡타임 · 옛 지도 무효화 · 비보유자 프로북 불가 ──
    def test_205_holder_hide_cooldown_and_stale_discovery(self):
        self._seed_state(holder="held", territory="형주")  # held 영지: 형주·익주

        # 옥새 확인 — 최소한 문구만 (보상·피로도·쿡타임 스포일러 없음)
        for cmd in ("옥새", "옥새 확인", "인장", "인장 확인"):
            t = self.all_text(self.post(cmd, "held"))
            self.assertEqual(t, "옥새를 보유중입니다.\n위치: 형주", cmd)
            for spoiler in ("파괴방지권", "3억", "일요일", "결산", "피로", "쿡타임", "은닉`", "10장", "👑", "🏮"):
                self.assertNotIn(spoiler, t, f"{cmd}에 스포일러: {spoiler}")

        # 본인 영지가 아닌 곳 — 거절, 변화 없음
        before = self._seal_json()
        t = self.all_text(self.post("옥새 은닉 남양", "held"))
        self.assertIn("주군의 영지가 아닙니다", t)
        self.assertEqual(self._seal_json(), before)

        # 오래 전에 숨겨 둔 상태(쿡타임 경과) → 첫 이동 가능, 6시간 쿡타임은 이 이동 후부터
        self._edit_seal(last_moved_at=self.now - 6 * 3600)
        t = self.all_text(self.post("옥새 은닉 익주", "held"))
        self.assertEqual(t.strip(), "[익주]에 두었습니다.")
        seal = self._seal()
        self.assertEqual(seal["territory"], "익주")
        self.assertEqual(seal["location_version"], 2)
        self.assertEqual(seal["last_moved_at"], self.now)

        # 직후 재이동 — “아직 옮길 수 없습니다.” · 6시간 - 1초까지 막힘
        for delta in (0, 3600, 6 * 3600 - 1):
            self.now += delta if delta == 0 else 0
        self.now = self.now  # 0
        self.post("인장 은닉 형주", "held")
        self.now = fixed_ts(2026, 12, 28, 15, 0) + 6 * 3600 - 1
        t = self.all_text(self.post("인장 숨기기 형주", "held"))
        self.assertIn("아직 옮길 수 없습니다", t)
        self.assertEqual(self._seal()["location_version"], 2)
        self.assertEqual(self._seal()["territory"], "익주")

        # 정확히 6시간 후 — 이동 성공, 별칭 '인장 숨기기'
        self.now = fixed_ts(2026, 12, 28, 15, 0) + 6 * 3600
        t = self.all_text(self.post("인장 숨기기 형주", "held"))
        self.assertEqual(t.strip(), "[형주]에 두었습니다.")
        seal = self._seal()
        self.assertEqual(seal["territory"], "형주")
        self.assertEqual(seal["location_version"], 3)

        # 흔적이 낡아짐: chall가 version 3에 지도를 열고 → 보유자가 이동(version 4) → 주적은 '흐어짐' 문구
        self._edit_player("chall", mystery_maps=1)
        self.post("지도 펼치기", "chall")
        self.assertEqual(self._seal()["discoveries"]["chall"]["location_version"], 3)
        self.now += 6 * 3600
        self.post("옥새 은닉 익주", "held")
        self.assertEqual(self._seal()["location_version"], 4)
        before_stale = self._seal_json()
        t_stale = self.all_text(self.post("흔적 추적", "chall"))
        self.assertIn("흩어졌습니다", t_stale)
        self.assertNotIn("옥새", t_stale)
        self.assertEqual(self._seal_json(), before_stale, "낡은 지도로는 아무 일도 일어나지 않는다")
        self.assertEqual(self.get_player("chall")["gold"], 1_000_000)

        # 첫 은닉(territory == "")은 last_moved_at이 방금이어도 쿡타임 없음
        self._edit_seal(territory="", last_moved_at=self.now)
        t = self.all_text(self.post("옥새 은닉 형주", "held"))
        self.assertEqual(t.strip(), "[형주]에 두었습니다.")
        self.assertEqual(self._seal()["territory"], "형주")

    # ── 206: 흔적 추적 — 유효한 발견 없으면 불가 · 10분 결계 ──
    def test_206_challenge_blocked_without_discovery_and_grace_shield(self):
        self._seed_state(holder="held", territory="형주")
        before_seal = self._seal_json()
        before_gold = self.get_player("chall")["gold"]
        for cmd in ("흔적 추적", "추적 도전", "인장 쟁탈", "옥새 쟁탈"):
            t = self.all_text(self.post(cmd, "chall"))
            self.assertIn("따라갈 수 있는 지도의 흔적이 없습니다", t, cmd)
            self.assertNotIn("옥새", t, cmd)
        self.assertEqual(self._seal_json(), before_seal, "발견 없이 도전해도 옥새 상태 변화 0")
        self.assertEqual(self.get_player("chall")["gold"], before_gold)

        # 지도로 발견은 했지만 10분 결계 중
        self._edit_seal(shield_until=self.now + 600)
        self._give_discovery("chall")
        before_shield = self._seal_json()
        gold_before = self.get_player("chall")["gold"]
        self.rng(0.0)
        t = self.all_text(self.post("흔적 추적", "chall"))
        self.assertIn("흐릿합니다", t)
        self.assertIn("10분", t)
        self.assertNotIn("옥새", t)
        self.assertEqual(self._seal_json(), before_shield, "결계 중엔 피로도·발견도 그대로")
        self.assertEqual(self.get_player("chall")["gold"], gold_before)
        # 군량 추적도 결계 중에는 통하지 않는다
        self._edit_player("chall", food=50)
        t2 = self.all_text(self.post("군량 추적", "chall"))
        self.assertIn("흐릿합니다", t2)
        self.assertEqual(self.get_player("chall")["food"], 50, "결계 거절에는 군량을 쓰지 않는다")
        # 결계 종료 후 도전 가능
        self.now += 600
        self.rng(0.999)
        t3 = self.all_text(self.post("흔적 추적", "chall"))
        self.assertNotIn("흐릿합니다", t3)
        self.assertEqual(self._seal()["fatigue_defenses"], 1)

    # ── 207: 패배 — 손실 0 · 피로도 +5%p 최대 +30%p · 15분 대기 · 군량 30석 즉시 재도전 ──
    def test_207_defeat_zero_loss_fatigue_cap_and_instant_retry(self):
        self._seed_state(holder="held", territory="형주")
        self._give_discovery("chall")
        # 승률 계산 (기본 20~85% + 피로도, 최대 95%)
        holder = self.get_player("held"); chall = self.get_player("chall")
        c0, b0, f0 = samguk.seal_win_chance(chall, holder, 0)
        self.assertEqual(f0, 0)
        self.assertTrue(20.0 <= b0 <= 85.0)
        for n in range(0, 9):
            c, _b, f = samguk.seal_win_chance(chall, holder, n)
            self.assertEqual(f, min(30, n * 5))
            self.assertLessEqual(c, 95.0)
        # 만전 전투력으로 기본 85% + 피로 30%p → 95% 상한
        strong = self._p("강자", "위(魏)", troops=1000, enhance_level=20, territories={"형주": 10})
        weak = self._p("약자", "촉(蜀)", troops=0, enhance_level=0, territories={})
        c_cap, _b, _f = samguk.seal_win_chance(strong, weak, 6)
        self.assertEqual(c_cap, 95.0)
        c_min, _b2, _f2 = samguk.seal_win_chance(weak, strong, 0)
        self.assertEqual(c_min, 20.0)

        # 패배 시 상대 스냅샷
        def snap(uid):
            p = self.get_player(uid)
            return {k: p[k] for k in ("gold", "enhance_level", "tier", "weapon", "territories", "troops", "food", "iron")}
        held0, chall0 = snap("held"), snap("chall")
        self.rng(0.999)  # 99.9 ≥ 승률 → 패배
        t = self.all_text(self.post("흔적 추적", "chall"))
        self.assertIn("막혔습니다", t)
        self.assertNotIn("옥새", t)
        self.assertNotIn("파괴방지권", t)
        self.assertNotIn("3억", t)
        # 손실 0 (골드·검·영지·병력 전부 그대로)
        self.assertEqual(snap("chall"), chall0, "도전자 손실 0")
        self.assertEqual(snap("held"), held0, "보유자 손실 0")
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "held")
        self.assertEqual(seal["fatigue_defenses"], 1)
        self.assertEqual(seal["discoveries"]["chall"]["retry_after"], self.now + 900)
        self.assertEqual(seal["discoveries"]["chall"]["location_version"], 1, "패배해도 발견은 유지")
        # 보유자에게 1회 조용한 알림 — 스포일러 없음
        self.assertIs(self.get_player("held")["seal_defend_notice"], True)
        t_held = self.all_text(self.post("내정보", "held"))
        self.assertTrue(t_held.startswith("누군가 숨겨 둔 곳을 다녀갔으나 지켜 냈습니다.\n\n"))
        self.assertNotIn("옥새", t_held)
        for spoiler in ("파괴방지권", "3억", "일요일", "결산", "피로", "%p", "10장", "위해", "인장 은닉"):
            self.assertNotIn(spoiler, t_held.split("\n", 1)[0] + "\n" + t_held.split("\n\n", 1)[0], spoiler)
        self.assertIs(self.get_player("held")["seal_defend_notice"], False, "1회 표시 후 소멸")

        # 15분 대기 중 다시 도전 → 거절 (상태 그대로)
        before = self._seal_json()
        t_wait = self.all_text(self.post("흔적 추적", "chall"))
        self.assertIn("아직 흔적이 흐릿합니다", t_wait)
        self.assertIn("15분", t_wait)
        self.assertEqual(self._seal_json(), before)
        # 지도를 다시 열어도 같은 버전이면 남은 15분 대기가 유지된다
        self._edit_player("chall", mystery_maps=1)
        self.post("지도 펼치기", "chall")
        self.assertEqual(self._seal()["discoveries"]["chall"]["retry_after"], self.now + 900)

        # 피로도 상한 6( +30%p )까지 누적
        for expected in range(2, 9):
            self._edit_seal(discoveries={"chall": {"location_version": 1, "revealed_at": self.now, "retry_after": 0}})
            self.rng(0.999)
            self.post("흔적 추적", "chall")
            self.assertEqual(self._seal()["fatigue_defenses"], min(6, expected))
        self.assertEqual(self._seal()["fatigue_defenses"], 6, "피로도 상한 +30%p")

        # 15분 대기 + 군량 30석 → '군량 추적' 즉시 재도전 (군량 차감)
        self._edit_seal(discoveries={"chall": {"location_version": 1, "revealed_at": self.now, "retry_after": self.now + 900}})
        self._edit_player("chall", food=30)
        self.rng(0.999)
        t_inst = self.all_text(self.post("군량 추적", "chall"))
        self.assertNotIn("아직 흔적이", t_inst)
        self.assertIn("막혔습니다", t_inst)
        self.assertEqual(self.get_player("chall")["food"], 0, "군량 30석 소모")
        # 군량이 없으면 즉시 추적 불가 — 상태 그대로
        before = self._seal_json()
        t_lack = self.all_text(self.post("흔적 즉시추적", "chall"))
        self.assertIn("군량이 부족합니다", t_lack)
        self.assertEqual(self._seal_json(), before)

        # 군량 30석 + 승리 → 즉시 추적 성공
        self._edit_player("chall", food=30)
        self.rng(0.0)
        t_win = self.all_text(self.post("흔적 즉시추적", "chall"))
        self.assertTrue(t_win.startswith("옥새를 보유중입니다."))
        self.assertEqual(self.get_player("chall")["food"], 0)
        self.assertEqual(self._seal()["holder_uid"], "chall")

    # ── 208: 승리 — 10% 탈취(최대 1,000만) · 자동 은닉 · 결계 · 최소 문구 ──
    def test_208_win_steals_10pct_capped_and_minimal_notices(self):
        # (a) 1억 미만: 5,000만의 10% = 500만
        self._seed_state(holder="held", territory="형주")
        self._edit_player("held", gold=50_000_000)
        self._edit_player("chall", gold=1_000_000, territories={"남양": 1, "장안": 2})
        self._edit_player("other", mystery_maps=1)
        self.post("지도 펼치기", "other")  # 다른 사람의 낡은 발견도 승리로 삭제되는지 확인
        self._give_discovery("chall")
        def snap(uid):
            p = self.get_player(uid)
            return {k: p[k] for k in ("enhance_level", "tier", "weapon", "territories", "troops")}
        held_snap, chall_snap = snap("held"), snap("chall")
        self.rng(0.0)
        r_win = self.post("흔적 추적", "chall")
        t_win = self.all_text(r_win)
        lines = t_win.split("\n")
        self.assertEqual(lines[0], "옥새를 보유중입니다.")
        self.assertEqual(lines[1], "탈취 골드: 500만 골드")
        self.assertEqual(len(lines), 2, "승리 문구는 이 두 줄만 (다른 스포일러 없음)")
        for spoiler in ("파괴방지권", "3억", "일요일", "결산", "10장", "영지", "은닉", "쿡타임", "피로", "위해"):
            self.assertNotIn(spoiler, t_win, spoiler)
        self.assertEqual(self.get_player("held")["gold"], 45_000_000, "보유자 골드 10% 탈취")
        self.assertEqual(self.get_player("chall")["gold"], 1_000_000 + 5_000_000)
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "chall")
        self.assertIn(seal["territory"], ("남양", "장안"), "새 보유자 영지 중 무작위 자동 은닉")
        self.assertEqual(seal["location_version"], 2)
        self.assertEqual(seal["acquired_at"], self.now)
        self.assertEqual(seal["last_moved_at"], self.now)
        self.assertEqual(seal["fatigue_defenses"], 0, "새 보유자 → 피로도 초기화")
        self.assertEqual(seal["shield_until"], self.now + 600, "10분 결계")
        self.assertEqual(seal["discoveries"], {}, "모든 발견 무효화")
        self.assertEqual(seal["history_count"], 1)
        self.assertEqual(snap("held"), held_snap, "검·영지·병력 손실 0 (골드만)")
        self.assertEqual(snap("chall"), chall_snap, "검·영지·병력 손실 0")
        # 빠진 보유자의 다음 명령 → 1회 비공개 알림
        self.assertEqual(self.get_player("held")["seal_lost_notice"], 5_000_000)
        self.assertIs(self.get_player("held")["seal_initial_notice"], False)
        t_old = self.all_text(self.post("내정보", "held"))
        self.assertTrue(t_old.startswith("옥새를 빼앗겼습니다. (-500만 골드)\n\n"))
        self.assertIsNone(self.get_player("held")["seal_lost_notice"])
        t_old2 = self.all_text(self.post("내정보", "held"))
        self.assertNotIn("옥새", t_old2, "탈취 알림은 1회만")
        # 승리자는 다음 명령에서도 "옥새를 보유중입니다."가 중복되지 않는다
        t_next = self.all_text(self.post("내정보", "chall"))
        self.assertNotIn("옥새", t_next)
        self.assertIs(self.get_player("chall")["seal_initial_notice"], False)
        # 새 보유자의 '옥새' 확인 → 위치까지 최소 문구
        t_st = self.all_text(self.post("옥새", "chall"))
        self.assertEqual(t_st, f"옥새를 보유중입니다.\n위치: {seal['territory']}")
        # 이전 보유자로 돌아가려면 새 지도가 필요
        t_held_try = self.all_text(self.post("흔적 추적", "held"))
        self.assertIn("따라갈 수 있는 지도의 흔적이 없습니다", t_held_try)
        # 승리와 동시에 모든 발견이 지워진다 → 다른 사람의 옛 발견도 따라갈 수 없다
        t_other = self.all_text(self.post("흔적 추적", "other"))
        self.assertIn("따라갈 수 있는 지도의 흔적이 없습니다", t_other)
        # 승리 직후 10분 결계 중에는 새 발견과 함께 도전해도 막힌다
        self._give_discovery("held")
        t_sh = self.all_text(self.post("흔적 추적", "held"))
        self.assertIn("흐릿합니다", t_sh)

        # (b) 1억 이상: 2억 5,000만의 10% = 2,500만 → 상한 1,000만
        os.remove(samguk.SAVE_FILE)
        self._seed_state(holder="held", territory="형주")
        self._edit_player("held", gold=250_000_000)
        self._give_discovery("chall")
        self.rng(0.0)
        t_cap = self.all_text(self.post("옥새 쟁탈", "chall"))
        self.assertIn("탈취 골드: 1,000만 골드", t_cap)
        self.assertEqual(self.get_player("held")["gold"], 240_000_000)
        self.assertEqual(self.get_player("chall")["gold"], 1_000_000 + 10_000_000)
        self.assertEqual(self.get_player("held")["seal_lost_notice"], 10_000_000)

        # (c) 새 보유자가 영지 0곳이면 품안('')에 숨는다
        os.remove(samguk.SAVE_FILE)
        self._seed_state(holder="held", territory="형주")
        self._edit_player("chall", territories={}, gold=0)
        self._give_discovery("chall")
        self.rng(0.0)
        self.post("옥새 쟁탈", "chall")
        self.assertEqual(self._seal()["holder_uid"], "chall")
        self.assertEqual(self._seal()["territory"], "")
        t_st = self.all_text(self.post("옥새", "chall"))
        self.assertEqual(t_st, "옥새를 보유중입니다.")
        self._edit_player("other", mystery_maps=1)
        t_open = self.all_text(self.post("지도 펼치기", "other"))
        self.assertIn("품속", t_open)
        self.assertIn("조조맹덕", t_open)

    # ── 209: 영지쟁탈 — 은닉 영지를 빼앗겨도 소문 없이 재배치 ──
    def test_209_ordinary_war_silently_relocates_hidden_territory(self):
        """[v2.5.0] 전쟁 삭제 후에도 영지쟁탈 승리로 은닉처가 옮겨지면 소문 없이 재배치."""
        self._seed_state(holder="held", territory="형주")  # held: 형주·익주
        self._edit_player("chall", troops=1000, gold=50_000_000, enhance_level=0)
        self._edit_player("held", troops=0, enhance_level=0)
        self.rng(0.0)  # 영지쟁탈 승률 안 → 승리
        t_win = self.all_text(self.post("영지쟁탈 형주", "chall"))
        self.assertIn("영지쟁탈 승리", t_win)
        for bad in ("옥새", "인장", "봉인", "흔적", "낡은 지도"):
            self.assertNotIn(bad, t_win)
        self.assertEqual(self.get_player("chall")["territories"].get("형주"), 2)
        self.assertEqual(self.get_player("held")["territories"], {"익주": 1})
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "held", "보유자는 그대로")
        self.assertEqual(seal["territory"], "익주", "남은 영지로 조용히 이동")
        self.assertEqual(seal["location_version"], 2)
        # 전쟁 계열 명령은 모두 정리 안내
        for cmd in ("전쟁", "전쟁 관우운장 형주", "연습전"):
            self.assertEqual(self.all_text(self.post(cmd, "chall")), samguk.REMOVED_FEATURE_TEXT, cmd)

        # 마지막 영지(은닉처)를 빼앗기면 품안('')으로 — 결과 문구에 누설 없음
        os.remove(samguk.SAVE_FILE)
        self._seed_state(holder="held", territory="형주")
        self._edit_player("held", territories={"형주": 2}, troops=0, enhance_level=0)
        self._edit_player("chall", troops=1000, gold=50_000_000, enhance_level=0)
        self.rng(0.0)
        t_lose = self.all_text(self.post("영지쟁탈 형주", "chall"))
        self.assertIn("영지쟁탈 승리", t_lose)
        for bad in ("옥새", "인장", "봉인", "흔적"):
            self.assertNotIn(bad, t_lose)
        self.assertEqual(self.get_player("held")["territories"], {})
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "held")
        self.assertEqual(seal["territory"], "")
        self.assertEqual(seal["location_version"], 2)
        t_info = self.all_text(self.post("내정보", "held"))
        self.assertNotIn("옥새", t_info)

    # ── 210: 주간 결산 — 영지 초기화보다 먼저 · 정확히 1회 · 보유자 미접속에도 지급 ──
    def test_210_weekly_rollover_reward_once_before_territory_reset(self):
        self._seed_state(holder="held", territory="형주")  # held: 형주·익주, gold 50M, tickets 0
        self._edit_player("held", gold=10_000_000, protect_tickets=2)
        self.assertEqual(self._seal()["last_reward_week"], "2026-W53")

        # 일요일 밤 23:59:59까지는 보상 없음 · 영지 유지
        self.now = self.ts(2027, 1, 3, 23, 59, 59)
        self.assertEqual(samguk.kst_week_key(self.now), "2026-W53")
        self.post("내정보", "chall")
        p = self.get_player("held")
        self.assertEqual(p["gold"], 10_000_000, "일요일 밤까지는 미지급")
        self.assertEqual(p["protect_tickets"], 2)
        self.assertEqual(set(p["territories"]), {"형주", "익주"})

        # 월요일 00:00:01 (2027-W01) — 보유자(held)가 로그인하지 않은 채 다른 플레이어의 요청만으로 결산
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        self.assertEqual(samguk.kst_week_key(self.now), "2027-W01")
        r_chall = self.post("내정보", "chall")
        self.assertNotIn("옥새", self.all_text(r_chall), "남의 결산은 남에게 새지 않는다")
        p = self.get_player("held")
        # [v2.10.0] 주간 영지 개인 순위 1위(영지 2곳) +5억 G + 파방 10장 + 군량 250석이 먼저 가산
        rw = samguk.territory_weekly_rank_reward(1)
        self.assertEqual((rw["gold"], rw["tickets"], rw["food"]), (500_000_000, 10, 250))
        self.assertEqual(p["gold"], 10_000_000 + 300_000_000 + rw["gold"], "3억 골드 + 주간 영지 순위 결산 지급")
        self.assertEqual(p["protect_tickets"], 2 + 10 + rw["tickets"], "파괴방지권 10장 + 주간 영지 순위 1위 10장 지급")
        self.assertIs(p["seal_reward_notice"], True)
        self.assertEqual(p["territories"], {}, "이어서 2027-W01 영지 초기화")
        self.assertEqual(p["territory_week_key"], "2027-W01")
        self.assertEqual(p["week_score"], 0)
        seal = self._seal()
        self.assertEqual(seal["last_reward_week"], "2027-W01")
        self.assertEqual(seal["holder_uid"], "held", "영지 초기화 후에도 보유자는 유지")
        self.assertEqual(seal["territory"], "", "영지가 초기화되어 품안('')으로")
        self.assertEqual(seal["location_version"], 2, "은닉처 변경 → 옛 지도 무효화")

        # 같은 주차 재요청해도 보상은 다시 지급되지 않는다
        self.post("내정보", "other")
        self.assertFalse(samguk.refresh_weeks(samguk.load_db(), self.now))
        p = self.get_player("held")
        self.assertEqual(p["gold"], 310_000_000 + 500_000_000)
        self.assertEqual(p["protect_tickets"], 22)

        # 보유자의 다음 명령 때 1회만 축하 알림 — 그 뒤에는 반복 없음
        t = self.all_text(self.post("내정보", "held"))
        first_line = t.split("\n", 1)[0]
        self.assertEqual(first_line, "👑 옥새를 지켜내어 파괴방지권 10장 + 3억 골드가 지급되었습니다.")
        self.assertIs(self.get_player("held")["seal_reward_notice"], False)
        t2 = self.all_text(self.post("내정보", "held"))
        self.assertNotIn("옥새", t2)
        self.assertNotIn("👑", t2)

        # 결산 알림 뒤 보유자 영지에 다시 은닉 → 가능 (초기화로 품안이 되어 첫 은닉 쿡타임 없음)
        self._edit_player("held", territories={"익주": 1})
        self._edit_seal(last_moved_at=self.now)
        t_hide = self.all_text(self.post("옥새 은닉 익주", "held"))
        self.assertEqual(t_hide.strip(), "[익주]에 두었습니다.")

    # ── 211: v1.3.2 10명 Upstash 스냅샷 — 무손실 마이그레이션 ──
    def test_211_v132_ten_player_upstash_snapshot_migration_zero_loss(self):
        mock_srv = _MockUpstashRedis()
        self.addCleanup(mock_srv.close)
        os.environ["UPSTASH_REDIS_REST_URL"] = mock_srv.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock_srv.token

        snapshot = {}
        for i in range(10):
            p = self._p(
                f"장수{i}", samguk.FACTIONS[i % 3], gold=100_000_000 + i * 7_000_000,
                troops=120 + i * 3, enhance_level=5 + i, tier=2 if i >= 8 else 1,
                territories={"형주": 3, "익주": 2} if i == 4 else ({"남양": 1} if i % 2 == 0 else {}),
            )
            p["food"] = 40 + i
            p["iron"] = 11 + i
            p["dragon_stone"] = 2 + (i % 3)
            p["protect_tickets"] = i % 4
            p["first_destroy_shield"] = (i % 2 == 0)
            p["whetstone_bonus"] = 3.0 if i == 5 else 0.0
            p["week_score"] = 10 * i
            snapshot[f"p{i}"] = p
        mock_srv.data["samguk:db:v1"] = json.dumps(snapshot, ensure_ascii=False)

        self.now = fixed_ts(2026, 12, 28, 15, 0)  # 2026-W53 → 이번 주 보상 없음
        self.post("내정보", "p3")
        stored = json.loads(mock_srv.data["samguk:db:v1"])
        self.assertEqual(samguk.player_count(stored), 10, "10명 전원 보존")
        self.assertIn("imperial_seal", stored)
        seal = stored["imperial_seal"]
        self.assertIn(seal["holder_uid"], snapshot)
        self.assertEqual(seal["last_reward_week"], "2026-W53")
        if seal["territory"]:
            self.assertIn(seal["territory"], snapshot[seal["holder_uid"]]["territories"])
        for uid, old in snapshot.items():
            new = stored[uid]
            for k in ("name", "faction", "troops", "tier", "weapon", "enhance_level",
                      "territories", "protect_tickets",
                      "first_destroy_shield", "whetstone_bonus", "week_score", "created_at"):
                self.assertEqual(new[k], old[k], f"{uid}.{k} 무손실")
            # [v2.5.1] 1회성 정산 보상 — 현철→군량(×2) · 용린석→골드(×1,000만), 환산 후 0(키 보존)
            self.assertEqual(new["gold"], old["gold"] + old["dragon_stone"] * 10_000_000, f"{uid}.gold 정산 증가")
            self.assertEqual(new["food"], old["food"] + old["iron"] * 2, f"{uid}.food 정산 증가")
            self.assertEqual(new["iron"], 0, f"{uid}.iron 환산 후 0")
            self.assertEqual(new["dragon_stone"], 0, f"{uid}.dragon_stone 환산 후 0")
            if uid == "p3":
                self.assertEqual(new["mystery_maps"], 0, f"{uid} 기본값")
                self.assertEqual(new["contest_count"], 0)
                self.assertEqual(new["contest_date"], "")
                self.assertIn("seal_initial_notice", new)
        # /health — players 10 유지 · upstash 정상 · 옥새 누설 0
        h_raw = self.client.get("/health").get_data(as_text=True)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 10)
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertTrue(h["storage_ok"])
        self.assertIsNone(h["storage_error"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertTrue(h["legacy_comp_applied_on_boot"])
        self.assertEqual(h["legacy_comp_players"], 10)
        self.assertEqual(h["legacy_comp_iron"], 155)
        self.assertEqual(h["legacy_comp_food"], 310)
        self.assertEqual(h["legacy_comp_dragon_stone"], 29)
        self.assertEqual(h["legacy_comp_gold"], 290_000_000)
        self.assertEqual(h["legacy_comp_offers_refunded"], 0)
        for bad in ("옥새", "imperial", "seal", "holder"):
            self.assertNotIn(bad, h_raw)
        # 재시작 시뮬레이션 — 같은 보유자 · 10명 그대로
        samguk.reset_storage_state()
        os.remove(samguk.SAVE_FILE)
        db = samguk.load_db()
        self.assertEqual(samguk.player_count(db), 10)
        self.assertEqual(db["imperial_seal"]["holder_uid"], seal["holder_uid"])
        self.assertEqual(db["imperial_seal"]["location_version"], 1)
        self.assertEqual(samguk.ensure_imperial_seal(db, self.now + 60)["holder_uid"], seal["holder_uid"])
        # 랭킹에도 10명만 (옥새 키가 플레이어로 새지 않음)
        t_rank = self.all_text(self.post("랭킹", "p3"))
        self.assertIn("총 10명의 주군", t_rank)


# ══════════════════════════════════════════════════════════════════════
class TestV140TerritoryContest(SamgukTestCase):
    """[v1.4.0] ⚔️ 영지쟁탈 — 점령된 타 주군 영지 1곳 공성 (v1.4.1부터 같은 세력 포함).

    하루 3회 · 참전비 1,000만 G · 최소 병력 10명 · 수비 (Lv-1)×3%p 차감(최종 20~80%) ·
    승리 시 영지 이전(+Lv 유지) + 주간 점수 +20 + 1시간 보호 · 패배 시 참전비만 소모.
    옥새가 숨은 영지를 빼앗겨도 절대 누설 없이 조용히 재배치.
    """

    def setUp(self):
        super().setUp()
        self.now = fixed_ts(2026, 12, 28, 15, 0)

    def _p(self, name, faction, gold=10_000_000, troops=100, territories=None,
           enhance_level=0, tier=1, weapon="청룡언월도"):
        return TestV140ImperialSeal._p(self, name, faction, gold=gold, troops=troops,
                                      territories=territories, enhance_level=enhance_level,
                                      tier=tier, weapon=weapon)

    def _seed(self):
        self.now = fixed_ts(2026, 12, 28, 15, 0)
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "att": self._p("조조맹덕", "위(魏)", gold=200_000_000, troops=300, territories={"수춘": 1}, enhance_level=10),
                "def": self._p("관우운장", "촉(蜀)", gold=40_000_000, troops=20, territories={"형주": 5, "익주": 1}, enhance_level=0),
                "ally": self._p("장료문원", "위(魏)", gold=30_000_000, troops=100, territories={"남양": 3}),
                "other": self._p("손권중모", "오(吳)", gold=60_000_000, troops=400, territories={"장안": 2}, enhance_level=10),
            }, f, ensure_ascii=False)
        self.post("내정보", "att")
        # 옥새를 확정적으로 def/형주에 두고 전 플레이어 통지 초기화
        def _mut(db):
            db["imperial_seal"].update({
                "holder_uid": "def", "territory": "형주", "location_version": 1,
                "acquired_at": self.now, "last_moved_at": self.now, "fatigue_defenses": 0,
                "shield_until": 0, "last_reward_week": "2026-W53", "history_count": 0, "discoveries": {},
            })
            for p in samguk.player_values(db):
                p["seal_initial_notice"] = False
                p["seal_reward_notice"] = False
                p["seal_lost_notice"] = None
                p["seal_defend_notice"] = False
        self.edit_db(_mut)

    def _seal(self):
        return self.load_save()["imperial_seal"]

    def _player(self, uid):
        return self.load_save()[uid]

    # ── 220: 목록 · 별칭 · 유효 대상 거절 ──
    def test_220_list_aliases_and_target_validation(self):
        self._seed()
        t = self.all_text(self.post("영지쟁탈", "att"))
        self.assertIn("영지쟁탈", t)
        self.assertIn("형주(일반영지) +5강 — 관우운장[촉(蜀)]", t)
        self.assertIn("장안(일반영지) +2강 — 손권중모[오(吳)]", t)
        self.assertIn("5/5회", t)
        self.assertIn("상금 2,000만 골드", t, "[v2.10.0] 영지쟁탈 승리 상금 2,000만 G 안내")
        self.assertIn("1,000만 골드", t)
        self.assertIn("10명", t)
        self.assertIn("영지쟁탈 — 점령된 영지 공성 (같은 세력 포함)", t)
        self.assertIn("남양(일반영지) +3강 — 장료문원[위(魏)]", t, "[v1.4.1] 같은 세력(위) 영지도 목록에 포함")
        self.assertNotIn("수춘", t, "본인 영지는 목록에서 제외")
        m_ex = re.search(r"명령 예: '영지쟁탈 ([^']+)'", t)
        self.assertIsNotNone(m_ex, "예시 명령이 표시되어야 한다")
        self.assertNotEqual(m_ex.group(1), "수춘", "예시 명령은 본인 영지가 아닌 영지")
        for alias in ("/영지쟁탈", "영지 쟁탈", "쟁탈"):
            ta = self.all_text(self.post(alias, "att"))
            self.assertIn("형주(일반영지) +5강", ta, alias)
        for alias in ("공성",):
            ta = self.all_text(self.post(alias, "att"))
            self.assertIn("영지쟁탈 — 점령된 영지 공성 (같은 세력 포함)", ta, alias)

        gold0 = self._player("att")["gold"]
        # 본인 영지 — 거절
        t_own = self.all_text(self.post("영지쟁탈 수춘", "att"))
        self.assertIn("이미 주군의 영지", t_own)
        # 무주지 — 영지점령으로 안내
        t_free = self.all_text(self.post("영지쟁탈 무릉산", "att"))
        self.assertIn("무주지", t_free)
        self.assertIn("영지점령 무릉산", t_free)
        # 없는 영지
        t_bad = self.all_text(self.post("영지쟁탈 아무데도", "att"))
        self.assertIn("이라는 영지는 없습니다", t_bad)
        p = self._player("att")
        self.assertEqual(p["gold"], gold0, "거절된 시도는 참전비를 차감하지 않는다")
        self.assertEqual(p["contest_count"], 0)

        # 영지목록 퀵리플라이에 영지쟁탈 추가
        r_list = self.post("영지목록", "att")
        self.assertIn("영지쟁탈", [q["label"] for q in r_list["template"].get("quickReplies", [])])
        # [v2.5.0] 전쟁은 삭제 — 영지쟁탈이 유일한 영지 PvP 공성 명령, 기존 상수는 보존
        t_war = self.all_text(self.post("전쟁", "att"))
        self.assertEqual(t_war, samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(samguk.WAR_MAX_PER_WINDOW, 3)
        self.assertEqual(samguk.WAR_WIN_GOLD, 100_000_000)

    # ── 221: 입장 조건(병력·참전비) · 하루 5회 · 자정 초기화 ──
    def test_221_requirements_daily_limit_and_midnight_reset(self):
        self._seed()
        # 병력 9명 — 거절 (참전비 차감 없음)
        self.set_player("att", troops=9, gold=50_000_000, contest_date="", contest_count=0)
        t = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("병력이 부족합니다", t)
        self.assertEqual(self._player("att")["gold"], 50_000_000)
        self.assertEqual(self._player("att")["contest_count"], 0)
        # 참전비 1,000만 미만 — 거절
        self.set_player("att", troops=10, gold=9_999_999)
        t = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("참전비가 부족합니다", t)
        self.assertEqual(self._player("att")["gold"], 9_999_999)
        self.assertEqual(self._player("att")["contest_count"], 0)
        # 최소 병력 10명 이상이고 참전비 1,000만 이상이면 시도 가능 (병력은 소모하지 않는다)
        self.set_player("att", troops=10, gold=100_000_000)
        self.assertEqual(samguk.CONTEST_ENTRY_COST, 10_000_000)
        self.assertEqual(samguk.CONTEST_MIN_TROOPS, 10)
        self.assertEqual(samguk.DAILY_CONTEST_LIMIT, 5)
        self.rng(0.999)  # 패배 고정
        for i in range(1, 6):
            t = self.all_text(self.post("영지쟁탈 형주", "att"))
            self.assertIn("영지쟁탈 패배", t)
            p = self._player("att")
            self.assertEqual(p["contest_count"], i)
            self.assertEqual(p["gold"], 100_000_000 - i * 10_000_000)
            self.assertEqual(p["contest_date"], "2026-12-28")
            self.assertEqual(p["troops"], 10, "병력은 소모되지 않는다")
        # 6번째 — 오늘 5회 모두 소진, 골드 변화 없음
        t4 = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("5회를 모두", t4)
        self.assertEqual(self._player("att")["gold"], 50_000_000)
        self.assertEqual(self._player("att")["contest_count"], 5)
        # 자정(KST)이 지나면 다시 5회
        self.now = self.ts(2026, 12, 29, 0, 0, 1)
        t5 = self.all_text(self.post("공성 형주", "att"))
        self.assertIn("영지쟁탈 패배", t5)
        p = self._player("att")
        self.assertEqual(p["contest_date"], "2026-12-29")
        self.assertEqual(p["contest_count"], 1, "KST 자정 리셋")
        self.assertEqual(p["gold"], 40_000_000)

    # ── 222: 승리 — 영지 이전(+Lv 유지) · 1시간 보호 · 주간 점수 +20 · 옥새 조용한 재배치 ──
    def test_222_win_transfers_territory_shield_score_and_silent_seal_relocation(self):
        self._seed()  # 옥새: def/형주 version 1
        self.set_player("att", troops=500, enhance_level=10, gold=100_000_000, week_score=0)
        self.set_player("def", troops=10, enhance_level=0)
        self.rng(0.0)
        t = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("영지쟁탈 승리", t)
        self.assertIn("형주", t)
        for bad in ("옥새", "인장", "봉인", "흔적"):
            self.assertNotIn(bad, t, "영지쟁탈 결과에 옥새 누설 금지")
        att, deff = self._player("att"), self._player("def")
        self.assertEqual(att["territories"].get("형주"), 5, "+Lv 유지")
        self.assertNotIn("형주", deff["territories"])
        self.assertEqual(deff["territories"], {"익주": 1})
        self.assertEqual(att["gold"], 100_000_000 + 10_000_000, "[v2.10.0] 참전비 1,000만 차감 + 승리 상금 2,000만 = 순익 +1,000만")
        self.assertEqual(att["contest_count"], 1)
        self.assertEqual(att["week_score"], 20, "주간 3국 점수 +20")
        self.assertEqual(deff["gold"], 40_000_000, "수비자 골드 손실 없음")
        self.assertEqual(deff["troops"], 10)
        assert len(att["territories"]) == 2
        # 1시간 재쟁탈 보호 저장
        self.assertEqual(self.load_save()["territory_shields"]["형주"], self.now + 3600)
        # ★ 옥새: def/형주 → 소문 없이 def의 남은 영지 익주로 조용히 이동 · 버전 +1
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "def", "보유자는 그대로")
        self.assertEqual(seal["territory"], "익주")
        self.assertNotEqual(seal["territory"], "형주")
        self.assertEqual(seal["location_version"], 2, "옛 지도 무효화")
        # 1시간 보호 중에는 다른 주군도, 방금 이긴 att도 다시 쟁탈 불가
        self.set_player("other", troops=1000, enhance_level=10, gold=100_000_000)
        self.rng(0.0)
        gold0 = self._player("other")["gold"]
        tb = self.all_text(self.post("영지쟁탈 형주", "other"))
        self.assertIn("쟁탈할 수 없습니다", tb)
        self.assertIn("1시간", tb)
        self.assertEqual(self._player("other")["gold"], gold0)
        # 방금 빼앗은 att는 이제 자기 영지
        ta = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("이미 주군의 영지", ta)
        # 정확히 1시간 후에는 다시 쟁탈 가능
        self.now += 3600
        self.assertEqual(self._player("other")["contest_count"], 0)
        self.set_player("att", troops=10, enhance_level=0)
        self.rng(0.999)
        t_after = self.all_text(self.post("영지쟁탈 형주", "other"))
        self.assertNotIn("쟁탈할 수 없습니다", t_after)
        self.assertIn("영지쟁탈", t_after)

    # ── 223: 패배 — 참전비만 소모 · 보강(+Lv)이 승률을 낮춘다 · 승률 20~80% ──
    def test_223_lose_only_entry_cost_and_fortification_win_chance(self):
        # 승률 계산식 직접 검증
        a = self._p("공격자", "위(魏)", troops=100, enhance_level=5, territories={})
        d = self._p("수비자", "촉(蜀)", troops=100, enhance_level=5, territories={"형주": 1})
        c1, b1, f1 = samguk.territory_contest_chance(a, d, 1)
        c5, b5, f5 = samguk.territory_contest_chance(a, d, 5)
        c10, b10, f10 = samguk.territory_contest_chance(a, d, 10)
        self.assertEqual(f1, 0.0)
        self.assertEqual(f5, 12.0)   # (5-1)*3
        self.assertEqual(f10, 27.0)  # (10-1)*3
        self.assertGreater(c1, c5)
        self.assertGreater(c5, c10)
        self.assertTrue(25.0 <= b1 <= 85.0)
        for lv in range(1, 11):
            c, b, f = samguk.territory_contest_chance(a, d, lv)
            self.assertTrue(20.0 <= c <= 80.0, f"lv{lv} 최종 승률 20~80%")
            self.assertTrue(25.0 <= b <= 85.0)
            self.assertEqual(f, 3.0 * (lv - 1))
            self.assertAlmostEqual(c, max(20.0, min(80.0, b - f)), places=9)
        # 전투력 차가 커도 기본은 25~85%로 클램프
        strong = self._p("강자", "위(魏)", troops=1000, enhance_level=20, territories={"형주": 10})
        weak = self._p("약자", "촉(蜀)", troops=0, enhance_level=0, territories={})
        c_hi, b_hi, _ = samguk.territory_contest_chance(strong, weak, 1)
        self.assertEqual(b_hi, 85.0)
        self.assertEqual(c_hi, 80.0, "최종 80% 상한")
        c_lo, b_lo, _ = samguk.territory_contest_chance(weak, strong, 10)
        self.assertEqual(b_lo, 25.0)
        self.assertEqual(c_lo, 20.0, "최종 20% 하한")

        # 실제 패배 시나리오 — 참전비 1,000만만 소모, 검·영지·병력 손실 0
        self._seed()
        self.set_player("att", gold=100_000_000, troops=50, enhance_level=12, tier=2, territories={"수춘": 4})
        def snap(p):
            return {k: p[k] for k in ("enhance_level", "tier", "weapon", "territories", "troops", "food", "iron")}
        def0 = snap(self._player("def"))
        self.rng(0.999)
        t = self.all_text(self.post("영지쟁탈 형주", "att"))
        self.assertIn("영지쟁탈 패배", t)
        self.assertIn("검·영지·병력 손실 없음", t)
        for bad in ("옥새", "인장", "봉인", "흔적"):
            self.assertNotIn(bad, t)
        att = self._player("att")
        self.assertEqual(att["gold"], 90_000_000, "참전비 1,000만만 차감")
        self.assertEqual(att["enhance_level"], 12, "검 파괴 없음")
        self.assertEqual(att["tier"], 2)
        self.assertEqual(att["weapon"], "청룡언월도")
        self.assertEqual(att["territories"], {"수춘": 4}, "영지 상실 없음")
        self.assertEqual(att["troops"], 50, "병력 손실 없음")
        self.assertEqual(snap(self._player("def")), def0, "수비자 변화 없음")
        self.assertEqual(att["contest_count"], 1)
        # 승률 안내 문구에 보강 차감(%p)과 승률이 표시된다
        self.assertIn("보정", t)
        self.assertIn("%", t)

    # ── 224: 라우팅 — 새 쟁탈/인장 쟁탈은 비밀 핸들러, 영지쟁탈 <영지>는 영지쟁탈 핸들러 ──
    def test_224_routing_seal_vs_contest(self):
        self._seed()
        self.set_player("att", gold=100_000_000, troops=50, contest_date="", contest_count=0)
        # 옥새/인장 쟁탈 · 흔적 추적 → 비밀 핸들러 (발견 없음 → ‘흔적 없음’ 문구, 영지쟁탈 아님)
        for cmd in ("옥새 쟁탈", "인장 쟁탈", "흔적 추적", "추적 도전"):
            t = self.all_text(self.post(cmd, "att"))
            self.assertIn("따라갈 수 있는 지도의 흔적이 없습니다", t, cmd)
            self.assertNotIn("영지쟁탈", t, cmd)
        self.assertEqual(self._player("att")["gold"], 100_000_000, "비밀 핸들러는 참전비를 건드리지 않는다")
        self.assertEqual(self._player("att")["contest_count"], 0)
        # 영지쟁탈 형주 / 쟁탈 형주 / 공성 형주 → 영지쟁탈 핸들러
        self.rng(0.999)
        for alias in ("영지쟁탈 형주", "/영지쟁탈 형주", "영지 쟁탈 형주", "쟁탈 형주", "공성 형주"):
            ta = self.all_text(self.post(alias, "att"))
            self.assertIn("영지쟁탈", ta, alias)
            self.assertNotIn("지도의 흔적", ta, alias)
        self.assertEqual(self._player("att")["contest_count"], 5, "[v2.10.0] 별칭 5회 모두 성공(하루 5회)")
        # 전투력이 반영된 승률이 20~80% 리얼하게 계산되는지: 같은 전투력끼리 기본 50%
        a = self._p("공", "위(魏)", troops=100, enhance_level=5, territories={})
        d = self._p("수", "촉(蜀)", troops=100, enhance_level=5, territories={})
        c, b, f = samguk.territory_contest_chance(a, d, 1)
        self.assertAlmostEqual(b, 50.0, places=6)
        self.assertEqual(c, 50.0)
        self.assertEqual(f, 0.0)


# ══════════════════════════════════════════════════════════════════════
class TestV141SameFactionContest(SamgukTestCase):
    """[v1.4.1] ⚔️ 영지쟁탈 — 같은 세력(위·촉·오) 주군의 영지도 쟁탈 가능 (본인 영지만 불가).

    목록: 같은 세력 영지 포함 · 본인 영지 제외.
    승리: 영지 이전(+Lv 유지) + 주간 점수 +20 + 1시간 보호 + 옥새 소문 없는 재배치.
    패배: 참전비 1,000만 G만 소모. 하루 3회·참전비·병력 10명·승률 클램프 등 다른 수치·규칙은 v1.4.0과 동일.
    """

    def setUp(self):
        super().setUp()
        self.now = fixed_ts(2026, 12, 28, 15, 0)

    def _p(self, name, faction, gold=10_000_000, troops=100, territories=None,
           enhance_level=0, tier=1, weapon="청룡언월도"):
        return TestV140ImperialSeal._p(self, name, faction, gold=gold, troops=troops,
                                      territories=territories, enhance_level=enhance_level,
                                      tier=tier, weapon=weapon)

    def _seed(self):
        self.now = fixed_ts(2026, 12, 28, 15, 0)
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "att": self._p("조조맹덕", "위(魏)", gold=200_000_000, troops=300, territories={"수춘": 1}, enhance_level=10),
                "ally": self._p("장료문원", "위(魏)", gold=30_000_000, troops=20, territories={"남양": 4, "여남": 1}),
                "other": self._p("손권중모", "오(吳)", gold=60_000_000, troops=400, territories={"장안": 2}, enhance_level=10),
            }, f, ensure_ascii=False)
        self.post("내정보", "att")
        # 옥새를 확정적으로 ally/남양에 두고 전 플레이어 통지 초기화
        def _mut(db):
            db["imperial_seal"].update({
                "holder_uid": "ally", "territory": "남양", "location_version": 1,
                "acquired_at": self.now, "last_moved_at": self.now, "fatigue_defenses": 0,
                "shield_until": 0, "last_reward_week": "2026-W53", "history_count": 0, "discoveries": {},
            })
            for p in samguk.player_values(db):
                p["seal_initial_notice"] = False
                p["seal_reward_notice"] = False
                p["seal_lost_notice"] = None
                p["seal_defend_notice"] = False
        self.edit_db(_mut)

    def _seal(self):
        return self.load_save()["imperial_seal"]

    def _player(self, uid):
        return self.load_save()[uid]

    # ── 225: 같은 세력 영지는 목록에, 본인 영지는 목록에서 제외 · 빈 목록 문구 ──
    def test_225_same_faction_listed_own_excluded_and_empty_message(self):
        self._seed()
        # 위(魏) 조조맹덕(att) — 같은 세력 위(魏) 장료문원(ally)의 남양·여남, 오(吳) 손권중모(other)의 장안이 보인다
        t = self.all_text(self.post("영지쟁탈", "att"))
        self.assertIn("영지쟁탈 — 점령된 영지 공성 (같은 세력 포함)", t)
        self.assertIn("남양(일반영지) +4강 — 장료문원[위(魏)]", t, "같은 세력 영지가 목록에 표시")
        self.assertIn("여남(일반영지) +1강 — 장료문원[위(魏)]", t)
        self.assertIn("장안(일반영지) +2강 — 손권중모[오(吳)]", t)
        self.assertNotIn("수춘", t, "본인 영지는 목록에서 제외")
        m_ex = re.search(r"명령 예: '영지쟁탈 ([^']+)'", t)
        self.assertIsNotNone(m_ex)
        self.assertNotEqual(m_ex.group(1), "수춘", "예시 명령은 본인 영지가 아닌 영지")
        self.assertNotIn("같은 세력은 쟁탈할 수 없습니다", t)
        # 반대 방향 — ally(위)가 보면 att(위)의 수춘은 보이고 본인 영지 남양·여남은 안 보인다
        ta = self.all_text(self.post("영지쟁탈", "ally"))
        self.assertIn("수춘(일반영지) +1강 — 조조맹덕[위(魏)]", ta)
        self.assertIn("장안(일반영지) +2강 — 손권중모[오(吳)]", ta)
        self.assertNotIn("남양", ta, "본인 영지는 목록에서 제외")
        self.assertNotIn("여남", ta, "본인 영지는 목록에서 제외")

        # 다른 주군의 영지가 하나도 없으면(본인 영지만 있으면) 빈 목록 안내
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({"solo": self._p("독주", "촉(蜀)", territories={"수춘": 1})}, f, ensure_ascii=False)
        t_empty = self.all_text(self.post("영지쟁탈", "solo"))
        self.assertIn("지금은 쟁탈할 수 있는 다른 주군의 영지가 없습니다", t_empty)
        self.assertNotIn("적국 점령 영지", t_empty)

    # ── 226: 같은 세력 공성 승리 — +Lv 유지 이전 · 1시간 보호 · 주간 +20 · 옥새 조용한 재배치 ──
    def test_226_same_faction_win_transfers_shield_score_and_silent_seal_relocation(self):
        self._seed()  # 옥새: ally/남양 version 1
        self.set_player("att", troops=500, enhance_level=10, gold=100_000_000, week_score=0)
        self.set_player("ally", troops=10, enhance_level=0)
        self.rng(0.0)  # 승리 고정
        t = self.all_text(self.post("영지쟁탈 남양", "att"))
        self.assertIn("영지쟁탈 승리", t)
        self.assertIn("남양", t)
        self.assertIn("장료문원[위(魏)]", t, "같은 세력 상대 승리 문구")
        self.assertNotIn("같은 세력은 쟁탈할 수 없습니다", t)
        for bad in ("옥새", "인장", "봉인", "흔적"):
            self.assertNotIn(bad, t, "영지쟁탈 결과에 옥새 누설 금지")
        att, ally = self._player("att"), self._player("ally")
        self.assertEqual(att["territories"], {"수춘": 1, "남양": 4}, "같은 세력 영지 획득 · +Lv(4강) 유지")
        self.assertEqual(ally["territories"], {"여남": 1}, "수비자 영지 이전")
        self.assertEqual(att["gold"], 100_000_000 + 10_000_000, "[v2.10.0] 참전비 1,000만 차감 + 승리 상금 2,000만 = 순익 +1,000만")
        self.assertEqual(att["contest_count"], 1)
        self.assertEqual(att["week_score"], 20, "주간 3국 점수 +20")
        self.assertEqual(ally["gold"], 30_000_000, "수비자 골드 손실 없음")
        self.assertEqual(ally["troops"], 10, "수비자 병력 손실 없음")
        self.assertEqual(self.load_save()["territory_shields"]["남양"], self.now + 3600, "1시간 재쟁탈 보호")
        # ★ 옥새: ally/남양 → 소문 없이 ally의 남은 영지 여남으로 조용히 이동 · 버전 +1
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "ally", "보유자는 그대로")
        self.assertEqual(seal["territory"], "여남")
        self.assertEqual(seal["location_version"], 2, "옛 지도 무효화")
        # 방금 빼앗은 주인(att)은 이제 자기 영지 — 거절
        gold0 = att["gold"]
        t_own = self.all_text(self.post("영지쟁탈 남양", "att"))
        self.assertIn("이미 주군의 영지", t_own)
        self.assertEqual(self._player("att")["gold"], gold0)
        # ally는 아직 여남을 보유 → 본인 영지 공성 거절
        t_own2 = self.all_text(self.post("영지쟁탈 여남", "ally"))
        self.assertIn("이미 주군의 영지", t_own2)
        # 1시간 보호 중에는 같은 세력(ally)도 남양을 다시 쟁탈할 수 없다
        self.set_player("ally", gold=100_000_000, troops=100)
        self.rng(0.0)
        t_sh = self.all_text(self.post("영지쟁탈 남양", "ally"))
        self.assertIn("쟁탈할 수 없습니다", t_sh)
        self.assertIn("1시간", t_sh)
        self.assertEqual(self._player("ally")["gold"], 100_000_000, "보호 중 거절은 참전비 미차감")
        self.assertEqual(self._player("ally")["contest_count"], 0)

    # ── 227: 같은 세력 공성 패배 — 참전비만 소모 · 옥새 재배치 없음 ──
    def test_227_same_faction_lose_only_entry_cost(self):
        self._seed()
        self.set_player("att", gold=100_000_000, troops=50, enhance_level=12, tier=2, territories={"수춘": 4})

        def snap(p):
            return {k: p[k] for k in ("enhance_level", "tier", "weapon", "territories", "troops", "food", "iron")}

        ally0 = snap(self._player("ally"))
        self.rng(0.999)  # 패배 고정
        t = self.all_text(self.post("영지쟁탈 남양", "att"))
        self.assertIn("영지쟁탈 패배", t)
        self.assertIn("남양", t)
        self.assertIn("장료문원[위(魏)]", t)
        self.assertIn("검·영지·병력 손실 없음", t)
        for bad in ("옥새", "인장", "봉인", "흔적"):
            self.assertNotIn(bad, t)
        att = self._player("att")
        self.assertEqual(att["gold"], 90_000_000, "참전비 1,000만만 차감")
        self.assertEqual(att["enhance_level"], 12, "검 파괴 없음")
        self.assertEqual(att["tier"], 2)
        self.assertEqual(att["weapon"], "청룡언월도")
        self.assertEqual(att["territories"], {"수춘": 4}, "보유 영지 상실 없음")
        self.assertEqual(att["troops"], 50, "병력 손실 없음")
        self.assertEqual(att["contest_count"], 1)
        self.assertEqual(snap(self._player("ally")), ally0, "수비자 변화 없음")
        # 패배 시에는 영지가 그대로라 옥새도 그대로(남양 · version 1)
        seal = self._seal()
        self.assertEqual(seal["holder_uid"], "ally")
        self.assertEqual(seal["territory"], "남양")
        self.assertEqual(seal["location_version"], 1)
        self.assertNotIn("남양", self.load_save().get("territory_shields", {}), "패배 시 보호 시간 없음")
        # 승률 안내 문구에 수비 보강 차감(%p)과 승률이 표시된다
        self.assertIn("보정", t)
        self.assertIn("%", t)

    # ── 228: 본인 영지 거절 · 같은 세력 공성도 하루 5회 제한 · 별칭 라우팅 ──
    def test_228_own_territory_rejected_and_daily_limit_applies_to_same_faction(self):
        self._seed()
        self.set_player("att", gold=100_000_000, troops=20)
        # 본인 영지 — 거절 (참전비 미차감)
        t_own = self.all_text(self.post("영지쟁탈 수춘", "att"))
        self.assertIn("이미 주군의 영지", t_own)
        self.assertEqual(self._player("att")["gold"], 100_000_000)
        self.assertEqual(self._player("att")["contest_count"], 0)
        self.rng(0.999)  # 패배 고정
        # 같은 세력(남양) 상대로 5회 — 쟁탈·공성 별칭 모두 같은 핸들러
        for i, cmd in enumerate(("영지쟁탈 남양", "쟁탈 남양", "공성 남양", "영지쟁탈 남양", "공성 남양"), 1):
            t = self.all_text(self.post(cmd, "att"))
            self.assertIn("영지쟁탈 패배", t, cmd)
            p = self._player("att")
            self.assertEqual(p["contest_count"], i, cmd)
            self.assertEqual(p["gold"], 100_000_000 - i * 10_000_000, cmd)
        # 6번째 — 하루 5회 소진, 같은 세력 상대도 거절 · 골드 변화 없음
        t4 = self.all_text(self.post("영지쟁탈 남양", "att"))
        self.assertIn("5회를 모두", t4)
        self.assertEqual(self._player("att")["gold"], 50_000_000)
        self.assertEqual(self._player("att")["contest_count"], 5)
        # 자정(KST)이 지나면 같은 세력 상대도 다시 5회 가능
        self.now = self.ts(2026, 12, 29, 0, 0, 1)
        t5 = self.all_text(self.post("영지쟁탈 남양", "att"))
        self.assertIn("영지쟁탈 패배", t5)
        p = self._player("att")
        self.assertEqual(p["contest_date"], "2026-12-29")
        self.assertEqual(p["contest_count"], 1, "KST 자정 리셋")
        self.assertEqual(p["gold"], 40_000_000)
        # 같은 세력 간 쟁탈 성공/실패 문구 어디에도 '같은 세력 불가' 문구는 없다
        for cmd in ("영지쟁탈", "영지쟁탈 남양"):
            self.assertNotIn("같은 세력은 쟁탈할 수 없습니다", self.all_text(self.post(cmd, "att")))


class TestV150TradePost(SamgukTestCase):
    """[v1.5.0] 🏪 웹 거래소(/거래소) — 군령 인증 · 5종 양방향 1:1 거래 · 할인 0~10% · 에스크로 · 24시간 만료 · 1회 알림.

    - '군령 <비밀번호>'(4~20자·공백 불가) PBKDF2-HMAC-SHA256(120,000회) + 16B 소금 해시만 저장, 평문 절대 미저장
    - '거래소' 안내 · /거래소 로그인(서명 쿠키) · 실패 8회 후 429 · CSRF 거부 · 비밀번호 변경 시 기존 세션 무효
    - 5조건 × 양방향(10조합) 에스크로 차감·정확한 자산 이전 · 판매자 0~10% 할인(양쪽 역할) · 물물교환 할인 무시
    - 거절·취소·24시간 만료 시 전액 반환 · 수락 자산 부족 시 대기 유지(부분 변경 없음) · 자기거래/5건 한도
    - 알림은 다음 카카오톡 명령 때 1회만 표시 후 즉시 삭제 · /거래소·/지도·/health 에 비밀 누설 0
    """

    PATH = "/%EA%B1%B0%EB%9E%98%EC%86%8C"  # '/거래소' 의 퍼센트 인코딩

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        self.now = fixed_ts(2026, 12, 29, 16, 0)

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _client(self):
        return samguk.app.test_client()

    def _webhook(self, text, uid, client=None):
        r = (client or self.client).post(
            "/webhook",
            json={"userRequest": {"utterance": text, "user": {"id": uid}}},
            headers=BASE_HEADERS,
        )
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assert_skill_format(data)
        return self.all_text(data)

    def _db(self):
        return self.load_save()

    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _seed(self, pw_a="pw-aaaa", pw_b="pw-bbbb"):
        """u1(가)·u2(나) 생성 + 군령 설정 + 넉넉한 자산."""
        self.post("군령 " + pw_a, "u1")
        self.post("군령 " + pw_b, "u2")
        rich = dict(gold=100_000_000, dragon_stone=10, iron=50, food=100, protect_tickets=5)
        self._set("u1", **rich)
        self._set("u2", **rich)
        db = self._db()
        return db["u1"]["name"], db["u2"]["name"]

    def _login(self, client, name, pw):
        return client.post(self.PATH + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)

    def _dashboard(self, client, query=""):
        r = client.get(self.PATH + query, headers=BASE_HEADERS)
        return r.status_code, r.get_data(as_text=True)

    def _csrf(self, client):
        _status, html_text = self._dashboard(client)
        m = re.search(r'name="csrf" value="([0-9a-f]{32})"', html_text)
        self.assertIsNotNone(m, "로그인된 대시보드에 CSRF 토큰이 있어야 함")
        return m.group(1)

    def _login_ok(self, pw_a="pw-aaaa", pw_b="pw-bbbb"):
        """u1·u2 생성 후 각자 로그인한 클라이언트 반환: (ca, cb, na, nb, csrf_a, csrf_b)."""
        na, nb = self._seed(pw_a, pw_b)
        ca, cb = self._client(), self._client()
        ra = self._login(ca, na, pw_a)
        rb = self._login(cb, nb, pw_b)
        self.assertEqual(ra.status_code, 302, "u1 로그인 성공")
        self.assertEqual(rb.status_code, 302, "u2 로그인 성공")
        return ca, cb, na, nb, self._csrf(ca), self._csrf(cb)

    def _form_offer(self, client, csrf, to_name, cond_id, direction="sell", discount="0"):
        return client.post(
            self.PATH + "/offer",
            data={
                "csrf": csrf,
                "to_name": to_name,
                "cond_id": str(cond_id),
                "direction": direction,
                "discount_pct": str(discount),
            },
            headers=BASE_HEADERS,
        )

    def _form_action(self, client, csrf, action, offer_id, discount=None):
        data = {"csrf": csrf, "offer_id": offer_id}
        if discount is not None:
            data["discount_pct"] = str(discount)
        return client.post(self.PATH + "/" + action, data=data, headers=BASE_HEADERS)

    def _pending(self, uid=None):
        return [
            o for o in self._db().get("trade_offers", [])
            if o.get("status") == "pending" and (uid is None or o.get("from_uid") == uid)
        ]

    def _offer_direct(self, from_uid, cond_id, direction, to_name, discount="0", now=None):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok, code, offer = samguk.create_trade_offer(
                db, from_uid, cond_id, direction, to_name, discount, self.now if now is None else now
            )
            samguk.save_db(db)
        return ok, code, (dict(offer) if offer else None)

    # ── 300: 군령 설정 · 상태 · 변경 · 검증(길이/공백) · 평문 미저장 ────────────
    def test_300_gunryeong_set_status_change_validation_and_no_plaintext(self):
        self.post("내정보", "u1")  # 플레이어 생성
        name = self._db()["u1"]["name"]
        # 미등록 상태
        t0 = self.all_text(self.post("군령", "u1"))
        self.assertIn("아직 등록되지 않았습니다", t0)
        self.assertIn(name, t0)
        self.assertIn("https://samguk-bot-1.onrender.com/거래소", t0)
        self.assertIn("군령 <비밀번호>", t0)
        self.assertEqual(self._db()["u1"]["gunryeong_hash"], "")
        self.assertEqual(self._db()["u1"]["gunryeong_salt"], "")
        # 길이 부족 / 초과 / 공백 포함 → 거절
        for bad in ("군령 abc", "군령 " + "a" * 21, "군령 ab cd"):
            t = self.all_text(self.post(bad, "u1"))
            self.assertIn("⚠️", t, bad)
            self.assertIn(name, t)
            self.assertEqual(self._db()["u1"]["gunryeong_hash"], "", f"{bad}: 해시 미변경")
        self.assertIn("공백", self.all_text(self.post("군령 ab cd", "u1")))
        self.assertIn("4~20자", self.all_text(self.post("군령 abc", "u1")))
        # 정상 설정 (4자 경계 · 20자 경계)
        pw = "Seongju-2026!"
        t = self.all_text(self.post("군령 " + pw, "u1"))
        self.assertIn("군령 설정 완료", t)
        self.assertIn(name, t)
        self.assertIn("https://samguk-bot-1.onrender.com/거래소", t)
        self.assertNotIn(pw, t, "응답에 평문 비밀번호가 절대 나오면 안 됨")
        p = self._db()["u1"]
        self.assertEqual(len(p["gunryeong_salt"]), 32, "16바이트 랜덤 소금 hex(32자)")
        self.assertEqual(len(p["gunryeong_hash"]), 64, "PBKDF2-SHA256 해시 hex(64자)")
        expected_hash = hashlib.pbkdf2_hmac(
            "sha256", pw.encode("utf-8"), bytes.fromhex(p["gunryeong_salt"]), 120_000
        ).hex()
        self.assertEqual(p["gunryeong_hash"], expected_hash, "PBKDF2-HMAC-SHA256 120,000회")
        self.assertNotIn(pw, json.dumps(self._db(), ensure_ascii=False), "DB 어디에도 평문 비밀번호 금지")
        # 상태 표시
        t1 = self.all_text(self.post("군령", "u1"))
        self.assertIn("등록됨", t1)
        self.assertNotIn(pw, t1)
        # 변경 (별칭 '군령설정') — 소금·해시 모두 새로
        pw2 = "a" * 20  # 20자 경계
        t2 = self.all_text(self.post("군령설정 " + pw2, "u1"))
        self.assertIn("군령 설정 완료", t2)
        self.assertNotIn(pw2, t2)
        p2 = self._db()["u1"]
        self.assertNotEqual(p2["gunryeong_hash"], p["gunryeong_hash"])
        self.assertNotEqual(p2["gunryeong_salt"], p["gunryeong_salt"])
        self.assertTrue(samguk.verify_gunryeong(self._db()["u1"], pw2))
        self.assertFalse(samguk.verify_gunryeong(self._db()["u1"], pw))
        # 4자 경계
        t3 = self.all_text(self.post("군령 1234", "u2"))
        self.assertIn("군령 설정 완료", t3)
        self.assertNotIn("1234", t3)
        # '군령설정' 단독 → 상태
        self.assertIn("군령 상태", self.all_text(self.post("군령설정", "u1")))

    # ── 301: '거래소' 명령 · 별칭 · 링크 · 대기 건수 · 튜토리얼 ────────────────
    def test_301_trade_command_aliases_pending_counts_and_tutorial(self):
        na, nb = self._seed()
        self.all_text(self.post("거래소", "u1"))  # 첫 응답(옥새 최초 고지 등) 소비
        t = self.all_text(self.post("거래소", "u1"))
        self.assertIn("웹 거래소", t)
        self.assertIn(na, t)
        self.assertIn("https://samguk-bot-1.onrender.com/거래소", t)
        self.assertIn("등록됨", t)
        self.assertIn("받은 제안 0건 대기 · 보낸 제안 0건 대기", t)
        for rule in ("군량 10석 ↔ 500만 골드", "파괴방지권 1장 ↔ 1,000만 골드", "0~10%", "24시간", "1회만"):
            self.assertIn(rule, t)
        for gone in ("현철", "용린석", "5종"):
            self.assertNotIn(gone, t, "[v2.5.1] 거래소 안내에서 현철·용린석 제거")
        # 별칭 동일 (/거래소 슬래시 · 상단 · 시장)
        self.assertEqual(self.all_text(self.post("/거래소", "u1")), t)
        self.assertEqual(self.all_text(self.post("상단", "u1")), t)
        self.assertEqual(self.all_text(self.post("시장", "u1")), t)
        # 제안 생성 후 대기 건수 반영 (u1 → u2 1건 · u1 받은 1건)
        ok, code, offer = self._offer_direct("u1", "3", "sell", nb, "0")
        self.assertTrue(ok, code)
        tu1 = self.all_text(self.post("거래소", "u1"))
        self.assertIn("받은 제안 0건 대기 · 보낸 제안 1건 대기", tu1)
        tu2 = self.all_text(self.post("거래소", "u2"))
        self.assertIn("받은 제안 1건 대기 · 보낸 제안 0건 대기", tu2)
        # 미등록 사용자에게는 미등록으로 안내
        self.post("내정보", "u3")
        self.assertIn("미등록", self.all_text(self.post("거래소", "u3")))
        # 튜토리얼 — [v2.8.1] 은우님 원문 2말풍선, 각 1,000자 이하, 비밀 단어 없음
        tut = self.all_text(self.post("튜토리얼", "u1"))
        self.assertIn("삼국의 서막 — 튜토리얼", tut)
        self.assertIn("천하 제패", tut)
        for b in samguk.build_tutorial_bubbles():
            self.assertLessEqual(len(b), 1000)
        self.assertNotIn("옥새", tut)
        self.assertNotIn("옥새", "".join(samguk.build_tutorial_bubbles()))

    # ── 302: 최상위 비플레이어 키(trade_secret · trade_offers)를 모든 루프가 무시 ──
    def test_302_non_player_top_level_keys_skipped_by_all_player_loops(self):
        na, nb = self._seed()
        self._offer_direct("u1", "3", "sell", nb, "0")  # trade_offers 리스트 생성
        db = self._db()
        self.assertIsInstance(db.get("trade_offers"), list)
        with samguk.DB_LOCK:
            d = samguk.load_db()
            d["trade_secret"] = samguk._get_trade_secret(d, create=True)
            d["trade_secret"] = "f" * 64
            samguk.save_db(d)
        db = self._db()
        self.assertEqual(db["trade_secret"], "f" * 64)
        self.assertEqual(samguk.player_count(db), 2, "trade_secret·trade_offers 는 플레이어가 아님")
        self.assertEqual({k for k, _v in samguk.player_items(db)}, {"u1", "u2"})
        self.assertEqual({p["name"] for p in samguk.player_values(db)}, {na, nb})
        # all_territory_owners · faction_totals
        self.assertEqual(samguk.all_territory_owners(db), {})
        totals = samguk.faction_totals(db)
        self.assertEqual(sum(v["players"] for v in totals.values()), 2)
        # refresh_weeks — 예외 없이 통과, players 만 주차 갱신
        with samguk.DB_LOCK:
            d = samguk.load_db()
            samguk.refresh_weeks(d, self.now + 7 * 86400)
            self.assertEqual(d["trade_secret"], "f" * 64)
            self.assertEqual(samguk.player_count(d), 2)
        # ensure_imperial_seal — 보유자는 실제 플레이어 uid 중 하나
        with samguk.DB_LOCK:
            d = samguk.load_db()
            seal = samguk.ensure_imperial_seal(d, self.now)
            self.assertIn(seal["holder_uid"], ("u1", "u2"))
            self.assertEqual(seal["holder_uid"] in samguk.NON_PLAYER_DB_KEYS, False)
        # 랭킹 · 전쟁 목록 — 2명만, 비밀 문자열 0
        rank = self.all_text(self.post("랭킹", "u1"))
        self.assertIn("총 2명의 주군", rank)
        self.assertNotIn("trade_secret", rank)
        self.assertNotIn("f" * 32, rank)
        self.assertNotIn("trade_offers", rank)
        self.assertIn(nb, rank)
        war = self.all_text(self.post("전쟁", "u1"))
        self.assertEqual(war, samguk.REMOVED_FEATURE_TEXT)
        self.assertNotIn("trade_secret", war)
        # /health · /지도 — players 2, trade_pending 1, 비밀 문자열 0
        h = self.client.get("/health").get_json()
        self.assertEqual(h["players"], 2)
        self.assertEqual(h["trade_pending"], 1)
        self.assertNotIn("f" * 32, json.dumps(h, ensure_ascii=False))
        m = self.client.get("/지도", headers=BASE_HEADERS)
        self.assertEqual(m.status_code, 200)
        self.assertNotIn("f" * 32, m.get_data(as_text=True))
        self.assertNotIn("trade_secret", m.get_data(as_text=True))

    # ── 303: 웹 로그인/로그아웃 · 한글 경로 인코딩 · /trade 리다이렉트 ──────────
    def test_303_web_login_logout_encoding_alias_and_cookie_flags(self):
        na, nb = self._seed()
        anon = self._client()
        # 로그인 페이지: 원문 / 인코딩 경로 모두 200
        for url in ("/거래소", self.PATH):
            r = anon.get(url, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, url)
            body = r.get_data(as_text=True)
            self.assertIn("삼국의 서막 — 웹 거래소", body)
            self.assertIn("거래소 입장", body)
            self.assertIn("군령", body)
        # /trade → /거래소 리다이렉트
        r_alias = anon.get("/trade", headers=BASE_HEADERS)
        self.assertEqual(r_alias.status_code, 302)
        self.assertEqual(urllib.parse.unquote(r_alias.headers["Location"]), "/거래소")
        # 잘못된 비밀번호 → 401, 대시보드 아님
        c = self._client()
        r_bad = self._login(c, na, "wrong-pw")
        self.assertEqual(r_bad.status_code, 401)
        self.assertIn("이름 또는 군령이 올바르지 않습니다", r_bad.get_data(as_text=True))
        st_after, body_after = self._dashboard(c)
        self.assertEqual(st_after, 200)
        self.assertIn("거래소 입장", body_after, "로그인 실패 후에는 로그인 페이지만")
        # 없는 이름 → 401 (존재 여부 노출하지 않는 동일 문구)
        r_none = self._login(c, "없는주군", "whatever")
        self.assertEqual(r_none.status_code, 401)
        self.assertIn("이름 또는 군령이 올바르지 않습니다", r_none.get_data(as_text=True))
        # 군령 미등록 사용자 → 401 + 안내
        self.post("내정보", "u3")
        n3 = self._db()["u3"]["name"]
        r_noset = self._login(c, n3, "1234")
        self.assertEqual(r_noset.status_code, 401)
        self.assertIn("아직 군령이 등록되지 않은", r_noset.get_data(as_text=True))
        samguk.reset_trade_rate_limits()
        # 정상 로그인 → 302 + 보안 쿠키(HttpOnly · SameSite=Lax · Secure)
        r_ok = self._login(c, na, "pw-aaaa")
        self.assertEqual(r_ok.status_code, 302)
        self.assertEqual(urllib.parse.unquote(r_ok.headers["Location"]), "/거래소")
        set_cookie = r_ok.headers.get("Set-Cookie", "")
        self.assertIn("samguk_trade=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Lax", set_cookie)
        self.assertIn("Secure", set_cookie, "HTTPS(X-Forwarded-Proto: https) 요청에는 Secure")
        # 대시보드: 이름 · 잔고 5종(비밀 자산 제외) · 새 제안 폼
        st, html_text = self._dashboard(c)
        self.assertEqual(st, 200)
        self.assertIn(na, html_text)
        self.assertIn("새 거래 제안", html_text)
        for bal in ("골드", "군량", "파괴방지권"):
            self.assertIn(bal, html_text)
        self.assertNotIn("현철", html_text); self.assertNotIn("용린석", html_text)
        for hidden in ("mystery_maps", "first_destroy_shield", "imperial_seal", "holder_uid", "discoveries"):
            self.assertNotIn(hidden, html_text)
        # 다른 사용자 이름이 상대 선택지에 있음
        self.assertIn(nb, html_text)
        self.assertNotIn(f'<option value="{na}">', html_text, "자기 자신은 상대 목록에서 제외")
        # 로그아웃 → 쿠키 삭제 + 로그인 페이지
        r_out = c.post(self.PATH + "/logout", data={"csrf": self._csrf(c)}, headers=BASE_HEADERS)
        self.assertEqual(r_out.status_code, 302)
        self.assertIn("logged_out", r_out.headers["Location"])
        st2, body2 = self._dashboard(c)
        self.assertEqual(st2, 200)
        self.assertIn("거래소 입장", body2)
        # HTTP 요청(프록시 헤더 없음)에서는 Secure 쿠키를 붙이지 않는다
        c2 = self._client()
        r_http = c2.post(
            self.PATH + "/login", data={"name": nb, "password": "pw-bbbb"},
            headers={"X-Forwarded-Proto": "http", "Host": "localhost"},
        )
        self.assertEqual(r_http.status_code, 302)
        self.assertNotIn("Secure", r_http.headers.get("Set-Cookie", ""))

    # ── 304: 로그인 실패 8회 후 429 · 600초 뒤 해제 ────────────────────────────
    def test_304_login_rate_limit_429_after_8_fails(self):
        na, _nb = self._seed()
        c = self._client()
        for i in range(8):
            r = self._login(c, na, "wrong-%d" % i)
            self.assertEqual(r.status_code, 401, f"{i + 1}번째 실패는 401")
        r9 = self._login(c, na, "wrong-9")
        self.assertEqual(r9.status_code, 429, "8회 실패 후 9번째는 429")
        self.assertIn("로그인 시도가 너무 많습니다", r9.get_data(as_text=True))
        # 잠금 중에는 올바른 비밀번호도 429
        r_ok_blocked = self._login(c, na, "pw-aaaa")
        self.assertEqual(r_ok_blocked.status_code, 429)
        # 다른 이름은 영향 없음 (키: ip + name)
        nb = self._db()["u2"]["name"]
        self.assertEqual(self._login(self._client(), nb, "pw-bbbb").status_code, 302)
        # 600초가 지나면 해제
        self.now += 601
        self.assertEqual(self._login(c, na, "pw-aaaa").status_code, 302)

    # ── 305: 세션 없는 요청 · CSRF 거부 · 남의 제안 조작 불가 ──────────────────
    def test_305_csrf_rejection_and_unauthorized_actions(self):
        ca, cb, na, nb, csrf_a, csrf_b = self._login_ok()
        anon = self._client()
        # 세션 없이 제안 → login_required 리다이렉트, 제안 0
        r = self._form_offer(anon, "0" * 32, nb, "4", "sell", "0")
        self.assertEqual(r.status_code, 302)
        self.assertIn("login_required", r.headers["Location"])
        self.assertEqual(self._db().get("trade_offers", []), [])
        # 세션은 있으나 CSRF 불일치 → 400, 제안 0 · 에스크로 차감 0
        r_bad = self._form_offer(ca, "0" * 32, nb, "4", "sell", "0")
        self.assertEqual(r_bad.status_code, 400)
        self.assertEqual(self._db().get("trade_offers", []), [])
        self.assertEqual(self._db()["u1"]["protect_tickets"], 5)
        # CSRF 누락 → 400
        r_missing = ca.post(
            self.PATH + "/offer",
            data={"to_name": nb, "cond_id": "4", "direction": "sell", "discount_pct": "0"},
            headers=BASE_HEADERS,
        )
        self.assertEqual(r_missing.status_code, 400)
        # 정상 제안 → 상대(cb)가 수락. 그러나 ca(제안자)는 수락/거절 불가, cb는 취소 불가
        r = self._form_offer(ca, csrf_a, nb, "4", "sell", "0")
        self.assertEqual(r.status_code, 302)
        self.assertIn("offer_created", r.headers["Location"])
        oid = self._pending()[0]["id"]
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        r_self_accept = self._form_action(ca, csrf_a, "accept", oid)
        self.assertIn("offer_not_found", r_self_accept.headers["Location"])
        r_self_reject = self._form_action(ca, csrf_a, "reject", oid)
        self.assertIn("offer_not_found", r_self_reject.headers["Location"])
        r_rec_cancel = self._form_action(cb, csrf_b, "cancel", oid)
        self.assertIn("offer_not_found", r_rec_cancel.headers["Location"])
        self.assertEqual(json.dumps(self._db(), ensure_ascii=False, sort_keys=True), snap, "권한 없는 조작은 상태 불변")
        # 상대 cb가 잘못된 CSRF로 수락 시도 → 400 · 여전히 pending
        r_bad2 = self._form_action(cb, "f" * 32, "accept", oid)
        self.assertEqual(r_bad2.status_code, 400)
        self.assertEqual(self._pending()[0]["id"], oid)
        # 위조된 세션 쿠키 → 로그인 페이지
        forged = self._client()
        forged.set_cookie("samguk_trade", "eyJ1IjoidTEifQ.deadbeef", domain="localhost")
        st, body = self._dashboard(forged)
        self.assertEqual(st, 200)
        self.assertIn("거래소 입장", body)

    # ── 306: 군령 변경 → 기존 웹 세션 자동 무효 ─────────────────────────────────
    def test_306_password_change_invalidates_old_session_and_tampered_token(self):
        ca, cb, na, nb, csrf_a, _ = self._login_ok()
        st, body = self._dashboard(ca)
        self.assertEqual(st, 200)
        self.assertIn("새 거래 제안", body)
        token_before = None
        # 쿠키 값 확보
        ck = ca.get_cookie("samguk_trade", domain="localhost")
        token_before = ck.value if ck is not None else None
        self.assertTrue(token_before)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            self.assertIsNotNone(samguk.verify_trade_session_token(db, token_before))
            # 토큰 서명 변조 → 무효
            self.assertIsNone(samguk.verify_trade_session_token(db, token_before[:-2] + "00"))
        # 비밀번호 변경
        self.post("군령 new-pw-9999", "u1")
        with samguk.DB_LOCK:
            db = samguk.load_db()
            self.assertIsNone(samguk.verify_trade_session_token(db, token_before), "군령 변경 시 기존 세션 무효")
        st2, body2 = self._dashboard(ca)
        self.assertEqual(st2, 200)
        self.assertIn("거래소 입장", body2)
        self.assertIn("로그인이 만료되었습니다", body2)
        # 기존 세션으로 제안 시도 → login_required
        r = self._form_offer(ca, csrf_a, nb, "1", "sell", "0")
        self.assertIn("login_required", r.headers["Location"])
        # 옛 비밀번호 실패 · 새 비밀번호 성공
        self.assertEqual(self._login(self._client(), na, "pw-aaaa").status_code, 401)
        self.assertEqual(self._login(self._client(), na, "new-pw-9999").status_code, 302)
        # cb 세션은 영향 없음
        st_b, body_b = self._dashboard(cb)
        self.assertIn("새 거래 제안", body_b)

    # ── 307: 5조건 × 양방향(10조합) — 에스크로 차감 · 정확한 자산 이전 ──────────
    def test_307_all_five_conditions_both_directions_escrow_and_transfer(self):
        na, nb = self._seed()
        base = dict(gold=100_000_000, dragon_stone=10, iron=50, food=100, protect_tickets=5)
        keys = ("gold", "dragon_stone", "iron", "food", "protect_tickets")
        for cid in samguk.TRADE_CONDITION_ORDER:
            cond = samguk.TRADE_CONDITIONS[cid]
            for direction in ("sell", "buy"):
                def _reset(db):
                    for uid in ("u1", "u2"):
                        db[uid].update(dict(base))
                        db[uid]["first_destroy_shield"] = True
                    db["trade_offers"] = []
                self.edit_db(_reset)
                with samguk.DB_LOCK:
                    db = samguk.load_db()
                    ok, code, offer = samguk.create_trade_offer(db, "u1", cid, direction, nb, "0", self.now)
                    self.assertTrue(ok, f"{cid}/{direction}: {code}")
                    # 에스크로 즉시 차감
                    if direction == "sell":
                        self.assertEqual(db["u1"][cond["item_type"]], base[cond["item_type"]] - cond["item_amount"],
                                         f"{cid}/{direction}: 제안자 물품 에스크로 차감")
                        self.assertEqual(offer["escrow_type"], cond["item_type"])
                        self.assertEqual(offer["escrow_amount"], cond["item_amount"])
                        self.assertEqual(offer["seller_role"], "from")
                        self.assertEqual(offer["give_type"], cond["item_type"])
                        self.assertEqual(offer["want_type"], cond["pay_type"])
                    else:
                        self.assertEqual(db["u1"][cond["pay_type"]], base[cond["pay_type"]] - cond["pay_amount"],
                                         f"{cid}/{direction}: 제안자 골드/군량 100% 에스크로 차감")
                        self.assertEqual(offer["escrow_type"], cond["pay_type"])
                        self.assertEqual(offer["escrow_amount"], cond["pay_amount"])
                        self.assertEqual(offer["seller_role"], "to")
                        self.assertEqual(offer["give_type"], cond["pay_type"])
                        self.assertEqual(offer["want_type"], cond["item_type"])
                    self.assertEqual(offer["status"], "pending")
                    self.assertEqual(offer["created_at"], self.now)
                    self.assertEqual(offer["expires_at"], self.now + 86400)
                    self.assertEqual(offer["is_gold_trade"], cond["is_gold"])
                    self.assertEqual(offer["base_gold"], cond["pay_amount"] if cond["is_gold"] else 0)
                    self.assertEqual(offer["discount_pct"], 0)
                    # 수락 → 정확한 자산 이전
                    ok2, code2, accepted = samguk.accept_trade_offer(db, "u2", offer["id"], "0", self.now + 5)
                    self.assertTrue(ok2, f"{cid}/{direction}: {code2}")
                    self.assertEqual(accepted["status"], "accepted")
                    self.assertEqual(accepted["settled_at"], self.now + 5)
                    exp_a, exp_b = dict(base), dict(base)
                    if direction == "sell":
                        exp_a[cond["item_type"]] -= cond["item_amount"]
                        exp_a[cond["pay_type"]] += cond["pay_amount"]
                        exp_b[cond["item_type"]] += cond["item_amount"]
                        exp_b[cond["pay_type"]] -= cond["pay_amount"]
                    else:
                        exp_a[cond["pay_type"]] -= cond["pay_amount"]
                        exp_a[cond["item_type"]] += cond["item_amount"]
                        exp_b[cond["pay_type"]] += cond["pay_amount"]
                        exp_b[cond["item_type"]] -= cond["item_amount"]
                    for k in keys:
                        self.assertEqual(db["u1"][k], exp_a[k], f"{cid}/{direction} u1 {k}")
                        self.assertEqual(db["u2"][k], exp_b[k], f"{cid}/{direction} u2 {k}")
                    self.assertTrue(db["u1"]["first_destroy_shield"], "최초 파괴 방어 절대 미소모")
                    self.assertTrue(db["u2"]["first_destroy_shield"])
                    samguk.save_db(db)

    # ── 308: 판매자 할인 — 제안자가 팔 때(생성 시 0~10%) ────────────────────────
    def test_308_discount_when_proposer_sells_and_invalid_discount(self):
        na, nb = self._seed()
        # 10% 할인: 1,000만 → 900만 (파괴방지권 1장 ↔ 1,000만 골드)
        ok, code, o = self._offer_direct("u1", "4", "sell", nb, "10")
        self.assertTrue(ok, code)
        self.assertEqual(o["discount_pct"], 10)
        self.assertEqual(o["base_gold"], 10_000_000)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            # 수락 시 받는 쪽이 보낸 할인 값은 무시되고 제안의 할인이 적용된다
            ok2, code2, acc = samguk.accept_trade_offer(db, "u2", o["id"], "0", self.now + 1)
            self.assertTrue(ok2, code2)
            self.assertEqual(acc["discount_pct"], 10)
            self.assertEqual(db["u1"]["gold"], 100_000_000 + 9_000_000)
            self.assertEqual(db["u2"]["gold"], 100_000_000 - 9_000_000)
            self.assertEqual(db["u1"]["protect_tickets"], 4)
            self.assertEqual(db["u2"]["protect_tickets"], 6)
            samguk.save_db(db)
        # 0% 할인: 정가 1,000만
        ok, code, o0 = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok2, code2, _ = samguk.accept_trade_offer(db, "u2", o0["id"], "10", self.now + 1)
            self.assertTrue(ok2, code2)
            self.assertEqual(o0["discount_pct"], 0)
            self.assertEqual(db["u1"]["gold"], 109_000_000 + 10_000_000, "0% 할인은 정가 1,000만")
            samguk.save_db(db)
        # 7% 할인 (cond3: 500만 × 93 / 100 = 465만)
        ok, code, o7 = self._offer_direct("u1", "3", "sell", nb, "7")
        self.assertTrue(ok, code)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            before_u1 = db["u1"]["gold"]
            before_u2 = db["u2"]["gold"]
            ok2, code2, acc7 = samguk.accept_trade_offer(db, "u2", o7["id"], "0", self.now + 1)
            self.assertTrue(ok2, code2)
            self.assertEqual(acc7["discount_pct"], 7)
            self.assertEqual(db["u1"]["gold"] - before_u1, 4_650_000)
            self.assertEqual(before_u2 - db["u2"]["gold"], 4_650_000)
            self.assertEqual(db["u1"]["food"], 90)
            self.assertEqual(db["u2"]["food"], 110)
            samguk.save_db(db)
        # 잘못된 할인율 (음수 · 11 · 문자 · 소수) → bad_discount, 에스크로 차감 없음
        snapshot = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        for bad in ("-1", "11", "abc", "5.5"):
            ok, code, _ = self._offer_direct("u1", "4", "sell", nb, bad)
            self.assertFalse(ok, bad)
            self.assertEqual(code, "bad_discount", bad)
        self.assertEqual(json.dumps(self._db(), ensure_ascii=False, sort_keys=True), snapshot, "거절된 제안은 상태 불변")

    # ── 309: 판매자 할인 — 받는 쪽이 팔 때(수락 시 0~10%) + 차액 즉시 반환 ────────
    def test_309_discount_when_recipient_sells_refunds_excess_gold(self):
        na, nb = self._seed()
        # 제안자(u1)가 사기: 파괴방지권 1장 ↔ 1,000만 골드 — 골드 100% 보관, 생성 시 할인값은 무시
        ok, code, o = self._offer_direct("u1", "4", "buy", nb, "5")
        self.assertTrue(ok, code)
        self.assertEqual(o["discount_pct"], 0, "사기 제안의 할인은 수락 시 판매자가 선택")
        self.assertEqual(o["seller_role"], "to")
        db = self._db()
        self.assertEqual(db["u1"]["gold"], 90_000_000, "골드 100% 보관")
        # 잘못된 할인율로 수락 → 거절 · 대기 유지 · 자산 불변
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        with samguk.DB_LOCK:
            d = samguk.load_db()
            for bad in ("11", "-1", "abc"):
                ok2, code2, _ = samguk.accept_trade_offer(d, "u2", o["id"], bad, self.now + 1)
                self.assertFalse(ok2, bad)
                self.assertEqual(code2, "bad_discount", bad)
            self.assertEqual(json.dumps(d, ensure_ascii=False, sort_keys=True), json.dumps(self._db(), ensure_ascii=False, sort_keys=True))
        # 판매자(u2)가 10% 할인으로 수락 → 최종 900만: 100만 골드 즉시 반환 · u2는 900만 수령
        with samguk.DB_LOCK:
            d = samguk.load_db()
            ok2, code2, acc = samguk.accept_trade_offer(d, "u2", o["id"], "10", self.now + 1)
            self.assertTrue(ok2, code2)
            self.assertEqual(acc["discount_pct"], 10)
            self.assertEqual(acc["status"], "accepted")
            self.assertEqual(d["u1"]["gold"], 91_000_000, "90,000,000 + 차액 1,000,000 반환 = 91,000,000 (순지출 900만)")
            self.assertEqual(d["u2"]["gold"], 109_000_000, "판매 대금 900만 입금")
            self.assertEqual(d["u1"]["protect_tickets"], 6)
            self.assertEqual(d["u2"]["protect_tickets"], 4)
            samguk.save_db(d)
        # 할인 0%로 수락 → 차액 없음: u1 순 -1,000만 · u2 +1,000만
        ok, code, o2 = self._offer_direct("u2", "4", "buy", na, "0")  # u2가 u1의 파괴방지권 1장 구매
        self.assertTrue(ok, code)
        with samguk.DB_LOCK:
            d = samguk.load_db()
            ok2, code2, acc2 = samguk.accept_trade_offer(d, "u1", o2["id"], "0", self.now + 1)
            self.assertTrue(ok2, code2)
            self.assertEqual(acc2["discount_pct"], 0)
            self.assertEqual(d["u1"]["gold"], 91_000_000 + 10_000_000, "판매 대금 정가 1,000만")
            self.assertEqual(d["u2"]["gold"], 109_000_000 - 10_000_000)
            self.assertEqual(d["u1"]["protect_tickets"], 5)
            self.assertEqual(d["u2"]["protect_tickets"], 5)
            samguk.save_db(d)
        # [v2.5.1] 현철 물물교환(#5)은 폐지 — 신규 제안은 deprecated_cond 거절 · 상태 불변
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        ok, code, o5 = self._offer_direct("u1", "5", "buy", nb, "10")
        self.assertFalse(ok)
        self.assertEqual(code, "deprecated_cond")
        self.assertEqual(json.dumps(self._db(), ensure_ascii=False, sort_keys=True), snap)

    # ── 310: 거절 · 취소 → 에스크로 전액 반환 ──────────────────────────────────
    def test_310_reject_and_cancel_full_refund_and_no_double_settle(self):
        na, nb = self._seed()
        # 파괴방지권 판매 → 거절 → 전액 반환 · first_destroy_shield 불변
        ok, code, o = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        self.assertEqual(self._db()["u1"]["protect_tickets"], 4, "반복 파괴방지권만 에스크로")
        self.assertTrue(self._db()["u1"]["first_destroy_shield"])
        self.assertEqual(len(self._db()["u2"]["trade_notices"]), 1, "제안 도착 알림 1회")
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok2, code2 = samguk.reject_trade_offer(db, "u2", o["id"], self.now + 30)
            self.assertTrue(ok2, code2)
            self.assertEqual(db["u1"]["protect_tickets"], 5, "거절 시 전액 반환")
            self.assertTrue(db["u1"]["first_destroy_shield"])
            self.assertEqual(db["u1"]["gold"], 100_000_000)
            self.assertEqual(db["u2"]["gold"], 100_000_000)
            self.assertEqual(len(db["u1"]["trade_notices"]), 1, "제안자에게 거절 알림 1회")
            self.assertIn("거절", db["u1"]["trade_notices"][0])
            # 이미 거절된 제안 재수락 불가
            ok3, code3, _ = samguk.accept_trade_offer(db, "u2", o["id"], "0", self.now + 31)
            self.assertFalse(ok3)
            self.assertEqual(code3, "not_pending")
            # 거절 알림은 1회만
            ok4, code4 = samguk.reject_trade_offer(db, "u2", o["id"], self.now + 32)
            self.assertFalse(ok4)
            self.assertEqual(len(db["u1"]["trade_notices"]), 1)
            samguk.save_db(db)
        # 취소 → 전액 반환 · 받는 쪽에 추가 알림 없음
        b_notices_before = list(self._db()["u2"]["trade_notices"])
        ok, code, o2 = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        self.assertEqual(self._db()["u1"]["protect_tickets"], 4)
        b_after_create = list(self._db()["u2"]["trade_notices"])
        with samguk.DB_LOCK:
            db = samguk.load_db()
            # 받는 쪽은 취소 불가
            bad, bad_code = samguk.cancel_trade_offer(db, "u2", o2["id"], self.now + 5)
            self.assertFalse(bad)
            self.assertEqual(bad_code, "offer_not_found")
            ok2, code2 = samguk.cancel_trade_offer(db, "u1", o2["id"], self.now + 6)
            self.assertTrue(ok2, code2)
            self.assertEqual(db["u1"]["protect_tickets"], 5, "취소 시 전액 반환")
            self.assertEqual(db["u1"]["gold"], 100_000_000)
            self.assertEqual([x["status"] for x in db["trade_offers"] if x["id"] == o2["id"]], ["canceled"])
            self.assertEqual(db["u2"]["trade_notices"], b_after_create, "취소는 받는 쪽에 추가 알림 없음")
            # 취소된 제안은 수락 불가
            ok3, code3, _ = samguk.accept_trade_offer(db, "u2", o2["id"], "0", self.now + 7)
            self.assertFalse(ok3)
            self.assertEqual(code3, "not_pending")
            samguk.save_db(db)

    # ── 311: 24시간 만료 — webhook 및 /거래소 요청에서 전액 반환 + 1회 알림 ──────
    def test_311_expiry_24h_full_refund_on_webhook_and_trade_page(self):
        na, nb = self._seed()
        t0 = self.now
        ok1, c1, o1 = self._offer_direct("u1", "3", "sell", nb, "0", now=t0)   # 군량 10석 에스크로
        ok2, c2, o2 = self._offer_direct("u1", "4", "buy", nb, "0", now=t0)    # 골드 1,000만 에스크로
        self.assertTrue(ok1 and ok2, (c1, c2))
        db = self._db()
        self.assertEqual(db["u1"]["food"], 90)
        self.assertEqual(db["u1"]["gold"], 90_000_000)
        self.assertEqual(db["u1"]["trade_notices"], [])
        # 23시간 59분 59초 — 아직 만료 아님
        self.now = t0 + 86399
        self._webhook("거래소", "u1")
        self.assertEqual(len(self._pending()), 2, "24시간 전에는 만료되지 않음")
        self.assertEqual(self._db()["u1"]["food"], 90)
        self.assertEqual(self._db()["u1"]["gold"], 90_000_000)
        # 정확히 24시간 — 다음 카카오톡 명령에서 만료 · 전액 반환 · 알림 1회
        self.now = t0 + 86400
        txt = self._webhook("내정보", "u1")
        self.assertIn("거래 만료", txt)
        self.assertIn("보관 자산이 반환", txt)
        db = self._db()
        self.assertEqual(db["u1"]["food"], 100, "만료 시 군량 전액 반환")
        self.assertEqual(db["u1"]["gold"], 100_000_000, "만료 시 골드 전액 반환")
        statuses = {x["id"]: x["status"] for x in db["trade_offers"]}
        self.assertEqual(statuses[o1["id"]], "expired")
        self.assertEqual(statuses[o2["id"]], "expired")
        self.assertEqual(db["u1"]["trade_notices"], [], "알림은 1회 표시 후 즉시 삭제")
        txt_next = self._webhook("내정보", "u1")
        self.assertNotIn("거래 만료", txt_next, "다음 명령에 다시 나오지 않음")
        # 만료된 제안은 수락 불가 · 상태 불변
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok, code, _ = samguk.accept_trade_offer(db, "u2", o1["id"], "0", self.now + 1)
            self.assertFalse(ok)
            self.assertEqual(code, "not_pending")
            ok_r, code_r = samguk.reject_trade_offer(db, "u2", o2["id"], self.now + 1)
            self.assertFalse(ok_r)
            self.assertEqual(code_r, "not_pending")
        # /거래소 GET 에서도 만료 처리 (비로그인 요청도 포함)
        self._set("u2", trade_notices=[])
        ok3, c3, o3 = self._offer_direct("u2", "4", "sell", na, "0", now=self.now)
        self.assertTrue(ok3, c3)
        self.assertEqual(self._db()["u2"]["protect_tickets"], 4)
        self.now += 86400
        r = self._client().get(self.PATH, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 200)
        db = self._db()
        self.assertEqual(db["u2"]["protect_tickets"], 5, "/거래소 요청에서 만료 · 전액 반환")
        self.assertEqual([x["status"] for x in db["trade_offers"] if x["id"] == o3["id"]], ["expired"])
        self.assertEqual(len(db["u2"]["trade_notices"]), 1, "만료 알림 1회 적립")
        self.assertIn("거래 만료", db["u2"]["trade_notices"][0])

    # ── 312: 수락 시 상대 자산 부족 → 대기 유지 · 부분 변경 없음 ─────────────────
    def test_312_accept_insufficient_funds_keeps_pending_without_partial_mutation(self):
        na, nb = self._seed()
        # (a) 받는 쪽 골드 부족 (cond4 sell 1,000만 · 할인 0)
        self._set("u2", gold=9_999_999)
        ok, code, o = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok2, code2, _ = samguk.accept_trade_offer(db, "u2", o["id"], "0", self.now + 1)
            self.assertFalse(ok2)
            self.assertEqual(code2, "recipient_insufficient")
            self.assertEqual(json.dumps(db, ensure_ascii=False, sort_keys=True), snap, "부분 변경 0")
        # 같은 제안을 10% 할인가(900만)로 수락 → 잔고 9,999,999 로 성공
        # (판매자가 제안자이므로 제안의 할인율 10%로 다시 생성)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            samguk.cancel_trade_offer(db, "u1", o["id"], self.now + 2)
            samguk.save_db(db)
        ok, code, o10 = self._offer_direct("u1", "4", "sell", nb, "10")
        self.assertTrue(ok, code)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok2, code2, acc = samguk.accept_trade_offer(db, "u2", o10["id"], "0", self.now + 3)
            self.assertTrue(ok2, code2)
            self.assertEqual(db["u2"]["gold"], 9_999_999 - 9_000_000)
            self.assertEqual(db["u1"]["gold"], 100_000_000 + 9_000_000)
            samguk.save_db(db)
        # (b) 사기 방향: 받는 쪽(판매자)이 물품 부족 (cond4 · u2 파괴방지권 0장)
        self._set("u1", gold=100_000_000)
        self._set("u2", gold=100_000_000, protect_tickets=0)
        ok, code, ob = self._offer_direct("u1", "4", "buy", nb, "0")
        self.assertTrue(ok, code)
        self.assertEqual(self._db()["u1"]["gold"], 90_000_000, "골드 100% 보관")
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok2, code2, _ = samguk.accept_trade_offer(db, "u2", ob["id"], "0", self.now + 1)
            self.assertFalse(ok2)
            self.assertEqual(code2, "recipient_insufficient")
            self.assertEqual(json.dumps(db, ensure_ascii=False, sort_keys=True), snap, "부분 변경 0 · 골드 보관 유지")
            # 파괴방지권을 얻게 되면 같은 제안 성립
            db["u2"]["protect_tickets"] = 1
            ok3, code3, acc3 = samguk.accept_trade_offer(db, "u2", ob["id"], "0", self.now + 2)
            self.assertTrue(ok3, code3)
            self.assertEqual(db["u1"]["gold"], 90_000_000)
            self.assertEqual(db["u2"]["gold"], 110_000_000)
            self.assertEqual(db["u1"]["protect_tickets"], 5)
            self.assertEqual(db["u2"]["protect_tickets"], 0)
            self.assertTrue(db["u1"]["first_destroy_shield"] and db["u2"]["first_destroy_shield"])

    # ── 313: 자기거래 금지 · 5건 대기 한도 · 잘못된 입력 · 보관 자산 부족 ─────────
    def test_313_self_trade_max_pending_and_create_validation(self):
        na, nb = self._seed()
        # 자기 자신
        ok, code, _ = self._offer_direct("u1", "4", "sell", na, "0")
        self.assertFalse(ok)
        self.assertEqual(code, "self_trade")
        self.assertEqual(self._db()["u1"]["protect_tickets"], 5, "자기거래 거절 시 차감 없음")
        # 없는 상대 · 잘못된 조건 · 잘못된 방향
        ok, code, _ = self._offer_direct("u1", "4", "sell", "없는주군", "0")
        self.assertEqual((ok, code), (False, "target_not_found"))
        ok, code, _ = self._offer_direct("u1", "9", "sell", nb, "0")
        self.assertEqual((ok, code), (False, "bad_cond"))
        ok, code, _ = self._offer_direct("u1", "4", "hold", nb, "0")
        self.assertEqual((ok, code), (False, "bad_direction"))
        # [v2.5.1] 구버전 현철·용린석 조건은 신규 제안 불가 (deprecated_cond)
        for dep in ("1", "2", "5"):
            ok, code, _ = self._offer_direct("u1", dep, "sell", nb, "0")
            self.assertEqual((ok, code), (False, "deprecated_cond"), dep)
        # 보관 자산 부족 (u2 파괴방지권 0장으로 cond4 판매 시도)
        self._set("u2", protect_tickets=0)
        ok, code, _ = self._offer_direct("u2", "4", "sell", na, "0")
        self.assertEqual((ok, code), (False, "insufficient_funds"))
        self.assertEqual(self._pending(), [])
        # 보낸 제안 5건까지 가능
        self._set("u1", protect_tickets=5, food=100)
        ids = []
        for i in range(5):
            ok, code, o = self._offer_direct("u1", "4", "sell", nb, "0")
            self.assertTrue(ok, f"{i + 1}번째: {code}")
            ids.append(o["id"])
        self.assertEqual(len(self._pending("u1")), 5)
        self.assertEqual(self._db()["u1"]["protect_tickets"], 0, "5건 각각 1장씩 보관")
        snap = {k: self._db()["u1"][k] for k in ("protect_tickets", "food", "gold")}
        ok6, code6, _ = self._offer_direct("u1", "3", "sell", nb, "0")
        self.assertFalse(ok6)
        self.assertEqual(code6, "max_pending")
        self.assertEqual({k: self._db()["u1"][k] for k in ("protect_tickets", "food", "gold")}, snap, "6번째 거절 시 차감 없음")
        # 하나 취소하면 다시 제안 가능
        with samguk.DB_LOCK:
            db = samguk.load_db()
            okc, codec = samguk.cancel_trade_offer(db, "u1", ids[0], self.now + 1)
            self.assertTrue(okc, codec)
            samguk.save_db(db)
        ok, code, _ = self._offer_direct("u1", "3", "sell", nb, "0")
        self.assertTrue(ok, code)
        self.assertEqual(len(self._pending("u1")), 5)
        # u2도 u1에게 제안할 수 있다 (쌍방향)
        ok, code, _ = self._offer_direct("u2", "3", "sell", na, "0")
        self.assertTrue(ok, code)

    # ── 314: 1회 알림 — 다음 카카오톡 명령 때 1회만 표시 후 즉시 비움 ──────────────
    def test_314_one_time_trade_notices_consumed_once_and_cleared(self):
        na, nb = self._seed()
        # 생성 → 받는 쪽(u2)에 1건
        ok, code, o = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        db = self._db()
        self.assertEqual(len(db["u2"]["trade_notices"]), 1)
        self.assertIn("거래 제안 도착", db["u2"]["trade_notices"][0])
        self.assertIn(na, db["u2"]["trade_notices"][0])
        self.assertIn("파괴방지권 1장 ↔ 1,000만 골드", db["u2"]["trade_notices"][0])
        # 다음 명령에서 1회 표시 + 즉시 비움 (DB 저장에도 반영)
        t1 = self._webhook("내정보", "u2")
        self.assertIn("거래 제안 도착", t1)
        self.assertEqual(t1.count("거래 제안 도착"), 1, "1회만")
        self.assertEqual(self._db()["u2"]["trade_notices"], [], "표시 직후 즉시 비움")
        # 그 다음 명령에는 다시 나오지 않는다
        t2 = self._webhook("내정보", "u2")
        self.assertNotIn("거래 제안 도착", t2)
        self.assertEqual(self._db()["u2"]["trade_notices"], [])
        # 수락 → 제안자(u1)에게 성립 알림 1건 → 다음 명령 1회 표시 후 삭제
        with samguk.DB_LOCK:
            d = samguk.load_db()
            ok2, code2, _ = samguk.accept_trade_offer(d, "u2", o["id"], "0", self.now + 1)
            self.assertTrue(ok2, code2)
            samguk.save_db(d)
        self.assertEqual(len(self._db()["u1"]["trade_notices"]), 1)
        self.assertIn("거래 성립", self._db()["u1"]["trade_notices"][0])
        t3 = self._webhook("내정보", "u1")
        self.assertIn("거래 성립", t3)
        self.assertEqual(t3.count("거래 성립"), 1)
        self.assertEqual(self._db()["u1"]["trade_notices"], [])
        t4 = self._webhook("내정보", "u1")
        self.assertNotIn("거래 성립", t4)
        # 거절 → 제안자에게 1건
        ok, code, o2 = self._offer_direct("u1", "4", "sell", nb, "0")
        self.assertTrue(ok, code)
        with samguk.DB_LOCK:
            d = samguk.load_db()
            samguk.reject_trade_offer(d, "u2", o2["id"], self.now + 2)
            samguk.save_db(d)
        self.assertEqual(len(self._db()["u1"]["trade_notices"]), 1)
        self.assertIn("거래 거절", self._db()["u1"]["trade_notices"][0])
        t5 = self._webhook("내정보", "u1")
        self.assertIn("거래 거절", t5)
        self.assertEqual(self._db()["u1"]["trade_notices"], [])
        t6 = self._webhook("내정보", "u1")
        self.assertNotIn("거래 거절", t6)

    # ── 315: /거래소 · /지도 · /health · 명령 응답에 비밀 누설 0 ──────────────────
    def test_315_zero_secret_leaks_in_trade_map_health_and_commands(self):
        pw_a = "SecretPw123!"
        pw_b = "SecretPw456!"
        ca, cb, na, nb, csrf_a, csrf_b = self._login_ok(pw_a, pw_b)
        # 거래 2건(성립 1 · 대기 1) 생성 — 알림·해시 등 모든 데이터가 존재하는 상태
        r = self._form_offer(ca, csrf_a, nb, "4", "sell", "10")
        self.assertEqual(r.status_code, 302)
        oid = self._pending()[0]["id"]
        self._form_action(cb, csrf_b, "accept", oid)
        self._form_offer(ca, csrf_a, nb, "3", "buy", "0")
        db = self._db()
        secret = db["trade_secret"]
        self.assertEqual(len(secret), 64, "32바이트 랜덤 hex")
        u1 = db["u1"]
        sensitive = [pw_a, pw_b, secret, u1["gunryeong_hash"], u1["gunryeong_salt"], db["u2"]["gunryeong_hash"]]
        seal = db.get("imperial_seal", {})
        if seal.get("holder_uid"):
            sensitive.append(str(seal["holder_uid"]) + "-holder-marker")
        # (1) /거래소 — 비로그인 로그인 페이지 · 로그인 대시보드
        anon = self._client()
        pages = [
            anon.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True),
            self._dashboard(ca)[1],
            self._dashboard(cb)[1],
        ]
        for page in pages:
            for tok in sensitive:
                self.assertNotIn(tok, page, "웹 거래소에 비밀 값 누설")
            for bad in ("옥새", "imperial_seal", "holder_uid", "discoveries", "mystery_maps",
                        "first_destroy_shield", "gunryeong_hash", "gunryeong_salt", "trade_secret", "trade_offers"):
                self.assertNotIn(bad, page, f"웹 거래소에 내부 키 누설: {bad}")
        # (2) /지도 · /health
        map_html = anon.get("/지도", headers=BASE_HEADERS).get_data(as_text=True)
        health_json = anon.get("/health").get_data(as_text=True)
        h = json.loads(health_json)
        self.assertEqual(h["version"], "2.10.1")
        for text in (map_html, health_json):
            for tok in sensitive:
                self.assertNotIn(tok, text, "/지도·/health 에 비밀 값 누설")
            for bad in ("옥새", "imperial", "trade_secret", "gunryeong_hash", "gunryeong_salt",
                        "holder_uid", "discoveries", "trade_offers"):
                self.assertNotIn(bad, text, f"/지도·/health 에 내부 키 누설: {bad}")
        # (3) 명령 응답(군령·거래소·내정보·랭킹·튜토리얼·폴백) — 비밀번호/해시/세션비밀 0
        for uid in ("u1", "u2"):
            for cmd in ("군령", "거래소", "내정보", "랭킹", "튜토리얼", "알수없는명령"):
                t = self._webhook(cmd, uid)
                for tok in (pw_a, pw_b, secret, u1["gunryeong_hash"], u1["gunryeong_salt"]):
                    self.assertNotIn(tok, t, f"'{cmd}' 응답에 비밀 누설")
        # 거래 알림에도 '옥새'·'imperial' 등 누설 없음
        for p in samguk.player_values(db):
            for n in p.get("trade_notices", []):
                self.assertNotIn("옥새", n)
                self.assertNotIn("imperial", n)

    # ── 316: 웹 전체 흐름(폼) — 제안→수락/거절/취소 · 플래시 코드 매핑 · XSS 이스케이프 ──
    def test_316_full_web_form_flow_flash_codes_and_xss_escape(self):
        ca, cb, na, nb, csrf_a, csrf_b = self._login_ok()
        # 제안 (u1 → u2, 파괴방지권 1장 ↔ 1,000만 골드 · 10%) — 폼 전송 그대로
        r = self._form_offer(ca, csrf_a, nb, "4", "sell", 10)
        self.assertEqual(r.status_code, 302)
        self.assertIn("msg=offer_created", r.headers["Location"])
        # PRG 후 플래시 메시지 표시
        st, dash = self._dashboard(ca, "?msg=offer_created")
        self.assertEqual(st, 200)
        self.assertIn("거래 제안을 보냈습니다", dash)
        self.assertIn("파괴방지권 1장 ↔ 1,000만 골드", dash)
        self.assertNotIn("용린석", dash); self.assertNotIn("현철", dash)
        self.assertIn("900만 골드", dash, "할인 10% 미리보기 반영")
        # 받는 쪽 대시보드 — 수락/거절 버튼 · 내가 줌/받음 표시
        st_b, dash_b = self._dashboard(cb)
        self.assertEqual(st_b, 200)
        self.assertIn(na + "님의 제안", dash_b)
        self.assertIn("내가 줌", dash_b)
        self.assertIn("내가 받음", dash_b)
        self.assertIn("900만 골드", dash_b)
        oid = self._pending()[0]["id"]
        self.assertIn('value="%s"' % oid, dash_b)
        # 수락
        r_acc = self._form_action(cb, csrf_b, "accept", oid)
        self.assertEqual(r_acc.status_code, 302)
        self.assertIn("msg=offer_accepted", r_acc.headers["Location"])
        db = self._db()
        self.assertEqual(db["u1"]["gold"], 109_000_000)
        self.assertEqual(db["u2"]["gold"], 91_000_000)
        self.assertEqual(db["u2"]["protect_tickets"], 6)
        # 거절 흐름
        self._form_offer(ca, csrf_a, nb, "4", "sell", 0)
        oid2 = self._pending()[0]["id"]
        r_rej = self._form_action(cb, csrf_b, "reject", oid2)
        self.assertIn("msg=offer_rejected", r_rej.headers["Location"])
        # 취소 흐름
        self._form_offer(ca, csrf_a, nb, "3", "sell", 0)
        oid3 = self._pending()[0]["id"]
        r_can = self._form_action(ca, csrf_a, "cancel", oid3)
        self.assertIn("msg=offer_canceled", r_can.headers["Location"])
        # 최근 거래 내역: 정산된 3건(성립·거절·취소)이 대시보드에 표시 · 대기 0
        st, dash2 = self._dashboard(ca)
        self.assertIn("성립", dash2)
        self.assertIn("거절", dash2)
        self.assertIn("취소", dash2)
        self.assertNotIn("받은 대기 제안", dash2.replace("받은 대기 제안이 없습니다", ""))
        # 플래시: 알 수 없는/악성 msg 코드는 HTML에 반사되지 않는다
        evil = "%3Cscript%3Ealert(1)%3C%2Fscript%3E"
        st_e, dash_e = self._dashboard(ca, "?msg=" + evil)
        self.assertEqual(st_e, 200)
        self.assertNotIn("<script>alert(1)</script>", dash_e)
        self.assertNotIn("alert(1)", dash_e)
        # 상대 이름에 HTML이 들어가도 이스케이프 (Jinja autoescape)
        self._set("u2", name="<img src=x onerror=alert(1)>")
        st_x, dash_x = self._dashboard(ca)
        self.assertEqual(st_x, 200)
        self.assertNotIn("<img src=x onerror=alert(1)>", dash_x)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", dash_x)
        # XSS 페이로드 이름이여도 새 제안은 정상 동작 (서버는 실제 이름으로 조회)
        r_x = self._form_offer(ca, csrf_a, "<img src=x onerror=alert(1)>", "4", "sell", 0)
        self.assertEqual(r_x.status_code, 302)
        self.assertIn("msg=offer_created", r_x.headers["Location"])

    # ── 317: trade_secret 지연 생성·재시작 세션 유지 · 실패 로그인은 미생성 · 정리/보관 한도 ──
    def test_317_secret_lazily_created_persists_across_restart_and_prune(self):
        na, nb = self._seed()
        self.assertNotIn("trade_secret", self._db(), "로그인 전에는 trade_secret 미생성")
        # 실패한 로그인은 trade_secret 을 만들지 않는다
        self.assertEqual(self._login(self._client(), na, "wrong").status_code, 401)
        self.assertNotIn("trade_secret", self._db())
        # 성공 로그인 → trade_secret 생성 (64자 hex)
        ca = self._client()
        self.assertEqual(self._login(ca, na, "pw-aaaa").status_code, 302)
        secret = self._db()["trade_secret"]
        self.assertEqual(len(secret), 64)
        int(secret, 16)  # hex
        # '재시작' 시뮬레이션(캐시 초기화 후 파일에서 재로드) → 같은 비밀로 세션 유효
        samguk.reset_storage_state()
        st, body = self._dashboard(ca)
        self.assertEqual(st, 200)
        self.assertIn("새 거래 제안", body)
        self.assertEqual(self._db()["trade_secret"], secret, "trade_secret 은 DB에 보존되어 재시작에도 유지")
        # 정리(prune): 대기 전부 + 정산 최근 100건만 유지
        def _fill(db):
            db["trade_offers"] = (
                [{"id": "pend-%d" % i, "status": "pending", "from_uid": "u1", "to_uid": "u2",
                  "created_at": self.now, "expires_at": self.now + 9999, "settled_at": 0} for i in range(3)]
                + [{"id": "done-%d" % i, "status": "canceled", "from_uid": "u1", "to_uid": "u2",
                    "created_at": self.now - 100000 + i, "expires_at": self.now, "settled_at": self.now - 100000 + i}
                   for i in range(120)]
            )
        self.edit_db(_fill)
        with samguk.DB_LOCK:
            d = samguk.load_db()
            samguk._prune_trade_offers(d)
            ids = [o["id"] for o in d["trade_offers"]]
            self.assertEqual(len([i for i in ids if i.startswith("pend-")]), 3, "대기 제안은 전부 유지")
            done = [o for o in d["trade_offers"] if o["status"] != "pending"]
            self.assertEqual(len(done), 100, "정산 제안은 최근 100건만")
            # 가장 오래된 20건(done-0..done-19)은 잘리고 최신(done-119)은 남는다
            self.assertNotIn("done-0", ids)
            self.assertIn("done-119", ids)
        # 대시보드 최근 거래 내역은 최대 10건
        self.edit_db(_fill)
        st, dash = self._dashboard(ca)
        self.assertEqual(st, 200)
        self.assertEqual(dash.count('class="hist"'), 10, "최근 거래 내역은 최대 10건")
        # /health trade_pending — 대기 제안 수(3)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["trade_pending"], 3)
        self.assertEqual(h["version"], "2.10.1")



class TestV151TradeArtAndNames(SamgukTestCase):
    """[v1.5.1] 가운뎃점(·) 없는 이름 로그인 간편화 + 거래소 일러스트(히어로 배너 · 아이콘 5종) · 카카오 거래소/군령 씬 카드."""

    PATH = "/%EA%B1%B0%EB%9E%98%EC%86%8C"  # '/거래소'
    ICONS = ("gold", "food", "iron", "dragon_stone", "protect_ticket")

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        self.now = fixed_ts(2026, 12, 29, 17, 0)

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _client(self):
        return samguk.app.test_client()

    def _webhook(self, text, uid, client=None, headers=None):
        r = (client or self.client).post(
            "/webhook",
            json={"userRequest": {"utterance": text, "user": {"id": uid}}},
            headers=headers or BASE_HEADERS,
        )
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assert_skill_format(data)
        return data

    def _db(self):
        return self.load_save()

    def _seed_named(self, names=("왕항·형주", "조운·비룡"), pw="pw-aaaa"):
        """u1..uN 생성 + 같은 군령 비밀번호 설정 + 이름 지정."""
        for i in range(len(names)):
            uid = "u%d" % (i + 1)
            self.post("내정보", uid)
            self.post("군령 " + pw, uid)
        def _mut(db):
            for i, nm in enumerate(names):
                db["u%d" % (i + 1)]["name"] = nm
        self.edit_db(_mut)
        return names

    def _login(self, client, name, pw, headers=None):
        return client.post(
            self.PATH + "/login",
            data={"name": name, "password": pw},
            headers=headers or BASE_HEADERS,
        )

    # ── 400: 가운뎃점 없이도 로그인 — 모든 변형 성공 · DB 이름은 그대로 ──────────
    def test_400_dot_free_name_login_variants(self):
        self._seed_named(("왕항·형주", "조운·비룡"), "pw-aaaa")
        for raw in ("왕항·형주", "왕항형주", "왕항 형주", "왕항•형주", "왕항ㆍ형주", "왕항", "왕항형주 "):
            c = self._client()
            r = self._login(c, raw, "pw-aaaa")
            self.assertEqual(r.status_code, 302, f"'{raw}' 로그인 성공해야 함")
            st, body = c.get(self.PATH, headers=BASE_HEADERS).status_code, c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
            self.assertEqual(st, 200, raw)
            self.assertIn("새 거래 제안", body, raw)
        # 다른 주군도 압축형·짧은 이름으로
        self.assertEqual(self._login(self._client(), "조운비룡", "pw-aaaa").status_code, 302)
        self.assertEqual(self._login(self._client(), "조운", "pw-aaaa").status_code, 302)
        # 기존 12명 등 DB에 저장된 이름은 절대 바꾸지 않는다
        self.assertEqual(self._db()["u1"]["name"], "왕항·형주")
        self.assertEqual(self._db()["u2"]["name"], "조운·비룡")
        with samguk.DB_LOCK:
            db = samguk.load_db()
            for q in ("왕항·형주", "왕항형주", "왕항 형주", "왕항•형주", "왕항ㆍ형주", "왕항", " 왕항 "):
                found = samguk.find_player_by_name(db, q)
                self.assertIsNotNone(found, q)
                self.assertEqual(found[0], "u1", q)
            self.assertIsNone(samguk.find_player_by_name(db, "왕항청룡"))
            self.assertIsNone(samguk.find_player_by_name(db, ""))
            self.assertIsNone(samguk.find_player_by_name(db, "   "))
            self.assertIsNone(samguk.find_player_by_name(db, "왕항형주", exclude_uid="u1"))
        # 잘못된 비밀번호는 여전히 401
        self.assertEqual(self._login(self._client(), "왕항형주", "wrong-pw").status_code, 401)

    # ── 401: 짧은 이름이 2명과 겹치면 추측하지 않고 401 ─────────────────────────
    def test_401_ambiguous_short_name_never_guesses(self):
        self._seed_named(("왕항·형주", "왕항·청룡", "조운·비룡"), "pw-aaaa")
        c = self._client()
        r = self._login(c, "왕항", "pw-aaaa")
        self.assertEqual(r.status_code, 401, "'왕항' 이 2명과 일치하면 추측 로그인 금지")
        self.assertIn("이름 또는 군령이 올바르지 않습니다", r.get_data(as_text=True))
        self.assertNotIn("새 거래 제안", r.get_data(as_text=True))
        # 긴 압축형은 여전히 유일하게 찾는다
        self.assertEqual(self._login(self._client(), "왕항형주", "pw-aaaa").status_code, 302)
        self.assertEqual(self._login(self._client(), "왕항청룡", "pw-aaaa").status_code, 302)
        self.assertEqual(self._login(self._client(), "조운", "pw-aaaa").status_code, 302)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            self.assertIsNone(samguk.find_player_by_name(db, "왕항"))
            self.assertEqual(samguk.find_player_by_name(db, "왕항형주")[0], "u1")
            self.assertEqual(samguk.find_player_by_name(db, "왕항청룡")[0], "u2")
            self.assertIsNone(samguk.find_player_by_name(db, "왕항서량"))

    # ── 402: 실패 횟수 제한 버킷을 모든 이름 표기가 공유 ─────────────────────────
    def test_402_rate_limit_bucket_shared_across_name_variants(self):
        self._seed_named(("왕항·형주",), "pw-aaaa")
        c = self._client()
        variants = ["왕항·형주", "왕항형주", "왕항 형주", "왕항•형주"]
        for i in range(8):
            r = self._login(c, variants[i % len(variants)], "wrong-%d" % i)
            self.assertEqual(r.status_code, 401, f"{i + 1}번째 실패")
        r9 = self._login(c, "왕항 형주", "pw-aaaa")
        self.assertEqual(r9.status_code, 429, "다른 표기를 섞어도 같은 버킷 — 9번째는 429")
        self.assertIn("로그인 시도가 너무 많습니다", r9.get_data(as_text=True))
        # 다른 IP 는 별도 버킷
        other_headers = dict(BASE_HEADERS)
        other_headers["X-Forwarded-For"] = "203.0.113.9"
        r_other = self._login(self._client(), "왕항형주", "pw-aaaa", headers=other_headers)
        self.assertEqual(r_other.status_code, 302, "다른 IP 는 영향 없음")
        # 600초 뒤 해제
        self.now += 601
        self.assertEqual(self._login(c, "왕항형주", "pw-aaaa").status_code, 302)

    # ── 403: 새 랜덤 이름은 가운뎃점을 쓰지 않는다 ──────────────────────────────
    def test_403_random_names_never_contain_middle_dot(self):
        for _ in range(500):
            n = samguk._random_name_candidate()
            self.assertTrue(n)
            for sep in ("·", "•", "ㆍ", "・"):
                self.assertNotIn(sep, n)
        existing = set()
        for _ in range(300):
            n = samguk.generate_unique_name(existing)
            self.assertNotIn("·", n)
            self.assertNotIn("•", n)
            existing.add(n)
        self.assertEqual(len(existing), 300)

    # ── 404: 거래소 아트워크 엔드포인트 (배너 + 아이콘 5종 + 화이트리스트) ─────────
    def test_404_trade_scene_and_icon_endpoints(self):
        c = self.client
        self.assertIn("trade", samguk.SCENE_ASSETS)
        self.assertIn("trade", samguk.SCENE_CARDS)
        banner_path = os.path.join(samguk.SCENE_IMG_DIR, "trade.jpg")
        self.assertTrue(os.path.isfile(banner_path), "trade.jpg 배너 파일")
        r = c.get("/img/scene/trade.jpg")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/jpeg")
        cc = r.headers.get("Cache-Control", "")
        self.assertIn("public", cc)
        self.assertIn("max-age=86400", cc)
        self.assertTrue(r.data.startswith(b"\xff\xd8\xff"))
        self.assertEqual(len(r.data), os.path.getsize(banner_path))
        self.assertGreater(len(r.data), 30_000)
        if samguk.PIL_AVAILABLE:
            from PIL import Image
            with Image.open(banner_path) as im:
                self.assertEqual(im.format, "JPEG")
                self.assertEqual(im.size, (800, 400))
        # 아이콘 5종
        self.assertEqual(samguk.TRADE_ICONS, set(self.ICONS))
        for name in self.ICONS:
            path = os.path.join(samguk.TRADE_ICON_DIR, name + ".jpg")
            self.assertTrue(os.path.isfile(path), name)
            size = os.path.getsize(path)
            self.assertGreaterEqual(size, 12 * 1024, f"{name}: 12KB 이상")
            self.assertLessEqual(size, 28 * 1024, f"{name}: 28KB 이하")
            ri = c.get(f"/img/trade/{name}.jpg")
            self.assertEqual(ri.status_code, 200, name)
            self.assertEqual(ri.mimetype, "image/jpeg", name)
            self.assertIn("public, max-age=86400", ri.headers.get("Cache-Control", ""), name)
            self.assertTrue(ri.data.startswith(b"\xff\xd8\xff"), name)
            self.assertEqual(len(ri.data), size, f"{name}: 파일과 동일한 바이트")
            if samguk.PIL_AVAILABLE:
                with Image.open(path) as im:
                    self.assertEqual(im.format, "JPEG", name)
                    self.assertEqual(im.size, (256, 256), name)
        # 화이트리스트 외 · 경로 이탈 → 404
        for bad in ("/img/trade/unknown.jpg", "/img/trade/gold.png", "/img/trade/",
                    "/img/trade/app.py", "/img/trade/../app.py", "/img/trade/../../app.py",
                    "/img/trade/%2e%2e%2fapp.py", "/img/trade/..%2Fapp.py", "/img/trade/gold.jpg/.."):
            rb = c.get(bad)
            self.assertEqual(rb.status_code, 404, bad)
            self.assertNotIn(b"APP_VERSION", rb.data, bad)

    # ── 405: /거래소 로그인·대시보드 HTML — 아트워크 포함 · 안내 문구 · 누설 0 ──────
    def test_405_trade_pages_include_artwork_hints_and_zero_leaks(self):
        self._seed_named(("왕항·형주", "조운·비룡"), "pw-aaaa")
        anon = self._client()
        login_html = anon.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("/img/scene/trade.jpg", login_html)
        for name in ("gold", "food", "protect_ticket"):
            self.assertIn(f"/img/trade/{name}.jpg", login_html)
        for gone in ("iron", "dragon_stone"):
            self.assertNotIn(f"/img/trade/{gone}.jpg", login_html, "[v2.5.1] 현철·용린석 아이콘 제거")
        self.assertNotIn("현철", login_html); self.assertNotIn("용린석", login_html)
        self.assertIn("가운뎃점", login_html)
        self.assertIn("왕항형주", login_html)
        self.assertIn("거래소 입장", login_html)
        self.assertIn("삼국의 서막 — 웹 거래소", login_html)
        # 로그인(가운뎃점 없는 이름) → 대시보드
        c = self._client()
        self.assertEqual(self._login(c, "왕항형주", "pw-aaaa").status_code, 302)
        dash = c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("/img/scene/trade.jpg", dash)
        for name in ("gold", "food", "protect_ticket"):
            self.assertIn(f"/img/trade/{name}.jpg", dash)
        for gone in ("iron", "dragon_stone"):
            self.assertNotIn(f"/img/trade/{gone}.jpg", dash, "[v2.5.1] 현철·용린석 잡고 칩 제거")
        self.assertNotIn("현철", dash); self.assertNotIn("용린석", dash)
        self.assertIn("새 거래 제안", dash)
        self.assertIn("왕항·형주", dash)
        self.assertIn("조운·비룡", dash)
        # 비밀·내부 키 누설 0
        for page in (login_html, dash):
            for bad in ("옥새", "imperial_seal", "holder_uid", "discoveries", "mystery_maps",
                        "first_destroy_shield", "gunryeong_hash", "gunryeong_salt", "trade_secret", "trade_offers"):
                self.assertNotIn(bad, page, f"거래소 페이지 누설: {bad}")
        # 거래 제안 생성 → 아이콘 ↔ 아이콘 페어링 · 할인 pill · 남은 시간
        def _rich(db):
            for uid in ("u1", "u2"):
                db[uid].update(dict(gold=100_000_000, dragon_stone=10, iron=50, food=100, protect_tickets=5))
        self.edit_db(_rich)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            ok, code, offer = samguk.create_trade_offer(db, "u1", "4", "sell", "조운·비룡", "10", self.now)
            self.assertTrue(ok, code)
            samguk.save_db(db)
        dash2 = c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("/img/trade/protect_ticket.jpg", dash2)
        self.assertIn("/img/trade/gold.jpg", dash2)
        self.assertIn("10% 할인", dash2)
        self.assertIn("남은 시간", dash2)
        # 받는 쪽 대시보드 — 받은 제안 카드 + 수락/거절 버튼 + 아이콘 페어링
        c2 = self._client()
        self.assertEqual(self._login(c2, "조운", "pw-aaaa").status_code, 302)
        dash_u2 = c2.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("왕항·형주님의 제안", dash_u2)
        self.assertIn("내가 줌", dash_u2)
        self.assertIn("내가 받음", dash_u2)
        self.assertIn("수락", dash_u2)
        self.assertIn("거절", dash_u2)
        self.assertIn("/img/trade/protect_ticket.jpg", dash_u2)
        self.assertIn("/img/trade/gold.jpg", dash_u2)
        for bad in ("옥새", "imperial_seal", "first_destroy_shield", "trade_secret", "gunryeong_hash"):
            self.assertNotIn(bad, dash_u2, f"받은 제안 대시보드 누설: {bad}")

    # ── 406: 카카오톡 거래소·군령 응답이 거래소 씬 카드를 쓴다 (https 폴백 포함) ────
    def test_406_kakaotalk_trade_and_gunryeong_use_trade_scene_card(self):
        self._seed_named(("왕항·형주",), "pw-aaaa")
        self._webhook("거래소", "u1")
        data = self._webhook("거래소", "u1")
        outputs = data["template"]["outputs"]
        self.assertIn("basicCard", outputs[0])
        card = outputs[0]["basicCard"]
        self.assertEqual(
            card["thumbnail"]["imageUrl"],
            "https://samguk-bot-1.onrender.com/img/scene/trade.jpg",
        )
        self.assertIs(card["thumbnail"].get("fixedRatio"), True)
        self.assertEqual(card["title"], samguk.SCENE_CARDS["trade"]["title"])
        self.assertLessEqual(len(card["title"]), 50)
        self.assertLessEqual(len(card["description"]), 200)
        self.assertTrue(any("simpleText" in o for o in outputs[1:]))
        body = "\n".join(o["simpleText"]["text"] for o in outputs[1:] if "simpleText" in o)
        self.assertIn("가운뎃점(·) 없이 '왕항형주' 또는 '왕항'", body)
        # 군령 상태도 같은 거래소 씬 카드 + 이름 입력 안내
        d2 = self._webhook("군령", "u1")
        outs2 = d2["template"]["outputs"]
        self.assertIn("basicCard", outs2[0])
        self.assertEqual(
            outs2[0]["basicCard"]["thumbnail"]["imageUrl"],
            "https://samguk-bot-1.onrender.com/img/scene/trade.jpg",
        )
        body2 = "\n".join(o["simpleText"]["text"] for o in outs2[1:] if "simpleText" in o)
        self.assertIn("가운뎃점(·) 없이 '왕항형주' 또는 '왕항'", body2)
        self.assertIn("군령 상태", body2)
        # https 없으면 basicCard 없이 simpleText 로 폴백 (본문 보존)
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        fb = self._webhook("거래소", "u1", headers=h_http)
        self.assertEqual(self.cards(fb), [])
        self.assertTrue(all("simpleText" in o for o in fb["template"]["outputs"]))
        self.assertIn("웹 거래소", self.all_text(fb))
        fb2 = self._webhook("군령", "u1", headers=h_http)
        self.assertEqual(self.cards(fb2), [])
        self.assertIn("군령", self.all_text(fb2))

# ══════════════════════════════════════════════════════════════════════════════
class TestV160Workshop(SamgukTestCase):
    """[v1.6.0] 명장 공방 — 솔로 턴제 제작 미니게임 (공방·제작·도감·4씬 아트워크·일일 한도·도감 보너스)."""

    WS_KEYS = ["workshop", "workshop_forge", "workshop_quench", "workshop_legend"]

    # ── 도우미 ────────────────────────────────────────────────────────────
    def rng_seq(self, *vals):
        seq = list(vals)
        state = {"i": 0}

        def _f():
            v = seq[min(state["i"], len(seq) - 1)]
            state["i"] += 1
            return v

        samguk._rng = _f

    def prep(self, uid, **fields):
        self.post("내정보", uid)
        base = dict(
            gold=0, iron=0, craft_xp=0, craft_date="", craft_gold_today=0,
            craft_count=0, craft_legend_count=0, craft_codex={}, workshop_session=None,
            seal_initial_notice=False, seal_reward_notice=False, seal_lost_notice=None,
            seal_defend_notice=False,
        )
        base.update(fields)
        self.set_player(uid, **base)
        self.freeze_seal_reward()
        return uid

    def edit_session(self, uid, **changes):
        def _mut(db):
            s = db[uid].get("workshop_session")
            self.assertIsInstance(s, dict, "세션이 있어야 함")
            s.update(changes)
        self.edit_db(_mut)

    def card_url(self, data):
        cards = self.cards(data)
        self.assertEqual(len(cards), 1, "basicCard 1개")
        return cards[0]["thumbnail"]["imageUrl"]

    def qr_labels(self, data):
        return [q["label"] for q in (data["template"].get("quickReplies") or [])]

    # ── 1. 아트워크 4종 · 엔드포인트 · /health ─────────────────────────────
    def test_v160_01_scene_artwork_and_endpoints(self):
        self.assertEqual(len(samguk.SCENE_ASSETS), 18)
        self.assertEqual(len(samguk.SCENE_CARDS), 18)
        for key in self.WS_KEYS:
            self.assertEqual(samguk.SCENE_ASSETS[key], f"{key}.jpg")
            self.assertIn(key, samguk.SCENE_CARDS)
            card = samguk.SCENE_CARDS[key]
            self.assertLessEqual(len(card["title"]), 50)
            self.assertLessEqual(len(card["description"]), 200)
            self.assertTrue(card["title"].strip() and card["description"].strip())
            path = os.path.join(samguk.SCENE_IMG_DIR, f"{key}.jpg")
            self.assertTrue(os.path.isfile(path), f"{key}: 파일 없음")
            size = os.path.getsize(path)
            self.assertGreaterEqual(size, 60_000, f"{key}: 60KB 이상")
            self.assertLessEqual(size, 100_000, f"{key}: 100KB 이하 (65~95KB 목표)")
            if samguk.PIL_AVAILABLE:
                from PIL import Image
                with Image.open(path) as im:
                    self.assertEqual(im.format, "JPEG", key)
                    self.assertEqual(im.size, (800, 400), f"{key}: 800×400")
            r = self.client.get(f"/img/scene/{key}.jpg")
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/jpeg", key)
            self.assertEqual(len(r.data), size, f"{key}: 바이트 일치")
            self.assertTrue(r.data.startswith(b"\xff\xd8\xff"), key)
        self.assertEqual(self.client.get("/img/scene/workshop_unknown.jpg").status_code, 404)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["scenes"], 18)

    # ── 2. 입구·별칭·https 폴백·기본 퀵리플라이 불변 ────────────────────────
    def test_v160_02_entry_aliases_https_and_fallback(self):
        uid = self.prep("ws-entry")
        for alias in ("공방", "/공방", "명장공방", "대장공방", "대장 공방", "제작"):
            r = self.post(alias, uid)
            self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg", alias)
            t = self.all_text(r)
            for s in ("명장 공방", "장인 등급: Lv.1 (0/80 XP)", "5,000만 G", "도감 0/8", "청동 단도", "철제 창끝",
                      "현철 장궁", "칠성 보검", "군량 20석", "군량 40석", "제작 1"):
                self.assertIn(s, t, f"{alias}: {s}")
            labels = self.qr_labels(r)
            self.assertIn("제작 1", labels)
            self.assertIn("제작 2", labels)
            self.assertIn("제작 7", labels)
            self.assertIn("공방 도감", labels)
            self.assertNotIn("제작 3", labels, "Lv.1 잠긴 도안은 바로가기 없음")
            self.assertLessEqual(len(labels), 10)
        # http(비-https) → basicCard 없이 simpleText 폴백 (본문 보존)
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        fb = self.post("공방", uid, headers=h_http)
        self.assertEqual(self.cards(fb), [])
        self.assertTrue(all("simpleText" in o for o in fb["template"]["outputs"]))
        self.assertIn("명장 공방", self.all_text(fb))
        # 기본 퀵리플라이 10종 — v2.4.0 간소화(천하비무·기록, 의뢰·토벌 제거)
        self.assertEqual(
            [q["label"] for q in samguk.default_quick_replies()],
            ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"],
        )

    # ── 3. 도감 별칭·내용 ─────────────────────────────────────────────────
    def test_v160_03_codex_aliases_and_content(self):
        uid = self.prep("ws-codex")
        for alias in ("공방 도감", "공방도감", "도감"):
            r = self.post(alias, uid)
            self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")
            t = self.all_text(r)
            for bp in samguk.WORKSHOP_BLUEPRINTS:
                self.assertIn(bp["name"], t, alias)
            for s in ("미등록", "도감 보너스", "최초 완성 +100만 골드", "첫 전설 +500만 골드"):
                self.assertIn(s, t, alias)
        # 기록이 있으면 최고 품질·등급·제작 횟수·보너스 수령 표시
        self.set_player(uid, craft_codex={"1": {"best_q": 88, "best_grade": "명품", "count": 3,
                                              "first_rewarded": True, "legend_rewarded": False}},
                        craft_count=3, craft_legend_count=0)
        t = self.all_text(self.post("공방 도감", uid))
        self.assertIn("최고 품질 88 (명품)", t)
        self.assertIn("제작 3회", t)
        self.assertIn("첫완성✓", t)
        self.assertIn("전설-", t)

    # ── 4. 장인 등급·해금 조건·시작 품질 ─────────────────────────────────
    def test_v160_04_levels_unlock_and_start_quality(self):
        self.assertEqual(samguk.craft_level_from_xp(0), 1)
        self.assertEqual(samguk.craft_level_from_xp(79), 1)
        self.assertEqual(samguk.craft_level_from_xp(80), 2)
        self.assertEqual(samguk.craft_level_from_xp(199), 2)
        self.assertEqual(samguk.craft_level_from_xp(200), 3)
        self.assertEqual(samguk.craft_level_from_xp(379), 3)
        self.assertEqual(samguk.craft_level_from_xp(380), 4)
        self.assertEqual(samguk.craft_level_from_xp(599), 4)
        self.assertEqual(samguk.craft_level_from_xp(600), 5)
        self.assertEqual(samguk.craft_level_from_xp(899), 5)
        self.assertEqual(samguk.craft_level_from_xp(900), 6)
        self.assertEqual(samguk.craft_level_from_xp(99999), 6)
        self.assertEqual(samguk._workshop_level_text(0), "Lv.1 (0/80 XP)")
        self.assertTrue(samguk._workshop_level_text(900).startswith("Lv.6 명장"))
        self.assertIn("명장", samguk._workshop_level_text(1000))

        # Lv.1: Lv.2 도안(철갑 투구)은 잠김 — 현철 차감·세션 생성 없음
        a = self.prep("ws-lv1")
        t = self.all_text(self.post("제작 3", a))
        self.assertIn("잠김", t)
        self.assertIn("Lv.2", t)
        self.assertIsNone(self.get_player(a)["workshop_session"])
        self.assertEqual(self.get_player(a)["craft_xp"], 0)
        self.assertEqual(self.get_player(a)["iron"], 0)
        # Lv.1 도안(1)은 바로 시작 — 시작 품질 30
        r = self.post("제작 1", a)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg", "제작 시작 카드 = workshop.jpg")
        s = self.get_player(a)["workshop_session"]
        self.assertEqual(s["bp_id"], 1)
        self.assertEqual(s["temp"], 600)
        self.assertEqual(s["progress"], 0)
        self.assertEqual(s["durability"], 100)
        self.assertEqual(s["turns_left"], 12)
        self.assertEqual(s["quality"], 30)
        self.assertEqual(s["combo"], 0)
        self.assertEqual(s["phase"], "forge")
        self.assertEqual(s["last_event"], "")

        # Lv.2 (80 XP): 철갑 투구 해금 · 시작 품질 30+2=32
        b = self.prep("ws-lv2", craft_xp=80)
        t = self.all_text(self.post("제작 철갑 투구", b))
        self.assertIn("철갑 투구 제작 시작", t)
        self.assertEqual(self.get_player(b)["workshop_session"]["bp_id"], 3)
        self.assertEqual(self.get_player(b)["workshop_session"]["quality"], 32)

        # '공방 <번호>' / '제작 <공백 없는 이름>' 시작 별칭 — [v2.5.1] 도안 8 = 군량 40석
        c = self.prep("ws-lv3-iron", craft_xp=200, food=40, iron=1)
        r = self.post("공방 8", c)
        self.assertIn("칠성 보검 제작 시작", self.all_text(r))
        self.assertEqual(self.get_player(c)["workshop_session"]["bp_id"], 8)
        self.assertEqual(self.get_player(c)["workshop_session"]["quality"], 44, "30 + (3-1)*2 + 10 = 44")
        self.assertEqual(self.get_player(c)["food"], 0, "도안 8 군량 40석 차감")
        self.assertEqual(self.get_player(c)["iron"], 1, "현철 미소모")
        d = self.prep("ws-name", craft_xp=80)
        self.assertIn("철갑 투구 제작 시작", self.all_text(self.post("제작철갑투구", d)))
        self.assertEqual(self.get_player(d)["workshop_session"]["bp_id"], 3)

        # Lv.6 명장 + 군량 도안(8) 최대 시작 품질 = min(55, 30+10+10) = 50
        e = self.prep("ws-lv6", craft_xp=900, food=40)
        self.post("제작 8", e)
        self.assertEqual(self.get_player(e)["workshop_session"]["quality"], 50)
        for bp in samguk.WORKSHOP_BLUEPRINTS:
            self.assertLessEqual(30 + (6 - 1) * 2 + bp["legend_bonus"], 60)

    # ── 5. 군량 즉시 차감 · 포기 시 환불 없음 ────────────────────────────
    def test_v160_05_iron_cost_and_abandon_no_refund(self):
        self.assertEqual(samguk.WORKSHOP_BLUEPRINT_MAP[7]["cost_food"], 20)
        self.assertEqual(samguk.WORKSHOP_BLUEPRINT_MAP[8]["cost_food"], 40)
        uid = self.prep("ws-iron", craft_xp=200, food=60, iron=2, gold=1_000_000)
        r = self.post("제작 7", uid)
        t = self.all_text(r)
        self.assertIn("군량 20석을 즉시 투입", t)
        self.assertNotIn("현철 1개", t)
        self.assertNotIn("현철 부족", t)
        self.assertIn("환불되지 않습니다", t)
        self.assertEqual(self.get_player(uid)["food"], 40, "도안 7 군량 20석 차감")
        self.assertEqual(self.get_player(uid)["iron"], 2, "현철 미소모")
        self.assertEqual(self.get_player(uid)["workshop_session"]["bp_id"], 7)
        self.assertEqual(self.get_player(uid)["workshop_session"]["quality"], 42, "30 + (3-1)*2 + 8")

        # 공방 포기 — 세션만 정리, 군량·골드·XP·도감 그대로 (환불 없음)
        t = self.all_text(self.post("공방 포기", uid))
        self.assertIn("제작 포기", t)
        self.assertIn("환불되지 않습니다", t)
        p = self.get_player(uid)
        self.assertIsNone(p["workshop_session"])
        self.assertEqual(p["food"], 40, "군량 환불 없음 (40석에서 추가 차감 없음)")
        self.assertEqual(p["iron"], 2, "현철은 어느 단계에서도 소모되지 않음")
        self.assertEqual(p["gold"], 1_000_000)
        self.assertEqual(p["craft_xp"], 200, "포기는 숙련 XP를 주지도 빼지도 않음")
        self.assertEqual(p["craft_count"], 0)
        self.assertEqual(p["craft_codex"], {})

        # 제작 포기 별칭 + 군량 부족 거절 (도안 8 = 군량 40석 · 보유 40석 → 40 차감 후 0석)
        self.post("제작 8", uid)
        self.assertEqual(self.get_player(uid)["food"], 0)
        self.assertEqual(self.get_player(uid)["workshop_session"]["bp_id"], 8)
        t = self.all_text(self.post("제작 포기", uid))
        self.assertIn("환불되지 않습니다", t)
        self.assertIsNone(self.get_player(uid)["workshop_session"])
        self.assertEqual(self.get_player(uid)["food"], 0)
        t = self.all_text(self.post("제작 8", uid))
        self.assertIn("군량 부족", t)
        self.assertNotIn("현철 부족", t)
        self.assertIsNone(self.get_player(uid)["workshop_session"])
        self.assertEqual(self.get_player(uid)["food"], 0)
        self.assertEqual(self.get_player(uid)["iron"], 2)
        # 군량이 들지 않는 도안은 통과
        self.post("제작 1", uid)
        self.assertEqual(self.get_player(uid)["workshop_session"]["bp_id"], 1)

    # ── 6. 불리기 → 담금질 → 납품 전 구간 (적중/이탈/콤보/정답·오답 담금질) ──
    def test_v160_06_full_loop_combo_crack_and_quench(self):
        self.rng(0.5)  # 화로 돌풍 없음 · 모든 범위 중간값(냉각 28, 풀무 +145, 강타 +36, 정밀 +22)
        uid = self.prep("ws-loop")
        r = self.post("제작 1", uid)
        self.assertIn("제작 시작", self.all_text(r))
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")

        # ① 풀무: 600-28=572 → +145 = 717 (적정 680~760 안)
        t = self.all_text(self.post("공방 풀무", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 717)
        self.assertEqual(s["turns_left"], 11)
        self.assertIn("풀무질", t)
        self.assertIn("온도 +145℃", t)
        self.assertIn("717℃", t)

        # ② 강타(적중): 717-28=689 안 → 진척 +36 · 내구 -16 · 품질 +10 · 콤보 1
        r = self.post("공방 강타", uid)
        t = self.all_text(r)
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 689)
        self.assertEqual(s["progress"], 36)
        self.assertEqual(s["durability"], 84)
        self.assertEqual(s["quality"], 40)
        self.assertEqual(s["combo"], 1)
        self.assertEqual(s["turns_left"], 10)
        for x in ("적정 온도", "진척 +36", "내구 -16", "품질 +10", "콤보 1"):
            self.assertIn(x, t)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_forge.jpg")
        self.assertEqual(self.qr_labels(r), ["공방 풀무", "공방 조절", "공방 강타", "공방 정밀", "공방 식히기", "공방 포기"])

        # ③ 정밀(이탈): 689-28=661 < 680 → 진척 +22 · 내구 -14 · 품질 -3 · 콤보 초기화
        t = self.all_text(self.post("공방 정밀", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 661)
        self.assertEqual(s["progress"], 58)
        self.assertEqual(s["durability"], 70)
        self.assertEqual(s["quality"], 37)
        self.assertEqual(s["combo"], 0)
        for x in ("온도 이탈", "진척 +22", "내구 -14", "품질 -3", "콤보 초기화"):
            self.assertIn(x, t)

        # ④ 콤보 보너스: combo=1 → 정밀 +14 + min(10, 1*2) = +16
        self.edit_session(uid, temp=750, progress=70, quality=60, combo=1, durability=100, turns_left=10)
        t = self.all_text(self.post("공방 정밀", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 722)
        self.assertEqual(s["progress"], 92)
        self.assertEqual(s["durability"], 92)
        self.assertEqual(s["quality"], 76)
        self.assertEqual(s["combo"], 2)
        self.assertIn("품질 +16 (콤보 2)", t)

        # ⑤ 강타로 진척 완료 → 담금질 단계 전환 (workshop_quench 카드 + 안내 + 선택 버튼)
        r = self.post("공방 강타", uid)
        t = self.all_text(r)
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["phase"], "quench")
        self.assertEqual(s["progress"], 100)
        self.assertEqual(s["quality"], 90, "76 + (10 + min(10, 2*2)) = 90")
        self.assertEqual(s["durability"], 76)
        self.assertEqual(s["combo"], 3)
        self.assertEqual(s["turns_left"], 8)
        self.assertIn("담금질", t)
        self.assertIn("얼음처럼 찬 샘물", t, "청동 단도 힌트(찬물 연상)")
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_quench.jpg")
        self.assertEqual(self.qr_labels(r), ["찬물", "기름", "소금물", "공방 포기"])

        # 담금질 단계에서 불리기 명령은 턴을 쓰지 않고 안내만
        r = self.post("공방 강타", uid)
        s2 = self.get_player(uid)["workshop_session"]
        self.assertEqual(s2, s, "담금질 중 불리기 명령은 세션을 바꾸지 않음")
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_quench.jpg")

        # ⑥ 오답 담금질(기름) → 품질 90-10=80 → 명품! (3,500,000 + 최초 완성 1,000,000)
        gold_before = self.get_player(uid)["gold"]
        r = self.post("기름", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIsNone(p["workshop_session"])
        self.assertIn("미세 균열", t)
        self.assertIn("품질 -10", t)
        self.assertIn("명품", t)
        self.assertEqual(p["gold"] - gold_before, 3_500_000 + 1_000_000)
        self.assertEqual(p["craft_gold_today"], 3_500_000)
        self.assertEqual(p["craft_xp"], 45)
        self.assertEqual(p["craft_count"], 1)
        self.assertEqual(p["craft_legend_count"], 0)
        self.assertEqual(p["craft_codex"]["1"]["best_q"], 80)
        self.assertEqual(p["craft_codex"]["1"]["best_grade"], "명품")
        self.assertEqual(p["craft_codex"]["1"]["count"], 1)
        self.assertIs(p["craft_codex"]["1"]["first_rewarded"], True)
        self.assertIs(p["craft_codex"]["1"]["legend_rewarded"], False)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_legend.jpg")
        self.assertIn("350만 골드", t)
        self.assertIn("100만 골드", t)
        self.assertEqual(set(self.qr_labels(r)), {"제작 1", "공방", "공방 도감", "내정보"})

        # ⑦ 두 번째 제작 — 정답 담금질('공방 찬물') +15 → 65 상품, 최초 보너스 재지급 없음
        self.post("제작 1", uid)
        self.edit_session(uid, phase="quench", quality=50, progress=100, durability=100, turns_left=12, temp=720)
        gold_before = self.get_player(uid)["gold"]
        r = self.post("공방 찬물", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("완벽한 담금질", t)
        self.assertIn("품질 +15", t)
        self.assertIn("상품", t)
        self.assertNotIn("도감 최초 완성 보너스", t)
        self.assertEqual(p["gold"] - gold_before, 2_000_000, "최초 보너스 중복 지급 금지")
        self.assertEqual(p["craft_gold_today"], 5_500_000)
        self.assertEqual(p["craft_xp"], 45 + 30)
        self.assertEqual(p["craft_count"], 2)
        self.assertEqual(p["craft_codex"]["1"]["count"], 2)
        self.assertEqual(p["craft_codex"]["1"]["best_q"], 80, "더 높은 이전 기록 유지")
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")

    # ── 7. 조절·풀무·식히기·콤보 상한·품질 0 클램프 ────────────────────────
    def test_v160_07_forge_action_mechanics_and_clamps(self):
        self.rng(0.5)
        uid = self.prep("ws-mech")
        self.post("제작 1", uid)

        # 조절(중앙 미만): 690-28=662 → +65 → 720 (중앙 정확히, 범위 밖이라 품질 보정 없음)
        self.edit_session(uid, temp=690, quality=30, durability=100, progress=0, combo=0)
        t = self.all_text(self.post("공방 조절", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 720)
        self.assertEqual(s["quality"], 30)
        self.assertEqual(s["durability"], 100)
        self.assertIn("온도 +58℃", t)
        self.assertIn("720℃", t)

        # 조절(범위 안): 740-28=712(적정 680~760 안) → 품질 +2 · 712→720
        self.edit_session(uid, temp=740, quality=30)
        t = self.all_text(self.post("공방 조절", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 720)
        self.assertEqual(s["quality"], 32)
        self.assertIn("품질 +2", t)
        self.assertIn("이미 적정 온도", t)
        self.assertIn("온도 +8℃", t)

        # 조절(중앙 초과): 760-28=732 → -75 → 720 (중앙에서 멈춤)
        self.edit_session(uid, temp=760, quality=30)
        t = self.all_text(self.post("공방 조절", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 720)
        self.assertIn("온도 -12℃", t)

        # 조절 별칭 '불조절'
        self.edit_session(uid, temp=690, quality=30)
        self.assertIn("불 조절", self.all_text(self.post("공방 불조절", uid)))

        # 풀무 상한 클램프 1150
        self.edit_session(uid, temp=1100)
        t = self.all_text(self.post("공방 풀무", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 1150)
        self.assertIn("1150℃", t)

        # 식히기: 900-28=872 → -125 = 747 · 내구 +8 (50→58)
        self.edit_session(uid, temp=900, durability=50)
        t = self.all_text(self.post("공방 식히기", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 747)
        self.assertEqual(s["durability"], 58)
        self.assertIn("온도 -125℃", t)
        self.assertIn("내구 +8", t)

        # 식히기 하한 400 · 내구 100 상한
        self.edit_session(uid, temp=500, durability=100)
        t = self.all_text(self.post("공방 식히기", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 400)
        self.assertEqual(s["durability"], 100)
        self.assertIn("내구 +0", t)

        # 콤보 보너스 상한: combo=9 → 강타 +10 + min(10, 18) = +20
        self.edit_session(uid, temp=750, quality=70, combo=9, progress=0, durability=100, turns_left=10)
        t = self.all_text(self.post("공방 강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["quality"], 90)
        self.assertEqual(s["combo"], 10)
        self.assertIn("품질 +20 (콤보 10)", t)

        # 강타 이탈: 650-28=622 → 내구 -26 · 품질 -6 · 콤보 초기화 · 진척 +36
        self.edit_session(uid, temp=650, quality=50, combo=3, progress=10, durability=100, turns_left=10)
        t = self.all_text(self.post("공방 강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["durability"], 74)
        self.assertEqual(s["quality"], 44)
        self.assertEqual(s["combo"], 0)
        self.assertEqual(s["progress"], 46)
        for x in ("온도 이탈", "내구 -26", "품질 -6", "콤보 초기화"):
            self.assertIn(x, t)

        # 품질 0 하한 · 내구 하한 없음 확인
        self.edit_session(uid, temp=650, quality=4, combo=0, progress=0, durability=100, turns_left=10)
        self.post("공방 강타", uid)
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["quality"], 0)

    # ── 8. 내구 0 / 턴 0 강제 하품 ─────────────────────────────────────
    def test_v160_08_forced_hahpum_durability_and_turns(self):
        self.rng(0.5)

        # A) 내구 0 (품질 80이어도 35로 제한 → 하품)
        a = self.prep("ws-dur0")
        self.post("제작 1", a)
        self.edit_session(a, temp=650, durability=10, quality=80, progress=0)
        r = self.post("공방 강타", a)
        t = self.all_text(r)
        p = self.get_player(a)
        self.assertIsNone(p["workshop_session"])
        self.assertIn("하품", t)
        self.assertIn("부러", t)
        self.assertEqual(p["gold"], 500_000 + 1_000_000)
        self.assertEqual(p["craft_xp"], 10)
        self.assertEqual(p["craft_count"], 1)
        self.assertEqual(p["craft_legend_count"], 0)
        self.assertEqual(p["craft_codex"]["1"]["best_q"], 35)
        self.assertEqual(p["craft_codex"]["1"]["best_grade"], "하품")
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")

        # B) 진척은 다 찼지만 내구 0 → 담금질 없이 하품
        b = self.prep("ws-dur0b")
        self.post("제작 1", b)
        self.edit_session(b, temp=650, durability=10, quality=80, progress=95)
        t = self.all_text(self.post("공방 강타", b))
        p = self.get_player(b)
        self.assertIsNone(p["workshop_session"])
        self.assertIn("하품", t)
        self.assertEqual(p["craft_codex"]["1"]["best_q"], 35)

        # C) 턴 0 + 미완성 → 하품
        c = self.prep("ws-turn0")
        self.post("제작 1", c)
        self.edit_session(c, turns_left=1, progress=0, temp=750, durability=100, quality=30)
        t = self.all_text(self.post("공방 풀무", c))
        p = self.get_player(c)
        self.assertIsNone(p["workshop_session"])
        self.assertIn("하품", t)
        self.assertIn("남은 턴", t)
        self.assertEqual(p["gold"], 500_000 + 1_000_000)
        self.assertEqual(p["craft_xp"], 10)
        self.assertEqual(p["craft_codex"]["1"]["best_q"], 30)

        # D) 턴 0이 되는 마지막 행동으로 진척을 채우면 담금질로 진행
        d = self.prep("ws-turn0-ok")
        self.post("제작 1", d)
        self.edit_session(d, turns_left=1, progress=95, temp=750, durability=100, quality=30)
        r = self.post("공방 강타", d)
        s = self.get_player(d)["workshop_session"]
        self.assertIsNotNone(s)
        self.assertEqual(s["phase"], "quench")
        self.assertEqual(s["turns_left"], 0)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_quench.jpg")

    # ── 9. 등급 경계 · 전설 · 첫 전설 보너스 1회 · 명품/전설 카드 ──────────
    def test_v160_09_grades_legend_bonus_and_scene_cards(self):
        self.rng(0.5)
        expected = {0: "하품", 39: "하품", 40: "양품", 59: "양품", 60: "상품", 79: "상품",
                    80: "명품", 94: "명품", 95: "전설", 100: "전설"}
        for q, grade in expected.items():
            self.assertEqual(samguk.workshop_grade_for_quality(q)[0], grade, q)
        bases = {0: 500_000, 40: 1_200_000, 60: 2_000_000, 80: 3_500_000, 95: 6_000_000}
        for q, base in bases.items():
            self.assertEqual(samguk.workshop_grade_for_quality(q)[1], base, q)

        # 칠성 보검(군량 40 · 배율 2.10 · 전설 보너스 +10) — Lv.3, food 80 · iron 0
        uid = self.prep("ws-legend", craft_xp=200, food=80, iron=0, gold=0)
        t = self.all_text(self.post("제작 8", uid))
        self.assertIn("칠성 보검 제작 시작", t)
        self.assertIn("군량 40석을 즉시 투입", t)
        self.assertNotIn("현철", t)
        self.assertIn("도안 보너스 +10", t)
        p = self.get_player(uid)
        self.assertEqual(p["food"], 40)
        self.assertEqual(p["iron"], 0, "현철 없이도 제작 가능")
        self.assertEqual(p["workshop_session"]["quality"], 44)
        self.assertEqual(p["workshop_session"]["turns_left"], 15)

        # 첫 전설: 90 + 15 → 100(클램프) · 전설 · 6,000,000×2.10 = 12,600,000 + 최초완성 100만 + 첫전설 500만
        self.edit_session(uid, phase="quench", quality=90, progress=155)
        r = self.post("찬물", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIsNone(p["workshop_session"])
        self.assertIn("전설", t)
        self.assertIn("최종 품질 100/100 (전설)", t)
        self.assertIn("완벽한 담금질", t)
        self.assertIn("도감 최초 완성 보너스", t)
        self.assertIn("첫 전설 달성 보너스", t)
        self.assertIn("500만 골드", t)
        self.assertEqual(p["gold"], 12_600_000 + 1_000_000 + 5_000_000)
        self.assertEqual(p["craft_gold_today"], 12_600_000)
        self.assertEqual(p["craft_xp"], 200 + 65 + 15, "전설 65 + 특별 도안(군량) +15")
        self.assertEqual(p["craft_count"], 1)
        self.assertEqual(p["craft_legend_count"], 1)
        self.assertEqual(p["craft_codex"]["8"]["best_q"], 100)
        self.assertEqual(p["craft_codex"]["8"]["best_grade"], "전설")
        self.assertIs(p["craft_codex"]["8"]["first_rewarded"], True)
        self.assertIs(p["craft_codex"]["8"]["legend_rewarded"], True)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_legend.jpg")

        # 두 번째 전설: 95 + 15 → 100 클램프 · 12,600,000만 지급 (보너스 중복 없음)
        self.post("제작 8", uid)
        self.assertEqual(self.get_player(uid)["food"], 0, "두 번째 제작도 군량 40석 차감")
        self.assertEqual(self.get_player(uid)["iron"], 0)
        self.edit_session(uid, phase="quench", quality=95, progress=155)
        gold_before = self.get_player(uid)["gold"]
        r = self.post("공방 찬물", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertNotIn("첫 전설 달성 보너스", t)
        self.assertNotIn("도감 최초 완성 보너스", t)
        self.assertEqual(p["gold"] - gold_before, 12_600_000, "첫 전설 보너스는 도안당 1회")
        self.assertEqual(p["craft_gold_today"], 25_200_000)
        self.assertEqual(p["craft_xp"], 280 + 80)
        self.assertEqual(p["craft_legend_count"], 2)
        self.assertEqual(p["craft_count"], 2)
        self.assertEqual(p["craft_codex"]["8"]["count"], 2)
        self.assertIs(p["craft_codex"]["8"]["legend_rewarded"], True)

        # 명품 카드(workshop_legend) + 오답 하한 클램프(5 - 10 → 0 하품)
        b = self.prep("ws-myeongpum")
        self.post("제작 1", b)
        self.edit_session(b, phase="quench", quality=70)
        r = self.post("찬물", b)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_legend.jpg")
        self.assertEqual(self.get_player(b)["gold"], 3_500_000 + 1_000_000)
        self.assertIn("명품", self.all_text(r))

        c = self.prep("ws-floor")
        self.post("제작 1", c)
        self.edit_session(c, phase="quench", quality=5)
        t = self.all_text(self.post("소금물", c))
        self.assertIn("최종 품질 0/100 (하품)", t)
        self.assertEqual(self.get_player(c)["gold"], 500_000 + 1_000_000)

    # ── 10. 일일 5,000만 G 한도 · KST 날짜 리셋 · 한도 후 연습 제작 ─────────
    def test_v160_10_daily_cap_kst_rollover_and_practice(self):
        self.rng(0.5)
        today = samguk.today_kst(self.now)
        uid = self.prep("ws-cap", craft_date=today, craft_gold_today=49_500_000)

        # ① 상품(2,000,000) 중 남은 한도 500,000만 지급 + 최초 완성 1,000,000(한도 별도)
        self.post("제작 1", uid)
        self.edit_session(uid, phase="quench", quality=50)
        t = self.all_text(self.post("찬물", uid))
        p = self.get_player(uid)
        self.assertIn("일일 한도", t)
        self.assertIn("상품", t)
        self.assertEqual(p["gold"], 500_000 + 1_000_000)
        self.assertEqual(p["craft_gold_today"], 50_000_000)
        self.assertEqual(p["craft_xp"], 30)

        # ② 한도 소진 후 같은 날: 대금 0 G, 그래도 XP·도감은 그대로 쌓임
        self.post("제작 1", uid)
        self.edit_session(uid, phase="quench", quality=50)
        gold_before = self.get_player(uid)["gold"]
        t = self.all_text(self.post("찬물", uid))
        p = self.get_player(uid)
        self.assertIn("납품 대금: 0 G", t)
        self.assertEqual(p["gold"], gold_before)
        self.assertEqual(p["craft_gold_today"], 50_000_000)
        self.assertEqual(p["craft_xp"], 60, "한도 후에도 연습 제작 XP 지급")
        self.assertEqual(p["craft_count"], 2)
        self.assertEqual(p["craft_codex"]["1"]["count"], 2)

        # ③ 다른 도안 최초 완성은 한도 소진 중에도 +100만 보너스 + XP(60→90 → Lv.2 승급!)
        self.post("제작 2", uid)
        self.edit_session(uid, phase="quench", quality=60)
        gold_before = self.get_player(uid)["gold"]
        t = self.all_text(self.post("기름", uid))
        p = self.get_player(uid)
        self.assertEqual(p["gold"] - gold_before, 1_000_000, "최초 완성 보너스는 한도와 별도")
        self.assertEqual(p["craft_gold_today"], 50_000_000, "보너스는 일일 한도에 가산되지 않음")
        self.assertEqual(p["craft_xp"], 90)
        self.assertIn("장인 등급 상승! Lv.1 → Lv.2", t)

        # ④ KST 다음 날: 한도 리셋 → 다시 정상 지급
        self.now = samguk.now_ts() + 86400
        self.post("제작 1", uid)
        self.edit_session(uid, phase="quench", quality=50)
        gold_before = self.get_player(uid)["gold"]
        self.post("찬물", uid)
        p = self.get_player(uid)
        self.assertEqual(p["craft_date"], samguk.today_kst(self.now))
        self.assertEqual(p["gold"] - gold_before, 2_000_000)
        self.assertEqual(p["craft_gold_today"], 2_000_000)
        self.assertEqual(p["craft_xp"], 120)
        # 도움 함수 직접 확인
        self.assertEqual(samguk.workshop_daily_gold(p, self.now), (2_000_000, 48_000_000))
        self.assertEqual(samguk.workshop_daily_gold({"craft_date": "2000-01-01", "craft_gold_today": 9}, self.now),
                         (0, 50_000_000))

    # ── 11. 맨몸 단축 명령은 세션 활성 시에만 ────────────────────────────
    def test_v160_11_bare_aliases_only_with_active_session(self):
        self.rng(0.5)
        uid = self.prep("ws-bare")
        before = self.get_player(uid)
        for cmd in ("풀무", "강타", "정밀", "정밀타", "식히기", "찬물", "기름", "소금물", "불조절"):
            r = self.post(cmd, uid)
            self.assertEqual(self.all_text(r), samguk.FALLBACK_TEXT, f"{cmd}: 세션 없으면 폴백")
            self.assertEqual(self.qr_labels(r), [q["label"] for q in samguk.default_quick_replies()], cmd)
        after = self.get_player(uid)
        for k in ("gold", "iron", "craft_xp", "craft_count", "craft_codex", "workshop_session"):
            self.assertEqual(after[k], before[k], k)

        # '공방 포기'는 세션 없이도 안내, 세션은 만들지 않음
        self.assertIn("진행 중인 제작이 없습니다", self.all_text(self.post("공방 포기", uid)))
        self.assertIsNone(self.get_player(uid)["workshop_session"])
        # '공방 풀무'는 명시적 공방 명령 — 세션 없으면 입구 안내
        r = self.post("공방 풀무", uid)
        self.assertIn("명장 공방", self.all_text(r))
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")
        self.assertIsNone(self.get_player(uid)["workshop_session"])

        # 세션이 있으면 맨몸 단축 명령이 공방으로 라우팅
        self.post("제작 1", uid)
        self.edit_session(uid, temp=750)
        t = self.all_text(self.post("강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 722)
        self.assertEqual(s["progress"], 36)
        self.assertEqual(s["quality"], 40)
        self.assertEqual(s["combo"], 1)
        self.assertIn("강타", t)

        self.edit_session(uid, temp=750)
        self.post("정밀타", uid)
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["progress"], 58)
        self.assertEqual(s["combo"], 2)
        self.assertEqual(s["quality"], 56)

        self.edit_session(uid, temp=600)
        self.post("풀무", uid)
        self.assertEqual(self.get_player(uid)["workshop_session"]["temp"], 717)
        self.post("불조절", uid)
        self.edit_session(uid, temp=750)
        self.post("식히기", uid)
        self.assertLess(self.get_player(uid)["workshop_session"]["temp"], 750)

        # 담금질 단계에서는 맨몸 '찬물'이 납품으로 이어짐
        self.edit_session(uid, phase="quench", quality=50, progress=100)
        t = self.all_text(self.post("찬물", uid))
        self.assertIn("완벽한 담금질", t)
        p = self.get_player(uid)
        self.assertIsNone(p["workshop_session"])
        self.assertEqual(p["craft_count"], 1)

    # ── 12. 기존 명령 충돌 0 ─────────────────────────────────────────────
    def test_v160_12_zero_collision_with_existing_commands(self):
        self.rng(0.0)
        uid = self.prep("ws-collide", gold=100_000_000, troops=50, iron=20, food=100,
                        dragon_stone=10, craft_xp=300, enhance_level=0)
        cases = {
            "파방제작": "파방제작",
            "거래소": "웹 거래소",
            "군령": "군령",
            "영지쟁탈": "영지쟁탈",
        }
        for cmd, expect in cases.items():
            r = self.post(cmd, uid)
            t = self.all_text(r)
            self.assertIn(expect, t, cmd)
            self.assertNotIn("명장 공방 —", t, f"{cmd}: 공방 응답으로 오라우팅되면 안 됨")
            self.assertIsNone(self.get_player(uid)["workshop_session"], cmd)
        # 삭제된 명령은 공방 세션 없이 짧은 안내 한 줄
        for cmd in ("철강화", "숫돌", "의뢰", "토벌", "화계", "보급", "군량 환전",
                    "대장간", "현철", "채굴", "전쟁", "약탈"):
            t = self.all_text(self.post(cmd, uid))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertNotIn("명장 공방 —", t, cmd)
            self.assertIsNone(self.get_player(uid)["workshop_session"], cmd)
        self.assertEqual(self.get_player(uid)["craft_xp"], 300, "기존 명령은 숙련 XP를 건드리지 않음")
        # '제작' 단독은 이제 대장간이 아니라 명장 공방 입구
        t = self.all_text(self.post("제작", uid))
        self.assertIn("명장 공방", t)
        self.assertNotIn("대장간 — 현철", t)
        # [v2.5.0] 대장간 메뉴 삭제 — 정리 안내 한 줄
        r = self.post("대장간", uid)
        self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.qr_labels(r), ["튜토리얼", "내정보", "천하비무", "기록"])

        # 세션 활성 중에도 기존 명령은 그대로 동작하고 세션은 보존된다
        self.rng(0.5)
        b = self.prep("ws-collide2", gold=100_000_000, iron=20, craft_xp=0, enhance_level=0)
        self.post("제작 1", b)
        self.assertEqual(self.all_text(self.post("대장간", b)), samguk.REMOVED_FEATURE_TEXT)
        self.assertEqual(self.get_player(b)["workshop_session"]["bp_id"], 1)
        self.assertIn("골드", self.all_text(self.post("내정보", b)))
        self.assertEqual(self.get_player(b)["workshop_session"]["bp_id"], 1)
        self.assertIn("웹 거래소", self.all_text(self.post("거래소", b)))
        self.assertEqual(self.get_player(b)["workshop_session"]["bp_id"], 1)
        self.edit_session(b, temp=750)
        self.post("강타", b)
        self.assertEqual(self.get_player(b)["workshop_session"]["progress"], 36)
        self.assertEqual(self.all_text(self.post("철강화", b)), samguk.REMOVED_FEATURE_TEXT)
        s = self.get_player(b)["workshop_session"]
        self.assertIsNotNone(s, "삭제 명령 안내는 공방 세션을 지우지 않음")
        self.assertEqual(s["progress"], 36)
        r = self.post("공방", b)
        t = self.all_text(r)
        self.assertIn("불리는 중", t)
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop_forge.jpg")

    # ── 13. 화로 돌풍 3종 · 손상 세션 복원 · 구버전 플레이어 기본값 ──────────
    def test_v160_13_gust_events_resilience_and_normalize(self):
        uid = self.prep("ws-gust")
        self.post("제작 1", uid)

        # 돌풍 ① +60℃ (rng 0.0: 냉각 20 · 강타 +30 · 품질 +10 · 돌풍 확률 0.0<0.15 · 종류 0)
        self.rng(0.0)
        self.edit_session(uid, temp=730, quality=30, progress=0, durability=100, combo=0, turns_left=12)
        t = self.all_text(self.post("공방 강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 770, "730-20=710 +60 = 770")
        self.assertEqual(s["progress"], 30)
        self.assertEqual(s["quality"], 40)
        self.assertIn("화로 돌풍", t)
        self.assertIn("온도 +60℃", t)
        self.assertIn("화로 돌풍", s["last_event"])

        # 돌풍 ② -45℃ (냉각 0.5 · 강타 0.5 · 확률 0.1 · 종류 0.4 → 1)
        self.rng_seq(0.5, 0.5, 0.1, 0.4)
        self.edit_session(uid, temp=730, quality=30, progress=0, durability=100, combo=0, turns_left=12)
        t = self.all_text(self.post("공방 강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 657, "730-28=702 -45 = 657")
        self.assertEqual(s["progress"], 36)
        self.assertIn("찬 바람", t)
        self.assertIn("온도 -45℃", t)

        # 돌풍 ③ 품질 +4 (종류 0.8 → 2)
        self.rng_seq(0.5, 0.5, 0.1, 0.8)
        self.edit_session(uid, temp=730, quality=30, progress=0, durability=100, combo=0, turns_left=12)
        t = self.all_text(self.post("공방 강타", uid))
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 702)
        self.assertEqual(s["quality"], 44)
        self.assertIn("곱은 불꽃", t)
        self.assertIn("품질 +4", t)

        # 알 수 없는 인자 → 상태/입구 안내 (세션 유지)
        self.rng(0.5)
        t = self.all_text(self.post("제작 ???", uid))
        self.assertIn("알 수 없는 제작 명령", t)
        self.assertIsNotNone(self.get_player(uid)["workshop_session"])

        # 손상 세션(bp_id 999) → 조용히 정리하고 입구 카드
        self.set_player(uid, workshop_session={"bp_id": 999})
        r = self.post("공방", uid)
        self.assertIn("명장 공방", self.all_text(r))
        self.assertEqual(self.card_url(r), "https://samguk-bot-1.onrender.com/img/scene/workshop.jpg")
        self.assertIsNone(self.get_player(uid)["workshop_session"])

        # 망가진 수치 → 세션 정규화 (온도 400~1150 · 진척 0~target · 내구 0~100 · 품질 0~100 · 턴 0~max)
        self.set_player(uid, workshop_session={"bp_id": 1, "temp": 99999, "progress": 999, "durability": -5,
                                               "turns_left": 999, "quality": -3, "combo": -2, "phase": "???"})
        self.post("공방", uid)
        s = self.get_player(uid)["workshop_session"]
        self.assertEqual(s["temp"], 1150)
        self.assertEqual(s["progress"], 100)
        self.assertEqual(s["durability"], 0)
        self.assertEqual(s["turns_left"], 12)
        self.assertEqual(s["quality"], 0)
        self.assertEqual(s["combo"], 0)
        self.assertEqual(s["phase"], "forge")

        # 구버전 플레이어에 v1.6.0 기본값만 채워지고 기존 필드는 불변
        legacy = {"name": "옛장수", "gold": 12_345_678, "iron": 7, "food": 9, "enhance_level": 3,
                  "territories": {"형주": 2}, "weapon": "청룡언월도", "faction": "촉(蜀)"}
        snapshot = dict(legacy)
        p = samguk.normalize_player(legacy, self.now)
        for k, v in snapshot.items():
            self.assertEqual(p[k], v, f"기존 필드 불변: {k}")
        self.assertEqual(p["craft_xp"], 0)
        self.assertEqual(p["craft_date"], "")
        self.assertEqual(p["craft_gold_today"], 0)
        self.assertEqual(p["craft_count"], 0)
        self.assertEqual(p["craft_legend_count"], 0)
        self.assertEqual(p["craft_codex"], {})
        self.assertIsNone(p["workshop_session"])
        # 손상 타입도 안전 정규화
        bad = samguk.normalize_player({"name": "x", "craft_xp": "-50", "craft_gold_today": "NaN",
                                       "craft_codex": [], "workshop_session": "oops"}, self.now)
        self.assertEqual(bad["craft_xp"], 0)
        self.assertEqual(bad["craft_gold_today"], 0)
        self.assertEqual(bad["craft_codex"], {})
        self.assertIsNone(bad["workshop_session"])

    # ── 14. 비밀 누설 0 · 튜토리얼 · 폴백 · 공개 라우트 ─────────────────────
    def test_v160_14_no_secret_leaks_tutorial_and_public_routes(self):
        self.rng(0.5)
        uid = self.prep("ws-leak", craft_xp=200, iron=2)
        secrets = ("옥새", "낡은 지도", "trade_secret", "gunryeong_hash", "imperial_seal")
        seen = []

        def _check(r, tag, words=secrets):
            raw = json.dumps(r, ensure_ascii=False)
            for bad in words:
                self.assertNotIn(bad, raw, f"{tag}: 비밀 누설 {bad}")
            seen.append(tag)

        _check(self.post("공방", uid), "공방")
        _check(self.post("공방 도감", uid), "공방 도감")
        _check(self.post("제작 1", uid), "제작 1")
        _check(self.post("공방 풀무", uid), "공방 풀무")
        self.edit_session(uid, temp=750, progress=95, durability=100, quality=30, turns_left=10)
        _check(self.post("공방 강타", uid), "공방 강타 -> 담금질")
        _check(self.post("찬물", uid), "찬물 완성")
        _check(self.post("공방 도감", uid), "공방 도감 2")
        _check(self.post("공방 포기", uid), "공방 포기")
        # 튜토리얼은 기존 '낡은 지도'(대장간 항목명)만 있고 '옥새' 계열은 0
        _check(self.post("튜토리얼", uid), "튜토리얼", ("옥새", "trade_secret", "gunryeong_hash", "imperial_seal"))
        _check(self.post("없는군령xyz", uid), "폴백")
        self.assertEqual(len(seen), 10)

        # [v2.8.1] 은우님 원문 튜토리얼은 2말풍선(각 1,000자 이내) — 비밀 단어 없음
        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2)
        tut_join = "\n".join(tut)
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        self.assertNotIn("옥새", tut_join)
        for core in ("검강화", "파방강화", "천하비무", "영지점령", "환생", "장군 훈련"):
            self.assertIn(core, tut_join)
        # 폴백 도움말에 명장 공방
        self.assertEqual(samguk.FALLBACK_TEXT, "주군, 정해지지 않은 군령입니다.")

        # /health · /지도 · /거래소 공개 라우트
        rawh = self.client.get("/health").get_data(as_text=True)
        h = json.loads(rawh)
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["scenes"], 18)
        self.assertGreaterEqual(h["players"], 1)
        for bad in secrets:
            self.assertNotIn(bad, rawh, f"/health 누설: {bad}")
        for path in ("/지도", "/거래소"):
            r = self.client.get(path, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, path)
            body = r.get_data(as_text=True)
            for bad in secrets:
                self.assertNotIn(bad, body, f"{path} 누설: {bad}")
        r_img = self.client.get("/img/scene/workshop.jpg")
        self.assertEqual(r_img.status_code, 200)
        self.assertEqual(r_img.mimetype, "image/jpeg")
        self.assertEqual(len(r_img.data), os.path.getsize(os.path.join(samguk.SCENE_IMG_DIR, "workshop.jpg")))



# ══════════════════════════════════════════════════════════════════════════════
class TestV170TroopClasses(SamgukTestCase):
    """[v1.7.0 → v2.5.0] 병종 분배·삼각상성 제거 — 병력은 단일 정수.

    · 병종 칸(troops_spear/shield/archer/reserve)과 1회성 마이그레이션은 데이터 보존용으로만 남는다(무손실·멱등).
    · '병력'은 단순 보유 수 표시, '병종'·'편성'·'병력현황'·'재배치'·'창병/방패병/궁수 <N>' 등은 정리 안내 한 줄.
    · 승률 보정은 항상 0.0%p — 영지쟁탈·옥새 쟁탈 계산에서 삼각상성 가산 없음.
    · 모병·군량 병력은 총병력(troops)과 예비 칸에 함께 합산되고 화면에는 단일 병력만 보인다.
    """

    def _new(self, uid, **fields):
        self.post("내정보", uid)
        if fields:
            self.set_player(uid, **fields)
        return self.get_player(uid)

    def _set_troops(self, uid, spear=0, shield=0, archer=0, reserve=0, **extra):
        total = spear + shield + archer + reserve
        self.set_player(uid, troops=total, troops_spear=spear, troops_shield=shield,
                        troops_archer=archer, troops_reserve=reserve, **extra)

    @staticmethod
    def _p(troops=0, spear=0, shield=0, archer=0, reserve=0, enhance_level=0, tier=1, territories=None):
        return {
            "troops": troops, "troops_spear": spear, "troops_shield": shield,
            "troops_archer": archer, "troops_reserve": reserve,
            "troops_migrated_v170": True, "enhance_level": enhance_level, "tier": tier,
            "territories": dict(territories or {}),
        }

    @staticmethod
    def _qr_labels(data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    def _legacy_player(self, name, troops, gold=12_345_678):
        """v1.6.0 이전 저장 형식 — 병종 칸·마이그레이션 플래그가 없는 플레이어."""
        p = samguk.new_player(name, self.now)
        for k in ("troops_spear", "troops_shield", "troops_archer", "troops_reserve",
                  samguk.TROOP_MIGRATION_FLAG):
            p.pop(k, None)
        p["troops"] = troops
        p["gold"] = gold
        return p

    # ── 01: 데이터 스키마 보존 + 상성 0.0 고정 ────────────────────────────────
    def test_v170_01_schema_migration_once_lossless_and_idempotent(self):
        np = samguk.new_player("신규장수", self.now)
        for k in ("troops_spear", "troops_shield", "troops_archer", "troops_reserve"):
            self.assertEqual(np[k], 0, k)
        self.assertIs(np[samguk.TROOP_MIGRATION_FLAG], True)

        # 구버전 저장 형식(병종 칸·플래그 없음): 총 병력 전부 → 창병 칸에 보존, 손실 0
        legacy = {"name": "구장수", "gold": 777, "troops": 37, "territories": {"형주": 2}}
        p = samguk.normalize_player(legacy, self.now)
        self.assertEqual(p["troops_spear"], 37)
        self.assertEqual((p["troops_shield"], p["troops_archer"], p["troops_reserve"]), (0, 0, 0))
        self.assertEqual(p["troops"], 37, "한 명도 손실 없음")
        self.assertIs(p[samguk.TROOP_MIGRATION_FLAG], True)
        self.assertEqual(p["gold"], 777, "다른 자산 불변")

        # 두 번째 normalize: 기존 병종 칸을 절대 덮어쓰지 않는다 (멱등)
        p.update({"troops_spear": 30, "troops_shield": 5, "troops_archer": 3, "troops_reserve": 2, "troops": 40})
        q = samguk.normalize_player(dict(p), self.now)
        self.assertEqual((q["troops_spear"], q["troops_shield"], q["troops_archer"], q["troops_reserve"]),
                         (30, 5, 3, 2))
        self.assertEqual(q["troops"], 40)

        # 음수·비정수 정화 후 합계 동기화
        dirty = {"troops": 3, "troops_spear": -5, "troops_shield": "abc", "troops_archer": 3.0,
                 "troops_reserve": None, "troops_migrated_v170": True}
        d = samguk.normalize_player(dirty, self.now)
        self.assertEqual((d["troops_spear"], d["troops_shield"], d["troops_archer"], d["troops_reserve"]),
                         (0, 0, 3, 0))
        self.assertEqual(d["troops"], 3)

        # 상성 보정은 항상 0.0 · 문구는 빈 문자열
        self.assertEqual(samguk.troop_matchup_bonus_pct(self._p(troops=100, spear=100),
                                                        self._p(troops=100, shield=100)), 0.0)
        self.assertEqual(samguk.troop_matchup_line(self._p(troops=100, spear=100),
                                                   self._p(troops=100, shield=100)), "")
        self.assertEqual(samguk.sync_troops_total(
            {"troops_spear": 10, "troops_shield": -2, "troops_archer": 4, "troops_reserve": 5, "troops": 0}), 19)

    # ── 02: 실제 저장파일 + webhook 마이그레이션 영속화 (무손실) ─────────────
    def test_v170_02_webhook_migrates_legacy_save_persists_and_keeps_breakdown(self):
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "old1": self._legacy_player("노장", 37),
                "old2": self._legacy_player("신병", 64, gold=999),
            }, f, ensure_ascii=False)
        t = self.all_text(self.post("내정보", "old1"))
        self.assertIn("병력 37명", t)
        saved = self.load_save()
        self.assertEqual(samguk.player_count(saved), 2, "플레이어 기록 유지(초기화 없음)")
        o1 = saved["old1"]
        self.assertEqual((o1["troops"], o1["troops_spear"], o1["troops_shield"], o1["troops_archer"], o1["troops_reserve"]),
                         (37, 37, 0, 0, 0))
        self.assertIs(o1[samguk.TROOP_MIGRATION_FLAG], True)
        self.assertEqual(o1["gold"], 12_345_678, "골드·기존 기록 불변")
        self.assertEqual(saved["old2"]["troops"], 64, "다른 유저 병력 보존")

        # 읽기 전용 재정규화는 멱등 — 병종 칸 데이터 보존
        before = json.dumps(self.get_player("old1"), sort_keys=True, ensure_ascii=False)
        self.post("내정보", "old1")
        after = json.dumps(self.get_player("old1"), sort_keys=True, ensure_ascii=False)
        self.assertEqual(before, after, "읽기 전용 재정규화는 멱등")
        o1 = self.get_player("old1")
        self.assertEqual(o1["troops_spear"], 37)
        self.assertEqual(o1["troops"], 37)

        # 두 번째 구버전 유저도 자기 차례에 무손실 마이그레이션
        self.post("내정보", "old2")
        o2 = self.get_player("old2")
        self.assertEqual((o2["troops"], o2["troops_spear"]), (64, 64))
        self.assertEqual(o2["gold"], 999)

    # ── 03: 모병·군량 병력 → 총병력 단일 표시, 기존 예비 칸에 합산 ───────────
    def test_v170_03_recruit_and_food_troops_go_to_reserve(self):
        uid = "v170-rec"
        self.post("내정보", uid)
        r = self.post("모병", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertEqual(p["troops"], 10)
        self.assertEqual((p["troops_reserve"], p["troops_spear"], p["troops_shield"], p["troops_archer"]),
                         (10, 0, 0, 0), "내부 예비 칸에 합산(데이터 보존)")
        self.assertIn("보유 병력: 10명", t)
        for gone in ("미배치", "창병", "방패병", "궁수"):
            self.assertNotIn(gone, t)
        self.assertEqual(self._qr_labels(r), ["병력", "모병", "군량", "내정보"])

        self.set_player(uid, gold=20_000_000)
        self.post("모병 30", uid)
        p = self.get_player(uid)
        self.assertEqual((p["troops"], p["troops_reserve"], p["gold"]), (40, 40, 5_000_000))

        # 군량 병력: 20석 → 총병력 +10명
        self.set_player(uid, food=49)
        r2 = self.post("군량 병력", uid)
        t2 = self.all_text(r2)
        p = self.get_player(uid)
        self.assertEqual((p["troops"], p["troops_reserve"], p["food"]), (50, 50, 29))
        self.assertIn("병력 +10명", t2)
        self.assertIn("보유 병력: 50명", t2)
        for gone in ("미배치", "창병", "방패병", "궁수"):
            self.assertNotIn(gone, t2)
        self.assertEqual(self._qr_labels(r2), ["병력", "모병", "군량", "내정보"])

        # 별칭 '/둔전 모병'도 동일
        self.set_player(uid, food=40)
        self.post("/둔전 모병", uid)
        p = self.get_player(uid)
        self.assertEqual((p["troops"], p["troops_reserve"], p["food"]), (60, 60, 20))
        # 군량 부족 거절은 상태 무변 (19석 < 20석)
        self.set_player(uid, food=19)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        t_lack = self.all_text(self.post("군량 병력", uid))
        self.assertIn("군량이 부족합니다", t_lack)
        self.assertIn("20석이 필요", t_lack)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)

    # ── 04: 병종 배치 계열 삭제 — 정리 안내만, 상태·저장 칸 불변 ─────────────
    def test_v170_04_assign_commands_aliases_bare_info_and_errors(self):
        uid = "v170-asg"
        self.post("내정보", uid)
        self._set_troops(uid, spear=40, shield=30, archer=20, reserve=10)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        cmds = ("창병 10", "방패병 20", "궁수 5명", "배치 창병 5", "분배 방패병 5", "창병배치 5",
                "방패병배치 3", "궁수배치 2", "창병 모두", "창병 올인", "궁수 다", "방패병 전부",
                "창병", "방패병", "궁수", "방패병 999", "궁수 abc", "배치 창병")
        for cmd in cmds:
            r = self.post(cmd, uid)
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self._qr_labels(r), ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
            self.assertEqual(self.cards(r), [], cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before,
                         "병종 분배 명령은 상태·저장 칸을 바꾸지 않는다")
        p = self.get_player(uid)
        self.assertEqual((p["troops_spear"], p["troops_shield"], p["troops_archer"], p["troops_reserve"], p["troops"]),
                         (40, 30, 20, 10, 100), "기존 병종 칸 데이터 보존")

    # ── 05: '병력' 단일 정수 표시 · 별칭·재배치 삭제 · 내정보 한 줄 ─────────
    def test_v170_05_reset_menu_aliases_and_myinfo_line(self):
        uid = "v170-menu"
        self.post("내정보", uid)
        self._set_troops(uid, spear=40, shield=30, archer=20, reserve=10)
        r = self.post("병력", uid)
        t = self.all_text(r)
        self.assertIn("⚔️ 보유 병력: 100명", t)
        for gone in ("창병", "방패병", "궁수", "미배치", "삼각상성", "병종 분배"):
            self.assertNotIn(gone, t, gone)
        self.assertEqual(self._qr_labels(r), ["모병", "군량 병력", "군량", "내정보"])
        before = json.dumps(self.get_player(uid), sort_keys=True)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "병력 메뉴는 읽기 전용")

        # 별칭·재배치·초기화 계열은 정리 안내
        for alias in ("병종", "편성", "병력현황", "병력 재배치", "재배치", "병종 초기화", "병력 초기화"):
            expected = samguk.REMOVED_FEATURE_TEXT
            self.assertEqual(self.all_text(self.post(alias, uid)), expected, alias)
        # '/병력'은 슬래시 입력 허용 — compact '병력'으로 단일 표시
        self.assertIn("보유 병력: 100명", self.all_text(self.post("/병력", uid)))
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)

        # 내정보 한 줄 — 병력 수만, 병종 상세 없음
        info = self.all_text(self.post("내정보", uid))
        self.assertIn("병력 100명", info)
        for gone in ("창병 40", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(gone, info)

        # 병력 0
        self._set_troops(uid)
        t0 = self.all_text(self.post("병력", uid))
        self.assertIn("보유 병력: 0명", t0)
        self.assertNotIn("창병", t0)

    # ── 06: 삼각상성 공식 제거 — 어떤 구성에서도 0.0%p ───────────────────────
    def test_v170_06_matchup_formula_exact(self):
        P = self._p
        for my_kw, op_kw in ((dict(spear=100), dict(shield=100)),
                             (dict(shield=100), dict(archer=100)),
                             (dict(archer=100), dict(spear=100)),
                             (dict(spear=50, shield=50), dict(shield=50, archer=50))):
            a = P(troops=100, **my_kw)
            d = P(troops=100, **op_kw)
            self.assertEqual(samguk.troop_matchup_bonus_pct(a, d), 0.0, (my_kw, op_kw))
            self.assertEqual(samguk.troop_matchup_bonus_pct(d, a), 0.0, (op_kw, my_kw))
            self.assertEqual(samguk.troop_matchup_line(a, d), "")
        for s in range(0, 101, 25):
            my = P(troops=100, spear=s, shield=100 - s)
            op = P(troops=100, shield=s, archer=100 - s)
            self.assertEqual(samguk.troop_matchup_bonus_pct(my, op), 0.0)
        # 상수·헬퍼는 데이터 호환으로 남되 계산에는 쓰이지 않는다
        self.assertEqual(samguk.TROOP_MATCHUP_MAX_PCT, 10.0)
        self.assertEqual(samguk.troop_counts(P(troops=100, spear=40, shield=30, archer=20, reserve=10)),
                         {"창병": 40, "방패병": 30, "궁수": 20, "미배치": 10})

    # ── 07: calc_power 불변 — 병종 무관 병사당 10점 ─────────────────────────
    def test_v170_07_calc_power_unchanged_ten_per_soldier_regardless_of_class(self):
        P = self._p
        for kw in (dict(spear=100), dict(shield=100), dict(archer=100), dict(reserve=100),
                   dict(spear=40, shield=30, archer=20, reserve=10)):
            self.assertEqual(samguk.calc_power(P(troops=100, **kw)), 1000, kw)
        self.assertEqual(samguk.calc_power(P(troops=100, spear=100, enhance_level=3, tier=1)), 1045)
        self.assertEqual(samguk.calc_power(P(troops=100, spear=100, enhance_level=2, tier=2)), 1050)
        self.assertEqual(samguk.calc_power(P(troops=100, spear=100, territories={"형주": 2})), 1050)

    # ── 08: 영지쟁탈 — 상성 가산 없음 · 20~80% 클램프 유지 ──────────────────
    def test_v170_08_contest_applies_matchup_and_zero_secret_leak(self):
        a = self._p(troops=100, spear=100, territories={"수춘": 1})
        d = self._p(troops=100, shield=100, territories={"형주": 1})
        self.assertEqual(samguk.territory_contest_chance(a, d, 1), (50.0, 50.0, 0.0),
                         "병종 상성 제거 — 창병 vs 방패병도 50%")
        self.assertEqual(samguk.territory_contest_chance(d, a, 1), (50.0, 50.0, 0.0))
        # 요새 차감: 50 - 12 = 38
        self.assertEqual(samguk.territory_contest_chance(a, d, 5), (38.0, 50.0, 12.0))
        # 최종 20~80% 클램프 유지
        strong = self._p(troops=1000, spear=1000)
        weak = self._p(troops=10, shield=10)
        c_hi, b_hi, _ = samguk.territory_contest_chance(strong, weak, 1)
        self.assertEqual((b_hi, c_hi), (85.0, 80.0))
        c_lo, b_lo, _ = samguk.territory_contest_chance(weak, strong, 10)
        self.assertEqual((b_lo, c_lo), (25.0, 20.0))
        res_only = self._p(troops=100, reserve=100, territories={"수춘": 1})
        self.assertEqual(samguk.territory_contest_chance(res_only, d, 1)[:2], (50.0, 50.0))

        # 실제 라우트: 같은 전투력 50%에서 roll 0.45 → 승리, 응답에 병종 상성 문구·비밀 없음
        self.post("내정보", "c-att")
        self.post("내정보", "c-def")
        self._set_troops("c-att", spear=100, gold=50_000_000, enhance_level=0, territories={},
                         contest_date="", contest_count=0)
        self._set_troops("c-def", shield=100, gold=0, enhance_level=0, territories={"형주": 1})
        self.rng(0.45)
        t = self.all_text(self.post("영지쟁탈 형주", "c-att"))
        self.assertIn("영지쟁탈 승리", t)
        for bad in ("병종 상성", "창병", "방패병", "궁수", "삼각상성", "옥새", "인장", "봉인"):
            self.assertNotIn(bad, t, bad)
        self.assertEqual(self.get_player("c-att")["territories"].get("형주"), 1)

    # ── 09: 전쟁 삭제 후 — war_win_chance 내부 함수 보존 · 연습전 안내 ───────
    def test_v170_09_war_applies_matchup_clamped_and_zero_secret_leak(self):
        self.assertEqual(samguk.war_win_chance(50, 50), 0.5)
        self.assertEqual(samguk.war_win_chance(200, 0), 0.8)
        self.assertEqual(samguk.war_win_chance(0, 200), 0.2)
        self.assertEqual(samguk.troop_matchup_bonus_pct(self._p(troops=50, spear=50),
                                                        self._p(troops=50, shield=50)), 0.0)
        self.post("내정보", "w-a")
        self.post("내정보", "w-b")
        b_name = self.get_player("w-b")["name"]
        for cmd in (f"전쟁 {b_name}", "연습전"):
            t = self.all_text(self.post(cmd, "w-a"))
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            for bad in ("병종 상성", "승률", "옥새", "인장", "봉인", "흔적"):
                self.assertNotIn(bad, t, bad)

    # ── 10: 비밀 전국옥새 쟁탈 — 상성 가산 없이 20~95% 클램프 ──────────────
    def test_v170_10_seal_challenge_applies_matchup_before_cap(self):
        P = self._p
        self.assertEqual(samguk.seal_win_chance(P(troops=100, spear=100), P(troops=100, shield=100), 0),
                         (50.0, 50.0, 0))
        self.assertEqual(samguk.seal_win_chance(P(troops=100, shield=100), P(troops=100, spear=100), 0),
                         (50.0, 50.0, 0))
        # 피로도 합산: 50 + 15 = 65
        self.assertEqual(samguk.seal_win_chance(P(troops=100, spear=100), P(troops=100, shield=100), 3),
                         (65.0, 50.0, 15))
        strong = P(troops=1000, spear=1000, enhance_level=20, territories={"형주": 10})
        self.assertEqual(samguk.seal_win_chance(strong, P(troops=0), 6)[0], 95.0)
        c_cap2, b_cap2, _ = samguk.seal_win_chance(strong, P(troops=10, shield=10), 6)
        self.assertEqual(b_cap2, 85.0)
        self.assertEqual(c_cap2, 95.0, "상한 95% 유지")

        # 실제 라우트: 전투력 동일 · 상성 없음 50% → roll 0.45 승리
        self.post("내정보", "s-held")
        self.post("내정보", "s-chall")
        wk_key = samguk.kst_week_key(self.now)
        self._set_troops("s-held", shield=100, gold=50_000_000, enhance_level=0, territories={"형주": 1},
                         seal_initial_notice=False, seal_reward_notice=False, seal_lost_notice=None,
                         seal_defend_notice=False)
        self._set_troops("s-chall", spear=100, gold=0, enhance_level=0, territories={"수춘": 1}, week_key=wk_key)

        def _mut(db):
            seal = db.get("imperial_seal")
            self.assertIsInstance(seal, dict)
            seal.update({
                "holder_uid": "s-held", "territory": "형주", "location_version": 1,
                "acquired_at": self.now, "last_moved_at": self.now, "fatigue_defenses": 0,
                "shield_until": 0, "last_reward_week": "2099-W01", "history_count": 0,
                "discoveries": {"s-chall": {"location_version": 1, "revealed_at": self.now, "retry_after": 0}},
            })
            for p in samguk.player_values(db):
                p["seal_initial_notice"] = False
                p["seal_reward_notice"] = False
                p["seal_lost_notice"] = None
                p["seal_defend_notice"] = False

        self.edit_db(_mut)
        self.rng(0.45)
        t = self.all_text(self.post("흔적 추적", "s-chall"))
        self.assertIn("옥새를 보유중입니다.", t)
        seal = self.load_save()["imperial_seal"]
        self.assertEqual(seal["holder_uid"], "s-chall")
        self.assertEqual(self.get_player("s-held")["gold"], 45_000_000, "탈취 10% = 500만")
        self.assertEqual(self.get_player("s-chall")["gold"], 5_000_000)

    # ── 11: 명령 라우팅 비충돌 ─────────────────────────────────────────────
    def test_v170_11_routing_no_collision_with_existing_and_secret_commands(self):
        uid = "v170-route"
        other = "v170-route2"
        self.post("내정보", uid)
        self.post("내정보", other)
        self._set_troops(uid, reserve=30)

        def _seal_holder():
            def _m(db):
                db["imperial_seal"]["holder_uid"] = other
                db["imperial_seal"]["discoveries"] = {}
            self.edit_db(_m)
        _seal_holder()

        t = self.all_text(self.post("거래소", uid))
        self.assertIn("웹 거래소", t)
        t = self.all_text(self.post("공방", uid))
        self.assertIn("명장 공방", t)
        t = self.all_text(self.post("제작", uid))
        self.assertIn("명장 공방", t)
        t = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("영지쟁탈", t)
        # 삭제된 전쟁·약탈·병종 분배는 정리 안내
        for cmd in ("전쟁", "약탈", "창병 10", "병력 재배치", "병종"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        # 비밀(전국옥새) 명령 — 기존 비밀 응답 그대로
        self.assertIn("지도의 흔적이 없습니다", self.all_text(self.post("흔적 추적", uid)))
        self.assertIn("낡은 지도가 없습니다", self.all_text(self.post("지도 펼치기", uid)))
        self.assertNotIn("옥새", self.all_text(self.post("옥새 은닉 형주", uid)))
        self.assertNotIn("옥새", self.all_text(self.post("옥새", uid)))
        # 군량 병력은 군량 핸들러 (군량 0 → 부족 안내)
        self.assertIn("군량이 부족합니다", self.all_text(self.post("군량 병력", uid)))
        # 병력 단일 표시 — 저장 칸은 그대로
        self.assertIn("보유 병력: 30명", self.all_text(self.post("병력", uid)))
        p = self.get_player(uid)
        self.assertEqual((p["troops_reserve"], p["troops"]), (30, 30))

    # ── 12: 공개 라우트 · 병력 명령 · 튜토리얼 비밀 누설 0 ─────────────────
    def test_v170_12_zero_secret_leaks_public_routes_and_troop_commands(self):
        uid = "v170-leak"
        self.post("내정보", uid)
        self._set_troops(uid, spear=40, shield=30, archer=20, reserve=10, mystery_maps=1,
                         gunryeong_hash="x", gunryeong_salt="y")
        banned = ("옥새", "전국", "인장", "imperial_seal", "holder", "seal", "낡은 지도", "discoveries",
                  "fatigue", "mystery", "trade_secret", "gunryeong_hash", "gunryeong_salt")

        def _scan_public(text, tag):
            for bad in banned:
                if bad == "holder":
                    probe = re.sub("placeholder", "", text, flags=re.IGNORECASE)
                    self.assertNotIn("holder", probe, f"{tag} 누설: holder")
                else:
                    self.assertNotIn(bad, text, f"{tag} 누설: {bad}")

        rawh = self.client.get("/health").get_data(as_text=True)
        h = json.loads(rawh)
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["storage_ok"], True)
        _scan_public(rawh, "/health")
        for path in ("/지도", "/거래소"):
            r = self.client.get(path, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, path)
            _scan_public(r.get_data(as_text=True), path)

        # 병력 관련 명령 응답에도 비밀 단서 0
        cmds = ("병력", "병종", "편성", "병력현황", "창병", "방패병", "궁수",
                "창병 5", "방패병 5", "궁수 5", "병력 재배치", "모병", "군량 병력", "내정보")
        troop_banned = tuple(b for b in banned if b != "낡은 지도")
        for cmd in cmds:
            raw = json.dumps(self.post(cmd, uid), ensure_ascii=False)
            for bad in troop_banned:
                self.assertNotIn(bad, raw, f"{cmd}: 비밀 누설 {bad}")

        # 튜토리얼: '옥새' 계열 0 + [v2.8.1] 말풍선 2개(각 1,000자 이내), 병종 상성 없음
        tut_data = self.post("튜토리얼", uid)
        tut_raw = json.dumps(tut_data, ensure_ascii=False)
        for bad in ("옥새", "전국", "인장", "imperial_seal", "holder", "seal", "discoveries", "fatigue", "mystery"):
            self.assertNotIn(bad, tut_raw, f"튜토리얼 누설: {bad}")
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual(len(bubbles), 2)
        for b in bubbles:
            self.assertLessEqual(len(b), 1000)
        self.assertIn("병력", bubbles[0])
        self.assertNotIn("삼각상성", "\n".join(bubbles))


# ══════════════════════════════════════════════════════════════════════════════
class TestV181ArenaRig(SamgukTestCase):
    """[v1.8.1] /전장 캔버스 무장 캐릭터 리그 — 파이터 메타(무기 계열·2티어·강화·장군/등급·세력·cue 종류).
    서버는 리그 렌더링에 필요한 공개 메타만 내보내며 어떤 비밀도 새지 않는다.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 22, 0, 0)
        samguk.now_ts = lambda: self.now

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302, "전장 로그인 성공")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"]

    def _seed_gunryeong(self, uid="u1", pw="pw-1515"):
        self.post("군령 " + pw, uid)
        return self.get_player(uid)["name"], pw

    def _give_general(self, uid, gname, stars=0, level=1, active=True):
        def _mut(db):
            p = db[uid]
            p.setdefault("generals", {})[gname] = {"stars": stars, "level": level, "xp": 0}
            if active:
                p["active_general"] = gname
        self.edit_db(_mut)

    # ── 01: 버전 · 파이터 리그 메타(내 편 + 상대) · cue_kind · 0 비밀 누설 ──────
    def test_v181_01_fighter_rig_metadata_and_cue_kind(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        self._give_general("u1", "여포", stars=2, level=10)
        self.set_player("u1", faction="촉(蜀)", weapon="염제방천화극", tier=2, enhance_level=20)
        c, csrf = self._arena_client(name, pw)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        # 내 리그 메타 (대기 화면에서도 내 무장이 서 있음)
        rig = st["state"]["me"]["rig"]
        self.assertEqual(rig["general_name"], "여포")
        self.assertEqual(rig["general_grade"], "천하무쌍")
        self.assertEqual(rig["weapon_base"], "방천화극")
        self.assertEqual(rig["weapon_name"], "염제방천화극")
        self.assertTrue(rig["is_t2"])
        self.assertEqual(rig["enhance_level"], 20)
        self.assertEqual(rig["faction"], "군웅")  # 여포의 세력 팔레트(장군 세력 우선)
        self.assertEqual(rig["color"], "#ef4444")
        self.assertIn("cue_kind", rig)
        self.assertEqual(st["state"]["me"]["weapon"]["weapon_base"], "방천화극")
        self.assertTrue(st["state"]["me"]["weapon"]["is_t2"])
        # 대결 시작 → 양쪽 파이터 메타 + cue_kind == enemy_intent
        self.rng(0.5)
        d = c.post(self.ARENA + "/duel/start", json={"tier": "여포", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        self.assertIn("cue_kind", du)
        self.assertEqual(du["cue_kind"], du["enemy_intent"])
        self.assertIn(du["cue_kind"], ("강격", "방비", "속격", "필살기"))
        left, right = du["fighters"]["left"], du["fighters"]["right"]
        for k in ("faction", "general_name", "general_grade", "weapon_base", "is_t2", "enhance_level", "cue_kind", "name", "label"):
            self.assertIn(k, left); self.assertIn(k, right)
        self.assertEqual(left["weapon_base"], "방천화극")
        self.assertTrue(left["is_t2"])
        self.assertEqual(left["enhance_level"], 20)
        self.assertEqual(left["general_name"], "여포")
        self.assertEqual(left["general_grade"], "천하무쌍")
        self.assertEqual(left["cue_kind"], "필살기" if du["my_qi"] >= samguk.DUEL_QI_MAX else "")
        # 여포 보스 — 염제방천화극(2티어) +20강 · 군웅 · 천하무쌍
        self.assertEqual(right["name"], "여포")
        self.assertEqual(right["general_name"], "여포")
        self.assertEqual(right["general_grade"], "천하무쌍")
        self.assertEqual(right["weapon_base"], "방천화극")
        self.assertTrue(right["is_t2"])
        self.assertEqual(right["enhance_level"], 20)
        self.assertEqual(right["faction"], "군웅")
        self.assertEqual(right["cue_kind"], du["enemy_intent"])
        # 비밀 누설 0
        raw = json.dumps(st, ensure_ascii=False)
        real_hash = self.get_player("u1")["gunryeong_hash"]
        real_salt = self.get_player("u1")["gunryeong_salt"]
        for bad in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                    "first_destroy_shield", "mystery_maps", "discoveries", "fatigue", "holder", real_hash, real_salt):
            self.assertNotIn(bad, raw, f"/전장/state 누설: {bad}")
        # 포기 후에는 cue_kind 가 비워지고, 결과에 따라 양쪽 리그가 유지된다
        d = c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du2 = d["state"]["duel"]
        self.assertEqual(du2["cue_kind"], "")
        self.assertEqual(du2["fighters"]["right"]["cue_kind"], "")
        self.assertEqual(du2["fighters"]["left"]["cue_kind"], "")

    # ── 02: 일반 AI(무명 도객) · PvP 상대 메타 · 무명 도객은 세력/등급 비움 ─────
    def test_v181_02_generic_ai_pvp_and_nameless_rig(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        self.post("내정보", "u2")
        # u1: 장군 없음(무명 도객) · 방천화극 1티어 +12강
        self.edit_db(lambda db: db["u1"].update({"faction": "촉(蜀)", "generals": {}, "active_general": "",
                                                   "weapon": "방천화극", "tier": 1, "enhance_level": 12}))
        self.rng(0.5)
        d1 = self._arena_client(name, pw)
        c, csrf = d1
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        left, right = du["fighters"]["left"], du["fighters"]["right"]
        self.assertEqual(left["general_name"], "")
        self.assertEqual(left["general_grade"], "")
        self.assertEqual(left["weapon_base"], "방천화극")
        self.assertFalse(left["is_t2"])
        self.assertEqual(left["enhance_level"], 12)
        # 장군 없는 적장은 무명 도객 — 세력 빈 값, 계열은 5종 중 하나, 강화는 검 강화 단계
        self.assertEqual(right["general_name"], "")
        self.assertEqual(right["general_grade"], "")
        self.assertEqual(right["faction"], "")
        self.assertIn(right["weapon_base"], samguk.WEAPONS_T1)
        self.assertFalse(right["is_t2"])
        self.assertEqual(right["enhance_level"], int(samguk.DUEL_AI_TIERS["초급"]["sword"]))
        self.assertEqual(du["cue_kind"], right["cue_kind"])
        c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS)
        # PvP — 관우 · 청룡신월도(2티어) +15강
        self._give_general("u2", "관우", stars=3, level=10)
        self.edit_db(lambda db: db["u2"].update({"faction": "촉(蜀)", "weapon": "청룡신월도", "tier": 2, "enhance_level": 15}))
        d = c.post(self.ARENA + "/duel/start", json={"opponent": self.get_player("u2")["name"], "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"], d.get("error"))
        du = d["state"]["duel"]
        r = du["fighters"]["right"]
        self.assertEqual(r["general_name"], "관우")
        self.assertEqual(r["general_grade"], "일품 명장")
        self.assertEqual(r["weapon_base"], "청룡언월도")
        self.assertTrue(r["is_t2"])
        self.assertEqual(r["enhance_level"], 15)
        self.assertEqual(r["faction"], "촉")
        self.assertEqual(r["color"], "#22d3ee")
        self.assertEqual(du["fighters"]["left"]["enhance_level"], 12)
        self.assertFalse(du["fighters"]["left"]["is_t2"])
        self.assertEqual(du["fighters"]["left"]["faction"], "촉")  # 무명 도객은 팔레트상 세력 유지(렌더러가 무명 외형 선택)

    # ── 03: /전장 HTML — 캔버스 리그 스크립트 · 외부 CDN 0 · 기존 요소/탭 보존 ──
    def test_v181_03_arena_page_canvas_rig_and_no_cdn(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        c, _csrf = self._arena_client(name, pw)
        r = c.get(self.ARENA, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 200)
        page = r.get_data(as_text=True)
        for must in ("천하의 전장", "duelCanvas", "drawDuelScene", "drawFighterSprite", "drawWeaponAuraFx",
                     "rigScript", "drawArenaAtmos", "drawCueAura", "drawGhosts", "preloadSprites",
                     "cutinHero", "/img/sprite/", "v1.8.4",
                     'id="bHeavy"', 'id="bGuard"', 'id="bQuick"', 'id="bUlt"', 'id="cueBox"',
                     'id="rankTable"', 'id="tabDuel"', 'id="tabRank"', 'id="rankSubOverall"', 'id="rankSubChamp"'):
            self.assertIn(must, page, must)
        for banned_cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "cdnjs", "<script src"):
            self.assertNotIn(banned_cdn, page, banned_cdn)
        for bad in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                    "first_destroy_shield", "mystery_maps", "discoveries", "fatigue", "holder"):
            self.assertNotIn(bad, page, f"/전장 HTML 누설: {bad}")
        # [v2.4.0] /전장 탭은 딱 2개(천하비무 · 랭킹) — 적벽 화계 탭·섹션·엔드포인트 없음
        for keep in ("secRank", "rankRewards", "rankLast", "천하비무 장수 관직 랭킹", "종합 관직 순위", "명장별 최강자"):
            self.assertIn(keep, page, keep)
        self.assertEqual(page.count('data-tab='), 2, "탭 2개뿐")
        for gone in ("tabFire", "secFire", "fireCanvas", "bFireStart", "적벽 화계", "/fire/"):
            self.assertNotIn(gone, page, "적벽 화계 잔재 금지: " + gone)

class TestV182SpriteArena(SamgukTestCase):
    """[v1.8.2] /전장 원화 스프라이트 — static/sprites/*.webp 11종 · /img/sprite 화이트리스트 ·
    장군 22인 → sprite_key 매핑 · /전장/state rig/fighters sprite_key · 비밀 누설 0.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 23, 0, 0)
        samguk.now_ts = lambda: self.now

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302, "전장 로그인 성공")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"]

    def _seed_gunryeong(self, uid="u1", pw="pw-1820"):
        self.post("군령 " + pw, uid)
        return self.get_player(uid)["name"], pw

    # ── 01: 버전 1.8.2 · 스프라이트 11종 파일(투명 WebP, 높이 560px, 폴더 < 1.5MB) ──────
    def test_v182_01_version_and_sprite_files(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(len(samguk.SPRITE_IDLE_KEYS), 29)  # [v2.2.0] 기존 11 + 고유 원화 18
        self.assertTrue({"lubu", "guanyu", "zhangfei", "zhaoyun", "caocao", "sunquan",
                         "zhouyu", "wei_elite", "shu_elite", "wu_elite", "wanderer"}.issubset(set(samguk.SPRITE_IDLE_KEYS)))
        sprite_dir = os.path.join(samguk.STATIC_DIR, "sprites")
        total = 0
        for key in samguk.SPRITE_IDLE_KEYS:
            path = os.path.join(sprite_dir, key + ".webp")
            self.assertTrue(os.path.isfile(path), key)
            size = os.path.getsize(path)
            total += size
            self.assertGreater(size, 20000, key + " 너무 작음")
            self.assertLess(size, 200000, key + " 너무 큼")
            with open(path, "rb") as f:
                head = f.read(16)
            self.assertEqual(head[:4], b"RIFF", key)
            self.assertEqual(head[8:12], b"WEBP", key)
            if getattr(samguk, "PIL_AVAILABLE", False):
                from PIL import Image
                im = Image.open(path)
                self.assertEqual(im.mode, "RGBA", key)
                self.assertEqual(im.size[1], 560, key)
                self.assertGreater(im.size[0], 240, key)
                a = im.getchannel("A")
                lo, hi = a.getextrema()
                self.assertEqual(lo, 0, key + " 투명 영역 없음")
                self.assertGreater(hi, 240, key + " 불투명 영역 없음")
                # 모서리는 투명해야 한다(컷아웃 확인)
                self.assertEqual(im.getpixel((2, 2))[3], 0, key + " 모서리 불투명")
                ax = samguk.SPRITE_FOOT_AX.get(key)
                self.assertIsNotNone(ax, key)
                self.assertTrue(0.2 < ax < 0.8, key + " 발 기준점")
        self.assertLess(total, 2800 * 1024, "스프라이트 idle 폴더 2.8MB 초과")

    # ── 02: 장군 22인 + 무명 도객 → sprite_key 매핑 ──────────────────────────────
    def test_v182_02_general_sprite_key_mapping(self):
        expect = {
            "여포": "lubu", "관우": "guanyu", "장비": "zhangfei", "조운": "zhaoyun",
            "조조": "caocao", "손권": "sunquan", "주유": "zhouyu",
            "하후돈": "xiahoudun", "장료": "zhangliao", "허저": "xuchu", "전위": "dianwei",
            "순욱": "xunyu", "조인": "caoren", "서황": "xuhuang", "장합": "zhanghe",
            "마초": "machao", "황충": "huangzhong", "위연": "weiyan",
            "감녕": "ganning", "태사자": "taishi", "황개": "huanggai", "주태": "zhoutai",
        }
        self.assertEqual(len(expect), 22)
        self.assertEqual(set(expect), set(samguk.GENERALS), "명장 22인 전원 매핑")
        for gname, key in expect.items():
            self.assertEqual(samguk._general_sprite_key(gname, ""), key, gname)
            self.assertIn(key, samguk.SPRITE_KEYS)
        # 무명 도객 — 세력과 무관하게 wanderer
        for fac in ("", "촉(蜀)", "위(魏)", "오(吳)", "군웅"):
            self.assertEqual(samguk._general_sprite_key("", fac), "wanderer")
        # 잘못된 이름/미등록 → wanderer
        self.assertEqual(samguk._general_sprite_key("없는장군", "기타"), "wanderer")

    # ── 03: /img/sprite/<key>.webp 서빙 · MIME · 캐시 · 404/경로이탈 차단 ──────────
    def test_v182_03_sprite_endpoint_serving_and_404(self):
        c = samguk.app.test_client()
        for key in samguk.SPRITE_KEYS:
            r = c.get("/img/sprite/" + key + ".webp", headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/webp", key)
            self.assertIn("max-age=86400", r.headers.get("Cache-Control", ""), key)
            body = r.get_data()
            self.assertEqual(body[:4], b"RIFF", key)
            self.assertEqual(body[8:12], b"WEBP", key)
            self.assertGreater(len(body), 20000, key)
        # 화이트리스트 외 이름·확장자·경로 이탈 모두 404
        for bad in ("/img/sprite/unknown.webp", "/img/sprite/lubu.png", "/img/sprite/LUBU.webp",
                    "/img/sprite/lubu.webp.bak", "/img/sprite/..%2Fapp.webp", "/img/sprite/..%2Fscenes%2Fduel.jpg",
                    "/img/sprite/%2e%2e%2fapp.py"):
            r = c.get(bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)

    # ── 04: /전장/state rig·fighters sprite_key/sprite_ax · 비밀 누설 0 ─────────────
    def test_v182_04_state_rig_fighters_sprite_key_and_no_leak(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        self.post("내정보", "u2")
        self.edit_db(lambda db: db["u1"].setdefault("generals", {}).update({"여포": {"stars": 1, "level": 5, "xp": 0}}))
        self.edit_db(lambda db: db["u1"].update({"active_general": "여포", "faction": "촉(蜀)", "weapon": "염제방천화극", "tier": 2, "enhance_level": 20}))
        c, csrf = self._arena_client(name, pw)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        rig = st["state"]["me"]["rig"]
        self.assertEqual(rig["sprite_key"], "lubu")
        self.assertAlmostEqual(rig["sprite_ax"], samguk.SPRITE_FOOT_AX["lubu"], places=4)
        self.assertIn("sprite_key", samguk._arena_fighter_rig("촉(蜀)", "", "", "청룡언월도", 1, 5))
        self.assertEqual(samguk._arena_fighter_rig("촉(蜀)", "", "", "청룡언월도", 1, 5)["sprite_key"], "wanderer")
        self.assertEqual(samguk._arena_fighter_rig("촉(蜀)", "마초", "일품 명장", "방천화극", 1, 8)["sprite_key"], "machao")
        # AI(무명 도객) 상대 → 양쪽 sprite_key
        self.rng(0.5)
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        self.assertEqual(du["fighters"]["left"]["sprite_key"], "lubu")
        self.assertEqual(du["fighters"]["right"]["sprite_key"], "zhangbao")
        for side in ("left", "right"):
            ax = du["fighters"][side]["sprite_ax"]
            self.assertTrue(0.2 < ax < 0.8)
        c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS)
        # PvP — 관우 상대 → guanyu
        self.edit_db(lambda db: db["u2"].setdefault("generals", {}).update({"관우": {"stars": 2, "level": 8, "xp": 0}}))
        self.edit_db(lambda db: db["u2"].update({"active_general": "관우", "faction": "촉(蜀)", "weapon": "청룡신월도", "tier": 2, "enhance_level": 15}))
        d = c.post(self.ARENA + "/duel/start", json={"opponent": self.get_player("u2")["name"], "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"], d.get("error"))
        r = d["state"]["duel"]["fighters"]["right"]
        self.assertEqual(r["sprite_key"], "guanyu")
        # 비밀 누설 0 — state / HTML
        raw = json.dumps(st, ensure_ascii=False)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        real_hash = self.get_player("u1")["gunryeong_hash"]
        for bad in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                    "first_destroy_shield", "mystery_maps", "discoveries", "fatigue", "holder", real_hash):
            self.assertNotIn(bad, raw, f"/전장/state 누설: {bad}")
            self.assertNotIn(bad, page, f"/전장 HTML 누설: {bad}")
        # HTML — 스프라이트 경로/컷인 요소/외부 CDN 0
        for must in ("/img/sprite/", "cutinHero", "SPRITE_KEYS", "drawFighterSprite", "v1.8.4", "duelStage"):
            self.assertIn(must, page, must)
        for banned_cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "cdnjs", "<script src"):
            self.assertNotIn(banned_cdn, page, banned_cdn)


class TestV182PvpOnlyRankingAndGradeRebalance(SamgukTestCase):
    """[v1.8.2] 랭킹은 사람과의 대결만 — 시즌 점수·출전(PvP 전용) · 일일 한도 PvP 10회 + AI 수련 별도 20회
    · 장수 등급 재조정(조자룡 일품 명장 1등 · 마초 일품 승격 · 손권·하후돈 절세).
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 23, 0, 0)
        samguk.now_ts = lambda: self.now

    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _give_general(self, uid, gname, stars=0, level=1, active=True):
        def _mut(db):
            p = db[uid]
            p.setdefault("generals", {})[gname] = {"stars": stars, "level": level, "xp": 0}
            if active:
                p["active_general"] = gname
        self.edit_db(_mut)

    def _start(self, uid, tier_key="", opp_name=""):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, res = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key, opp_name=opp_name)
            samguk.save_db(db)
        return ok, res

    def _tweak_session(self, uid, **fields):
        def _mut(db):
            s = db[uid]["duel_session"]
            for k, v in fields.items():
                s[k] = v
        self.edit_db(_mut)

    def _round(self, uid, move):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, ev = samguk.duel_round(p, move, self.now)
            samguk.save_db(db)
        return ok, ev

    # ── 05: 장수 등급 재조정 — 조자룡이 일품 명장 1번 ──────────────────────────
    def test_v182_05_general_grade_rebalance_jojaryong_number_one(self):
        order = list(samguk.GENERALS.keys())
        self.assertEqual(len(order), 22)
        self.assertEqual(order[0], "여포")
        self.assertEqual(order[1], "조운", "조자룡이 여포 바로 다음 — 일품 명장 1등")
        self.assertEqual(order[:8], ["여포", "조운", "관우", "장비", "마초", "조조", "장료", "주유"])
        by_grade = {}
        for n, g in samguk.GENERALS.items():
            by_grade.setdefault(g["grade"], []).append(n)
        self.assertEqual(by_grade["천하무쌍"], ["여포"])
        self.assertEqual(by_grade["일품 명장"], ["조운", "관우", "장비", "마초", "조조", "장료", "주유"])
        self.assertEqual(by_grade["절세 맹장"], ["황충", "손권", "하후돈", "허저", "전위", "순욱", "감녕", "태사자"])
        self.assertEqual(by_grade["선봉 무장"], ["조인", "서황", "장합", "위연", "황개", "주태"])
        self.assertEqual(len(by_grade["일품 명장"]), 7)
        self.assertEqual(len(by_grade["절세 맹장"]), 8)
        self.assertEqual(len(by_grade["선봉 무장"]), 6)
        zy = samguk.GENERALS["조운"]
        self.assertEqual(zy["grade"], "일품 명장")
        self.assertEqual(zy["fx"], {"dodge_pct": 18, "quick_pct": 30, "crit_pct": 8}, "조자룡 단기구주 상향")
        self.assertEqual(zy["skill"], "단기구주")
        self.assertEqual(zy["title"], "오호대장군 · 상산 조자룡")
        self.assertEqual(zy["skill_desc"], "회피 +18%p, 속격 피해 +30%, 치명타 +8%p")
        # 등급 정보(전투력 기본) 순서 유지
        self.assertEqual(samguk.GENERAL_GRADE_ORDER, ["천하무쌍", "일품 명장", "절세 맹장", "선봉 무장"])
        self.assertEqual([samguk.GENERAL_GRADE_INFO[g]["power"] for g in samguk.GENERAL_GRADE_ORDER], [5000, 3000, 2000, 1200])
        # 같은 Lv·돌파라면 조운(일품)이 손권·하후돈(절세)보다 강하다
        self.assertGreater(samguk.GENERAL_GRADE_INFO[zy["grade"]]["hp"], samguk.GENERAL_GRADE_INFO["절세 맹장"]["hp"])

    # ── 06: [v2.10.0] AI 수련 4등급 — 골드·군량·파방 보상 OFF (XP는 유지) · 시즌 점수·출전은 0 ──
    def test_v182_06_ai_duels_no_season_score_but_normal_rewards(self):
        uid = "v182-ai"
        self.post("내정보", uid)
        self._give_general(uid, "관우", level=8)
        self._set(uid, gold=0, iron=0, protect_tickets=0, food=100)
        cases = [("초급", True, 50), ("초급", False, 20),
                 ("중급", True, 90), ("중급", False, 30),
                 ("상급", True, 140),
                 ("여포", True, 200), ("여포", False, 60)]
        for i, (tier, win, xp_gain) in enumerate(cases):
            self._set(uid, duel_session=None)
            pre_start = self.get_player(uid)
            ok, view = self._start(uid, tier_key=tier)
            self.assertTrue(ok, view)
            self.assertEqual(view.get("mode"), "ai")
            self.assertEqual(self.get_player(uid)["duel_ai_daily_count"], pre_start["duel_ai_daily_count"] + 1, "AI 20회 카운터만 +1")
            if win:
                self._tweak_session(uid, enemy_hp=1, enemy_intent="방비")
            else:
                self._tweak_session(uid, my_hp=1, enemy_intent="강격")
            self.rng(0.5)
            before = self.get_player(uid)
            ok, ev = self._round(uid, "강격" if win else "방비")
            self.assertTrue(ok and ev["finished"], ev.get("log_lines"))
            self.assertEqual(ev["result"], "win" if win else "lose", ev.get("log_lines"))
            after = self.get_player(uid)
            rw = ev["reward"]
            self.assertEqual(after["gold"] - before["gold"], 0, f"[v2.10.0] AI {tier} 골드 보상 0")
            self.assertEqual(after["food"], before["food"], f"[v2.10.0] AI {tier} 군량 보상 0")
            self.assertEqual(after["protect_tickets"], before["protect_tickets"], f"[v2.10.0] AI {tier} 파방 보상 0")
            self.assertEqual(rw["gold"], 0)
            self.assertEqual(rw["tickets"], 0)
            self.assertEqual(rw["xp"], xp_gain, f"AI {tier} XP 보상 유지")
            self.assertFalse(rw["ranked"], "AI 수련은 비랭킹")
            self.assertEqual(rw["season_score"], 0, "AI 수련 시즌 점수 0")
            self.assertEqual(after["duel_season_score"], 0, f"AI {tier} — 시즌 점수 누적 0")
            self.assertEqual(after["duel_season_plays"], 0, f"AI {tier} — 시즌 출전 수 0")
            self.assertEqual(after["duel_count"], 0, "AI 수련은 PvP 10회 한도 미소모")
            self.assertEqual(after["duel_ai_daily_count"], pre_start["duel_ai_daily_count"] + 1, "AI 20회 카운터만 +1")
        # [v2.10.0] 상급·여포 승리 군량·파방·duel_boss_tickets_today 전부 0 불변
        p = self.get_player(uid)
        self.assertEqual(p["food"], 100, "AI 보상 OFF — 군량 변동 없음")
        self.assertEqual(p["iron"], 0, "현철 미지급 휴지")
        self.assertEqual(p["protect_tickets"], 0, "여포 파방 보상 0")
        self.assertEqual(p["duel_boss_tickets_today"], 0, "여포 파방 카운터 증가 없음")
        self.assertEqual(p["duel_ai_daily_count"], len(cases))
        # AI 수련 패배는 PvP 연승에 손대지 않는다 (연승은 유저 대결 전용)
        self.assertEqual(p["duel_streak"], 0)

    # ── 07: 유저 대결(PvP) — 시즌 점수·출전 누적 · 시즌 결산(참가상 포함) ──────────
    def test_v182_07_pvp_duels_count_season_score_plays_and_settle(self):
        a, b, c = "v182-pvp-a", "v182-pvp-b", "v182-pvp-c"
        for u in (a, b, c):
            self.post("내정보", u)
        self._set(b, name="맞수·강동")
        self._give_general(a, "관우", level=8)
        self.freeze_seal_reward("2099-W01")
        # PvP 승리 — [v2.4.0] 관직 Elo(동점 +18) · 출전 +1 · PvP 카운터 +1
        before = self.get_player(a)
        ok, view = self._start(a, opp_name="맞수강동")
        self.assertTrue(ok, view)
        self.assertEqual(view["mode"], "pvp")
        self.assertTrue(view.get("ranked"))
        self._tweak_session(a, enemy_hp=1, enemy_intent="방비")
        self.rng(0.5)
        ok, ev = self._round(a, "강격")
        self.assertEqual(ev["result"], "win", ev.get("log_lines"))
        after = self.get_player(a)
        self.assertEqual(after["duel_rating"], before["duel_rating"] + 18, "동점 승리 +18")
        self.assertEqual(after["duel_season_score"], after["duel_rating"], "시즌 점수 = 관직 레이팅 미러")
        self.assertEqual(after["duel_season_plays"], before["duel_season_plays"] + 1)
        self.assertEqual(after["duel_count"], before["duel_count"] + 1)
        self.assertEqual(after["duel_ai_daily_count"], 0)
        self.assertTrue(ev["reward"]["ranked"])
        self.assertEqual(ev["reward"]["season_score"], 18)
        self.assertEqual(after["gold"] - before["gold"], samguk.DUEL_PVP_WIN_GOLD)
        # PvP 패배 — Elo 패배 델타 · 출전 +1 · 연승 초기화
        self._set(a, duel_session=None)
        before = self.get_player(a)
        ok, view = self._start(a, opp_name="맞수강동")
        self.assertTrue(ok, view)
        self._tweak_session(a, my_hp=1, enemy_intent="강격")
        self.rng(0.5)
        ok, ev = self._round(a, "방비")
        self.assertEqual(ev["result"], "lose", ev.get("log_lines"))
        after = self.get_player(a)
        _exp_lose = samguk.calc_duel_rating_delta(before["duel_rating"], 1000, "일품 명장", "무명", False, 0)
        self.assertEqual(after["duel_rating"], before["duel_rating"] + _exp_lose["total_delta"])
        self.assertLess(after["duel_rating"], before["duel_rating"], "패배는 레이팅 하락")
        self.assertEqual(after["duel_season_score"], after["duel_rating"])
        self.assertEqual(after["duel_season_plays"], before["duel_season_plays"] + 1)
        self.assertEqual(after["duel_streak"], 0, "PvP 패배 → 연승 초기화")
        self.assertEqual(after["duel_season_plays"], 2)
        self.assertEqual(after["duel_count"], 2)
        # c — PvP 1패만 (출전 1 · 관직 Elo 982점) / b — AI 수련만 (점수 0 · 출전 0 → 랭킹 제외)
        self._set(c, duel_session=None)
        ok, _ = self._start(c, opp_name="맞수강동")
        self.assertTrue(ok)
        self._tweak_session(c, my_hp=1, enemy_intent="강격")
        self.rng(0.5)
        ok, ev = self._round(c, "방비")
        self.assertEqual(ev["result"], "lose")
        self.assertEqual(self.get_player(c)["duel_rating"], samguk.DUEL_RATING_START - 18, "동점 패배 -18")
        self._set(b, name="맞수·강동", duel_session=None)
        ok, _ = self._start(b, tier_key="초급")
        self.assertTrue(ok)
        self._tweak_session(b, enemy_hp=1, enemy_intent="방비")
        self.rng(0.5)
        ok, ev = self._round(b, "강격")
        self.assertEqual(ev["result"], "win")
        pb = self.get_player(b)
        self.assertEqual((pb["duel_season_score"], pb["duel_season_plays"]), (0, 0), "AI 승리만 한 주군은 시즌 점수·출전 0")
        # 시즌 결산 (2027-01-18 00:00 KST) — 유저 대결 출전자만 순위·보상
        pre_a, pre_b, pre_c = self.get_player(a), self.get_player(b), self.get_player(c)
        self.now = self.ts(2027, 1, 18, 0, 0, 0)
        samguk.now_ts = lambda: self.now
        self.post("내정보", a)
        pa, pb2, pc = self.get_player(a), self.get_player(b), self.get_player(c)
        # a 1위(60점) · c 2위(10점) · b 미참가(0점·0출전) — [v2.10.0] 시즌 보상 OFF
        # 단, a는 PvP 승리로 week_score 8 → 주간 3국 결산 1위 2억 G + 파방 5장 + 군량 100석(개인 순위 보상과 별개)
        self.assertEqual((pa["protect_tickets"] - pre_a["protect_tickets"], pa["gold"] - pre_a["gold"], pa["food"] - pre_a["food"]),
                         (5, 200_000_000, 100), "[v2.10.0] 시즌 보상 0 + 주간 3국 결산 1위 보상")
        self.assertEqual((pc["protect_tickets"], pc["gold"], pc["food"]),
                         (pre_c["protect_tickets"], pre_c["gold"], pre_c["food"]), "[v2.10.0] PvP 2위 시즌 보상 0 (week_score 0)")
        self.assertEqual((pb2["protect_tickets"], pb2["gold"], pb2["food"]),
                         (pre_b["protect_tickets"], pre_b["gold"], pre_b["food"]), "AI 수련만 한 주군은 결산 보상 없음")
        db = self.load_save()
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        ranked_names = [r["name"] for r in st["last_results"]]
        self.assertEqual(len(ranked_names), 2, "유저 대결 출전자 2명만 랭킹에 오른다")
        self.assertNotIn(pb["name"], ranked_names)

    # ── 08: 일일 한도 — 유저 대결 10회 / AI 수련 20회 별도 집계 ──────────────────
    def test_v182_08_daily_limits_pvp10_separate_from_ai20(self):
        a, b = "v182-lim-a", "v182-lim-b"
        self.post("내정보", a)
        self.post("내정보", b)
        self._set(b, name="맞수·강동")
        self.post("군령 pw-1820", a)
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": self.get_player(a)["name"], "password": "pw-1820"}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        me = st["state"]["me"]
        self.assertEqual(me["duel_remaining"], 10)
        self.assertEqual(me["duel_limit"], 10)
        self.assertEqual(me["duel_ai_remaining"], 20)
        self.assertEqual(me["duel_ai_limit"], 20)
        self.assertEqual(samguk.DAILY_DUEL_LIMIT, 10)
        self.assertEqual(samguk.DUEL_AI_DAILY_LIMIT, 20)
        # PvP 10회 소진 — 매번 포기 (PvP 카운터만 +1)
        for i in range(10):
            ok, view = self._start(a, opp_name="맞수강동")
            self.assertTrue(ok, f"PvP {i+1}회차: {view}")
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[a]; samguk.normalize_player(p, self.now)
                okf, _ = samguk.duel_forfeit(p, self.now)
                self.assertTrue(okf)
                samguk.save_db(db)
        pa = self.get_player(a)
        self.assertEqual(pa["duel_count"], 10)
        self.assertEqual(pa["duel_ai_daily_count"], 0, "PvP 만으로는 AI 카운터가 늘지 않는다")
        self.assertEqual(samguk.duel_remaining(pa, self.now), 0)
        self.assertEqual(samguk.duel_ai_remaining(pa, self.now), 20)
        ok, msg = self._start(a, opp_name="맞수강동")
        self.assertFalse(ok)
        self.assertIn("유저 대결 10회", msg)
        # PvP 한도 소진 상태에서도 AI 수련은 별도 20회까지 가능
        _pre_ai = self.get_player(a)
        ok, view = self._start(a, tier_key="초급")
        self.assertTrue(ok, f"AI 수련은 PvP 한도와 별개: {view}")
        self.assertEqual(self.get_player(a)["duel_ai_daily_count"], 1)
        self.assertEqual(self.get_player(a)["duel_count"], 10)
        self._tweak_session(a, enemy_hp=1, enemy_intent="방비")
        self.rng(0.5)
        ok, ev = self._round(a, "강격")
        self.assertEqual(ev["result"], "win")
        _after_ai = self.get_player(a)
        self.assertEqual(_after_ai["duel_rating"], _pre_ai["duel_rating"], "AI 승리여도 관직 Elo 변동 없음")
        self.assertEqual(_after_ai["duel_season_score"], _pre_ai["duel_season_score"], "AI 승리여도 시즌 점수 변동 없음")
        self.assertEqual(_after_ai["duel_season_plays"], _pre_ai["duel_season_plays"], "AI는 시즌 출전 수 미반영")
        # AI 수련 20회 소진 → 21번째 거절 · 그 사이 PvP 한도는 영향 없음
        self._set(a, duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=20)
        ok, msg = self._start(a, tier_key="초급")
        self.assertFalse(ok)
        self.assertIn("연습 수련 20회", msg)
        # b — AI 20회를 다 써도 PvP 10회는 온전히 남아 있다
        self._set(b, duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=20)
        ok, view = self._start(b, opp_name=self.get_player(a)["name"])
        self.assertTrue(ok, f"AI 한도와 무관하게 PvP 가능: {view}")
        self.assertEqual(self.get_player(b)["duel_count"], 1)
        # 자정 리셋 — 두 카운터 모두 초기화
        self.now = self.ts(2027, 1, 1, 0, 0, 3)
        samguk.now_ts = lambda: self.now
        self.post("내정보", a)
        pa2 = self.get_player(a)
        self.assertEqual(samguk.duel_remaining(pa2, self.now), 10)
        self.assertEqual(samguk.duel_ai_remaining(pa2, self.now), 20)
        self._set(a, duel_session=None)
        ok, view = self._start(a, tier_key="초급")
        self.assertTrue(ok, view)
        self.assertEqual(self.get_player(a)["duel_ai_daily_count"], 1)
        self.assertEqual(self.get_player(a)["duel_count"], 0, "새 날 PvP 카운터 0")

    # ── 09: 안내 문구 — 천하비무 · 천하비무 랭킹 · /전장 랭킹 탭 · 상단 pill ──────
    def test_v182_09_notices_hub_ranking_and_arena(self):
        uid = "v182-note"
        self.post("내정보", uid)
        notice = "시즌 랭킹 점수·보상(참가상 포함)은 유저 간 대결만 반영됩니다"
        t_hub = self.all_text(self.post("천하비무", uid))
        self.assertIn(notice, t_hub)
        self.assertIn("연습 수련", t_hub)
        self.assertIn("10/10", t_hub)
        self.assertIn("20/20", t_hub)
        t_rank = self.all_text(self.post("천하비무 랭킹", uid))
        self.assertIn(notice, t_rank)
        self.assertIn("유저 대결", t_rank)
        self.assertIn("20", t_rank)
        self.assertIn("ROUND 1", self.all_text(self.post("천하비무 초급", uid)))
        self.edit_db(lambda db: db[uid]["duel_session"].update({"enemy_hp": 1, "enemy_intent": "방비"}))
        self.rng(0.5)
        t_ai = self.all_text(self.post("강격", uid))
        self.assertIn("연습 수련", t_ai, "연습 수련 결과 카드에 랭킹 제외 안내")
        self.assertIn("시즌 랭킹 점수·보상", t_ai)
        self.assertIn("19/20", t_ai, "AI 수련 잔여 19/20 표시")
        self.assertIn("10/10", t_ai, "유저 대결 잔여 10/10 표시")
        # /전장 HTML — 랭킹 탭 안내 · 상단 pill(PvP·AI 분리) · AI 수련 상대 안내
        self.post("군령 pw-1820", uid)
        c = samguk.app.test_client()
        c.post(self.ARENA + "/login", data={"name": self.get_player(uid)["name"], "password": "pw-1820"}, headers=BASE_HEADERS)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn(notice, page)
        self.assertIn("유저 대결 <b>", page)
        self.assertIn("연습 수련 <b>", page)
        self.assertIn("me.duel_ai_remaining", page)
        self.assertIn("me.duel_ai_limit", page)
        self.assertIn("하루 20회", page)
        self.assertIn("유저 대결만 반영", page)


# ══════════════════════════════════════════════════════════════════════════════
class TestV183AttackPoseArena(SamgukTestCase):
    """[v1.8.3] /전장 공격 포즈(*_atk.webp) 11종 + 휘두르기/참격 궤적 연출.
    · idle 스프라이트 11종 유지 + *_atk 11종 추가(투명 WebP·높이 560px·총 < 2MB)
    · /img/sprite/<key>_atk.webp 200 · 화이트리스트 외 404
    · /전장/state rig/fighters: sprite_atk_key / sprite_atk_ax / sprite_atk_scale · 비밀 누설 0
    · /전장 HTML: 공격 포즈 스왑 · 초승달 검기(drawCrescent) · 스피드라인/글린트/균열 · v1.8.3
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 10, 0, 0)
        samguk.now_ts = lambda: self.now

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302, "전장 로그인 성공")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"]

    def _seed_gunryeong(self, uid="u1", pw="pw-1830"):
        self.post("군령 " + pw, uid)
        return self.get_player(uid)["name"], pw

    # ── 01: 버전 1.8.3 · 공격 포즈 11종 파일(투명 WebP, 높이 560px) · idle 유지 · 폴더 < 2MB ──
    def test_v183_01_version_and_attack_sprite_files(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(len(samguk.SPRITE_IDLE_KEYS), 29)
        self.assertEqual(len(samguk.SPRITE_ATK_KEYS), 29)
        self.assertEqual(set(samguk.SPRITE_ATK_KEYS), {k + "_atk" for k in samguk.SPRITE_IDLE_KEYS})
        self.assertEqual(len(samguk.SPRITE_KEYS), 58, "화이트리스트 = idle 29 + atk 29")
        sprite_dir = os.path.join(samguk.STATIC_DIR, "sprites")
        total = 0
        for key in samguk.SPRITE_IDLE_KEYS:
            idle_path = os.path.join(sprite_dir, key + ".webp")
            atk_path = os.path.join(sprite_dir, key + "_atk.webp")
            self.assertTrue(os.path.isfile(idle_path), "idle 유지: " + key)
            self.assertTrue(os.path.isfile(atk_path), "atk 존재: " + key)
            for path in (idle_path, atk_path):
                size = os.path.getsize(path)
                total += size
                self.assertGreater(size, 20000, f"{os.path.basename(path)} 너무 작음")
                self.assertLess(size, 200000, f"{os.path.basename(path)} 너무 큼")
                with open(path, "rb") as f:
                    head = f.read(16)
                self.assertEqual(head[:4], b"RIFF", path)
                self.assertEqual(head[8:12], b"WEBP", path)
                if getattr(samguk, "PIL_AVAILABLE", False):
                    from PIL import Image
                    im = Image.open(path)
                    self.assertEqual(im.mode, "RGBA", path)
                    self.assertEqual(im.size[1], 560, path)
                    self.assertGreater(im.size[0], 240, path)
                    a = im.getchannel("A")
                    lo, hi = a.getextrema()
                    self.assertEqual(lo, 0, path + " 투명 영역 없음")
                    self.assertGreater(hi, 240, path + " 불투명 영역 없음")
                    self.assertEqual(im.getpixel((2, 2))[3], 0, path + " 모서리 불투명")
            # 공격 포즈 메타 — 발 기준점·체구 보정 배율
            ax = samguk.SPRITE_ATK_FOOT_AX.get(key)
            sc = samguk.SPRITE_ATK_SCALE.get(key)
            self.assertIsNotNone(ax, key + " atk_ax")
            self.assertTrue(0.2 < ax < 0.8, key + " atk_ax 범위")
            self.assertIsNotNone(sc, key + " atk_scale")
            self.assertTrue(0.75 < sc <= 1.05, key + " atk_scale 범위")
        self.assertLess(total, 5200 * 1024, "스프라이트 폴더(idle+atk) 5MB 초과")

    # ── 02: /img/sprite/<key>_atk.webp 서빙 200 · MIME · 캐시 · 화이트리스트 외 404 ──
    def test_v183_02_attack_sprite_endpoint_serving_and_404(self):
        c = samguk.app.test_client()
        for key in samguk.SPRITE_ATK_KEYS:
            r = c.get("/img/sprite/" + key + ".webp", headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/webp", key)
            self.assertIn("max-age=86400", r.headers.get("Cache-Control", ""), key)
            body = r.get_data()
            self.assertEqual(body[:4], b"RIFF", key)
            self.assertEqual(body[8:12], b"WEBP", key)
            self.assertGreater(len(body), 20000, key)
            with open(os.path.join(samguk.SPRITE_IMG_DIR, key + ".webp"), "rb") as f:
                self.assertEqual(body, f.read(), key)
        for bad in ("/img/sprite/unknown_atk.webp", "/img/sprite/lubu_atk.png", "/img/sprite/LUBU_ATK.webp",
                    "/img/sprite/lubu_atk.webp.bak", "/img/sprite/..%2Flubu_atk.webp",
                    "/img/sprite/%2e%2e%2fapp.py"):
            r = c.get(bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)

    # ── 03: /전장/state rig·fighters 공격 포즈 메타 · 비밀 누설 0 ──
    def test_v183_03_state_atk_pose_meta_and_no_leak(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u2")
        self.edit_db(lambda db: db["u1"].setdefault("generals", {}).update({"여포": {"stars": 1, "level": 5, "xp": 0}}))
        self.edit_db(lambda db: db["u1"].update({"active_general": "여포", "faction": "촉(蜀)", "weapon": "염제방천화극", "tier": 2, "enhance_level": 20}))
        c, csrf = self._arena_client(name, pw)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        rig = st["state"]["me"]["rig"]
        self.assertEqual(rig["sprite_key"], "lubu")
        self.assertEqual(rig["sprite_atk_key"], "lubu_atk")
        self.assertAlmostEqual(rig["sprite_atk_ax"], samguk.SPRITE_ATK_FOOT_AX["lubu"], places=4)
        self.assertAlmostEqual(rig["sprite_atk_scale"], samguk.SPRITE_ATK_SCALE["lubu"], places=4)
        # 무명 도객(세력 없음) → wanderer / wanderer_atk
        wrig = samguk._arena_fighter_rig("촉(蜀)", "", "", "청룡언월도", 1, 5)
        self.assertEqual(wrig["sprite_key"], "wanderer")
        self.assertEqual(wrig["sprite_atk_key"], "wanderer_atk")
        # AI 상대 포함 양쪽 fighters 에 공격 포즈 메타
        self.rng(0.5)
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        for side in ("left", "right"):
            f = du["fighters"][side]
            base = f["sprite_key"]
            self.assertEqual(f["sprite_atk_key"], base + "_atk")
            self.assertTrue(0.2 < f["sprite_atk_ax"] < 0.8)
            self.assertTrue(0.75 < f["sprite_atk_scale"] <= 1.05)
            self.assertIn(f["sprite_atk_key"], samguk.SPRITE_KEYS)
        c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS)
        # 비밀 누설 0
        raw = json.dumps(st, ensure_ascii=False)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        real_hash = self.get_player("u1")["gunryeong_hash"]
        for bad in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                    "first_destroy_shield", "mystery_maps", "discoveries", "fatigue", "holder", real_hash):
            self.assertNotIn(bad, raw, f"/전장/state 누설: {bad}")
            self.assertNotIn(bad, page, f"/전장 HTML 누설: {bad}")

    # ── 04: /전장 HTML — 공격 포즈 스왑 + 초승달 검기·글린트·스피드라인·균열 + v1.8.3 ──
    def test_v183_04_arena_html_motion_and_arc_assets(self):
        name, pw = self._seed_gunryeong()
        c, _csrf = self._arena_client(name, pw)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("duelCanvas", page, "로그인 후 전장 HTML")
        for must in ("v1.8.4", "SPRITE_ATK_KEYS", "_atk.webp", "sprite_atk_ax", "sprite_atk_scale",
                     "atkKey", "drawCrescent", "addGlint", "addStreaks", "addCracks", "addSlash",
                     "windupFx", "dashFx", "crescentPath", "p.atk", "drawGlint", "drawStreak", "drawCracks"):
            self.assertIn(must, page, must)
        # 기존 유지 항목
        for keep in ("/img/sprite/", "cutinHero", "SPRITE_KEYS", "drawFighterSprite", "duelStage",
                     "secRank", "천하비무"):
            self.assertIn(keep, page, keep)
        self.assertNotIn("secFire", page, "적벽 화계 섹션 제거")
        for banned_cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "cdnjs", "<script src"):
            self.assertNotIn(banned_cdn, page, banned_cdn)
        # 이전 스프라이트 연출 잔재(직선 슬래시) 제거 확인
        self.assertNotIn("function drawSlash(", page)

    # ── 05: v1.8.2 규칙 보존 — PvP 전용 랭킹·일일 한도(10/20)·조운 일품 1위 ──
    def test_v183_05_previous_rules_intact(self):
        self.assertEqual(samguk.DAILY_DUEL_LIMIT, 10)
        self.assertEqual(samguk.DUEL_AI_DAILY_LIMIT, 20)
        self.assertEqual(samguk.DUEL_RANK_REWARD_TABLE[0]["tickets"], 0, "[v2.10.0] 시즌 보상 OFF")
        self.assertEqual(samguk.DUEL_RANK_REWARD_TABLE[0]["gold"], 0)
        self.assertEqual(samguk.DUEL_RANK_TIERS[0]["tickets"], 0, "[v2.10.0] 관직 승급 보상 OFF")
        # 무기별 스프라이트 키 매핑은 그대로 (idle 키 기준)
        self.assertEqual(samguk._general_sprite_key("여포", ""), "lubu")
        self.assertEqual(samguk._general_sprite_key("마초", ""), "machao")
        self.assertEqual(samguk._general_sprite_key("", "오(吳)"), "wanderer")
        self.assertEqual(samguk.GENERALS["조운"]["grade"], "일품 명장")


class TestV220ArtExpansion(SamgukTestCase):
    """[v2.2.0] 천하비무 유화 원화 대확충 — 명장 22인+보스 3인 고유 스프라이트(29×2=58 WebP) · 무대 배경 4종 · VFX 16종 ·
    스마트 지연 프리로드 · HUD 초상화 썸네일 · 무대 배지 · poseBlend 70ms 크로스페이드 · 기본 무공/관우·장비·조조 필살기 VFX."""

    ARENA = "/%EC%A0%84%EC%9E%A5"
    NEW_SPRITE_KEYS = ("machao", "huangzhong", "weiyan", "zhangliao", "xiahoudun", "xuchu", "dianwei", "xunyu",
                       "caoren", "xuhuang", "zhanghe", "ganning", "taishi", "huanggai", "zhoutai",
                       "zhangbao", "huaxiong", "sunce")
    NEW_VFX_KEYS = ("heavy_cleave", "quick_flurry", "guard_parry", "clash_burst", "crit_flash",
                    "guanyu_crescent", "zhangfei_roar", "caocao_dominion")
    STAGE_KEYS = ("duel_yellow", "duel_hulao", "duel_redcliff", "duel_imperial")

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 15, 0, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    def _client_and_page(self, uid="u1", name="관운장", pw="pw-2200"):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = "촉(蜀)"
            p["weapon"] = "청룡신월도"
            p["tier"] = 2
            p["enhance_level"] = 18
            p["generals"] = {"관우": {"stars": 2, "level": 9, "xp": 0},
                             "장비": {"stars": 2, "level": 9, "xp": 0},
                             "조조": {"stars": 2, "level": 9, "xp": 0}}
            p["active_general"] = "관우"
        self.edit_db(_mut)
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, page, st.get("csrf")

    # ── 01: 버전 2.2.0 · /health ──────────────────────────────────────────────
    def test_v220_01_version_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))
        self.assertIn("players", h)
        self.assertEqual(h["scenes"], 18)   # 기존 씬 화이트리스트 18 유지 (무대 배경은 별도 화이트리스트)
        self.assertEqual(h["territories"], 15)

    # ── 02: 스프라이트 58 WebP (29 idle + 29 atk) 전부 200 · 404 · 파일 검수 ──────
    def test_v220_02_all_58_sprites_serving_and_assets(self):
        self.assertEqual(len(samguk.SPRITE_IDLE_KEYS), 29)
        self.assertEqual(len(samguk.SPRITE_ATK_KEYS), 29)
        self.assertEqual(len(samguk.SPRITE_KEYS), 58)
        for k in self.NEW_SPRITE_KEYS:
            self.assertIn(k, samguk.SPRITE_IDLE_KEYS)
            self.assertIn(k + "_atk", samguk.SPRITE_KEYS)
        c = samguk.app.test_client()
        total = 0
        for key in samguk.SPRITE_KEYS:
            r = c.get("/img/sprite/" + key + ".webp", headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/webp", key)
            self.assertIn("max-age=86400", r.headers.get("Cache-Control", ""), key)
            body = r.data
            self.assertEqual(body[:4], b"RIFF", key)
            self.assertEqual(body[8:12], b"WEBP", key)
            self.assertGreater(len(body), 20000, key + " 너무 작음")
            self.assertLess(len(body), 200000, key + " 너무 큼")
            total += len(body)
        self.assertLess(total, 5200 * 1024, "스프라이트 58종 총 용량 5.2MB 미만")
        for bad in ("unknown", "machao.png", "MACHAO", "machao.webp.bak", "xiahoudun_atk2",
                    "..%2Fapp", "%2e%2e%2fapp.py", "..%2Fscenes%2Fduel_imperial.jpg"):
            r = c.get("/img/sprite/%s.webp" % bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)
        sprite_dir = os.path.join(samguk.STATIC_DIR, "sprites")
        for k in self.NEW_SPRITE_KEYS:
            for suffix in ("", "_atk"):
                p = os.path.join(sprite_dir, k + suffix + ".webp")
                self.assertTrue(os.path.isfile(p), p)
                self.assertGreater(os.path.getsize(p), 20000, p)
                self.assertLess(os.path.getsize(p), 200000, p)
                if getattr(samguk, "PIL_AVAILABLE", False):
                    from PIL import Image
                    with Image.open(p) as im:
                        self.assertEqual(im.mode, "RGBA", p)
                        self.assertEqual(im.size[1], 560, p)
                        self.assertGreater(im.size[0], 240, p)
                        self.assertEqual(im.getpixel((2, 2))[3], 0, p + " 모서리 불투명")
                        self.assertEqual(im.getpixel((im.size[0] - 3, 2))[3], 0, p + " 모서리 불투명")
            self.assertTrue(0.2 < samguk.SPRITE_FOOT_AX[k] < 0.8, k + " 발 기준점")
            self.assertTrue(0.2 < samguk.SPRITE_ATK_FOOT_AX[k] < 0.8, k + " atk 발 기준점")
            self.assertTrue(0.8 <= samguk.SPRITE_ATK_SCALE[k] <= 1.02, k + " atk 체구 배율")

    # ── 03: 명장 22인 전원 고유 매핑(중복 0) + 연습 보스 3인 고유 키 ───────────────
    def test_v220_03_all_generals_and_bosses_unique_mapping(self):
        self.assertEqual(len(samguk.GENERALS), 22)
        self.assertEqual(len(samguk.SPRITE_GENERAL_KEYS), 22)
        keys = [samguk._general_sprite_key(g, "") for g in samguk.GENERALS]
        self.assertEqual(len(set(keys)), 22, "명장 22인 전원 고유 스프라이트(중복 0)")
        seen = set()
        for g in samguk.GENERALS:
            k = samguk._general_sprite_key(g, "")
            self.assertEqual(samguk.SPRITE_GENERAL_KEYS[g], k, g)
            self.assertIn(k, samguk.SPRITE_IDLE_KEYS, g)
            self.assertTrue(os.path.isfile(os.path.join(samguk.SPRITE_IMG_DIR, k + ".webp")), g)
            self.assertTrue(os.path.isfile(os.path.join(samguk.SPRITE_IMG_DIR, k + "_atk.webp")), g)
            self.assertNotIn(k, ("wei_elite", "shu_elite", "wu_elite", "wanderer"), g)
            seen.add(k)
        self.assertEqual(seen, set(keys))
        # 연습 보스 3인 — 고유 키 + 서로 겹침 없음 + 기존 명장 키와도 겹침 없음
        self.assertEqual(samguk.SPRITE_BOSS_KEYS, {"황건 장보": "zhangbao", "서량 화웅": "huaxiong", "동패왕 손책": "sunce"})
        boss_keys = [samguk._general_sprite_key("", "", b) for b in ("황건 장보", "서량 화웅", "동패왕 손책")]
        self.assertEqual(boss_keys, ["zhangbao", "huaxiong", "sunce"])
        self.assertEqual(len(set(boss_keys)), 3)
        self.assertEqual(set(boss_keys) & seen, set())
        # 무명 도객·미등록 → wanderer
        self.assertEqual(samguk._general_sprite_key("", "촉(蜀)"), "wanderer")
        self.assertEqual(samguk._general_sprite_key("", "", "아무개"), "wanderer")
        self.assertEqual(samguk._general_sprite_key("없는장군", "기타", "모르는사람"), "wanderer")

    # ── 04: VFX 16종 200 · 미등록/경로이탈 404 · 총 용량 < 1MB · 순수 블랙 테두리 ────
    def test_v220_04_vfx_16_serving_whitelist_and_total_size(self):
        self.assertEqual(len(samguk.VFX_SPRITE_KEYS), 16)
        self.assertEqual(tuple(samguk.VFX_SPRITE_KEYS[-8:]), self.NEW_VFX_KEYS)
        c = samguk.app.test_client()
        total = 0
        for k in samguk.VFX_SPRITE_KEYS:
            r = c.get("/img/vfx/%s.webp" % k, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, k)
            self.assertEqual(r.mimetype, "image/webp", k)
            self.assertEqual(r.data[:4], b"RIFF", k)
            self.assertEqual(r.data[8:12], b"WEBP", k)
            self.assertGreater(len(r.data), 5000, k)
            total += len(r.data)
        self.assertLess(total, 1024 * 1024, "VFX 16종 총 용량 1MB 미만")
        for bad in ("evil", "heavy", "HEAVY_CLEAVE", "..%2Fapp", "heavy_cleave.png", "guanyu_crescent.jpg"):
            r = c.get("/img/vfx/%s.webp" % bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)
        for k in self.NEW_VFX_KEYS:
            self.assertTrue(os.path.isfile(os.path.join(samguk.VFX_IMG_DIR, k + ".webp")), k)
        if getattr(samguk, "PIL_AVAILABLE", False):
            from PIL import Image
            import numpy as np
            for k in self.NEW_VFX_KEYS:
                with Image.open(os.path.join(samguk.VFX_IMG_DIR, k + ".webp")) as im:
                    arr = np.asarray(im.convert("RGB"))
                    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])
                    self.assertLessEqual(int(border.max()), 24, k + " 회색 테두리")
                    self.assertGreater(int(arr.max()), 140, k + " 빛 영역 없음")

    # ── 05: 무대 배경 4종 200 · 404 · 800×400 JPEG · 기존 duel.jpg 유지 ────────────
    def test_v220_05_stage_backgrounds_serving_and_404(self):
        self.assertEqual(set(samguk.DUEL_STAGE_ASSETS.keys()), set(self.STAGE_KEYS))
        self.assertEqual(len(samguk.DUEL_STAGE_ASSETS), 4)
        c = samguk.app.test_client()
        for k in self.STAGE_KEYS:
            r = c.get("/img/scene/%s.jpg" % k, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, k)
            self.assertEqual(r.mimetype, "image/jpeg", k)
            self.assertTrue(r.data.startswith(b"\xff\xd8\xff"), k)
            self.assertGreater(len(r.data), 30000, k)
            self.assertLess(len(r.data), 200 * 1024, k)
            if getattr(samguk, "PIL_AVAILABLE", False):
                from PIL import Image
                with Image.open(os.path.join(samguk.SCENE_IMG_DIR, k + ".jpg")) as im:
                    self.assertEqual(im.size, (800, 400), k)
        self.assertEqual(c.get("/img/scene/duel.jpg", headers=BASE_HEADERS).status_code, 200)
        for bad in ("duel_unknown", "duel_boss", "duel_elite", "duel_duel", "..%2Fapp"):
            r = c.get("/img/scene/%s.jpg" % bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)
        self.assertEqual(len(samguk.SCENE_ASSETS), 18, "기존 SCENE_ASSETS 18 불변")

    # ── 06: 무대 자동 매칭 + duel 상태(duel_bg_key/label) + 보스 3인 스프라이트 ────
    def test_v220_06_duel_stage_bg_wired_into_duel_state(self):
        self.assertEqual(samguk._duel_stage_info("초급"), {"duel_bg_key": "duel_yellow", "duel_bg_label": "황건 토벌전"})
        self.assertEqual(samguk._duel_stage_info("중급")["duel_bg_key"], "duel_hulao")
        self.assertEqual(samguk._duel_stage_info("여포")["duel_bg_key"], "duel_hulao")
        self.assertEqual(samguk._duel_stage_info("상급")["duel_bg_key"], "duel_redcliff")
        self.assertEqual(samguk._duel_stage_info("pvp", "pvp")["duel_bg_key"], "duel_imperial")
        self.assertEqual(samguk._duel_stage_info("pvp", "pvp_live")["duel_bg_label"], "낙양 황궁 연무장")
        self.assertEqual(samguk._duel_stage_info("", "ai"), {"duel_bg_key": "duel", "duel_bg_label": "달빛 검무장"})
        c, _page, csrf = self._client_and_page()
        for tier, bgk, boss_key, label in (("초급", "duel_yellow", "zhangbao", "황건 토벌전"),
                                           ("중급", "duel_hulao", "huaxiong", "호로관 화염 성문"),
                                           ("상급", "duel_redcliff", "sunce", "적벽 수군 전선"),
                                           ("여포", "duel_hulao", "lubu", "호로관 화염 성문")):
            d = c.post(self.ARENA + "/duel/start", json={"tier": tier, "csrf": csrf}, headers=BASE_HEADERS).get_json()
            self.assertTrue(d["ok"], "%s: %s" % (tier, d.get("error")))
            du = d["state"]["duel"]
            self.assertEqual(du["duel_bg_key"], bgk, tier)
            self.assertEqual(du["duel_bg_label"], label, tier)
            self.assertEqual(du["fighters"]["right"]["sprite_key"], boss_key, tier)
            self.assertEqual(du["fighters"]["right"]["sprite_atk_key"], boss_key + "_atk", tier)
            self.assertEqual(du["fighters"]["left"]["sprite_key"], "guanyu", tier)
            c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS)
        # 유저 대결(PvP) → 낙양 황궁 연무장
        self.post("내정보", "u2")
        self.edit_db(lambda db: db["u2"].setdefault("generals", {}).update({"마초": {"stars": 1, "level": 6, "xp": 0}}))
        self.edit_db(lambda db: db["u2"].update({"name": "서량의 금마", "active_general": "마초", "faction": "촉(蜀)", "weapon": "방천화극"}))
        d = c.post(self.ARENA + "/duel/start", json={"opponent": "서량의 금마", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"], d.get("error"))
        du = d["state"]["duel"]
        self.assertEqual(du["duel_bg_key"], "duel_imperial")
        self.assertEqual(du["duel_bg_label"], "낙양 황궁 연무장")
        self.assertEqual(du["fighters"]["right"]["sprite_key"], "machao")
        self.assertEqual(du["fighters"]["right"]["sprite_atk_key"], "machao_atk")
        c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS)

    # ── 07: 실시간 유저 대결 방 뷰도 낙양 황궁 연무장 ────────────────────────────
    def test_v220_07_pvp_live_room_uses_imperial_stage(self):
        st = {"name": "관운장", "label": "[일품 명장] 관우", "general": "관우", "grade": "일품 명장", "weapon": "청룡신월도",
              "tier": 2, "enhance": 18, "color": "#22d3ee", "skill": "청룡언월참", "hp": 100, "resonance": False,
              "weapon_skill": {"skill": "청룡 파천참", "color": "#22d3ee", "scale_label": "[극의]"}}
        st2 = dict(st, name="강동의 패왕", label="[일품 명장] 손책", general="", weapon="방천화극", color="#ef4444", hp=90)
        room = {"code": "ABCD", "status": "active", "round": 1, "created_at": self.now, "updated_at": self.now,
                "host_stats": st, "guest_stats": st2, "host_faction": "촉(蜀)", "guest_faction": "오(吳)",
                "host_hp": 100, "host_max_hp": 100, "host_qi": 1, "guest_hp": 90, "guest_max_hp": 100, "guest_qi": 0,
                "host_move": "", "guest_move": "", "host_move_round": 0, "guest_move_round": 0,
                "turn_deadline": self.now + 30}
        v = samguk._pvp_duel_view(room, "host")
        self.assertEqual(v["duel_bg_key"], "duel_imperial")
        self.assertEqual(v["duel_bg_label"], "낙양 황궁 연무장")
        self.assertEqual(v["fighters"]["left"]["sprite_key"], "guanyu")
        self.assertEqual(v["fighters"]["left"]["sprite_atk_key"], "guanyu_atk")

    # ── 08: /전장 프런트엔드 — 무대 로더·배지·초상화·스마트 지연 프리로드·VFX 8종·poseBlend ──
    def test_v220_08_arena_page_frontend_features(self):
        _c, page, _csrf = self._client_and_page()
        self.assertIn("삼국의 서막 v2.10.1", page)
        for must in ("v2.4.0", 'id="stageLabel"', 'id="lPortrait"', 'id="rPortrait"',
                     "STAGE_SCENE_SRC", "duel_bg_key", "duel_bg_label", "stageLabel",
                     "function applyStageFromState(st)", "function ensureStageBg(key)", "function ensureFighterSprites(key)",
                     "function queueBackgroundPreload(items)", "function stepBackgroundPreload()", "BG_PRELOAD_QUEUE",
                     "function onSpriteLoaded(k)", "function preloadOneSprite(k)",
                     "var SPRITE_KEYS = ['lubu'", "'machao', 'huangzhong', 'weiyan'", "'zhangbao', 'huaxiong', 'sunce'",
                     "function paintPortrait(side, key)", "function paintPortraits()", "function portraitInfo(key, img)",
                     "function playBasicVfx(kind, opt)", "playBasicVfx('clash_burst'", "playBasicVfx('heavy_cleave'",
                     "playBasicVfx('quick_flurry'", "playBasicVfx('guard_parry'", "playBasicVfx('crit_flash'",
                     "'heavy_cleave', 'quick_flurry', 'guard_parry', 'clash_burst', 'crit_flash'",
                     "'guanyu_crescent', 'zhangfei_roar', 'caocao_dominion'",
                     "function ensureVfx(k)", "function preloadVfxKeys(keys)", "window.__arenaV220 = {",
                     "ult_zhangfei: { key: 'zhangfei_roar'", "ult_caocao: { key: 'caocao_dominion'",
                     "ult_guanyu: { key: 'guanyu_crescent'",
                     "'장비': '장팔의 포효', '조조': '난세의 간웅'", "'장팔의 포효': 'ult_zhangfei', '난세의 간웅': 'ult_caocao'",
                     "fx.blendDur = 70; fx.blendKind = 'out';", "fx.blendDur = 190; fx.blendKind = 'sine';",
                     "var aIdleK = clamp((0.60 - blend) / 0.35, 0, 1);", "var aAtkK = clamp((blend - 0.25) / 0.35, 0, 1);",
                     "duel_yellow: '/img/scene/duel_yellow.jpg'", "duel_hulao: '/img/scene/duel_hulao.jpg'",
                     "duel_redcliff: '/img/scene/duel_redcliff.jpg'", "duel_imperial: '/img/scene/duel_imperial.jpg'",
                     "STAGE_ATMOS", "ev.crit) { playBasicVfx('crit_flash'", "ev.enemy_crit) { playBasicVfx('crit_flash'"):
            self.assertIn(must, page, must)
        # 예전처럼 시작 시 58장을 전부 즉시 내려받지 않는다 (스마트 지연 프리로드)
        self.assertNotIn("for (var i = 0; i < SPRITE_KEYS.length; i++) { preloadOneSprite(SPRITE_KEYS[i]); }", page)
        self.assertNotIn("for (var j = 0; j < SPRITE_ATK_KEYS.length; j++) { preloadOneSprite(SPRITE_ATK_KEYS[j]); }", page)
        # 매치업에 맞는 무대만 먼저 로드 — ensureStageBg(키) 로 지연 로드
        self.assertIn("ensureStageBg(k);", page)
        # 초상화 캔버스는 카드 안에 들어간다
        self.assertLess(page.index('id="lPortrait"'), page.index('id="lName"'))
        self.assertLess(page.index('id="rPortrait"'), page.index('id="rName"'))

    # ── 09: /전장 인라인 JS esprima 구문 검증 ────────────────────────────────────
    def test_v220_09_inline_js_esprima_syntax_ok(self):
        try:
            import esprima
        except Exception as e:  # pragma: no cover
            self.skipTest("esprima 미설치: %s" % e)
        _c, page, _csrf = self._client_and_page()
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
        parsed = 0
        for sc in scripts:
            if not sc.strip():
                continue
            esprima.parseScript(sc)
            parsed += 1
        self.assertGreaterEqual(parsed, 1)

    # ── 10: 기존 v2.1.0 규칙·기능 100% 보존 ─────────────────────────────────────
    def test_v220_10_previous_v210_rules_intact(self):
        self.assertEqual(samguk.DAILY_DUEL_LIMIT, 10)
        self.assertEqual(samguk.DUEL_AI_DAILY_LIMIT, 20)
        self.assertEqual(samguk.DUEL_AI_DAILY_TICKET_CAP, 3)
        self.assertEqual(len(samguk.GENERALS), 22)
        self.assertEqual(samguk.GENERALS["조운"]["grade"], "일품 명장")
        self.assertEqual(len(samguk.DUEL_AI_TIERS), 4)
        for tier in ("초급", "중급", "상급", "여포"):
            self.assertIn(tier, samguk.DUEL_AI_TIERS)
        self.assertEqual(samguk.DUEL_MOVES, ("강격", "방비", "속격"))
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["power"], 5000)
        self.assertEqual(len(samguk.VFX_SPRITE_KEYS), 16)
        for keep in ("function drawVfxSprite(ctx, s, now, cfg, pass)", "globalCompositeOperation = 'screen';",
                     "function drawEffectsBack(ctx, w, h, now)", "function drawV200Back(ctx, w, h, now)",
                     "function drawDuelScene(ctx, w, h, now, t)", "function drawFighterSprite(ctx, side, now, w, h)",
                     "pvpPanel", "천하비무", "천하비무 장수 관직 랭킹", "종합 관직 순위", "명장별 최강자", "연습 수련"):
            self.assertIn(keep, samguk.ARENA_PAGE_TEMPLATE, keep)
        # [v2.4.0] 적벽 화계·천하 속보·최근 5전·자랑 카드 등 군더더기 UI 제거 확인
        for gone in ("적벽 화계", "secFire", "tabFire", "feedStrip", "천하 속보", "rankRecent", "최근 5전 전적",
                     "bragBtn", "자랑 카드 복사", "pcH2h", "pcBounty"):
            self.assertNotIn(gone, samguk.ARENA_PAGE_TEMPLATE, "제거 대상 잔재: " + gone)


if __name__ == "__main__":
    unittest.main(verbosity=2)


# ══════════════════════════════════════════════════════════════════════════════
class TestV180ArenaAndGenerals(SamgukTestCase):
    """[v1.8.0] 👑 명장 22인(4등급) · 2티어 +20강 환생 · 🔥 적벽 화계 · ⚔️ 천하비무(10회/일)
    · 무기 스킬 5종 · 검 강화 스케일 · 천하비무 3주 시즌 랭킹(파방+골드+군량) · /전장 웹 아레나 · Pillow 전투 프레임.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 22, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _mut_player(self, uid, fn):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            fn(p)
            samguk.save_db(db)
            return json.loads(json.dumps(p))

    def _duel_round_direct(self, uid, move):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, res = samguk.duel_round(p, move, self.now)
            samguk.save_db(db)
        return ok, res

    def _duel_start_direct(self, uid, tier_key="초급", opp_name=""):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, res = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key, opp_name=opp_name)
            samguk.save_db(db)
        return ok, res

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302, "전장 로그인 성공")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"]

    def _seed_gunryeong(self, uid="u1", pw="pw-1515"):
        self.post("군령 " + pw, uid)
        return self.get_player(uid)["name"], pw

    def _give_general(self, uid, gname, stars=0, level=1, xp=0, active=True):
        def _mut(db):
            p = db[uid]
            p.setdefault("generals", {})[gname] = {"stars": stars, "level": level, "xp": xp}
            if active:
                p["active_general"] = gname
        self.edit_db(_mut)

    def _force_duel_state(self, uid, **fields):
        def _mut(db):
            s = db[uid]["duel_session"]
            for k, v in fields.items():
                if isinstance(v, dict) and isinstance(s.get(k), dict):
                    s[k].update(v)
                else:
                    s[k] = v
        self.edit_db(_mut)

    # ── 01: 버전 · 씬 18종 · 명장 22인 4등급 카탈로그 ─────────────────────────
    def test_v180_01_version_scenes_and_general_catalog(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(len(samguk.SCENE_ASSETS), 18)
        for key in ("fire_attack", "general_summon", "duel"):
            self.assertIn(key, samguk.SCENE_ASSETS)
            self.assertIn(key, samguk.SCENE_CARDS)
            path = os.path.join(samguk.SCENE_IMG_DIR, key + ".jpg")
            self.assertTrue(os.path.isfile(path), key)
            from PIL import Image
            im = Image.open(path)
            self.assertEqual(im.size, (800, 400), key)
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["scenes"], 18)
        # 등급 4단계 + 확률 합 100%
        self.assertEqual(samguk.GENERAL_GRADES, ["천하무쌍", "일품 명장", "절세 맹장", "선봉 무장"])
        self.assertEqual(sum(samguk.GENERAL_GACHA_RATES.values()), 100)
        self.assertEqual(samguk.GENERAL_GACHA_RATES["천하무쌍"], 5)
        self.assertEqual(samguk.GENERAL_GACHA_RATES["일품 명장"], 12)
        self.assertEqual(samguk.GENERAL_GACHA_RATES["절세 맹장"], 28)
        self.assertEqual(samguk.GENERAL_GACHA_RATES["선봉 무장"], 55)
        self.assertEqual(len(samguk.GENERALS), 22, "명장 22인")
        counts = {}
        for g in samguk.GENERALS.values():
            counts[g["grade"]] = counts.get(g["grade"], 0) + 1
        self.assertEqual(counts, {"천하무쌍": 1, "일품 명장": 7, "절세 맹장": 8, "선봉 무장": 6})
        # [v1.8.2] 등급 재조정 — 조자룡이 일품 명장 1번(천하무쌍 여포 다음), 마초 일품 승격, 손권·하후돈 절세
        self.assertEqual(list(samguk.GENERALS.keys())[:8], ["여포", "조운", "관우", "장비", "마초", "조조", "장료", "주유"])
        self.assertEqual(samguk.GENERALS["조운"]["grade"], "일품 명장")
        self.assertEqual(samguk.GENERALS["마초"]["grade"], "일품 명장")
        self.assertEqual(samguk.GENERALS["손권"]["grade"], "절세 맹장")
        self.assertEqual(samguk.GENERALS["하후돈"]["grade"], "절세 맹장")
        self.assertEqual(samguk.GENERALS["조운"]["fx"], {"dodge_pct": 18, "quick_pct": 30, "crit_pct": 8})
        self.assertIn("회피 +18%p", samguk.GENERALS["조운"]["skill_desc"])
        self.assertIn("속격 피해 +30%", samguk.GENERALS["조운"]["skill_desc"])
        self.assertIn("치명타 +8%p", samguk.GENERALS["조운"]["skill_desc"])
        for required in ("여포", "관우", "장비", "조운", "조조", "하후돈", "장료", "손권", "주유",
                         "마초", "황충", "허저", "전위", "순욱", "감녕", "태사자",
                         "조인", "서황", "장합", "황개", "주태", "위연"):
            self.assertIn(required, samguk.GENERALS)
        for name, g in samguk.GENERALS.items():
            self.assertTrue(g["skill"], name)
            self.assertIn(g["favored"], samguk.WEAPONS_T1, name)
            self.assertTrue(g["skill_desc"], name)
            self.assertTrue(g["fx"], name)
        self.assertEqual(samguk.GENERALS["여포"]["skill"], "천하무쌍격")
        self.assertEqual(samguk.GENERALS["관우"]["skill"], "청룡언월참")
        self.assertEqual(samguk.GENERALS["주유"]["skill"], "적벽화검")
        # [v1.9.0] 등급 기본 능력 상향(체감 병력 1:1) — 5000/3000/2000/1200 · 2티어 +20강 검보다 강하다
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["power"], 5000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["power"], 3000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["power"], 2000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["power"], 1200)
        for g, (hp, atk, df) in {"천하무쌍": (3900, 1100, 390), "일품 명장": (3100, 860, 310),
                                 "절세 맹장": (2600, 720, 260), "선봉 무장": (2200, 620, 220)}.items():
            self.assertEqual((samguk.GENERAL_GRADE_INFO[g]["hp"], samguk.GENERAL_GRADE_INFO[g]["atk"],
                              samguk.GENERAL_GRADE_INFO[g]["def"]), (hp, atk, df), g)
        # 무기 스킬 5종(T1/T2)
        names = {samguk.weapon_skill_info(w, 1)["skill_name"] for w in samguk.WEAPONS_T1}
        self.assertEqual(names, {"청룡 파천참", "흑사 연환돌", "화극 파쇄격", "뇌정 반격파", "태양 삼연광"})
        for w1, w2 in samguk.TIER2_WEAPON_MAP.items():
            i1 = samguk.weapon_skill_info(w1, 1)
            i2 = samguk.weapon_skill_info(w2, 2)
            self.assertEqual(i1["skill_name"], i2["skill_name"])
            self.assertFalse(i1["is_t2"])
            self.assertTrue(i2["is_t2"])

    # ── 02: 스키마 기본값 · 구버전 무손실 마이그레이션 ────────────────────────
    def test_v180_02_schema_defaults_and_legacy_migration_lossless(self):
        np = samguk.new_player("신규", self.now)
        self.assertEqual(np["general_tickets"], 0, "무료 소환권 지급 없음")
        self.assertEqual(np["tier2_ascensions"], 0)
        self.assertEqual(np["generals"], {})
        self.assertEqual(np["active_general"], "")
        self.assertEqual(np["duel_date"], "")
        self.assertEqual((np["duel_count"], np["duel_wins"], np["duel_losses"], np["duel_streak"]), (0, 0, 0, 0))
        self.assertIsNone(np["duel_session"])
        self.assertEqual((np["fire_date"], np["fire_count"], np["fire_extra_used"], np["fire_solved"]), ("", 0, 0, 0))
        self.assertIsNone(np["fire_session"])
        self.assertEqual(np["duel_season_key"], "S1")
        self.assertEqual((np["duel_season_score"], np["duel_season_plays"]), (0, 0))
        self.assertEqual(np["duel_reward_notices"], [])
        # v1.7.1 구버전 세이브(신규 필드 전무) → 전 자산 무손실 보존 + 새 필드만 기본값
        legacy = {
            "name": "구주군", "faction": "촉(蜀)", "gold": 123_456_789, "troops": 40,
            "tier": 2, "weapon": "청룡신월도", "enhance_level": 14, "territories": {"형주": 3},
            "protect_tickets": 7, "iron": 11, "dragon_stone": 3, "food": 250,
            "gunryeong_hash": "abc", "gunryeong_salt": "def", "first_destroy_shield": False,
            "mystery_maps": 1, "craft_xp": 240, "craft_codex": {"1": 2},
            "troops_spear": 30, "troops_shield": 5, "troops_archer": 3, "troops_reserve": 2,
            "troops_migrated_v170": True,
        }
        p = samguk.normalize_player(dict(legacy), self.now)
        for k in ("gold", "troops", "tier", "weapon", "enhance_level", "territories", "protect_tickets",
                  "iron", "dragon_stone", "food", "gunryeong_hash", "gunryeong_salt", "first_destroy_shield",
                  "mystery_maps", "craft_xp", "craft_codex", "troops_spear", "troops_shield", "troops_archer", "troops_reserve"):
            self.assertEqual(p[k], legacy[k], f"기존 필드 보존: {k}")
        self.assertEqual(p["general_tickets"], 0)
        self.assertEqual(p["generals"], {})
        self.assertEqual(p["active_general"], "")
        self.assertEqual(p["duel_season_key"], "S1")
        # 멱등 + 손상 값 정화
        q = samguk.normalize_player(dict(p), self.now)
        self.assertEqual(json.dumps(p, sort_keys=True, ensure_ascii=False), json.dumps(q, sort_keys=True, ensure_ascii=False))
        dirty = {"generals": {"여포": {"stars": 99, "level": 99, "xp": -5}, "없는장군": {"stars": 1}, "관우": "broken"},
                 "active_general": "없는장군", "general_tickets": -3, "fire_extra_used": 99}
        d = samguk.normalize_player(dirty, self.now)
        self.assertEqual(d["generals"], {"여포": {"stars": 5, "level": 20, "xp": 0}})
        self.assertEqual(d["active_general"], "")
        self.assertEqual(d["general_tickets"], 0)
        self.assertEqual(d["fire_extra_used"], samguk.FIRE_EXTRA_DAILY_LIMIT)

    # ── 03: 장군 소환 등급 확률 · 소환권 소모 · 자동 장착 ─────────────────────
    def test_v180_03_general_gacha_rates_and_summon(self):
        uid = "g-sum"
        self.post("내정보", uid)
        r = self.all_text(self.post("장군 소환", uid))
        self.assertIn("소환권이 없습니다", r)
        self.assertEqual(self.get_player(uid)["general_tickets"], 0)
        self._set(uid, general_tickets=10)
        # 0.0 → 천하무쌍(5%) · 1번째 rng 는 등급, 2번째 rng 는 명장 선택
        calls = []
        def fixed(v):
            return lambda: v
        # rng=0.03 → 등급 5% 구간 → 여포 (pool 1명)
        self.rng(0.03)
        d = self.post("장군 소환", uid)
        t = self.all_text(d)
        self.assertIn("여포", t)
        self.assertIn("천하무쌍", t)
        p = self.get_player(uid)
        self.assertEqual(p["general_tickets"], 9)
        self.assertEqual(p["generals"]["여포"], {"stars": 0, "level": 1, "xp": 0})
        self.assertEqual(p["active_general"], "여포", "첫 장군은 자동 장착")
        card = self.cards(d)[0]
        self.assertTrue(card["thumbnail"]["imageUrl"].endswith("/img/scene/general_summon.jpg"))
        # rng=0.10 → 일품 명장(5~17%) · pool 선택 rng 동일값 0.10
        self.rng(0.10)
        self.post("장군 소환", uid)
        p = self.get_player(uid)
        owned = [n for n in p["generals"] if n != "여포"]
        self.assertEqual(len(owned), 1)
        self.assertEqual(samguk.GENERALS[owned[0]]["grade"], "일품 명장")
        # rng=0.30 → 절세 맹장(17~45%)
        self.rng(0.30)
        self.post("장군 소환", uid)
        p = self.get_player(uid)
        new2 = [n for n in p["generals"] if n not in (owned[0], "여포")]
        self.assertEqual(len(new2), 1)
        self.assertEqual(samguk.GENERALS[new2[0]]["grade"], "절세 맹장")
        # rng=0.70 → 선봉 무장(45~100%)
        self.rng(0.70)
        self.post("장군 소환", uid)
        p = self.get_player(uid)
        new3 = [n for n in p["generals"] if n not in (owned[0], "여포", new2[0])]
        self.assertEqual(len(new3), 1)
        self.assertEqual(samguk.GENERALS[new3[0]]["grade"], "선봉 무장")
        self.assertEqual(p["general_tickets"], 6)
        self.assertEqual(p["active_general"], "여포", "이미 대표 장군이 있으면 자동 장착을 바꾸지 않는다")

    # ── 04: 중복 돌파(+1~+5) · +5 중복 보상 ────────────────────────────────────
    def test_v180_04_general_duplicate_breakthrough_and_max_compensation(self):
        uid = "g-dup"
        self.post("내정보", uid)
        self._set(uid, general_tickets=10)
        self.rng(0.01)  # 여포
        self.post("장군 소환", uid)
        self.rng(0.01)
        d = self.post("장군 소환", uid)
        self.assertIn("돌파", self.all_text(d))
        self.assertEqual(self.get_player(uid)["generals"]["여포"]["stars"], 1)
        self._set(uid, generals={"여포": {"stars": 5, "level": 1, "xp": 0}}, active_general="여포")
        gold_before = self.get_player(uid)["gold"]
        self.rng(0.01)
        d = self.post("장군 소환", uid)
        p = self.get_player(uid)
        self.assertEqual(p["generals"]["여포"]["stars"], 5, "+5 상한 유지")
        self.assertEqual(p["gold"], gold_before + samguk.GENERAL_DUPLICATE_MAX_GOLD, "1,500만 G 보상")
        self.assertIn("1,500만", self.all_text(d))
        self.assertEqual(p["general_tickets"], 7)

    # ── 05: 전속 병기 공명(+15%) · T2 공명 · 미공명 ───────────────────────────
    def test_v180_05_weapon_resonance_mult_and_tier2(self):
        uid = "g-res"
        self.post("내정보", uid)
        self._give_general(uid, "여포")
        self._set(uid, tier=1, weapon="방천화극", enhance_level=0)
        p = self.norm(uid)
        self.assertTrue(samguk.weapon_resonates(p, "여포"))
        res_power = samguk.general_power_bonus(p)
        self.assertEqual(res_power, 5750, "5000 × 1.15 = 5750")
        self._set(uid, weapon="청룡언월도")
        p = self.norm(uid)
        self.assertFalse(samguk.weapon_resonates(p, "여포"))
        self.assertEqual(samguk.general_power_bonus(p), 5000)
        # 2티어 신병기(염제방천화극)도 공명
        self._set(uid, tier=2, weapon="염제방천화극")
        p = self.norm(uid)
        self.assertTrue(samguk.weapon_resonates(p, "여포"))
        self.assertEqual(samguk.general_power_bonus(p), 5750)

    def norm(self, uid):
        with samguk.DB_LOCK:
            p = samguk.load_db()[uid]
            return samguk.normalize_player(p, self.now)

    # ── 06: 장군 훈련 — 군량 20석/골드 500만 · 다중 레벨업 · Lv.20 상한 ─────────
    def test_v180_06_training_food_gold_and_multi_level(self):
        uid = "g-train"
        self.post("내정보", uid)
        self._give_general(uid, "관우")
        self._set(uid, food=100, gold=20_000_000)
        d = self.post("장군 훈련", uid)
        p = self.get_player(uid)
        self.assertEqual(p["food"], 80, "군량 20석 차감")
        self.assertEqual(p["generals"]["관우"], {"stars": 0, "level": 2, "xp": 0}, "Lv.1 필요 XP 100 → 레벨업")
        self.assertIn("레벨업", self.all_text(d))
        self.assertIn("병력 +", self.all_text(d))
        # 장군 훈련 골드 — 500만 G → +100 XP (관우는 train_gold_pct 없음)
        self.post("장군 훈련 골드", uid)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 15_000_000)
        self.assertEqual(p["generals"]["관우"]["level"], 2)
        self.assertEqual(p["generals"]["관우"]["xp"], 100, "Lv.2 필요 XP 200 → 아직 100/200")
        # 여포 '수련 골드 +25%' — 골드 훈련 시 125 XP
        self._give_general(uid, "여포")
        self.rng(0.5)
        self.post("장군 훈련 골드", uid)
        self.assertEqual(self.get_player(uid)["generals"]["여포"]["level"], 2, "125 XP → Lv.2")
        self.assertEqual(self.get_player(uid)["generals"]["여포"]["xp"], 25)
        # 다중 레벨업: Lv.3 XP 0 + 1200 XP → Lv.6 XP 0 (300+400+500)
        self._set(uid, generals={"관우": {"stars": 0, "level": 3, "xp": 0}}, food=500)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = samguk.normalize_player(db[uid], self.now)
            gained = samguk._general_add_xp(p, "관우", 1200)
            samguk.save_db(db)
        self.assertEqual(gained, 3)
        self.assertEqual(p["generals"]["관우"], {"stars": 0, "level": 6, "xp": 0})
        # Lv.20 상한
        self._set(uid, generals={"관우": {"stars": 0, "level": 20, "xp": 0}}, active_general="관우", food=100, gold=10_000_000)
        t = self.all_text(self.post("장군 훈련", uid))
        self.assertIn("최고 훈련 Lv.20", t)
        self.assertEqual(self.get_player(uid)["food"], 100)
        # 자원 부족 거절 (차감 없음)
        self._set(uid, generals={"관우": {"stars": 0, "level": 1, "xp": 0}}, active_general="관우", food=5, gold=100)
        self.assertIn("군량이 부족", self.all_text(self.post("장군 훈련", uid)))
        self.assertIn("자금이 부족", self.all_text(self.post("장군 훈련 골드", uid)))
        self.assertEqual(self.get_player(uid)["food"], 5)
        self.assertEqual(self.get_player(uid)["gold"], 100)

    # ── 07: 장군 명령 — 목록/장착/정보 + 스킬·체감 병력 표시 ────────────────────
    def test_v180_07_general_commands_equip_list_and_power_display(self):
        uid = "g-cmd"
        self.post("내정보", uid)
        self._give_general(uid, "관우", stars=1, level=3)
        self._give_general(uid, "여포", active=False)
        self._set(uid, weapon="방천화극", enhance_level=0)
        t = self.all_text(self.post("장군", uid))
        self.assertIn("명장 22인", t)
        self.assertIn("천하무쌍", t)
        self.assertIn("일품 명장", t)
        self.assertIn("절세 맹장", t)
        self.assertIn("선봉 무장", t)
        self.assertIn("여포", t)
        self.assertIn("관우", t)
        self.assertIn("전투력 +", t)
        self.assertIn("명 체감", t)
        self.assertIn("무기 스킬", t)
        for alias in ("장군 목록", "명장", "장군 정보"):
            self.assertIn("명장 22인", self.all_text(self.post(alias, uid)))
        # 장군: 관우([일품 명장]) 3000 × 1.10(Lv3) × 1.12(+1돌) × 1.35(청룡언월참 검 강화 +35%) = 4989.6 → 4990
        # [v2.7.0] + 보유 중첩 여포(천하무쌍 Lv.1 +0돌) 각 20% = 1000 → 5990
        self.assertEqual(samguk.general_power_bonus(self.norm(uid)),
                         int(round(3000 * 1.10 * 1.12 * 1.35)) + int(round(5000 * 0.20)))
        t = self.all_text(self.post("장군 장착 여포", uid))
        self.assertIn("여포", t)
        self.assertEqual(self.get_player(uid)["active_general"], "여포")
        self.assertIn("전투력 +5,990", self.all_text(self.post("장군 선택 관우", uid)))
        self.assertEqual(self.get_player(uid)["active_general"], "관우")
        self.assertIn("보유하고 있지 않", self.all_text(self.post("장군 장착 손권", uid)))
        self.assertEqual(self.get_player(uid)["active_general"], "관우")
        info = self.all_text(self.post("내정보", uid))
        self.assertIn("대표 장군", info)
        self.assertIn("관우", info)
        self.assertIn("관직", info)
        self.assertNotIn("청룡언월참", info, "내정보 초심플 — 무기 스킬 설명 제외")
        self.assertNotIn("천하비무", info)

    # ── 08: 체감 병력 환산 · calc_power 보존/가산 ───────────────────────────────
    def test_v180_08_general_troop_equiv_and_calc_power(self):
        base = {"troops": 50, "enhance_level": 10, "tier": 1, "territories": {"형주": 2}}
        self.assertEqual(samguk.general_power_bonus(base), 0)
        self.assertEqual(samguk.general_troop_equiv(base), 0)
        self.assertEqual(samguk.calc_power(base), 50 * 10 + 10 * 15 + 2 * 25, "장군 없으면 기존 공식 그대로")
        p = dict(base, generals={"여포": {"stars": 0, "level": 1, "xp": 0}}, active_general="여포", weapon="청룡언월도")
        self.assertGreaterEqual(samguk.general_power_bonus(p), 5000)
        self.assertGreaterEqual(samguk.general_troop_equiv(p), 500)
        self.assertEqual(samguk.general_troop_equiv(p), int(round(samguk.general_power_bonus(p) / 10.0)))
        self.assertEqual(samguk.calc_power(p), samguk.calc_power(base) + samguk.general_power_bonus(p))
        # 레벨·돌파·공명 모두 상승
        p2 = dict(p, generals={"여포": {"stars": 3, "level": 10, "xp": 0}})
        self.assertGreater(samguk.general_power_bonus(p2), samguk.general_power_bonus(p))
        self.assertGreater(samguk.general_troop_equiv(p2), samguk.general_troop_equiv(p))
        p3 = dict(p, weapon="방천화극")
        self.assertGreater(samguk.general_power_bonus(p3), samguk.general_power_bonus(p), "전속 병기 공명 +15%")
        # 관우 검 강화 전투력 +35% — 같은 등급(일품 명장) 대비 더 높다
        guan = dict(base, generals={"관우": {"stars": 0, "level": 1, "xp": 0}}, active_general="관우", weapon="방천화극")
        self.assertEqual(samguk.general_power_bonus(guan), int(round(3000 * 1.35)))
        # 잘못된 active_general → 0
        bad = dict(p, active_general="없음")
        self.assertEqual(samguk.general_power_bonus(bad), 0)

    # ── 09: 전쟁 체감 병력 · 영지쟁탈 장군 보정 ────────────────────────────────
    def test_v180_09_war_effective_troops_and_contest_chance_general(self):
        # 양측 병력 50명 동일 — 장군 없는 쪽 vs 여포 장착 쪽
        a = {"troops": 50, "enhance_level": 0, "tier": 1, "territories": {}, "troops_migrated_v170": True}
        b = dict(a, generals={"여포": {"stars": 0, "level": 1, "xp": 0}}, active_general="여포", weapon="청룡언월도",
                 troops_spear=50, troops_shield=0, troops_archer=0, troops_reserve=0)
        a_full = dict(a, troops_spear=50, troops_shield=0, troops_archer=0, troops_reserve=0)
        self.assertEqual(samguk.general_troop_equiv(a_full), 0)
        self.assertEqual(samguk.general_troop_equiv(b), 500)
        chance_general = samguk.war_win_chance(50 + samguk.general_troop_equiv(b), 50)
        chance_plain = samguk.war_win_chance(50, 50)
        self.assertGreater(chance_general, chance_plain + 0.05, "장군 체감 병력으로 전쟁 승률이 크게 오른다")
        self.assertEqual(a["troops"], 50, "원본 병력 불변")
        # 장군 보정(±15%p) — 양측 모두 없으면 0.0 (기존 규칙 그대로)
        self.assertEqual(samguk.general_matchup_bonus(a_full, a_full, "war"), 0.0)
        self.assertEqual(samguk.general_matchup_bonus(a_full, a_full, "contest"), 0.0)
        self.assertGreater(samguk.general_matchup_bonus(b, a_full, "contest"), 0)
        self.assertLess(samguk.general_matchup_bonus(a_full, b, "contest"), 0)
        self.assertLessEqual(abs(samguk.general_matchup_bonus(b, a_full, "contest")), 15.0)
        # 영지쟁탈 승률 — 장군 없는 기존 계산 그대로 (회귀)
        c_no_gen, _b0, _f0 = samguk.territory_contest_chance(a_full, a_full, 1)
        self.assertEqual(round(c_no_gen, 1), 50.0)
        c_gen, _b1, _f1 = samguk.territory_contest_chance(b, a_full, 1)
        self.assertGreater(c_gen, c_no_gen)
        # [v2.5.0] 전쟁 명령은 삭제 — 영지쟁탈은 장군 보정이 그대로 반영된다
        uid, oid = "war-gen", "war-opp"
        self.post("내정보", uid)
        self.post("내정보", oid)
        self._set(uid, troops=50, gold=50_000_000, enhance_level=0, week_key=samguk.kst_week_key(self.now),
                  contest_date="", contest_count=0)
        self._set(oid, troops=50, gold=0, enhance_level=0, territories={"형주": 1},
                  week_key=samguk.kst_week_key(self.now))
        self.assertEqual(self.all_text(self.post("전쟁 " + self.get_player(oid)["name"], uid)),
                         samguk.REMOVED_FEATURE_TEXT)
        self._give_general(uid, "여포")
        self._set(uid, contest_date="", contest_count=0, gold=50_000_000, weapon="청룡언월도", enhance_level=0)
        self.rng(0.0)
        t2 = self.all_text(self.post("영지쟁탈 형주", uid))
        self.assertIn("영지쟁탈 승리", t2)
        self.assertIn("대표 장군", t2)
        self.assertEqual(self.get_player(uid)["territories"].get("형주"), 1)
        self.assertEqual(self.get_player(uid)["troops"], 50, "영지쟁탈 후에도 저장 병력 불변")

    # ── 10: [v2.7.0] 2티어 +20강 달성 — 자동 초기화 없음 · 원할 때 직접 '환생' ─────
    def test_v180_10_tier2_20_no_auto_reset_and_manual_rebirth(self):
        uid = "t2-20"
        self.post("내정보", uid)
        wk = samguk.kst_week_key(self.now)
        self._set(uid, tier=2, weapon="청룡신월도", enhance_level=19, gold=100_000_000,
                  general_tickets=0, tier2_ascensions=0, week_key=wk, week_score=0)
        self.rng(0.049)  # +19→+20 성공(5%)
        d = self.post("검강화", uid)
        p = self.get_player(uid)
        self.assertEqual(p["tier"], 2, "2티어 유지")
        self.assertEqual(p["enhance_level"], 20, "+20강 그대로")
        self.assertEqual(p["weapon"], "청룡신월도", "검 유지")
        self.assertEqual(p["general_tickets"], 0, "소환권 자동 지급 없음")
        self.assertEqual(p["tier2_ascensions"], 0, "자동 환생 없음")
        self.assertEqual(p["week_score"], samguk.MISSION_POINTS["enhance_20"], "enhance_20 주간 점수 지급")
        t = self.all_text(d)
        self.assertIn("+20강", t)
        self.assertIn("환생", t)
        self.assertIn("유지", t)
        card = self.cards(d)[0]
        self.assertEqual([b["label"] for b in card.get("buttons", [])][0], "환생")
        # 이미 +20강 — 재강화 불가 · 환생 안내 카드
        d2 = self.post("검강화", uid)
        self.assertIn("환생", self.all_text(d2))
        self.assertEqual(self.get_player(uid)["enhance_level"], 20)
        self.assertEqual(self.get_player(uid)["tier"], 2)
        # 그 상태에서 직접 '환생' → 소환권 +1장 + 1티어 +0강
        self.rng(0.5)
        d3 = self.post("환생", uid)
        p3 = self.get_player(uid)
        self.assertEqual(p3["general_tickets"], 1)
        self.assertEqual(p3["tier2_ascensions"], 1)
        self.assertEqual(p3["tier"], 1)
        self.assertEqual(p3["enhance_level"], 0)
        self.assertIn(p3["weapon"], samguk.WEAPONS_T1)
        self.assertIn("환생 완료", self.all_text(d3))
        # 1티어 +20강은 자동 지급 대상이 아니다 (판매/진급만)
        self._set(uid, tier=1, enhance_level=19, gold=100_000_000, general_tickets=0)
        self.rng(0.049)
        self.post("검강화", uid)
        p = self.get_player(uid)
        self.assertEqual(p["enhance_level"], 20, "1티어 +20강은 그대로")
        self.assertEqual(p["general_tickets"], 0)
        self.assertEqual(p["tier"], 1)

    # ── 11: 기존 플레이어 안전망 '환생' · 각성 · 소환권 교환 ───────────────────
    def test_v180_11_legacy_rebirth_command(self):
        uid = "legacy-rebirth"
        self.post("내정보", uid)
        # 1티어에서는 거절
        self.assertIn("2티어", self.all_text(self.post("환생", uid)))
        self.assertEqual(self.get_player(uid)["general_tickets"], 0)
        # 2티어 +19강은 아직 거절
        self._set(uid, tier=2, weapon="장팔사모", enhance_level=19, general_tickets=0)
        for alias in ("환생", "각성", "소환권 교환"):
            self.assertIn("+19강", self.all_text(self.post(alias, uid)), alias)
        self.assertEqual(self.get_player(uid)["general_tickets"], 0)
        # 2티어 +20강(기존 유저가 이미 보유) → 환생 1회
        self._set(uid, tier=2, weapon="흑룡장팔사모", enhance_level=20, gold=777)
        d = self.post("각성", uid)
        p = self.get_player(uid)
        self.assertEqual(p["general_tickets"], 1)
        self.assertEqual(p["tier"], 1)
        self.assertEqual(p["enhance_level"], 0)
        self.assertIn(p["weapon"], samguk.WEAPONS_T1)
        self.assertEqual(p["gold"], 777, "환생 수수료 없음")
        self.assertEqual(p["tier2_ascensions"], 1)
        self.assertTrue(self.cards(d), "환생 축하 카드")
        # 다시 환생 불가(1티어) — 중복 지급 없음
        self.assertIn("2티어", self.all_text(self.post("소환권 교환", uid)))
        self.assertEqual(self.get_player(uid)["general_tickets"], 1)
        # 2티어 +20강에서 '검강화'는 환생 버튼 카드
        self._set(uid, tier=2, weapon="청룡신월도", enhance_level=20)
        d = self.post("검강화", uid)
        card = self.cards(d)[0]
        self.assertEqual([b["label"] for b in card.get("buttons", [])][0], "환생")
        # 진급·강화 안내 문구에 보상 언급
        self._set(uid, tier=1, enhance_level=20, weapon="청룡언월도", general_tickets=0)
        self.assertIn("장군 소환권", self.all_text(self.post("진급", uid)))
        self._set(uid, tier=2, enhance_level=18, weapon="청룡신월도", gold=100_000_000)
        self.rng(0.0)
        self.assertIn("장군 소환권", self.all_text(self.post("검강화", uid)))

    # ── 12: 적벽 화계 결정론 진리표 — 27조합 모두 승리 경로 · 만능해 없음 ──────
    def test_v180_12_fire_all_27_combos_have_winning_path_and_no_universal_pair(self):
        """[v2.4.0] 적벽 화계 삭제 — 화계 계열 명령은 안내 한 줄, 상태 변화 없음, 진리표 함수 제거."""
        self.post("내정보", "fire-0")
        before = json.dumps(self.get_player("fire-0"), sort_keys=True)
        for cmd in ("화계", "적벽", "적벽 화계", "연환계", "위장퇴각", "기우제", "화공", "수공", "매복", "화계 추가", "적벽추가"):
            r = self.post(cmd, "fire-0")
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self.cards(r), [], cmd)
            self.assertEqual([q["label"] for q in r["template"].get("quickReplies", [])],
                             ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(json.dumps(self.get_player("fire-0"), sort_keys=True), before, "화계 입력으로 상태 불변")
        self.assertFalse(hasattr(samguk, "resolve_fire_tactic"), "화계 진리표 제거")
        self.assertFalse(hasattr(samguk, "fire_start"), "화계 시작 로직 제거")

    def test_v180_13_fire_turn1_turn2_rules_and_narratives(self):
        """[v2.4.0] 적벽 화계 1·2턴 규칙 제거 — 기존 fire_* 데이터 필드는 보존."""
        self.post("내정보", "fire-1")
        p = self.get_player("fire-1")
        for k in ("fire_date", "fire_count", "fire_extra_used", "fire_solved"):
            self.assertIn(k, p, "기존 화계 데이터 필드 보존")
        for cmd in ("연환계", "기우제", "화공", "매복"):
            self.assertEqual(self.all_text(self.post(cmd, "fire-1")), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(self.get_player("fire-1")["fire_count"], p["fire_count"])

    def test_v180_14_fire_daily_limits_3_free_plus_2_food_and_rewards(self):
        """[v2.4.0] 적벽 화계 일일 한도·보상 제거 — 화계 추가 포함 안내만, 군량·파괴방지권 불변."""
        uid = "fire-2"
        self.post("내정보", uid)
        self.set_player(uid, food=200, protect_tickets=0)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        for cmd in ("화계", "화계 추가", "화계추가", "적벽추가"):
            self.assertEqual(self.all_text(self.post(cmd, uid)), samguk.REMOVED_FEATURE_TEXT, cmd)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before)
        self.assertEqual(self.get_player(uid)["food"], 200)
        self.assertEqual(self.get_player(uid)["protect_tickets"], 0)

    def test_v180_15_fire_commands_routing_and_scene(self):
        """[v2.4.0] 화계 라우팅 제거 — 어떤 화계 입력도 씬 카드 없이 안내 한 줄."""
        uid = "fire-3"
        self.post("내정보", uid)
        for cmd in ("화계", "적벽 화계", "화계추가", "화공", "수공", "매복", "연환계", "위장퇴각", "기우제"):
            r = self.post(cmd, uid)
            self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertEqual(self.cards(r), [], f"{cmd}: 화계 씬 카드 금지")
        tut = self.all_text(self.post("튜토리얼", uid))
        self.assertNotIn("화계", tut)
        self.assertNotIn("적벽", tut)

    def test_v180_16_duel_hub_daily_limit_10_and_reset(self):
        uid = "duel-lim"
        self.post("내정보", uid)
        self.post("내정보", "duel-lim-opp")
        self._set("duel-lim-opp", name="맞수·강동")
        d = self.post("천하비무", uid)
        t = self.all_text(d)
        self.assertIn("천하비무", t)
        self.assertIn("10/10", t)
        self.assertIn("20/20", t, "AI 수련 별도 한도 표시")
        self.assertIn("유저 간 대결만 반영", t)
        self.assertIn("강격 > 방비", t)
        self.assertIn("천하비무 초급", t)
        self.assertIn("천하비무 여포", t)
        self.assertIn("천하비무 랭킹", t)
        card = self.cards(d)[0]
        self.assertTrue(card["thumbnail"]["imageUrl"].endswith("/img/scene/duel.jpg"))
        self.rng(0.5)
        # 유저 대결(PvP)만 10회 한도를 소진한다 — 매번 포기로 정리
        for i in range(samguk.DAILY_DUEL_LIMIT):
            r = self.post("천하비무 맞수강동", uid)
            self.assertIn("ROUND 1", self.all_text(r), f"PvP {i+1}회차")
            self.post("천하비무 포기", uid)
        p = self.get_player(uid)
        self.assertEqual(p["duel_count"], 10)
        self.assertEqual(p["duel_ai_daily_count"], 0, "AI 수련 카운터는 그대로")
        t = self.all_text(self.post("천하비무 맞수강동", uid))
        self.assertIn("유저 대결", t)
        self.assertIn("모두 마치셨습니다", t)
        self.assertEqual(self.get_player(uid)["duel_count"], 10)
        # PvP 한도가 차도 AI 수련은 별도 20회까지 가능
        self.assertIn("ROUND 1", self.all_text(self.post("천하비무 초급", uid)), "AI 수련은 PvP 10회 한도와 무관")
        self.assertEqual(self.get_player(uid)["duel_ai_daily_count"], 1)
        self.post("천하비무 포기", uid)
        # AI 수련 20회 소진 → 21번째 거절 (PvP 한도와 별개)
        self._set(uid, duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=samguk.DUEL_AI_DAILY_LIMIT)
        t_ai = self.all_text(self.post("천하비무 초급", uid))
        self.assertIn("연습 수련", t_ai)
        self.assertIn("모두 마치셨습니다", t_ai)
        # 다음 날 리셋 — 두 카운터 모두 0
        self.now = self.ts(2027, 1, 1, 0, 0, 3)
        samguk.now_ts = lambda: self.now
        self.assertIn("ROUND 1", self.all_text(self.post("천하비무 초급", uid)))
        self.assertEqual(self.get_player(uid)["duel_ai_daily_count"], 1)
        self.assertEqual(self.get_player(uid)["duel_count"], 0, "다음 날 PvP 카운터도 리셋")
        self.post("천하비무 포기", uid)
        self.assertIn("ROUND 1", self.all_text(self.post("천하비무 맞수강동", uid)), "다음 날 PvP 재개")
        self.assertEqual(self.get_player(uid)["duel_count"], 1)

    # ── 17: [v2.10.0] 천하비무 보상 OFF — 연습 수련 4단계 승/패 골드·군량·파방 0 (XP 유지) ─────
    def test_v180_17_duel_ai_rewards_all_tiers(self):
        uid = "duel-ai"
        self.post("내정보", uid)
        self._give_general(uid, "여포", level=5)
        def _win(tier_key, rng_v=0.5):
            # 적 체력 1로 낮추고, 예고를 '방비'로 고정 → '강격' 파쇄로 확정 승리
            self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0,
                      duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
                ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key)
                self.assertTrue(ok)
                s = p["duel_session"]
                s["enemy_hp"] = 1
                s["enemy_intent"] = "속격"
                s["enemy_stats"]["atk"] = 1
                s["enemy_stats"]["def"] = 1
                s["enemy_stats"]["enhance"] = 0
                s["enemy_stats"]["weapon_skill"] = {}
                samguk.save_db(db)
            self.rng(rng_v)
            before = self.get_player(uid)
            ok, ev = self._duel_round_direct(uid, "방비")
            self.assertTrue(ok)
            self.assertTrue(ev["finished"] and ev["result"] == "win", ev["log_lines"])
            return before, self.get_player(uid), ev
        def _lose(tier_key):
            self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0,
                      duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
                ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key)
                p["duel_session"]["my_hp"] = 1
                p["duel_session"]["enemy_intent"] = "강격"
                samguk.save_db(db)
            self.rng(0.5)
            before = self.get_player(uid)
            ok, ev = self._duel_round_direct(uid, "방비")  # 방비 vs 강격 = 방비 파쇄 → 1 HP 소멸
            self.assertTrue(ok and ev["finished"] and ev["result"] == "lose", ev["log_lines"])
            return before, self.get_player(uid), ev
        # [v2.10.0] DUEL_REWARDS_ENABLED=False — 4단계 승/패 모두 골드·군량·파방 0 · XP만 유지
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        for tier_key, xp_win, xp_lose in (("초급", 50, 20), ("중급", 90, 30), ("상급", 140, 40), ("여포", 200, 60)):
            b, a, ev = _win(tier_key)
            self.assertEqual(a["gold"], b["gold"], tier_key + " 승리 골드 0")
            self.assertEqual(a["food"], b["food"], tier_key + " 승리 군량 0")
            self.assertEqual(a["protect_tickets"], b["protect_tickets"], tier_key + " 승리 파방 0")
            self.assertEqual(a["duel_boss_tickets_today"], 0, tier_key + " 여포 파방 카운터 증가 없음")
            self.assertEqual(ev["reward"]["gold"], 0)
            self.assertEqual(ev["reward"]["tickets"], 0)
            self.assertEqual(ev["reward"]["xp"], xp_win)
            b, a, ev = _lose(tier_key)
            self.assertEqual(a["gold"], b["gold"], tier_key + " 패배 골드 0")
            self.assertEqual(ev["reward"]["gold"], 0)
            self.assertEqual(ev["reward"]["xp"], xp_lose)
            self.assertEqual(a["protect_tickets"], b["protect_tickets"])
        # 장군 XP 누적 — 패배에도 XP
        a = self.get_player(uid)
        self.assertGreater(a["generals"]["여포"]["level"] + a["generals"]["여포"]["xp"], 1)

    # ── 18: 천하비무 유저 대결 — 점 없는 이름 · 무명 도객 · 보상/점수 ──────────
    def test_v180_18_duel_pvp_dotfree_and_nameless_opponent(self):
        a, b = "pvp-a", "pvp-b"
        self.post("내정보", a)
        self.post("내정보", b)
        # 상대는 점박이 이름 + 장군 없음(무명 도객)
        self._set(b, name="왕항·형주")
        self._give_general(a, "관우", level=3)
        self._set(a, weapon="청룡언월도", enhance_level=12)
        ok, view = self._duel_start_direct(a, opp_name="왕항형주")  # 가운뎃점 없이 입력
        self.assertTrue(ok, view)
        self.assertEqual(view["mode"], "pvp")
        self.assertEqual(view["opp_name"], "왕항·형주")
        self.assertEqual(view["opp_label"], "무명 도객", "장군 없는 상대는 무명 도객")
        # 자기 자신에게 도전 불가 (상대 b 는 다른 이름으로)
        self._set(b, name="이름둘·강동")
        self._set(a, name="왕항·형주", duel_session=None)
        ok2, err = self._duel_start_direct(a, opp_name="왕항형주")
        self.assertFalse(ok2, "자기 자신 도전 불가")
        # 존재하지 않는 상대 거절
        ok3, err3 = self._duel_start_direct(a, opp_name="없는사람")
        self.assertFalse(ok3)
        self.assertIn("찾지 못했습니다", err3)
        # 다시 정상 PvP 세팅
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db[a]; samguk.normalize_player(p, self.now)
            ok, view = samguk.start_duel(db, p, a, self.now, opp_name="이름둘강동")
            p["duel_session"]["enemy_hp"] = 1
            p["duel_session"]["enemy_intent"] = "방비"
            samguk.save_db(db)
        self.assertTrue(ok)
        before = self.get_player(a)
        self.rng(0.5)
        ok, ev = self._duel_round_direct(a, "강격")
        self.assertTrue(ev["finished"] and ev["result"] == "win")
        after = self.get_player(a)
        self.assertEqual(after["gold"], before["gold"] + samguk.DUEL_PVP_WIN_GOLD, "PvP 승 350만")
        self.assertEqual(after["week_score"], before["week_score"] + samguk.DUEL_PVP_WIN_WEEK_SCORE, "주간 점수 +8")
        # [v2.4.0] 플랫 +50 → 관직 Elo(동점 +18) · 시즌 점수는 레이팅 미러
        self.assertEqual(after["duel_rating"], before["duel_rating"] + 18, "동점 승리 +18")
        self.assertEqual(after["duel_season_score"], after["duel_rating"], "시즌 점수 = 관직 레이팅 미러")
        self.assertEqual(after["duel_wins"], before["duel_wins"] + 1)
        self.assertEqual(after["duel_streak"], before["duel_streak"] + 1)
        # 두 번째 연속 PvP 승 → 2연승 스파크(+3) + 기본 Elo
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db[a]; samguk.normalize_player(p, self.now)
            ok, view = samguk.start_duel(db, p, a, self.now, opp_name="이름둘강동")
            p["duel_session"]["enemy_hp"] = 1
            p["duel_session"]["enemy_intent"] = "방비"
            samguk.save_db(db)
        self.rng(0.5)
        ok, ev = self._duel_round_direct(a, "강격")
        _after2 = self.get_player(a)
        _exp2 = samguk.calc_duel_rating_delta(after["duel_rating"], 1000, "무명", "무명", True, 1)
        self.assertEqual(_exp2["streak_bonus"], 3, "2연승 +3")
        self.assertEqual(_after2["duel_rating"], after["duel_rating"] + _exp2["total_delta"])
        self.assertEqual(_after2["duel_season_score"], _after2["duel_rating"])
        self.assertEqual(_after2["duel_streak"], 2)
        # PvP 패배 — 100만 G + 25 XP + Elo 패배 델타 + 연승 초기화
        self._set(a, duel_date=samguk.kst_date_str(self.now))
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db[a]; samguk.normalize_player(p, self.now)
            ok, view = samguk.start_duel(db, p, a, self.now, opp_name="이름둘강동")
            self.assertTrue(ok, view)
            p["duel_session"]["my_hp"] = 1
            p["duel_session"]["enemy_intent"] = "강격"
            samguk.save_db(db)
        before = self.get_player(a)
        self.rng(0.5)
        ok, ev = self._duel_round_direct(a, "방비")
        self.assertEqual(ev["result"], "lose")
        after = self.get_player(a)
        self.assertEqual(after["gold"], before["gold"] + samguk.DUEL_PVP_LOSE_GOLD)
        self.assertEqual(after["duel_streak"], 0, "패배 시 연승 초기화")
        self.assertEqual(after["duel_losses"], before["duel_losses"] + 1)
        _exp3 = samguk.calc_duel_rating_delta(before["duel_rating"], 1000, "무명", "무명", False, 0)
        self.assertLess(_exp3["total_delta"], 0, "패배는 음수 델타")
        self.assertEqual(after["duel_rating"], before["duel_rating"] + _exp3["total_delta"])
        self.assertEqual(after["duel_season_score"], after["duel_rating"])

    # ── 19: 천하비무 수읽기 — 파쇄·반격·선수·격돌·필살기·포기 ───────────────────
    def test_v180_19_duel_stances_clash_guard_break_counter_interrupt_ultimate(self):
        uid = "duel-stance"
        self.post("내정보", uid)
        self._give_general(uid, "관우", level=5)
        self._set(uid, weapon="청룡언월도", enhance_level=10)

        def prep(enemy_intent="강격", my_qi=0, enemy_qi=0):
            self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_session=None,
                      duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
                ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key="중급")
                s = p["duel_session"]
                s["enemy_intent"] = enemy_intent
                s["my_qi"] = my_qi
                s["enemy_qi"] = enemy_qi
                s["enemy_hp"] = 99999
                s["enemy_max_hp"] = 99999
                s["my_hp"] = 99999
                s["my_max_hp"] = 99999
                samguk.save_db(db)

        self.rng(0.5)  # 예고 확률 72% → 예고대로; 치명타 없음(50 >= crit)
        # 강격 vs 방비 → 방비 파쇄
        prep("방비")
        ok, ev = self._duel_round_direct(uid, "강격")
        self.assertEqual((ev["clash_type"], ev["my_move"], ev["enemy_move"]), ("파쇄", "강격", "방비"))
        self.assertGreater(ev["dmg_to_enemy"], 0)
        self.assertEqual(ev["dmg_to_me"], 0)
        self.assertEqual(ev["my_qi"], 1)
        self.assertGreater(ev["enemy_qi"], 0, "방비도 검기를 얻는다")
        self.assertTrue(any("방비 파쇄" in l for l in ev["log_lines"]))
        # 방비 vs 속격 → 반격
        prep("속격")
        ok, ev = self._duel_round_direct(uid, "방비")
        self.assertEqual(ev["clash_type"], "반격")
        self.assertGreater(ev["dmg_to_enemy"], 0, "방비 반격 피해")
        self.assertGreater(ev["dmg_to_me"], 0, "속격의 미미한 피해")
        self.assertLess(ev["dmg_to_me"], ev["dmg_to_enemy"], "반격이 훨씬 아프다")
        # 속격 vs 강격 → 선수 필중 (강격 무효)
        prep("강격")
        ok, ev = self._duel_round_direct(uid, "속격")
        self.assertEqual(ev["clash_type"], "선수")
        self.assertEqual(ev["dmg_to_me"], 0, "강격이 끊겨 피해 없음")
        self.assertGreater(ev["dmg_to_enemy"], 0)
        # 같은 무공 → 칼날 격돌 (칩 대미지)
        prep("강격")
        ok, ev = self._duel_round_direct(uid, "강격")
        self.assertEqual(ev["clash_type"], "격돌")
        self.assertGreater(ev["dmg_to_enemy"] + ev["dmg_to_me"], 0)
        self.assertTrue(any("칼날 격돌" in l for l in ev["log_lines"]))
        # 필살기 — 검기 3 미만 거절
        prep("강격", my_qi=2)
        ok, ev = self._duel_round_direct(uid, "필살기")
        self.assertFalse(ok)
        self.assertIn("검기가 부족", ev)
        # 검기 3 → 필살기! 검기 0으로, 스킬 배너 '청룡언월참!'
        prep("방비", my_qi=3)
        ok, ev = self._duel_round_direct(uid, "필살기")
        self.assertTrue(ok)
        self.assertEqual(ev["clash_type"], "필살기")
        self.assertEqual(ev["skill_banner"], "청룡언월참!")
        self.assertEqual(ev["my_qi"], 0)
        self.assertGreater(ev["dmg_to_enemy"], 0)
        self.assertTrue(any("청룡언월참" in l for l in ev["log_lines"]))
        # '검기' 별칭도 필살기로
        prep("방비", my_qi=3)
        ok, ev = self._duel_round_direct(uid, "검기")
        self.assertTrue(ok)
        self.assertEqual(ev["my_move"], "필살기")
        # 예고 페이크: rng 0.9 → 72% 밖 → 다른 무공이 나올 수 있다
        prep("방비", my_qi=0)
        self.rng(0.9)
        ok, ev = self._duel_round_direct(uid, "강격")
        self.assertIn(ev["enemy_move"], samguk.DUEL_MOVES)
        self.rng(0.5)

    # ── 20: 천하비무 포기 — 손실 없음 · 승리 아님 (연습 수련 포기는 관직 Elo 미반영) ──────
    def test_v180_20_duel_forfeit(self):
        uid = "duel-ff"
        self.post("내정보", uid)
        self._set(uid, gold=1_000_000, protect_tickets=2, duel_date=samguk.kst_date_str(self.now))
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
            ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key="상급")
            p["duel_session"]["my_qi"] = 2
            p["duel_season_plays"] = 1
            p["duel_rating"] = 1030
            p["duel_season_score"] = 1030
            p["duel_streak"] = 4
            samguk.save_db(db)
        d = self.post("천하비무 포기", uid)
        t = self.all_text(d)
        self.assertIn("포기", t)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 1_000_000, "골드 손실/보상 없음")
        self.assertEqual(p["protect_tickets"], 2)
        self.assertEqual(p["duel_rating"], 1030, "연습 수련 포기는 관직 Elo를 건드리지 않는다")
        self.assertEqual(p["duel_season_score"], 1030, "포기 → 시즌 점수(레이팅 미러) 변동 없음")
        self.assertEqual(p["duel_streak"], 0)
        self.assertTrue(p["duel_session"]["finished"])
        self.assertEqual(p["duel_session"]["result"], "forfeit")
        # 이미 끝난 대결에서 무공 입력은 새 대결 안내(거절) — 다음 '천하비무'는 새 허브
        self.assertIn("천하비무", self.all_text(self.post("천하비무", uid)))
        # 진행 중 대결이 없는데 포기 → 안내
        self._set(uid, duel_session=None)
        self.assertIn("진행 중인 천하비무가 없습니다", self.all_text(self.post("천하비무 포기", uid)))

    # ── 21: 천하비무 3주 시즌 일정 — 1/4 · 1/11 미리 결산 없음, 1/18 S2 ─────────
    def test_v180_21_duel_season_key_schedule_and_no_premature_reset(self):
        self.assertEqual(samguk.kst_duel_season_info(self.ts(2026, 12, 28, 0, 0, 0))[:2], ("S1", 1))
        for d in ((2026, 12, 31), (2027, 1, 4), (2027, 1, 11), (2027, 1, 17, 23, 59)):
            key, num, start_s, end_s, remain = samguk.kst_duel_season_info(self.ts(d[0], d[1], d[2], *(d[3:] or [0, 0]), 0))
            self.assertEqual(key, "S1", f"{d} 는 S1")
            self.assertEqual(num, 1)
            self.assertEqual(end_s, "2027-01-18 00:00 KST")
            self.assertEqual(start_s, "2026-12-28")
            self.assertGreater(remain, 0)
        k2, n2, s2, e2, r2 = samguk.kst_duel_season_info(self.ts(2027, 1, 18, 0, 0, 0))
        self.assertEqual((k2, n2, s2, e2), ("S2", 2, "2027-01-18", "2027-02-08 00:00 KST"))
        self.assertEqual(r2, 21 * 86400)
        k3, n3, s3, e3, _r3 = samguk.kst_duel_season_info(self.ts(2027, 2, 8, 0, 0, 0))
        self.assertEqual((k3, n3, s3, e3), ("S3", 3, "2027-02-08", "2027-03-01 00:00 KST"))
        # 1/4 · 1/11 월요일 주간 롤오버 — 기존 주간 점수만 주간 초기화, 천하비무 시즌 점수는 그대로!
        uid = "season-keep"
        self.post("내정보", uid)
        self._set(uid, duel_rating=1120, duel_season_score=1120, duel_season_plays=3, duel_wins=2, week_score=20)
        for d in ((2027, 1, 4), (2027, 1, 11)):
            self.now = self.ts(d[0], d[1], d[2], 0, 0, 1)
            samguk.now_ts = lambda: self.now
            self.post("내정보", uid)
            p = self.get_player(uid)
            self.assertEqual(p["duel_rating"], 1120, f"{d}: 관직 레이팅 미리 초기화 없음")
            self.assertEqual(p["duel_season_score"], 1120, f"{d}: 시즌 점수 미리 초기화 없음")
            self.assertEqual(p["duel_season_key"], "S1")
            self.assertEqual(p["duel_season_plays"], 3)
            self.assertEqual(p["week_score"], 0, "주간 3국 점수는 평소대로 주간 초기화")
        # 1/18 00:00 S1 결산 → S2 시작 · 관직 Elo 1,000점·점수 0 초기화
        self.freeze_seal_reward("2099-W01")
        self.now = self.ts(2027, 1, 18, 0, 0, 0)
        samguk.now_ts = lambda: self.now
        self.post("내정보", uid)
        p = self.get_player(uid)
        self.assertEqual(p["duel_season_key"], "S2")
        self.assertEqual((p["duel_season_score"], p["duel_season_plays"]), (0, 0))
        self.assertEqual(p["duel_rating"], samguk.DUEL_RATING_START, "새 시즌은 1,000점으로 초기화")

    # ── 22: [v1.8.2] 천하비무 시즌 점수 — AI 수련 0점(보상은 정상) · PvP 연승 보너스(최대 +30) ──
    def test_v180_22_duel_ranking_scoring_ai_and_pvp_streak(self):
        uid = "score-1"
        self.post("내정보", uid)
        self._give_general(uid, "관우", level=8)
        self._set(uid, gold=50_000_000)

        def finish(tier_key, win=True, rng_v=0.5):
            self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0,
                      duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
                ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key)
                s = p["duel_session"]
                if win:
                    s["enemy_hp"] = 1; s["enemy_intent"] = "방비"
                else:
                    s["my_hp"] = 1; s["enemy_intent"] = "강격"
                samguk.save_db(db)
            self.rng(rng_v)
            before = self.get_player(uid)
            return before, self._duel_round_direct(uid, "강격" if win else "방비")[1]

        # [v2.10.0] DUEL_REWARDS_ENABLED=False — AI 연습 수련 골드 보상 전부 0 (시즌 점수·출전 수는 그대로 0)
        expect = [("초급", True, 0), ("초급", False, 0), ("중급", True, 0), ("중급", False, 0),
                  ("상급", True, 0), ("상급", False, 0), ("여포", True, 0), ("여포", False, 0)]
        for tier_key, win, gold_gain in expect:
            before = self.get_player(uid)
            _b, ev = finish(tier_key, win)
            after = self.get_player(uid)
            # [v2.10.0] AI 수련 보상 OFF — 골드 0, 시즌 랭킹 점수·출전 수는 0
            self.assertEqual(after["gold"] - before["gold"], gold_gain, f"AI {tier_key} {'승' if win else '패'} 골드 보상 0")
            self.assertEqual(after["duel_season_score"], before["duel_season_score"], f"AI {tier_key} 시즌 점수 +0")
            self.assertEqual(after["duel_season_plays"], before["duel_season_plays"], f"AI {tier_key} 시즌 출전 +0")
            self.assertEqual(ev["reward"]["season_score"], 0)
            self.assertEqual(ev["reward"]["gold"], gold_gain)
            self.assertFalse(ev["reward"].get("ranked"), "AI 수련은 비랭킹")
            self.assertEqual(after["duel_count"], before["duel_count"], "AI 수련은 PvP 10회 한도 미소모")
        # [v2.4.0] PvP 승 연승 스파크: 1승 +18, 2연승 +3, 3연승 +6, 4연승+ +9 (최대 +9)
        self.post("내정보", "score-2")
        self._set("score-2", name="상대·무명")
        bonus = []
        streaks = []
        for i in range(5):
            self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0)
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
                ok, _ = samguk.start_duel(db, p, uid, self.now, opp_name="상대무명")
                s = p["duel_session"]
                s["enemy_hp"] = 1; s["enemy_intent"] = "방비"
                samguk.save_db(db)
            before = self.get_player(uid)
            self.rng(0.5)
            ok, ev = self._duel_round_direct(uid, "강격")
            self.assertEqual(ev["result"], "win")
            after = self.get_player(uid)
            bonus.append(after["duel_rating"] - before["duel_rating"])
            streaks.append(ev["reward"]["rating"]["streak_bonus"])
            self.assertEqual(after["duel_season_score"], after["duel_rating"], "시즌 점수 = 레이팅 미러")
        self.assertEqual(streaks, [0, 3, 6, 9, 9], "연승 스파크: 2연승 +3 · 3연승 +6 · 4연승+ +9")
        self.assertEqual(bonus, [18, 20, 22, 24, 23], "동점 Elo +18 에 연승 스파크 합산")
        # PvP 패 — Elo 패배 델타(음수)
        self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0)
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db[uid]; samguk.normalize_player(p, self.now)
            samguk.start_duel(db, p, uid, self.now, opp_name="상대무명")
            p["duel_session"]["my_hp"] = 1; p["duel_session"]["enemy_intent"] = "강격"
            samguk.save_db(db)
        before = self.get_player(uid)
        self.rng(0.5)
        ok, ev = self._duel_round_direct(uid, "방비")
        self.assertEqual(ev["result"], "lose")
        after = self.get_player(uid)
        self.assertLess(after["duel_rating"] - before["duel_rating"], 0, "패배는 음수 델타")
        self.assertGreaterEqual(after["duel_rating"] - before["duel_rating"], -24, "패배 하한 -24")
        self.assertEqual(after["duel_season_score"], after["duel_rating"])

    # ── 23: [v2.10.0] 시즌 결산 — 보상 3종 OFF (지급 0 · 멱등 · 오프라인 포함 · 순위 기록 유지) ──
    def test_v180_23_duel_season_settlement_rewards_exact_and_idempotent(self):
        scores = [900, 800, 700, 600, 500, 400, 300, 200]  # 8명 순위 확정
        uids = []
        for i, sc in enumerate(scores):
            uid = f"rk-{i+1}"
            self.post("내정보", uid)
            uids.append(uid)
        self.post("내정보", "rk-none")
        self.freeze_seal_reward("2099-W01")
        for i, uid in enumerate(uids):
            self._set(uid, name=f"주군{i+1}·지역", duel_season_score=scores[i], duel_season_plays=5, duel_wins=4)
        # 참가하지 않은 유저(점수 0·출전 0)는 보상 없음
        self.post("내정보", "rk-none")
        self._set("rk-none", gold=555, protect_tickets=0, food=0)
        self.assertEqual(samguk.DUEL_RANKING_STATE_KEY in samguk.NON_PLAYER_DB_KEYS, True)
        self.assertNotIn("rk-state", [u for u, _ in samguk.player_items(samguk.load_db())])
        pre = {u: self.get_player(u) for u in uids}
        # 2027-01-18 00:00 KST → S2 시작 + S1 결산 (보상 OFF: 순위 기록·롤오버만)
        self.now = self.ts(2027, 1, 18, 0, 0, 0)
        samguk.now_ts = lambda: self.now
        self.post("내정보", "rk-1")
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        for idx, u in enumerate(uids, 1):
            p = self.get_player(u)
            pr = pre[u]
            self.assertEqual(p["protect_tickets"], pr["protect_tickets"], f"{idx}위 파방 보상 0")
            self.assertEqual(p["gold"], pr["gold"], f"{idx}위 골드 보상 0")
            self.assertEqual(p["food"], pr["food"], f"{idx}위 군량 보상 0")
            self.assertEqual(p.get("duel_reward_notices") or [], [], f"{idx}위 보상 알림 없음")
        pn = self.get_player("rk-none")
        self.assertEqual((pn["gold"], pn["protect_tickets"], pn["food"]), (555, 0, 0), "미참가자는 보상 없음")
        # 오프라인 유저도 롤오버 완료 · 새 시즌 점수 0 초기화 · 시즌 키 S2
        for u in uids:
            p = self.get_player(u)
            self.assertEqual(p["duel_season_key"], "S2")
            self.assertEqual((p["duel_season_score"], p["duel_season_plays"]), (0, 0))
        # 결산 상태: last_settled_season = S2 · last_results 상위 10(비밀 필드 없음) · 플레이어 수 불변
        db = self.load_save()
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        self.assertEqual(st["last_settled_season"], "S2")
        self.assertEqual(len(st["last_results"]), 8)
        self.assertEqual(st["last_results"][0]["name"], "주군1·지역")
        self.assertEqual(st["last_results"][0]["rank"], 1)
        self.assertEqual(st["last_results"][0]["reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertEqual(samguk.player_count(db), 9, "duel_ranking_state 는 플레이어로 세지 않는다")
        for row in st["last_results"]:
            for bad in ("seal", "옥새", "gunryeong", "trade", "imperial", "holder"):
                self.assertNotIn(bad, json.dumps(row, ensure_ascii=False).lower())
        # 멱등: 같은 시즌에 다시 결산해도 이중 지급 없음
        with samguk.DB_LOCK:
            db2 = samguk.load_db()
            before = {u: json.loads(json.dumps(db2[u])) for u in uids}
            changed = samguk._settle_duel_season(db2, self.now)
            self.assertFalse(changed, "같은 시즌 재결산은 no-op")
            for u in uids:
                self.assertEqual(db2[u]["gold"], before[u]["gold"])
                self.assertEqual(db2[u]["protect_tickets"], before[u]["protect_tickets"])
        p2 = self.get_player("rk-2")
        self.post("내정보", "rk-2")
        self.assertEqual(self.get_player("rk-2")["gold"], p2["gold"])
        # /health players 수에도 duel_ranking_state 미포함
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["players"], 9)
        # 다음 시즌(S3)에도 결산 1회 동작 (2027-02-08 00:00 KST)
        self._set("rk-1", duel_season_score=10, duel_season_plays=1)
        self.now = self.ts(2027, 2, 8, 0, 0, 0)
        samguk.now_ts = lambda: self.now
        p1_before = self.get_player("rk-1")
        self.post("내정보", "rk-1")
        p = self.get_player("rk-1")
        self.assertEqual(p["protect_tickets"], p1_before["protect_tickets"], "S3 시즌도 보상 0")
        self.assertEqual(p["duel_season_key"], "S3")

    # ── 24: [v2.10.0] 시즌 결산 보상 OFF — 보상 알림 0 · 기존 알림 큐는 독립적으로 1회 소비 ──
    def test_v180_24_duel_reward_notices_once_and_cleared(self):
        uid = "notice-1"
        self.post("내정보", uid)
        self.freeze_seal_reward("2099-W01")
        self._set(uid, duel_season_score=500, duel_season_plays=4, trade_notices=["🏪 거래 알림 테스트"])
        self.now = self.ts(2027, 1, 18, 0, 0, 0)
        samguk.now_ts = lambda: self.now
        # 결산은 rk-1 의 다음 명령에서 전역 실행 — notice-1 은 오프라인 상태에서 롤오버만
        self.post("내정보", "rk-1")
        p = self.get_player(uid)
        self.assertEqual(p["protect_tickets"], 0, "[v2.10.0] 보상 OFF — 오프라인 유저도 시즌 보상 0")
        self.assertEqual(p.get("duel_reward_notices") or [], [], "시즌 보상 알림 없음")
        self.assertEqual(p["duel_season_key"], "S2")
        # 다음 카카오 명령 때 기존 거래 알림은 그대로 1회 표시 + 삭제
        t1 = self.all_text(self.post("내정보", uid))
        self.assertIn("🏪 거래 알림 테스트", t1)
        self.assertNotIn("천하비무 시즌 S1 결산", t1)
        p2 = self.get_player(uid)
        self.assertEqual(p2.get("duel_reward_notices") or [], [])
        self.assertEqual(p2["trade_notices"], [])
        # 두 번째 명령에는 반복되지 않는다
        t2 = self.all_text(self.post("내정보", uid))
        self.assertNotIn("천하비무 시즌 S1 결산", t2)
        self.assertNotIn("🏪 거래 알림 테스트", t2)

    # ── 25: '천하비무 랭킹' 명령 · 별칭 · 기존 '랭킹'과 분리 ────────────────────
    def test_v180_25_duel_ranking_command_and_existing_ranking_separated(self):
        u1, u2 = "lr-1", "lr-2"
        self.post("내정보", u1)
        self.post("내정보", u2)
        self._set(u1, duel_rating=1180, duel_season_score=1180, duel_season_plays=3, duel_wins=2)
        self._set(u2, duel_rating=1040, duel_season_score=1040, duel_season_plays=1, duel_wins=0)
        self._give_general(u1, "관우", level=2)
        d = self.post("천하비무 랭킹", u1)
        t = self.all_text(d)
        # [v2.4.0] 장수 관직 Elo 랭킹 양식
        self.assertIn("천하비무 시즌 S1", t)
        self.assertIn("장수 관직 랭킹", t)
        self.assertIn("2027-01-18 00:00 KST", t)
        self.assertIn("1. ", t)
        self.assertIn("1,180", t)
        # [v2.10.0] 천하비무 보상 OFF — 옛 보상 문구 0건 · '보상 없음 (업데이트 준비 중)' 표시
        self.assertNotIn("파방25장", t)
        self.assertNotIn("15억 G", t)
        self.assertNotIn("군량600석", t)
        self.assertIn("보상 없음 (업데이트 준비 중)", t)
        self.assertIn("관우", t)  # 대표 장군 표시
        self.assertIn("내 순위: 1위", t)
        self.assertIn("명장별 최강자", t)
        self.assertIn("7단계 관직 사다리", t)
        self.assertIn("하극상", t)
        self.assertNotIn("초급 승10", t, "낡은 플랫 점수 안내 제거")
        for b in d["template"]["outputs"]:
            if "simpleText" in b:
                self.assertLessEqual(len(b["simpleText"]["text"]), 1000, "말풍선 1,000자 이하")
        card = self.cards(d)[0]
        self.assertTrue(card["thumbnail"]["imageUrl"].endswith("/img/scene/duel.jpg"))
        for alias in ("비무 랭킹", "천하비무 시즌 랭킹", "무장 랭킹", "장군 랭킹"):
            self.assertEqual(self.all_text(self.post(alias, u1)), t, alias)
        # 기존 '랭킹'은 그대로 전투력/영지 랭킹 + 천하비무 랭킹 안내만 덧붙음
        rt = self.all_text(self.post("랭킹", u1))
        self.assertIn("천하 랭킹", rt)
        self.assertIn("전투력", rt)
        self.assertIn("천하비무 랭킹", rt)
        self.assertNotIn("파괴방지권 25장", rt)
        self.assertNotIn("파괴방지권+골드+군량을 더 크게", rt)
        # 허브(천하비무)에 랭킹 버튼
        hub = self.post("천하비무", u1)
        labels = [q["label"] for q in hub["template"].get("quickReplies", [])]
        self.assertIn("천하비무 랭킹", labels)

    # ── 26: 무기 스킬 — 검 강화 단계 배수(weapon_skill_scale) T1/T2 ─────────────
    def test_v180_26_weapon_skill_scale_milestones_t1_t2(self):
        t1 = {0: (1.0, "일반"), 4: (1.0, "일반"), 5: (1.25, "연마"), 9: (1.25, "연마"),
              10: (1.6, "명검"), 14: (1.6, "명검"), 15: (2.05, "신검"), 19: (2.05, "신검"), 20: (2.6, "극의")}
        for lv, (mult, badge) in t1.items():
            self.assertEqual(samguk.weapon_skill_scale(lv, 1), (mult, badge), f"T1 +{lv}")
        t2 = {0: (1.25, "일반"), 4: (1.25, "일반"), 5: (1.5, "연마"), 9: (1.5, "연마"),
              10: (1.85, "명검"), 14: (1.85, "명검"), 15: (2.3, "신검"), 19: (2.3, "신검"), 20: (2.85, "극의")}
        for lv, (mult, badge) in t2.items():
            self.assertEqual(samguk.weapon_skill_scale(lv, 2), (mult, badge), f"T2 +{lv}")
        # 경계값 밖(음수·20 초과)은 클램프
        self.assertEqual(samguk.weapon_skill_scale(-3, 1), (1.0, "일반"))
        self.assertEqual(samguk.weapon_skill_scale(99, 1), (2.6, "극의"))
        # 무기 스킬 수치도 배수만큼 커진다 (청룡 파천참 방어 무시: 15 × 2.05 = 30.75)
        low = samguk._duel_weapon_skill("청룡언월도", 1, 4)
        mid = samguk._duel_weapon_skill("청룡언월도", 1, 15)
        high = samguk._duel_weapon_skill("청룡신월도", 2, 20)
        self.assertEqual(low["ignore_def_pct"], 15.0)
        self.assertEqual(mid["ignore_def_pct"], round(15 * 2.05, 2))
        self.assertEqual(high["ignore_def_pct"], round(15 * 2.85, 2))
        self.assertEqual(high["t2_crit_dmg_pct"], 20)
        self.assertEqual(high["badge"], "극의")
        # 발동 확률은 75% 상한
        cap = samguk._duel_weapon_skill("삼첨도", 2, 20)
        self.assertLessEqual(cap["seal_proc_pct"], 75.0)
        p = samguk._duel_weapon_skill("장팔사모", 1, 20)
        self.assertLessEqual(p["proc_pct"], 75.0)

    # ── 27: 천하비무 검 기여도 — +강·티어가 확실히 강해진다 · calc_power 불변 ──
    def test_v180_27_duel_sword_scaling_and_calc_power_unchanged(self):
        def mk(lv, tier=1, weapon="청룡언월도"):
            return {"name": "검객", "troops": 0, "enhance_level": lv, "tier": tier, "weapon": weapon,
                    "territories": {}, "generals": {}, "active_general": ""}
        s0 = samguk.duel_player_stats(mk(0))
        s5 = samguk.duel_player_stats(mk(5))
        s10 = samguk.duel_player_stats(mk(10))
        s15 = samguk.duel_player_stats(mk(15))
        s20 = samguk.duel_player_stats(mk(20))
        for a, b in ((s0, s5), (s5, s10), (s10, s15), (s15, s20)):
            self.assertLess(a["atk"], b["atk"])
            self.assertLess(a["def"], b["def"])
            self.assertLess(a["hp"], b["hp"])
            self.assertLess(a["crit"], b["crit"])
        # +0 → +20 무명 도객: ATK 75 → 35 + 40 + 240 = 315, DEF 35 → 15+20+80=115, HP 820 → 700+480=1180
        self.assertEqual(s0["atk"], 75.0)
        self.assertEqual(s20["atk"], 315.0)
        self.assertEqual(s0["def"], 35.0)
        self.assertEqual(s20["def"], 115.0)
        self.assertEqual(s0["hp"], 820)
        self.assertEqual(s20["hp"], 1180)
        self.assertEqual(s20["crit"], 20.0)
        # 레벨당 상수: +12 ATK(T1) / +18(T2) · +4 DEF(+6) · +18 HP(+28) · +0.5%p(+0.7%p)
        self.assertEqual(round(s5["atk"] - s10["atk"], 2), -(5 * 12))
        self.assertEqual(s10["hp"] - s5["hp"], 5 * 18)
        t2_0 = samguk.duel_player_stats(mk(0, tier=2, weapon="청룡신월도"))
        t2_10 = samguk.duel_player_stats(mk(10, tier=2, weapon="청룡신월도"))
        self.assertAlmostEqual(t2_0["atk"], 35 + 40 * 1.45, places=2, msg="2티어 검 기본 ×1.45")
        self.assertAlmostEqual(t2_10["atk"] - t2_0["atk"], 10 * 18 * 1.45, places=2)
        self.assertEqual(t2_10["crit"] - t2_0["crit"], 7.0)
        # 같은 장군이라도 +강 검 쪽이 압도적으로 강하다
        g20 = dict(mk(20), generals={"관우": {"stars": 0, "level": 1, "xp": 0}}, active_general="관우")
        g0 = dict(mk(0), generals={"관우": {"stars": 0, "level": 1, "xp": 0}}, active_general="관우")
        st20, st0 = samguk.duel_player_stats(g20), samguk.duel_player_stats(g0)
        self.assertGreater(st20["atk"] - st0["atk"], 200)
        self.assertGreater(st20["hp"] - st0["hp"], 300)
        # 기존 calc_power 공식은 그대로 (강화×15/25 + 병력×10 + 영지×25, 장군 없음)
        self.assertEqual(samguk.calc_power(mk(20)), 20 * 15)
        self.assertEqual(samguk.calc_power(mk(10, tier=2, weapon="청룡신월도")), 10 * 25)

    # ── 28: 무기 스킬 실제 발동 — 청룡·방천화극·철척사모·삼첨도·장팔사모 ─────────
    def test_v180_28_weapon_skill_effects_in_duel_round(self):
        self.post("내정보", "ws-1")
        self.post("내정보", "ws-2")
        self._set("ws-2", name="목표·장수")

        def run(weapon, tier=1, lv=10, move="강격", intent="방비", my_qi=0, enemy_qi=0, rng_v=0.5):
            with samguk.DB_LOCK:
                db = samguk.load_db(); p = db["ws-1"]; samguk.normalize_player(p, self.now)
                p["duel_session"] = None
                p["duel_date"] = samguk.kst_date_str(self.now); p["duel_count"] = 0
                p["weapon"] = weapon; p["tier"] = tier; p["enhance_level"] = lv
                p["generals"] = {}; p["active_general"] = ""
                ok, _ = samguk.start_duel(db, p, "ws-1", self.now, tier_key="초급")
                s = p["duel_session"]
                s["enemy_intent"] = intent
                s["my_qi"] = my_qi; s["enemy_qi"] = enemy_qi
                s["my_hp"] = 5000; s["my_max_hp"] = 5000
                samguk.save_db(db)
            self.rng(rng_v)
            return self._duel_round_direct("ws-1", move)[1]

        # 1) 청룡 파천참 — 강격 방어 무시: 같은 강격(방비 파쇄)에서 방천화극(화염 +45)과 비교해도 로그·FX 표시
        ev = run("청룡언월도", 1, 10, "강격", "방비")
        self.assertTrue(any("청룡 파천참" in l for l in ev["log_lines"]), ev["log_lines"])
        self.assertEqual(ev["weapon_skill_fx"]["name"], "청룡 파천참")
        self.assertEqual(ev["weapon_skill_fx"]["color"], "#22d3ee")
        dmg_ryu = ev["dmg_to_enemy"]
        # 방어 무시가 실제로 피해를 늘린다: 청룡(+15×1.6=24% 무시) > 장팔(무시 없음, 강격 보너스 없음)
        ev_plain = run("장팔사모", 1, 10, "강격", "방비")
        self.assertGreater(dmg_ryu, ev_plain["dmg_to_enemy"], "청룡 파천참 방어 무시로 피해 증가")
        # 2) 화극 파쇄격 — 방비 파쇄 시 화염 추가 피해(45×1.6=72)
        ev = run("방천화극", 1, 10, "강격", "방비")
        self.assertTrue(any("화극 파쇄격" in l for l in ev["log_lines"]))
        self.assertEqual(ev["weapon_skill_fx"]["color"], "#ef4444")
        ev_plain2 = run("장팔사모", 1, 10, "강격", "방비")
        self.assertGreaterEqual(ev["dmg_to_enemy"] - ev_plain2["dmg_to_enemy"], 70, "화염 +72 보너스")
        # 화극 파쇄격 — 격돌 위력 +15%×1.6 = 24% 상승
        ev_clash_bh = run("방천화극", 1, 10, "강격", "강격")
        ev_clash_plain = run("장팔사모", 1, 10, "강격", "강격")
        self.assertEqual(ev_clash_bh["clash_type"], "격돌")
        self.assertGreaterEqual(ev_clash_bh["dmg_to_enemy"], ev_clash_plain["dmg_to_enemy"])
        # 3) 뇌정 반격파 — 방비 반격 +35%×1.6, rng 0.0 이면 검기 +1 추가, 0.5 면 확률 미발동
        ev_counter_tx = run("철척사모", 1, 10, "방비", "속격", rng_v=0.0)
        self.assertEqual(ev_counter_tx["clash_type"], "반격")
        self.assertTrue(any("뇌정 반격파" in l for l in ev_counter_tx["log_lines"]))
        self.assertEqual(ev_counter_tx["my_qi"], 2, "방비 검기 +1 + 뇌정 반격파 추가 +1")
        self.assertEqual(ev_counter_tx["weapon_skill_fx"]["color"], "#f97316")
        ev_counter_no = run("철척사모", 1, 10, "방비", "속격", rng_v=0.5)
        self.assertEqual(ev_counter_no["my_qi"], 1, "확률 밖이면 검기 +1만")
        ev_counter_plain = run("장팔사모", 1, 10, "방비", "속격", rng_v=0.5)
        self.assertGreater(ev_counter_tx["dmg_to_enemy"], ev_counter_plain["dmg_to_enemy"], "반격 피해 +35%×배수")
        # 4) 태양 삼연광 — 필살기 피해 +15%×배수, rng 0.0 이면 적 회피 봉쇄
        ev_ult_sam = run("삼첨도", 1, 10, "필살기", "강격", my_qi=3, rng_v=0.5)
        ev_ult_plain = run("장팔사모", 1, 10, "필살기", "강격", my_qi=3, rng_v=0.5)
        self.assertEqual(ev_ult_sam["clash_type"], "필살기")
        self.assertGreater(ev_ult_sam["dmg_to_enemy"], ev_ult_plain["dmg_to_enemy"], "필살기 피해 보너스")
        self.assertGreaterEqual(ev_ult_sam["dmg_to_enemy"] / max(1, ev_ult_plain["dmg_to_enemy"]), 1.15)
        ev_seal = run("삼첨도", 1, 10, "강격", "방비", rng_v=0.0)
        self.assertTrue(any("태양 삼연광" in l for l in ev_seal["log_lines"]))
        # 5) 흑사 연환돌 — rng 0.0 이면 속격 추가 타격(+30%×배수)
        ev_heuk = run("장팔사모", 1, 10, "속격", "강격", rng_v=0.0)
        self.assertEqual(ev_heuk["clash_type"], "선수")
        self.assertTrue(any("흑사 연환돌" in l for l in ev_heuk["log_lines"]))
        ev_heuk_no = run("장팔사모", 1, 10, "속격", "강격", rng_v=0.9)
        self.assertGreater(ev_heuk["dmg_to_enemy"], ev_heuk_no["dmg_to_enemy"], "흑사 연환돌 추가 타격")
        # 무명 도객(장군 없음)에게도 무기 스킬이 발동한다
        ev_nogen = run("청룡언월도", 1, 10, "강격", "방비")
        self.assertTrue(ev_nogen["weapon_skill_fx"], "장군 없는 무명 도객도 무기 스킬 발동")

    # ── 29: 동적 Pillow 전투 프레임 /img/duel/<token>.jpg + 폴백 + 캐시 상한 ────
    def test_v180_29_pillow_duel_frame_image_fallback_and_bounded_cache(self):
        uid = "frame-1"
        self.post("내정보", uid)
        self._give_general(uid, "관우", level=4)
        self._set(uid, weapon="청룡언월도", enhance_level=16)
        self.rng(0.5)
        d = self.post("천하비무 초급", uid)
        card = self.cards(d)[0]
        url = card["thumbnail"]["imageUrl"]
        self.assertIn("/img/duel/", url)
        self.assertTrue(url.endswith(".jpg"))
        tok = url.rsplit("/", 1)[1].split(".")[0]
        r = self.client.get("/img/duel/" + tok + ".jpg", headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/jpeg")
        data = r.get_data()
        self.assertTrue(data[:2] == b"\xff\xd8", "유효한 JPEG")
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        self.assertEqual(im.size, (800, 400), "800×400 전투 프레임")
        # 캐시에 없는 토큰은 원본 duel.jpg 를 200 으로 폴백 (깨진 이미지 금지)
        r2 = self.client.get("/img/duel/deadbeefcafe0000.jpg", headers=BASE_HEADERS)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.mimetype, "image/jpeg")
        with open(os.path.join(samguk.SCENE_IMG_DIR, "duel.jpg"), "rb") as f:
            duel_bytes = f.read()
        self.assertEqual(r2.get_data(), duel_bytes, "원본 장면 폴백")
        # 캐시 상한(120) — 초과 시 오래된 것부터 제거
        for i in range(samguk.DUEL_FRAME_CACHE_MAX + 15):
            samguk._duel_frame_put(f"tok{i:04d}", b"\xff\xd8\xff")
        self.assertLessEqual(len(samguk._DUEL_FRAME_CACHE), samguk.DUEL_FRAME_CACHE_MAX)
        self.assertNotIn("tok0000", samguk._DUEL_FRAME_CACHE)
        self.assertIn(f"tok{samguk.DUEL_FRAME_CACHE_MAX + 14:04d}", samguk._DUEL_FRAME_CACHE)
        samguk.reset_duel_frame_cache()
        # 프레임 렌더는 비밀 필드가 있어도 예외 없이 이미지만 만든다
        evil = dict(self.norm(uid), gunryeong_hash="SECRET", mystery_maps=3,
                    imperial_seal={"holder_uid": "x"})
        sess = {"opp_name": "테스트", "round": 1, "my_name": "주군", "my_label": "[일품 명장] 관우",
                "my_weapon": "청룡언월도", "my_enhance": 16, "enemy_label": "무명 도객", "enemy_weapon": "병기",
                "enemy_enhance": 5, "my_hp": 100, "my_max_hp": 200, "my_qi": 2, "enemy_hp": 50, "enemy_max_hp": 300,
                "enemy_qi": 1, "finished": False}
        img_bytes = samguk.render_duel_frame(sess, None)
        self.assertTrue(img_bytes[:2] == b"\xff\xd8")
        self.assertIn("img/duel/", url)

    # ── 30: /전장 — 군령 로그인 세션 공유(/거래소 ↔ /전장) · CSRF · 공개 상태 ───
    def test_v180_30_arena_login_shared_cookie_csrf_state(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        # 비로그인
        c0 = samguk.app.test_client()
        r = c0.get(self.ARENA, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 200)
        self.assertIn("전장 입장", r.get_data(as_text=True))
        self.assertEqual(c0.get(self.ARENA + "/state", headers=BASE_HEADERS).status_code, 401)
        self.assertEqual(c0.post(self.ARENA + "/duel/start", json={"tier": "초급"}).status_code, 401)
        # /전장 로그인 → 쿠키 path=/ 이라 /거래소 에서도 같은 세션으로 입장됨
        c1, csrf = self._arena_client(name, pw)
        r_trade = c1.get("/%EA%B1%B0%EB%9E%98%EC%86%8C", headers=BASE_HEADERS)
        self.assertEqual(r_trade.status_code, 200)
        self.assertIn("거래소", r_trade.get_data(as_text=True))
        self.assertNotIn("전장 입장", r_trade.get_data(as_text=True))
        # /거래소 로그인 → /전장 에서도 입장됨 (같은 쿠키)
        c2 = samguk.app.test_client()
        rr = c2.post("/%EA%B1%B0%EB%9E%98%EC%86%8C/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(rr.status_code, 302)
        rp = c2.get(self.ARENA, headers=BASE_HEADERS)
        self.assertEqual(rp.status_code, 200)
        self.assertIn("천하의 전장", rp.get_data(as_text=True))
        self.assertEqual(c2.get(self.ARENA + "/state", headers=BASE_HEADERS).status_code, 200)
        # CSRF — 없음/틀림 → 400
        self.assertEqual(c1.post(self.ARENA + "/duel/start", json={"tier": "초급"}, headers=BASE_HEADERS).status_code, 400)
        self.assertEqual(c1.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": "bad"}, headers=BASE_HEADERS).status_code, 400)
        # 잘못된 비밀번호 401 · 세션 쿠키 지운 뒤 상태 401
        cbad = samguk.app.test_client()
        self.assertEqual(cbad.post(self.ARENA + "/login", data={"name": name, "password": "wrong-pw"}, headers=BASE_HEADERS).status_code, 401)
        c1.post(self.ARENA + "/logout", headers=BASE_HEADERS)
        self.assertEqual(c1.get(self.ARENA + "/state", headers=BASE_HEADERS).status_code, 401)
        # 상태 JSON 구조 — 공개 필드만
        st = c2.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st["ok"])
        self.assertIn("csrf", st)
        me = st["state"]["me"]
        for k in ("name", "faction", "gold", "food", "duel_remaining", "duel_limit", "weapon", "general"):
            self.assertIn(k, me)
        self.assertEqual(me["duel_remaining"], 10)
        for gone_k in ("fire_total_left", "fire_free_left", "fire_extra_left", "fire_solved"):
            self.assertNotIn(gone_k, me, "적벽 화계 상태 제거")
        self.assertTrue(me["weapon"]["skill_name"])
        self.assertTrue(me["weapon"]["scale_label"])
        self.assertEqual(len(st["state"]["tiers"]), 4)
        self.assertIn("leaderboard", st["state"])
        self.assertEqual(st["state"]["leaderboard"]["season_key"], "S1")
        self.assertEqual(len(st["state"]["leaderboard"]["rewards"]), 5)
        # 다음날 새로고침에도 쿠키 유지(만료 30일) — 상태에는 천하비무·랭킹만(화계 없음)
        self.assertIn("duel", st["state"])
        self.assertNotIn("fire", st["state"])
        self.assertNotIn("feed", st["state"], "천하 속보는 /전장 상태에서 제거 — '기록' 명령으로만")

    # ── 31: /전장 천하비무 API — 애니메이션 이벤트 + 카카오↔웹 교차 진행 ────────
    def test_v180_31_arena_duel_api_events_and_cross_mode_continuity(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        self._give_general("u1", "여포", level=2)
        self._set("u1", weapon="방천화극", enhance_level=12)  # 공명 + 화극 파쇄격
        c, csrf = self._arena_client(name, pw)
        d = c.post(self.ARENA + "/duel/start", json={"tier": "여포", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        self.assertEqual(du["opp_name"], "여포")
        self.assertTrue(du["active"])
        self.assertIn(du["enemy_intent"], ("강격", "방비", "속격"))
        self.assertTrue(du["enemy_cue"])
        self.assertIn("/img/duel/", du["frame_url"])
        # [v1.9.0] 상향된 장군 능력치로도 라운드 연속성을 검증하도록 보스 HP를 넉넉히 둔다
        self._force_duel_state("u1", enemy_hp=99999, enemy_intent="방비")
        # 웹에서 무공 → 구조화 이벤트
        self.rng(0.5)
        d = c.post(self.ARENA + "/duel/move", json={"move": "강격", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        ev = d["event"]
        for k in ("clash_type", "my_move", "enemy_move", "dmg_to_enemy", "dmg_to_me", "crit", "enemy_crit",
                  "dodge", "enemy_dodge", "skill_banner", "log_lines", "my_hp", "enemy_hp", "my_qi", "enemy_qi",
                  "finished", "result", "reward", "enemy_intent", "enemy_cue", "weapon_skill_fx", "frame_url"):
            self.assertIn(k, ev)
        self.assertEqual(ev["my_move"], "강격")
        self.assertEqual(d["state"]["duel"]["round"], 2)
        # 이어서 카카오톡에서 같은 판을 계속한다 (웹 → 카톡)
        self.rng(0.5)
        k = self.all_text(self.post("방비", "u1"))
        self.assertIn("ROUND 3", k)
        p = self.get_player("u1")
        self.assertEqual(p["duel_session"]["round"], 3, "카톡 무공이 같은 세션을 진행")
        # 카카오에서 새 대결 시작 → 웹에서 이어서 진행 (카톡 → 웹)
        self.post("천하비무 포기", "u1")
        self.rng(0.5)
        self.post("천하비무 상급", "u1")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertTrue(st["duel"]["active"])
        self.assertEqual(st["duel"]["opp_name"], "동패왕 손책")
        self.assertEqual(st["duel"]["round"], 1)
        d = c.post(self.ARENA + "/duel/move", json={"move": "속격", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["event"]["my_move"], "속격")
        # 포기 API
        d = c.post(self.ARENA + "/duel/forfeit", json={"csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["event"]["result"], "forfeit")
        self.assertFalse(d["state"]["duel"]["active"])
        # 웹에서 시작해 승리 → 보상 반영 확인 (적 hp 1 로 낮춰 확정 승)
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        self._force_duel_state("u1", enemy_hp=1, enemy_intent="방비")
        self.rng(0.5)
        before = self.get_player("u1")
        d = c.post(self.ARENA + "/duel/move", json={"move": "강격", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"] and d["event"]["finished"] and d["event"]["result"] == "win")
        self.assertEqual(d["event"]["reward"]["win"], True)
        self.assertEqual(d["event"]["reward"]["gold"], 0, "[v2.10.0] 연습 수련 보상 OFF")
        self.assertEqual(self.get_player("u1")["gold"], before["gold"])
        self.assertTrue(d["state"]["duel"]["finished"])
        # PvP 상대 목록 — 공개 정보만 (이름·세력·장군·무기 스킬)
        self.post("내정보", "u2")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertEqual(len(st["players"]), 1)
        self.assertEqual(set(st["players"][0].keys()), {"name", "faction", "general", "ws_label", "rating", "placed", "tier_title", "tier_icon", "tier_color", "general_grade", "upset_bonus", "upset_hint"})

    # ── 32: /전장 적벽 화계 API — 카카오↔웹 교차 진행 · 효과 이벤트 ────────────
    def test_v180_32_arena_fire_api_and_cross_mode_continuity(self):
        """[v2.4.0] /전장 적벽 화계 탭·엔드포인트 제거 — 라우트 404, 페이지에 화계 UI 없음."""
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        c, csrf = self._arena_client(name, pw)
        for path in ("/fire/start", "/fire/move", "/fire/extra"):
            r = c.post(self.ARENA + path, json={"csrf": csrf}, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, f"{path}: 화계 엔드포인트 제거")
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        for gone in ("tabFire", "secFire", "fireCanvas", "bFireStart", "적벽 화계", "/전장/fire/"):
            self.assertNotIn(gone, page, "전장 페이지에 화계 잔재 금지: " + gone)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertNotIn("fire", st)

    def _winning_path(wind, terrain, formation):
        for a in samguk.FIRE_T1_MOVES:
            for b in samguk.FIRE_T2_MOVES:
                if samguk.resolve_fire_tactic(wind, terrain, formation, a, b):
                    return (a, b)
        raise AssertionError("승리 경로 없음")

    # ── 33: /전장 랭킹 API — 시즌·보상·지난 결산 · 0 비밀 누설 ──────────────────
    def test_v180_33_arena_ranking_and_zero_secret_leaks(self):
        name, pw = self._seed_gunryeong()
        self.post("내정보", "u1")
        self._give_general("u1", "관우", level=3)
        self._set("u1", weapon="청룡언월도", enhance_level=14,
                  mystery_maps=2, first_destroy_shield=False,
                  duel_rating=1140, duel_season_score=1140, duel_season_plays=4, duel_wins=3)
        real_hash = self.get_player("u1")["gunryeong_hash"]
        real_salt = self.get_player("u1")["gunryeong_salt"]
        self.assertTrue(real_hash and real_salt)
        self.post("내정보", "u2")
        self._set("u2", name="둘째·강동", duel_rating=1070, duel_season_score=1070, duel_season_plays=2, duel_wins=1)
        c, csrf = self._arena_client(name, pw)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        lb = st["state"]["leaderboard"]
        self.assertEqual(lb["season_key"], "S1")
        self.assertEqual(lb["season_num"], 1)
        self.assertEqual(lb["end"], "2027-01-18 00:00 KST")
        self.assertTrue(lb["remaining_text"])
        self.assertEqual([r["rank"] for r in lb["rows"]], [1, 2])
        self.assertEqual(lb["rows"][0]["name"], name)
        self.assertEqual(lb["rows"][0]["score"], 1140)
        self.assertEqual(lb["rows"][0]["rating"], 1140)
        self.assertEqual(lb["rows"][0]["tier_title"], "교위")
        self.assertEqual(lb["rows"][0]["reward_text"], "보상 없음 (업데이트 준비 중)", "[v2.10.0] 천하비무 보상 OFF")
        self.assertIs(lb["rewards_enabled"], False)
        self.assertIn("관우", lb["rows"][0]["general"])
        self.assertEqual(lb["my_rank"], 1)
        self.assertEqual(lb["my_score"], 1140)
        self.assertEqual(lb["my"]["rating"], 1140)
        self.assertTrue(lb["my"]["placed"])
        self.assertEqual(len(lb["tiers"]), 7, "7단계 관직 사다리")
        self.assertEqual(lb["participation_min_plays"], 3)
        self.assertEqual([r["tickets"] for r in lb["rewards"]], [0, 0, 0, 0, 0])
        self.assertEqual([r["food"] for r in lb["rewards"]], [0, 0, 0, 0, 0])
        self.assertEqual(lb["last_results"], [])
        # 공개 페이지·상태·명령 응답 전체 비밀 단어 0
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        state_raw = json.dumps(st, ensure_ascii=False)
        banned = ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                  "first_destroy_shield", "mystery_maps", "discoveries", "fatigue", real_hash, real_salt, "holder")
        for bad in banned:
            self.assertNotIn(bad, page, f"/전장 HTML 누설: {bad}")
            self.assertNotIn(bad, state_raw, f"/전장/state 누설: {bad}")
        # 새 명령 응답에도 비밀 0
        self.rng(0.5)
        cmds = ["장군", "장군 소환", "장군 훈련", "환생", "화계", "연환계", "화공", "천하비무", "천하비무 초급",
                "강격", "방비", "속격", "천하비무 포기", "천하비무 랭킹", "무장 랭킹", "내정보", "랭킹"]
        for cmd in cmds:
            raw = json.dumps(self.post(cmd, "u1"), ensure_ascii=False)
            for bad in ("옥새", "전국옥새", "holder_uid", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                        "first_destroy_shield", "mystery_maps", "discoveries", real_hash, real_salt):
                self.assertNotIn(bad, raw, f"'{cmd}' 응답 누설: {bad}")
        # /img/scene 신규 3종 200 image/jpeg · 미존재 씬 404 · 매출 배너 경로 이탐 불가
        for key in ("fire_attack", "general_summon", "duel"):
            r = self.client.get(f"/img/scene/{key}.jpg", headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/jpeg")
            with open(os.path.join(samguk.SCENE_IMG_DIR, key + ".jpg"), "rb") as f:
                self.assertEqual(r.get_data(), f.read(), key)
        self.assertEqual(self.client.get("/img/scene/unknown.jpg", headers=BASE_HEADERS).status_code, 404)


# ══════════════════════════════════════════════════════════════════════════════
class TestV184LivePvPRooms(SamgukTestCase):
    """[v1.8.4] ⚡ /전장 실시간 유저 대결 방(pvp_rooms) — 직접 수 선택 · 30초 타이머 · 대칭 판정 · 시즌 정산.
    · 방 생성/목록/자기방 입장 차단/초대 코드 입장/취소(티켓 0)
    · 티켓 차감은 active 전환(join) 순간 양쪽 1회씩 — 하루 10회 소진 시 생성·입장 차단
    · 수 비밀: 양쪽 제출 전엔 opp_move 없음(opp_submitted 만) · 상대 수 절대 누설 0
    · 양쪽 제출 시 합 판정 + 내 관점 미러(왼쪽=나) · 검 강화·티어·장군 능력치가 HP/피해량에 실제 반영
    · 필살기(단일/쌍방) · 30초 시간 초과 기본 '방비' + 3연속 초과 자동 기권 · 기권 정산 멱등
    · stale 방 정리 · players 수 불변 · 비밀 누설 0 · '비무방' 카카오 명령
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 12, 0, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _seed(self, uid="u1", name="관운장", pw="pw-1840", faction="촉(蜀)", weapon="청룡신월도",
              tier=2, enh=15, general="관우", stars=2, level=8, gold=10_000_000):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = faction
            p["weapon"] = weapon
            p["tier"] = tier
            p["enhance_level"] = enh
            p["gold"] = gold
            p["generals"] = ({general: {"stars": stars, "level": level, "xp": 0}} if general else {})
            p["active_general"] = general or ""
        self.edit_db(_mut)
        return name, pw

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302, "전장 로그인 성공")
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"], st["state"]

    def _two(self, **kw2):
        n1, pw1 = self._seed("u1", "관운장", "pw-1840", "촉(蜀)", "청룡신월도", 2, 15, "관우", 2, 8)
        kw = dict(uid="u2", name="여포왕", pw="pw-2840", faction="군웅", weapon="염제방천화극",
                  tier=2, enh=20, general="여포", stars=1, level=5)
        kw.update(kw2)
        n2, pw2 = self._seed(**kw)
        ch, csrf_h, st_h = self._arena_client(n1, pw1)
        cg, csrf_g, st_g = self._arena_client(n2, pw2)
        return (ch, csrf_h, st_h), (cg, csrf_g, st_g)

    def _create(self, c, csrf):
        return c.post(self.ARENA + "/pvp/create", json={"csrf": csrf}, headers=BASE_HEADERS).get_json()

    def _join(self, c, csrf, code):
        return c.post(self.ARENA + "/pvp/join", json={"csrf": csrf, "code": code}, headers=BASE_HEADERS).get_json()

    def _move(self, c, csrf, code, move):
        return c.post(self.ARENA + "/pvp/move", json={"csrf": csrf, "code": code, "move": move}, headers=BASE_HEADERS).get_json()

    def _forfeit(self, c, csrf, code):
        return c.post(self.ARENA + "/pvp/forfeit", json={"csrf": csrf, "code": code}, headers=BASE_HEADERS).get_json()

    def _state(self, c, code):
        return c.get(self.ARENA + "/pvp/state?code=" + code, headers=BASE_HEADERS).get_json()

    def _room(self, code):
        return samguk.load_db()[samguk.PVP_ROOMS_KEY][code]

    # ── 01: 버전 · NON_PLAYER_DB_KEYS · 기본값 · players 불변 ─────────────────
    def test_v184_01_version_non_player_key_and_players_unchanged(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertIn("pvp_rooms", samguk.NON_PLAYER_DB_KEYS)
        self.assertEqual(samguk.PVP_ROOMS_KEY, "pvp_rooms")
        self.assertNotIn("pvp_rooms", [k for k, _ in samguk.player_items({"pvp_rooms": {"ABCD": {}}, "u1": {"name": "가"}})])
        # 완전히 빈 DB 는 기존 계약대로 {}
        self.assertEqual(samguk.load_db(), {})
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        r = self._create(ch, csrf_h)
        self.assertTrue(r["ok"])
        code = r["room"]["code"]
        self.assertEqual(len(code), 4)
        self.assertTrue(all(c in samguk.PVP_ROOM_CODE_ALPHABET for c in code))
        self.assertEqual(r["room"]["status"], "waiting")
        db = samguk.load_db()
        self.assertIn("pvp_rooms", db)
        self.assertIn(code, db["pvp_rooms"])
        self.assertEqual(samguk.player_count(db), 2, "pvp_rooms 는 플레이어가 아니다")
        h2 = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h2["players"], 2, "방이 생겨도 players 수 불변")
        # 방 참가 후에도 그대로
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        self.assertEqual(samguk.player_count(samguk.load_db()), 2)
        self.assertEqual(self.client.get("/health", headers=BASE_HEADERS).get_json()["players"], 2)

    # ── 02: 생성/목록/자기방 입장 차단/초대 입장/취소(티켓 0) ────────────────
    def test_v184_02_create_list_self_join_blocked_join_and_cancel_no_ticket(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        r = self._create(ch, csrf_h)
        code = r["room"]["code"]
        self.assertEqual(r["room"]["invite_url"], f"/전장?room={code}")
        # 방에 스냅샷된 호스트 실제 능력치 (검 강화·티어·장군)
        room = self._room(code)
        hs = room["host_stats"]
        self.assertEqual(hs["enhance"], 15)
        self.assertEqual(hs["tier"], 2)
        self.assertEqual(hs["general"], "관우")
        self.assertEqual(hs["grade"], "일품 명장")
        self.assertGreater(hs["hp"], 1000)
        self.assertEqual(room["host_hp"], hs["hp"])
        self.assertEqual(room["host_max_hp"], hs["hp"])
        # 게스트 목록 — /전장/pvp/rooms & /전장/state pvp_rooms 둘 다 노출
        rooms = cg.get(self.ARENA + "/pvp/rooms", headers=BASE_HEADERS).get_json()
        self.assertTrue(rooms["ok"])
        self.assertEqual([x["code"] for x in rooms["rooms"]], [code])
        row = rooms["rooms"][0]
        self.assertEqual(row["host_name"], "관운장")
        self.assertEqual(row["host_faction"], "촉(蜀)")
        self.assertIn("관우", row["general"])
        self.assertEqual(row["weapon"], "청룡신월도")
        self.assertEqual(row["enhance"], 15)
        self.assertFalse(row["mine"])
        st = cg.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertEqual([x["code"] for x in st["pvp_rooms"]], [code])
        # 내 목록에는 내 방 표시 + 내 방에는 재입장 정보
        st_h = ch.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertTrue(st_h["pvp_rooms"][0]["mine"])
        self.assertEqual(st_h["pvp_my_room"]["code"], code)
        self.assertEqual(st_h["pvp_my_room"]["status"], "waiting")
        # 자기 방 입장 차단
        sj = self._join(ch, csrf_h, code)
        self.assertFalse(sj["ok"])
        self.assertEqual(sj["reason"], "self_join")
        # 남이 방 취소 불가
        nc = ch.post(self.ARENA + "/pvp/cancel", json={"csrf": csrf_h, "code": code}, headers=BASE_HEADERS).get_json()
        self.assertTrue(nc["ok"])
        self.assertEqual(nc["room"]["status"], "cancelled")
        # 취소 후에는 입장 불가 + 티켓 0장 소모
        j2 = self._join(cg, csrf_g, code)
        self.assertFalse(j2["ok"])
        self.assertIn(j2["reason"], ("room_closed", "room_not_found"))
        db = samguk.load_db()
        for uid in ("u1", "u2"):
            self.assertEqual(samguk._safe_int(db[uid].get("duel_count", 0), 0), 0, "취소된 대기방은 티켓 0")
            self.assertEqual(samguk._safe_int(db[uid].get("duel_season_plays", 0), 0), 0)
        # 게스트가 남의 방 취소 시도 차단
        r2 = self._create(ch, csrf_h)
        code2 = r2["room"]["code"]
        ng = cg.post(self.ARENA + "/pvp/cancel", json={"csrf": csrf_g, "code": code2}, headers=BASE_HEADERS).get_json()
        self.assertFalse(ng["ok"])
        self.assertEqual(ng["reason"], "not_host")
        # 새 방을 만들면 이전 대기방 자동 취소 (대기방 1개 유지)
        r3 = self._create(ch, csrf_h)
        code3 = r3["room"]["code"]
        db = samguk.load_db()
        self.assertEqual(db["pvp_rooms"][code2]["status"], "cancelled")
        self.assertEqual(db["pvp_rooms"][code3]["status"], "waiting")
        # 없는 코드
        nf = self._join(cg, csrf_g, "ZZZZ")
        self.assertFalse(nf["ok"])
        self.assertEqual(nf["reason"], "room_not_found")

    # ── 03: 티켓 차감은 join(active) 순간 양쪽 1회 · 소진 시 차단 ─────────────
    def test_v184_03_ticket_deducted_on_active_both_and_blocked_when_zero(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        r = self._create(ch, csrf_h)
        code = r["room"]["code"]
        db = samguk.load_db()
        self.assertEqual(db["u1"].get("duel_count", 0), 0, "방 생성만으로는 티켓 미차감")
        # 게스트가 하루 10회 소진 → 입장 차단, 방은 waiting 유지, 호스트 티켓도 그대로
        self.set_player("u2", duel_count=10, duel_date=samguk.kst_date_str(self.now))
        j = self._join(cg, csrf_g, code)
        self.assertFalse(j["ok"])
        self.assertEqual(j["reason"], "no_ticket")
        self.assertEqual(self._room(code)["status"], "waiting")
        self.assertEqual(samguk.load_db()["u1"].get("duel_count", 0), 0)
        # 호스트가 하루 10회 소진 → 방 생성 차단
        self.set_player("u1", duel_count=10, duel_date=samguk.kst_date_str(self.now))
        blocked = self._create(ch, csrf_h)
        self.assertFalse(blocked["ok"])
        self.assertIn("유저 대결", blocked["error"])
        # 정상 상태로 되돌리면 join 성공 → 양쪽 1회씩 차감 + active + 30초 타이머
        self.set_player("u1", duel_count=0)
        self.set_player("u2", duel_count=0)
        j = self._join(cg, csrf_g, code)
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["room"]["status"], "active")
        self.assertEqual(j["duel"]["round"], 1)
        self.assertEqual(j["room"]["turn_remaining"], 30)
        db = samguk.load_db()
        self.assertEqual(db["u1"]["duel_count"], 1)
        self.assertEqual(db["u2"]["duel_count"], 1)
        self.assertEqual(db["u1"]["duel_season_plays"], 1)
        self.assertEqual(db["u2"]["duel_season_plays"], 1)
        self.assertEqual(self._room(code)["turn_deadline"], self.now + 30)
        # 30초 지나면 입장 요청은 이미 active → 거절, 다른 사람은 참가 불가
        self.post("내정보", "u3")
        n3 = self.get_player("u3")["name"]
        self.post("군령 pw-3840", "u3")
        c3, csrf3, _ = self._arena_client(n3, "pw-3840")
        x = self._join(c3, csrf3, code)
        self.assertFalse(x["ok"])
        self.assertEqual(x["reason"], "room_active")

    # ── 04: 수 비밀 — 양쪽 제출 전엔 상대 수가 보이지 않는다 ────────────────
    def test_v184_04_move_secrecy_until_both_submitted(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        # 잘못된 무공 · 검기 부족 필살기 거부
        bad = self._move(ch, csrf_h, code, "춤")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["reason"], "bad_move")
        noqi = self._move(ch, csrf_h, code, "필살기")
        self.assertFalse(noqi["ok"])
        self.assertEqual(noqi["reason"], "no_qi")
        # 호스트 강격 제출 → waiting_opponent, 이벤트 없음(합 판정 전)
        mv = self._move(ch, csrf_h, code, "강격")
        self.assertTrue(mv["ok"])
        self.assertTrue(mv["waiting_opponent"])
        self.assertEqual(mv["status"], "waiting_opponent")
        self.assertIsNone(mv["event"])
        self.assertEqual(mv["room"]["my_move"], "강격")
        self.assertTrue(mv["room"]["my_submitted"])
        self.assertFalse(mv["room"]["opp_submitted"])
        # 게스트 폴링: 상대가 냈음(opp_submitted True)만 보이고 '강격'은 어디에도 없다
        sg = self._state(cg, code)
        self.assertTrue(sg["ok"])
        self.assertTrue(sg["room"]["opp_submitted"])
        self.assertFalse(sg["room"]["my_submitted"])
        self.assertIsNone(sg["room"]["my_move"])
        self.assertNotIn("opp_move", sg["room"])
        self.assertIsNone(sg["event"])
        self.assertEqual(sg["duel"]["round"], 1)
        self.assertNotIn("강격", json.dumps(sg, ensure_ascii=False), "상대 수 누설 금지")
        self.assertNotIn("강격", json.dumps(sg["room"], ensure_ascii=False))
        # 호스트 폴링: 내 수만 보이고 상대 수는 없다
        sh = self._state(ch, code)
        self.assertTrue(sh["room"]["my_submitted"])
        self.assertFalse(sh["room"]["opp_submitted"])
        self.assertEqual(sh["room"]["my_move"], "강격")
        self.assertIsNone(sh["event"])
        self.assertEqual(sh["duel"]["round"], 1)
        # 같은 합에 두 번 제출해도 선택은 유지(멱등) · 여전히 waiting
        again = self._move(ch, csrf_h, code, "방비")
        self.assertTrue(again["ok"])
        self.assertTrue(again["waiting_opponent"])
        self.assertEqual(again["room"]["my_move"], "강격")
        self.assertEqual(self._room(code)["round"], 1)

    # ── 05: 양쪽 제출 → 합 판정 + 미러(왼쪽=나) + 라운드 진행 ─────────────────
    def test_v184_05_both_submit_resolves_and_mirrors_perspective(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        self.assertTrue(self._move(ch, csrf_h, code, "강격")["ok"])
        rg = self._move(cg, csrf_g, code, "방비")
        self.assertTrue(rg["ok"])
        self.assertEqual(rg["status"], "resolved")
        ev_g = rg["event"]
        self.assertIsNotNone(ev_g)
        self.assertEqual(ev_g["clash_type"], "파쇄")
        self.assertEqual(ev_g["my_move"], "방비")
        self.assertEqual(ev_g["enemy_move"], "강격")
        self.assertEqual(ev_g["dmg_to_enemy"], 0)
        self.assertGreater(ev_g["dmg_to_me"], 0)
        self.assertEqual(ev_g["round"], 1)
        # 호스트 관점: 같은 합이 정확히 미러된다
        sh = self._state(ch, code)
        ev_h = sh["event"]
        self.assertEqual(ev_h["clash_type"], "파쇄")
        self.assertEqual(ev_h["my_move"], "강격")
        self.assertEqual(ev_h["enemy_move"], "방비")
        self.assertEqual(ev_h["dmg_to_me"], 0)
        self.assertEqual(ev_h["dmg_to_enemy"], ev_g["dmg_to_me"])
        # HP/최대 HP가 두 관점에서 서로 뒤집혀 일치
        self.assertEqual(ev_h["enemy_hp"], ev_g["my_hp"])
        self.assertEqual(ev_h["my_hp"], ev_g["enemy_hp"])
        self.assertEqual(sh["duel"]["enemy_hp"], rg["duel"]["my_hp"])
        self.assertEqual(sh["duel"]["my_hp"], rg["duel"]["enemy_hp"])
        self.assertEqual(sh["duel"]["my_hp"], ev_h["my_hp"])
        # 스프라이트 미러 — 양쪽 다 왼쪽이 자기 자신
        self.assertEqual(sh["duel"]["fighters"]["left"]["sprite_key"], "guanyu")
        self.assertEqual(sh["duel"]["fighters"]["right"]["sprite_key"], "lubu")
        self.assertEqual(rg["duel"]["fighters"]["left"]["sprite_key"], "lubu")
        self.assertEqual(rg["duel"]["fighters"]["right"]["sprite_key"], "guanyu")
        self.assertEqual(sh["duel"]["fighters"]["left"]["name"], "관운장")
        self.assertEqual(rg["duel"]["fighters"]["left"]["name"], "여포왕")
        # 검 강화·티어·장군 메타가 리그에 실려 온다
        self.assertEqual(sh["duel"]["fighters"]["left"]["enhance_level"], 15)
        self.assertEqual(sh["duel"]["fighters"]["left"]["is_t2"], True)
        self.assertEqual(sh["duel"]["fighters"]["right"]["enhance_level"], 20)
        # 라운드 2로 진행 · 마감 재설정 · 선택 초기화
        self.assertEqual(sh["room"]["round"], 2)
        self.assertEqual(sh["duel"]["round"], 2)
        self.assertEqual(self._room(code)["turn_deadline"], self.now + 30)
        self.assertIsNone(sh["room"]["my_move"])
        self.assertFalse(sh["room"]["my_submitted"])
        self.assertFalse(sh["room"]["opp_submitted"])
        # 로그는 양쪽 이름이 들어간 중립 문장
        joined = "\n".join(ev_h["log_lines"])
        self.assertIn("관운장", joined)
        self.assertIn("여포왕", joined)
        self.assertTrue(any("방비 파쇄" in x for x in ev_h["log_lines"]))

    # ── 06: 검 강화·티어·장군 능력치가 실제 HP/피해량을 바꾼다 ────────────────
    def test_v184_06_sword_enhance_tier_and_general_change_hp_and_damage(self):
        # 약한 호스트: 무명 도객 · 1티어 +0강
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        r = self._create(ch, csrf_h)
        code = r["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        self._move(ch, csrf_h, code, "강격")
        res_strong = self._move(cg, csrf_g, code, "방비")["event"]
        self.assertGreater(res_strong["dmg_to_me"], 0)
        hp_strong = self._room(code)["host_max_hp"]
        dmg_strong = res_strong["dmg_to_me"]

        # 같은 상대(여포왕)와 약한 호스트(무명 도객 · 1티어 +0강) 매치
        self.post("내정보", "u3")
        self.post("군령 pw-3840", "u3")
        self.set_player("u3", name="무명검객", faction="촉(蜀)", weapon="청룡언월도", tier=1, enhance_level=0,
                        generals={}, active_general="", gold=10_000_000)
        c3, csrf3, st3 = self._arena_client("무명검객", "pw-3840")
        code_w = self._create(c3, csrf3)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code_w)["ok"])
        self._move(c3, csrf3, code_w, "강격")
        res_weak = self._move(cg, csrf_g, code_w, "방비")["event"]
        hp_weak = self._room(code_w)["host_max_hp"]
        dmg_weak = res_weak["dmg_to_me"]
        self.assertGreater(hp_strong, hp_weak, "강한 검+장군 HP 가 더 높다")
        self.assertGreater(dmg_strong, dmg_weak, "강한 검+장군 강격 피해가 더 크다")
        self.assertEqual(self._room(code)["host_stats"]["enhance"], 15)
        self.assertEqual(self._room(code)["host_stats"]["tier"], 2)
        self.assertEqual(self._room(code)["host_stats"]["general"], "관우")
        # 2티어 +20강은 1티어 +0강보다 HP·공격·방어 모두 높다
        st_strong = self._room(code)["host_stats"]
        st_weak = self._room(code_w)["host_stats"]
        self.assertGreater(st_strong["hp"], st_weak["hp"])
        self.assertGreater(st_strong["atk"], st_weak["atk"])
        self.assertGreater(st_strong["def"], st_weak["def"])

    # ── 07: 필살기 단일 · 쌍방 · 검기 소모 ────────────────────────────────────
    def test_v184_07_ultimate_single_and_double_clash(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        # 양쪽 검기 3 → 필살기 격돌
        self.edit_db(lambda db: db["pvp_rooms"][code].update({"host_qi": 3, "guest_qi": 3}))
        self.assertTrue(self._move(ch, csrf_h, code, "필살기")["ok"])
        rg = self._move(cg, csrf_g, code, "필살기")
        ev = rg["event"]
        self.assertEqual(ev["clash_type"], "필살기 격돌")
        self.assertEqual(ev["my_move"], "필살기")
        self.assertEqual(ev["enemy_move"], "필살기")
        room = self._room(code)
        self.assertEqual(room["host_qi"], 0)
        self.assertEqual(room["guest_qi"], 0)
        self.assertGreater(ev["dmg_to_enemy"] + ev["dmg_to_me"], 0)
        self.assertTrue(ev["skill_banner"])
        # 한쪽만 필살기 (호스트 검기 3 · 게스트 0 → 게스트 방비)
        self.edit_db(lambda db: db["pvp_rooms"][code].update({"host_qi": 3, "guest_qi": 0}))
        self.assertTrue(self._move(ch, csrf_h, code, "필살기")["ok"])
        rg2 = self._move(cg, csrf_g, code, "방비")
        ev2 = rg2["event"]
        self.assertEqual(ev2["clash_type"], "필살기")
        self.assertEqual(ev2["enemy_move"], "필살기")
        self.assertEqual(ev2["my_move"], "방비")
        self.assertGreater(ev2["dmg_to_me"], 0, "필살기가 방비를 뚫고 피해")
        room = self._room(code)
        self.assertEqual(room["host_qi"], 0)
        self.assertEqual(room["guest_qi"], 1, "방비로 검기 +1")
        # 검기 부족 상태에서 필살기 제출은 거부
        nq = self._move(ch, csrf_h, code, "필살기")
        self.assertFalse(nq["ok"])
        self.assertEqual(nq["reason"], "no_qi")

    # ── 08: 30초 시간 초과 → 기본 '방비' · 3연속 초과 자동 기권 ───────────────
    def test_v184_08_timeout_default_guard_and_consecutive_timeout_forfeit(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        # 호스트만 강격 제출 → 게스트가 30초 넘김 → 폴링 시 합 판정(게스트 기본 방비)
        self.assertTrue(self._move(ch, csrf_h, code, "강격")["ok"])
        self.now += 31
        sh = self._state(ch, code)
        ev = sh["event"]
        self.assertEqual(ev["clash_type"], "파쇄")
        self.assertEqual(ev["my_move"], "강격")
        self.assertEqual(ev["enemy_move"], "방비")
        self.assertGreater(ev["dmg_to_enemy"], 0)
        self.assertEqual(sh["room"]["round"], 2)
        self.assertEqual(self._room(code)["guest_timeouts"], 1)
        # 게스트가 다음 합을 제출하면 연속 초과 0으로 초기화
        self.now += 5
        self.assertTrue(self._move(cg, csrf_g, code, "속격")["ok"])
        self.assertTrue(self._move(ch, csrf_h, code, "방비")["ok"])
        self.assertEqual(self._room(code)["guest_timeouts"], 0)
        # 이제 게스트가 3합 연속 시간 초과 → 자동 기권 (호스트는 매 합 방비 제출)
        for i in range(3):
            if self._room(code)["status"] != "active":
                break
            self.now += 5
            hm = self._move(ch, csrf_h, code, "방비")
            self.assertTrue(hm["ok"])
            self.now += 31
            sh = self._state(ch, code)
        room = self._room(code)
        self.assertEqual(room["status"], "finished")
        self.assertEqual(room["forfeit_by"], "guest")
        self.assertEqual(room["winner"], "host")
        self.assertTrue(room["settled"])
        sh = self._state(ch, code)
        self.assertTrue(sh["duel"]["finished"])
        self.assertEqual(sh["duel"]["result"], "win")
        sg = self._state(cg, code)
        self.assertEqual(sg["duel"]["result"], "forfeit")
        self.assertTrue(sg["duel"]["reward"]["forfeit"])

    # ── 09: 기권 정산 + 멱등(두 번 지급 금지) + 연승 보너스 ───────────────────
    def test_v184_09_forfeit_settlement_idempotent_and_streak_bonus(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        self.assertTrue(self._move(ch, csrf_h, code, "방비")["ok"])
        self.assertTrue(self._move(cg, csrf_g, code, "방비")["ok"])  # 무승부 없는 무피해 합
        rf = self._forfeit(cg, csrf_g, code)
        self.assertTrue(rf["ok"])
        self.assertEqual(rf["duel"]["result"], "forfeit")
        self.assertEqual(rf["event"]["my_move"], "포기")
        self.assertEqual(rf["event"]["clash_type"], "포기")
        sh = self._state(ch, code)
        self.assertEqual(sh["duel"]["result"], "win")
        self.assertEqual(sh["event"]["result"], "win")
        self.assertEqual(sh["event"]["enemy_move"], "포기")
        db = samguk.load_db()
        self.assertEqual(db["u1"]["gold"], 10_000_000 + samguk.DUEL_PVP_WIN_GOLD)
        self.assertEqual(db["u1"]["duel_wins"], 1)
        self.assertEqual(db["u1"]["duel_streak"], 1)
        _exp1 = samguk.calc_duel_rating_delta(1000, 1000, "일품 명장", "천하무쌍", True, 0)
        self.assertEqual(_exp1["underdog_bonus"], 3, "일품 명장 > 천하무쌍 하극상 +3")
        self.assertEqual(db["u1"]["duel_rating"], 1000 + _exp1["total_delta"], "동점 +18 + 하극상 +3 = +21")
        self.assertEqual(db["u1"]["duel_rating"], 1021)
        self.assertEqual(db["u1"]["duel_season_score"], db["u1"]["duel_rating"], "시즌 점수 = 레이팅 미러")
        self.assertEqual(db["u1"]["duel_season_plays"], 1)
        self.assertEqual(db["u2"]["gold"], 10_000_000 + samguk.DUEL_PVP_LOSE_GOLD)
        self.assertEqual(db["u2"]["duel_losses"], 1)
        self.assertEqual(db["u2"]["duel_streak"], 0)
        self.assertEqual(db["u2"]["duel_rating"], 982, "동점 패배(포기) -18")
        self.assertEqual(db["u2"]["duel_season_score"], db["u2"]["duel_rating"])
        self.assertTrue(self._room(code)["reward_guest"]["rating"]["forfeit"], "포기 = 랭킹 패배 처리")
        self.assertEqual(self._room(code)["reward_host"]["rating"]["is_upset"], True, "하극상 기록")
        self.assertEqual(db["u1"]["duel_upsets"], 1)
        self.assertEqual(self._room(code)["reward_host"]["week_score"], 8)
        self.assertEqual(self._room(code)["reward_guest"]["week_score"], 0)
        self.assertTrue(self._room(code)["settled"])
        # 멱등 — 다시 정산해도 두 번 지급하지 않는다
        gold1, gold2 = db["u1"]["gold"], db["u2"]["gold"]
        score1, score2 = db["u1"]["duel_season_score"], db["u2"]["duel_season_score"]
        room = samguk.load_db()["pvp_rooms"][code]
        samguk._pvp_room_settle(samguk.load_db(), room, self.now)
        db2 = samguk.load_db()
        self.assertEqual(db2["u1"]["gold"], gold1)
        self.assertEqual(db2["u2"]["gold"], gold2)
        self.assertEqual(db2["u1"]["duel_season_score"], score1)
        self.assertEqual(db2["u2"]["duel_season_score"], score2)
        # 이미 끝난 방에 또 기권해도 그대로
        rf2 = self._forfeit(cg, csrf_g, code)
        self.assertTrue(rf2["ok"])
        self.assertEqual(samguk.load_db()["u1"]["gold"], gold1)
        # 한 판 더 — 호스트 연승 1 → 승리 시즌 점수 +50 + 10 = 60
        j = self._join(cg, csrf_g, self._create(ch, csrf_h)["room"]["code"])
        code2 = j["room"]["code"]
        self.assertTrue(j["ok"])
        self.assertTrue(self._move(ch, csrf_h, code2, "방비")["ok"])
        self.assertTrue(self._move(cg, csrf_g, code2, "방비")["ok"])
        sh2 = self._state(ch, code2)  # 상태 조회만으로는 아직 안 끝남
        self.assertTrue(self._forfeit(cg, csrf_g, code2)["ok"])
        db3 = samguk.load_db()
        self.assertEqual(db3["u1"]["duel_streak"], 2)
        _exp = samguk.calc_duel_rating_delta(1021, 982, "일품 명장", "천하무쌍", True, 1)
        self.assertGreater(_exp["streak_bonus"], 0, "2연승 스파크")
        self.assertEqual(db3["u1"]["duel_rating"], 1021 + _exp["total_delta"])
        self.assertEqual(db3["u1"]["duel_season_score"], db3["u1"]["duel_rating"])
        self.assertEqual(db3["u1"]["gold"], gold1 + samguk.DUEL_PVP_WIN_GOLD)

    # ── 10: 대칭 판정 — host/guest 를 맞바꿔도 같은 결과 ──────────────────────
    def test_v184_10_resolver_is_symmetric_when_host_guest_swapped(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        room = copy.deepcopy(self._room(code))
        room["host_move"] = "강격"
        room["host_move_round"] = 1
        room["guest_move"] = "방비"
        room["guest_move_round"] = 1
        room["round"] = 1
        room["turn_deadline"] = self.now + 30
        swapped = copy.deepcopy(room)
        for suffix in ("uid", "faction", "stats", "hp", "max_hp", "qi", "move", "move_round", "timeouts"):
            ka, kb = "host_" + suffix, "guest_" + suffix
            swapped[ka], swapped[kb] = copy.deepcopy(room[kb]), copy.deepcopy(room[ka])
        swapped["reward_host"], swapped["reward_guest"] = copy.deepcopy(room["reward_guest"]), copy.deepcopy(room["reward_host"])
        samguk._rng = lambda: 0.5
        ev_a = samguk._pvp_room_resolve_round(room, self.now)
        samguk._rng = lambda: 0.5
        ev_b = samguk._pvp_room_resolve_round(swapped, self.now)
        self.assertEqual(ev_a["clash_type"], "파쇄")
        self.assertEqual(ev_b["clash_type"], "파쇄")
        self.assertEqual(ev_a["dmg_to_guest"], ev_b["dmg_to_host"], "맞바꿔도 같은 피해(여포에게)")
        self.assertEqual(ev_a["dmg_to_host"], ev_b["dmg_to_guest"])
        self.assertEqual(ev_a["host_hp"], ev_b["guest_hp"])
        self.assertEqual(ev_a["guest_hp"], ev_b["host_hp"])
        self.assertEqual(ev_a["host_qi"], ev_b["guest_qi"])
        self.assertEqual(ev_a["guest_qi"], ev_b["host_qi"])
        self.assertEqual(ev_a["finished"], ev_b["finished"])
        self.assertEqual(len(ev_a["log"]), len(ev_b["log"]))

    # ── 11: 무승부 처리 (동시 한계 · 30합 상한 동률) ─────────────────────────
    def test_v184_11_draw_handling_and_settlement(self):
        # 완전히 동일한 능력치의 두 도객 — 같은 무공이면 격돌 칩 피해도 정확히 같다
        n1, pw1 = self._seed("u1", "도객A", "pw-1840", "촉(蜀)", "청룡언월도", 1, 0, "", 0, 1)
        n2, pw2 = self._seed("u2", "도객B", "pw-2840", "위(魏)", "청룡언월도", 1, 0, "", 0, 1)
        ch, csrf_h, _ = self._arena_client(n1, pw1)
        cg, csrf_g, _ = self._arena_client(n2, pw2)
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        # ① 서로 1 HP — 강격 격돌 칩 피해로 동시에 쓰러져 무승부
        self.edit_db(lambda db: db["pvp_rooms"][code].update(
            {"host_hp": 1, "guest_hp": 1, "host_max_hp": 1000, "guest_max_hp": 1000}))
        self.assertTrue(self._move(ch, csrf_h, code, "강격")["ok"])
        rg = self._move(cg, csrf_g, code, "강격")
        ev = rg["event"]
        self.assertEqual(ev["clash_type"], "격돌")
        self.assertTrue(ev["finished"])
        self.assertEqual(ev["result"], "draw")
        self.assertEqual(self._room(code)["winner"], "draw")
        sh = self._state(ch, code)
        self.assertTrue(sh["duel"]["finished"])
        self.assertEqual(sh["duel"]["result"], "draw")
        self.assertTrue(sh["duel"]["reward"]["draw"])
        db = samguk.load_db()
        self.assertEqual(db["u1"]["gold"], 10_000_000 + samguk.DUEL_PVP_LOSE_GOLD)
        self.assertEqual(db["u2"]["gold"], 10_000_000 + samguk.DUEL_PVP_LOSE_GOLD)
        self.assertEqual(db["u1"]["duel_streak"], 0)
        self.assertEqual(db["u1"]["duel_rating"], 1000, "무승부 · 관직 Elo 변동 없음")
        self.assertEqual(db["u2"]["duel_rating"], 1000)
        self.assertEqual(db["u1"]["duel_season_score"], 1000)
        self.assertEqual(db["u2"]["duel_season_score"], 1000)
        self.assertTrue(sh["duel"]["reward"]["rating"]["draw"])
        # ② 30합 상한 · 양쪽 HP 비율 동률 — 방비 격돌 칩 피해도 같아 무승부
        code2 = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code2)["ok"])
        self.edit_db(lambda db: db["pvp_rooms"][code2].update(
            {"round": samguk.PVP_ROOM_MAX_ROUNDS, "host_hp": 500, "guest_hp": 500,
             "host_max_hp": 1000, "guest_max_hp": 1000}))
        self.assertTrue(self._move(ch, csrf_h, code2, "방비")["ok"])
        rg2 = self._move(cg, csrf_g, code2, "방비")
        self.assertTrue(rg2["event"]["finished"])
        self.assertEqual(rg2["event"]["result"], "draw")
        self.assertEqual(self._room(code2)["winner"], "draw")

    # ── 12: 오래된 방 자동 정리 (15분/10분/2시간) ────────────────────────────
    def test_v184_12_stale_room_cleanup_rules(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code_wait = self._create(ch, csrf_h)["room"]["code"]
        # 16분 지난 waiting 방 · 11분 유휴 active 방 · 3시간 지난 finished 방 · 정상 방 삽입
        t = self.now
        self.edit_db(lambda db: db["pvp_rooms"].update({
            "OLD1": {"code": "OLD1", "status": "waiting", "created_at": t - 16 * 60, "updated_at": t - 16 * 60,
                     "host_uid": "u1", "host_stats": {"name": "관운장", "hp": 100}, "host_faction": "촉(蜀)"},
            "OLD2": {"code": "OLD2", "status": "active", "created_at": t - 20 * 60, "updated_at": t - 11 * 60,
                     "host_uid": "u1", "guest_uid": "u2", "host_stats": {"name": "관운장", "hp": 100},
                     "guest_stats": {"name": "여포왕", "hp": 100}, "turn_deadline": t + 30},
            "OLD3": {"code": "OLD3", "status": "finished", "created_at": t - 5 * 3600, "updated_at": t - 3 * 3600,
                     "finished_at": t - 3 * 3600, "host_uid": "u1", "host_stats": {"name": "관운장", "hp": 100}},
            "OLD4": {"code": "OLD4", "status": "cancelled", "created_at": t - 600, "updated_at": t - 500,
                     "host_uid": "u1", "host_stats": {"name": "관운장", "hp": 100}},
            "KEEP": {"code": "KEEP", "status": "finished", "created_at": t - 600, "updated_at": t - 600,
                     "finished_at": t - 600, "host_uid": "u1", "host_stats": {"name": "관운장", "hp": 100}},
        }))
        st = ch.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st["ok"])
        rooms = samguk.load_db()["pvp_rooms"]
        self.assertNotIn("OLD1", rooms)
        self.assertNotIn("OLD2", rooms)
        self.assertNotIn("OLD3", rooms)
        self.assertIn("OLD4", rooms, "취소 8분 경과는 유지")
        self.assertIn("KEEP", rooms, "종료 10분 경과는 유지")
        self.assertIn(code_wait, rooms)
        # active 유휴 만료 → /pvp/state 조회는 404 대신 정리된 방을 알려준다
        self.assertTrue(self._join(cg, csrf_g, code_wait)["ok"])
        self.edit_db(lambda db: db["pvp_rooms"][code_wait].update({"updated_at": t - 11 * 60}))
        gone = self._state(ch, code_wait)
        self.assertFalse(gone["ok"])
        self.assertEqual(gone["error"], "room_not_found")
        self.assertNotIn(code_wait, samguk.load_db()["pvp_rooms"])
        self.assertEqual(samguk.player_count(samguk.load_db()), 2)

    # ── 13: 인증/권한 · 비밀 누설 0 ───────────────────────────────────────────
    def test_v184_13_auth_gate_participant_only_and_no_secret_leak(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        self.assertTrue(self._join(cg, csrf_g, code)["ok"])
        self.assertTrue(self._move(ch, csrf_h, code, "강격")["ok"])
        anon = samguk.app.test_client()
        # 비로그인 차단
        for path in (self.ARENA + "/pvp/rooms", self.ARENA + "/pvp/state?code=" + code):
            r = anon.get(path, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 401, path)
            self.assertEqual(r.get_json()["error"], "login_required")
        for path, payload in ((self.ARENA + "/pvp/create", {"csrf": "x"}),
                              (self.ARENA + "/pvp/join", {"csrf": "x", "code": code})):
            r = anon.post(path, json=payload, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 401, path)
        # CSRF 누락/불일치 차단
        bad = ch.post(self.ARENA + "/pvp/move", json={"code": code, "move": "방비", "csrf": "nope"}, headers=BASE_HEADERS)
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.get_json()["error"], "csrf_failed")
        # 제3자(참가자 아님)는 상태 조회 403 · 무공 제출 거부
        self.post("내정보", "u3")
        self.post("군령 pw-3840", "u3")
        c3, csrf3, _ = self._arena_client(self.get_player("u3")["name"], "pw-3840")
        g = c3.get(self.ARENA + "/pvp/state?code=" + code, headers=BASE_HEADERS)
        self.assertEqual(g.status_code, 403)
        self.assertEqual(g.get_json()["error"], "not_participant")
        mv3 = self._move(c3, csrf3, code, "방비")
        self.assertFalse(mv3["ok"])
        self.assertEqual(mv3["reason"], "not_participant")
        # 비밀 누설 0 — 해시·옥새·거래 비밀·상대 수
        real_hash = self.get_player("u1")["gunryeong_hash"]
        real_hash2 = self.get_player("u2")["gunryeong_hash"]
        blobs = [
            json.dumps(self._state(ch, code), ensure_ascii=False),
            json.dumps(self._state(cg, code), ensure_ascii=False),
            json.dumps(cg.get(self.ARENA + "/pvp/rooms", headers=BASE_HEADERS).get_json(), ensure_ascii=False),
            json.dumps(ch.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json(), ensure_ascii=False),
            ch.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True),
        ]
        for blob in blobs:
            for bad_word in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt",
                             "trade_secret", "first_destroy_shield", "mystery_maps", "discoveries",
                             "fatigue", "holder", real_hash, real_hash2):
                self.assertNotIn(bad_word, blob, f"누설: {bad_word}")
        # 게스트 응답에는 호스트의 비밀 수(강격)가 없다
        sg = json.dumps(self._state(cg, code), ensure_ascii=False)
        self.assertNotIn("강격", sg)

    # ── 14: 카카오 '비무방' · '천하비무 방' + 기존 라우팅 보존 ────────────────
    def test_v184_14_kakao_pvp_room_command_and_existing_routes(self):
        (ch, csrf_h, _), (cg, csrf_g, _) = self._two()
        code = self._create(ch, csrf_h)["room"]["code"]
        d = self.post("비무방", "u1")
        txt = self.all_text(d)
        self.assertIn(code, txt)
        self.assertIn("관운장", txt)
        self.assertIn("/전장", txt)
        self.assertIn("천하비무", txt)
        self.assertIn("비동기", txt)
        # 게스트도 '천하비무 방' 으로 같은 목록 확인
        d2 = self.post("천하비무 방", "u2")
        self.assertIn(code, self.all_text(d2))
        # 열린 방 없을 때
        self.assertTrue(ch.post(self.ARENA + "/pvp/cancel", json={"csrf": csrf_h, "code": code}, headers=BASE_HEADERS).get_json()["ok"])
        d3 = self.post("비무방", "u1")
        self.assertIn("열린 대기방이 없습니다", self.all_text(d3))
        # 기존 라우팅 보존 — 천하비무 허브 · 스냅샷 도전 · 랭킹
        hub = self.all_text(self.post("천하비무", "u1"))
        self.assertIn("천하비무", hub)
        self.assertIn("유저 대결", hub)
        self.rng(0.5)
        challenge = self.all_text(self.post("천하비무 여포왕", "u1"))
        self.assertIn("여포왕", challenge)
        rank = self.all_text(self.post("천하비무 랭킹", "u1"))
        self.assertIn("랭킹", rank)

    # ── 15: /전장 HTML — 실시간 대결 패널 · 30초 타이머 · 미러 연출 · 휘두르기 확대 ──
    def test_v184_15_arena_html_live_pvp_panel_and_big_swing_assets(self):
        n1, pw1 = self._seed("u1", "관운장", "pw-1840")
        c, _csrf, _st = self._arena_client(n1, pw1)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("duelCanvas", page)
        self.assertIn("v1.8.4", page)
        for must in ("pvpPanel", "bPvpCreate", "pvpCodeInput", "bPvpJoin", "pvpRoomList", "pvpWaiting",
                     "pvpWaitCodeVal", "pvpLiveInfo", "pvpTimerBar", "pvpOppBadge", "pvpEndBox",
                     "실시간 유저 대결", "방 만들기", "초대 링크", "상대가 수를 고르는 중", "상대 선택 완료!",
                     "playDuelEvent", "pvpApply", "pvpMove", "pvpJoin", "pvpCreate", "pvpForfeit",
                     "pvpLeaveRoom", "pvpPollTick", "pvpBootRestore", "document.hidden",
                     "data-pvpjoin", "data-pvpback", "data-pvprematch",
                     # v1.8.3 연출 유지 + v1.8.4 큰 휘두르기/줌/거대 검기
                     "SPRITE_ATK_KEYS", "_atk.webp", "drawCrescent", "crescentPath", "addSlash",
                     "addZoom", "VFX.zoom", "addGlint", "addStreaks", "addCracks", "windupFx", "dashFx",
                     "scale: 1.07", "addZoom(0.060", "addZoom(0.062",
                     # v1.8.5 몸통 기울기 상한(±0.32 rad) · 큰 검기 유지
                     "v1.8.5", "var tiltSum = p.lean + p.tilt + p.rot;", "Math.min(tiltAbs, 0.32)"):
            self.assertIn(must, page, must)
        # 기존 유지 (AI 수련 · 스냅샷 유저 대결 · 랭킹 탭 · 스프라이트)
        for keep in ("연습 수련 상대", "유저 대결 — 이름을 누르면 도전", "secRank", "tierList",
                     "pList", "/img/sprite/", "cutinHero", "SPRITE_KEYS", "drawFighterSprite", "duelStage"):
            self.assertIn(keep, page, keep)
        self.assertNotIn("secFire", page, "적벽 화계 섹션 제거")
        for banned_cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "cdnjs", "<script src"):
            self.assertNotIn(banned_cdn, page, banned_cdn)
        # 예전 직선 슬래시 제거 유지
        self.assertNotIn("function drawSlash(", page)
        # 상대 수를 미리 그리는 클라이언트 코드가 없다 (opp_move 라는 필드를 쓰지 않는다)
        self.assertNotIn("opp_move", page)

    # ── 16: 로그인 화면 ?room=ABCD 전달 (초대 링크 → 로그인 후 자동 입장) ──────
    def test_v184_16_login_preserves_room_query(self):
        n1, pw1 = self._seed("u1", "관운장", "pw-1840")
        anon = samguk.app.test_client()
        r = anon.get(self.ARENA + "?room=ABCD", headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 200)
        html_txt = r.get_data(as_text=True)
        self.assertIn('name="room" type="hidden" value="ABCD"', html_txt)
        r2 = anon.post(self.ARENA + "/login", data={"name": n1, "password": pw1, "room": "ABCD"}, headers=BASE_HEADERS)
        self.assertEqual(r2.status_code, 302)
        self.assertTrue(r2.headers["Location"].endswith("%3Froom%3DABCD") or r2.headers["Location"].endswith("?room=ABCD"),
                        r2.headers["Location"])
        # 잘못된 room 파라미터는 무시 (XSS/이상 값 차단)
        r3 = anon.get(self.ARENA + '?room="><script>', headers=BASE_HEADERS)
        self.assertNotIn('<script>alert', r3.get_data(as_text=True))
        self.assertNotIn('value=""><', r3.get_data(as_text=True))


# ══════════════════════════════════════════════════════════════════════════════
class TestV185SwingPolish(SamgukTestCase):
    """[v1.8.5] 스윙 각도·겹침 미세 보정 — 큰 휘두르기 연출은 유지하되 몸통 기울기를 ±0.32 rad(약 18°)로 조인다.
    · drawFighterSprite: lean+tilt+rot 합을 ±0.32 rad 로 클램프 (회피 구르기 360° 스핀은 예외)
    · rigScript 키프레임: 예비동작 -0.22~-0.28 rad · 휘두르기 +0.18~+0.26 rad (기존 ±0.58+lean 제거)
    · 타격 위치를 수비수 몸통 깊이에서 살짝 뒤로 — 실루엣 분리(390×844)
    · 거대 초승달 검기(drawCrescent)·카메라 줌 펀치·스케일 팝(1.10~1.18)은 그대로 유지
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 12, 30, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    def _seed(self, uid="u1", name="관운장", pw="pw-1850", faction="촉(蜀)", weapon="청룡신월도",
              tier=2, enh=15, general="관우", stars=2, level=8):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = faction
            p["weapon"] = weapon
            p["tier"] = tier
            p["enhance_level"] = enh
            p["generals"] = ({general: {"stars": stars, "level": level, "xp": 0}} if general else {})
            p["active_general"] = general or ""
        self.edit_db(_mut)
        return name, pw

    def _page(self):
        n1, pw1 = self._seed()
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        return c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)

    # ── 01: 버전 1.8.5 · /health ────────────────────────────────────────────────
    def test_v185_01_version_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))

    # ── 02: 몸통 기울기 클램프 + 키프레임 각도 완화 (HTML/JS) ────────────────────
    def test_v185_02_body_tilt_clamped_and_keyframes_tuned(self):
        page = self._page()
        for must in ("v1.8.5", "function drawFighterSprite",
                     "var tiltSum = p.lean + p.tilt + p.rot;",
                     "var tiltAbs = Math.abs(tiltSum);",
                     "if (tiltAbs <= 1.4) { tiltAbs = Math.min(tiltAbs, 0.32); }",
                     "var rot = tiltAbs * (tiltSum < 0 ? -1 : 1) * dir;",
                     # [v2.1.0] 회피는 360° 구르기 대신 절제된 사이드스텝으로 (rot: -0.10)
                     "x: sdX(def, DODGE_U), jump: 6, rot: -0.10"):
            self.assertIn(must, page, must)
        # 기존 극단 기울기 값 제거
        for gone in ("rot: -0.58", "rot: 0.58", "rot: 0.56", "rot: -0.56", "rot: -0.54",
                     "lean: -0.54", "lean: 0.52", "lean: -0.52"):
            self.assertNotIn(gone, page, gone)
        # 플레이 이벤트 키프레임(lean + rot) 합이 모두 ±0.28 rad 이내 (스핀 제외)
        import re
        pat_lean = re.compile(r"lean:\s*(-?\d*\.?\d+)")
        pat_rot = re.compile(r"rot:\s*(-?\d*\.?\d+)")
        checked = 0
        for line in page.split("\n"):
            if "{" not in line or "rot: -6.283" in line:
                continue
            le = [float(x) for x in pat_lean.findall(line)]
            ro = [float(x) for x in pat_rot.findall(line)]
            if not le and not ro:
                continue
            n = max(len(le), len(ro))
            le += [0.0] * (n - len(le))
            ro += [0.0] * (n - len(ro))
            for a, b in zip(le, ro):
                checked += 1
                self.assertLessEqual(abs(a + b), 0.2801, f"기울기 초과: lean={a} rot={b} :: {line.strip()[:120]}")
        self.assertGreater(checked, 80)
        # 새 완화 각도가 실제로 들어가 있다 (예비 +0.28 / 휘두르기 +0.26)
        self.assertIn("lean: -0.10", page)
        self.assertIn("rot: 0.06", page)

    # ── 03: 큰 휘두르기 연출(초승달·줌·스케일 팝) 유지 + 타격 위치 살짝 뒤로 ─────
    def test_v185_03_big_arc_zoom_kept_and_strike_pulled_back(self):
        page = self._page()
        for keep in ("drawCrescent", "crescentPath", 'kind === \'heavy\'', "sH * 0.56 * big", "sH * 0.51 * big", "kind === 'guard' ? 0.02 : 0.20",
                     "addZoom(0.060", "addZoom(0.062", "scale: 1.07", "scale: 1.08",
                     "pvpApply", "playDuelEvent", "drawFighterSprite"):
            self.assertIn(keep, page, keep)
        # 타격 돌입 위치: 수비수 몸통 깊이(STRIKE_U - 10~-20) → 살짝 뒤(STRIKE_U + 0~+8)
        for gone in ("STRIKE_U - 10", "STRIKE_U - 12", "STRIKE_U - 14", "STRIKE_U - 18", "STRIKE_U - 20"):
            self.assertNotIn(gone, page, gone)
        for must in ("STRIKE_U + 16", "STRIKE_U + 14", "STRIKE_U + 12", "STRIKE_U + 8", "STRIKE_U + 10",
                     "CLASH_U + 14", "HOME_U - 6", "HOME_U - 10"):
            self.assertIn(must, page, must)
        # 승리/패배·기절 연출은 종전 그대로
        for keep in ("function winScript", "function loseScript", "function bowScript", "function addZoom"):
            self.assertIn(keep, page, keep)


class TestV190SmoothAnim(SamgukTestCase):
    """[v1.9.0] 부드러운 2.5D 애니메이션 개편 — /전장 스프라이트 전투 연출 업그레이드.
    · 18겹 수평 스트립 메시 변형(drawStripBody) + 1px 겹침(DPr2 이음선 0) · 발 고정(h=0) · pow(h,1.55) 몸통 굽힘 곡선
    · 호흡(sin(t*2.1) · 머리 +0.9rad 지연) · 속도 추종 lag 스프링 · 임팩트 스쿼시&스트레치(체적 보존) · 피격 리코일 파동
    · poseBlend 상태 기계(발동 110ms easeOutExpo / 복귀 250ms easeInOutSine) + 스윙 모션 스미어(drawPoseSmear)
    · 전용 이징 곡선(easeOutExpo/easeInCubic/easeOutBack/easeInOutSine) · 선형 키프레임('lin') 0개
    · v1.8.5 몸통 기울기 ±0.32rad 클램프 · 큰 초승달 검기 · 카메라 줌 · PvP/백엔드 그대로
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 13, 0, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    def _seed(self, uid="u1", name="관운장", pw="pw-1900", faction="촉(蜀)", weapon="청룡신월도",
              tier=2, enh=15, general="관우", stars=2, level=8):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = faction
            p["weapon"] = weapon
            p["tier"] = tier
            p["enhance_level"] = enh
            p["generals"] = ({general: {"stars": stars, "level": level, "xp": 0}} if general else {})
            p["active_general"] = general or ""
        self.edit_db(_mut)
        return name, pw

    def _page(self):
        n1, pw1 = self._seed()
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        html = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        return c, html

    # ── 01: 버전 1.9.0 · /health ────────────────────────────────────────────────
    def test_v190_01_version_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))
        self.assertIn("players", h)

    # ── 02: 18겹 스트립 메시 변형 렌더러 ─────────────────────────────────────────
    def test_v190_02_strip_mesh_renderer(self):
        _c, page = self._page()
        for must in ("v1.9.0", "var STRIP_N = 18;", "var STRIP_OVL = 1.0;",
                     "function smooth01(a, b, x)", "function drawStripBody(ctx, img, ax, sW, sH, def, overlap)",
                     "var srcOvl = srcH * (overlap / Math.max(1, sH));",
                     "var ext = Math.min(srcOvl, srcH - sy1);",
                     "ctx.drawImage(img, 0, sy0, srcW, srcHH, -ax * sW * wS + dxa[i] * sW, yt, sW * wS, dstH);",
                     "drawStripBody(ctx, imgIdle, axIdle, sWIdle, sHIdle, def, STRIP_OVL);",
                     "drawStripBody(ctx, imgAtk, axAtk, sWAtk, sHAtk, def, STRIP_OVL);",
                     # 발 고정(h=0) · 몸통 굽힘 pow 곡선 · 지연 pow 곡선
                     "var plant = smooth01(0.04, 0.26, hc);",
                     "var bendD = fx.bend * Math.pow(hc, 1.55);",
                     "var lagD = fx.lag * Math.pow(hc, 1.35);",
                     "dxa[i] = plant * (lagD + bendD + recD) + ripple + plume;",
                     # 호흡 sin(t*2.1) · 머리/깃발 +0.9rad 지연 · 바람 리플
                     "Math.sin(t * 2.1 + ph)",
                     "Math.sin(t * 2.1 + ph + 0.9)",
                     "var wPlume = hc > 0.78 ? Math.pow((hc - 0.78) / 0.22, 1.5) : 0;",
                     # 체적 보존 스쿼시&스트레치
                     "var sq = fx.squash;", "var sxAll = sx * (1 + sq), syAll = sy / (1 + sq);",
                     # 피격 리코일 파동 (가슴 h≈0.62)
                     "if (fl > 0.45 && fx.lastFlash <= 0.45) {",
                     "recD = -rec * 0.15 * Math.sin(recAge * 34 - hc * 5.0) * env;",
                     # 속도 연동 발밑 먼지
                     "if (grounded && spd > 260 && now - fx.dustT > 85) {"):
            self.assertIn(must, page, must)
        # 기존 단일 drawImage 하드 렌더 제거
        self.assertNotIn("ctx.drawImage(img, -ax * sW, -sH, sW, sH);", page)
        self.assertNotIn("var useAtk = (p.atk || 0) >= 0.5 && !!SPRITE_IMG[atkKey];", page)

    # ── 03: poseBlend 상태 기계 · 하드 컷 제거 · 스윙 모션 스미어 ────────────────
    def test_v190_03_pose_blend_and_motion_smear(self):
        _c, page = self._page()
        for must in ("function ensureFx(rg)", "poseBlend: 0, atkOn: false",
                     "function stepFighterFx(rg, p, now, dtMs, dir, jumpPx, k, px, footY, sW, sH, gy)",
                     "var blend = imgAtk ? clamp(fx.poseBlend, 0, 1) : 0;",
                     "fx.blendFrom = fx.poseBlend; fx.blendT0 = now; fx.blendDur = 70; fx.blendKind = 'out';",
                     "fx.blendFrom = fx.poseBlend; fx.blendT0 = now; fx.blendDur = 190; fx.blendKind = 'sine';",
                     "var pre = (p.charge || 0) > 0.05 ? 0.18 * clamp((p.charge || 0) / 0.85, 0, 1) : 0;",
                     "function drawPoseSmear(ctx, rg, now, imgAtk, ax, sW, sH)",
                     "for (var s = 1; s <= 3; s++) {",
                     "var off = -dirK * s * (6 + 10 * kk);",
                     "ctx.createLinearGradient(-gw, 0, gw, 0);",
                     "if (blend > 0.02 && imgAtk) { drawPoseSmear(ctx, rg, now, imgAtk, axAtk, sWAtk, sHAtk); }",
                     # 잔상 궤적도 변형 뒤 스케일(sxAll/syAll) 기록
                     "rg.trail.push({ t: now, px: px, footY: footY, rot: rot, sx: sxAll, sy: syAll,"):
            self.assertIn(must, page, must)

    # ── 04: 전용 이징 곡선 · 선형('lin') 키프레임 0개 ────────────────────────────
    def test_v190_04_easing_curves_no_linear_keyframes(self):
        _c, page = self._page()
        for must in ("function easeOutExpo(u)", "function easeInCubic(u)",
                     "function easeOutBack(u)", "function easeInOutSine(u)",
                     "if (kind === 'expo') { return easeOutExpo(u); }",
                     "if (kind === 'inc') { return easeInCubic(u); }",
                     "if (kind === 'oback') { return easeOutBack(u); }",
                     "if (kind === 'sine') { return easeInOutSine(u); }",
                     # 실제 키프레임에 새 곡선이 쓰인다
                     ", 'expo'],", ", 'inc'],", ", 'oback'],", ", 'sine'],"):
            self.assertIn(must, page, must)
        # 선형 키프레임 완전 제거 (하드 로봇 보간 없음)
        self.assertNotIn(", 'lin']", page)
        self.assertNotIn(", 'lin']);", page)

    # ── 05: 인라인 JS esprima 구문 검증 ─────────────────────────────────────────
    def test_v190_05_inline_js_esprima_syntax_ok(self):
        try:
            import esprima
        except Exception as e:  # pragma: no cover
            self.skipTest("esprima 미설치: %s" % e)
        import re
        _c, page = self._page()
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
        parsed = 0
        for s in scripts:
            if not s.strip():
                continue
            esprima.parseScript(s)
            parsed += 1
        self.assertGreaterEqual(parsed, 1)

    # ── 06: v1.8.5 연출·백엔드 그대로 (기울기 클램프 · 초승달 · AI 대결 진행) ────
    def test_v190_06_previous_v185_and_backend_untouched(self):
        c, page = self._seed_client_and_page()
        for keep in ("var tiltSum = p.lean + p.tilt + p.rot;", "Math.min(tiltAbs, 0.32)",
                     "function drawCrescent", "function crescentPath", "addZoom(0.060", "addZoom(0.062",
                     "function drawGhosts", "function drawCueAura", "function rigScript",
                     "function playDuelEvent", "pvpApply", "drawFighterSprite"):
            self.assertIn(keep, page, keep)
        # 백엔드 대결 시작·수 선택 이벤트 정상
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        csrf = st["csrf"]
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        du = d["state"]["duel"]
        for side in ("left", "right"):
            f = du["fighters"][side]
            for k in ("sprite_key", "sprite_ax", "sprite_atk_key", "sprite_atk_ax", "sprite_atk_scale"):
                self.assertIn(k, f)
            self.assertTrue(f["sprite_atk_key"].endswith("_atk"))
        mv = c.post(self.ARENA + "/duel/move", json={"move": "강격", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(mv["ok"])
        self.assertIn("event", mv)
        self.assertIn("clash_type", mv["event"])

    def _seed_client_and_page(self):
        n1, pw1 = self._seed()
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        return c, page

    # ── 07: '연습 수련' 명칭 개편 — 사용자에게 보이는 'AI 수련' 0 · 내부 키/필드는 그대로 ──
    def test_v190_07_practice_training_wording(self):
        uid = "v190-word"
        self.post("내정보", uid)
        self.post("군령 pw-1900", uid)
        t_hub = self.all_text(self.post("천하비무", uid))
        self.assertIn("연습 수련", t_hub)
        self.assertNotIn("AI 수련", t_hub)
        c = samguk.app.test_client()
        c.post(self.ARENA + "/login", data={"name": self.get_player(uid)["name"], "password": "pw-1900"}, headers=BASE_HEADERS)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("연습 수련", page)
        self.assertIn("🪵 연습 수련 상대", page)
        self.assertIn("🪵 연습 수련 <b>", page)
        self.assertNotIn("AI 수련", page)
        self.assertNotIn("🤖", page)
        # 내부 API/저장 키는 그대로 — 기존 세이브·한도 로직 무손상
        for keep in ("duel_ai_remaining", "duel_ai_limit", "tierList"):
            self.assertIn(keep, page, keep)
        p0 = self.get_player(uid)
        self.assertIn("duel_ai_daily_count", p0)
        self.assertIn("duel_ai_daily_date", p0)

    # ── 08: 세 페이지의 색감·분위기가 완전히 다르다 (양피지 / 비취·금화 / 흑요석·화염) ──
    def test_v190_08_distinct_page_themes(self):
        # ① /지도 — 따뜻한 양피지 고지도 + 먹 + 주홍 인장
        mp = self.client.get("/지도", headers=BASE_HEADERS).get_data(as_text=True)
        for tok in ("#f3ead8", "#e6d5b8", "#5e4630", "#2c2015", "#a83226", "#9e762c",
                    "#246b45", "#254b82", "#b33627", "Batang", "양피지"):
            self.assertIn(tok, mp, tok)
        self.assertNotIn("#0b1020", mp)
        self.assertNotIn("color-scheme: dark", mp)
        self.assertIn('href="/거래소"', mp)
        self.assertIn('href="/전장"', mp)
        # ② /거래소(입장) — 깊은 청자 옥빛 + 금화 + 주홍 가격표
        c = samguk.app.test_client()
        lg = c.get("/%EA%B1%B0%EB%9E%98%EC%86%8C", headers=BASE_HEADERS).get_data(as_text=True)
        for tok in ("#0e1f1c", "#162d29", "#18312d", "#2e5c52", "#f6efe2", "#e8b948", "#d85a4a", "비취"):
            self.assertIn(tok, lg, tok)
        self.assertNotIn("#0b1020", lg)
        self.assertNotIn("#111a33", lg)
        # ③ /전장 — 흑요석 + 화염 주홍 + 벼림 놋쇠
        n1, pw1 = self._seed(uid="v190-theme", name="관운장", pw="pw-1900")
        c2 = samguk.app.test_client()
        c2.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        ar = c2.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        for tok in ("#0b0708", "#1a0d0f", "#e0412d", "#f4b242", "#98b4c9", "rgba(22,12,14,.86)", "흑요석"):
            self.assertIn(tok, ar, tok)
        self.assertIn("rgba(22,12,14,.86)", ar)
        # ④ 거래소 로그인 후 화면도 같은 비취 테마
        c3 = samguk.app.test_client()
        c3.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        dash = c3.get("/%EA%B1%B0%EB%9E%98%EC%86%8C", headers=BASE_HEADERS).get_data(as_text=True)
        for tok in ("#0e1f1c", "#18312d", "#2e5c52", "#e8b948", "비취 상단 저잣거리"):
            self.assertIn(tok, dash, tok)
        self.assertIn('href="/전장"', dash)


class TestV190GeneralBalance(SamgukTestCase):
    """[v1.9.0] 장군 등급 능력치 대폭 상향 — '2티어 20강보다 더 쎄게'.
    · GENERAL_GRADE_INFO: 천하무쌍 5000/3900/1100/390 · 일품 명장 3000/3100/860/310
      · 절세 맹장 2000/2600/720/260 · 선봉 무장 1200/2200/620/220 (power/hp/atk/def)
    · general_matchup_bonus: 전투력 차이 비율 ×30 · 상한 ±15.0%p
    · 가장 낮은 선봉 무장 Lv.1 +0돌도 2티어 +20강 검 기여(atk 580/def 203/hp 986)·무명 도객 2T20(atk 615/def 218/hp 1,686)을 능가
    · 무명 도객(대표 장군 없음)은 종전 그대로 — 기존 유저 전투력 100% 보존
    """

    def test_v190_balance_01_grade_info_exact(self):
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["power"], 5000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["hp"], 3900)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["atk"], 1100)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["def"], 390)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["power"], 3000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["hp"], 3100)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["atk"], 860)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["def"], 310)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["power"], 2000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["hp"], 2600)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["atk"], 720)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["def"], 260)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["power"], 1200)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["hp"], 2200)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["atk"], 620)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["def"], 220)
        # 색·아이콘·배수 상수 보존
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["color"], "#fbbf24")
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["icon"], "👑")
        self.assertEqual(samguk.GENERAL_LEVEL_BONUS, 0.05)
        self.assertEqual(samguk.GENERAL_STAR_BONUS, 0.12)
        self.assertEqual(samguk.GENERAL_RESONANCE_MULT, 1.15)
        self.assertEqual(samguk.GENERAL_RESONANCE_CRIT, 10.0)
        self.assertEqual(len(samguk.GENERALS), 22)

    def test_v190_balance_02_cheonha_power_and_troop_equiv(self):
        base = {"name": "여포", "troops": 0, "enhance_level": 0, "tier": 1, "weapon": "태양삼첨도",
                "territories": {}, "generals": {"여포": {"stars": 0, "level": 1, "xp": 0}}, "active_general": "여포"}
        self.assertFalse(samguk.weapon_resonates(base, "여포"))
        self.assertEqual(samguk.general_power_bonus(base), 5000, "천하무쌍 Lv.1 +0돌 = 5000")
        self.assertEqual(samguk.general_troop_equiv(base), 500, "+500명 체감")
        # 장군이 없으면 종전 그대로 0
        none = dict(base, generals={}, active_general="")
        self.assertEqual(samguk.general_power_bonus(none), 0)
        self.assertEqual(samguk.general_troop_equiv(none), 0)

    def test_v190_balance_03_lowest_grade_beats_2t20_sword_and_nameless(self):
        sword = samguk.duel_sword_contribution({"tier": 2, "enhance_level": 20})
        self.assertEqual(sword, {"atk": 580.0, "def": 203.0, "hp": 986, "crit": 14.0, "tier": 2, "enhance": 20})
        # 가장 낮은 등급 선봉 무장 Lv.1 +0돌 기본 능력치만으로도 2티어 +20강 검 기여를 웃돈다
        low = samguk.GENERAL_GRADE_INFO["선봉 무장"]
        self.assertGreater(low["atk"], sword["atk"], "선봉 무장 Lv.1 atk 620 > 2T20 검 580")
        self.assertGreater(low["def"], sword["def"], "선봉 무장 Lv.1 def 220 > 2T20 검 203")
        self.assertGreater(low["hp"], sword["hp"], "선봉 무장 Lv.1 hp 2200 > 2T20 검 986")
        # calc_power 기준 검 보너스(2T20 = 20×25 = 500)도 선봉 무장(1200)이 앞선다
        sword_only = {"troops": 0, "enhance_level": 20, "tier": 2, "weapon": "청룡신월도",
                      "territories": {}, "generals": {}, "active_general": ""}
        self.assertEqual(samguk.calc_power(sword_only), 20 * 25)
        low_p = dict(sword_only, enhance_level=0, tier=1, generals={"조인": {"stars": 0, "level": 1, "xp": 0}},
                     active_general="조인")
        self.assertGreater(samguk.general_power_bonus(low_p), 20 * 25)
        self.assertEqual(samguk.general_power_bonus(low_p), 1200)
        # 천하비무 실전 능력치 — 선봉 무장 Lv.1 +0돌(검 +0)도 무명 도객 2티어 +20강을 atk·def·hp 모두 능가
        nameless = samguk.duel_player_stats({"name": "무명", "troops": 0, "enhance_level": 20, "tier": 2,
                                             "weapon": "청룡신월도", "territories": {}, "generals": {},
                                             "active_general": ""})
        self.assertEqual((nameless["atk"], nameless["def"], nameless["hp"]), (615.0, 218.0, 1686))
        gen = samguk.duel_player_stats({"name": "조인", "troops": 0, "enhance_level": 0, "tier": 1,
                                        "weapon": "청룡언월도", "territories": {},
                                        "generals": {"조인": {"stars": 0, "level": 1, "xp": 0}},
                                        "active_general": "조인"})
        self.assertGreater(gen["atk"], nameless["atk"])
        self.assertGreater(gen["def"], nameless["def"])
        self.assertGreater(gen["hp"], nameless["hp"])
        self.assertEqual(gen["atk"], 660.0, "선봉 무장 atk 620 + 1티어 +0강 검 40")
        self.assertGreater(gen["hp"], 2200)

    def test_v190_balance_04_matchup_bonus_cap_15(self):
        def mk(gname, weapon):
            return {"name": "t", "troops": 0, "enhance_level": 0, "tier": 1, "weapon": weapon,
                    "territories": {}, "generals": {gname: {"stars": 0, "level": 1, "xp": 0}},
                    "active_general": gname}
        lubu = mk("여포", "태양삼첨도")   # 천하무쌍 5000 · 지휘 fx 없음
        zy = mk("조운", "태양삼첨도")     # 일품 명장 3000 · 지휘 fx 없음
        none = {"name": "무명", "troops": 0, "enhance_level": 0, "tier": 1, "weapon": "태양삼첨도",
                "territories": {}, "generals": {}, "active_general": ""}
        self.assertFalse(samguk.weapon_resonates(lubu, "여포"))
        self.assertFalse(samguk.weapon_resonates(zy, "조운"))
        # (5000-3000)/8000 × 30 = 7.5
        self.assertEqual(samguk.general_matchup_bonus(lubu, zy, "contest"), 7.5)
        self.assertEqual(samguk.general_matchup_bonus(zy, lubu, "contest"), -7.5)
        # 상한 ±15.0 클램프 (5000 vs 0 → +30 → 15.0 / -30 → -15.0)
        self.assertEqual(samguk.general_matchup_bonus(lubu, none, "contest"), 15.0)
        self.assertEqual(samguk.general_matchup_bonus(none, lubu, "contest"), -15.0)
        self.assertEqual(samguk.general_matchup_bonus(lubu, none, "war"), 15.0)
        # 양측 모두 대표 장군 없으면 0.0 — 무명 도객 규칙 100% 보존
        self.assertEqual(samguk.general_matchup_bonus(none, none, "contest"), 0.0)
        self.assertEqual(samguk.general_matchup_bonus(none, none, "war"), 0.0)


# ══════════════════════════════════════════════════════════════════════════════
class TestV191BossTicketCap(SamgukTestCase):
    """[v1.9.1] 연습 수련 여포 보스 파괴방지권 하루 최대 3장 상한.
    · DUEL_AI_DAILY_TICKET_CAP = 3 (KST 자정 리셋) · duel_boss_tickets_today 로 오늘 획득 수 추적
    · 첫 여포 격파 1장 확정 + 이후 35% 추가, 3장에 도달하면 더 이상 지급하지 않는다
    · v1.9.0 세이브 호환: duel_boss_ticket_date == today 인데 duel_boss_tickets_today 가 없거나 0이면 1로 간주
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 13, 0, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _new_player(self, uid, name="관운장"):
        self.post("내정보", uid)
        self._set(uid, name=name)
        def _g(db):
            p = db[uid]
            p.setdefault("generals", {})["여포"] = {"stars": 0, "level": 5, "xp": 0}
            p["active_general"] = "여포"
        self.edit_db(_g)
        return uid

    def _win_lubu(self, uid, rng_v=0.5):
        """여포전 확정 승리 — 적 체력 1 · 예고 '속격' → '방비' 반격으로 마무리. (event 반환)"""
        self._set(uid, duel_date=samguk.kst_date_str(self.now), duel_count=0,
                  duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, _ = samguk.start_duel(db, p, uid, self.now, tier_key="여포")
            self.assertTrue(ok)
            s = p["duel_session"]
            s["enemy_hp"] = 1
            s["enemy_intent"] = "속격"
            s["enemy_stats"]["atk"] = 1
            s["enemy_stats"]["def"] = 1
            s["enemy_stats"]["enhance"] = 0
            s["enemy_stats"]["weapon_skill"] = {}
            samguk.save_db(db)
        self.rng(rng_v)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, ev = samguk.duel_round(p, "방비", self.now)
            samguk.save_db(db)
        self.assertTrue(ok, ev)
        self.assertTrue(ev["finished"] and ev["result"] == "win", ev.get("log_lines"))
        return ev

    # ── 01: 버전 · 상수 · 기존 여포 스탯 보존 ─────────────────────────────────
    def test_v191_01_version_constant_and_boss_stats_untouched(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))
        self.assertEqual(samguk.DUEL_AI_DAILY_TICKET_CAP, 3)
        cfg = samguk.DUEL_AI_TIERS["여포"]
        self.assertEqual(cfg["hp"], 2400)
        self.assertEqual(cfg["atk"], 150)
        self.assertEqual(cfg["def"], 75)
        self.assertEqual(cfg["sword"], 20)
        self.assertEqual(cfg["win_gold"], 12_000_000)
        self.assertEqual(cfg["win_xp"], 200)
        self.assertEqual(cfg["win_iron"], 3)
        self.assertEqual(cfg["win_ticket"], 1)
        self.assertEqual(cfg["boss_ticket_rate"], 35.0)
        self.assertEqual(samguk.DUEL_AI_DAILY_LIMIT, 20)

    # ── 02: [v2.10.0] 천하비무 보상 OFF — 여포 연승에도 파괴방지권 0 · 카운터 증가 없음 ──
    def test_v191_02_first_guaranteed_then_cap_three(self):
        uid = self._new_player("cap-a")
        base = self.get_player(uid)["protect_tickets"]
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        for rng_v in (0.99, 0.10, 0.0, 0.0, 0.0):
            ev = self._win_lubu(uid, rng_v)
            p = self.get_player(uid)
            self.assertEqual(ev["reward"]["tickets"], 0, "[v2.10.0] 여포 파방 보상 OFF")
            self.assertEqual(ev["reward"]["gold"], 0, "[v2.10.0] 여포 골드 보상 OFF")
            self.assertEqual(ev["reward"].get("food", 0), 0, "[v2.10.0] 여포 군량 보상 OFF")
            self.assertEqual(ev["reward"]["ticket_note"], "", "파방 획득 안내 없음")
            self.assertEqual(p["protect_tickets"], base, "파괴방지권 수 불변")
            self.assertEqual(p["duel_boss_tickets_today"], 0, "duel_boss_tickets_today 증가 없음")

    # ── 03: [v2.10.0] rng 값과 무관하게 여포 승리 보상 0 (경계값 포함) ──────────
    def test_v191_03_miss_keeps_count_and_rate_boundary(self):
        uid = self._new_player("cap-b")
        base = self.get_player(uid)["protect_tickets"]
        for rng_v in (0.99, 0.90, 0.3499, 0.35, 0.0, 0.0):
            ev = self._win_lubu(uid, rng_v)
            p = self.get_player(uid)
            self.assertEqual(ev["reward"]["tickets"], 0, f"rng {rng_v} 에서도 보상 0")
            self.assertEqual(p["protect_tickets"], base)
            self.assertEqual(p["duel_boss_tickets_today"], 0)
            self.assertEqual(p["duel_boss_ticket_date"], "", "여포 파방 날짜 기록 없음")

    # ── 04: [v2.10.0] 다음 KST 날짜에도 여포 보상 0 유지 (파방 카운터 0) ────────
    def test_v191_04_next_kst_day_reset(self):
        uid = self._new_player("cap-c")
        base = self.get_player(uid)["protect_tickets"]
        for _ in range(4):
            ev = self._win_lubu(uid, 0.0)
            self.assertEqual(ev["reward"]["tickets"], 0)
        self.assertEqual(self.get_player(uid)["duel_boss_tickets_today"], 0)
        self.assertEqual(self.get_player(uid)["protect_tickets"], base)
        # KST 자정 직후로 이동 — 2027-01-02 00:00:05 — 새 날에도 여전히 보상 0
        self.now = self.ts(2027, 1, 2, 0, 0, 5)
        samguk.now_ts = lambda: self.now
        ev = self._win_lubu(uid, 0.99)
        p = self.get_player(uid)
        self.assertEqual(ev["reward"]["tickets"], 0)
        self.assertEqual(p["protect_tickets"], base)
        self.assertEqual(p["duel_boss_tickets_today"], 0)
        self.assertEqual(p["duel_boss_ticket_date"], "")

    # ── 05: 구세이브 호환 헬퍼(_duel_boss_tickets_today) 보존 · 보상은 OFF ─────
    def test_v191_05_backward_compat_legacy_save_counts_as_one(self):
        uid = self._new_player("cap-legacy")
        today = samguk.kst_date_str(self.now)
        base = self.get_player(uid)["protect_tickets"]

        # v1.9.0식 세이브: date == today · duel_boss_tickets_today 필드 자체가 없음
        def _legacy(db):
            db[uid]["duel_boss_ticket_date"] = today
            db[uid].pop("duel_boss_tickets_today", None)
        self.edit_db(_legacy)
        p = self.get_player(uid)
        self.assertNotIn("duel_boss_tickets_today", p)
        self.assertEqual(samguk._duel_boss_tickets_today(p, today), 1, "필드 없음 → 1로 간주")
        pn = samguk.normalize_player(dict(p), self.now)
        self.assertEqual(pn["duel_boss_tickets_today"], 0)
        self.assertEqual(samguk._duel_boss_tickets_today(pn, today), 1)
        self.assertEqual(samguk._duel_boss_tickets_today(p, "2027-01-02"), 0)
        # [v2.10.0] 보상 OFF — 여포 승리로 파괴방지권이 더해지지 않는다
        ev = self._win_lubu(uid, 0.10)
        p = self.get_player(uid)
        self.assertEqual(ev["reward"]["tickets"], 0)
        self.assertEqual(p["protect_tickets"], base)
        self.assertEqual(p["duel_boss_tickets_today"], 0, "[v2.10.0] 여포 승리로 카운터가 늘지 않는다")

    # ── 06: [v2.10.0] UI 문구 · /전장/state — '여포 파방' 문구 제거 · 보상 없음 표시 ──
    def test_v191_06_ui_texts_and_arena_state(self):
        uid = self._new_player("cap-ui", name="관운장")
        self.post("군령 pw-1910", uid)
        # 카카오 허브 문구 — 연습 수련 줄에 '보상 없음 (업데이트 준비 중)', 옛 '여포 파방' 문구 0
        t_hub = self.all_text(self.post("천하비무", uid))
        self.assertIn("보상 없음 (업데이트 준비 중)", t_hub)
        self.assertIn("천하비무 여포", t_hub)
        self.assertNotIn("하루 최대 3장", t_hub)
        self.assertNotIn("파방(첫 승)", t_hub)
        # 방지권 안내 문구 — '여포 파방' 정리 · '파방제작'·주간 결산 안내로
        t_ticket = self.all_text(self.post("방지권", uid))
        self.assertIn("파괴방지권", t_ticket)
        self.assertIn("파방제작", t_ticket)
        self.assertNotIn("여포", t_ticket)
        self.assertNotIn("하루 최대 3장", t_ticket)

        # /전장 페이지 — 보상 없음 분기 + 버전
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": "관운장", "password": "pw-1910"}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("duel_rewards_enabled === false", page)
        self.assertIn("duel_no_reward_text", page)
        self.assertIn("삼국의 서막 v2.10.1", page)
        # /전장/state — 보상 OFF 플래그 노출 · 카운터 필드 호환 유지
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        self.assertIs(st["state"]["duel_rewards_enabled"], False)
        self.assertEqual(st["state"]["duel_no_reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertEqual(st["state"]["me"]["boss_tickets_today"], 0)
        self.assertEqual(st["state"]["me"]["boss_ticket_cap"], 3)
        lv = [t for t in st["state"]["tiers"] if t["key"] == "여포"][0]
        self.assertEqual(lv["boss_ticket_cap"], 3)
        self.assertEqual(lv["boss_ticket_rate"], 35.0)
        self.assertEqual(lv["win_ticket"], 1)

        # 결과 카드 — 연습 수련 승리에도 '보상 없음 (업데이트 준비 중)' 표시 · 파방 미획득 문구 0
        self.assertIn("ROUND 1", self.all_text(self.post("천하비무 여포", uid)))
        self.edit_db(lambda db: db[uid]["duel_session"].update({"enemy_hp": 1, "enemy_intent": "속격"}))
        self.rng(0.0)
        t_res = self.all_text(self.post("방비", uid))
        self.assertIn("보상 없음 (업데이트 준비 중)", t_res)
        self.assertNotIn("파괴방지권 미획득", t_res)
        self.assertNotIn("파괴방지권 +", t_res)
        self.assertEqual(self.get_player(uid)["duel_boss_tickets_today"], 0)
        self.assertEqual(self.get_player(uid)["protect_tickets"], 0)
        # state 에도 카운터 0 유지
        st2 = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertEqual(st2["state"]["me"]["boss_tickets_today"], 0)


class TestV200SkillVfx(SamgukTestCase):
    """[v2.0.0] 스킬별 고유 연출(Signature VFX) + 칼날 스윕 리본 + 스킬 안무 이동 + 무대 퀄리티.
    · 다섯 무기 스킬(청룡 파천참·흑사 연환돌·화극 파쇄격·뇌정 반격파·태양 삼연광)이
      완전히 다른 코러그래피로 렌더된다 (playSkillVfx 디스패처 + drawSig* 핸들러 5종)
    · 장군 필살기 오버레이(천하무쌍격·단기구주·적벽화검·청룡언월참) + 등급 오라
    · 각 스킬이 캐릭터를 실제로 무대 너머까지 이동시킨다 (choreoSkill/choreoUlt · freeXUntil · _zFrontUntil)
    · 무기 원소 색 칼날 스윕 리본(addSweep/drawSweep) + 화이트 핫 선단 + 임팩트 스타버스트 + 클랜그 스파크
    · 수동 이동 조작(후퇴/전진/도약 바, 방향키)은 넣지 않는다
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 13, 30, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    def _seed(self, uid="u1", name="관운장", pw="pw-2000", faction="촉(蜀)", weapon="청룡신월도",
              tier=2, enh=15, general="관우", stars=2, level=8):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = faction
            p["weapon"] = weapon
            p["tier"] = tier
            p["enhance_level"] = enh
            p["generals"] = ({general: {"stars": stars, "level": level, "xp": 0}} if general else {})
            p["active_general"] = general or ""
        self.edit_db(_mut)
        return name, pw

    def _client_and_page(self, **kw):
        n1, pw1 = self._seed(**kw)
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": n1, "password": pw1}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        return c, page

    # ── 01: 버전 2.0.0 · /health ────────────────────────────────────────────────
    def test_v200_01_version_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))
        self.assertIn("players", h)

    # ── 02: 다섯 무기 스킬 고유 연출 핸들러 + 디스패처 ─────────────────────────
    def test_v200_02_five_signature_weapon_skill_vfx(self):
        _c, page = self._client_and_page()
        for must in ("v2.0.0", "function playSkillVfx(skillName, fxType, attacker, defender, ctx)",
                     "function drawSigVfx(ctx, w, h, s, now)", "function drawV200Effects(ctx, w, h, now)",
                     "drawV200Effects(ctx, w, h, now);",
                     # 무기 → 스킬 → 연출 타입 매핑 (다섯 스킬 전부)
                     "SKILL_OF_WEAPON = { '청룡언월도': '청룡 파천참', '장팔사모': '흑사 연환돌', '방천화극': '화극 파쇄격', '철척사모': '뇌정 반격파', '삼첨도': '태양 삼연광' }",
                     "SKILL_FX_TYPE = { '청룡 파천참': 'dragon', '흑사 연환돌': 'serpent', '화극 파쇄격': 'meteor', '뇌정 반격파': 'thunder', '태양 삼연광': 'solar' }",
                     "SKILL_PAL = {",
                     "'청룡 파천참': { main: '#10b981', hi: '#6ee7b7', lite: '#ecfdf5', glow: '#34d399', acc: '#22d3ee' }",
                     "'흑사 연환돌': { main: '#6d28d9', hi: '#a78bfa', lite: '#ede9fe', glow: '#8b5cf6', acc: '#cbd5e1' }",
                     "'화극 파쇄격': { main: '#f97316', hi: '#fb923c', lite: '#fff7ed', glow: '#ef4444', acc: '#fde047' }",
                     "'뇌정 반격파': { main: '#22d3ee', hi: '#fde047', lite: '#f0fdff', glow: '#38bdf8', acc: '#facc15' }",
                     "'태양 삼연광': { main: '#fbbf24', hi: '#fde68a', lite: '#fffbeb', glow: '#f59e0b', acc: '#fff7d6' }",
                     "function skillPal(name)", "function skillFxType(name)", "function weaponSkillOf(side)",
                     # [v2.1.0] 유화풍 VFX 오버레이 스프라이트 — 8종 목록 + screen 합성 + preload/back/front 패스
                     "var VFX_SPRITE_LIST = ['dragon_wave', 'serpent_thrust', 'meteor_impact', 'thunder_bolt', 'solar_rays', 'lubu_moon_slash', 'fire_wall', 'silver_whirlwind',",
                     "    'heavy_cleave', 'quick_flurry', 'guard_parry', 'clash_burst', 'crit_flash', 'guanyu_crescent', 'zhangfei_roar', 'caocao_dominion'];",
                     "im.src = '/img/vfx/' + k + '.webp';", "function preloadVfxSprites()", "ensureVfx(VFX_SPRITE_LIST[i]);",
                     "function drawVfxSprite(ctx, s, now, cfg, pass)", "globalCompositeOperation = 'screen';",
                     "function drawVfxAccents(ctx, s, now)", "function drawV200Back(ctx, w, h, now)",
                     "var SIG_LAYER = 'front';", "var SIG_SPRITE = {",
                     "dragon: { key: 'dragon_wave', layer: 'back', alpha: 0.90", "serpent: { key: 'serpent_thrust', layer: 'front', alpha: 0.84",
                     "meteor: { key: 'meteor_impact', layer: 'front', alpha: 0.86", "thunder: { key: 'thunder_bolt', layer: 'front', alpha: 0.84",
                     "solar: { key: 'solar_rays', layer: 'front', alpha: 0.78", "ult_lubu: { key: 'lubu_moon_slash', layer: 'back', alpha: 0.90",
                     "ult_zhaoyun: { key: 'silver_whirlwind', layer: 'back', alpha: 0.86", "ult_zhouyu: { key: 'fire_wall', layer: 'back', alpha: 0.90",
                     "ult_guanyu: { key: 'guanyu_crescent', layer: 'back', alpha: 0.88", "ult_halo: { key: '', layer: 'back' }",
                     # 스프라이트 미로드 시 폴백 — 얇고 절제된 캔버스 광채
                     "function drawSigDragon(ctx, s, now)", "for (var f = 0; f < 2; f++) {",
                     "var y = cy + sgn * sH * (0.20 * Math.sin(Math.PI * q) + 0.04 * Math.sin(q * 9 - el * 0.006));",
                     "function drawSigSerpent(ctx, s, now)", "var offs = [-0.15, 0.10, -0.03];",
                     "var pi = (el - i * 150) / 330;",
                     "ctx.strokeStyle = pal.hi; ctx.shadowBlur = 0; ctx.globalAlpha = fade * 0.85; ctx.lineWidth = 1.4;",
                     "function drawSigMeteor(ctx, s, now)", "var gy = s.gy, impact = s.impactMs || 300;",
                     "var lg = ctx.createLinearGradient(gx0, gy0, hpx, hpy);",
                     "ctx.globalAlpha = (1 - bp) * 0.5; ctx.strokeStyle = '#fdba74'; ctx.lineWidth = 2.2;",
                     "function drawSigThunder(ctx, s, now)", "var strokeThin = function (arr, lw, col, alpha, blur)",
                     "strokeThin(pts, 0.8, '#ffffff', 0.95 * env, 2);",
                     "ctx.beginPath(); ctx.ellipse(dx, gy + 1, rr, rr * 0.3, 0, 0, 6.283); ctx.stroke();",
                     "function drawSigSolar(ctx, s, now)", "var angles = [-0.62, 0.56, -0.06];",
                     "beamRibbon(ctx, px0, py0, nx2, ny2, sH * 0.005, Math.max(qT, qH - 0.5), qH, 0.75); ctx.fill();"):
            self.assertIn(must, page, must)
        # 다섯 종류가 drawSigVfx 에서 서로 다른 핸들러로 분기된다
        for k in ("if (s.kind === 'dragon')", "else if (s.kind === 'serpent')", "else if (s.kind === 'meteor')",
                  "else if (s.kind === 'thunder')", "else if (s.kind === 'solar')"):
            self.assertIn(k, page, k)

    # ── 03: 장군 필살기 오버레이(여포·조운·주유·관우) ───────────────────────────
    def test_v200_03_general_ultimate_overlays(self):
        _c, page = self._client_and_page()
        for must in ("ULT_SKILL_BY_GEN = { '여포': '천하무쌍격', '조운': '단기구주', '주유': '적벽화검', '관우': '청룡언월참', '장비': '장팔의 포효', '조조': '난세의 간웅' }",
                     "ULT_KIND_BY_SKILL = { '천하무쌍격': 'ult_lubu', '단기구주': 'ult_zhaoyun', '적벽화검': 'ult_zhouyu', '청룡언월참': 'ult_guanyu', '장팔의 포효': 'ult_zhangfei', '난세의 간웅': 'ult_caocao' }",
                     "function playUltVfx(side, banner, opt)",
                     "'천하무쌍격': { main: '#b45309', hi: '#fbbf24', lite: '#fef3c7', glow: '#dc2626', acc: '#fde047' }",
                     "'단기구주': { main: '#93c5fd', hi: '#e2e8f0', lite: '#ffffff', glow: '#60a5fa', acc: '#bae6fd' }",
                     "'적벽화검': { main: '#ef4444', hi: '#fb923c', lite: '#fff1d0', glow: '#f97316', acc: '#fde047' }",
                     "'청룡언월참': { main: '#10b981', hi: '#6ee7b7', lite: '#ecfdf5', glow: '#34d399', acc: '#a7f3d0' }",
                     # 여포 천하무쌍격 — 핏빛 보름달 + X 참격(유화 스프라이트 + 얇은 폴백)
                     "function drawUltLubu(ctx, s, now)", "var angs = [0.72, -0.72];",
                     "mg.addColorStop(0, 'rgba(127,29,29,'", "beamRibbon(ctx, p0x, p0y, p1x, p1y, sH * 0.020, qT, qH, 0.7); ctx.fill();",
                     # 조운 단기구주 — 은빛 회오리 + 3연속 관통 창기류
                     "function drawUltZhaoyun(ctx, s, now)", "for (var d2 = 0; d2 < 3; d2++) {",
                     "var ang2 = (d2 % 2 === 0 ? -0.30 : 0.26) * s.dir + (d2 === 2 ? 0.05 : 0);",
                     "var ang = q * 9.5 + el * 0.018 + j * (Math.PI * 2 / 4);",
                     # 주유 적벽화검 — 적군 진영 뒤 불길 장벽 + 떠오르는 재·불티
                     "function drawUltZhouyu(ctx, s, now)", "var cx = s.dx - s.dir * sH * 0.20;",
                     "var nT = 9, wallW = sH * 1.0;", "g2.addColorStop(0.8, 'rgba(249,115,22,' + (0.44 * env).toFixed(3) + ')');",
                     # 관우 청룡언월참 — 청록 초승달 용아크(유화 dragon_wave + 얇은 폴백)
                     "function drawUltGuanyu(ctx, s, now)", "var cx = s.dx - s.dir * sH * 0.78, cy = s.dy;",
                     "if (crescentPath(ctx, R, a0, a1, uT, uH, thick)) { ctx.globalAlpha = fade * 0.66; ctx.fillStyle = pal.main; ctx.fill(); }",
                     # 그 외 장군 — 등급 색 오라 링
                     "function drawUltHalo(ctx, s, now)", "GRADE_AURA[rg.meta.general_grade || '']",
                     "if (s.kind === 'ult_lubu') { drawUltLubu(ctx, s, now); }",
                     "else if (s.kind === 'ult_zhaoyun') { drawUltZhaoyun(ctx, s, now); }",
                     "else if (s.kind === 'ult_zhouyu') { drawUltZhouyu(ctx, s, now); }",
                     "else if (s.kind === 'ult_guanyu') { drawUltGuanyu(ctx, s, now); }",
                     "else if (s.kind === 'ult_halo') { drawUltHalo(ctx, s, now); }"):
            self.assertIn(must, page, must)

    # ── 04: 스킬마다 캐릭터가 실제로 무대를 가로질러 이동한다 (안무 트래버설) ──────
    def test_v200_04_skill_choreography_traversal(self):
        _c, page = self._client_and_page()
        for must in ("function choreoSkill(side, type, opt)", "function choreoUlt(side, kind, opt)",
                     "function choreoZFront(side, until)",
                     "rg.freeXUntil = now + dur + 70;", "rg._zFrontUntil",
                     "if (!opt.noMove) { choreoSkill(att, type, opt); }", "if (!opt.noMove) { choreoUlt(att, kind, opt); }",
                     "var fxFreeX = rg.freeXUntil && rg.freeXUntil > now;",
                     "var padX = fxFreeX ? 10 : maxW * 0.28;",
                     "var lFirst = RIG.L.px <= RIG.R.px;",
                     "var lFrontZ = (RIG.L._zFrontUntil || 0) > t, rFrontZ = (RIG.R._zFrontUntil || 0) > t;",
                     # [v2.1.0] 한 걸음 전진 → 낮은 자세로 휘두름 → 제자리 복귀 (절제된 무게중심 이동)
                     "} else if (type === 'dragon') {", "x: mir(0.30), jump: 0, crouch: 0.34, lean: -0.08, rot: -0.03, charge: 0.5, aura: 0.5, ghost: 0, atk: 0, scale: 1 }",
                     "x: mir(0.335), jump: 3, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.25, aura: 0.6, ghost: 0.3, atk: 1, scale: 1.04",
                     "} else if (type === 'serpent') {", "x: mir(0.345), jump: 2, crouch: 0.16, lean: 0.13, rot: 0.06, charge: 0.25, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05",
                     "x: mir(0.375), jump: 3, crouch: 0.14, lean: 0.13, rot: 0.05, ghost: 0.4, atk: 1, scale: 1.06",
                     "} else if (type === 'meteor') {", "x: mir(0.32), jump: 10, crouch: 0.12, lean: 0.06, rot: 0.03, charge: 0.85, aura: 0.7, ghost: 0.15, atk: 1, scale: 1.05",
                     "x: mir(0.35), jump: 0, crouch: 0.52, lean: 0.12, rot: 0.08, charge: 0, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05",
                     "} else if (type === 'thunder') {", "x: mir(0.335), jump: 2, crouch: 0.20, lean: 0.13, rot: 0.06, charge: 0.3, aura: 0.7, ghost: 0.3, atk: 1, scale: 1.04",
                     "} else if (type === 'solar') {", "x: mir(0.335), jump: 2, crouch: 0.18, lean: 0.12, rot: 0.05, charge: 0.25, aura: 0.6, ghost: 0.3, atk: 1, scale: 1.04",
                     "x: mir(0.36), jump: 0, crouch: 0.28, lean: 0.12, rot: 0.05, charge: 0, aura: 0.55, ghost: 0.25, atk: 1",
                     "if (opt.clash) {", "x: mir(0.385), jump: 4, crouch: 0.16, lean: 0.13, rot: 0.06, charge: 0.30, aura: 0.6, ghost: 0.35, atk: 1, scale: 1.05",
                     "if (kind === 'ult_lubu') {", "x: mir(0.32), jump: 12, crouch: 0.10, lean: 0.05, rot: 0.03, charge: 1, aura: 0.85, ghost: 0.2, atk: 1, scale: 1.05",
                     "x: mir(0.35), jump: 0, crouch: 0.50, lean: 0.12, rot: 0.08, charge: 0, aura: 0.7, ghost: 0.35, atk: 1, scale: 1.04",
                     "} else if (kind === 'ult_zhaoyun') {", "x: mir(0.36), jump: 3, crouch: 0.16, lean: 0.14, rot: 0.06, charge: 0.25, aura: 0.8, ghost: 0.4, atk: 1, scale: 1.05",
                     "} else if (kind === 'ult_zhouyu') {", "x: mir(0.27), jump: 2, crouch: 0.12, lean: -0.10, rot: -0.05, charge: 0.45, aura: 0.7, ghost: 0.3, atk: 0",
                     "} else if (kind === 'ult_guanyu') {", "x: mir(0.35), jump: 3, crouch: 0.18, lean: 0.13, rot: 0.06, charge: 0.4, aura: 0.75, ghost: 0.3, atk: 1, scale: 1.05",
                     # 모든 안무는 홈으로 복귀한다
                     "[980, { x: home, jump: 0, crouch: 0.08", "[1070, { x: home, jump: 0, crouch: 0.08",
                     "[1120, { x: home, jump: 0, crouch: 0.08", "[840, { x: home, jump: 0, crouch: 0.08",
                     "[860, { x: home, jump: 0, crouch: 0.08", "[920, { x: home, jump: 0, crouch: 0.08",
                     "[900, { x: home, jump: 0, crouch: 0.08", "[780, { x: home, jump: 0, crouch: 0.08"):
            self.assertIn(must, page, must)
        # 종이 인형처럼 나는 도약·화면 밖 활공·360° 구르기는 넣지 않는다 (v2.1.0 절제 안무)
        for gone in ("jump: 84", "jump: 86", "jump: 68", "jump: 62", "jump: 58", "jump: 54",
                     "jump: 46", "jump: 44", "jump: 36", "jump: 34", "jump: 30", "rot: -6.283"):
            self.assertNotIn(gone, page, gone)
        # 자동 유기적 미세 발놀림(호흡 스웨이) — 수동 조작 없이도 무대가 살아 있다
        self.assertIn("p.x = rg.home + Math.sin(t * 0.8 + ph * 1.4) * 0.007 + Math.sin(t * 0.33 + ph) * 0.004;", page)

    # ── 05: 칼날 스윕 리본 · 화이트 핫 선단 · 스타버스트 · 클랜그 스파크 ────────
    def test_v200_05_blade_sweep_ribbon_and_impact_fx(self):
        _c, page = self._client_and_page()
        for must in ("function addSweep(side, kind, color, opt)", "function drawSweep(ctx, w, h, s, now)",
                     "function addStar(x, y, color, size, dur)", "function drawStar(ctx, st, now)",
                     "function addClangSparks(x, y, dir, pal, mult)",
                     "function beamRibbon(ctx, x0, y0, x1, y1, halfWMax, qa, qb, envPow)",
                     "addSweep(side, kind, color, { enhance: enhance });",
                     "VFX.sweeps.push({ dir: dir, px: px, py: py, sH: sH, sW: sW, kind: kind,",
                     "var pal = skillPal(weaponSkillOf(side));",
                     "heavy: { a0: -2.18, a1: 0.72, thick: 0.21, dur: 340, R: 0.52, hitY: 0.58 }",
                     "quick: { a0: -1.28, a1: 0.86, thick: 0.14, dur: 250, R: 0.54, hitY: 0.6 }",
                     "ult: { a0: -2.5, a1: 0.92, thick: 0.25, dur: 440, R: 0.56, hitY: 0.56 }",
                     # 화이트 핫 선단 띠 + 선단 플레어 + 금속 불티
                     "grd.addColorStop(1, '#ffffff');", "ribbon(ctx, R * 1.02, s.thick * 0.52, lq0, uHead); ctx.fill();",
                     "addStar(cx, cy, pal.lite, (kind === 'ult' ? 22 : 15) + Math.min(9, enh * 0.35), kind === 'ult' ? 240 : 190);",
                     "addClangSparks(cx, cy, dir, pal, (kind === 'ult' ? 1.35 : 1) + Math.min(0.4, enh * 0.015));",
                     "addDustAt(px + dir * sW * 0.16, G.groundY + 1, kind === 'ult' ? 7 : 4, dir, 0.7);",
                     "var a = (dir > 0 ? 0 : Math.PI) + rnd(-0.95, 0.95);",
                     "ctx.moveTo(0, -wd); ctx.lineTo(len, 0); ctx.lineTo(0, wd); ctx.closePath(); ctx.fill();"):
            self.assertIn(must, page, must)

    # ── 06: 무대 퀄리티 — 화로 림라이트·깊이 층·떠도는 불티·히트 블룸·스킬 배지 ──
    def test_v200_06_stage_polish_and_skill_badge(self):
        _c, page = self._client_and_page()
        for must in ("rlv.addColorStop(1, 'rgba(120,32,10,0.34)');",
                     "var bl = x.createRadialGradient(-w * 0.06, h * 0.96, 4, -w * 0.06, h * 0.96, w * 0.62);",
                     "var fld = x.createLinearGradient(0, h * 0.62, 0, h);",
                     "for (var fy = 0; fy < 5; fy++) {",
                     "for (i = 0; i < 22; i++) {\n      var aph = ((t * (0.12 + prand(i + 3) * 0.16) + prand(i + 40)) % 1);",
                     "ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = fl.alpha * (1 - p3) * 0.85; ctx.fillStyle = fl.color; ctx.fillRect(0, 0, w, h); ctx.restore();",
                     '<div class="skillPill" id="skillPill"></div>', "#duelStage .skillPill {", "@keyframes skillPillPop",
                     "function showSkillPill(name, color, icon)",
                     "setTimeout(function () { addStar(dPx, rec.dy, pal.lite, 12, 200); addEmberAura(dPx, rec.dy, sH * 0.42, 620);",  # [v2.4.0] 네온 링 → 금·엠버 오라
                     "SFX.dragon", "SFX.serpent", "SFX.meteor", "SFX.thunder", "SFX.solar"):
            self.assertIn(must, page, must)

    # ── 07: playDuelEvent 훅 — AI 연습 수련·실시간 PvP 모두 같은 playDuelEvent 를 탄다 ──
    def test_v200_07_duel_event_hooks(self):
        c, page = self._client_and_page()
        for must in ("var wsFxMe = (ev.weapon_skill_fx && ev.weapon_skill_fx.side === 'me') ? ev.weapon_skill_fx : null;",
                     "var fireSig = function (sd, opt) {", "var fireUlt = function (sd, opt) {",
                     "await waitUntil(T, 474); addSlash(att, 'heavy', aCol, aEnh); fireSig(att);",
                     "await waitUntil(T, 285); addSlash(qs, 'quick', qCol, qEnh); fireSig(qs); SFX.whoosh();",
                     "await waitUntil(T, 548); addSlash(gsr, 'thrust', gCol, gEnh); fireSig(gsr); SFX.whoosh();",
                     "fireSig('L', { clash: 1 }); fireSig('R', { clash: 1 });",
                     "fireSig(us, { noMove: 1 });\n      await waitUntil(T, 660); fireUlt(us);",
                     "fireSig('L', { noMove: 1 }); fireSig('R', { noMove: 1 }); fireUlt('L', { noMove: 1 }); fireUlt('R', { noMove: 1 });",
                     "fireSig(atkSide);",
                     "window.__arenaV200 = {"):
            self.assertIn(must, page, must)
        # 백엔드 이벤트는 그대로 — 대결 시작·수 선택 이벤트 정상 동작
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        csrf = st["csrf"]
        d = c.post(self.ARENA + "/duel/start", json={"tier": "초급", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(d["ok"])
        mv = c.post(self.ARENA + "/duel/move", json={"move": "강격", "csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(mv["ok"])
        self.assertIn("clash_type", mv["event"])
        self.assertIn("weapon_skill_fx", mv["event"])

    # ── 08: 인라인 JS esprima 구문 검증 ─────────────────────────────────────────
    def test_v200_08_inline_js_esprima_syntax_ok(self):
        try:
            import esprima
        except Exception as e:  # pragma: no cover
            self.skipTest("esprima 미설치: %s" % e)
        import re
        _c, page = self._client_and_page()
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
        parsed = 0
        for s in scripts:
            if not s.strip():
                continue
            esprima.parseScript(s)
            parsed += 1
        self.assertGreaterEqual(parsed, 1)

    # ── 09: 수동 이동 조작은 넣지 않는다 (후퇴/전진/도약 바 · 방향키 핸들러 없음) ──
    def test_v200_09_no_manual_movement_controls(self):
        _c, page = self._client_and_page()
        for gone in ('id="footBar"', 'id="bStepBack"', 'id="bStepFwd"', 'id="bHop"', "footBtn",
                     "후퇴", "ArrowLeft", "ArrowRight", "footStep", "footHop", "lungeBias",
                     "MOVE.L", "MOVE.R", "stepFootwork"):
            self.assertNotIn(gone, page, gone)
        # 대신 공격 대시는 기존 rigScript 키프레임이 그대로 담당한다
        self.assertIn("rigScript(att, [", page)
        self.assertIn("function rigScript(side, keys)", page)

    # ── 10: 기존 v1.8.x·v1.9.x 연출·규칙 유지 ──────────────────────────────────
    def test_v200_10_previous_v190_v191_untouched(self):
        _c, page = self._client_and_page()
        for keep in ("var STRIP_N = 18;", "var STRIP_OVL = 1.0;", "function drawStripBody(ctx, img, ax, sW, sH, def, overlap)",
                     "function drawPoseSmear(ctx, rg, now, imgAtk, ax, sW, sH)", "poseBlend: 0, atkOn: false",
                     "Math.min(tiltAbs, 0.32)", "function drawCrescent", "function crescentPath", "function addZoom(amp, xPct, yPct, dur)",
                     "function playDuelEvent", "pvpApply", "drawFighterSprite", "연습 수련", "pvpPanel"):
            self.assertIn(keep, page, keep)
        self.assertNotIn(", 'lin']", page)
        # 규칙 상수 그대로
        self.assertEqual(samguk.DUEL_AI_DAILY_TICKET_CAP, 3)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["power"], 5000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["power"], 3000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["power"], 2000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["power"], 1200)


class TestV210PaintedVfx(SamgukTestCase):
    """[v2.1.0] 유화풍 VFX 오버레이 스프라이트 8종 + screen 합성(back/front 레이어) + 절제된 무게중심 안무."""

    ARENA = "/%EC%A0%84%EC%9E%A5"
    VFX_KEYS = ("dragon_wave", "serpent_thrust", "meteor_impact", "thunder_bolt",
                "solar_rays", "lubu_moon_slash", "fire_wall", "silver_whirlwind",
                "heavy_cleave", "quick_flurry", "guard_parry", "clash_burst", "crit_flash",
                "guanyu_crescent", "zhangfei_roar", "caocao_dominion")

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 1, 14, 0, 0)
        samguk.now_ts = lambda: self.now
        samguk._rng = lambda: 0.5

    def _client_and_page(self, uid="u1", name="관운장", pw="pw-2100"):
        self.post("내정보", uid)
        self.post("군령 " + pw, uid)

        def _mut(db):
            p = db[uid]
            p["name"] = name
            p["faction"] = "촉(蜀)"
            p["weapon"] = "청룡신월도"
            p["tier"] = 2
            p["enhance_level"] = 18
            p["generals"] = {"관우": {"stars": 2, "level": 9, "xp": 0}, "여포": {"stars": 2, "level": 9, "xp": 0}}
            p["active_general"] = "관우"
        self.edit_db(_mut)
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        return c, page

    # ── 01: 버전 2.1.0 · /health ────────────────────────────────────────────
    def test_v210_01_version_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h.get("storage_ok"))
        self.assertIsNone(h.get("storage_error"))
        self.assertIn("players", h)

    # ── 02: 유화 VFX 스프라이트 8종 — 화이트리스트 200 · 미등록/경로이탈 404 ──
    def test_v210_02_vfx_sprite_route_and_whitelist(self):
        self.assertEqual(tuple(samguk.VFX_SPRITE_KEYS), self.VFX_KEYS)
        total = 0
        for k in self.VFX_KEYS:
            r = self.client.get("/img/vfx/%s.webp" % k, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, k)
            self.assertEqual(r.mimetype, "image/webp", k)
            self.assertEqual(r.data[:4], b"RIFF", k)
            self.assertEqual(r.data[8:12], b"WEBP", k)
            self.assertGreater(len(r.data), 5000, k)
            total += len(r.data)
        self.assertLess(total, 1500 * 1024, "VFX WebP 총 용량 1.5MB 미만")
        # 미등록 키·경로 이탈·확장자 변조는 모두 404
        for bad in ("evil", "dragon", "DRAGON_WAVE", "..%2Fapp", "dragon_wave.png", "sprite"):
            r = self.client.get("/img/vfx/%s.webp" % bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)
        self.assertEqual(self.client.get("/img/vfx/dragon_wave.jpg", headers=BASE_HEADERS).status_code, 404)

    # ── 03: /전장 페이지 — 8종 참조 · screen 합성 · BACK/FRONT 레이어 순서 ───
    def test_v210_03_arena_screen_compositing_and_layer_order(self):
        _c, page = self._client_and_page()
        self.assertIn("삼국의 서막 v2.10.1", page)
        self.assertIn("v2.4.0", page)
        # 8종 프리로드 참조 + SIG_SPRITE 매핑
        for k in self.VFX_KEYS:
            self.assertIn("'%s'" % k, page, k)
        self.assertIn("im.src = '/img/vfx/' + k + '.webp';", page)
        self.assertIn("function preloadVfxSprites()", page)
        self.assertIn("ensureVfx(VFX_SPRITE_LIST[i]);", page)
        # screen 합성 + 페이드/스케일/드리프트
        self.assertIn("globalCompositeOperation = 'screen';", page)
        self.assertIn("var inP = ease(clamp(el / 180, 0, 1), 'out');", page)
        self.assertIn("var outP = ease(clamp((el - dur * 0.58) / (dur * 0.42), 0, 1), 'inc');", page)
        self.assertIn("function drawVfxSprite(ctx, s, now, cfg, pass)", page)
        # BACK 레이어(캐릭터 뒤) — drawEffectsBack → drawV200Back → drawSigVfx 가 전투원 렌더보다 먼저
        self.assertIn("function drawEffectsBack(ctx, w, h, now)", page)
        self.assertIn("function drawV200Back(ctx, w, h, now)", page)
        self.assertIn("drawEffectsBack(ctx, w, h, t);", page)
        self.assertLess(page.index("drawEffectsBack(ctx, w, h, t);"),
                        page.index("drawFighterSprite(ctx, 'L', ft, w, h);"))
        # 대기형(뒤) vs 명중형(앞) 레이어 배정
        for back_key in ("dragon: { key: 'dragon_wave', layer: 'back'", "ult_lubu: { key: 'lubu_moon_slash', layer: 'back'",
                         "ult_zhaoyun: { key: 'silver_whirlwind', layer: 'back'", "ult_zhouyu: { key: 'fire_wall', layer: 'back'",
                         "ult_guanyu: { key: 'guanyu_crescent', layer: 'back'"):
            self.assertIn(back_key, page, back_key)
        for front_key in ("serpent: { key: 'serpent_thrust', layer: 'front'", "meteor: { key: 'meteor_impact', layer: 'front'",
                          "thunder: { key: 'thunder_bolt', layer: 'front'", "solar: { key: 'solar_rays', layer: 'front'"):
            self.assertIn(front_key, page, front_key)
        # 미로드 폴백 + 미세 마무리 입자 + QA 훅
        self.assertIn("if (!painted) {", page)
        self.assertIn("if (SIG_LAYER === 'front') { drawVfxAccents(ctx, s, now); }", page)
        self.assertIn("function drawVfxAccents(ctx, s, now)", page)
        self.assertIn("window.__arenaV210 = {", page)

    # ── 04: /전장 인라인 JS esprima 구문 검증 ────────────────────────────────
    def test_v210_04_inline_js_esprima_syntax_ok(self):
        try:
            import esprima
        except Exception as e:  # pragma: no cover
            self.skipTest("esprima 미설치: %s" % e)
        import re
        _c, page = self._client_and_page()
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
        parsed = 0
        for sc in scripts:
            if not sc.strip():
                continue
            esprima.parseScript(sc)
            parsed += 1
        self.assertGreaterEqual(parsed, 1)

    # ── 05: 절제된 무게중심 안무 + 기존 규칙/기능 불변 ──────────────────────
    def test_v210_05_dignified_stance_and_rules_intact(self):
        _c, page = self._client_and_page()
        for gone in ("jump: 84", "jump: 86", "jump: 68", "jump: 62", "jump: 58", "jump: 54",
                     "jump: 46", "jump: 44", "jump: 36", "jump: 34", "jump: 30", "rot: -6.283"):
            self.assertNotIn(gone, page, gone)
        for keep in ("function playDuelEvent", "function choreoSkill(side, type, opt)", "function choreoUlt(side, kind, opt)",
                     "var STRIP_N = 18;", "function drawStripBody", "function poseAt(rg, now, mutateIdle)",
                     "연습 수련", "pvpPanel", "function showSkillPill(name, color, icon)"):
            self.assertIn(keep, page, keep)
        self.assertEqual(samguk.DUEL_AI_DAILY_TICKET_CAP, 3)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["천하무쌍"]["power"], 5000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["일품 명장"]["power"], 3000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["절세 맹장"]["power"], 2000)
        self.assertEqual(samguk.GENERAL_GRADE_INFO["선봉 무장"]["power"], 1200)


# ══════════════════════════════════════════════════════════════════════════════
class TestV221OneTimeArenaReset(SamgukTestCase):
    """[v2.2.1] 2027-01-01 1회성 천하비무(전장) 기록 초기화 — 단일 실행 · 멱등 · 다른 기록 100% 보존.

    합성(synthetic) 픽스처만 사용하며 실제 운영 비밀 값은 단 하나도 넣지 않는다.
    """

    ARENA_PLAYER_DEFAULTS = {
        "duel_date": "", "duel_count": 0, "duel_ai_daily_date": "", "duel_ai_daily_count": 0,
        "duel_wins": 0, "duel_losses": 0, "duel_streak": 0, "duel_session": None,
        "duel_boss_ticket_date": "", "duel_boss_tickets_today": 0,
        "duel_season_score": 0, "duel_season_plays": 0, "duel_reward_notices": [],
    }
    ARENA_KEYS = set(ARENA_PLAYER_DEFAULTS) | {"duel_season_key"}
    PRESERVED_PLAYER_FIELDS = (
        "name", "faction", "gold", "troops", "tier", "weapon", "enhance_level", "territories",
        "week_key", "week_score", "territory_week_key", "created_at", "protect_tickets", "protect_mode",
        "food", "iron", "dragon_stone", "generals", "active_general", "general_tickets", "tier2_ascensions",
        "fire_date", "fire_count", "fire_extra_used", "fire_solved", "fire_session",
        "mystery_maps", "attendance_total", "raid_pity", "craft_xp", "craft_codex",
        "troops_spear", "troops_shield", "troops_archer", "troops_reserve",
    )

    def _player(self, name, faction, **over):
        p = samguk.new_player(name, self.now)
        p.update({
            "faction": faction, "gold": 123_456_789, "troops": 420, "tier": 2, "weapon": "청룡언월도",
            "enhance_level": 17, "territories": {"형주": 4}, "week_key": "2027-W01", "week_score": 1200,
            "territory_week_key": "2027-W01", "created_at": 1_750_000_000, "protect_tickets": 7,
            "protect_mode": "18", "food": 321, "iron": 45, "dragon_stone": 6,
            "generals": {"관우": {"stars": 3, "level": 5, "xp": 10}}, "active_general": "관우",
            "general_tickets": 2, "tier2_ascensions": 1,
            "fire_date": "2027-01-01", "fire_count": 2, "fire_extra_used": 1, "fire_solved": 3,
            "fire_session": {"turn": 1, "burn": 2},
            # 천하비무 기록(초기화 대상)
            "duel_date": "2027-01-01", "duel_count": 10, "duel_ai_daily_date": "2027-01-01",
            "duel_ai_daily_count": 20, "duel_wins": 31, "duel_losses": 4, "duel_streak": 9,
            "duel_session": {"mode": "pvp", "tier_key": "pvp"}, "duel_boss_ticket_date": "2027-01-01",
            "duel_boss_tickets_today": 2, "duel_season_score": 736, "duel_season_plays": 15,
            "duel_reward_notices": ["옛 시즌 보상 알림"], "duel_season_key": "S1",
        })
        p.update(over)
        return p

    def _fixture(self):
        return {
            "u-k1": self._player("관운장", "촉(蜀)", week_score=1200),
            "u-k2": self._player("조맹덕", "위(魏)", week_score=800,
                                 duel_season_score=420, duel_wins=18, duel_season_plays=12,
                                 gold=555_000_000),
            "u-k3": self._player("손중모", "오(吳)", week_score=1461, duel_season_key=None,
                                 duel_season_score=170, duel_wins=7, duel_losses=0, duel_streak=0,
                                 duel_session=None, duel_reward_notices=[],
                                 territories={"수춘": 2}, fire_count=0, fire_session=None,
                                 generals={}, active_general="", general_tickets=0),
            "imperial_seal": {"holder_uid": "u-k1", "territory": "형주", "location_version": 2,
                              "last_reward_week": "2027-W01", "fog": ["남양", "장안"]},
            "territory_shields": {"형주": 1_760_000_000, "수춘": 1_760_000_100},
            "trade_secret": "SYNTHETIC-TRADE-SECRET-0000-not-real",
            "trade_offers": [
                {"id": "syn-1", "from_uid": "u-k1", "to_uid": "u-k2", "status": "pending"},
                {"id": "syn-2", "from_uid": "u-k2", "to_uid": "u-k3", "status": "accepted"},
            ],
            "duel_ranking_state": {
                "last_settled_season": "S1",
                "last_results": [{"uid": "u-k1", "name": "관운장", "rank": 1, "score": 999,
                                  "reward_text": "파괴방지권 25장 + 15억 골드 + 군량 600석"}],
            },
            "pvp_rooms": {"K9X2": {"status": "waiting", "host_uid": "u-k1", "guest_uid": None}},
        }

    def _start_mock(self):
        mock = _MockUpstashRedis()
        self.addCleanup(mock.close)
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        return mock

    # ── 01: 스키마 충실 초기화 — 전장만 비우고 나머지 전부 보존 ─────────────────
    def test_v221_01_schema_faithful_reset_preserves_all_other_records(self):
        db = self._fixture()
        before = copy.deepcopy(db)
        self.assertEqual(samguk.ARENA_RESET_VERSION, "2027-01-01-v1")
        changed = samguk._apply_one_time_arena_reset(db)
        self.assertTrue(changed)
        # 플레이어 수 · 최상위 키 집합 불변 (새 최상위 키 추가 0)
        self.assertEqual(set(db.keys()), set(before.keys()))
        self.assertEqual(samguk.player_count(db), 3)
        self.assertEqual(samguk.player_count(db), samguk.player_count(before))
        for uid in ("u-k1", "u-k2", "u-k3"):
            p, old = db[uid], before[uid]
            for k, v in self.ARENA_PLAYER_DEFAULTS.items():
                self.assertEqual(p[k], v, f"{uid}.{k} 초기화")
            self.assertEqual(p["duel_season_key"], "S1", f"{uid}.duel_season_key 보존/폴백")
            self.assertIsNot(p["duel_reward_notices"], old["duel_reward_notices"], "새 리스트")
            for k in self.PRESERVED_PLAYER_FIELDS:
                self.assertEqual(p[k], old[k], f"{uid}.{k} 보존")
            # 초기화 대상 외 단 하나의 키도 변하지 않았다
            for k in old:
                if k in self.ARENA_KEYS:
                    continue
                self.assertEqual(p[k], old[k], f"{uid}.{k} 무손실")
            self.assertEqual(set(p.keys()), set(old.keys()), "플레이어 키 집합 불변")
        # 비플레이어 보존
        for k in ("imperial_seal", "territory_shields", "trade_secret", "trade_offers"):
            self.assertEqual(db[k], before[k], f"{k} 절대 보존")
        self.assertEqual(db["pvp_rooms"], {}, "대기 방 전부 초기화")
        st = db["duel_ranking_state"]
        self.assertEqual(st["reset_version"], "2027-01-01-v1")
        self.assertEqual(st["last_settled_season"], "S1", "소급 결산 방지")
        self.assertEqual(st["last_results"], [])
        # 멱등: 같은 DB에 두 번 실행하지 않는다
        snapshot = copy.deepcopy(db)
        self.assertFalse(samguk._apply_one_time_arena_reset(db))
        self.assertEqual(db, snapshot)

    # ── 02: 부팅 1회 실행 + 재시작 후 새 전장 기록 100% 보존 ──────────────────
    def test_v221_02_boot_runs_once_and_restart_preserves_new_arena_scores(self):
        mock = self._start_mock()
        fixture = self._fixture()
        mock.data["samguk:db:v1"] = json.dumps(fixture, ensure_ascii=False)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 3)
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["storage_loaded"])
        self.assertIsNone(h["storage_error"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertTrue(h["arena_reset_applied_on_boot"])
        self.assertEqual(h["arena_score_total"], 0)
        self.assertEqual(h["arena_wins_total"], 0)
        self.assertEqual(h["arena_pvp_rooms"], 0)
        self.assertEqual(h["week_score_total"], 1200 + 800 + 1461)
        self.assertEqual(mock.count("SET"), 1, "부팅 초기화는 정확히 1회 SET")
        stored = json.loads(mock.data["samguk:db:v1"])
        self.assertEqual(stored["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(stored["pvp_rooms"], {})
        self.assertEqual(stored["u-k1"]["duel_season_score"], 0)
        self.assertEqual(stored["u-k1"]["week_score"], 1200)
        self.assertEqual(stored["imperial_seal"], fixture["imperial_seal"])
        self.assertEqual(stored["trade_offers"], fixture["trade_offers"])

        # 초기화 후 새로 쌓은 전장 기록 — 재시작해도 다시 지워지면 안 된다
        stored["u-k1"]["duel_season_score"] = 150
        stored["u-k1"]["duel_season_plays"] = 3
        stored["u-k1"]["duel_wins"] = 5
        stored["pvp_rooms"] = {"R1": {"status": "waiting", "host_uid": "u-k1"}}
        mock.data["samguk:db:v1"] = json.dumps(stored, ensure_ascii=False)
        samguk.reset_storage_state()
        if os.path.exists(samguk.SAVE_FILE):
            os.remove(samguk.SAVE_FILE)
        sets_before = mock.count("SET")
        gets_before = mock.count("GET")
        h2 = self.client.get("/health").get_json()
        self.assertFalse(h2["arena_reset_applied_on_boot"], "두 번째 부팅에서는 재실행 없음")
        self.assertTrue(h2["arena_reset_marker_ok"])
        self.assertEqual(h2["arena_score_total"], 150)
        self.assertEqual(h2["arena_wins_total"], 5)
        self.assertEqual(h2["arena_pvp_rooms"], 1)
        self.assertEqual(h2["week_score_total"], 3461)
        self.assertEqual(mock.count("SET"), sets_before, "마커가 있으면 초기화 SET 없음")
        self.assertEqual(mock.count("GET"), gets_before + 1)
        saved = json.loads(mock.data["samguk:db:v1"])
        self.assertEqual(saved["u-k1"]["duel_season_score"], 150)
        self.assertEqual(saved["u-k1"]["duel_wins"], 5)
        self.assertIn("R1", saved["pvp_rooms"])

    # ── 03: 시즌 결산이 마커를 지우지 않는다 — 미래 시즌 롤오버 후에도 재초기화 0 ──
    def test_v221_03_season_settlement_preserves_reset_version_marker(self):
        mock = self._start_mock()
        mock.data["samguk:db:v1"] = json.dumps(self._fixture(), ensure_ascii=False)
        self.client.get("/health")  # 부팅 초기화 1회
        db = json.loads(mock.data["samguk:db:v1"])
        # 초기화 후 새 시즌 점수 쌓음
        db["u-k1"].update(duel_season_score=500, duel_season_plays=8, duel_wins=5)
        db["u-k2"].update(duel_season_score=200, duel_season_plays=4, duel_wins=2)
        gold_before = db["u-k1"]["gold"]
        s2_now = self.ts(2027, 1, 19, 9, 0)  # S2 시작 후
        self.assertEqual(samguk.kst_duel_season_info(s2_now)[0], "S2")
        self.assertTrue(samguk._settle_duel_season(db, s2_now))
        st = db["duel_ranking_state"]
        self.assertEqual(st["last_settled_season"], "S2")
        self.assertEqual(st["reset_version"], "2027-01-01-v1", "시즌 결산 후에도 마커 보존")
        self.assertEqual(len(st["last_results"]), 2)
        self.assertEqual(db["u-k1"]["duel_season_score"], 0)
        self.assertEqual(db["u-k2"]["duel_season_score"], 0)
        self.assertEqual(db["u-k1"]["duel_season_key"], "S2")
        self.assertEqual(db["u-k1"]["gold"], gold_before, "[v2.10.0] 천하비무 보상 OFF — 1위 시즌 보상 0")
        self.assertEqual(st["last_results"][0]["reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertEqual(db["u-k1"]["week_score"], 1200, "주간 점수는 시즌 결산과 무관")
        # 결산 후 새 시즌 점수 적립 → 재시작
        db["u-k1"].update(duel_season_score=77, duel_season_plays=2, duel_wins=8)
        db["pvp_rooms"] = {"R2": {"status": "waiting"}}
        mock.data["samguk:db:v1"] = json.dumps(db, ensure_ascii=False)
        sets_before = mock.count("SET")
        samguk.reset_storage_state()
        if os.path.exists(samguk.SAVE_FILE):
            os.remove(samguk.SAVE_FILE)
        h = self.client.get("/health").get_json()
        self.assertFalse(h["arena_reset_applied_on_boot"])
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_score_total"], 77)
        self.assertEqual(h["arena_wins_total"], 10, "u-k1 승8 + u-k2 승2(결산은 승리 수 미변경)")
        self.assertEqual(h["arena_pvp_rooms"], 1)
        self.assertEqual(mock.count("SET"), sets_before, "결산 후 재시작에도 초기화 재발동 0")
        self.assertEqual(json.loads(mock.data["samguk:db:v1"])["u-k1"]["duel_season_score"], 77)

    # ── 04: 빈 DB·로드 실패 안전 — 원격 덮어쓰기 0 ─────────────────────────────
    def test_v221_04_empty_db_and_load_failure_never_sets(self):
        self.assertFalse(samguk._apply_one_time_arena_reset({}))
        self.assertFalse(samguk._apply_one_time_arena_reset(None))
        self.assertFalse(samguk._apply_one_time_arena_reset([]))
        mock = self._start_mock()
        fixture = self._fixture()
        raw_orig = json.dumps(fixture, ensure_ascii=False)
        mock.data["samguk:db:v1"] = raw_orig
        mock.fail_get = True
        h = self.client.get("/health").get_json()
        self.assertFalse(h["storage_ok"])
        self.assertFalse(h["storage_loaded"])
        self.assertTrue(str(h["storage_error"]).startswith("load_error:HTTP500"))
        self.assertEqual(mock.count("SET"), 0, "로드 실패 시 원격 SET 절대 금지")
        self.assertEqual(mock.data["samguk:db:v1"], raw_orig, "원격 데이터 무변경")
        self.assertFalse(h["arena_reset_marker_ok"])
        self.assertFalse(h["arena_reset_applied_on_boot"])
        raw = self.client.get("/health").get_data(as_text=True)
        self.assertNotIn(mock.token, raw)
        self.assertNotIn(mock.url, raw)

    # ── 05: /health 집계 검증 + 비밀값 누설 0 ─────────────────────────────────
    def test_v221_05_health_aggregates_and_zero_secret_leaks(self):
        mock = self._start_mock()
        fixture = self._fixture()
        # 가짜 비밀값(합성)을 몇 개 심어 누설 검사
        fixture["u-k1"]["gunryeong_hash"] = "SYNTH-HASH-VALUE-777"
        fixture["u-k1"]["gunryeong_salt"] = "SYNTH-SALT-VALUE-888"
        mock.data["samguk:db:v1"] = json.dumps(fixture, ensure_ascii=False)
        resp = self.client.get("/health")
        h = resp.get_json()
        raw = resp.get_data(as_text=True)
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertEqual(h["arena_score_total"], 0)
        self.assertEqual(h["arena_wins_total"], 0)
        self.assertEqual(h["arena_pvp_rooms"], 0)
        self.assertEqual(h["week_score_total"], 3461)
        self.assertEqual(h["players"], 3)
        for secret in ("SYNTHETIC-TRADE-SECRET-0000-not-real", "SYNTH-HASH-VALUE-777", "SYNTH-SALT-VALUE-888",
                       mock.token, mock.url, "관운장", "조맹덕", "손중모", "u-k1", "u-k2", "u-k3"):
            self.assertNotIn(secret, raw, f"/health 누설: {secret}")
        for bad_key in ("imperial_seal", "territory_shields", "trade_secret", "trade_offers",
                        "duel_session", "duel_ranking_state", "holder_uid", '"pvp_rooms":'):
            self.assertNotIn(bad_key, raw, f"/health 내부 키 누설: {bad_key}")

    # ── 06: file 모드에서도 부팅 로드 시 1회 실행 + 파일에 마커 영속화 ─────────
    def test_v221_06_file_mode_resets_once_and_persists_marker(self):
        fixture = self._fixture()
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(fixture, f, ensure_ascii=False)
        db = samguk.load_db()
        self.assertEqual(db["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(db["u-k1"]["duel_season_score"], 0)
        self.assertEqual(db["u-k1"]["week_score"], 1200)
        self.assertTrue(samguk._arena_reset_applied_on_boot)
        on_disk = self.load_save()
        self.assertEqual(on_disk["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(on_disk["pvp_rooms"], {})
        self.assertEqual(on_disk["u-k1"]["duel_season_score"], 0)
        # 새 기록 적립 후 재시작(상태 초기화) → 다시 지워지지 않는다
        on_disk["u-k1"]["duel_season_score"] = 55
        on_disk["u-k1"]["duel_wins"] = 4
        on_disk["pvp_rooms"] = {"F1": {"status": "waiting"}}
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(on_disk, f, ensure_ascii=False)
        samguk.reset_storage_state()
        db2 = samguk.load_db()
        self.assertEqual(db2["u-k1"]["duel_season_score"], 55)
        self.assertEqual(db2["u-k1"]["duel_wins"], 4)
        self.assertIn("F1", db2["pvp_rooms"])
        h = self.client.get("/health").get_json()
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertFalse(h["arena_reset_applied_on_boot"])
        self.assertEqual(h["arena_score_total"], 55)
        self.assertEqual(h["arena_wins_total"], 4)
        self.assertEqual(h["arena_pvp_rooms"], 1)
        self.assertEqual(h["week_score_total"], 3461)





# ══════════════════════════════════════════════════════════════════════════════
class TestV230GeneralRankingOverhaul(SamgukTestCase):
    """[v2.4.0] 🏆 장수 관직·Elo 순위제 대개편 — Elo 수식 · 하극상 · 실시간/비동기 정산 ·
    연습 수련 무영향 · 7단계 승급 보상(시즌 1회) · 장수별 최강자전 · 시즌 결산(reset_version 보존) ·
    카톡 랭킹 말풍선 1,000자 · 전체 데이터 보존.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 23, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ──────────────────────────────────────────────────────────────
    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _mk(self, uid, name=None, general=None, level=1, stars=0):
        self.post("내정보", uid)
        if name:
            self._set(uid, name=name)
        if general:
            def _mut(db):
                p = db[uid]
                p.setdefault("generals", {})[general] = {"stars": stars, "level": level, "xp": 0}
                p["active_general"] = general
            self.edit_db(_mut)
        return uid

    def _fresh(self, rating=1000, **fields):
        p = samguk.new_player("테스트", self.now)
        p["duel_rating"] = rating
        p["duel_peak_rating"] = rating
        p.update(fields)
        return p

    def _apply(self, player, won, opp_rating=1000, opp_grade="무명", opp_gen="무명 도객", opp_gen_rating=1000, **kw):
        ctx = {"opp_rating": opp_rating, "opp_grade": opp_grade,
               "opp_general_key": opp_gen, "opp_general_rating": opp_gen_rating}
        return samguk._duel_apply_ranked_result(player, ctx, won, self.now, **kw)

    def _pvp_match(self, uid, opp_name, win=True):
        """비동기 스냅샷 유저 대결 1판 — 승리/패배 확정."""
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            p["duel_date"] = samguk.kst_date_str(self.now)
            p["duel_count"] = 0
            ok, view = samguk.start_duel(db, p, uid, self.now, opp_name=opp_name)
            self.assertTrue(ok, view)
            s = p["duel_session"]
            if win:
                s["enemy_hp"] = 1
                s["enemy_intent"] = "방비"
            else:
                s["my_hp"] = 1
                s["enemy_intent"] = "강격"
            samguk.save_db(db)
        self.rng(0.5)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, ev = samguk.duel_round(p, "강격" if win else "방비", self.now)
            samguk.save_db(db)
        self.assertTrue(ok, ev)
        self.assertEqual(ev["result"], "win" if win else "lose", ev.get("log_lines"))
        return ev

    def _ai_match(self, uid, tier_key="초급", win=True):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            p["duel_ai_daily_date"] = samguk.kst_date_str(self.now)
            p["duel_ai_daily_count"] = 0
            ok, view = samguk.start_duel(db, p, uid, self.now, tier_key=tier_key)
            self.assertTrue(ok, view)
            s = p["duel_session"]
            if win:
                s["enemy_hp"] = 1
                s["enemy_intent"] = "방비"
            else:
                s["my_hp"] = 1
                s["enemy_intent"] = "강격"
            samguk.save_db(db)
        self.rng(0.5)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, self.now)
            ok, ev = samguk.duel_round(p, "강격" if win else "방비", self.now)
            samguk.save_db(db)
        self.assertTrue(ok, ev)
        return ev

    def _live_match(self, host_uid, guest_uid, host_move="강격", guest_move="방비"):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            hp = db[host_uid]; samguk.normalize_player(hp, self.now)
            gp = db[guest_uid]; samguk.normalize_player(gp, self.now)
            for p in (hp, gp):
                p["duel_date"] = samguk.kst_date_str(self.now)
                p["duel_count"] = 0
            ok, res, code = samguk._pvp_create_room(db, host_uid, hp, self.now)
            self.assertTrue(ok, res)
            ok, res, err = samguk._pvp_join_room(db, guest_uid, gp, self.now, code)
            self.assertTrue(ok, err)
            db["pvp_rooms"][code]["guest_hp"] = 1
            samguk.save_db(db)
        self.rng(0.5)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            hp = db[host_uid]; samguk.normalize_player(hp, self.now)
            ok, err, _st, _rm = samguk._pvp_submit_move(db, host_uid, hp, self.now, code, host_move)
            self.assertTrue(ok, err)
            gp = db[guest_uid]; samguk.normalize_player(gp, self.now)
            ok, err, _st, _rm = samguk._pvp_submit_move(db, guest_uid, gp, self.now, code, guest_move)
            self.assertTrue(ok, err)
            samguk.save_db(db)
        db = samguk.load_db()
        return db, db["pvp_rooms"][code], code

    # ── 01: Elo 수식 — 동점 +18/-18 · 대어 격파 +26~34 · 약자 사냥 +6~12 · 연승 스파크 · 하한 600 ──
    def test_v230_01_elo_math_exact(self):
        self.assertEqual(samguk.DUEL_RATING_START, 1000)
        self.assertEqual(samguk.DUEL_RATING_FLOOR, 600)
        self.assertEqual(samguk.DUEL_RATING_K, 36)
        # 동점: 기대승률 0.5 → 승 +18 / 패 -18
        eq_w = samguk.calc_duel_rating_delta(1000, 1000, "무명", "무명", True, 0)
        eq_l = samguk.calc_duel_rating_delta(1000, 1000, "무명", "무명", False, 0)
        self.assertEqual(eq_w["expected"], 0.5)
        self.assertEqual(eq_w["base"], 18)
        self.assertEqual(eq_w["total_delta"], 18)
        self.assertEqual(eq_l["base"], -18)
        self.assertEqual(eq_l["total_delta"], -18)
        self.assertEqual(eq_l["streak_bonus"], 0)
        self.assertEqual(eq_l["underdog_bonus"], 0)
        # 대어 격파(1000 > 1500 · 1000 > 1300): 기본 +26~+34
        g1 = samguk.calc_duel_rating_delta(1000, 1500, "무명", "무명", True, 0)
        g2 = samguk.calc_duel_rating_delta(1000, 1300, "무명", "무명", True, 0)
        self.assertTrue(26 <= g1["base"] <= 34, g1)
        self.assertEqual(g1["base"], 34)
        self.assertTrue(26 <= g2["base"] <= 34, g2)
        self.assertEqual(g1["is_upset"], True, "레이팅 100+ 아래가 이기면 하극상 기록")
        # 약자 사냥(1500 > 1000 · 1200 > 1000): 기본 +6~+12 로 제한
        f1 = samguk.calc_duel_rating_delta(1500, 1000, "무명", "무명", True, 0)
        f2 = samguk.calc_duel_rating_delta(1200, 1000, "무명", "무명", True, 0)
        self.assertEqual(f1["base"], 6, "최소 +6 보장")
        self.assertTrue(6 <= f2["base"] <= 12, f2)
        self.assertEqual(f1["is_upset"], False)
        # 연승 스파크: streak_before 1→+3, 2→+6, 3→+9, 6→+9
        sparks = [samguk.calc_duel_rating_delta(1000, 1000, "무명", "무명", True, sb)["streak_bonus"]
                  for sb in (0, 1, 2, 3, 6)]
        self.assertEqual(sparks, [0, 3, 6, 9, 9])
        # 패배 델타 클램프: -24 .. -4
        l_heavy = samguk.calc_duel_rating_delta(1500, 1000, "무명", "무명", False, 0)
        l_light = samguk.calc_duel_rating_delta(1000, 1500, "무명", "무명", False, 0)
        self.assertEqual(l_heavy["base"], -24)
        self.assertEqual(l_light["base"], -4)
        # 하한 600: 605점이 지면 600점 (실제 델타 -5)
        p = self._fresh(605)
        res = self._apply(p, False, opp_rating=605)
        self.assertEqual(p["duel_rating"], 600)
        self.assertEqual(res["after"], 600)
        self.assertEqual(res["delta"], -5, "UI 에는 실제 반영 델타(-5)를 보여 준다")
        # 이미 600점이면 더 내려가지 않는다
        p2 = self._fresh(600)
        res2 = self._apply(p2, False, opp_rating=600)
        self.assertEqual(p2["duel_rating"], 600)
        self.assertEqual(res2["delta"], 0)
        # 포기(랭킹 PvP): min(delta, -8) — 강자 상대 포기는 -8 보장, 대형 패배는 그대로
        p3 = self._fresh(1000)
        res3 = self._apply(p3, False, opp_rating=1500, forfeit=True)
        self.assertEqual(res3["base"], -8, "유리한 포기도 최소 -8")
        self.assertEqual(p3["duel_rating"], 992)
        p4 = self._fresh(1500)
        res4 = self._apply(p4, False, opp_rating=1000, forfeit=True)
        self.assertEqual(p4["duel_rating"], 1476, "불리한 포기는 -24 그대로")
        self.assertEqual(res4["delta"], -24)
        # 포기 하한 600
        p5 = self._fresh(603)
        self._apply(p5, False, opp_rating=603, forfeit=True)
        self.assertEqual(p5["duel_rating"], 600)

    # ── 02: 하극상 보너스 — 무명>천하무쌍 +12 · 선봉>천하무쌍 +9 · 일품>선봉 0 · upsets 증가 ──
    def test_v230_02_underdog_bonus_and_upsets_counter(self):
        self.assertEqual(samguk.DUEL_GRADE_RANKS, {"무명": 0, "선봉 무장": 1, "절세 맹장": 2, "일품 명장": 3, "천하무쌍": 4})
        a = samguk.calc_duel_rating_delta(1000, 1000, "무명", "천하무쌍", True, 0)
        self.assertEqual(a["underdog_bonus"], 12, "무명 도객 > 천하무쌍 +12")
        self.assertEqual(a["total_delta"], 18 + 12)
        self.assertTrue(a["is_upset"])
        b = samguk.calc_duel_rating_delta(1000, 1000, "선봉 무장", "천하무쌍", True, 0)
        self.assertEqual(b["underdog_bonus"], 9, "선봉 무장 > 천하무쌍 +9")
        self.assertTrue(b["is_upset"])
        c = samguk.calc_duel_rating_delta(1000, 1000, "일품 명장", "선봉 무장", True, 0)
        self.assertEqual(c["underdog_bonus"], 0, "높은 등급이 낮은 등급을 이기면 보너스 0")
        self.assertFalse(c["is_upset"])
        d = samguk.calc_duel_rating_delta(1000, 1000, "천하무쌍", "무명", True, 3)
        self.assertEqual(d["underdog_bonus"], 0)
        self.assertEqual(d["streak_bonus"], 9)
        # 하극상 보너스 상한 +12 (등급 격차 4 초과는 없다)
        self.assertEqual(samguk.calc_duel_rating_delta(1000, 1000, "무명", "천하무쌍", True, 0)["underdog_bonus"], 12)
        # 실제 경기 — 무명 도객이 여포(천하무쌍) 격파 → 하극상 +12 · upsets +1
        self._mk("v230-a", name="무명검객")
        self._mk("v230-b", name="여포군주", general="여포", level=1)
        ev = self._pvp_match("v230-a", "여포군주", win=True)
        pa = self.get_player("v230-a")
        self.assertEqual(pa["duel_rating"], 1000 + 18 + 12, "동점 +18 + 하극상 +12 = +30")
        self.assertEqual(pa["duel_upsets"], 1)
        r = ev["reward"]["rating"]
        self.assertTrue(r["is_upset"])
        self.assertEqual(r["underdog_bonus"], 12)
        self.assertEqual(r["base"], 18)
        self.assertEqual(r["delta"], 30)
        pb = self.get_player("v230-b")
        self.assertEqual(pb["duel_rating"], 1000, "비동기 스냅샷 — 수비측은 변하지 않는다")
        self.assertEqual(pb["duel_upsets"], 0)
        # 패배에는 하극상 보너스가 없다
        self._set("v230-a", duel_session=None)
        ev2 = self._pvp_match("v230-a", "여포군주", win=False)
        self.assertEqual(ev2["reward"]["rating"]["underdog_bonus"], 0)
        self.assertFalse(ev2["reward"]["rating"]["is_upset"])
        self.assertEqual(self.get_player("v230-a")["duel_upsets"], 1)

    # ── 03: 실시간 방은 승·패 양쪽 모두 갱신 / 비동기 스냅샷은 도전자만 ──
    def test_v230_03_live_room_updates_both_async_only_challenger(self):
        # 비동기: 도전자(a)만 변하고 상대(b)는 그대로
        self._mk("v230-c1", name="도전자갑", general="관우", level=2)
        self._mk("v230-c2", name="수비자을", general="관우", level=2)
        before_b = self.get_player("v230-c2")
        self._pvp_match("v230-c1", "수비자을", win=True)
        after_a = self.get_player("v230-c1")
        after_b = self.get_player("v230-c2")
        self.assertEqual(after_a["duel_rating"], 1018)
        self.assertEqual(after_a["general_duel_stats"]["관우"]["wins"], 1)
        self.assertEqual(after_b["duel_rating"], before_b["duel_rating"], "비동기 수비자는 변하지 않는다")
        self.assertEqual(after_b["general_duel_stats"], before_b.get("general_duel_stats", {}))
        self.assertEqual(after_b["duel_season_plays"], 0)
        # 실시간 방: host(일품 명장 관우) vs guest(천하무쌍 여포) — 양쪽 다 갱신
        self._mk("v230-l1", name="실시간갑", general="관우", level=2)
        self._mk("v230-l2", name="실시간을", general="여포", level=1)
        db, room, code = self._live_match("v230-l1", "v230-l2")
        self.assertEqual(room["status"], "finished")
        self.assertEqual(room["winner"], "host")
        h = db["v230-l1"]
        g = db["v230-l2"]
        self.assertEqual(h["duel_rating"], 1000 + 18 + 3, "host 승: 동점 +18 + 하극상(일품>천하무쌍) +3")
        self.assertEqual(g["duel_rating"], 1000 - 18, "guest 패: -18 (실시간 방도 패자 레이팅 갱신)")
        self.assertEqual(h["duel_wins"], 1)
        self.assertEqual(g["duel_losses"], 1)
        self.assertEqual(h["duel_upsets"], 1)
        self.assertEqual(g["duel_upsets"], 0)
        self.assertEqual(h["duel_season_plays"], 1)
        self.assertEqual(g["duel_season_plays"], 1)
        self.assertEqual(h["duel_season_score"], h["duel_rating"])
        self.assertEqual(g["duel_season_score"], g["duel_rating"])
        self.assertEqual(h["general_duel_stats"]["관우"]["wins"], 1)
        self.assertEqual(h["general_duel_stats"]["관우"]["rating"], 1016)
        self.assertEqual(g["general_duel_stats"]["여포"]["losses"], 1)
        self.assertEqual(g["general_duel_stats"]["여포"]["rating"], 984)
        self.assertTrue(room["reward_host"]["rating"]["is_upset"])
        self.assertEqual(room["reward_host"]["rating"]["underdog_bonus"], 3)
        self.assertEqual(room["reward_guest"]["rating"]["delta"], -18)

    # ── 04: 연습 수련은 관직·시즌·장수 기록·승급 보상을 절대 건드리지 않는다 ──
    def test_v230_04_practice_mode_never_touches_ranked_fields(self):
        self._mk("v230-p", name="수련객", general="관우", level=3)
        stats0 = {"관우": {"wins": 3, "losses": 1, "rating": 1042, "streak": 2, "best_streak": 2, "upsets": 1}}
        self._set("v230-p", duel_rating=1149, duel_peak_rating=1149, duel_claimed_ranks=["jungnang"],
                  duel_upsets=1, general_duel_stats=stats0, duel_season_plays=4, duel_season_score=1149,
                  duel_streak=2)
        snap = self.get_player("v230-p")
        # 연습 수련 승리(초급)·패배(중급)·여포 승리 — 레이팅 1149 → 1150 을 넘을 수 있는 점수대지만 절대 무영향
        for tier, win in (("초급", True), ("중급", False), ("여포", True)):
            ev = self._ai_match("v230-p", tier, win=win)
            self.assertEqual(ev["result"], "win" if win else "lose")
            self.assertFalse(ev["reward"]["ranked"])
            self.assertIsNone(ev["reward"]["rating"])
            after = self.get_player("v230-p")
            self.assertEqual(after["duel_rating"], snap["duel_rating"], f"연습 {tier} — 레이팅 불변")
            self.assertEqual(after["duel_peak_rating"], snap["duel_peak_rating"])
            self.assertEqual(after["duel_season_score"], snap["duel_season_score"])
            self.assertEqual(after["duel_season_plays"], snap["duel_season_plays"], f"연습 {tier} — 출전 수 불변")
            self.assertEqual(after["duel_claimed_ranks"], ["jungnang"], "연습으로 승급 보상이 나오지 않는다")
            self.assertEqual(after["duel_upsets"], 1)
            self.assertEqual(after["general_duel_stats"], stats0, "장수별 기록 불변")
            self.assertEqual(after["duel_streak"], snap["duel_streak"])
        self.assertEqual(self.get_player("v230-p")["gold"], snap["gold"], "[v2.10.0] 연습 수련 보상 OFF — 골드 불변")

    # ── 05: [v2.10.0] 7단계 관직 — 승급 보상 OFF · 승급 기록·배지·다중 승급 연출은 유지 ──
    def test_v230_05_seven_tier_promotion_rewards_once_per_season(self):
        self.assertEqual(len(samguk.DUEL_RANK_TIERS), 7)
        self.assertEqual([t["title"] for t in samguk.DUEL_RANK_TIERS],
                         ["천하무쌍", "대장군", "사방장군", "진북장군", "중랑장", "교위", "향용"])
        self.assertEqual([t["min_rating"] for t in samguk.DUEL_RANK_TIERS],
                         [1800, 1600, 1450, 1300, 1150, 1000, 0])
        self.assertEqual([t["icon"] for t in samguk.DUEL_RANK_TIERS],
                         ["👑", "🔥", "🟣", "💠", "⚔️", "🛡", "🪵"])
        self.assertEqual([t["color"] for t in samguk.DUEL_RANK_TIERS],
                         ["#fbbf24", "#f97316", "#a855f7", "#38bdf8", "#22c55e", "#94a3b8", "#64748b"])
        # [v2.10.0] 모든 관직 보상 0 · duel_tier_reward_text는 ''
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        for t in samguk.DUEL_RANK_TIERS:
            self.assertEqual((t["tickets"], t["gold"], t["food"]), (0, 0, 0), t["title"])
            self.assertEqual(samguk.duel_tier_reward_text(t), "", t["title"])
        self.assertEqual(samguk.duel_tier_for_rating(1800)["title"], "천하무쌍")
        self.assertEqual(samguk.duel_tier_for_rating(1799)["title"], "대장군")
        self.assertEqual(samguk.duel_tier_for_rating(1150)["title"], "중랑장")
        self.assertEqual(samguk.duel_tier_for_rating(1149)["title"], "교위")
        self.assertEqual(samguk.duel_tier_for_rating(999)["title"], "향용")
        # ① 1149 → 승리 (+18) → 1167: 중랑장 승급 — 보상 지급 0 · 승급 기록·연출은 유지
        p = self._fresh(1149, duel_season_plays=1, duel_claimed_ranks=["gyowi", "hyangyong"])
        g0, f0, t0 = p["gold"], p["food"], p["protect_tickets"]
        r1 = self._apply(p, True, opp_rating=1149)
        self.assertEqual(p["duel_rating"], 1167)
        self.assertEqual(p["gold"] - g0, 0, "중랑장 승급 보상 0")
        self.assertEqual(p["food"] - f0, 0)
        self.assertEqual(p["protect_tickets"] - t0, 0)
        self.assertEqual([x["title"] for x in r1["promotions"]], ["중랑장"])
        self.assertEqual(r1["promotions"][0]["reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertTrue(r1["promoted"])
        self.assertIn("jungnang", p["duel_claimed_ranks"])
        self.assertIn("gyowi", p["duel_claimed_ranks"])
        self.assertIn("hyangyong", p["duel_claimed_ranks"])
        # ② 떨어졌다가 다시 1150 위로 올라와도 중복 지급 0 · 재승급 기록 없음
        p["duel_rating"] = 1140
        p["duel_season_score"] = 1140
        p["duel_streak"] = 0
        g1, f1 = p["gold"], p["food"]
        r2 = self._apply(p, True, opp_rating=1140)
        self.assertEqual(p["duel_rating"], 1158)
        self.assertEqual(r2["promotions"], [])
        self.assertEqual(p["gold"], g1, "재등반 중복 지급 없음")
        self.assertEqual(p["food"], f1)
        self.assertEqual(p["duel_claimed_ranks"].count("jungnang"), 1)
        # ③ 다중 승급: 1445 → 1463 (진북장군 + 사방장군 동시 승급 연출 · 보상 0)
        p2 = self._fresh(1445, duel_season_plays=1, duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"])
        g2, f2, t2 = p2["gold"], p2["food"], p2["protect_tickets"]
        r3 = self._apply(p2, True, opp_rating=1445)
        self.assertEqual(p2["duel_rating"], 1463)
        self.assertEqual([x["title"] for x in r3["promotions"]], ["진북장군", "사방장군"], "미청구 2개 관직 동시 승급")
        self.assertEqual(p2["protect_tickets"] - t2, 0, "진북·사방 파방 보상 0")
        self.assertEqual(p2["gold"] - g2, 0)
        self.assertEqual(p2["food"] - f2, 0)
        for pr in r3["promotions"]:
            self.assertEqual(pr["reward_text"], "보상 없음 (업데이트 준비 중)")
        # 004 1800+ 천하무쌍 승급 — 보상 0 · 승급 기록 유지
        p3 = self._fresh(1790, duel_season_plays=1,
                         duel_claimed_ranks=["gyowi", "hyangyong", "jungnang", "jinbuk", "sabang", "daejanggun"])
        g3, f3, t3 = p3["gold"], p3["food"], p3["protect_tickets"]
        r4 = self._apply(p3, True, opp_rating=1790)
        self.assertEqual(p3["duel_rating"], 1808)
        self.assertEqual([x["title"] for x in r4["promotions"]], ["천하무쌍"])
        self.assertEqual((p3["protect_tickets"] - t3, p3["gold"] - g3, p3["food"] - f3), (0, 0, 0))
        p4 = self._fresh(1590, duel_season_plays=1,
                         duel_claimed_ranks=["gyowi", "hyangyong", "jungnang", "jinbuk", "sabang"])
        r5 = self._apply(p4, True, opp_rating=1590)
        self.assertEqual(p4["duel_rating"], 1608)
        self.assertEqual([x["title"] for x in r5["promotions"]], ["대장군"])
        # 005 패배는 승급하지 않는다
        p5 = self._fresh(1155, duel_season_plays=1, duel_claimed_ranks=["gyowi", "hyangyong"])
        r6 = self._apply(p5, False, opp_rating=1155)
        self.assertEqual(r6["promotions"], [])
        # 006 ly/웹 공용 관직 정보(duel_tier_public) — 다음 관직까지 남은 점수
        tt = samguk.duel_tier_public(1170, True, ["gyowi", "hyangyong", "jungnang"])
        self.assertEqual((tt["title"], tt["next_title"], tt["gap"], tt["next_threshold"]), ("중랑장", "진북장군", 130, 1300))
        self.assertTrue(tt["claimed"])
        un = samguk.duel_tier_public(1000, False, [])
        self.assertEqual((un["title"], un["key"], un["placed"]), ("미배치", "unranked", False))

    # ── 06: 장수별 최강자전 — 장수마다 1위 · 정렬 · 대표 장군 교체 반영 ──
    def test_v230_06_general_champions_board(self):
        self._mk("v230-g1", name="관우일등", general="관우", level=2)
        self._mk("v230-g2", name="관우둘째", general="관우", level=1)
        self._mk("v230-g3", name="무명고수")
        self._mk("v230-g4", name="여포장수", general="여포", level=1)
        # 관우: g1 이 g2 를 꺾음 → g1 관우 Elo 1016 · g2 는 비동기 수비라 기록 없음
        self._pvp_match("v230-g1", "관우둘째", win=True)
        # g2 가 무명고수를 이기며 관우 기록 2번째 등재 (Elo 1016? 무명 상대 1000 → +16 = 1016)
        self._pvp_match("v230-g2", "무명고수", win=False)  # g2 패 → 관우 Elo 984
        # g3(무명)이 여포장수를 이김 → 무명 도객 1016 · 하극상 +1
        self._pvp_match("v230-g3", "여포장수", win=True)
        # 여포장수(g4)가 관우일등을 이김 → 여포 Elo 1016 · 승리 1
        self._pvp_match("v230-g4", "관우일등", win=False)  # 일부로 패 → 여포 Elo 984
        self._pvp_match("v230-g4", "관우둘째", win=True)  # 여포 승 → Elo 1016
        rows = samguk._duel_general_champions(samguk.load_db())
        by_gen = {r["general"]: r for r in rows}
        self.assertEqual(set(by_gen.keys()), {"관우", "무명 도객", "여포"})
        for r in rows:
            for k in ("general", "grade", "color", "uid", "name", "faction", "rating", "wins", "losses",
                      "win_rate", "upsets", "best_streak"):
                self.assertIn(k, r, k)
            self.assertNotIn("gunryeong_hash", r)
        # 관우 최강자 = 관우일등 (1016 · g2 는 984)
        self.assertEqual(by_gen["관우"]["name"], "관우일등")
        self.assertEqual(by_gen["관우"]["rating"], 1016)
        self.assertEqual(by_gen["관우"]["grade"], "일품 명장")
        self.assertEqual(by_gen["관우"]["color"], samguk.GENERAL_GRADE_INFO["일품 명장"]["color"])
        self.assertEqual(by_gen["관우"]["sprite_url"], f"/img/sprite/{samguk.SPRITE_GENERAL_KEYS['관우']}.webp")
        # 무명 도객 최강자 = 무명고수 (하극상 1)
        self.assertEqual(by_gen["무명 도객"]["name"], "무명고수")
        self.assertEqual(by_gen["무명 도객"]["grade"], "무명")
        self.assertEqual(by_gen["무명 도객"]["upsets"], 1)
        self.assertEqual(by_gen["무명 도객"]["rating"], 1016)
        # 여포 최강자 = 여포장수
        self.assertEqual(by_gen["여포"]["name"], "여포장수")
        self.assertEqual(by_gen["여포"]["wins"], 1)
        self.assertEqual(by_gen["여포"]["losses"], 1)
        self.assertEqual(by_gen["여포"]["rating"], 1001)
        # 정렬: (-rating, -wins, ...) — 관우 1016 · 무명 1016 · 여포 1001 (관우 2인 기록은 1위만)
        self.assertEqual(len(rows), 3)
        self.assertEqual([r["rating"] for r in rows][-1], 1001)
        self.assertEqual(rows[-1]["general"], "여포")
        # g1 이 대표 장군을 여포로 바꾸고 1판 이기면 여포 최강자 다툼에 새로 들어온다
        def _swap(db):
            p = db["v230-g1"]
            p["generals"]["여포"] = {"stars": 0, "level": 1, "xp": 0}
            p["active_general"] = "여포"
        self.edit_db(_swap)
        self._pvp_match("v230-g1", "관우둘째", win=True)
        rows2 = samguk._duel_general_champions(samguk.load_db())
        by2 = {r["general"]: r for r in rows2}
        self.assertEqual(by2["여포"]["name"], "관우일등", "여포 최강자 교체")
        self.assertEqual(by2["여포"]["rating"], 1015, "여포 Elo 1000 > 상대 관우 984 → +15")
        self.assertEqual(by2["관우"]["name"], "관우일등", "관우 기록은 그대로 남는다")
        self.assertEqual(by2["관우"]["rating"], 1016)
        # 기록 없는 장수는 최강자 없음
        self.assertNotIn("장비", by2)

    # ── 07: 시즌 결산 — 보상(참가상 3판 조건) · 초기화 · reset_version 보존(재실행 방지) ──
    def test_v230_07_season_rollover_rewards_reset_and_marker_preserved(self):
        self.freeze_seal_reward("2099-W01")
        # 7명: 1~5위 + 6위(출전 2회 → 참가상 미달) + 7위(출전 3회)
        specs = [("s1", 1900, 5), ("s2", 1700, 4), ("s3", 1500, 3), ("s4", 1350, 3), ("s5", 1200, 3),
                 ("s6", 1050, 2), ("s7", 990, 3)]
        for uid, rating, plays in specs:
            self._mk(uid, name=f"시즌{uid}", general="관우", level=2)
            self._set(uid, weapon="장팔사모", duel_rating=rating, duel_peak_rating=rating + 20, duel_season_score=rating,
                      duel_season_plays=plays, duel_wins=2, duel_losses=1, duel_streak=2,
                      duel_claimed_ranks=["gyowi", "jungnang"], duel_upsets=1,
                      general_duel_stats={"관우": {"wins": 2, "losses": 1, "rating": 1080, "streak": 1, "best_streak": 2, "upsets": 1}})
        def _mut(db):
            st = db.setdefault(samguk.DUEL_RANKING_STATE_KEY, {})
            st["last_settled_season"] = "S1"
            st["last_results"] = []
            st["reset_version"] = "2027-01-01-v1"  # v2.2.1 1회성 초기화 마커
        self.edit_db(_mut)
        pre = {uid: self.get_player(uid) for uid, _r, _p in specs}
        now2 = self.ts(2027, 1, 18, 0, 0, 0)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            for uid, _r, _p in specs:
                samguk.normalize_player(db[uid], self.now)
            changed = samguk._settle_duel_season(db, now2)
            self.assertTrue(changed)
            self.assertFalse(samguk._settle_duel_season(db, now2), "멱등 — 같은 시즌 재결산 없음")
            # v2.2.1 마커 보존 — 1회성 초기화가 다시는 실행되지 않는다
            st = db[samguk.DUEL_RANKING_STATE_KEY]
            self.assertEqual(st["reset_version"], "2027-01-01-v1")
            self.assertFalse(samguk._apply_one_time_arena_reset(db), "마커 보존 → v2.2.1 초기화 재실행 0")
            # [v2.10.0] 🚫 천하비무 보상 OFF — 1~7위 전원 보상 0 · 보상 알림 0 (참가상 포함)
            for uid in ("s1", "s2", "s3", "s4", "s5", "s6", "s7"):
                p = db[uid]
                self.assertEqual(p["protect_tickets"], pre[uid]["protect_tickets"], uid + " 파방 보상 0")
                self.assertEqual(p["gold"], pre[uid]["gold"], uid + " 골드 보상 0")
                self.assertEqual(p["food"], pre[uid]["food"], uid + " 군량 보상 0")
                self.assertEqual(p.get("duel_reward_notices") or [], [], uid + " 시즌 보상 알림 없음")
            # 전원 새 시즌 초기화
            for uid, _r, _p in specs:
                p = db[uid]
                self.assertEqual(p["duel_season_key"], "S2")
                self.assertEqual(p["duel_rating"], 1000, f"{uid} 레이팅 1000")
                self.assertEqual(p["duel_peak_rating"], 1000)
                self.assertEqual(p["duel_claimed_ranks"], [])
                self.assertEqual(p["duel_upsets"], 0)
                self.assertEqual(p["general_duel_stats"], {})
                self.assertEqual(p["duel_season_score"], 0)
                self.assertEqual(p["duel_season_plays"], 0)
                self.assertEqual(p["duel_streak"], 0)
            # last_results — 장수·관직 스냅샷 포함 · 비밀 필드 0 · 보상 문구는 '보상 없음 (업데이트 준비 중)'
            lr = db[samguk.DUEL_RANKING_STATE_KEY]["last_results"]
            self.assertEqual(len(lr), 7)
            top = lr[0]
            self.assertEqual(top["name"], "시즌s1")
            self.assertEqual(top["rank"], 1)
            self.assertEqual(top["rating"], 1900)
            self.assertEqual(top["tier_title"], "천하무쌍")
            self.assertEqual(top["general"], "[일품 명장] 관우 Lv.2 +0돌")
            self.assertEqual(top["general_grade"], "일품 명장")
            self.assertEqual(top["upsets"], 1)
            self.assertEqual(top["reward_text"], "보상 없음 (업데이트 준비 중)")
            self.assertEqual(lr[5]["reward_text"], "보상 없음 (업데이트 준비 중)")
            self.assertFalse(lr[5]["eligible"])
            self.assertTrue(lr[6]["eligible"])
            self.assertEqual(lr[6]["general_sprite"], samguk.SPRITE_GENERAL_KEYS["관우"])
            for row in lr:
                for bad in ("seal", "옥새", "gunryeong", "trade", "imperial", "holder"):
                    self.assertNotIn(bad, json.dumps(row, ensure_ascii=False).lower())
            # DUEL_RANK_REWARD_TABLE 자체가 전부 0 (시즌 보상 OFF)
            for rw in samguk.DUEL_RANK_REWARD_TABLE:
                self.assertEqual((rw["tickets"], rw["gold"], rw["food"]), (0, 0, 0))
            for t in samguk.DUEL_RANK_TIERS:
                self.assertEqual((t["tickets"], t["gold"], t["food"]), (0, 0, 0))

    # ── 08: 카톡 '천하비무 랭킹' — 말풍선 1,000자 이하 · 낡은 문구 제거 · 관직/하극상/최강자/3판 규칙 ──
    def test_v230_08_kakao_ranking_bubbles_and_content(self):
        # 13명 시드: 레이팅·관직·장수·전적 다양
        gens = ["여포", "관우", "조운", "장비", "조조", "주유", "황충", "손권", "하후돈", "감녕", "조인", "서황"]
        ratings = [1860, 1650, 1510, 1470, 1310, 1180, 1120, 1050, 1010, 995, 980, 960]
        names = ["왕항형주", "방기여남", "맹항비룡", "육발강동", "장녕하내", "조운상산", "여포군웅",
                 "관우형주", "장비탁군", "마초서량", "주유적벽", "손권건업"]
        for i in range(12):
            uid = f"rk13-{i}"
            self._mk(uid, name=names[i], general=gens[i], level=2)
            self._set(uid, duel_rating=ratings[i], duel_peak_rating=ratings[i] + 10, duel_season_score=ratings[i],
                      duel_season_plays=4 + (i % 3), duel_wins=3, duel_losses=1, duel_streak=1 + (i % 3),
                      duel_upsets=2 if i % 4 == 0 else 0, duel_claimed_ranks=["gyowi", "jungnang"],
                      general_duel_stats={gens[i]: {"wins": 3, "losses": 1, "rating": 1000 + i * 8,
                                                     "streak": 1, "best_streak": 2, "upsets": 1 if i % 5 == 0 else 0}})
        self._mk("rk13-me", name="나자신", general="관우", level=3)
        self._set("rk13-me", duel_rating=1210, duel_peak_rating=1230, duel_season_score=1210,
                  duel_season_plays=5, duel_wins=3, duel_losses=2, duel_streak=1, duel_upsets=1,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"])
        d = self.post("천하비무 랭킹", "rk13-me")
        texts = [o["simpleText"]["text"] for o in d["template"]["outputs"] if "simpleText" in o]
        self.assertTrue(texts)
        self.assertLessEqual(len(texts), 3, "카카오 outputs 최대 3개")
        for b in texts:
            self.assertLessEqual(len(b), 1000, f"말풍선 {len(b)}자 > 1000")
            self.assertTrue(b.strip())
        t = "\n".join(texts)
        for must in ("천하비무 시즌 S1", "장수 관직 랭킹", "내 순위: 6위", "중랑장", "1,210",
                     "하극상 1회", "다음 관직", "종합 관직 순위 (상위 10명)", "1. 👑천하무쌍", "명장별 최강자",
                     "7단계 관직 사다리", "보상 없음 (업데이트 준비 중)",
                     "동점 +18", "연승 스파크", "하극상: 상대 장수 등급", "포기", "1000 미만"):
            self.assertIn(must, t, must)
        for gone in ("파괴방지권 5장 + 2억 G", "1,500만 G + 군량 30석", "출전 3회 이상", "파괴방지권 25장"):
            self.assertNotIn(gone, t, "[v2.10.0] 옛 천하비무 보상 문구 노출 0: " + gone)
        self.assertNotIn("초급 승10", t, "낡은 플랫 점수 문구 제거")
        self.assertNotIn("+50", t)
        # 상위 10명만 — 11위 이름(주유적벽)은 순위표(첫 말풍선)에 없어야 한다
        self.assertNotIn("11. ", t)
        self.assertNotIn("주유적벽", texts[0])
        # 관직 아이콘·등급·레이팅·예상 보상 줄
        self.assertIn("1. 👑천하무쌍 1,860 — 왕항형주", t)

    # ── 09: 전체 데이터 100% 보존 — 무기·강화·재화·장군·화계·영지·옥새·거래·인원 ──
    def test_v230_09_full_data_preservation(self):
        self._mk("keep-a", name="보존갑", general="관우", level=5, stars=2)
        self._mk("keep-b", name="보존을", general="여포", level=3)
        self._set("keep-a",
                  week_score=1200, week_key="2026-W53", territory_week_key="2026-W53",
                  weapon="청룡언월도", tier=2, enhance_level=19,
                  gold=777_777_777, food=456, iron=78, dragon_stone=9, protect_tickets=11,
                  general_tickets=3, fire_date="2026-12-31", fire_count=2, fire_extra_used=1, fire_solved=7,
                  territories={"형주": 10, "강하": 3}, created_at=1234567890,
                  attendance_streak=5, attendance_total=20, craft_xp=320, craft_legend_count=2,
                  mystery_maps=2, duel_rating=1100, duel_peak_rating=1100, duel_season_score=1100,
                  duel_season_plays=1, duel_wins=1, duel_losses=0, duel_streak=0)
        self._set("keep-b", duel_rating=1100, duel_peak_rating=1100, duel_season_score=1100,
                  duel_season_plays=1, duel_wins=1, duel_losses=0)
        def _mut(db):
            db["imperial_seal"] = {"holder_uid": "keep-a", "location": "형주", "last_reward_week": "2099-W01",
                                   "location_version": 3, "shield_until": 0}
            db["territory_shields"] = {"형주": 9999999999}
            db["trade_offers"] = {"OFFER-V230": {"id": "OFFER-V230", "status": "pending", "seller_uid": "keep-a",
                                                 "item_type": "iron", "item_amount": 5, "pay_type": "gold",
                                                 "pay_amount": 5_000_000, "discount_pct": 0, "created_at": self.now,
                                                 "expires_at": self.now + 86400}}
            db["trade_secret"] = "s" * 32
        self.edit_db(_mut)
        # keep-a 가 keep-b 를 꺾어도(레이팅 1100 → +18 = 1118, 승급 보상 없음: 이미 교위 클레임 범위 밖 — 승급 0)
        before_a = self.get_player("keep-a")
        before_b = self.get_player("keep-b")
        self._pvp_match("keep-a", "보존을", win=True)
        # normalize + save + reload 후에도 모든 비천하비무 데이터가 그대로
        self.post("내정보", "keep-a")
        db = samguk.load_db()
        after_a = db["keep-a"]
        after_b = db["keep-b"]
        for k in ("week_key", "territory_week_key", "weapon", "tier", "enhance_level", "iron", "dragon_stone",
                  "general_tickets", "fire_date", "fire_count", "fire_extra_used", "fire_solved", "territories",
                  "created_at", "attendance_streak", "attendance_total", "craft_xp", "craft_legend_count",
                  "mystery_maps", "name", "faction"):
            self.assertEqual(after_a[k], before_a[k], f"keep-a.{k} 보존")
        self.assertEqual(after_a["generals"]["관우"]["stars"], before_a["generals"]["관우"]["stars"], "돌파 보존")
        self.assertEqual(after_a["generals"]["관우"]["level"], before_a["generals"]["관우"]["level"], "레벨 보존")
        self.assertEqual(after_a["generals"]["관우"]["xp"] - before_a["generals"]["관우"]["xp"], samguk.DUEL_PVP_WIN_XP, "승리 장군 XP 만 증가")
        self.assertEqual(after_a["active_general"], before_a["active_general"])
        self.assertEqual(after_a["gold"], before_a["gold"] + samguk.DUEL_PVP_WIN_GOLD, "골드는 승리 보상만 증가")
        self.assertEqual(after_a["protect_tickets"], before_a["protect_tickets"], "파방 변동 없음(승급 없음)")
        self.assertEqual(after_a["food"], before_a["food"])
        self.assertEqual(after_a["duel_rating"], 1000 + (1100 - 1000) + 18 + 3, "1100 + 동점 18 + 하극상 3 = 1121")
        self.assertEqual(after_b, {**before_b, "duel_season_plays": 1, "duel_wins": 1, "duel_season_score": 1100,
                                   "duel_rating": 1100, "duel_peak_rating": 1100, "duel_streak": 0,
                                   "duel_claimed_ranks": [], "duel_upsets": 0, "general_duel_stats": {},
                                   "duel_reward_notices": []}, "수비자는 그대로")
        self.assertEqual(db["imperial_seal"]["holder_uid"], "keep-a")
        self.assertEqual(db["imperial_seal"]["location"], "형주")
        self.assertEqual(db["territory_shields"], {"형주": 9999999999})
        self.assertIn("OFFER-V230", db["trade_offers"])
        self.assertEqual(db["trade_secret"], "s" * 32)
        self.assertEqual(samguk.player_count(db), 2, "players 수 불변(비플레이어 키 제외)")
        # v2.2.1 마커가 없는 새 DB 라도 저장 시 마커가 새겨지며, 결산이 마커를 지우지 않는다
        self.assertEqual(db[samguk.DUEL_RANKING_STATE_KEY].get("reset_version"), samguk.ARENA_RESET_VERSION)
        self.assertEqual(samguk._duel_rating_of(db["keep-a"]), 1121)
        # /health 집계 — arena_score_total 은 레이팅 미러 합
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_score_total"], 1121 + 1100)


# ══════════════════════════════════════════════════════════════════════════════
class TestV240Masterpiece(SamgukTestCase):
    """[v2.4.0] 간소화 정리 에디션 —
    · 의뢰소·토벌·적벽 화계·철강화/숫돌·군량 환전·보급 삭제(짧은 안내 한 줄, 메뉴·튜토리얼·폴백 청소)
    · 내정보 초심플(현재 정보만, 비용·판매가·확률 없음) · 튜토리얼 1말풍선(<=450자)
    · 새 명령 '기록'(내 최근 5전 + 천하 속보 5줄) · Elo 는 기본·연승·하극상만
    · /전장 2탭(천하비무·랭킹) + 얼굴 포커스 초상화/공격 포즈 체구 보정/엠버 오라/대비·줄바꿈 마감
    · /지도·/거래소 는 깔끔하게 유지(배지·초상화 미추가) · 옥새 버그 4건 수정 · 전 데이터 100% 보존.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"  # '/전장'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2026, 12, 31, 23, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ──────────────────────────────────────────────────────────────
    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _give_general(self, uid, gname, stars=1, level=5):
        def _mut(db):
            p = db[uid]
            p.setdefault("generals", {})[gname] = {"stars": stars, "level": level, "xp": 0}
            p["active_general"] = gname
        self.edit_db(_mut)

    def _fresh(self, rating=1000, **fields):
        p = samguk.new_player("테스트", self.now)
        p["duel_rating"] = rating
        p["duel_peak_rating"] = rating
        p.update(fields)
        return p

    def _ctx(self, opp_uid="opp", opp_name="상대", opp_grade="무명", opp_general="무명 도객",
             opp_rating=1000, opp_streak=0):
        return {"opp_uid": opp_uid, "opp_name": opp_name, "opp_rating": opp_rating, "opp_grade": opp_grade,
                "opp_general_key": opp_general, "opp_general_name": opp_general,
                "opp_general_rating": 1000, "opp_streak": opp_streak}

    def _apply_db(self, uid, ctx, won=True, now=None):
        with samguk.DB_LOCK:
            db = samguk.load_db()
            p = db[uid]
            samguk.normalize_player(p, now or self.now)
            res = samguk._duel_apply_ranked_result(p, ctx, won, now or self.now, db=db)
            samguk.save_db(db)
        return res

    def _seed_feed(self, feed):
        def _mut(db):
            st = db.get(samguk.DUEL_RANKING_STATE_KEY)
            if not isinstance(st, dict):
                st = {"last_settled_season": "S1", "last_results": []}
                db[samguk.DUEL_RANKING_STATE_KEY] = st
            st["feed"] = list(feed)
            st["reset_version"] = samguk.ARENA_RESET_VERSION
        self.edit_db(_mut)

    def _seed_seal(self, holder="u1", territory="형주", **extra):
        seal = {"initialized": True, "holder_uid": holder, "territory": territory,
                "location_version": 1, "acquired_at": self.now, "last_moved_at": self.now - 7 * 3600,
                "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
                "history_count": 0, "discoveries": {}}
        seal.update(extra)

        def _mut(db):
            db["imperial_seal"] = seal
        self.edit_db(_mut)

    def _seed_gunryeong(self, uid="u1", pw="pw-2400"):
        self.post("군령 " + pw, uid)
        return self.get_player(uid)["name"], pw

    def _arena_client(self, name, pw):
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()
        self.assertTrue(st.get("ok"))
        return c, st["csrf"]

    # ── 01: '기록' 명령 — 최근 5전 + 천하 속보 5줄, 별칭, 빈 상태, 비밀 0 ──────────
    def test_v240_01_record_command_recent_five_and_feed_top5(self):
        self.post("내정보", "u1")
        self._set("u1", name="은우", duel_recent=[
            {"opp_uid": "u2", "opp_name": "방기·여남", "opp_general": "관우", "opp_grade": "일품 명장", "opp_sprite": "guanyu",
             "won": True, "draw": False, "delta": 30, "is_upset": True, "ts": self.now - 60},
            {"opp_uid": "u3", "opp_name": "왕항·형주", "opp_general": "여포", "opp_grade": "천하무쌍", "opp_sprite": "lubu",
             "won": False, "draw": False, "delta": -18, "is_upset": False, "ts": self.now - 3600},
        ])
        self._seed_feed([
            {"ts": self.now - 10, "type": "promotion", "text": "👑 왕항·형주, [대장군] 승급!"},
            {"ts": self.now - 20, "type": "upset", "text": "⚡ 맹항·비룡, [천하무쌍] 여포 격파! 하극상 +9"},
            {"ts": self.now - 30, "type": "champion", "text": "🏆 새 [조운] 최강자 탄생 — 맹항·비룡!"},
            {"ts": self.now - 40, "type": "streak", "text": "🔥 육발·강동, 3연승 질주!"},
            {"ts": self.now - 50, "type": "promotion", "text": "👑 다섯째 속보"},
            {"ts": self.now - 60, "type": "promotion", "text": "👑 여섯째 속보(표시 제외)"},
            {"ts": self.now - 70, "type": "promotion", "text": "👑 일곱째 속보(표시 제외)"},
        ])
        r = self.post("기록", "u1")
        t = self.all_text(r)
        self.assertLessEqual(len(t), 1000)
        self.assertIn("기록 — 최근 전적 · 천하 속보", t)
        self.assertIn("내 최근 5전", t)
        self.assertIn("• 승 vs 방기·여남(관우) +30 ⚡하극상", t)
        self.assertIn("• 패 vs 왕항·형주(여포) -18", t)
        self.assertIn("📰 천하 속보", t)
        for must in ("왕항·형주, [대장군] 승급!", "하극상 +9", "새 [조운] 최강자 탄생", "3연승 질주!", "다섯째 속보"):
            self.assertIn(must, t, must)
        self.assertNotIn("여섯째 속보", t, "속보는 최신 5줄만")
        self.assertNotIn("일곱째 속보", t)
        self.assertIn("'내정보'", t); self.assertIn("'천하비무 랭킹'", t); self.assertIn("'/전장'", t)
        labels = [q["label"] for q in r["template"].get("quickReplies", [])]
        self.assertEqual(labels, ["내정보", "천하비무 랭킹", "천하비무", "/전장"])
        outputs = r["template"]["outputs"]
        self.assertTrue(1 <= len(outputs) <= 3)
        for o in outputs:
            if "simpleText" in o:
                self.assertLessEqual(len(o["simpleText"]["text"]), 1000)
        raw = json.dumps(r, ensure_ascii=False)
        for bad in ("옥새", "전국", "인장", "imperial", "seal", "holder", "discoveries", "fatigue", "gunryeong"):
            self.assertNotIn(bad, raw, bad)
        # 별칭 모두 동일
        for alias in ("속보", "전장기록", "이력", "활동기록", "/기록"):
            self.assertEqual(self.all_text(self.post(alias, "u1")), t, alias)
        # 빈 상태 — 신규 플레이어
        self.post("내정보", "u-new")
        t_empty = self.all_text(self.post("기록", "u-new"))
        self.assertIn("아직 유저 대결 기록이 없습니다", t_empty)
        self.assertNotIn("옥새", t_empty)
        self.assertIn("📰 천하 속보", t_empty, "속보는 글로벌 — 최신 5줄 유지")

    # ── 02: Elo 는 기본·연승·하극상만 (현상금·설욕 제거) + 속보는 조용히 기록 ──────
    def test_v240_02_elo_simple_and_silent_feed_recording(self):
        self.assertFalse(hasattr(samguk, "duel_bounty_bonus"), "현상금 보너스 제거")
        for gone in ("DUEL_BOUNTY_STREAK_MIN", "DUEL_BOUNTY_LOW", "DUEL_BOUNTY_HIGH", "DUEL_REVENGE_BONUS"):
            self.assertFalse(hasattr(samguk, gone), gone)
        d = samguk.calc_duel_rating_delta(1149, 1860, "일품 명장", "천하무쌍", True, 2)
        self.assertEqual((d["base"], d["streak_bonus"], d["underdog_bonus"], d["total_delta"]), (34, 6, 3, 43))
        self.assertTrue(d["is_upset"])
        for gone_key in ("bounty_bonus", "revenge_bonus", "is_bounty", "is_revenge"):
            self.assertNotIn(gone_key, d, "Elo 델타에 현상금·설욕 필드 없음")
        l = samguk.calc_duel_rating_delta(1000, 1000, "무명", "무명", False, 0)
        self.assertEqual((l["total_delta"], l["streak_bonus"], l["underdog_bonus"], l["is_upset"]), (-18, 0, 0, False))
        # 설욕·현상금 없이 1149 + 43 = 1192
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._give_general("u1", "관우"); self._give_general("u2", "여포")
        self._set("u1", name="맹항·비룡", duel_rating=1149, duel_peak_rating=1160, duel_season_plays=2,
                  duel_season_score=1149, duel_streak=2, duel_claimed_ranks=["gyowi", "hyangyong"],
                  duel_h2h={"u2": {"w": 0, "l": 2}})
        self._set("u2", name="왕항·형주", duel_rating=1860, duel_peak_rating=1860, duel_streak=4)
        self._seed_feed([])
        before_keys = set(self.load_save().keys())
        res = self._apply_db("u1", self._ctx(opp_uid="u2", opp_name="왕항·형주", opp_grade="천하무쌍",
                                             opp_general="여포", opp_rating=1860, opp_streak=4), won=True)
        self.assertEqual(res["after"], 1192, "1149 + 기본34 + 연승6 + 하극상3 = 1192 (현상금·설욕 없음)")
        self.assertEqual([x["title"] for x in res["promotions"]], ["중랑장"])
        for gone_key in ("bounty_bonus", "revenge_bonus", "is_bounty", "is_revenge", "opp_streak"):
            self.assertNotIn(gone_key, res, "정산 반환에 현상금·설욕 없음")
        db = self.load_save()
        self.assertEqual(set(db.keys()), before_keys, "새 최상위 DB 키 없음")
        self.assertNotIn("arena_feed", db)
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        self.assertEqual(st.get("reset_version"), samguk.ARENA_RESET_VERSION)
        feed = st["feed"]
        texts = [x["text"] for x in feed]
        joined = "\n".join(texts)
        self.assertTrue(any("승급" in x and "중랑장" in x and "맹항·비룡" in x for x in texts), texts)
        self.assertTrue(any("하극상 +3" in x and "여포" in x for x in texts), texts)
        self.assertTrue(any("최강자 탄생" in x and "관우" in x for x in texts), texts)
        self.assertTrue(any("3연승" in x for x in texts), texts)
        for gone in ("현상금", "설욕", "연승 저지", "복수"):
            self.assertNotIn(gone, joined, "속보에 현상금·설욕 없음: " + gone)
        raw_feed = json.dumps(st, ensure_ascii=False)
        for bad in ("옥새", "전국", "인장", "imperial", "seal", "holder", "discoveries", "fatigue", "mystery"):
            self.assertNotIn(bad, raw_feed, bad)
        # 최근 5전은 조용히 기록(현상금·설욕 필드 없이)
        p = db["u1"]
        self.assertEqual(len(p["duel_recent"]), 1)
        rec = p["duel_recent"][0]
        self.assertEqual((rec["opp_name"], rec["delta"], rec["won"], rec["is_upset"]), ("왕항·형주", 43, True, True))
        for gone_key in ("is_bounty", "is_revenge", "bounty_bonus", "revenge_bonus"):
            self.assertNotIn(gone_key, rec, "최근 전적에 현상금·설욕 필드 없음")
        self.assertEqual(p["duel_h2h"]["u2"], {"w": 1, "l": 2}, "H2H 내부 기록은 조용히 유지")
        # 최근 5전/ H2H 상한 유지
        for i in range(6):
            self._apply_db("u1", self._ctx(opp_uid=f"x{i}", opp_name=f"상대{i}", opp_rating=1200), won=False)
        self.assertEqual(len(self.get_player("u1")["duel_recent"]), samguk.DUEL_RECENT_MAX)
        q = self._fresh(1000)
        for i in range(22):
            samguk._duel_apply_ranked_result(q, self._ctx(opp_uid=f"r{i}", opp_name=f"상대{i}"), True, self.now)
        self.assertEqual(len(q["duel_h2h"]), samguk.DUEL_H2H_MAX_RIVALS)
        # 속보 25개 상한 + 최신이 앞
        with samguk.DB_LOCK:
            db2 = samguk.load_db()
            for i in range(30):
                samguk._arena_feed_push(db2, "news", f"속보 {i}", self.now + i)
            samguk.save_db(db2)
        feed2 = self.load_save()[samguk.DUEL_RANKING_STATE_KEY]["feed"]
        self.assertEqual(len(feed2), samguk.ARENA_FEED_MAX)
        self.assertEqual(feed2[0]["text"], "속보 29")
        self.assertEqual(feed2[-1]["text"], "속보 5")

    # ── 03: 카톡 웹훅 한 판 — 속보 기록은 조용히, 연습 수련은 새 필드·속보 무영향 ──
    def test_v240_03_webhook_pvp_feed_and_practice_no_side_effects(self):
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._give_general("u1", "관우"); self._give_general("u2", "여포")
        self._set("u1", name="은우", duel_rating=1000, duel_peak_rating=1000, duel_date=samguk.kst_date_str(self.now),
                  duel_count=0, duel_ai_daily_date=samguk.kst_date_str(self.now), duel_ai_daily_count=0)
        self._set("u2", name="왕항·형주", duel_rating=1000, duel_peak_rating=1000)
        self._seed_feed([])
        # 연습 수련(초급) 승리 — 최근 5전·H2H·속보에 아무것도 남지 않는다
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db["u1"]; samguk.normalize_player(p, self.now)
            ok, view = samguk.start_duel(db, p, "u1", self.now, tier_key="초급")
            self.assertTrue(ok, view)
            p["duel_session"]["enemy_hp"] = 1; p["duel_session"]["enemy_intent"] = "방비"
            samguk.save_db(db)
        self.rng(0.5)
        with samguk.DB_LOCK:
            db = samguk.load_db(); p = db["u1"]; samguk.normalize_player(p, self.now)
            ok, ev = samguk.duel_round(p, "강격", self.now, db=db)
            samguk.save_db(db)
        self.assertTrue(ok and ev["result"] == "win")
        p = self.get_player("u1")
        self.assertEqual(p["duel_recent"], [])
        self.assertEqual(p["duel_h2h"], {})
        self.assertEqual(self.load_save()[samguk.DUEL_RANKING_STATE_KEY]["feed"], [])
        # 카톡 웹훅 유저 대결 1판 — 세션 튜닝 후 승리 → 속보·최근 전적 기록
        self.post("천하비무 왕항·형주", "u1")
        def _tune(db):
            s = db["u1"]["duel_session"]
            s["enemy_hp"] = 1; s["enemy_intent"] = "방비"; s["enemy_qi"] = 0
        self.edit_db(_tune)
        self.rng(0.5)
        txt = self.all_text(self.post("강격", "u1"))
        self.assertIn("관직 Elo", txt)
        self.assertIn("기본 +18", txt)
        self.assertNotIn("현상금", txt); self.assertNotIn("설욕", txt)
        db = self.load_save()
        p1, p2 = db["u1"], db["u2"]
        self.assertEqual(p1["duel_rating"], 1021, "기본 +18 + 하극상 +3 (일품 관우 vs 천하무쌍 여포)")
        self.assertEqual(len(p1["duel_recent"]), 1)
        self.assertEqual(p1["duel_recent"][0]["opp_name"], "왕항·형주")
        self.assertTrue(p1["duel_recent"][0]["won"])
        self.assertEqual(p1["duel_h2h"]["u2"], {"w": 1, "l": 0})
        # 카톡 유저 대결은 스냅샷 상대 — 상대 기록은 상대가 직접 대결할 때/실시간 방에서 갱신된다
        self.assertEqual(p2["duel_recent"], [])
        self.assertEqual(p2["duel_h2h"], {})
        self.assertEqual(p2["duel_rating"], 1000)
        feed = db[samguk.DUEL_RANKING_STATE_KEY]["feed"]
        self.assertTrue(feed and any("은우" in x["text"] for x in feed), feed)
        # 기록 명령으로 방금 판이 보인다
        rec_txt = self.all_text(self.post("기록", "u1"))
        self.assertIn("• 승 vs 왕항·형주(여포) +21 ⚡하극상", rec_txt)
        self.assertIn("은우", rec_txt)

    # ── 04: 내정보 초심플 — 현재 정보만, 비용·판매가·확률·안내·튜토리얼 없음 ──────
    def test_v240_04_info_super_slim_current_only(self):
        self.post("내정보", "u-info")
        self._give_general("u-info", "관우")
        self._set("u-info", name="은우", faction="촉(蜀)", gold=12_345_678, food=32, iron=7, dragon_stone=3,
                  protect_tickets=2, general_tickets=4, troops=45, week_score=77, territories={"형주": 2, "익주": 1},
                  weapon="청룡언월도", tier=2, enhance_level=11, duel_rating=1210, duel_peak_rating=1230,
                  duel_season_plays=5, duel_season_score=1210, duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"],
                  whetstone_bonus=3.0)
        r = self.post("내정보", "u-info")
        t = self.all_text(r)
        self.assertLessEqual(len(t), 1000)
        self.assertEqual(len([o for o in r["template"]["outputs"] if "simpleText" in o]), 1, "내정보는 말풍선 1개")
        self.assertEqual(len(r["template"]["outputs"]), 1, "내정보는 카드 없이 텍스트만")
        for must in ("은우 · 촉(蜀)", "청룡언월도 (2티어 +11강)", "대표 장군: [일품 명장] 관우",
                     "관직: ⚔️ 중랑장 · 1,210점", "💰 골드 12,345,678금 (1,234만 5,678 골드) · 🌾 군량 32석",
                     "🛡️ 파괴방지권 2장 · 🎫 소환권 4장", "⚔️ 병력 45명 · 🏰 영지 2곳 · 🏳️ 주간 점수 77점"):
            self.assertIn(must, t, must)
        for banned in ("다음 강화", "강화 비용", "강화비용", "판매 비용", "판매비용", "판매가", "판매 금액", "확률",
                       "도전:", "파방:", "최초 파괴 방어", "의뢰", "토벌", "화계", "보급", "철강화", "숫돌", "군량 환전",
                       "장군 소환권", "장착 검", "스킬",
                       "현철", "용린석", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(banned, t, f"내정보에 '{banned}' 금지")
        self.assertNotIn("3.0%p", t, "기존 숫돌 효과 수치는 내정보에 표시하지 않음")
        labels = [q["label"] for q in r["template"].get("quickReplies", [])]
        self.assertEqual(labels, [q["label"] for q in samguk.default_quick_replies()])
        # 장군 없음 · 미배치
        self.post("내정보", "u-plain")
        t2 = self.all_text(self.post("내정보", "u-plain"))
        self.assertIn("미배치", t2)
        self.assertNotIn("대표 장군", t2, "대표 장군은 있을 때만 1줄")
        self.assertNotIn("다음 강화", t2)
        self.assertNotIn("판매가", t2)

    # ── 05: 삭제 명령 12종 안내 + 메뉴/튜토리얼/폴백 청소 + 유지 기능 정상 ──────────
    def test_v240_05_removed_commands_menus_clean_and_kept_features_intact(self):
        """[v2.4.0 → v2.5.0] 정리 명령 전부 짧은 안내 한 줄 + 메뉴·튜토리얼·폴백 청소 + 유지 기능 정상."""
        self.post("내정보", "u-del")
        self._set("u-del", gold=200_000_000, troops=200, food=300, iron=50, dragon_stone=10,
                  mystery_maps=1, enhance_level=5)
        self.post("내정보", "u-del")  # 정규화 1회 반영 후 스냅샷
        removed = ("의뢰", "의뢰소", "일일의뢰", "순찰", "수주", "의뢰 1", "의뢰 5", "군량 의뢰", "군량의뢰",
                   "토벌", "토벌 초급", "토벌 중급", "토벌 상급", "군량 토벌", "군량토벌", "보스", "던전",
                   "화계", "적벽", "적벽 화계", "적벽화계", "화계 추가", "화계추가", "적벽추가",
                   "연환계", "위장퇴각", "기우제", "화공", "수공", "매복",
                   "철강화", "현철강화", "무료강화", "철파방강화", "파방철강화",
                   "숫돌", "연마", "대장간 숫돌", "대장간숫돌",
                   "군량 환전", "군량환전", "보급", "일일보급", "군량보급", "군자금", "보급로", "보급선",
                   # [v2.5.0] 2차 간소화
                   "전쟁", "전쟁 테스트", "연습전", "전쟁 연습", "연습",
                   "약탈", "약탈 3", "약탈 형주",
                   "병종", "편성", "병력현황", "병력 재배치", "재배치", "병종 초기화", "병력 초기화",
                   "창병", "창병 10", "방패병 10", "궁수 10", "창병 전부",
                   "채굴", "광산", "제련", "대장간", "현철")
        before = json.dumps(self.get_player("u-del"), sort_keys=True)
        for cmd in removed:
            r = self.post(cmd, "u-del")
            t = self.all_text(r)
            self.assertEqual(t, samguk.REMOVED_FEATURE_TEXT, cmd)
            self.assertNotIn("의뢰소", t); self.assertNotIn("화계", t)
            self.assertEqual(self.cards(r), [], cmd)
            labels = [q["label"] for q in r["template"].get("quickReplies", [])]
            self.assertEqual(labels, ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
        self.assertEqual(json.dumps(self.get_player("u-del"), sort_keys=True), before, "삭제 명령은 상태를 바꾸지 않는다")
        # 메뉴·튜토리얼·폴백·기본 빠른답장 어디에도 삭제 기능 이름이 없다
        banned_menu = ("의뢰", "토벌", "화계", "적벽", "철강화", "철파방", "숫돌", "군량 환전", "보급",
                       "전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성", "병종")
        menu_texts = {
            "군량": self.all_text(self.post("군량", "u-del")),
            "대장간": self.all_text(self.post("대장간", "u-del")),
            "튜토리얼": self.all_text(self.post("튜토리얼", "u-del")),
            "폴백": self.all_text(self.post("알수없는명령", "u-del")),
            "출석": self.all_text(self.post("출석", "u-del")),
            "방지권": self.all_text(self.post("방지권", "u-del")),
            "병력": self.all_text(self.post("병력", "u-del")),
            "내정보": self.all_text(self.post("내정보", "u-del")),
        }
        for name, txt in menu_texts.items():
            for bad in banned_menu:
                self.assertNotIn(bad, txt, f"{name} 응답에 삭제 기능 '{bad}' 잔재")
        qr_joined = " ".join(q["label"] for q in samguk.default_quick_replies())
        for bad in banned_menu:
            self.assertNotIn(bad, qr_joined, "기본 퀵리플라이 잔재: " + bad)
        # 군량 메뉴 — 군량 병력·장군 훈련·파방제작 셋뿐, 대장간은 정리 안내(비밀 광고 없음)
        mt = menu_texts["군량"]
        self.assertIn("1) 군량 병력", mt); self.assertIn("2) 장군 훈련", mt); self.assertIn("3) 파방제작", mt)
        self.assertTrue(any("파방제작" in q["label"] for q in self.post("군량", "u-del")["template"]["quickReplies"]))
        ft = menu_texts["대장간"]
        self.assertEqual(ft, samguk.REMOVED_FEATURE_TEXT)
        self.assertNotIn("낡은 지도", ft)
        # 튜토리얼 — [v2.8.1] 정확히 2개 말풍선, 각 1,000자 이내
        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2)
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        self.assertEqual(len(self.post("튜토리얼", "u-del")["template"]["outputs"]), 3, "카드 1 + 말풍선 2")
        # 유지 기능 — 정상 동작(삭제 안내 아님)
        for cmd in ("출석", "검강화", "파방강화", "검판매", "진급", "모병", "병력", "영지목록", "영지쟁탈",
                    "미션", "확률표", "랭킹", "군량", "군량 병력", "둔전", "파방제작",
                    "장군", "장군 소환", "장군 훈련", "환생", "천하비무", "천하비무 랭킹", "기록", "명장 공방",
                    "공방", "거래소", "/지도", "/전장"):
            r = self.post(cmd, "u-del")
            self.assertEqual(r.status_code if hasattr(r, "status_code") else 200, 200, cmd)
            self.assertNotEqual(self.all_text(r).strip(), samguk.REMOVED_FEATURE_TEXT, f"유지 기능 '{cmd}' 이 삭제 안내로 오라우팅")
        # 비밀 낡은 지도 제작/펼치기 — 새 비용(골드 2,000만 + 군량 40석)으로 그대로 동작
        self.set_player("u-del", gold=20_000_000, food=40, dragon_stone=2, iron=50, mystery_maps=0)
        self.assertIn("오래된 비단지도를 손에 넣었습니다", self.all_text(self.post("지도 제작", "u-del")))
        p = self.get_player("u-del")
        self.assertEqual(p["mystery_maps"], 1)
        self.assertEqual((p["gold"], p["food"]), (0, 0))
        self.assertEqual((p["dragon_stone"], p["iron"]), (2, 50), "기존 현철·용린석 데이터 보존")
        fold_t = self.all_text(self.post("지도 펼치기", "u-del"))
        self.assertIn("인장", fold_t, "보유자 본인 — 품속에서 붉은 기운이 어른거린다")
        self.assertNotIn("옥새", fold_t)

    # ── 06: 얼굴 포커스 맵 29종 + 공격 포즈 체구 보정(PIL 경계 실측) ──────────────
    def test_v240_06_portrait_map_covers_all_sprites_and_atk_scale_from_pil(self):
        keys = list(samguk.SPRITE_IDLE_KEYS)
        self.assertEqual(len(keys), 29)
        self.assertEqual(set(samguk.SPRITE_PORTRAIT_POS.keys()), set(keys), "모든 스프라이트 얼굴 포커스 맵 커버")
        for k in keys:
            cx, cy = samguk.SPRITE_PORTRAIT_POS[k]
            self.assertTrue(0.25 <= cx <= 0.75, f"{k} cx {cx}")
            self.assertTrue(0.08 <= cy <= 0.32, f"{k} cy {cy} — 머리 영역")
        # v2.2.0 에서 휘두를 때 체구가 작아 보이던 위연·장료·하후돈·허저 — 더 이상 줄지 않는다
        for k in keys:
            self.assertTrue(0.99 <= samguk.SPRITE_ATK_SCALE[k] <= 1.01, f"{k} atk 체구 보정")
            self.assertTrue(0.2 < samguk.SPRITE_ATK_FOOT_AX[k] < 0.8, f"{k} atk 발 기준점")
        for k in ("weiyan", "zhangliao", "xiahoudun", "xuchu", "guanyu", "dianwei", "xunyu"):
            self.assertGreaterEqual(samguk.SPRITE_ATK_SCALE[k], 0.99)
        if getattr(samguk, "PIL_AVAILABLE", False):
            from PIL import Image
            import numpy as np
            for k in keys:
                hs = []
                for suf in ("", "_atk"):
                    im = Image.open(os.path.join(samguk.SPRITE_IMG_DIR, k + suf + ".webp")).convert("RGBA")
                    al = np.array(im)[:, :, 3]
                    ys, _xs = np.where(al > 40)
                    hs.append(int(ys.max() - ys.min() + 1))
                ratio = hs[0] / float(hs[1])
                self.assertLessEqual(abs(samguk.SPRITE_ATK_SCALE[k] - ratio), 0.01,
                                     f"{k}: PIL 높이 비 {ratio:.4f} vs SPRITE_ATK_SCALE {samguk.SPRITE_ATK_SCALE[k]}")
                im2 = Image.open(os.path.join(samguk.SPRITE_IMG_DIR, k + "_atk.webp")).convert("RGBA")
                al2 = np.array(im2)[:, :, 3]
                H, W = al2.shape
                ys2, _ = np.where(al2 > 40)
                y0, y1 = ys2.min(), ys2.max()
                band = al2[y1 - int((y1 - y0) * 0.12):y1 + 1, :] > 40
                _yy, xx = np.where(band)
                foot = xx.mean() / float(W)
                self.assertLessEqual(abs(samguk.SPRITE_ATK_FOOT_AX[k] - foot), 0.008, f"{k} 발 기준점 오차")
        # /전장 HTML 이 얼굴 포커스 맵을 그대로 쓰는지 확인
        self.post("내정보", "u-p")
        name, pw = self._seed_gunryeong("u-p", "pw-2400")
        c, _ = self._arena_client(name, pw)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        for must in ("var SPRITE_PORTRAIT_POS = {", '"guanyu": [0.5, 0.24]', '"lubu": [0.53, 0.25]',
                     "function portraitStyle(key)", "function portraitHtml(key, sizeCls)",
                     "height:600%", ".portrait img { position:absolute;"):
            self.assertIn(must, page, must)
        # 캔버스 초상화도 얼굴 중심 좌표를 사용 (구석 top 고정 아님)
        self.assertIn("var info = portraitInfo(key, img);", page)
        self.assertIn("if (pp) { info = { cx: pp[0], cy: pp[1] }; }", page)
        self.assertIn("addEmberAura(dPx, rec.dy, sH * 0.42, 620)", page, "네온 링 → 금·엠버 오라")
        self.assertNotIn("addRing(dPx, rec.dy, 8, sH * 0.40, pal.main, 420, 2.2)", page)

    # ── 07: /전장 깔끔 2탭 · 군더더기 UI 제거 · 카톡 랭킹 정리 ──────────────────
    def test_v240_07_arena_clean_two_tabs_and_no_clutter(self):
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._give_general("u1", "관우"); self._give_general("u2", "여포")
        self._set("u1", name="은우", faction="촉(蜀)", duel_rating=1189, duel_peak_rating=1200, duel_season_plays=6,
                  duel_season_score=1189, duel_wins=5, duel_losses=2, duel_streak=1, duel_upsets=2,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"], duel_h2h={"u2": {"w": 1, "l": 2}},
                  duel_recent=[{"opp_uid": "u2", "opp_name": "왕항·형주", "opp_general": "여포", "opp_grade": "천하무쌍",
                                "opp_sprite": "lubu", "won": False, "draw": False, "delta": -22, "is_upset": False,
                                "ts": self.now - 300}])
        self._set("u2", name="왕항·형주", faction="위(魏)", duel_rating=1860, duel_peak_rating=1880, duel_season_plays=12,
                  duel_season_score=1860, duel_streak=4, duel_claimed_ranks=["gyowi", "hyangyong", "jungnang", "jinbuk", "sabang"])
        self._seed_feed([
            {"ts": self.now - 60, "type": "promotion", "text": "👑 왕항·형주, [대장군] 승급!"},
            {"ts": self.now - 120, "type": "upset", "text": "⚡ 맹항·비룡, [천하무쌍] 여포 격파! 하극상 +9"},
        ])
        name, pw = self._seed_gunryeong("u1", "pw-2400")
        c, csrf = self._arena_client(name, pw)
        st = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertNotIn("feed", st, "/전장 상태에 천하 속보 없음")
        self.assertNotIn("fire", st, "/전장 상태에 화계 없음")
        self.assertEqual(set(st["leaderboard"]["my"].keys()), {"rank", "placed", "rating", "peak_rating", "wins", "losses",
                                                               "win_rate", "plays", "streak", "upsets", "tier",
                                                               "claimed", "claimed_keys", "expected_reward_text",
                                                               "expected_reward_title"}, "내 랭킹 카드에 자랑·최근 패널 필드 없음")
        opp = [x for x in st["players"] if x["name"] == "왕항·형주"][0]
        self.assertEqual(set(opp.keys()), {"name", "faction", "general", "ws_label", "rating", "placed", "tier_title",
                                           "tier_icon", "tier_color", "general_grade", "upset_bonus", "upset_hint"},
                         "상대 칩은 깔끔하게(직관 등급·레이팅·하극상 힌트만)")
        self.assertEqual(opp["upset_hint"], "하극상 +3")
        raw = json.dumps(st, ensure_ascii=False)
        for bad in ("옥새", "전국", "인장", "imperial_seal", "gunryeong_hash", "gunryeong_salt", "trade_secret",
                    "discoveries", "holder", "fatigue"):
            self.assertNotIn(bad, raw, bad)
        # /전장 HTML — 2탭 + 깔끔한 화면 + 보이지 않는 마감(얼굴 초상화·대비·줄바꿈)
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        for must in ('id="tabDuel"', 'id="tabRank"', "⚔️ 천하비무", "🏆 랭킹", "tabs tabs2",
                     "secRank", "rankSubOverall", "rankSubChamp", "rankSubTab.on { color:#1a1208 !important;",
                     "word-break: keep-all", "overflow-wrap: break-word", "white-space:nowrap",
                     ".portrait.s28", ".portrait.s46", "portraitHtml(r.general_sprite, 's28')", "portraitHtml(_cskey, 's46')",
                     "SPRITE_PORTRAIT_POS", "addEmberAura", "삼국의 서막 v2.10.1"):
            self.assertIn(must, page, must)
        self.assertEqual(page.count('data-tab='), 2, "탭은 정확히 2개")
        for gone in ("tabFire", "secFire", "fireCanvas", "bFireStart", "적벽 화계", "적벽 화공",
                     "feedStrip", "천하 속보", "feedLine", "rankRecent", "최근 5전 전적", "숙적 · 상대전적",
                     "bragBtn", "자랑 카드 복사", "copyBrag", "toast", "pcH2h", "pcBounty", "현상금", "설욕",
                     "is_bounty", "is_revenge", "h2h_text", "bounty_text", "renderFire", "doFireMove"):
            self.assertNotIn(gone, page, "제거 대상 잔재: " + gone)
        for banned_cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "cdnjs", "<script src"):
            self.assertNotIn(banned_cdn, page, banned_cdn)
        # 카톡 랭킹 — 속보를 얹지 않고 '기록' 명령으로 안내(1줄) / 말풍선 3개 이하·1,000자 이하
        d = self.post("천하비무 랭킹", "u1")
        texts = [o["simpleText"]["text"] for o in d["template"]["outputs"] if "simpleText" in o]
        self.assertTrue(1 <= len(texts) <= 3)
        joined = "\n".join(texts)
        self.assertLessEqual(max(len(x) for x in texts), 1000)
        self.assertIn("'기록' 명령으로 확인", joined)
        for gone in ("📰", "최신 3", "현상금:", "설욕:", "현상금 +", "설욕 +"):
            self.assertNotIn(gone, joined, "카톡 랭킹에 속보·현상금·설욕 없음: " + gone)
        self.assertEqual(joined.count("'기록'"), 1, "속보 대신 '기록' 안내 한 줄만")
        # Elo 구성 문자열은 기본·연승·하극상만
        bd = samguk._duel_rating_breakdown({"base": 34, "streak_bonus": 6, "underdog_bonus": 3,
                                            "bounty_bonus": 5, "revenge_bonus": 4})
        self.assertEqual(bd, "기본 +34 · 연승 +6 · 하극상 +3")
        lines = "\n".join(samguk._duel_rating_lines({"rating": {
            "before": 1149, "after": 1192, "delta": 43, "base": 34, "streak_bonus": 6, "underdog_bonus": 3,
            "is_upset": True, "opp_grade": "천하무쌍", "grade_gap": 1, "is_bounty": True, "is_revenge": True,
            "bounty_bonus": 5, "revenge_bonus": 4, "opp_name": "왕항·형주", "opp_streak": 4,
            "tier": {"title": "중랑장", "icon": "⚔️", "next_title": None}, "peak": 1192}}))
        self.assertNotIn("현상금", lines); self.assertNotIn("설욕", lines)
        self.assertIn("하극상", lines)

    # ── 08: /지도 · /거래소 는 깔끔 유지(배지·초상화 미추가) + 비밀 누설 0 ──────────
    def test_v240_08_map_and_market_clean_no_leaks(self):
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._give_general("u1", "관우")
        self._set("u1", name="은우", faction="촉(蜀)", territories={"형주": 3},
                  duel_rating=1189, duel_peak_rating=1200, duel_season_plays=5, duel_season_score=1189,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"])
        self._set("u2", name="왕항·형주", faction="위(魏)", territories={"남양": 2},
                  duel_rating=1860, duel_peak_rating=1860, duel_season_plays=12, duel_season_score=1860,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang", "jinbuk", "sabang", "daejanggun", "cheonha"])
        def _seal(db):
            db["imperial_seal"] = {"initialized": True, "holder_uid": "u2", "territory": "남양",
                                   "location_version": 3, "acquired_at": self.now, "last_moved_at": self.now,
                                   "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
                                   "history_count": 1, "discoveries": {"u1": {"location_version": 3}}}
        self.edit_db(_seal)
        banned = ("옥새", "전국", "인장", "imperial_seal", "holder", "seal", "discoveries", "fatigue", "mystery")
        rmap = self.client.get("/지도", headers=BASE_HEADERS)
        self.assertEqual(rmap.status_code, 200)
        mh = rmap.get_data(as_text=True)
        for bad in banned:
            self.assertNotIn(bad, mh, f"/지도 누설: {bad}")
        # v2.3.0 깔끔한 지도 유지 — 관직 배지·장수 초상화·보급 기여 없음
        for gone in ("rankTag", "ownerRow", "/img/sprite/", "주력 장군:", "영지 보급 기여", "보급 기본 500만"):
            self.assertNotIn(gone, mh, "/지도에 남으면 안 될 것: " + gone)
        self.assertIn("점령군: <b", mh)
        self.assertIn("은우", mh); self.assertIn("왕항·형주", mh)
        self.assertIn("영지 강화 1회 1,000만 골드 고정", mh)
        self.assertEqual(mh.count("무주지 (미점령)"), 13, "점령 2곳 / 미점령 13곳")
        # /거래소 — 로그인 후 받은 제안. 관직 배지 없음, 비밀 누설 0
        self._seed_gunryeong("u1", "pw-2400")
        with samguk.DB_LOCK:
            db = samguk.load_db()
            for k in ("u1", "u2"):
                samguk.normalize_player(db[k], self.now)
            db["u2"]["protect_tickets"] = max(5, db["u2"].get("protect_tickets", 0))
            db["u2"]["gold"] = max(50_000_000, db["u2"].get("gold", 0))
            ok, code, off = samguk.create_trade_offer(db, "u2", "4", "sell", "은우", "0", self.now)
            self.assertTrue(ok, code)
            samguk.save_db(db)
        c = samguk.app.test_client()
        r = c.post("/거래소/login", data={"name": "은우", "password": "pw-2400"}, headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        mkt = c.get("/거래소", headers=BASE_HEADERS)
        self.assertEqual(mkt.status_code, 200)
        th = mkt.get_data(as_text=True)
        for bad in banned + ("gunryeong_hash", "gunryeong_salt", "trade_secret"):
            self.assertNotIn(bad, th, f"/거래소 누설: {bad}")
        for gone in ("rankTag", "whoRank", "천하무쌍", "중랑장"):
            self.assertNotIn(gone, th, "거래소에 관직 배지 없음: " + gone)
        self.assertIn("왕항·형주", th)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            off = db["trade_offers"]
            off0 = off[0] if isinstance(off, list) else list(off.values())[0]
            view = samguk._trade_offer_view(off0, "u1", self.now)
        self.assertNotIn("other_badge", view)

    # ── 09: 옥새 버그 4건 수정(중복 소모·승률 하한·패배 추적 버튼·은닉 UX/자동 은닉) ──
    def test_v240_09_four_seal_bugfixes(self):
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._set("u1", name="은우", faction="촉(蜀)", gold=100_000_000, troops=100,
                  territories={"형주": 2, "익주": 1}, mystery_maps=2, food=50)
        self._set("u2", name="왕항·형주", faction="위(魏)", gold=50_000_000, troops=100, mystery_maps=2)
        self._seed_seal(holder="u1", territory="형주")
        # (1) 첫 열기 — 지도 1장 소모 + 흔적 공개
        t1 = self.all_text(self.post("지도 펼치기", "u2"))
        self.assertIn("[형주]", t1); self.assertIn("은우", t1); self.assertNotIn("옥새", t1)
        self.assertEqual(self.get_player("u2")["mystery_maps"], 1)
        # 같은 위치 버전 재열기 — 낡은 지도 중복 소모 금지
        r2 = self.post("지도 펼치기", "u2")
        t2 = self.all_text(r2)
        self.assertIn("소모되지 않았습니다", t2)
        self.assertIn("[형주]", t2); self.assertIn("은우", t2); self.assertNotIn("옥새", t2)
        self.assertEqual(self.get_player("u2")["mystery_maps"], 1, "같은 흔적 재열기 — 지도 소모 0")
        labels = [q["label"] for q in r2["template"].get("quickReplies", [])]
        self.assertIn("흔적 추적", labels)
        for alias in ("비도 해독", "봉인 해제", "지도 확인"):
            ta = self.all_text(self.post(alias, "u2"))
            self.assertIn("소모되지 않았습니다", ta, alias)
            self.assertEqual(self.get_player("u2")["mystery_maps"], 1, alias)
        # 위치 버전이 바뀌면 다시 소모하고 새 흔적 공개
        def _bump(db):
            db["imperial_seal"]["location_version"] = 2
        self.edit_db(_bump)
        t3 = self.all_text(self.post("지도 펼치기", "u2"))
        self.assertIn("[형주]", t3)
        self.assertEqual(self.get_player("u2")["mystery_maps"], 0, "새 버전은 정상 1장 소모")
        # (2) seal_win_chance 하한 20% — 병종 상성 -10%p 뒤에도 20% 밑으로 못 내려간다
        weak = samguk.new_player("약자", self.now); weak["troops_shield"] = 20; samguk.sync_troops_total(weak)
        strong = samguk.new_player("강자", self.now); strong["troops_spear"] = 3000; samguk.sync_troops_total(strong)
        self.assertLessEqual(samguk.troop_matchup_bonus_pct(weak, strong), 0.0, "약자 측 상성 보정은 -")
        c_min, b_min, _bonus = samguk.seal_win_chance(weak, strong, 0)
        self.assertEqual(b_min, 20.0, "기본 하한 20%")
        self.assertEqual(c_min, 20.0, "상성 -10%p 뒤에도 최종 하한 20%")
        self.assertEqual(samguk.seal_win_chance(strong, weak, 6)[0], 95.0, "상한 95% 유지")
        # (3) 패배 응답에 '군량 추적' 버튼
        self._seed_seal(holder="u1", territory="형주", location_version=3, shield_until=0,
                        discoveries={"u2": {"location_version": 3, "revealed_at": self.now, "retry_after": 0}})
        self.rng(0.999)
        r_def = self.post("흔적 추적", "u2")
        t_def = self.all_text(r_def)
        self.assertIn("막혔습니다", t_def)
        self.assertIn("군량 추적", [q["label"] for q in r_def["template"].get("quickReplies", [])], "패배 직후 군량 추적 버튼")
        # (4a) 옥새 상태 응답 — 문구 최소 유지 + '옥새 은닉' 버튼
        r_st = self.post("옥새", "u1")
        self.assertTrue(self.all_text(r_st).endswith("옥새를 보유중입니다.\n위치: 형주"), self.all_text(r_st))
        self.assertIn("옥새 은닉", [q["label"] for q in r_st["template"].get("quickReplies", [])])
        # (4b) 은닉 6시간 쿨타임 — 남은 대기 시간 정확 표시 (10분 경과 → 5시간 50분)
        self._seed_seal(holder="u1", territory="형주", location_version=3, last_moved_at=self.now - 600,
                        discoveries={"u2": {"location_version": 3, "revealed_at": self.now, "retry_after": 0}})
        t_cd = self.all_text(self.post("옥새 은닉 익주", "u1"))
        self.assertIn("아직 옮길 수 없습니다", t_cd)
        self.assertIn("남은 대기 5시간 50분", t_cd)
        self.assertEqual(self.load_save()["imperial_seal"]["territory"], "형주")
        # 6시간이 지나면 이동 가능
        self.now += 6 * 3600
        t_ok = self.all_text(self.post("옥새 은닉 익주", "u1"))
        self.assertEqual(t_ok.strip(), "[익주]에 두었습니다.")
        self.assertEqual(self.load_save()["imperial_seal"]["territory"], "익주")
        # (4c) 품 안(territory=="") 보유자가 새 영지 점령 → 자동 은닉 + location_version 증가 + 옛 발견 무효
        self._seed_seal(holder="u2", territory="", last_moved_at=self.now - 100, location_version=4,
                        discoveries={"u1": {"location_version": 4, "revealed_at": self.now, "retry_after": 0}})
        self._set("u2", gold=50_000_000, troops=100, territories={})
        t_cap = self.all_text(self.post("영지점령 태항산", "u2"))
        self.assertIn("점령 성공", t_cap)
        seal = self.load_save()["imperial_seal"]
        self.assertEqual(seal["territory"], "태항산", "품 안 보유자 — 새 영지 점령 시 자동 은닉")
        self.assertEqual(seal["location_version"], 5, "은닉처 변경 → 옛 흔적 무효화")
        self.assertEqual(seal["discoveries"], {})
        self.assertEqual(seal["holder_uid"], "u2")
        # 영지가 없으면 자동 은닉 불가 — 품 안 유지
        self._seed_seal(holder="u2", territory="", last_moved_at=self.now, location_version=6)
        self._set("u2", territories={}, gold=0, troops=0)
        t_fail = self.all_text(self.post("영지점령 태항산", "u2"))
        self.assertIn("병력이 부족", t_fail)
        self.assertEqual(self.load_save()["imperial_seal"]["territory"], "")

    # ── 10: 전 데이터 100% 보존 + v2.2.1 reset_version 마커 + /health + 기록 연동 ──
    def test_v240_10_full_preservation_reset_marker_with_pvp(self):
        self.post("내정보", "u1"); self.post("내정보", "u2")
        self._give_general("u1", "관우"); self._give_general("u2", "여포")
        self._set("u1", name="은우", faction="촉(蜀)", gold=777_777_777, food=456, iron=78, dragon_stone=9,
                  protect_tickets=11, general_tickets=3, week_score=1200, week_key="2026-W53",
                  territory_week_key="2026-W53", weapon="청룡언월도", tier=2, enhance_level=19,
                  territories={"형주": 10, "강하": 3}, created_at=1234567890,
                  duel_rating=1149, duel_peak_rating=1160, duel_season_plays=6, duel_season_score=1149,
                  duel_wins=4, duel_losses=2, duel_streak=2, duel_claimed_ranks=["gyowi", "hyangyong"],
                  duel_h2h={"u2": {"w": 0, "l": 2}},
                  mystery_maps=2, fire_date="2026-12-31", fire_count=2, fire_extra_used=1, fire_solved=7,
                  whetstone_bonus=3.0, patrol_count=1, commission_done_ids=[1], raid_count=1, raid_pity=2,
                  supply_count=2, supply_date="2026-12-30")
        self._set("u2", name="왕항·형주", faction="위(魏)", duel_rating=1860, duel_peak_rating=1880,
                  duel_season_plays=12, duel_season_score=1860, duel_wins=9, duel_losses=3, duel_streak=4,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang", "jinbuk", "sabang"],
                  gold=55_555_555, food=321, iron=12, dragon_stone=5, protect_tickets=7, general_tickets=1,
                  territories={"남양": 4})
        def _mut(db):
            st = db.get(samguk.DUEL_RANKING_STATE_KEY) or {}
            st.update({"last_settled_season": "S1", "last_results": [], "reset_version": "2027-01-01-v1", "feed": []})
            db[samguk.DUEL_RANKING_STATE_KEY] = st
            db["imperial_seal"] = {"initialized": True, "holder_uid": "u2", "territory": "남양",
                                   "location_version": 3, "last_moved_at": self.now, "fatigue_defenses": 0,
                                   "shield_until": 0, "last_reward_week": "2099-W01", "history_count": 1, "discoveries": {}}
            db["territory_shields"] = {"형주": 9999999999}
            db["trade_secret"] = "s" * 32
            db["trade_offers"] = []
        self.edit_db(_mut)
        before_a = self.get_player("u1"); before_b = self.get_player("u2")
        before_keys = set(self.load_save().keys())
        self.post("천하비무 왕항·형주", "u1")
        def _tune(db):
            s = db["u1"]["duel_session"]
            s["enemy_hp"] = 1; s["enemy_intent"] = "방비"; s["enemy_qi"] = 0
        self.edit_db(_tune)
        self.rng(0.5)
        r = self.post("강격", "u1")
        txt = self.all_text(r)
        for must in ("기본 +34", "연승 +6", "하극상 +3", "하극상", "관직 승급", "중랑장"):
            self.assertIn(must, txt, must)
        for gone in ("현상금", "설욕", "연승 저지"):
            self.assertNotIn(gone, txt, "종료 카드에 현상금·설욕 없음: " + gone)
        for card in self.cards(r):
            self.assertLessEqual(len(card.get("description", "")), 230)
            self.assertLessEqual(len(card.get("title", "")), 50)
        db = self.load_save()
        a = db["u1"]; b = db["u2"]
        self.assertEqual(a["duel_rating"], 1192, "1149 + 34 + 6 + 3 = 1192 (현상금·설욕 없음)")
        self.assertEqual(a["duel_streak"], 3)
        self.assertEqual(a["duel_h2h"]["u2"], {"w": 1, "l": 2})
        self.assertEqual(a["duel_recent"][0]["opp_name"], "왕항·형주")
        self.assertEqual(a["duel_recent"][0]["delta"], 43)
        self.assertTrue(a["duel_recent"][0]["is_upset"])
        for gone_k in ("is_bounty", "is_revenge", "bounty_bonus", "revenge_bonus"):
            self.assertNotIn(gone_k, a["duel_recent"][0])
        feed = db[samguk.DUEL_RANKING_STATE_KEY]["feed"]
        joined = "\n".join(x["text"] for x in feed)
        for token in ("승급", "하극상 +3", "최강자 탄생", "3연승"):
            self.assertIn(token, joined, token)
        for gone in ("현상금", "설욕", "연승 저지"):
            self.assertNotIn(gone, joined)
        # 전 데이터 보존 — 비아레나 데이터·기존 삭제 기능의 데이터 필드까지 그대로
        preserved = ("week_key", "territory_week_key", "weapon", "tier", "iron", "dragon_stone",
                     "general_tickets", "fire_date", "fire_count", "fire_extra_used", "fire_solved",
                     "territories", "created_at", "mystery_maps", "name", "faction",
                     "protect_tickets", "whetstone_bonus", "patrol_count", "commission_done_ids",
                     "raid_count", "raid_pity", "supply_count", "supply_date")
        for k in preserved:
            self.assertEqual(a[k], before_a[k], f"u1.{k} 보존")
        self.assertEqual(a["week_score"], before_a["week_score"] + 8, "주간 3국 점수 +8 (승리)")
        self.assertEqual(a["gold"], before_a["gold"] + samguk.DUEL_PVP_WIN_GOLD,
                         "[v2.10.0] 승리 보상 350만만 (중랑장 승급 보상 OFF)")
        self.assertEqual(a["food"], before_a["food"], "[v2.10.0] 중랑장 승급 보상 군량 0")
        self.assertEqual(b["gold"], before_b["gold"]); self.assertEqual(b["food"], before_b["food"])
        self.assertEqual(b["territories"], {"남양": 4})
        self.assertEqual(db["imperial_seal"]["holder_uid"], "u2")
        self.assertEqual(db["imperial_seal"]["territory"], "남양")
        self.assertEqual(db["territory_shields"], {"형주": 9999999999})
        self.assertEqual(db["trade_secret"], "s" * 32)
        self.assertEqual(db[samguk.DUEL_RANKING_STATE_KEY]["reset_version"], "2027-01-01-v1", "v2.2.1 마커 보존")
        self.assertEqual(samguk.player_count(db), 2, "플레이어 수 불변")
        self.assertEqual(set(db.keys()), before_keys, "새 최상위 DB 키 없음(속보는 duel_ranking_state.feed 안에)")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 2)
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertEqual(h["arena_reset_applied_on_boot"], False)
        # 기록 명령으로 방금 판과 속보가 보인다
        rec_txt = self.all_text(self.post("기록", "u1"))
        self.assertIn("• 승 vs 왕항·형주(여포) +43 ⚡하극상", rec_txt)
        self.assertIn("중랑장] 승급", rec_txt)
        self.assertNotIn("옥새", rec_txt)


# ══════════════════════════════════════════════════════════════════════════════
class TestV250FourCurrencyAndUnifiedContest(SamgukTestCase):
    """[v2.5.0] 4재화(골드·군량·파괴방지권·소환권) + 영지쟁탈 단일 PvP + 병력 단일 정수.

    · 전쟁·약탈·보급로·병종 분배·채굴·대장간·현철 메뉴 삭제(정리 안내 한 줄, 상태·RNG 0)
    · 파방제작 = 군량 100석 → 파괴방지권 1장 · 지도 제작(비밀) = 골드 2,000만 + 군량 40석
    · 옥새 seal_win_chance · 영지쟁탈 승률에서 병종 삼각상성 보정 제거(항상 0.0%p, 20~95% / 20~80% 클램프 유지)
    · 명장 공방 100% 유지 · 기존 DB 키(iron·dragon_stone·병종 칸) 절대 삭제 안 함 · reset_version 보존
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 1, 22, 0, 0)
        samguk.now_ts = lambda: self.now

    def _labels(self, r):
        return [q["label"] for q in r["template"].get("quickReplies", [])]

    def _new(self, uid, **fields):
        self.post("내정보", uid)
        if fields:
            self.set_player(uid, **fields)
        return self.get_player(uid)

    def _p(self, troops=0, spear=0, shield=0, archer=0, reserve=0, **kw):
        p = {"troops": troops, "troops_spear": spear, "troops_shield": shield,
             "troops_archer": archer, "troops_reserve": reserve, "troops_migrated_v170": True}
        p.update(kw)
        return p

    # ── 01: 파방제작 = 군량 100석 → 파괴방지권 1장 (0 G, 현철·용린석 미소모) ──
    def test_v250_01_craft_ticket_costs_100_food(self):
        uid = "v250-ticket"
        self._new(uid, gold=123_456, food=99, iron=50, dragon_stone=9, protect_tickets=0)
        self.assertEqual(samguk.TICKET_FOOD_COST, 100)
        before = json.dumps(self.get_player(uid), sort_keys=True)
        t_lack = self.all_text(self.post("파방제작", uid))
        self.assertIn("군량이 부족합니다", t_lack)
        self.assertIn("100석이 필요", t_lack)
        self.assertIn("부족 1석", t_lack)
        self.assertNotIn("현철", t_lack); self.assertNotIn("용린석", t_lack); self.assertNotIn("대장간", t_lack)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "부족 거절은 상태 불변")

        self.set_player(uid, food=100)
        r = self.post("파방제작", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("파괴방지권 1장 완성", t)
        self.assertIn("군량 100석", t)
        self.assertIn("보유 파괴방지권: 1장", t)
        self.assertIn("남은 군량: 0석", t)
        self.assertEqual((p["food"], p["protect_tickets"]), (0, 1))
        self.assertEqual((p["gold"], p["iron"], p["dragon_stone"]), (123_456, 50, 9),
                         "골드·현철·용린석은 소모하지 않는다")
        self.assertEqual(self._labels(r), ["둔전", "군량", "파방제작", "내정보"])
        # 별칭 3종 모두 같은 비용
        for alias in ("방지권제작", "대장간파방", "대장간 파방"):
            self.set_player(uid, food=250, protect_tickets=1)
            ta = self.all_text(self.post(alias, uid))
            self.assertIn("파괴방지권 1장 완성", ta, alias)
            self.assertEqual(self.get_player(uid)["protect_tickets"], 2, alias)
            self.assertEqual(self.get_player(uid)["food"], 150, alias)

    # ── 02: 비밀 지도 제작 = 골드 2,000만 + 군량 40석 (0 용린석) ─────────────
    def test_v250_02_secret_mystery_map_costs_20m_gold_and_40_food(self):
        uid = "v250-map"
        self._new(uid, gold=20_000_000, food=40, dragon_stone=5, iron=7, mystery_maps=0)
        self.assertEqual(samguk.SEAL_MAP_GOLD_COST, 20_000_000)
        self.assertEqual(samguk.SEAL_MAP_FOOD_COST, 40)
        r = self.post("지도 제작", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertIn("오래된 비단지도를 손에 넣었습니다", t)
        self.assertEqual((p["gold"], p["food"], p["mystery_maps"]), (0, 0, 1))
        self.assertEqual((p["dragon_stone"], p["iron"]), (5, 7), "현철·용린석 데이터 보존")
        for bad in ("옥새", "전국", "인장", "용린석", "현철", "채굴", "대장간"):
            self.assertNotIn(bad, t, bad)
        # 군량만 부족
        self._new(uid, gold=50_000_000, food=39, mystery_maps=1)
        t_lack = self.all_text(self.post("지도 제작", uid))
        self.assertIn("군량 1석 부족 (필요 40·보유 39)", t_lack)
        self.assertNotIn("옥새", t_lack)
        self.assertEqual(self.get_player(uid)["mystery_maps"], 1)
        # 골드만 부족
        self._new(uid, gold=19_999_999, food=100, mystery_maps=1)
        t_lack2 = self.all_text(self.post("지도 제작", uid))
        self.assertIn("골드 1 부족", t_lack2.replace(",", ""))
        self.assertEqual(self.get_player(uid)["mystery_maps"], 1)

    # ── 03: 삭제 명령군 — 정리 안내 한 줄, RNG·상태 변화 0 ────────────────────
    def test_v250_03_removed_commands_zero_rng_zero_mutation(self):
        uid = "v250-del"
        self._new(uid, gold=50_000_000, food=50, troops=40, iron=12, dragon_stone=4,
                  protect_tickets=1, enhance_level=7)
        self.post("내정보", uid)
        before = json.dumps(self.get_player(uid), sort_keys=True)

        def _boom(*a, **k):
            raise AssertionError("삭제 명령은 주사위를 굴리면 안 됩니다")
        orig_rng = samguk._rng
        samguk._rng = _boom
        try:
            removed = ("전쟁", "전쟁 관운장 형주", "전쟁 연습", "연습전", "연습",
                       "약탈", "약탈 3", "약탈 형주", "보급로", "보급선", "수송로",
                       "병종", "편성", "병력현황", "병력 재배치", "재배치", "병종 초기화", "병력 초기화",
                       "창병", "창병 10", "창병 전부", "방패병 5", "궁수 5명",
                       "채굴", "광산", "제련", "대장간", "현철", "대장간 메뉴")
            for cmd in removed:
                r = self.post(cmd, uid)
                self.assertEqual(self.all_text(r), samguk.REMOVED_FEATURE_TEXT, cmd)
                self.assertEqual(self._labels(r), ["튜토리얼", "내정보", "천하비무", "기록"], cmd)
                self.assertEqual(self.cards(r), [], cmd)
        finally:
            samguk._rng = orig_rng
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before,
                         "삭제 명령은 상태를 전혀 바꾸지 않는다")

    # ── 04: 내정보 4재화만 · 튜토리얼 ≤420자 · 퀵리플라이 청소 ───────────────
    def test_v250_04_info_four_currencies_tutorial_420_and_clean_quick_replies(self):
        uid = "v250-info"
        self._new(uid, name="은우", faction="촉(蜀)", gold=50_000_000, food=200, iron=33, dragon_stone=7,
                  protect_tickets=5, general_tickets=2, troops=120, week_score=350,
                  territories={"형주": 2, "익주": 1}, weapon="청룡신월도", tier=2, enhance_level=20,
                  duel_rating=1189, duel_peak_rating=1200, duel_season_plays=6, duel_season_score=1189,
                  duel_claimed_ranks=["gyowi", "hyangyong", "jungnang"],
                  generals={"관우": {"stars": 2, "level": 10, "xp": 0}}, active_general="관우")
        t = self.all_text(self.post("내정보", uid))
        for must in ("👤 은우 · 촉(蜀)", "🗡️ 청룡신월도 (2티어 +20강)", "👑 대표 장군: [일품 명장] 관우 Lv.10 +2돌",
                     "🐎 명마: 없음",
                     "💰 골드 50,000,000금 (5,000만 골드) · 🌾 군량 200석",
                     "🛡️ 파괴방지권 5장 · 🎫 소환권 2장",
                     "⚔️ 병력 120명 · 🏰 영지 2곳 · 🏳️ 주간 점수 350점"):
            self.assertIn(must, t, must)
        for gone in ("현철", "용린석", "창병", "방패병", "궁수", "삼각상성", "다음 강화", "판매"):
            self.assertNotIn(gone, t, gone)
        self.assertEqual(len(t.split("\n")), 9, "내정보는 간결한 9줄 ([v2.6.0] 명마 한 줄 추가)")
        self.assertEqual(len(self.post("내정보", uid)["template"]["outputs"]), 1)

        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2, "[v2.8.1] 은우님 원문 2말풍선")
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        tut_text = self.all_text(self.post("튜토리얼", uid))
        for must in ("출석", "검강화", "진급", "검판매", "둔전", "군량", "장군 훈련", "파괴방지권",
                     "모병", "영지점령", "영지쟁탈", "천하비무", "확률표", "환생", "장군 소환"):
            self.assertIn(must, tut_text, must)
        for gone in ("의뢰소", "토벌", "화계", "철강화", "숫돌", "군량환전", "군량 환전", "보급", "전쟁", "약탈",
                     "채굴", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(gone, tut_text, gone)

        labels = [q["label"] for q in samguk.default_quick_replies()]
        self.assertEqual(labels, ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈",
                                  "천하비무", "/지도"])
        self.assertEqual(len(labels), 10)
        for gone in ("채굴", "대장간", "전쟁", "약탈", "병종", "보급", "의뢰소", "토벌", "화계", "현철"):
            self.assertNotIn(gone, " ".join(labels))
        fb = self.all_text(self.post("알수없는명령", uid))
        for gone in ("전쟁", "약탈", "채굴", "대장간", "현철", "용린석", "병종"):
            self.assertNotIn(gone, fb, gone)
        self.assertEqual(fb, "주군, 정해지지 않은 군령입니다.")

    # ── 05: 군량 메뉴 3사용처 · 병력 단일 정수 ───────────────────────────────
    def test_v250_05_food_menu_three_uses_and_single_troop_count(self):
        uid = "v250-food"
        self._new(uid, food=77, troops=60, troops_spear=40, troops_shield=10, troops_archer=5, troops_reserve=5)
        r = self.post("군량", uid)
        t = self.all_text(r)
        for must in ("1) 군량 병력 — 20석 → 병력 +10명", "2) 장군 훈련 — 20석 → 대표 장군 XP",
                     "3) 파방제작 — 100석 → 파괴방지권 1장"):
            self.assertIn(must, t, must)
        self.assertEqual(self._labels(r), ["둔전", "군량 병력", "장군 훈련", "파방제작", "내정보"])
        for gone in ("현철", "용린석", "채굴", "대장간"):
            self.assertNotIn(gone, t, gone)

        rb = self.post("병력", uid)
        tb = self.all_text(rb)
        self.assertIn("⚔️ 보유 병력: 60명", tb)
        for gone in ("창병", "방패병", "궁수", "미배치", "삼각상성"):
            self.assertNotIn(gone, tb, gone)
        self.assertEqual(self._labels(rb), ["모병", "군량 병력", "군량", "내정보"])
        # 저장 칸은 그대로 보존
        p = self.get_player(uid)
        self.assertEqual((p["troops_spear"], p["troops_shield"], p["troops_archer"], p["troops_reserve"]),
                         (40, 10, 5, 5))

    # ── 06: 영지쟁탈·옥새 승률 — 삼각상성 제거, 클램프 유지 ──────────────────
    def test_v250_06_contest_and_seal_chance_without_triangle_bias(self):
        spear = self._p(troops=100, spear=100, territories={"수춘": 1})
        shield = self._p(troops=100, shield=100, territories={"형주": 1})
        self.assertEqual(samguk.troop_matchup_bonus_pct(spear, shield), 0.0)
        self.assertEqual(samguk.troop_matchup_line(spear, shield), "")
        self.assertEqual(samguk.territory_contest_chance(spear, shield, 1), (50.0, 50.0, 0.0))
        self.assertEqual(samguk.territory_contest_chance(shield, spear, 1), (50.0, 50.0, 0.0))
        self.assertEqual(samguk.territory_contest_chance(spear, shield, 5), (38.0, 50.0, 12.0))
        strong = self._p(troops=1000, spear=1000)
        weak = self._p(troops=10, shield=10)
        self.assertEqual(samguk.territory_contest_chance(strong, weak, 1)[0], 80.0)
        self.assertEqual(samguk.territory_contest_chance(weak, strong, 10)[0], 20.0)

        self.assertEqual(samguk.seal_win_chance(spear, shield, 0), (50.0, 50.0, 0))
        self.assertEqual(samguk.seal_win_chance(shield, spear, 0), (50.0, 50.0, 0))
        self.assertEqual(samguk.seal_win_chance(spear, shield, 3), (65.0, 50.0, 15))
        self.assertEqual(samguk.seal_win_chance(strong, weak, 6)[0], 95.0)
        self.assertEqual(samguk.seal_win_chance(weak, strong, 0)[0], 20.0)

        # 실제 영지쟁탈 라우트 — 같은 전투력 50%에서 roll 0.45 → 승리, 상성 문구 0
        self.post("내정보", "v250-att"); self.post("내정보", "v250-def")
        self.set_player("v250-att", troops=100, troops_spear=100, gold=50_000_000, enhance_level=0,
                        contest_date="", contest_count=0)
        self.set_player("v250-def", troops=100, troops_shield=100, gold=0, enhance_level=0,
                        territories={"형주": 1})
        self.rng(0.45)
        t = self.all_text(self.post("영지쟁탈 형주", "v250-att"))
        self.assertIn("영지쟁탈 승리", t)
        for bad in ("병종 상성", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(bad, t, bad)
        self.assertEqual(self.get_player("v250-att")["territories"].get("형주"), 1)

    # ── 07: 명장 공방 100% 유지 ─────────────────────────────────────────────
    def test_v250_07_workshop_intact(self):
        uid = "v250-ws"
        self._new(uid, gold=10_000_000, food=150, iron=2)
        t_menu = self.all_text(self.post("공방", uid))
        self.assertIn("명장 공방", t_menu)
        self.assertIn("제작 1", t_menu)
        t_codex = self.all_text(self.post("공방 도감", uid))
        self.assertIn("도감", t_codex)
        r = self.post("제작 1", uid)
        t = self.all_text(r)
        self.assertIn("명장 공방", t)
        p = self.get_player(uid)
        self.assertIsInstance(p.get("workshop_session"), dict)
        self.assertEqual(p["workshop_session"]["bp_id"], 1)
        # 진행 명령 정상 — 풀무 후 포기
        t_pull = self.all_text(self.post("공방 풀무", uid))
        self.assertIn("공방", t_pull)
        t_quit = self.all_text(self.post("공방 포기", uid))
        self.assertIsNone(self.get_player(uid)["workshop_session"])
        self.assertIn("포기", t_quit)

    # ── 08: 기존 데이터 100% 보존 · reset_version 마커 · /health · /전장 푸터 ──
    def test_v250_08_legacy_data_preserved_reset_marker_and_footer(self):
        self.post("내정보", "v250-keep")
        self.post("내정보", "v250-other")
        self.set_player("v250-keep", name="은우", faction="촉(蜀)", gold=777_777_777, food=456,
                        iron=78, dragon_stone=9, protect_tickets=11, general_tickets=3, week_score=1200,
                        weapon="청룡언월도", tier=2, enhance_level=19, territories={"형주": 10, "강하": 3},
                        troops=120, troops_spear=70, troops_shield=30, troops_archer=20, troops_reserve=0,
                        troops_migrated_v170=True, mystery_maps=2, created_at=1234567890)
        self.set_player("v250-other", name="왕항·형주", faction="위(魏)", gold=55_555_555, food=321, iron=12,
                        dragon_stone=5, protect_tickets=7, general_tickets=1, territories={"남양": 4})
        def _mut(db):
            st = db.get(samguk.DUEL_RANKING_STATE_KEY) or {}
            st.update({"last_settled_season": "S1", "last_results": [], "reset_version": "2027-01-01-v1", "feed": []})
            db[samguk.DUEL_RANKING_STATE_KEY] = st
            db["trade_offers"] = [{
                "id": "offer-legacy-1", "from_uid": "v250-keep", "from_name": "은우",
                "to_uid": "v250-other", "to_name": "왕항·형주", "cond_id": "1", "direction": "sell",
                "give_type": "dragon_stone", "give_amount": 1, "want_type": "gold", "want_amount": 9_000_000,
                "status": "pending", "created_at": self.now - 100, "expires_at": self.now + 86000,
            }]
        self.edit_db(_mut)
        self.post("내정보", "v250-keep")
        before_a = json.loads(json.dumps(self.get_player("v250-keep")))
        before_b = json.loads(json.dumps(self.get_player("v250-other")))
        before_top = set(self.load_save().keys())
        preserved = ("gold", "food", "iron", "dragon_stone", "protect_tickets", "general_tickets",
                     "weapon", "tier", "enhance_level", "territories", "troops", "troops_spear",
                     "troops_shield", "troops_archer", "troops_reserve", "week_score", "mystery_maps",
                     "created_at", "name", "faction")
        # 여러 명령(삭제 계열·4재화 소비·영지쟁탈·공방 등)을 실행해도 기존 필드 손실 없음
        self.rng(0.0)
        for cmd in ("전쟁", "약탈", "채굴", "대장간", "병종", "창병 10", "파방제작", "군량", "병력", "내정보"):
            self.post(cmd, "v250-keep")
        a = self.get_player("v250-keep"); b = self.get_player("v250-other")
        for k in preserved:
            self.assertIn(k, a, f"v250-keep.{k} 키 보존")
        self.assertEqual(a["iron"], 78, "현철 데이터 보존 (표시만 숨김)")
        self.assertEqual(a["dragon_stone"], 9, "용린석 데이터 보존")
        for k in ("troops_spear", "troops_shield", "troops_archer", "troops_reserve"):
            self.assertEqual(a[k], before_a[k], f"병종 칸 보존: {k}")
        self.assertEqual(a["troops"], before_a["troops"])
        self.assertEqual(a["food"], before_a["food"] - 100, "파방제작만 군량 100석 차감")
        self.assertEqual(a["protect_tickets"], before_a["protect_tickets"] + 1)
        self.assertEqual(a["gold"], before_a["gold"])
        for k in ("gold", "food", "iron", "dragon_stone", "protect_tickets", "territories", "troops"):
            self.assertEqual(b[k], before_b[k], f"v250-other.{k} 불변")
        db = self.load_save()
        self.assertEqual(set(db.keys()), before_top, "새 최상위 DB 키 없음")
        self.assertEqual(db[samguk.DUEL_RANKING_STATE_KEY]["reset_version"], "2027-01-01-v1")
        offers = db.get("trade_offers") or []
        self.assertEqual(len(offers), 1, "진행 중 거래 제안 보존")
        self.assertEqual(offers[0]["status"], "pending")
        self.assertEqual((offers[0]["give_type"], offers[0]["want_type"]), ("dragon_stone", "gold"))

        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["storage_ok"], True)
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertEqual(h["arena_reset_applied_on_boot"], False)
        self.assertEqual(h["scenes"], 18)
        self.assertEqual(h["territories"], 15)
        self.assertEqual(h["supply_routes"], 20, "보급로 데이터는 /health용으로 보존")
        self.assertEqual(h["players"], 2)
        # /전장 푸터 v2.5.0
        self.post("군령 pw-2500", "v250-keep")
        name = self.get_player("v250-keep")["name"]
        c = samguk.app.test_client()
        r_login = c.post("/%EC%A0%84%EC%9E%A5/login", data={"name": name, "password": "pw-2500"}, headers=BASE_HEADERS)
        self.assertEqual(r_login.status_code, 302)
        page = c.get("/%EC%A0%84%EC%9E%A5", headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("삼국의 서막 v2.10.1", page)
        self.assertNotIn("삼국의 서막 v2.4.0", page)


# ══════════════════════════════════════════════════════════════════════════════
class TestV251MarketAndWorkshopCleanup(SamgukTestCase):
    """[v2.5.1] /거래소 현철·용린석 정리 + 명장 공방 도안 7·8 군량 재료 + 1회성 정산 보상.

    · /거래소: 활성 조건 2종(군량 10석↔500만 G · 파괴방지권 1장↔1,000만 G)만 — 잔고 칩·조건 선택·안내에서 현철/용린석 제거
    · 신규 현철·용린석 제안은 HTTP 400 + '간소화 업데이트로 현철·용린석 거래는 종료되었습니다.' / 기존 대기 제안은 읽기·취소·정산 가능
    · 명장 공방 도안 7 = 군량 20석 · 도안 8 = 군량 40석 (현철 0 소모)
    · 1회성 정산 보상: 현철 1개→군량 2석 · 용린석 1개→골드 1,000만 (duel_ranking_state.legacy_material_comp_version == '2027-01-02-v1')
    """

    PATH = "/%EA%B1%B0%EB%9E%98%EC%86%8C"  # '/거래소'

    def setUp(self):
        super().setUp()
        samguk.reset_trade_rate_limits()
        samguk.reset_duel_frame_cache()
        self.now = self.ts(2027, 1, 2, 8, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _client(self):
        return samguk.app.test_client()

    def _db(self):
        return self.load_save()

    def _set(self, uid, **fields):
        def _mut(db):
            db[uid].update(fields)
        self.edit_db(_mut)

    def _write_raw(self, db):
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False)

    def _login(self, client, name, pw="pw-aaaa"):
        return client.post(self.PATH + "/login", data={"name": name, "password": pw}, headers=BASE_HEADERS)

    def _csrf(self, client):
        r = client.get(self.PATH, headers=BASE_HEADERS)
        m = re.search(r'name="csrf" value="([0-9a-f]{32})"', r.get_data(as_text=True))
        self.assertIsNotNone(m, "로그인 대시보드에 CSRF 토큰")
        return m.group(1)

    def _seed_trade(self, pw="pw-aaaa"):
        self.post("군령 " + pw, "u1")
        self.post("군령 " + pw, "u2")
        for uid in ("u1", "u2"):
            self._set(uid, gold=50_000_000, food=100, protect_tickets=5, iron=3, dragon_stone=2)
        db = self._db()
        return db["u1"]["name"], db["u2"]["name"]

    def edit_session(self, uid, **changes):
        def _mut(db):
            s = db[uid].get("workshop_session")
            self.assertIsInstance(s, dict, "세션이 있어야 함")
            s.update(changes)
        self.edit_db(_mut)

    def _seal_fixture(self, holder="u2", territory="형주"):
        return {"initialized": True, "holder_uid": holder, "territory": territory,
                "location_version": 3, "acquired_at": self.now, "last_moved_at": self.now,
                "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
                "history_count": 1, "discoveries": {}}

    def _player_fixture(self, name, faction="촉(蜀)", **over):
        p = samguk.new_player(name, self.now)
        p.update({
            "faction": faction, "gold": 1_000, "food": 100, "iron": 54, "dragon_stone": 2,
            "protect_tickets": 3, "general_tickets": 2, "week_score": 500,
            "week_key": "2026-W53", "territory_week_key": "2026-W53",
            "weapon": "청룡언월도", "enhance_level": 12, "tier": 1,
            "territories": {"형주": 2}, "troops": 80,
            "generals": {"관우": {"stars": 2, "level": 7, "xp": 30}}, "active_general": "관우",
            "duel_rating": 1100, "duel_peak_rating": 1120, "duel_season_score": 1100,
            "duel_season_plays": 3, "duel_wins": 2, "duel_losses": 1,
            "craft_xp": 120,
            "craft_codex": {"1": {"count": 1, "best_q": 55, "best_grade": "양품",
                                  "first_rewarded": True, "legend_rewarded": False}},
            "seal_initial_notice": False, "seal_reward_notice": False,
        })
        p.update(over)
        return p

    def _comp_fixture(self):
        return {
            "u1": self._player_fixture("관운장"),
            "u2": self._player_fixture("조맹덕", faction="위(魏)", iron=0, dragon_stone=0, gold=5_000),
            "imperial_seal": self._seal_fixture(),
            "duel_ranking_state": {"last_settled_season": "S1", "last_results": [],
                                   "feed": [], "reset_version": "2027-01-01-v1"},
        }

    # ── 01: /거래소 UI·안내에 현철·용린석 0 ───────────────────────────────────
    def test_v251_01_market_ui_has_zero_retired_currencies(self):
        na, nb = self._seed_trade()
        self.assertEqual(samguk.TRADE_CONDITION_ORDER, ("3", "4"))
        self.assertEqual(set(samguk.TRADE_CONDITIONS), {"3", "4"})
        for cid, c in samguk.TRADE_CONDITIONS.items():
            self.assertNotIn(c["item_type"], ("iron", "dragon_stone"), cid)
            self.assertNotIn(c["pay_type"], ("iron", "dragon_stone"), cid)
        anon = self._client()
        login = anon.get(self.PATH, headers=BASE_HEADERS)
        self.assertEqual(login.status_code, 200)
        lh = login.get_data(as_text=True)
        self.assertIn("거래 가능한 자산 3종", lh)
        self.assertIn("거래 규칙 2종", lh)
        self.assertIn("군량 10석 ↔ 500만 골드", lh)
        self.assertIn("파괴방지권 1장 ↔ 1,000만 골드", lh)
        for gone in ("현철", "용린석", "/img/trade/iron.jpg", "/img/trade/dragon_stone.jpg"):
            self.assertNotIn(gone, lh, gone)
        c = self._client()
        self.assertEqual(self._login(c, na).status_code, 302)
        dh = c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        for must in ("골드", "군량", "파괴방지권", "새 거래 제안",
                     "군량 10석 ↔ 500만 골드", "파괴방지권 1장 ↔ 1,000만 골드"):
            self.assertIn(must, dh, must)
        for gone in ("현철", "용린석", "/img/trade/iron.jpg", "/img/trade/dragon_stone.jpg", "①~④", "5종"):
            self.assertNotIn(gone, dh, gone)
        opts = re.findall(r'<option value="([^"]+)">(\d+)\. ([^<]+)</option>', dh)
        self.assertEqual([(o[0], o[1], o[2]) for o in opts],
                         [("3", "1", "군량 10석 ↔ 500만 골드"), ("4", "2", "파괴방지권 1장 ↔ 1,000만 골드")])
        self.assertEqual(re.findall(r'data-cond="([^"]+)"', dh), ["3", "4"])
        self.assertNotIn('"iron"', dh, "cond_js 에 구버전 자산 없음")
        self.assertNotIn('"dragon_stone"', dh, "cond_js 에 구버전 자산 없음")
        # 카카오톡 '거래소' 안내도 2종 규칙만
        t = self.all_text(self.post("거래소", "u1"))
        self.assertIn("거래 규칙 2종", t)
        self.assertIn("군량 10석 ↔ 500만 골드", t)
        self.assertIn("파괴방지권 1장 ↔ 1,000만 골드", t)
        for gone in ("현철", "용린석", "5종"):
            self.assertNotIn(gone, t, gone)

    # ── 02: 신규 구버전 제안 400 차단 · 기존 대기 제안은 읽기·취소·수락 안전 ──
    def test_v251_02_deprecated_offer_rejected_400_and_legacy_offer_safe(self):
        na, nb = self._seed_trade()
        c = self._client()
        self.assertEqual(self._login(c, na).status_code, 302)
        csrf = self._csrf(c)
        snap = json.dumps(self._db(), ensure_ascii=False, sort_keys=True)
        for cid in ("1", "2", "5"):
            r = c.post(self.PATH + "/offer",
                       data={"csrf": csrf, "to_name": nb, "cond_id": cid, "direction": "sell", "discount_pct": "0"},
                       headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 400, cid)
            self.assertEqual(r.mimetype, "text/plain", cid)
            self.assertIn("간소화 업데이트로 현철·용린석 거래는 종료되었습니다.", r.get_data(as_text=True), cid)
        self.assertEqual(json.dumps(self._db(), ensure_ascii=False, sort_keys=True), snap, "차단된 제안은 상태 불변")
        with samguk.DB_LOCK:
            db = samguk.load_db()
            for cid in ("1", "2", "5"):
                ok, code, off = samguk.create_trade_offer(db, "u1", cid, "sell", nb, "0", self.now)
                self.assertEqual((ok, code, off), (False, "deprecated_cond", None), cid)
        # 이미 열린 구버전 대기 제안: u1 이 현철 8개 중 5개를 에스크로(보유 3개)한 현철 5↔군량 10 제안
        def _add_legacy_sell(db):
            db.setdefault("trade_offers", []).append({
                "id": "leg-sell-1", "from_uid": "u1", "from_name": na, "to_uid": "u2", "to_name": nb,
                "cond_id": "5", "direction": "sell", "give_type": "iron", "give_amount": 5,
                "want_type": "food", "want_amount": 10, "escrow_type": "iron", "escrow_amount": 5,
                "discount_pct": 0, "is_gold_trade": False, "base_gold": 0, "seller_role": "from",
                "status": "pending", "created_at": self.now - 100, "expires_at": self.now + 86000, "settled_at": 0,
            })
        self.edit_db(_add_legacy_sell)
        d1 = c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("구버전 조건(거래 종료)", d1)
        self.assertIn("현철 5개", d1)
        self.assertIn("제안 취소", d1)
        c2 = self._client()
        self.assertEqual(self._login(c2, nb).status_code, 302)
        d2 = c2.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("구버전 조건(거래 종료)", d2)
        self.assertIn("수락", d2)
        # 취소 → 에스크로 현철 5개 전액 반환 · 상태 canceled
        r_cancel = c.post(self.PATH + "/cancel", data={"csrf": csrf, "offer_id": "leg-sell-1"}, headers=BASE_HEADERS)
        self.assertEqual(r_cancel.status_code, 302)
        self.assertIn("msg=offer_canceled", r_cancel.headers["Location"])
        db = self._db()
        o = [x for x in db["trade_offers"] if x["id"] == "leg-sell-1"][0]
        self.assertEqual(o["status"], "canceled")
        self.assertEqual(db["u1"]["iron"], 8, "현철 5개 전액 반환")
        # 닫힌 구버전 제안이 최근 거래 내역에 보여도 오류 없음 (읽기·취소 정상)
        d1_after = c.get(self.PATH, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("최근 거래 내역", d1_after)
        self.assertIn("취소", d1_after)
        self.assertIn("현철 5개", d1_after)
        # 구버전 제안 수락 — 양쪽이 옛 자산을 보유하면 정상·정확 정산
        def _add_legacy_acc(db):
            db["u1"].update(dragon_stone=4, gold=30_000_000)  # 5개 중 1개 에스크로
            db["u2"].update(gold=50_000_000, dragon_stone=2)
            db.setdefault("trade_offers", []).append({
                "id": "leg-acc-1", "from_uid": "u1", "from_name": na, "to_uid": "u2", "to_name": nb,
                "cond_id": "1", "direction": "sell", "give_type": "dragon_stone", "give_amount": 1,
                "want_type": "gold", "want_amount": 10_000_000, "escrow_type": "dragon_stone", "escrow_amount": 1,
                "discount_pct": 0, "is_gold_trade": True, "base_gold": 10_000_000, "seller_role": "from",
                "status": "pending", "created_at": self.now - 50, "expires_at": self.now + 86000, "settled_at": 0,
            })
        self.edit_db(_add_legacy_acc)
        csrf_b = self._csrf(c2)
        r_acc = c2.post(self.PATH + "/accept", data={"csrf": csrf_b, "offer_id": "leg-acc-1"}, headers=BASE_HEADERS)
        self.assertEqual(r_acc.status_code, 302)
        self.assertIn("msg=offer_accepted", r_acc.headers["Location"])
        db = self._db()
        self.assertEqual(db["u1"]["gold"], 40_000_000)
        self.assertEqual(db["u1"]["dragon_stone"], 4)
        self.assertEqual(db["u2"]["gold"], 40_000_000)
        self.assertEqual(db["u2"]["dragon_stone"], 3)
        self.assertEqual([x for x in db["trade_offers"] if x["id"] == "leg-acc-1"][0]["status"], "accepted")

    # ── 03: 명장 공방 도안 7·8 — 군량 20석/40석 (0 현철) ────────────────────────
    def test_v251_03_workshop_recipes_7_8_use_food_only(self):
        for bp in samguk.WORKSHOP_BLUEPRINTS:
            self.assertNotIn("cost_iron", bp)
            self.assertIn("cost_food", bp)
        self.assertEqual(samguk.WORKSHOP_BLUEPRINT_MAP[7]["cost_food"], 20)
        self.assertEqual(samguk.WORKSHOP_BLUEPRINT_MAP[8]["cost_food"], 40)
        self.assertEqual([bp["cost_food"] for bp in samguk.WORKSHOP_BLUEPRINTS], [0, 0, 0, 0, 0, 0, 20, 40])
        uid = "v251-ws"
        self.post("내정보", uid)
        self.set_player(uid, craft_xp=200, craft_date="", craft_gold_today=0, craft_count=0,
                        craft_legend_count=0, craft_codex={}, workshop_session=None,
                        gold=0, food=19, iron=99, dragon_stone=4)
        t_menu = self.all_text(self.post("공방", uid))
        self.assertIn("보유 군량 19석", t_menu)
        self.assertIn("군량 20석", t_menu)
        self.assertIn("군량 40석", t_menu)
        for gone in ("현철 1개", "보유 현철", "현철 부족"):
            self.assertNotIn(gone, t_menu, gone)
        self.assertIn("현철 장궁", t_menu)  # 도안 이름은 유지
        self.assertIn("칠성 보검", t_menu)
        t_codex = self.all_text(self.post("공방 도감", uid))
        self.assertNotIn("현철 1개", t_codex)
        self.assertIn("군량 20석", t_codex)
        # 군량 부족 거절 — 상태 불변 · 현철 미소모
        t_lack = self.all_text(self.post("제작 7", uid))
        self.assertIn("군량 부족", t_lack)
        self.assertIn("군량 20석이 필요합니다", t_lack)
        self.assertIn("보유 19석", t_lack)
        self.assertNotIn("현철 1개", t_lack)
        self.assertNotIn("현철 부족", t_lack)
        self.assertIsNone(self.get_player(uid)["workshop_session"])
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["iron"], p["dragon_stone"]), (19, 99, 4), "부족 거절은 상태 불변")
        # 도안 7 — 군량 20석 즉시 차감 · 현철 0 소모
        self.set_player(uid, food=60)
        t7 = self.all_text(self.post("제작 7", uid))
        self.assertIn("현철 장궁 제작 시작", t7)
        self.assertIn("군량 20석을 즉시 투입", t7)
        self.assertNotIn("현철 1개", t7)
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["iron"]), (40, 99))
        self.assertEqual(p["workshop_session"]["bp_id"], 7)
        # 포기 — 군량 환불 없음 · 현철 불변
        t_ab = self.all_text(self.post("공방 포기", uid))
        self.assertIn("군량 20석은 환불되지 않습니다", t_ab)
        p = self.get_player(uid)
        self.assertIsNone(p["workshop_session"])
        self.assertEqual((p["food"], p["iron"]), (40, 99))
        # 도안 8 — 군량 40석 차감 → 완성까지 현철 0 소모
        t8 = self.all_text(self.post("제작 8", uid))
        self.assertIn("칠성 보검 제작 시작", t8)
        self.assertIn("군량 40석을 즉시 투입", t8)
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["iron"]), (0, 99))
        self.edit_session(uid, phase="quench", quality=95, progress=155)
        t_fin = self.all_text(self.post("찬물", uid))
        self.assertIn("전설", t_fin)
        self.assertNotIn("현철 1개", t_fin)
        p = self.get_player(uid)
        self.assertEqual(p["iron"], 99, "제작 완주까지 현철 0 소모")
        self.assertEqual(p["dragon_stone"], 4)
        self.assertGreater(p["gold"], 0)
        self.assertEqual(p["craft_codex"]["8"]["best_grade"], "전설")

    # ── 04: 1회성 정산 보상 — 정확 환산 · 멱등 · 다른 기록 100% 보존 ───────────
    def test_v251_04_comp_exact_idempotent_and_preserves_everything_else(self):
        fixture = self._comp_fixture()
        before = copy.deepcopy(fixture)
        self._write_raw(fixture)
        db = samguk.load_db()
        self.assertTrue(samguk._legacy_comp_applied_on_boot)
        self.assertEqual(samguk._legacy_comp_marker(db), "2027-01-02-v1")
        u1 = db["u1"]
        self.assertEqual(u1["food"], before["u1"]["food"] + 108, "현철 54개 → 군량 +108석")
        self.assertEqual(u1["gold"], before["u1"]["gold"] + 20_000_000, "용린석 2개 → +2,000만 골드")
        self.assertEqual(u1["iron"], 0)
        self.assertEqual(u1["dragon_stone"], 0)
        self.assertIn("iron", u1)
        self.assertIn("dragon_stone", u1)
        for k in ("protect_tickets", "general_tickets", "week_score", "generals", "active_general",
                  "weapon", "enhance_level", "tier", "territories", "troops", "duel_rating",
                  "duel_peak_rating", "week_key", "territory_week_key", "craft_xp", "craft_codex",
                  "name", "faction"):
            self.assertEqual(u1[k], before["u1"][k], f"u1.{k} 100% 보존")
        self.assertEqual(db["u2"]["gold"], before["u2"]["gold"], "현철·용린석 0명은 변동 없음")
        self.assertEqual(db["u2"]["food"], before["u2"]["food"])
        self.assertEqual(db["imperial_seal"], before["imperial_seal"])
        st = db["duel_ranking_state"]
        self.assertEqual(st["reset_version"], "2027-01-01-v1", "v2.2.1 마커 보존")
        self.assertEqual(st["legacy_material_comp_version"], "2027-01-02-v1")
        summary = st["legacy_material_comp_summary"]
        self.assertEqual(summary["players_compensated"], 1)
        self.assertEqual(summary["iron_converted"], 54)
        self.assertEqual(summary["food_granted"], 108)
        self.assertEqual(summary["dragon_stone_converted"], 2)
        self.assertEqual(summary["gold_granted"], 20_000_000)
        self.assertEqual(summary["legacy_offers_refunded"], 0)
        self.assertTrue(summary["applied_at_kst"].startswith("2027-01-02"))
        self.assertEqual(u1["trade_notices"], [
            "🎁 [간소화 업데이트 정산 보상] 보유 현철 54개 → 군량 +108석 / 용린석 2개 → +20,000,000골드 자동 환산되었습니다."
        ])
        # 두 번째 부팅(재시작) — 중복 지급 0 · applied False
        samguk.reset_storage_state()
        db2 = samguk.load_db()
        self.assertFalse(samguk._legacy_comp_applied_on_boot)
        self.assertEqual(db2["u1"]["food"], 208)
        self.assertEqual(db2["u1"]["gold"], 20_001_000)
        self.assertEqual(db2["u1"]["iron"], 0)
        self.assertEqual(db2["u1"]["dragon_stone"], 0)
        self.assertEqual(db2["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(db2["duel_ranking_state"]["legacy_material_comp_summary"], summary)
        # /health — 집계 수치만 (이름·UID 없음)
        raw = self.client.get("/health").get_data(as_text=True)
        h = json.loads(raw)
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertFalse(h["legacy_comp_applied_on_boot"], "재시작 후에는 재실행 없음")
        self.assertEqual(h["legacy_comp_players"], 1)
        self.assertEqual(h["legacy_comp_iron"], 54)
        self.assertEqual(h["legacy_comp_food"], 108)
        self.assertEqual(h["legacy_comp_dragon_stone"], 2)
        self.assertEqual(h["legacy_comp_gold"], 20_000_000)
        self.assertEqual(h["legacy_comp_offers_refunded"], 0)
        for secret in ("관운장", "조맹덕", '"u1"', '"u2"'):
            self.assertNotIn(secret, raw)

    # ── 05: 구버전 대기 제안 에스크로 선환불 → 그 다음 환산 (손실 0) ────────────
    def test_v251_05_comp_refunds_legacy_pending_offer_before_conversion(self):
        fixture = self._comp_fixture()
        fixture["u1"].update(iron=10, dragon_stone=1, food=5, gold=1_000_000)
        fixture["u2"].update(iron=0, dragon_stone=0, gold=90_000_000, protect_tickets=4)
        fixture["trade_offers"] = [
            {"id": "leg-sell-iron", "from_uid": "u1", "from_name": "관운장", "to_uid": "u2", "to_name": "조맹덕",
             "cond_id": "5", "direction": "sell", "give_type": "iron", "give_amount": 5,
             "want_type": "food", "want_amount": 10, "escrow_type": "iron", "escrow_amount": 5,
             "discount_pct": 0, "is_gold_trade": False, "base_gold": 0, "seller_role": "from",
             "status": "pending", "created_at": self.now - 100, "expires_at": self.now + 86000, "settled_at": 0},
            {"id": "leg-buy-gold", "from_uid": "u2", "from_name": "조맹덕", "to_uid": "u1", "to_name": "관운장",
             "cond_id": "1", "direction": "buy", "give_type": "gold", "give_amount": 10_000_000,
             "want_type": "dragon_stone", "want_amount": 1, "escrow_type": "gold", "escrow_amount": 10_000_000,
             "discount_pct": 0, "is_gold_trade": True, "base_gold": 10_000_000, "seller_role": "to",
             "status": "pending", "created_at": self.now - 50, "expires_at": self.now + 86000, "settled_at": 0},
            {"id": "keep-active", "from_uid": "u2", "from_name": "조맹덕", "to_uid": "u1", "to_name": "관운장",
             "cond_id": "4", "direction": "sell", "give_type": "protect_tickets", "give_amount": 1,
             "want_type": "gold", "want_amount": 10_000_000, "escrow_type": "protect_tickets", "escrow_amount": 1,
             "discount_pct": 0, "is_gold_trade": True, "base_gold": 10_000_000, "seller_role": "from",
             "status": "pending", "created_at": self.now - 10, "expires_at": self.now + 86000, "settled_at": 0},
        ]
        self._write_raw(fixture)
        db = samguk.load_db()
        self.assertTrue(samguk._legacy_comp_applied_on_boot)
        by_id = {o["id"]: o for o in db["trade_offers"]}
        self.assertEqual(by_id["leg-sell-iron"]["status"], "canceled", "구버전 현철 매도 제안 자동 취소")
        self.assertEqual(by_id["leg-buy-gold"]["status"], "canceled", "구버전 용린석 매수 제안 자동 취소")
        self.assertEqual(by_id["keep-active"]["status"], "pending", "활성 조건 제안은 그대로")
        self.assertEqual(by_id["leg-sell-iron"]["settled_at"], self.now)
        u1 = db["u1"]
        self.assertEqual((u1["iron"], u1["dragon_stone"]), (0, 0))
        self.assertEqual(u1["food"], 35, "에스크로 현철 5개 반환(10+5=15) 후 군량 +30 → 35석")
        self.assertEqual(u1["gold"], 11_000_000, "보유 용린석 1개 → +1,000만 골드")
        u2 = db["u2"]
        self.assertEqual(u2["gold"], 100_000_000, "구매 제안 에스크로 골드 1,000만 전액 반환")
        self.assertEqual(u2["protect_tickets"], 4, "활성 조건 에스크로 파괴방지권은 유지")
        summary = db["duel_ranking_state"]["legacy_material_comp_summary"]
        self.assertEqual(summary["legacy_offers_refunded"], 2)
        self.assertEqual(summary["players_compensated"], 1)
        self.assertEqual(summary["iron_converted"], 15)
        self.assertEqual(summary["food_granted"], 30)
        self.assertEqual(summary["dragon_stone_converted"], 1)
        self.assertEqual(summary["gold_granted"], 10_000_000)
        self.assertTrue(any("구버전 거래 제안" in n and "자동 취소" in n for n in u1["trade_notices"]))
        self.assertTrue(any("🎁 [간소화 업데이트 정산 보상]" in n for n in u1["trade_notices"]))
        self.assertTrue(any("구버전 거래 제안" in n and "자동 취소" in n for n in u2["trade_notices"]))
        # 멱등 — 재로드해도 추가 반환·환산 0
        samguk.reset_storage_state()
        db2 = samguk.load_db()
        self.assertFalse(samguk._legacy_comp_applied_on_boot)
        self.assertEqual(db2["u1"]["food"], 35)
        self.assertEqual(db2["u1"]["gold"], 11_000_000)
        self.assertEqual(db2["u2"]["gold"], 100_000_000)
        self.assertEqual({o["id"]: o["status"] for o in db2["trade_offers"]},
                         {"leg-sell-iron": "canceled", "leg-buy-gold": "canceled", "keep-active": "pending"})

    # ── 06: 정산 보상 안내 — 다음 카카오톡 명령 1회 표시 후 삭제 ─────────────────
    def test_v251_06_comp_notice_delivered_once_through_kakao(self):
        fixture = self._comp_fixture()
        fixture["u1"].update(iron=4, dragon_stone=1, food=0, gold=0)
        self._write_raw(fixture)
        samguk.reset_storage_state()
        h = self.client.get("/health").get_json()
        self.assertTrue(h["legacy_comp_applied_on_boot"])
        self.assertEqual(h["legacy_comp_players"], 1)
        t1 = self.all_text(self.post("내정보", "u1"))
        self.assertIn("🎁 [간소화 업데이트 정산 보상]", t1)
        self.assertIn("현철 4개 → 군량 +8석", t1)
        self.assertIn("용린석 1개 → +10,000,000골드", t1)
        self.assertEqual(t1.count("간소화 업데이트 정산 보상"), 1)
        self.assertEqual(self._db()["u1"]["trade_notices"], [], "표시 후 즉시 비움")
        p = self.get_player("u1")
        self.assertEqual((p["food"], p["iron"], p["dragon_stone"]), (8, 0, 0))
        t2 = self.all_text(self.post("내정보", "u1"))
        self.assertNotIn("간소화 업데이트 정산 보상", t2, "다음 명령에는 다시 나오지 않음")
        self.assertEqual(p["week_score"], 500)
        self.assertEqual((p["weapon"], p["enhance_level"], p["tier"]), ("청룡언월도", 12, 1))
        self.assertEqual(p["generals"]["관우"], {"stars": 2, "level": 7, "xp": 30})
        self.assertEqual(p["duel_rating"], 1100)
        self.assertEqual(self._db()["imperial_seal"]["holder_uid"], "u2")
        self.assertEqual(self._db()["duel_ranking_state"]["reset_version"], "2027-01-01-v1")

    # ── 07: Upstash 부팅 1회 실행 · 재부팅 중복 지급 0 · /health 집계 ────────────
    def test_v251_07_upstash_boot_comp_once_health_and_zero_double_pay(self):
        mock = _MockUpstashRedis()
        self.addCleanup(mock.close)
        os.environ["UPSTASH_REDIS_REST_URL"] = mock.url
        os.environ["UPSTASH_REDIS_REST_TOKEN"] = mock.token
        fixture = self._comp_fixture()
        fixture["u2"].update(iron=7, dragon_stone=3)
        mock.data["samguk:db:v1"] = json.dumps(fixture, ensure_ascii=False)
        resp = self.client.get("/health")
        h = resp.get_json()
        raw = resp.get_data(as_text=True)
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 2)
        self.assertEqual(h["storage_backend"], "upstash")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["legacy_comp_applied_on_boot"])
        self.assertEqual(h["legacy_comp_players"], 2)
        self.assertEqual(h["legacy_comp_iron"], 61)
        self.assertEqual(h["legacy_comp_food"], 122)
        self.assertEqual(h["legacy_comp_dragon_stone"], 5)
        self.assertEqual(h["legacy_comp_gold"], 50_000_000)
        self.assertEqual(h["legacy_comp_offers_refunded"], 0)
        self.assertEqual(mock.count("SET"), 1, "부팅 정산 보상은 정확히 1회 SET")
        stored = json.loads(mock.data["samguk:db:v1"])
        self.assertEqual(stored["duel_ranking_state"]["legacy_material_comp_version"], "2027-01-02-v1")
        self.assertEqual(stored["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(stored["u1"]["food"], 208)
        self.assertEqual(stored["u1"]["gold"], 20_001_000)
        self.assertEqual(stored["u2"]["food"], 114)
        self.assertEqual(stored["u2"]["gold"], 5_000 + 30_000_000)
        for bad in ("관운장", "조맹덕", '"u1"', '"u2"', "imperial_seal", "holder_uid"):
            self.assertNotIn(bad, raw)
        # 재부팅 — 마커로 재실행 0 · 추가 SET 0
        samguk.reset_storage_state()
        if os.path.exists(samguk.SAVE_FILE):
            os.remove(samguk.SAVE_FILE)
        sets_before = mock.count("SET")
        h2 = self.client.get("/health").get_json()
        self.assertFalse(h2["legacy_comp_applied_on_boot"])
        self.assertTrue(h2["legacy_comp_marker_ok"])
        self.assertEqual(h2["legacy_comp_gold"], 50_000_000)
        self.assertEqual(mock.count("SET"), sets_before, "마커가 있으면 재지급·SET 없음")
        stored2 = json.loads(mock.data["samguk:db:v1"])
        self.assertEqual(stored2["u1"]["food"], 208)
        self.assertEqual(stored2["u2"]["gold"], 5_000 + 30_000_000)

    # ── 08: 환산 후에도 raw 필드·reset_version·다른 자산 100% 보존 ──────────────
    def test_v251_08_zero_loss_raw_fields_and_reset_marker_after_commands(self):
        fixture = self._comp_fixture()
        self._write_raw(fixture)
        db = samguk.load_db()
        self.assertTrue(samguk._legacy_comp_applied_on_boot)
        before_keys = set(db.keys())
        before_u1 = json.loads(json.dumps(db["u1"]))
        for cmd in ("내정보", "거래소", "군량", "공방", "튜토리얼", "알수없는명령", "천하비무"):
            self.post(cmd, "u1")
        after = self._db()
        self.assertEqual(set(after.keys()), before_keys, "새 최상위 DB 키 없음")
        u1 = after["u1"]
        for k in ("iron", "dragon_stone"):
            self.assertIn(k, u1, f"{k} 키 보존")
            self.assertEqual(u1[k], 0)
        for k in ("territories", "weapon", "enhance_level", "tier", "protect_tickets", "general_tickets",
                  "week_score", "duel_rating", "generals", "craft_xp", "craft_codex"):
            self.assertEqual(u1[k], before_u1[k], f"{k} 불변")
        self.assertEqual(after["imperial_seal"]["holder_uid"], "u2")
        self.assertEqual(after["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(after["duel_ranking_state"]["legacy_material_comp_version"], "2027-01-02-v1")


# ══════════════════════════════════════════════════════════════════════════════
class TestV260HorsesAndDraftLimit(SamgukTestCase):
    """[v2.6.0] 🐴 명마 10필(1필 1버프 · 군량 30석 · 하루 10회 · 중복 자동 돌파) + ⚔️ 모병 하루 5회 제한.

    · 명마 등급: 천하명마 3%(적토마) / 일품 명마 15%(적로·절영·조황비전·야조옥사자) /
      준마 32%(오추마·백룡구·서량 준마) / 전마 50%(강동 적마·북방 철갑마) = 100%
    · 명령: '명마'(마구간·말·내 명마·명마목록) · '명마 소환'(군량 30석 · 하루 10회) ·
      '명마 장착 <이름|번호>'(말 장착·명마 선택·탑승)
    · 모병: 하루 5회(10명 1묶음 = 1회 · KST 자정 리셋 · '군량 병력'은 별도)
    · 천하비무는 손대지 않음 · 기존 데이터 100% 보존 · /img/horse/<key>.jpg 화이트리스트
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ────────────────────────────────────────────────────────────────
    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    def _rng_seq(self, *vals):
        it = iter(vals)
        samguk._rng = lambda: next(it)

    def _equip(self, uid, name, lv=0, extra=None):
        horses = {name: {"lv": lv}}
        if extra:
            horses.update(extra)
        self.set_player(uid, horses=horses, active_horse=name)

    def _p(self, name, faction="촉(蜀)", **over):
        p = samguk.new_player(name, self.now)
        p.update({"faction": faction, "gold": 0, "troops": 100, "food": 0, "enhance_level": 0,
                  "tier": 1, "weapon": "청룡언월도", "territories": {}})
        p.update(over)
        return p

    def _labels(self, data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    # ── 01: 상수 · 확률 · 카드 화이트리스트 ────────────────────────────────────
    def test_v260_01_constants_rates_and_art_whitelist(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.DAILY_DRAFT_LIMIT, 5)
        self.assertEqual(samguk.HORSE_SUMMON_FOOD_COST, 30)
        self.assertEqual(samguk.HORSE_SUMMON_DAILY_LIMIT, 10)
        self.assertEqual(samguk.HORSE_MAX_BREAKTHROUGH, 5)
        self.assertEqual(samguk.HORSE_DUP_REFUND_FOOD, 10)
        self.assertEqual(samguk.HORSE_GRADE_RATES, {"천하명마": 3.0, "일품 명마": 15.0, "준마": 32.0, "전마": 50.0})
        self.assertEqual(sum(samguk.HORSE_GRADE_RATES.values()), 100.0)
        self.assertEqual(len(samguk.HORSES), 10)
        self.assertEqual(len(samguk.HORSE_ORDER), 10)
        self.assertEqual(set(samguk.HORSE_ORDER), set(samguk.HORSES))
        grades = {g: [n for n in samguk.HORSE_ORDER if samguk.HORSES[n]["grade"] == g]
                  for g in samguk.HORSE_GRADE_ORDER}
        self.assertEqual(grades["천하명마"], ["적토마"])
        self.assertEqual(grades["일품 명마"], ["적로", "절영", "조황비전", "야조옥사자"])
        self.assertEqual(grades["준마"], ["오추마", "백룡구", "서량 준마"])
        self.assertEqual(grades["전마"], ["강동 적마", "북방 철갑마"])
        self.assertEqual(set(samguk.HORSE_ART_KEYS),
                         {"chitu", "dilu", "jueying", "zhua", "yezhao", "wuzhui", "bailong",
                          "xiliang", "jiangdong", "ironhorse"})
        for name in samguk.HORSE_ORDER:
            self.assertEqual(samguk.HORSE_ART_KEYS[samguk.HORSES[name]["key"]],
                             samguk.HORSES[name]["key"] + ".jpg")
            self.assertTrue(samguk.horse_buff_line(name, 0), name)
        # 버프 1개씩 — 돌파에 따라 수치 상승
        self.assertEqual(samguk.horse_buff_line("적토마", 0), "영지쟁탈 하루 +1회")
        self.assertEqual(samguk.horse_buff_line("적토마", 3), "영지쟁탈 하루 +2회")
        self.assertEqual(samguk.horse_buff_line("적로", 5), "검강화 파괴 시 25% 기적 생환")
        self.assertEqual(samguk.horse_buff_line("절영", 5), "영지쟁탈 패배 참전비 75% 환급")
        self.assertEqual(samguk.horse_buff_line("조황비전", 5), "출석 골드 +50%")
        self.assertEqual(samguk.horse_buff_line("야조옥사자", 5), "모병 비용 -30%")
        self.assertEqual(samguk.horse_buff_line("오추마", 5), "모병 병력 +7명 (10→17명)")
        self.assertEqual(samguk.horse_buff_line("백룡구", 5), "영지쟁탈 승률 +9%p")
        self.assertEqual(samguk.horse_buff_line("서량 준마", 3), "둔전 하루 +2회")
        self.assertEqual(samguk.horse_buff_line("강동 적마", 5), "검 판매 +18%")
        self.assertEqual(samguk.horse_buff_line("북방 철갑마", 5), "내 영지 방어 시 상대 영지쟁탈 승률 -10%p")
        # 기본 퀵리플라이에 명마 포함 · 튜토리얼에 명마 (≤430자 · 1말풍선)
        labels = [q["label"] for q in samguk.default_quick_replies()]
        self.assertEqual(labels, ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마",
                                  "영지쟁탈", "천하비무", "/지도"])
        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2)
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        tut_all = "\n".join(tut)
        self.assertIn("명마", tut_all)
        self.assertIn("명마 소환", tut_all)
        # [v2.7.0 → v2.8.1] 모병 한도 랭킹 차등 — 은우님 원문 튜토리얼에도 '1~4위' 반영
        self.assertIn("전투력 랭킹 1~4위", tut_all)

    # ── 02: 소환 확률 경계 — 결정적 RNG ──────────────────────────────────────
    def test_v260_02_roll_horse_rates_and_pools(self):
        cases = [
            ((0.0, 0.0), "적토마"),
            ((0.0299, 0.9), "적토마"),
            ((0.03, 0.0), "적로"),
            ((0.03, 0.25), "절영"),
            ((0.03, 0.5), "조황비전"),
            ((0.03, 0.75), "야조옥사자"),
            ((0.1799, 0.99), "야조옥사자"),
            ((0.18, 0.0), "오추마"),
            ((0.18, 0.34), "백룡구"),
            ((0.18, 0.67), "서량 준마"),
            ((0.4999, 0.99), "서량 준마"),
            ((0.50, 0.0), "강동 적마"),
            ((0.50, 0.5), "북방 철갑마"),
            ((0.9999, 0.9), "북방 철갑마"),
        ]
        for vals, expected in cases:
            self._rng_seq(*vals)
            self.assertEqual(samguk._roll_horse_name(), expected, vals)

    # ── 03: ⚔️ 모병 하루 5회 제한 ─────────────────────────────────────────────
    def test_v260_03_draft_daily_limit_and_midnight_reset(self):
        uid = "v260-draft"
        self._new(uid, gold=100_000_000, troops=0, troops_spear=0, troops_shield=0, troops_archer=0,
                  troops_reserve=0)
        # 1회차 — 모병(10명) → 1회 소모 · 남은 4/5회
        t1 = self.all_text(self.post("모병", uid))
        p = self.get_player(uid)
        self.assertEqual((p["draft_count"], p["troops"], p["gold"]), (1, 10, 95_000_000))
        self.assertIn("오늘 남은 모병: 4/5회", t1)
        # 모병 30 = 3회 → 총 4회 소모 · 남은 1/5회
        t2 = self.all_text(self.post("모병 30", uid))
        p = self.get_player(uid)
        self.assertEqual((p["draft_count"], p["troops"], p["gold"]), (4, 40, 80_000_000))
        self.assertIn("오늘 남은 모병: 1/5회", t2)
        self.assertIn("모병 3회", t2)
        # 남은 1회에 2회 요청 → 거절 · 자금 차감 0 · 카운트 불변
        t3 = self.all_text(self.post("모병 20", uid))
        p = self.get_player(uid)
        self.assertIn("남은 모병은 1/5회뿐", t3)
        self.assertIn("자금은 차감되지 않았", t3)
        self.assertEqual((p["draft_count"], p["troops"], p["gold"]), (4, 40, 80_000_000))
        # 10명 단위 아니면 거절 (횟수 미소모)
        t_bad = self.all_text(self.post("모병 15", uid))
        self.assertIn("10명 단위", t_bad)
        self.assertEqual(self.get_player(uid)["draft_count"], 4)
        # 5회차 소진
        t4 = self.all_text(self.post("모병", uid))
        self.assertIn("오늘 남은 모병: 0/5회", t4)
        # 6회차 거절
        t5 = self.all_text(self.post("모병", uid))
        self.assertIn("오늘의 모병 5회를 모두", t5)
        self.assertIn("0/5회", t5)
        p = self.get_player(uid)
        self.assertEqual((p["draft_count"], p["troops"], p["gold"]), (5, 50, 75_000_000))
        # '군량 병력'은 모병 한도와 별도 — 소진 상태에서도 정상 · 카운트 불변
        self.set_player(uid, food=40)
        t6 = self.all_text(self.post("군량 병력", uid))
        self.assertIn("병력 +10명", t6)
        p = self.get_player(uid)
        self.assertEqual((p["troops"], p["food"], p["draft_count"]), (60, 20, 5))
        # KST 자정 리셋 — 다음 날 다시 5회
        self.now = self.ts(2027, 1, 3, 0, 0, 1)
        t7 = self.all_text(self.post("모병", uid))
        p = self.get_player(uid)
        self.assertEqual(p["draft_date"], "2027-01-03")
        self.assertEqual((p["draft_count"], p["troops"]), (1, 70))
        self.assertIn("오늘 남은 모병: 4/5회", t7)
        # 실패 케이스(자금 부족)는 횟수를 소모하지 않는다
        self.set_player(uid, gold=0)
        t8 = self.all_text(self.post("모병", uid))
        self.assertIn("자금이 부족", t8)
        self.assertEqual(self.get_player(uid)["draft_count"], 1)

    # ── 04: 🐴 명마 소환 — 군량 30석 · 하루 10회 · 신규 자동 장착 · 중복 돌파 ──
    def test_v260_04_horse_summon_cost_limit_new_autoequip_and_breakthrough(self):
        uid = "v260-summon"
        self._new(uid, food=100, gold=0)
        # 첫 소환 — 적토마(3%) · 신규 · 첫 명마 자동 장착 · 전용 유화 카드
        self._rng_seq(0.01, 0.0)
        r = self.post("명마 소환", uid)
        t = self.all_text(r)
        p = self.get_player(uid)
        self.assertEqual(p["food"], 70, "군량 30석 차감")
        self.assertEqual(p["horse_count"], 1)
        self.assertEqual(p["horses"], {"적토마": {"lv": 0}})
        self.assertEqual(p["active_horse"], "적토마", "첫 명마 자동 장착")
        cards = self.cards(r)
        self.assertEqual(len(cards), 1)
        self.assertTrue(cards[0]["thumbnail"]["imageUrl"].endswith("/img/horse/chitu.jpg"), cards[0]["thumbnail"])
        for must in ("천하명마", "적토마", "신규 획득", "자동 장착", "영지쟁탈 하루 +1회",
                     "남은 군량 70석", "오늘 남은 소환 9/10회"):
            self.assertIn(must, t, must)
        # 천하명마(3%) 획득 → 천하 속보 1줄 + '기록'에서 확인
        feed = self.load_save()["duel_ranking_state"]["feed"]
        self.assertEqual(len(feed), 1)
        self.assertEqual(feed[0]["type"], "horse")
        self.assertIn("전설의 [적토마] 획득", feed[0]["text"])
        self.assertIn(self.get_player(uid)["name"], feed[0]["text"])
        self.assertIn("적토마", self.all_text(self.post("기록", uid)))
        # 중복 소환 — 같은 적토마 → +1돌 돌파 · 군량 30석 차감
        self._rng_seq(0.01, 0.0)
        t2 = self.all_text(self.post("명마 소환", uid))
        p = self.get_player(uid)
        self.assertEqual(p["horses"]["적토마"]["lv"], 1)
        self.assertEqual(p["food"], 40)
        self.assertIn("돌파", t2)
        self.assertIn("+1돌", t2)
        # 다른 명마(전마 강동 적마) — 신규지만 이미 장착 중이므로 자동 장착 안 함
        self._rng_seq(0.60, 0.0)
        r3 = self.post("명마 소환", uid)
        t3 = self.all_text(r3)
        p = self.get_player(uid)
        self.assertEqual(p["horses"]["강동 적마"], {"lv": 0})
        self.assertEqual(p["active_horse"], "적토마", "이미 장착 명마가 있으면 유지")
        self.assertNotIn("자동 장착", t3)
        self.assertTrue(self.cards(r3)[0]["thumbnail"]["imageUrl"].endswith("/img/horse/jiangdong.jpg"))
        self.assertIn("전마", t3)
        self.assertIn("검 판매 +8%", t3)
        self.assertIn("남은 군량 10석", t3)
        self.assertEqual(len(self.load_save()["duel_ranking_state"]["feed"]), 2, "적토마 외 소환은 속보 없음")
        # 군량 부족 거절 — 상태 불변
        self._rng_seq(0.01, 0.0)
        t4 = self.all_text(self.post("명마 소환", uid))
        self.assertIn("군량이 부족합니다", t4)
        self.assertIn("30석이 필요", t4)
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["horse_count"]), (10, 3))
        # +5돌 중복 → 군량 10석 환급
        self.set_player(uid, food=30, horses={"적토마": {"lv": 5}}, active_horse="적토마")
        self._rng_seq(0.01, 0.0)
        t5 = self.all_text(self.post("명마 소환", uid))
        p = self.get_player(uid)
        self.assertEqual(p["horses"]["적토마"]["lv"], 5, "+5돌 상한 유지")
        self.assertEqual(p["food"], 10, "30석 차감 후 10석 환급 = 10석")
        self.assertIn("군량 10석 환급", t5)
        # 하루 10회 제한 — 소진 시 거절 · 군량/명마 불변
        self.set_player(uid, food=100, horse_date="2027-01-02", horse_count=10)
        before = json.dumps(self.get_player(uid)["horses"], sort_keys=True)
        self._rng_seq(0.01, 0.0)
        t6 = self.all_text(self.post("명마 소환", uid))
        self.assertIn("명마 소환 10회를 모두", t6)
        p = self.get_player(uid)
        self.assertEqual((p["food"], p["horse_count"]), (100, 10))
        self.assertEqual(json.dumps(p["horses"], sort_keys=True), before)
        # KST 자정 리셋 — 다음 날 1회 가능
        self.now = self.ts(2027, 1, 3, 0, 0, 1)
        self.set_player(uid, horses={}, active_horse="")
        self._rng_seq(0.10, 0.25)  # 절영 (일품 명마 두 번째)
        t7 = self.all_text(self.post("명마 소환", uid))
        p = self.get_player(uid)
        self.assertEqual(p["horse_date"], "2027-01-03")
        self.assertEqual(p["horse_count"], 1)
        self.assertEqual(p["horses"]["절영"], {"lv": 0})
        self.assertIn("절영", t7)
        self.assertIn("영지쟁탈 패배 참전비 50% 환급", t7)
        # 별칭 4종 모두 소환으로 라우팅
        for alias in ("명마소환", "말소환", "말 뽑기", "명마 뽑기"):
            self.set_player(uid, food=100)
            self._rng_seq(0.60, 0.5)  # 북방 철갑마
            ta = self.all_text(self.post(alias, uid))
            self.assertIn("북방 철갑마", ta, alias)
            self.assertIn("내 영지 방어 시", ta, alias)

    # ── 05: 🐴 명마(마구간) · 명마 장착(이름|번호) · 별칭 · 내정보 한 줄 ────────
    def test_v260_05_stable_equip_aliases_and_info_line(self):
        uid = "v260-stable"
        self._new(uid, food=100)
        # 보유 명마 없음 — 확률 안내 + 소환 유도
        r0 = self.post("명마", uid)
        t0 = self.all_text(r0)
        self.assertIn("마구간", t0)
        self.assertIn("천하명마 3%", t0)
        self.assertIn("오늘 남은 소환: 10/10회", t0)
        self.assertEqual(self.cards(r0), [], "명마 없음 — 카드 없이 안내")
        self.assertIn("명마 소환", self._labels(r0))
        for alias in ("마구간", "말", "내 명마", "명마목록"):
            self.assertIn("마구간", self.all_text(self.post(alias, uid)), alias)
        # 소환: 적토마(lv0) → 강동 적마(lv0)
        self._rng_seq(0.01, 0.0)
        self.post("명마 소환", uid)
        self._rng_seq(0.60, 0.0)
        self.post("명마 소환", uid)
        # 명마 — 장착 명마 유화 카드 + 버프 + 돌파 + 남은 소환 + 보유 목록 + 장착 퀵리플라이
        r = self.post("명마", uid)
        t = self.all_text(r)
        cards = self.cards(r)
        self.assertEqual(len(cards), 1)
        self.assertTrue(cards[0]["thumbnail"]["imageUrl"].endswith("/img/horse/chitu.jpg"))
        for must in ("[천하명마] 적토마 +0돌", "영지쟁탈 하루 +1회", "오늘 남은 소환: 8/10회",
                     "1. [천하명마] 적토마 +0돌", "2. [전마] 강동 적마 +0돌", "👈장착",
                     "강동 적마 +0돌 — 검 판매 +8%"):
            self.assertIn(must, t, must)
        labels = self._labels(r)
        self.assertIn("명마 장착 적토마", labels)
        self.assertIn("명마 장착 강동 적마", labels)
        self.assertIn("명마 소환", labels)
        # 번호로 장착 — 2번 = 강동 적마
        r_num = self.post("명마 장착 2", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "강동 적마")
        self.assertTrue(self.cards(r_num)[0]["thumbnail"]["imageUrl"].endswith("/img/horse/jiangdong.jpg"))
        # 이름/별칭으로 장착
        self.post("탑승 적토마", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "적토마")
        self.post("말 장착 2", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "강동 적마")
        self.post("명마 선택 적토마", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "적토마")
        # 공백 없는 입력도 허용
        self.post("명마장착강동적마", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "강동 적마")
        self.post("명마 장착 적토마", uid)
        self.assertEqual(self.get_player(uid)["active_horse"], "적토마")
        # 미보유 명마 거절 — 상태 불변
        t_bad = self.all_text(self.post("명마 장착 적로", uid))
        self.assertIn("찾지 못했습니다", t_bad)
        self.assertEqual(self.get_player(uid)["active_horse"], "적토마")
        # 내정보 — 명마 한 줄 (대표 장군이 있으면 바로 아래, 없으면 무기 아래)
        t_info = self.all_text(self.post("내정보", uid))
        lines = t_info.split("\n")
        self.assertEqual(lines[2], "🐎 명마: [천하명마] 적토마 +0돌 · 영지쟁탈 하루 +1회")
        self.set_player(uid, generals={"관우": {"stars": 0, "level": 1, "xp": 0}}, active_general="관우")
        lines = self.all_text(self.post("내정보", uid)).split("\n")
        self.assertTrue(lines[2].startswith("👑 대표 장군:"), lines[2])
        self.assertEqual(lines[3], "🐎 명마: [천하명마] 적토마 +0돌 · 영지쟁탈 하루 +1회", "대표 장군 바로 아래")
        # 명마 없는 유저는 '🐎 명마: 없음' 한 줄
        t_none = self.all_text(self.post("내정보", "v260-no-horse"))
        self.assertIn("🐎 명마: 없음", t_none)

    # ── 06: 적토마(영지쟁탈 +1/+2회) · 서량 준마(둔전 +1/+2회) ──────────────────
    def test_v260_06_chitu_and_xiliang_daily_limits(self):
        uid = "v260-chitu"
        self._new(uid, gold=100_000_000, troops=100)
        self._new("v260-chitu-def", troops=20, territories={"형주": 5, "익주": 1})
        # 보유만 하고 미장착 → 기본 5회
        self.set_player(uid, horses={"적토마": {"lv": 0}, "강동 적마": {"lv": 0}}, active_horse="강동 적마")
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 5)
        self.assertIn("오늘 남은 쟁탈: 5/5회", self.all_text(self.post("영지쟁탈", uid)))
        # 적토마 +0돌 장착 → 하루 6회
        self._equip(uid, "적토마", 0)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 6)
        t_list = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("오늘 남은 쟁탈: 6/6회", t_list)
        self.assertIn("적토마: 영지쟁탈 +1회", t_list)
        self.rng(0.999)  # 패배 고정
        for i in range(1, 7):
            t = self.all_text(self.post("영지쟁탈 형주", uid))
            self.assertIn("영지쟁탈 패배", t, i)
            self.assertEqual(self.get_player(uid)["contest_count"], i)
        # 7번째 — 6회 소진 거절 · 골드 불변
        g_before = self.get_player(uid)["gold"]
        t5 = self.all_text(self.post("영지쟁탈 형주", uid))
        self.assertIn("영지쟁탈 6회를 모두", t5)
        self.assertIn("적토마 +1회 포함", t5)
        self.assertEqual(self.get_player(uid)["gold"], g_before)
        self.assertEqual(self.get_player(uid)["gold"], 40_000_000, "참전비 6회 × 1,000만")
        # +3돌 → 하루 7회 · +5돌도 최대 +2회
        self.set_player(uid, contest_date="", contest_count=0)
        self._equip(uid, "적토마", 3)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 7)
        self.assertIn("오늘 남은 쟁탈: 7/7회", self.all_text(self.post("영지쟁탈", uid)))
        self._equip(uid, "적토마", 5)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 7, "최대 +2회")

        # ── 서량 준마 — 둔전 3→4회(+3돌 5회) ──
        uid2 = "v260-xiliang"
        self._new(uid2)
        self._equip(uid2, "서량 준마", 0)
        self.assertEqual(samguk.farm_daily_limit(self.get_player(uid2)), 4)
        self.assertEqual(samguk.farm_remaining_today(self.get_player(uid2), self.now), 4)
        self.assertIn("오늘 남은 둔전: 4/4회", self.all_text(self.post("군량", uid2)))
        self.rng(0.5)  # 풍년 아님
        with mock.patch.object(samguk.random, "randint", return_value=30):
            for i in range(1, 5):
                t = self.all_text(self.post("둔전", uid2))
                self.assertIn("수확", t)
                self.assertIn("오늘 남은 둔전: %d/4회" % (4 - i), t)
                if i == 4:
                    self.assertIn("서량 준마: 둔전 +1회", t)
            t5 = self.all_text(self.post("둔전", uid2))
        self.assertIn("오늘의 둔전 수확은 모두", t5)
        self.assertIn("4/4회", t5)
        self.assertEqual(self.get_player(uid2)["farm_count"], 4)
        self._equip(uid2, "서량 준마", 3)
        self.assertEqual(samguk.farm_daily_limit(self.get_player(uid2)), 5)
        self._equip(uid2, "서량 준마", 5)
        self.assertEqual(samguk.farm_daily_limit(self.get_player(uid2)), 5, "최대 +2회")
        # 미장착 → 기본 3회
        self.set_player(uid2, horses={}, active_horse="")
        self.assertEqual(samguk.farm_daily_limit(self.get_player(uid2)), 3)

    # ── 07: 적로(검강화 파괴 생환) · 절영(영지쟁탈 패배 참전비 환급) ────────────
    def test_v260_07_dilu_enhance_save_and_jueying_contest_refund(self):
        uid = "v260-dilu"
        self._new(uid, gold=100_000_000, enhance_level=10, tier=1, first_destroy_shield=True,
                  protect_tickets=2, protect_mode="off")
        self._equip(uid, "적로", 0)
        cost = samguk.enhance_cost(10)
        # '파괴' 판정(roll 99 ≥ 98) → 적로 생환(roll 0 < 15%) · 최초 방어/파괴방지권 미소모 · 단계 유지
        self._rng_seq(0.99, 0.0)
        t = self.all_text(self.post("검강화", uid))
        p = self.get_player(uid)
        self.assertIn("적로의 가호", t)
        self.assertIn("단계 강을 뛰어넘듯", t)
        self.assertEqual(p["enhance_level"], 10)
        self.assertIs(p["first_destroy_shield"], True, "최초 파괴 방어 미소모")
        self.assertEqual(p["protect_tickets"], 2, "파괴방지권 미소모")
        self.assertEqual(p["gold"], 100_000_000 - cost)
        # 파방강화에서도 생환 시 방어 수단 미소모
        self._rng_seq(0.99, 0.10)  # 10 < 15 → 생환
        t2 = self.all_text(self.post("파방강화", uid))
        p = self.get_player(uid)
        self.assertIn("적로의 가호", t2)
        self.assertEqual(p["enhance_level"], 10)
        self.assertIs(p["first_destroy_shield"], True)
        self.assertEqual(p["protect_tickets"], 2)
        # 생환 실패(roll 15 ≥ 15%) → 파방강화의 최초 파괴 방어가 평소처럼 소모
        self._rng_seq(0.99, 0.15)
        t3 = self.all_text(self.post("파방강화", uid))
        p = self.get_player(uid)
        self.assertNotIn("적로의 가호", t3)
        self.assertIn("최초 파괴 방어 발동", t3)
        self.assertIs(p["first_destroy_shield"], False)
        self.assertEqual(p["protect_tickets"], 2)
        self.assertEqual(p["enhance_level"], 10)
        # +5돌 = 25% 상한 경계
        self._equip(uid, "적로", 5)
        self.assertEqual(samguk.horse_dilu_save_rate(self.get_player(uid)), 25.0)
        self._rng_seq(0.99, 0.249)
        self.assertIn("적로의 가호", self.all_text(self.post("검강화", uid)))
        self.assertEqual(self.get_player(uid)["enhance_level"], 10)
        self._rng_seq(0.99, 0.25)
        self.assertIn("무기 파괴", self.all_text(self.post("검강화", uid)))
        self.assertEqual(self.get_player(uid)["enhance_level"], 0)
        # 적로 미장착 → 파괴 경로에 추가 RNG 없음(단일 roll) · 기존 규칙 그대로
        self.set_player(uid, enhance_level=10,
                        horses={"적로": {"lv": 5}, "강동 적마": {"lv": 0}}, active_horse="강동 적마")
        self._rng_seq(0.99)  # 추가 호출이 있으면 StopIteration → 실패
        t4 = self.all_text(self.post("검강화", uid))
        self.assertIn("무기 파괴", t4)
        self.assertNotIn("적로의 가호", t4)
        self.assertEqual(self.get_player(uid)["enhance_level"], 0)

        # ── 절영 — 영지쟁탈 패배 참전비 환급 ──
        jd = "v260-jueying"
        self._new(jd, gold=10_000_000, troops=100, contest_date="", contest_count=0)
        self._new("v260-jueying-def", troops=20, territories={"형주": 5, "익주": 1})
        self._equip(jd, "절영", 0)
        self.rng(0.999)  # 패배
        t = self.all_text(self.post("영지쟁탈 형주", jd))
        self.assertIn("영지쟁탈 패배", t)
        self.assertIn("절영의 가호", t)
        self.assertIn("50% 환급", t)
        self.assertEqual(self.get_player(jd)["gold"], 5_000_000, "참전비 1,000만 → 50% 환급")
        # +5돌 75% 환급
        self.set_player(jd, gold=10_000_000, contest_date="", contest_count=0)
        self._equip(jd, "절영", 5)
        self.rng(0.999)
        t2 = self.all_text(self.post("영지쟁탈 형주", jd))
        self.assertIn("75% 환급", t2)
        self.assertEqual(self.get_player(jd)["gold"], 7_500_000)
        # 승리 시에는 환급 없음
        self.set_player(jd, gold=10_000_000, contest_date="", contest_count=0)
        self._equip(jd, "절영", 5)
        self.rng(0.0)  # 승리
        t3 = self.all_text(self.post("영지쟁탈 형주", jd))
        self.assertIn("영지쟁탈 승리", t3)
        self.assertNotIn("절영의 가호", t3)
        self.assertEqual(self.get_player(jd)["gold"], 20_000_000, "[v2.10.0] 참전비 -1,000만 + 승리 상금 +2,000만 = 2,000만")
        # 다른 명마 장착 중(절영 미장착) → 환급 없음
        self.set_player(jd, gold=10_000_000, contest_date="", contest_count=0,
                        horses={"절영": {"lv": 5}, "강동 적마": {"lv": 0}}, active_horse="강동 적마")
        self.rng(0.999)
        t4 = self.all_text(self.post("영지쟁탈 익주", jd))
        self.assertIn("영지쟁탈 패배", t4)
        self.assertNotIn("절영의 가호", t4)
        self.assertEqual(self.get_player(jd)["gold"], 0)

    # ── 08: 조황비전(출석) · 야조옥사자·오추마(모병) · 강동 적마(검 판매) ───────
    def test_v260_08_zhua_attendance_yezhao_wuzhui_draft_and_jiangdong_sell(self):
        # ── 조황비전 — 출석 기본 골드 +25% ~ +50% ── (같은 주 안: 1/1~1/3 → 주간 결산 없음)
        self.now = self.ts(2027, 1, 1, 10, 0, 0)
        uid = "v260-zhua"
        self._new(uid, gold=0)
        self._equip(uid, "조황비전", 0)
        t = self.all_text(self.post("출석", uid))
        self.assertIn("조황비전", t)
        self.assertIn("+25%", t)
        self.assertEqual(self.get_player(uid)["gold"], 12_500_000, "1일차 1,000만 +25% = 1,250만")
        self.assertEqual(self.get_player(uid)["attendance_streak"], 1)
        # 다음 날 +5돌 → +50%
        self.now = self.ts(2027, 1, 2, 9, 0, 0)
        self.set_player(uid, horses={"조황비전": {"lv": 5}}, active_horse="조황비전")
        t2 = self.all_text(self.post("출석", uid))
        self.assertIn("+50%", t2)
        # [v2.8.0] 전날(1/1) 출석으로 자동 청원된 천자 하사 황은 +1억(유일 청원자)
        self.assertEqual(self.get_player(uid)["gold"], 12_500_000 + 100_000_000 + 13_000_000 + 6_500_000,
                         "2일차 1,300만 + 50% = 1,950만 + 천자 하사 황은 1억")
        # 다른 명마 장착 중(조황비전 미장착) → 보너스 없음
        self.now = self.ts(2027, 1, 3, 9, 0, 0)
        self.set_player(uid, horses={"조황비전": {"lv": 5}, "강동 적마": {"lv": 0}}, active_horse="강동 적마")
        before = self.get_player(uid)["gold"]
        t3 = self.all_text(self.post("출석", uid))
        self.assertNotIn("조황비전의 가호", t3)
        self.assertEqual(self.get_player(uid)["gold"], before + 100_000_000 + 16_000_000,
                         "3일차 기본 1,600만 그대로 + 천자 하사 황은 1억")

        # ── 야조옥사자(모병 비용 -%) ──
        d = "v260-draft-horse"
        self._new(d, gold=50_000_000, troops=0, troops_reserve=0, food=0)
        self._equip(d, "야조옥사자", 0)
        t = self.all_text(self.post("모병", d))
        self.assertIn("야조옥사자", t)
        self.assertIn("-15%", t)
        self.assertEqual(self.get_player(d)["gold"], 50_000_000 - 4_250_000, "500만 -15% = 425만")
        self.assertEqual((self.get_player(d)["draft_count"], self.get_player(d)["troops"]), (1, 10))
        # +5돌 -30% · 모병 30 = 3회 소모
        self.set_player(d, gold=50_000_000, draft_date="", draft_count=0)
        self._equip(d, "야조옥사자", 5)
        t = self.all_text(self.post("모병 30", d))
        self.assertIn("-30%", t)
        self.assertEqual(self.get_player(d)["gold"], 50_000_000 - 10_500_000, "1,500만 -30% = 1,050만")
        self.assertEqual(self.get_player(d)["draft_count"], 3, "모병 3회 소모")
        # ── 오추마(병력 +2명=12명, +1명×돌파, 상한 +7명) ──
        self.set_player(d, gold=50_000_000, draft_date="", draft_count=0, troops=0, troops_reserve=0)
        self._equip(d, "오추마", 0)
        t = self.all_text(self.post("모병", d))
        self.assertIn("오추마", t)
        self.assertIn("12명", t)
        p = self.get_player(d)
        self.assertEqual((p["gold"], p["troops"], p["draft_count"]), (45_000_000, 12, 1))
        self.assertIn("오늘 남은 모병: 4/5회", t)
        self.set_player(d, gold=50_000_000, draft_date="", draft_count=0, troops=0, troops_reserve=0)
        self._equip(d, "오추마", 5)
        self.post("모병 20", d)
        p = self.get_player(d)
        self.assertEqual((p["troops"], p["draft_count"], p["gold"]), (34, 2, 40_000_000), "17명 × 2회")
        # 다른 명마 장착 중(오추마 미장착) → 기존 10명 그대로
        self.set_player(d, gold=20_000_000, draft_date="", draft_count=0, troops=0, troops_reserve=0,
                        horses={"오추마": {"lv": 5}, "강동 적마": {"lv": 0}}, active_horse="강동 적마")
        self.post("모병", d)
        p = self.get_player(d)
        self.assertEqual((p["troops"], p["gold"]), (10, 15_000_000))

        # ── 강동 적마 — 검 판매 +8% ~ +18% ──
        s = "v260-sell"
        self._new(s, gold=0, tier=1, enhance_level=20)
        self._equip(s, "강동 적마", 0)
        t = self.all_text(self.post("검판매", s))
        self.assertIn("강동 적마", t)
        self.assertIn("+8%", t)
        self.assertEqual(self.get_player(s)["gold"], 432_000_000, "4억 +8% = 4억 3,200만")
        self.set_player(s, gold=0, tier=1, enhance_level=20)
        self._equip(s, "강동 적마", 5)
        t2 = self.all_text(self.post("검판매", s))
        self.assertIn("+18%", t2)
        self.assertEqual(self.get_player(s)["gold"], 472_000_000, "4억 +18% = 4억 7,200만")
        # 다른 명마 장착 중(강동 적마 미장착) → 기존 판매가 그대로
        self.set_player(s, gold=0, tier=1, enhance_level=20,
                        horses={"강동 적마": {"lv": 5}, "적토마": {"lv": 0}}, active_horse="적토마")
        self.post("검판매", s)
        self.assertEqual(self.get_player(s)["gold"], 400_000_000)
        # 만 원 단위 반올림 헬퍼
        self.assertEqual(samguk._round_man_won(123_456), 120_000)
        self.assertEqual(samguk._round_man_won(125_000), 130_000)
        self.assertEqual(samguk._round_man_won(4_250_000), 4_250_000)

    # ── 09: 백룡구(공격 승률 +) · 북방 철갑마(방어 시 상대 승률 -) ─────────────
    def test_v260_09_bailong_and_ironhorse_contest_chance(self):
        att = self._p("공격자", troops=100)
        dfd = self._p("수비자", troops=100)
        self.assertEqual(samguk.territory_contest_chance(att, dfd, 1), (50.0, 50.0, 0.0))
        # 백룡구 — +4.0%p (+1.0×돌파, 상한 +9.0%p)
        att_b = dict(att); att_b["horses"] = {"백룡구": {"lv": 0}}; att_b["active_horse"] = "백룡구"
        self.assertAlmostEqual(samguk.territory_contest_chance(att_b, dfd, 1)[0], 54.0)
        att_b5 = dict(att); att_b5["horses"] = {"백룡구": {"lv": 5}}; att_b5["active_horse"] = "백룡구"
        self.assertAlmostEqual(samguk.territory_contest_chance(att_b5, dfd, 1)[0], 59.0)
        # 북방 철갑마 — 방어 시 상대 승률 -5.0%p (+1.0×돌파, 상한 -10.0%p)
        dfd_i = dict(dfd); dfd_i["horses"] = {"북방 철갑마": {"lv": 0}}; dfd_i["active_horse"] = "북방 철갑마"
        self.assertAlmostEqual(samguk.territory_contest_chance(att, dfd_i, 1)[0], 45.0)
        dfd_i5 = dict(dfd); dfd_i5["horses"] = {"북방 철갑마": {"lv": 5}}; dfd_i5["active_horse"] = "북방 철갑마"
        self.assertAlmostEqual(samguk.territory_contest_chance(att, dfd_i5, 1)[0], 40.0)
        # 둘 다 장착 — +4 - 5 = -1
        self.assertAlmostEqual(samguk.territory_contest_chance(att_b, dfd_i, 1)[0], 49.0)
        # 보유만 하고 미장착 → 효과 없음
        att_off = dict(att); att_off["horses"] = {"백룡구": {"lv": 5}, "강동 적마": {"lv": 0}}
        att_off["active_horse"] = "강동 적마"
        self.assertEqual(samguk.territory_contest_chance(att_off, dfd, 1), (50.0, 50.0, 0.0))
        dfd_off = dict(dfd); dfd_off["horses"] = {"북방 철갑마": {"lv": 5}}; dfd_off["active_horse"] = ""
        self.assertEqual(samguk.territory_contest_chance(att, dfd_off, 1), (50.0, 50.0, 0.0))
        # 최종 20~80 클램프 유지
        strong_a = self._p("강공", troops=390)
        strong_a["horses"] = {"백룡구": {"lv": 0}}; strong_a["active_horse"] = "백룡구"
        weak_d = self._p("약수", troops=110)
        self.assertEqual(samguk.territory_contest_chance(strong_a, weak_d, 1)[0], 80.0, "78 + 4 = 82 → 80 상한")
        weak_a = self._p("약공", troops=10)
        strong_d = self._p("강수", troops=90)
        strong_d["horses"] = {"북방 철갑마": {"lv": 5}}; strong_d["active_horse"] = "북방 철갑마"
        self.assertEqual(samguk.territory_contest_chance(weak_a, strong_d, 1)[0], 20.0, "25 - 10 = 15 → 20 하한")
        # 실제 영지쟁탈 라우트 — 승률 표기 + 문구
        a_uid = "v260-bailong"
        self._new(a_uid, gold=50_000_000, troops=100, contest_date="", contest_count=0,
                  territories={"수춘": 1, "남양": 1})
        self._new("v260-bailong-def", troops=100, territories={"형주": 1, "익주": 1})
        self._equip(a_uid, "백룡구", 0)
        self.rng(0.999)
        t = self.all_text(self.post("영지쟁탈 형주", a_uid))
        self.assertIn("승률 54.0%", t)
        self.assertIn("백룡구 +4%p", t)
        # 방어자 북방 철갑마 +5돌 → 40.0%
        self._equip("v260-bailong-def", "북방 철갑마", 5)
        self.set_player(a_uid, gold=50_000_000, contest_date="", contest_count=0)
        self.rng(0.999)
        t2 = self.all_text(self.post("영지쟁탈 익주", a_uid))
        self.assertIn("승률 44.0%", t2, "백룡구 +4 - 북방 철갑마 -10 = 44.0%")
        self.assertIn("백룡구 +4%p", t2)
        self.assertIn("북방 철갑마 -10%p", t2)

    # ── 10: /img/horse 화이트리스트 · 800×400 JPEG · 용량 ────────────────────
    def test_v260_10_horse_art_route_whitelist_and_assets(self):
        c = samguk.app.test_client()
        for key in samguk.HORSE_ART_KEYS:
            r = c.get("/img/horse/%s.jpg" % key, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, key)
            self.assertEqual(r.mimetype, "image/jpeg", key)
            self.assertIn("max-age=86400", r.headers.get("Cache-Control", ""), key)
            r.close()
        for bad in ("evil", "chitu.jpg", "CHITU", "scene", "duel", "chitu_extra"):
            r = c.get("/img/horse/%s.jpg" % bad, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, bad)
        r = c.get("/img/horse/chitu", headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 404, "확장자 없는 경로")
        for evil_path in ("/img/horse/..%2Fscenes%2Fduel.jpg", "/img/horse/%2e%2e%2fscenes%2fduel.jpg",
                          "/img/horse/../scenes/duel.jpg"):
            r = c.get(evil_path, headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 404, evil_path)
        d = os.path.join(samguk.STATIC_DIR, "horses")
        total = 0
        self.assertEqual(len(samguk.HORSE_ART_KEYS), 10)
        for key, fname in samguk.HORSE_ART_KEYS.items():
            path = os.path.join(d, fname)
            self.assertTrue(os.path.isfile(path), fname)
            total += os.path.getsize(path)
            if samguk.PIL_AVAILABLE:
                from PIL import Image as _Image
                with _Image.open(path) as im:
                    self.assertEqual(im.size, (800, 400), fname)
                    self.assertEqual(im.format, "JPEG", fname)
        self.assertGreaterEqual(total, 400 * 1024, "명마 카드 총 용량 400KB 이상")
        self.assertLessEqual(total, 900 * 1024, "명마 카드 총 용량 900KB 이하")
        # horse_image_url — https 베이스 + 화이트리스트 키만
        with samguk.app.test_request_context("/", headers=BASE_HEADERS):
            self.assertEqual(samguk.horse_image_url("chitu"),
                             "https://samguk-bot-1.onrender.com/img/horse/chitu.jpg")
            self.assertEqual(samguk.horse_image_url("evil"), "")
            self.assertEqual(samguk.horse_image_url("../scenes/duel"), "")
        with samguk.app.test_request_context("/", headers={"X-Forwarded-Proto": "http",
                                                           "X-Forwarded-Host": "samguk-bot-1.onrender.com"}):
            self.assertEqual(samguk.horse_image_url("chitu"), "", "http 베이스면 카드 이미지 없음")
        # 명마 카드가 basicCard 썸네일로 실제 응답에 실린다
        uid = "v260-card"
        self._new(uid, food=30)
        self._rng_seq(0.10, 0.5)  # 조황비전
        r = self.post("명마 소환", uid)
        self.assertTrue(self.cards(r)[0]["thumbnail"]["imageUrl"].endswith("/img/horse/zhua.jpg"))
        r2 = self.post("명마", uid)
        self.assertTrue(self.cards(r2)[0]["thumbnail"]["imageUrl"].endswith("/img/horse/zhua.jpg"))
        # http(비-https) 요청에서는 이미지 없이 simpleText 폴백 (2461 방지)
        self.set_player(uid, food=30)
        self._rng_seq(0.10, 0.5)
        fb = self.post("명마 소환", uid, headers={"X-Forwarded-Proto": "http",
                                                  "X-Forwarded-Host": "samguk-bot-1.onrender.com"})
        self.assertEqual(self.cards(fb), [])
        self.assertIn("조황비전", self.all_text(fb))

    # ── 11: 천하비무 무변 · /전장 푸터 v2.6.0 · /health ──────────────────────
    def test_v260_11_arena_untouched_footer_and_health(self):
        self.assertEqual(samguk.DAILY_DUEL_LIMIT, 10)
        self.assertEqual(samguk.DUEL_AI_DAILY_LIMIT, 20)
        self.assertEqual(samguk.DUEL_AI_DAILY_TICKET_CAP, 3)
        self.assertEqual(samguk.DUEL_RATING_K, 36)
        self.assertEqual(samguk.DUEL_RATING_START, 1000)
        self.assertEqual(samguk.DUEL_RATING_FLOOR, 600)
        self.assertEqual(samguk.ARENA_RESET_VERSION, "2027-01-01-v1")
        self.assertEqual(samguk.LEGACY_MATERIAL_COMP_VERSION, "2027-01-02-v1")
        import inspect
        for fn in (samguk._cmd_duel, samguk.duel_round):
            src = inspect.getsource(fn).lower()
            self.assertNotIn("horse", src, fn.__name__)
            self.assertNotIn("명마", src, fn.__name__)
        uid = "v260-arena"
        self._new(uid)
        t = self.all_text(self.post("천하비무", uid))
        self.assertIn("천하비무", t)
        # /health
        h = self.client.get("/health").get_json()
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["version"], "2.10.1")
        self.assertTrue(h["storage_ok"])
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertFalse(h["legacy_comp_applied_on_boot"])
        self.assertEqual(h["scenes"], 18)
        self.assertEqual(h["territories"], 15)
        self.assertNotIn("horse", json.dumps(h).lower())
        # /전장 푸터 v2.6.0
        self.post("군령 pw-2600", uid)
        name = self.get_player(uid)["name"]
        c = samguk.app.test_client()
        r_login = c.post("/%EC%A0%84%EC%9E%A5/login", data={"name": name, "password": "pw-2600"},
                         headers=BASE_HEADERS)
        self.assertEqual(r_login.status_code, 302)
        page = c.get("/%EC%A0%84%EC%9E%A5", headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("삼국의 서막 v2.10.1", page)
        self.assertNotIn("삼국의 서막 v2.5.1", page)
        # 공개 화면 200
        for path in ("/지도", "/거래소"):
            r = c.get("/" + urllib.parse.quote(path.strip("/")), headers=BASE_HEADERS)
            self.assertEqual(r.status_code, 200, path)
            r.close()

    # ── 12: 기존 13명 DB 보존 · 마커 유지 · 다른 유저 100% 불변 ──────────────
    def test_v260_12_existing_db_13_players_preserved(self):
        wk = samguk.kst_week_key(self.now)
        fixture = {}
        for i in range(1, 14):
            p = samguk.new_player("군주%d" % i, self.now)
            p.update({"gold": 1_000_000 * i, "food": 10 * i, "protect_tickets": i,
                      "general_tickets": i % 3, "week_score": i * 10, "duel_rating": 1000 + i,
                      "week_key": wk, "territory_week_key": wk, "created_at": self.now - i})
            if i == 1:
                p.update({"gold": 500_000_000, "food": 200, "territories": {"형주": 3},
                          "generals": {"관우": {"stars": 2, "level": 7, "xp": 30}}, "active_general": "관우",
                          "weapon": "청룡언월도", "enhance_level": 12, "tier": 1,
                          "week_score": 500, "duel_rating": 1180, "duel_peak_rating": 1200,
                          "duel_season_plays": 3})
            if i == 2:
                p.update({"territories": {"익주": 2}, "generals": {"여포": {"stars": 1, "level": 5, "xp": 10}},
                          "active_general": "여포", "weapon": "방천화극", "enhance_level": 18, "tier": 2})
            fixture["p%d" % i] = p
        fixture["duel_ranking_state"] = {
            "last_settled_season": "S1", "last_results": [], "feed": [],
            "reset_version": "2027-01-01-v1", "legacy_material_comp_version": "2027-01-02-v1",
        }
        fixture["pvp_rooms"] = {}
        fixture["imperial_seal"] = {
            "initialized": True, "holder_uid": "p1", "territory": "형주",
            "location_version": 3, "acquired_at": self.now, "last_moved_at": self.now,
            "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
            "history_count": 1, "discoveries": {},
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(fixture, f, ensure_ascii=False)
        samguk.reset_storage_state()
        h = self.client.get("/health").get_json()
        self.assertEqual(h["players"], 13)
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertFalse(h["legacy_comp_applied_on_boot"], "이미 정산된 DB — 재지급 없음")
        self.assertTrue(h["arena_reset_marker_ok"])
        before_others = {f"p{i}": json.dumps(fixture[f"p{i}"], sort_keys=True, ensure_ascii=False)
                         for i in range(2, 14)}
        before_p1 = copy.deepcopy(fixture["p1"])
        # p1로 새 기능 실행 — 명마 소환(적토마) · 모병 · 출석 · 명마 · 내정보 · 기록
        self._rng_seq(0.01, 0.0)
        t = self.all_text(self.post("명마 소환", "p1"))
        self.assertIn("적토마", t)
        self.post("모병", "p1")
        self.post("출석", "p1")
        self.post("명마", "p1")
        self.post("내정보", "p1")
        t_rec = self.all_text(self.post("기록", "p1"))
        self.assertIn("전설의 [적토마] 획득", t_rec)
        db = self.load_save()
        self.assertEqual(samguk.player_count(db), 13)
        # 다른 12명 100% 불변
        for i in range(2, 14):
            self.assertEqual(json.dumps(db[f"p{i}"], sort_keys=True, ensure_ascii=False),
                             before_others[f"p{i}"], f"p{i} 완전 불변")
        # p1의 기존 자산·기록 보존
        p1 = db["p1"]
        for k in ("protect_tickets", "general_tickets", "week_score", "duel_rating", "duel_peak_rating",
                  "territories", "generals", "active_general", "weapon", "enhance_level", "tier",
                  "created_at", "name", "faction"):
            self.assertEqual(p1[k], before_p1[k], f"p1.{k} 보존")
        self.assertEqual(p1["food"], before_p1["food"] - 30, "군량 30석만 명마 소환에 사용")
        # [v2.8.0] 출석 +1,000만 + 영지 세금 형주3(300만) - 모병 500만
        self.assertEqual(p1["gold"], before_p1["gold"] + 10_000_000 + 3_000_000 - 5_000_000,
                         "출석 +1,000만 + 영지 세금 300만 · 모병 -500만")
        self.assertEqual(p1["horses"], {"적토마": {"lv": 0}})
        self.assertEqual(p1["active_horse"], "적토마")
        self.assertEqual(p1["draft_count"], 1)
        self.assertEqual(p1["horse_count"], 1)
        # 마커·기존 최상위 키 유지
        st = db["duel_ranking_state"]
        self.assertEqual(st["reset_version"], "2027-01-01-v1")
        self.assertEqual(st["legacy_material_comp_version"], "2027-01-02-v1")
        # [v2.8.0] 새 최상위 DB 키는 천자 하사 상태(royal_grant_state) 하나뿐 — 출석 시 자동 청원 등록
        self.assertEqual(set(db.keys()) - {"royal_grant_state"}, set(fixture.keys()), "새 최상위 DB 키는 royal_grant_state 뿐")
        self.assertIn("p1", db["royal_grant_state"]["entries_by_date"][samguk.today_kst(self.now)],
                      "[v2.8.0] 출석 성공 시 천자 하사 자동 청원 1장")
        self.assertEqual(len(db["royal_grant_state"]["entries_by_date"][samguk.today_kst(self.now)]), 1)
        # 재시작 시뮬레이션 — 새 필드 포함해 그대로 유지 · 추가 지급 0
        samguk.reset_storage_state()
        h2 = self.client.get("/health").get_json()
        self.assertEqual(h2["players"], 13)
        self.assertFalse(h2["legacy_comp_applied_on_boot"])
        self.assertTrue(h2["legacy_comp_marker_ok"])
        self.assertTrue(h2["arena_reset_marker_ok"])


# ══════════════════════════════════════════════════════════════════════════════
class TestV270ReserveStackAndNoAutoAscend(SamgukTestCase):
    """[v2.7.0] 👑 보유 장군 전체 중첩 · ⚔️ 2티어 +20강 자동 초기화 제거 · ⚔️ 모병 랭킹 한도(1~4위 5회·5위 이하 10회)
    · 📋 국가업무 · 📜 튜토리얼 카테고리형 · ❓ FALLBACK_TEXT 한 줄.
    """

    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)
        samguk.now_ts = lambda: self.now

    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    def _rng_seq(self, *vals):
        it = iter(vals)
        samguk._rng = lambda: next(it)

    def _labels(self, data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    # ── 01: 상수 · 장군 0명/1명일 때 기존 계산 100% 동일 ─────────────────────
    def test_v270_01_constants_and_zero_or_one_general_identical(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.GENERAL_RESERVE_STACK_RATE, 0.20)
        self.assertEqual(samguk.DAILY_DRAFT_TOP_RANK, 4)
        self.assertEqual(samguk.DAILY_DRAFT_LIMIT_TOP, 5)
        self.assertEqual(samguk.DAILY_DRAFT_LIMIT_CATCHUP, 10)
        self.assertEqual(samguk.DAILY_DRAFT_LIMIT, 5)
        # 0명 — 기존 공식 그대로
        base = {"name": "무명", "troops": 50, "enhance_level": 10, "tier": 1, "weapon": "청룡언월도",
                "territories": {"형주": 2}, "generals": {}, "active_general": ""}
        self.assertEqual(samguk.general_power_bonus(base), 0)
        self.assertEqual(samguk.general_troop_equiv(base), 0)
        self.assertEqual(samguk.calc_power(base), 50 * 10 + 10 * 15 + 2 * 25)
        self.assertEqual(samguk.general_reserve_count(base), 0)
        self.assertEqual(samguk.general_reserve_power_bonus(base), 0)
        self.assertEqual(samguk.general_reserve_duel_bonus(base), {"hp": 0.0, "atk": 0.0, "def": 0.0})
        self.assertEqual(samguk.general_battle_line(base), "")
        st0 = samguk.duel_player_stats(base)
        sword = samguk.duel_sword_contribution(base)
        self.assertEqual(sword, {"atk": 160.0, "def": 60.0, "hp": 300, "crit": 5.0, "tier": 1, "enhance": 10})
        self.assertEqual((st0["hp"], st0["atk"], st0["def"], st0["crit"]),
                         (700 + 300, 35 + 160.0, 15 + 60.0, 10.0 + 5.0))
        self.assertEqual((st0["power"], st0["troop_equiv"], st0["general"]), (0, 0, ""))
        # 1명(대표만) — 기존 공식 그대로, 중첩 보너스 0
        one = dict(base, generals={"관우": {"stars": 1, "level": 3, "xp": 0}}, active_general="관우")
        exp_one = int(round(3000 * 1.10 * 1.12 * 1.15 * 1.35))  # 공명 1.15 × 관우 검 강화 1.35
        self.assertEqual(exp_one, 5738)
        self.assertEqual(samguk.general_power_bonus(one), exp_one)
        self.assertEqual(samguk.general_reserve_count(one), 0)
        self.assertEqual(samguk.general_reserve_power_bonus(one), 0)
        self.assertEqual(samguk.calc_power(one), samguk.calc_power(base) + exp_one)
        self.assertEqual(samguk.general_troop_equiv(one), int(round(exp_one / 10.0)))
        st1 = samguk.duel_player_stats(one)
        mult = 1.10 * 1.12 * 1.15
        self.assertEqual(st1["hp"], int(round(3100 * mult)) + 300)
        self.assertEqual(st1["atk"], round(860 * mult + 160.0, 2))
        self.assertEqual(st1["def"], round(310 * mult + 60.0, 2))
        self.assertEqual(st1["crit"], 10.0 + 12.0 + 5.0 + 10.0)
        self.assertEqual(st1["crit_dmg"], 0.6)
        self.assertEqual(st1["power"], exp_one)
        self.assertEqual(st1["troop_equiv"], int(round(exp_one / 10.0)))
        self.assertEqual(samguk.general_battle_line(one),
                         "• 대표 장군 [일품 명장] 관우 Lv.3 +1돌 ⭐공명 — 전투력 +5,738 (병력 +574명 체감!)")
        # 1명 + atk_pct/def_pct 장군은 기존처럼 pct를 장군+검 전체에 적용 — 100% 동일
        for gname, pct_key in (("조인", "def_pct"), ("서황", "atk_pct")):
            p = dict(base, generals={gname: {"stars": 0, "level": 1, "xp": 0}}, active_general=gname)
            st = samguk.duel_player_stats(p)
            info = samguk.GENERAL_GRADE_INFO["선봉 무장"]  # 1200/2200/620/220
            exp_hp = int(round(info["hp"])) + 300
            exp_atk = round((info["atk"] + 160.0) * (1.10 if pct_key == "atk_pct" else 1.0), 2)
            exp_def = round((info["def"] + 60.0) * (1.18 if pct_key == "def_pct" else 1.0), 2)
            self.assertEqual((st["hp"], st["atk"], st["def"]), (exp_hp, exp_atk, exp_def), gname)

    # ── 02: 대표 1명 + 중첩 2명 — 20% 정확 합산 · 대표 전용 효과만 ──────────
    def test_v270_02_reserve_stack_exact_and_active_only_fx(self):
        gens3 = {"관우": {"stars": 1, "level": 3, "xp": 0},
                 "여포": {"stars": 0, "level": 1, "xp": 0},
                 "조운": {"stars": 2, "level": 5, "xp": 0}}
        p = {"name": "주군", "troops": 0, "enhance_level": 0, "tier": 1, "weapon": "청룡언월도",
             "territories": {}, "generals": gens3, "active_general": "관우"}
        active_power = int(round(3000 * 1.10 * 1.12 * 1.15 * 1.35))   # 관우 대표 100% (공명·검 +35%)
        self.assertEqual(active_power, 5738)
        r_yeopo = 5000 * 1.0 * 1.0 * 0.20
        r_joun = 3000 * 1.20 * 1.24 * 0.20          # 조운 Lv5(+20%) +2돌(+24%)
        self.assertEqual(samguk.general_reserve_count(p), 2)
        self.assertEqual(samguk.general_reserve_names(p), ["여포", "조운"])
        self.assertEqual(samguk.general_reserve_power_bonus(p), int(round(r_yeopo + r_joun)))
        self.assertEqual(samguk.general_reserve_power_bonus(p), 1893)
        self.assertEqual(samguk.general_power_bonus(p), active_power + 1893)
        self.assertEqual(samguk.general_power_bonus(p), 7631)
        self.assertEqual(samguk.general_reserve_troop_equiv(p), int(round(1893 / 10.0)))
        self.assertEqual(samguk.general_troop_equiv(p), int(round(7631 / 10.0)))
        self.assertEqual(samguk.calc_power(p), 7631)
        # 천하비무 — 대표 100% (공명·치명타 +12%p·검 강화 +35%) + 중첩 각 20% (공명·스킬·치명타 미적용)
        mult = 1.10 * 1.12 * 1.15
        rd = samguk.general_reserve_duel_bonus(p)
        exp_hp_r = 3900 * 0.20 + 3100 * 1.20 * 1.24 * 0.20
        exp_atk_r = 1100 * 0.20 + 860 * 1.20 * 1.24 * 0.20
        exp_def_r = 390 * 0.20 + 310 * 1.20 * 1.24 * 0.20
        self.assertAlmostEqual(rd["hp"], exp_hp_r, places=6)
        self.assertAlmostEqual(rd["atk"], exp_atk_r, places=6)
        self.assertAlmostEqual(rd["def"], exp_def_r, places=6)
        st = samguk.duel_player_stats(p)
        self.assertEqual(st["hp"], int(round(3100 * mult + exp_hp_r)) + 120)
        self.assertEqual(st["atk"], round(860 * mult + 40.0 + exp_atk_r, 2))
        self.assertEqual(st["def"], round(310 * mult + 20.0 + exp_def_r, 2))
        self.assertEqual(st["crit"], 32.0, "기본 10 + 관우 12 + 공명 10 (조운 crit_pct 8은 중첩 제외)")
        self.assertEqual(st["crit_dmg"], 0.6)
        self.assertEqual(st["power"], 7631)
        self.assertEqual(st["troop_equiv"], 763)
        self.assertEqual(st["general"], "관우")
        self.assertEqual(st["fx"], samguk.GENERALS["관우"]["fx"])
        self.assertEqual(st["skill"], samguk.GENERALS["관우"]["skill"])
        self.assertTrue(st["resonance"])
        self.assertIn("관우", st["label"])
        self.assertNotIn("조운", st["label"])
        # 대표를 여포로 바꾸면 관우는 중첩(공명·검 강화 +35% 미적용 · 순수 20%)
        p2 = dict(p, active_general="여포")
        self.assertFalse(samguk.weapon_resonates(p2, "여포"))
        self.assertEqual(samguk.general_power_bonus(p2), 5000 + int(round(3000 * 1.10 * 1.12 * 0.20 + r_joun)))
        self.assertEqual(samguk.general_power_bonus(p2), 5000 + 1632)
        st2 = samguk.duel_player_stats(p2)
        self.assertFalse(st2["resonance"])
        self.assertEqual(st2["power"], 6632)
        # atk_pct/def_pct는 대표 장군분에만 적용 — 중첩 20%에는 곱하지 않는다
        pa = {"name": "서황", "enhance_level": 0, "tier": 1, "weapon": "청룡언월도", "territories": {},
              "generals": {"서황": {"stars": 0, "level": 1, "xp": 0}, "여포": {"stars": 0, "level": 1, "xp": 0}},
              "active_general": "서황"}
        sta = samguk.duel_player_stats(pa)
        self.assertEqual(sta["atk"], 946.0, "(620+40)×1.10 + 여포 1100×0.20 = 726 + 220")
        self.assertEqual(sta["def"], 318.0, "(220+20) + 여포 390×0.20 = 240 + 78")
        # 비정상: 대표 장군이 비어 있으면 중첩도 0 (기존과 동일 안전)
        broken = dict(p, active_general="")
        self.assertEqual(samguk.general_reserve_count(broken), 0)
        self.assertEqual(samguk.general_reserve_power_bonus(broken), 0)
        self.assertEqual(samguk.general_power_bonus(broken), 0)
        self.assertEqual(samguk.general_battle_line(broken), "")
        stb = samguk.duel_player_stats(broken)
        self.assertEqual((stb["general"], stb["power"], stb["troop_equiv"]), ("", 0, 0))

    # ── 03: 영지쟁탈 출력 · general_matchup_bonus · 장군 · 내정보 · 장군 소환 안내 ──
    def test_v270_03_battle_line_matchup_and_commands(self):
        a, b = "v270-a", "v270-b"
        self._new(a, troops=50, gold=50_000_000, enhance_level=0, territories={},
                  weapon="장팔사모", contest_date="", contest_count=0,
                  generals={"조운": {"stars": 0, "level": 1, "xp": 0}},
                  active_general="조운")
        self._new(b, troops=50, gold=0, territories={"형주": 1}, enhance_level=0, weapon="장팔사모",
                  generals={"조운": {"stars": 0, "level": 1, "xp": 0}}, active_general="조운",
                  contest_date="", contest_count=0)
        pa = self.get_player(a)
        pb = self.get_player(b)
        self.assertEqual(samguk.general_power_bonus(pa), 3000, "1명(대표만)은 기존 그대로")
        self.assertEqual(samguk.general_battle_line(pa),
                         "• 대표 장군 [일품 명장] 조운 Lv.1 +0돌 — 전투력 +3,000 (병력 +300명 체감!)")
        # 중첩 여포 추가 → 전투력 +1,000 · 병력 +100명 체감 · 영지쟁탈 한 줄에 '(보유 중첩 +1명 +1,000)'
        self.set_player(a, generals={"조운": {"stars": 0, "level": 1, "xp": 0},
                                     "여포": {"stars": 0, "level": 1, "xp": 0}})
        pa = self.get_player(a)
        self.assertEqual(samguk.general_power_bonus(pa), 4000)
        self.assertEqual(samguk.general_troop_equiv(pa), 400)
        line_a = samguk.general_battle_line(pa)
        self.assertIn("전투력 +4,000 (병력 +400명 체감!)", line_a)
        self.assertIn("(보유 중첩 +1명 +1,000)", line_a)
        # general_matchup_bonus — 4000 vs 3000 → (1000/7000)×30 = 4.2857 → 4.3
        self.assertEqual(samguk.general_matchup_bonus(pa, pb, "contest"), round(1000 / 7000 * 30.0, 1))
        self.assertEqual(samguk.general_matchup_bonus(pa, pb, "contest"), 4.3)
        self.assertEqual(samguk.general_matchup_bonus(pb, pa, "contest"), -4.3)
        # 영지쟁탈 실제 출력에 보유 중첩 줄
        self.rng(0.0)
        t_con = self.all_text(self.post("영지쟁탈 형주", a))
        self.assertIn("영지쟁탈 승리", t_con)
        self.assertIn("대표 장군", t_con)
        self.assertIn("(보유 중첩 +1명 +1,000)", t_con)
        self.assertEqual(self.get_player(a)["territories"].get("형주"), 1)
        # '장군' — 대표 장군 아래 보유 중첩 한 줄 (천하비무 반영 명시)
        t_gen = self.all_text(self.post("장군", b))
        self.assertNotIn("보유 중첩:", t_gen, "1명뿐이면 중첩 줄 없음 — 기존 출력 유지")
        self.set_player(b, generals={"조운": {"stars": 0, "level": 1, "xp": 0},
                                     "여포": {"stars": 0, "level": 1, "xp": 0}})
        t_gen2 = self.all_text(self.post("장군", b))
        for must in ("보유 중첩: +1명", "각 20% 자동 합산", "전투력 +1,000", "병력 +100명 체감", "천하비무 스탯 반영"):
            self.assertIn(must, t_gen2, must)
        # '내정보' — 대표 장군 줄 끝에 (+중첩 N명) · 0명이면 미표시
        info_b = self.all_text(self.post("내정보", b))
        self.assertIn("(+중첩 1명)", info_b)
        self.assertEqual(len(info_b.split("\n")), 9, "내정보 9줄 유지")
        self.set_player(b, generals={"조운": {"stars": 0, "level": 1, "xp": 0}})
        info_b0 = self.all_text(self.post("내정보", b))
        self.assertNotIn("중첩", info_b0)
        self.assertEqual(len(info_b0.split("\n")), 9)
        # '장군 소환' — 이미 대표가 있는 상태에서 새 장군: '보유 중첩 20% 자동 합산!' 안내
        self.set_player(b, generals={"조운": {"stars": 0, "level": 1, "xp": 0}, "여포": {"stars": 0, "level": 1, "xp": 0}},
                        active_general="조운", general_tickets=1)
        self._rng_seq(0.06, 0.2)  # 일품 명장 → 두 번째 관우 (신규)
        t_new = self.all_text(self.post("장군 소환", b))
        self.assertIn("관우", t_new)
        self.assertIn("보유 중첩 20% 자동 합산!", t_new)
        self.assertIn("보유 중첩 +2명", t_new)
        # 중복 돌파 때도 같은 안내
        self.set_player(b, general_tickets=1)
        self._rng_seq(0.01, 0.0)  # 천하무쌍 여포 (중복 +1돌)
        t_dup = self.all_text(self.post("장군 소환", b))
        self.assertIn("돌파", t_dup)
        self.assertIn("보유 중첩 20% 자동 합산!", t_dup)
        # /전장 웹 소환도 같은 안내
        self.post("군령 pw-270", b)
        bname = self.get_player(b)["name"]
        self.set_player(b, general_tickets=1)
        c = samguk.app.test_client()
        rl = c.post(self.ARENA + "/login", data={"name": bname, "password": "pw-270"}, headers=BASE_HEADERS)
        self.assertEqual(rl.status_code, 302)
        csrf = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["csrf"]
        self._rng_seq(0.06, 0.4)  # 일품 명장 → 장비 (신규)
        rs = c.post(self.ARENA + "/summon", json={"csrf": csrf}, headers=BASE_HEADERS).get_json()
        self.assertTrue(rs.get("ok"))
        self.assertIn("보유 중첩 20% 자동 합산!", rs.get("message", ""))

    # ── 04: 2티어 +19→+20 자동 초기화 없음 · 수동 '환생' ─────────────────────
    def test_v270_04_tier2_20_no_auto_reset_and_manual_rebirth(self):
        uid = "v270-t2"
        t2weapon = samguk.TIER2_WEAPON_MAP["장팔사모"]
        self._new(uid, tier=2, weapon=t2weapon, enhance_level=19, gold=100_000_000,
                  general_tickets=0, tier2_ascensions=0,
                  week_key=samguk.kst_week_key(self.now), week_score=0)
        self._rng_seq(0.049)  # +19→+20 성공(5%)
        d = self.post("검강화", uid)
        p = self.get_player(uid)
        self.assertEqual((p["tier"], p["enhance_level"], p["weapon"]), (2, 20, t2weapon), "자동 초기화 없음")
        self.assertEqual((p["general_tickets"], p["tier2_ascensions"]), (0, 0), "소환권·환생 카운트 증가 없음")
        self.assertEqual(p["week_score"], samguk.MISSION_POINTS["enhance_20"], "enhance_20 주간 점수 지급")
        self.assertEqual(p["gold"], 100_000_000 - samguk.enhance_cost(19))
        t = self.all_text(d)
        self.assertIn("2티어 +20강 달성", t)
        self.assertIn("유지", t)
        self.assertIn("'환생'", t)
        for bad in ("자동 환생", "자동 획득", "자동으로 받고"):
            self.assertNotIn(bad, t)
        card = self.cards(d)[0]
        self.assertEqual([bt["label"] for bt in card.get("buttons", [])], ["환생", "내정보"])
        self.assertTrue(card["thumbnail"]["imageUrl"].startswith("https://"))
        # 이미 +20강 — 재강화 불가 · 환생 안내 카드 (상태 불변)
        d2 = self.post("검강화", uid)
        self.assertIn("환생", self.all_text(d2))
        p2 = self.get_player(uid)
        self.assertEqual((p2["tier"], p2["enhance_level"], p2["weapon"], p2["general_tickets"]), (2, 20, t2weapon, 0))
        # 수동 '환생' → 소환권 +1장 + 1티어 +0강
        self._rng_seq(0.5)
        d3 = self.post("환생", uid)
        p3 = self.get_player(uid)
        self.assertEqual(p3["general_tickets"], 1)
        self.assertEqual(p3["tier2_ascensions"], 1)
        self.assertEqual((p3["tier"], p3["enhance_level"]), (1, 0))
        self.assertIn(p3["weapon"], samguk.WEAPONS_T1)
        self.assertIn("환생 완료", self.all_text(d3))
        self.assertTrue(self.cards(d3))
        # 진급 안내 · 소환권 없음 안내도 수동 '환생' 기준
        self._new("v270-guide", tier=1, weapon="청룡언월도", enhance_level=20, general_tickets=0)
        t_pro = self.all_text(self.post("진급", "v270-guide"))
        self.assertIn("'환생'", t_pro)
        self.assertNotIn("자동", t_pro)
        t_sum = self.all_text(self.post("장군 소환", "v270-guide"))
        self.assertIn("'환생'", t_sum)
        for bad in ("자동 환생", "자동 획득", "자동으로 받고"):
            self.assertNotIn(bad, t_sum)

    # ── 05: 13명 보존 · 버전·푸터 2.7.0 · /health · 잔존 문구 부재 ───────────
    def test_v270_05_existing_db_13_players_preserved_version_and_wording(self):
        wk = samguk.kst_week_key(self.now)
        fixture = {}
        for i in range(1, 14):
            p = samguk.new_player("군주%d" % i, self.now)
            p.update({"gold": 1_000_000 * i, "food": 10 * i, "protect_tickets": i,
                      "general_tickets": i % 3, "week_score": i * 10, "duel_rating": 1000 + i,
                      "week_key": wk, "territory_week_key": wk, "created_at": self.now - i})
            if i == 1:
                p.update({"gold": 500_000_000, "food": 200, "territories": {"형주": 3},
                          "generals": {"관우": {"stars": 2, "level": 7, "xp": 30},
                                       "여포": {"stars": 1, "level": 4, "xp": 0}},
                          "active_general": "관우", "weapon": "청룡언월도", "enhance_level": 12, "tier": 1,
                          "week_score": 500, "duel_rating": 1180, "duel_peak_rating": 1200, "duel_season_plays": 3})
            if i == 2:
                p.update({"territories": {"익주": 2}, "generals": {"여포": {"stars": 1, "level": 5, "xp": 10}},
                          "active_general": "여포", "weapon": "방천화극", "enhance_level": 18, "tier": 2})
            fixture["p%d" % i] = p
        fixture["duel_ranking_state"] = {
            "last_settled_season": "S1", "last_results": [], "feed": [],
            "reset_version": "2027-01-01-v1", "legacy_material_comp_version": "2027-01-02-v1",
        }
        fixture["pvp_rooms"] = {}
        fixture["imperial_seal"] = {
            "initialized": True, "holder_uid": "p1", "territory": "형주",
            "location_version": 3, "acquired_at": self.now, "last_moved_at": self.now,
            "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
            "history_count": 1, "discoveries": {},
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(fixture, f, ensure_ascii=False)
        samguk.reset_storage_state()
        h = self.client.get("/health").get_json()
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 13)
        self.assertTrue(h["storage_ok"])
        self.assertIsNone(h["storage_error"])
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertFalse(h["legacy_comp_applied_on_boot"])
        before_others = {("p%d" % i): json.dumps(fixture["p%d" % i], sort_keys=True, ensure_ascii=False)
                         for i in range(2, 14)}
        before_p1 = copy.deepcopy(fixture["p1"])
        # p1(관우 대표 + 여포 중첩)로 새 기능 실행
        self.assertIn("(+중첩 1명)", self.all_text(self.post("내정보", "p1")))
        self.assertIn("보유 중첩: +1명", self.all_text(self.post("장군", "p1")))
        self.assertIn("국가업무", self.all_text(self.post("국가업무", "p1")))
        self.post("모병", "p1")
        db = self.load_save()
        self.assertEqual(samguk.player_count(db), 13)
        for i in range(2, 14):
            self.assertEqual(json.dumps(db["p%d" % i], sort_keys=True, ensure_ascii=False),
                             before_others["p%d" % i], "p%d 완전 불변" % i)
        p1 = db["p1"]
        for k in ("protect_tickets", "general_tickets", "week_score", "duel_rating", "duel_peak_rating",
                  "territories", "generals", "active_general", "weapon", "enhance_level", "tier",
                  "created_at", "name", "faction"):
            self.assertEqual(p1[k], before_p1[k], "p1.%s 보존" % k)
        self.assertEqual(p1["gold"], before_p1["gold"] - 5_000_000, "모병 1회만 차감")
        self.assertEqual(p1["troops"], 10, "모병 +10명")
        self.assertEqual(p1["draft_count"], 1)
        st = db["duel_ranking_state"]
        self.assertEqual(st["reset_version"], "2027-01-01-v1")
        self.assertEqual(st["legacy_material_comp_version"], "2027-01-02-v1")
        self.assertEqual(set(db.keys()), set(fixture.keys()), "새 최상위 DB 키 없음")
        # 재시작 시뮬레이션 — 그대로 유지 · 추가 지급 0
        samguk.reset_storage_state()
        h2 = self.client.get("/health").get_json()
        self.assertEqual(h2["players"], 13)
        self.assertEqual(h2["version"], "2.10.1")
        self.assertFalse(h2["legacy_comp_applied_on_boot"])
        self.assertTrue(h2["legacy_comp_marker_ok"])
        self.assertTrue(h2["arena_reset_marker_ok"])
        # /전장 푸터 v2.7.0 — 군령 로그인 후 화면
        self.post("군령 pw-2700", "p1")
        p1name = self.get_player("p1")["name"]
        cc = samguk.app.test_client()
        rl = cc.post("/" + urllib.parse.quote("전장") + "/login",
                     data={"name": p1name, "password": "pw-2700"}, headers=BASE_HEADERS)
        self.assertEqual(rl.status_code, 302)
        page = cc.get("/" + urllib.parse.quote("전장"), headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("삼국의 서막 v2.10.1", page)
        self.assertNotIn("삼국의 서막 v2.6.0", page)
        # app.py 내 옛 자동 환생/자동 획득 문구 잔존 없음
        with open(os.path.join(HERE, "app.py"), "r", encoding="utf-8") as f:
            src = f.read()
        for bad in ("자동 환생", "자동 획득", "자동으로 받고", "아직 정해지지 않은"):
            self.assertEqual(src.count(bad), 0, "%s 잔존 %d건" % (bad, src.count(bad)))

    # ── 06: 모병 한도 랭킹 차등 — 1~4위 5회 · 5위 이하 10회 ──────────────────
    def _seed_rank6(self):
        for i, tp in enumerate((700, 600, 500, 400, 200, 100), 1):
            self._new("rk-%d" % i, troops=tp, gold=100_000_000, enhance_level=0, territories={},
                      draft_date="", draft_count=0, contest_date="", contest_count=0)
        return ["rk-%d" % i for i in range(1, 7)]

    def test_v270_06_draft_limit_by_ranking_top4_vs_catchup(self):
        uids = self._seed_rank6()
        for i, uid in enumerate(uids, 1):
            p = self.get_player(uid)
            self.assertEqual(samguk.player_power_rank(self.load_save(), p), i)
        with samguk.DB_LOCK:
            db = samguk.load_db()
            for i, uid in enumerate(uids, 1):
                self.assertEqual(samguk.draft_daily_limit(db, db[uid]), 5 if i <= 4 else 10)
        # 순위 못 찾으면 0 → 5회 안전 폴백
        self.assertEqual(samguk.player_power_rank({}, {"name": "x"}), 0)
        self.assertEqual(samguk.draft_daily_limit({}, {"name": "x"}), 5)
        # 상위 4위(rk-4, 400명) — 5/5회 · '상위 4위 이내 5회' 안내
        t_top = self.all_text(self.post("모병", uids[3]))
        self.assertIn("오늘 남은 모병: 4/5회", t_top)
        self.assertIn("천하 랭킹 4위", t_top)
        self.assertIn("상위 4위 이내 5회", t_top)
        # 5위(rk-5, 200명) — 10회 한도: 1~10회차 성공 · 11회차 거절(자금 무차감)
        uid5 = uids[4]
        for n in range(1, 11):
            t = self.all_text(self.post("모병", uid5))
            self.assertIn("모병 완료", t, "%d회차 성공" % n)
            self.assertIn("오늘 남은 모병: %d/10회" % (10 - n), t)
            self.assertIn("천하 랭킹 5위", t)
            self.assertIn("5위 이하 추격 보너스 10회", t)
        p5 = self.get_player(uid5)
        self.assertEqual((p5["draft_count"], p5["troops"], p5["gold"]), (10, 300, 50_000_000))
        t11 = self.all_text(self.post("모병", uid5))
        self.assertIn("오늘의 모병 10회를 모두", t11)
        self.assertIn("0/10회", t11)
        p5b = self.get_player(uid5)
        self.assertEqual((p5b["draft_count"], p5b["troops"], p5b["gold"]), (10, 300, 50_000_000),
                         "11회차 거절 — 자금·병력 불변")
        # 순위 상승 5위→4위: 이미 7회 쓴 상태에서 한도 5회 → 추가 모병 0/5회 차단 (기존 병력 불변)
        self.set_player(uid5, draft_date="", draft_count=0, troops=200, gold=100_000_000)
        t7 = self.all_text(self.post("모병 70", uid5))   # 7회 → 70명 (200→270, 여전히 5위)
        self.assertIn("오늘 남은 모병: 3/10회", t7)
        self.assertEqual((self.get_player(uid5)["draft_count"], self.get_player(uid5)["troops"]), (7, 270))
        self.set_player(uid5, troops=450)                # 4위(400명)를 추월 → 4위
        self.assertEqual(samguk.player_power_rank(self.load_save(), self.get_player(uid5)), 4)
        gold_b, troops_b = self.get_player(uid5)["gold"], self.get_player(uid5)["troops"]
        t_block = self.all_text(self.post("모병", uid5))
        self.assertIn("0/5회", t_block)
        self.assertIn("천하 랭킹 4위", t_block)
        self.assertIn("상위 4위 이내 5회", t_block)
        p5c = self.get_player(uid5)
        self.assertEqual((p5c["troops"], p5c["gold"], p5c["draft_count"]), (troops_b, gold_b, 7),
                         "이미 뽑은 병력·자금 불변 · 추가 모병 0")
        # 순위 하락 4위→5위: 5회 쓴 상태에서 한도 10회로 열림 → 남은 5/10회 즉시 개방
        uids = self._seed_rank6()   # rk-1..rk-6 초기화 (rk-5 초기화 포함)
        uid4 = uids[3]
        t50 = self.all_text(self.post("모병 50", uid4))  # 5회 소모 → 4/5회 남음 → 400→450명(여전히 4위: 500 미만)
        self.assertIn("오늘 남은 모병: 0/5회", t50)
        t_rej = self.all_text(self.post("모병", uid4))
        self.assertIn("0/5회", t_rej)
        self.assertEqual(self.get_player(uid4)["draft_count"], 5)
        self.set_player(uid4, troops=150)   # 5위(200명) 아래·6위(100명) 위 → 5위
        self.assertEqual(samguk.player_power_rank(self.load_save(), self.get_player(uid4)), 5)
        t_open = self.all_text(self.post("모병", uid4))
        self.assertIn("모병 완료", t_open)
        self.assertIn("오늘 남은 모병: 4/10회", t_open)
        self.assertIn("5위 이하 추격 보너스 10회", t_open)
        p4 = self.get_player(uid4)
        self.assertEqual((p4["draft_count"], p4["troops"]), (6, 160))
        # 병력·군량·랭킹 안내 문구에도 랭킹 한도 반영
        t_tr = self.all_text(self.post("병력", uids[0]))
        self.assertIn("랭킹 1~4위 하루 5회 · 5위 이하 하루 10회", t_tr)
        self.assertIn("현재 1위 → 오늘 5회", t_tr)
        t_food = self.all_text(self.post("군량", uids[0]))
        self.assertIn("모병 한도: 랭킹 1~4위 하루 5회 · 5위 이하 하루 10회", t_food)
        t_rank = self.all_text(self.post("랭킹", uids[0]))
        self.assertIn("모병 한도: 랭킹 1~4위 하루 5회 · 5위 이하 하루 10회", t_rank)

    # ── 07: 📋 국가업무 — 오늘 할 일 체크리스트 ───────────────────────────────
    def test_v270_07_daily_tasks_command(self):
        for i, tp in enumerate((700, 600, 500, 400, 200, 100), 1):
            self._new("task-%d" % i, troops=tp, gold=0)
        uid = "task-5"   # 5위 → 모병 10회
        today = samguk.today_kst(self.now)
        self.post("병력", uid)   # 정규화 1회 반영 후 스냅샷
        before_read = json.dumps(self.get_player(uid), sort_keys=True)
        r0 = self.post("국가업무", uid)
        t0 = self.all_text(r0)
        self.assertEqual(len(r0["template"]["outputs"]), 1, "1말풍선")
        self.assertLessEqual(len(t0), 1000)
        for must in ("📋 [국가업무 — 오늘 할 일 (01/02)]",
                     "💰 골드", "🌾 군량", "⚔️ 병력", "🏆 천하 랭킹 5위",
                     "📊 완료 0/7 · 남은 항목 7개 · KST 자정 초기화",
                     "⬜ 출석 — 미완료 · 0/1회",
                     "⬜ 둔전 — 3/3회",
                     "⬜ 모병 — 10/10회 (천하 랭킹 5위 · 5위 이하 10회)",
                     "⬜ 명마 소환 — 10/10회 (군량 30석)",
                     "⬜ 영지쟁탈 — 5/5회",
                     "⬜ 천하비무 (유저 대결) — 10/10회",
                     "⬜ 연습 수련 — 20/20회"):
            self.assertIn(must, t0, must)
        self.assertEqual(self._labels(r0), ["출석", "둔전", "모병", "명마 소환", "영지쟁탈",
                                           "천하비무", "천하비무 초급", "내정보"])
        for gone in ("의뢰", "토벌", "적벽", "화계", "보급", "채굴", "약탈", "전쟁", "대장간", "현철", "용린석", "숫돌", "병종"):
            self.assertNotIn(gone, t0, gone)
        # 읽기 전용 — 상태 변경 없음
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before_read)
        # 별칭 동일 응답
        for alias in ("업무", "할일", "오늘할일", "일일업무", "숙제", "국가 업무"):
            self.assertEqual(self.all_text(self.post(alias, uid)), t0, alias)
        # 출석 완료 → ✅ · 연속 일차 · 남은 항목 6개 · 퀵리플라이에서 출석 제외
        self.post("출석", uid)
        r1 = self.post("국가업무", uid)
        t1 = self.all_text(r1)
        self.assertIn("✅ 출석 — 완료 · 연속 1일차", t1)
        self.assertIn("📊 완료 1/7 · 남은 항목 6개", t1)
        self.assertNotIn("출석", self._labels(r1))
        self.assertEqual(self._labels(r1)[-1], "내정보")
        # 둔전 1회 → 2/3회 · 서량 준마 +3돌 장착 → 한도 5회 (1회 사용 → 4/5회)
        self.post("둔전", uid)
        self.assertIn("⬜ 둔전 — 2/3회", self.all_text(self.post("국가업무", uid)))
        self.set_player(uid, horses={"서량 준마": {"lv": 3}}, active_horse="서량 준마")
        self.assertIn("⬜ 둔전 — 4/5회", self.all_text(self.post("국가업무", uid)))
        # 적토마 +0돌 장착 → 영지쟁탈 6/6회
        self.set_player(uid, horses={"서량 준마": {"lv": 3}, "적토마": {"lv": 0}}, active_horse="적토마")
        self.assertIn("⬜ 영지쟁탈 — 6/6회", self.all_text(self.post("국가업무", uid)))
        # 모병 5회 사용 → 5/10회 · 명마 소환 1회 → 9/10회
        self.set_player(uid, gold=100_000_000, horses={"서량 준마": {"lv": 3}, "적토마": {"lv": 0}}, active_horse="적토마")
        self.post("모병 50", uid)
        self.assertIn("⬜ 모병 — 5/10회 (천하 랭킹 5위 · 5위 이하 10회)", self.all_text(self.post("국가업무", uid)))
        self.set_player(uid, food=30)
        self._rng_seq(0.5, 0.0)  # 전마 강동 적마
        t_hs = self.all_text(self.post("명마 소환", uid))
        self.assertIn("강동 적마", t_hs)
        self.assertIn("오늘 남은 소환 9/10회", t_hs)
        self.assertIn("⬜ 명마 소환 — 9/10회", self.all_text(self.post("국가업무", uid)))
        # 천하비무 4회 사용 → 6/10회 · 연습 수련 20회 소진 + 여포 파방 2장 → 1/3장
        self.set_player(uid, duel_date=today, duel_count=4, duel_ai_daily_date=today, duel_ai_daily_count=20,
                        duel_boss_ticket_date=today, duel_boss_tickets_today=2)
        t2 = self.all_text(self.post("국가업무", uid))
        self.assertIn("⬜ 천하비무 (유저 대결) — 6/10회", t2)
        self.assertIn("✅ 연습 수련 — 0/20회", t2, "[v2.10.0] 여포 파방 문구 제거")
        self.assertNotIn("여포 파방", t2)
        # 어제 날짜 필드 → 자동 리셋 표시
        self.set_player(uid, attendance_last_date="2027-01-01", farm_date="2027-01-01", farm_count=5,
                        draft_date="2027-01-01", draft_count=9, horse_date="2027-01-01", horse_count=10,
                        contest_date="2027-01-01", contest_count=3, duel_date="2027-01-01", duel_count=10,
                        duel_ai_daily_date="2027-01-01", duel_ai_daily_count=20,
                        duel_boss_ticket_date="2027-01-01", duel_boss_tickets_today=3)
        t3 = self.all_text(self.post("국가업무", uid))
        for must in ("⬜ 출석 — 미완료 · 0/1회",
                     "⬜ 둔전 — 3/3회",        # 적토마 장착 중 → 서량 준마 해제로 둔전 기본 3회
                     "⬜ 모병 — 10/10회",
                     "⬜ 명마 소환 — 10/10회",
                     "⬜ 영지쟁탈 — 6/6회",    # 적토마 +1회 반영
                     "⬜ 천하비무 (유저 대결) — 10/10회",
                     "⬜ 연습 수련 — 20/20회"):
            self.assertIn(must, t3, must)
        self.assertIn("📊 완료 0/7 · 남은 항목 7개", t3)

    # ── 08: 📜 튜토리얼 교체(v2.8.1 은우님 원문) · ❓ 이상한 명령 한 줄 폴백 ────────────────
    def test_v270_08_tutorial_categorized_and_simple_fallback(self):
        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2, "[v2.8.1] 2말풍선")
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        text = "\n\n".join(tut)
        self.assertGreaterEqual(len(text), 400, "은우님 원문 튜토리얼 분량")
        self.assertTrue(tut[0].startswith("⚔️ [삼국의 서막 — 튜토리얼]"), "1번째 말풍선 제목")
        self.assertTrue(tut[1].startswith("4️⃣ 천하 공략"), "2번째 말풍선은 4️⃣부터")
        for must in ("주군", "1️⃣ 군자금 확보", "2️⃣ 신물 단련", "3️⃣ 군사 양성", "4️⃣ 천하 공략",
                     "5️⃣ 새 시작", "6️⃣ 천하 제패",
                     "출석", "둔전", "국가 업무", "군량", "검강화", "파방강화", "파괴방지권", "검판매",
                     "확률표", "진급", "모병", "전투력 랭킹 1~4위", "영지", "영지점령", "영지쟁탈",
                     "환생", "장군 소환", "장군", "장군 훈련", "천하비무", "• [천하비무] 업뎃중",
                     "사용됩니다.", "천하 제패"):
            self.assertIn(must, text, must)
        for gone in ("의뢰소", "토벌", "적벽", "화계", "보급", "철강화", "숫돌", "군량 환전", "채굴",
                     "대장간", "약탈", "전쟁", "병종", "창병", "방패병", "궁수", "삼각상성", "현철", "용린석",
                     "옥새", "복권", "천하복권", "제비", "추첨",
                     "사용됩나다", "(6)", "천하 재패", "1~5위"):
            self.assertNotIn(gone, text, gone)
        # 라우팅 일치 — 튜토리얼에 적은 명령은 실제로 폴백/삭제 안내가 아니다
        uid = "v270-tut"
        self.post("내정보", uid)
        self.set_player(uid, gold=100_000_000, food=100, troops=50)
        for cmd in ("출석", "둔전", "국가 업무", "검강화", "파방강화", "검판매", "확률표", "진급",
                    "모병", "영지", "영지점령", "영지쟁탈", "환생", "장군 소환", "장군", "장군 훈련",
                    "천하비무"):
            txt = self.all_text(self.post(cmd, uid))
            self.assertNotEqual(txt, samguk.FALLBACK_TEXT, "%s 가 폴백으로 빠짐" % cmd)
            self.assertNotEqual(txt, samguk.REMOVED_FEATURE_TEXT, "%s 가 삭제 안내로 빠짐" % cmd)
        # 이상한 명령 → 정확히 한 줄
        for weird in ("asdfasdf", "ㅁㄴㅇㄹ", "!!??", "아무거나 이상한 명령"):
            r = self.post(weird, uid)
            self.assertEqual(self.all_text(r), "주군, 정해지지 않은 군령입니다.", weird)
            self.assertEqual(samguk.FALLBACK_TEXT, "주군, 정해지지 않은 군령입니다.")


# ══════════════════════════════════════════════════════════════════════════════
class TestV280RoyalGrantAndTerritoryBuffs(SamgukTestCase):
    """[v2.8.0] 👑 천자 하사(출석 시 자동 청원 · 자정 황은 1억 G / 노자 500만 G · 현대 도박 용어 0)
    · 💰 출석 영지 세금 자동 합산 · 🏆 월요일 초기화 직전 주간 영지 정산(파방 2곳당 1장·최대 5장)
    · ⚒️ 영지 1곳당 검 강화비 -2% · 판매가 +2% (최대 20% · 강동 적마 공존)
    · 📋 국가업무 7종 유지(출석 줄만 갱신) · 📜 튜토리얼 · /health royal_grant_* · 마커 2종 보존.
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)   # 2026-W53 토요일
        samguk.now_ts = lambda: self.now

    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    def _rng_seq(self, *vals):
        it = iter(vals)
        samguk._rng = lambda: next(it)

    def _labels(self, data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    def _fixture(self, players, seal_holder="__none__", seal_week="2099-W01", seal_territory=""):
        """players: {uid: {...}} — duel_ranking_state 마커 2종 + 옥새(비플레이어 보유자) 픽스처 저장."""
        db = {}
        for uid, p in players.items():
            base = samguk.new_player(p.get("name", uid), self.now)
            base.update(p)
            db[uid] = base
        db["duel_ranking_state"] = {
            "last_settled_season": "S1", "last_results": [], "feed": [],
            "reset_version": "2027-01-01-v1", "legacy_material_comp_version": "2027-01-02-v1",
        }
        db["pvp_rooms"] = {}
        db["imperial_seal"] = {
            "initialized": True, "holder_uid": seal_holder, "territory": seal_territory,
            "location_version": 1, "acquired_at": self.now, "last_moved_at": self.now,
            "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": seal_week,
            "history_count": 0, "discoveries": {},
        }
        with open(samguk.SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False)
        samguk.reset_storage_state()
        return db

    def _p(self, name, faction="촉(蜀)", **over):
        p = samguk.new_player(name, self.now)
        p.update({"faction": faction, "gold": 0, "troops": 100, "food": 0, "enhance_level": 0,
                  "tier": 1, "weapon": "청룡언월도", "territories": {}})
        p.update(over)
        return p

    # ── 01: 상수 · 명칭(현대 도박 용어 0) ────────────────────────────────────
    def test_v280_01_constants_naming_and_no_modern_gambling_words(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.ROYAL_GRANT_STATE_KEY, "royal_grant_state")
        self.assertIn(samguk.ROYAL_GRANT_STATE_KEY, samguk.NON_PLAYER_DB_KEYS)
        self.assertEqual(samguk.ROYAL_GRANT_FIRST_PRIZE, 100_000_000)
        self.assertEqual(samguk.ROYAL_GRANT_PART_PRIZE, 5_000_000)
        self.assertEqual(samguk.ROYAL_GRANT_CMD_LABEL, "하사")
        self.assertEqual(samguk.ROYAL_GRANT_BRAND, "천자 하사")
        self.assertEqual(set(samguk.ROYAL_GRANT_ALIASES),
                         {"하사", "천자하사", "하사청원", "하사확인", "하사결과", "황은", "오늘하사"})
        for banned in ("복권", "천하복권", "제비", "천하제비", "복권확인", "복권결과", "오늘복권"):
            self.assertNotIn(banned, samguk.ROYAL_GRANT_ALIASES)
        # 영지 보상 3종 상수
        self.assertEqual(samguk.TERRITORY_ENHANCE_DISCOUNT_STEP, 0.02)
        self.assertEqual(samguk.TERRITORY_SELL_BONUS_STEP, 0.02)
        self.assertEqual(samguk.TERRITORY_ECON_BUFF_CAP, 0.20)
        # [v2.10.0] 영지 등급별 고유 버프 3종 · 주간 개인 순위/3국 보상 상수
        self.assertEqual(samguk.TERRITORY_SAN_TICKET_DISCOUNT, 10)
        self.assertEqual(samguk.TERRITORY_SAN_TICKET_MAX_COUNT, 3)
        self.assertEqual(samguk.TERRITORY_NORMAL_STIPEND_BONUS, 500_000)
        self.assertEqual(samguk.TERRITORY_NORMAL_STIPEND_MAX_COUNT, 3)
        self.assertEqual(samguk.TERRITORY_PALACE_ENHANCE_BONUS, 3.0)
        self.assertEqual(samguk.TERRITORY_PALACE_MAX_COUNT, 2)
        self.assertEqual(samguk.TERRITORY_WEEKLY_RANK_REWARDS[0],
                         {"rank": 1, "gold": 500_000_000, "tickets": 10, "food": 250})
        self.assertEqual(samguk.TERRITORY_WEEKLY_RANK_REWARDS[4],
                         {"rank": 6, "gold": 30_000_000, "tickets": 1, "food": 0})
        self.assertEqual(samguk.FACTION_WEEKLY_RANK_REWARDS,
                         ({"rank": 1, "gold": 200_000_000, "tickets": 5, "food": 100},
                          {"rank": 2, "gold": 100_000_000, "tickets": 2, "food": 50},
                          {"rank": 3, "gold": 30_000_000, "tickets": 1, "food": 0}))
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        # 사용자 노출 문구에 현대 도박 용어 0건
        uid = "v280-word"
        texts = [self.all_text(self.post("출석", uid)), self.all_text(self.post("하사", uid)),
                 self.all_text(self.post("국가업무", uid)), self.all_text(self.post("튜토리얼", uid)),
                 self.all_text(self.post("기록", uid)), json.dumps(self.client.get("/health").get_json(), ensure_ascii=False)]
        joined = "\n".join(texts)
        for bad in ("복권", "천하복권", "제비", "추첨"):
            self.assertNotIn(bad, joined)
        self.assertIn("천자 하사", joined)

    # ── 02: 출석 자동 청원 · 재입력 · 하사 조회 · 소급 청원 ───────────────────
    def test_v280_02_attendance_auto_petition_requery_and_retroactive(self):
        today = samguk.today_kst(self.now)
        a = "v280-a"
        self._new(a, gold=0)
        t1 = self.all_text(self.post("출석", a))
        self.assertIn("📅 [일일 출석 — 군자금 하사]", t1)
        self.assertIn("· 🚩 영지 세금: 0G (영지 점령 시 출석마다 자동 합산!)", t1)
        self.assertIn("· 👑 천자 하사 자동 청원: 죽간 #", t1)
        self.assertIn("(오늘 청원 1명 · 자정 황은 1억 G / 노자 500만 G!)", t1)
        self.assertIn("지난 황은 수령자: 아직 없음 — 오늘 자정 첫 하사!", t1)
        p = self.get_player(a)
        self.assertEqual(p["gold"], 10_000_000, "출석 1,000만 그대로 (청원은 무료 · 추가 차감 0)")
        self.assertEqual(p["royal_grant_date"], today)
        st = self.load_save()["royal_grant_state"]
        ent = st["entries_by_date"][today][a]
        self.assertRegex(ent["ticket"], r"^\d{3}$")
        self.assertTrue(1 <= int(ent["ticket"]) <= 999)
        self.assertEqual(ent["ticket"], p["royal_grant_ticket"])
        self.assertEqual(ent["name"], p["name"])
        self.assertEqual(ent["at"], self.now)
        # 같은 날 재입력 → 중복 청원 0 · 죽간 번호·오늘 청원 수·지난 황은 수령자 표시
        t2 = self.all_text(self.post("출석", a))
        self.assertIn("이미 마치셨습니다", t2)
        self.assertIn(f"죽간 #{ent['ticket']}", t2)
        self.assertIn("오늘 청원 1명", t2)
        self.assertIn("지난 황은 수령자", t2)
        self.assertEqual(self.get_player(a)["gold"], 10_000_000, "재입력 시 골드 불변")
        db = self.load_save()
        self.assertEqual(len(db["royal_grant_state"]["entries_by_date"][today]), 1, "하루 1장 · 중복 청원 0")
        # 두 번째 제후 → 다른 3자리 죽간 번호 · 오늘 청원 2명
        b = "v280-b"
        self._new(b, gold=0)
        t3 = self.all_text(self.post("출석", b))
        self.assertIn("오늘 청원 2명", t3)
        db = self.load_save()
        e_ab = db["royal_grant_state"]["entries_by_date"][today]
        self.assertEqual(set(e_ab.keys()), {a, b})
        self.assertNotEqual(e_ab[a]["ticket"], e_ab[b]["ticket"], "당일 제후끼리 죽간 번호 중복 없음")

        # '하사' 현황 조회 — 미출석자: 안내만, 등록 0 · 읽기 전용(상태 변화 0)
        c = "v280-c"
        self._new(c, gold=0)
        before_c = json.dumps(self.get_player(c), sort_keys=True)
        r_q = self.post("하사", c)
        t_q = self.all_text(r_q)
        self.assertIn("👑 [천자 하사 — 현황 (01/02)]", t_q)
        self.assertIn("아직 오늘 청원 전입니다.", t_q)
        self.assertIn("오늘 '출석'을 하시면 천자 하사에 자동 청원됩니다!", t_q)
        self.assertIn("지난 황은 수령자", t_q)
        self.assertEqual(self._labels(r_q), ["출석", "국가업무", "기록", "내정보"])
        self.assertEqual(json.dumps(self.get_player(c), sort_keys=True), before_c, "조회는 읽기 전용")
        self.assertNotIn(c, self.load_save()["royal_grant_state"]["entries_by_date"][today]) 
        # 출석한 A의 조회 — 내 청원 완료 + 죽간 번호
        t_qa = self.all_text(self.post("황은", a))
        self.assertIn("내 청원: 완료 · 청원 죽간 번호 #" + e_ab[a]["ticket"], t_qa)
        self.assertIn("오늘 청원 제후: 2명", t_qa)
        self.assertIn("매일 자정(KST) 낙점 · 다음 날 첫 접속 시 자동 지급!", t_qa)
        for alias in ("천자하사", "하사결과", "하사확인", "하사청원", "오늘하사", "하사"):
            self.assertIn("천자 하사", self.all_text(self.post(alias, a)), alias)

        # 소급 청원 — v2.8.0 배포 전 이미 오늘 출석을 마친 기존 유저(미등록)가 '하사'/'출석'을 다시 치면 1회만 등록
        d = "v280-d"
        self._new(d, gold=0, attendance_last_date=today, attendance_streak=4, attendance_total=9)
        self.assertNotIn(d, self.load_save()["royal_grant_state"]["entries_by_date"][today])
        t_qd = self.all_text(self.post("하사", d))
        self.assertIn("내 청원: 완료 · 청원 죽간 번호 #", t_qd)
        e_d = self.load_save()["royal_grant_state"]["entries_by_date"][today][d]
        self.assertRegex(e_d["ticket"], r"^\d{3}$")
        t_rd = self.all_text(self.post("출석", d))
        self.assertIn("이미 마치셨습니다", t_rd)
        self.assertIn(f"죽간 #{e_d['ticket']}", t_rd)
        self.assertEqual(self.load_save()["royal_grant_state"]["entries_by_date"][today][d]["ticket"], e_d["ticket"],
                         "소급 청원도 1회뿐 — 같은 날 중복 0")
        self.assertEqual(set(self.load_save()["royal_grant_state"]["entries_by_date"][today].keys()), {a, b, d},
                         "조회만 한 c는 제외 — 출석·소급 1회뿐")

    # ── 03: 자정 정산 — 1명만 청원해도 그 1명이 황은 1억 G · 알림·기록·멱등 ────
    def test_v280_03_midnight_settlement_single_petitioner_wins_and_is_idempotent(self):
        today = samguk.today_kst(self.now)
        a = "v280-one"
        self._new(a, gold=0)
        self.post("출석", a)
        ticket = self.get_player(a)["royal_grant_ticket"]
        name = self.get_player(a)["name"]
        # 자정 전에는 정산 없음
        self.now = self.ts(2027, 1, 2, 23, 59, 59)
        t_pre = self.all_text(self.post("내정보", a))
        self.assertNotIn("천자 하사", t_pre)
        self.assertEqual(self.get_player(a)["gold"], 10_000_000)
        # 자정 지나 첫 명령 → 1명뿐이어도 그 1명이 황은 1억 G 확정
        self.now = self.ts(2027, 1, 3, 0, 0, 5)
        r = self.post("내정보", a)
        t = self.all_text(r)
        self.assertTrue(t.startswith("👑 [천자 하사 · 황은!] 천자께서 01/02 주군의 청원을 택하셨습니다! 황은 +1억 G (총 1명 청원)"), t[:120])
        p = self.get_player(a)
        self.assertEqual(p["gold"], 10_000_000 + 100_000_000)
        self.assertEqual(p["protect_tickets"], 0, "파괴방지권 지급 없음")
        st = self.load_save()["royal_grant_state"]
        self.assertNotIn(today, st["entries_by_date"], "정산한 날짜는 제거")
        self.assertEqual(st["last_settled_date"], today)
        self.assertEqual(st["settled_dates"][-1], today)
        lr = st["last_result"]
        self.assertEqual((lr["date"], lr["winner_id"], lr["winner_name"], lr["winner_ticket"], lr["participants"]),
                         (today, a, name, ticket, 1))
        self.assertEqual((lr["prize"], lr["part_prize"]), (100_000_000, 5_000_000))
        # 알림은 1회만 — 다음 명령에는 다시 나오지 않는다
        t2 = self.all_text(self.post("내정보", a))
        self.assertNotIn("천자 하사 · 황은!", t2)
        self.assertNotIn("천자 하사", t2)
        # 기록(천하 속보) 1줄
        t_rec = self.all_text(self.post("기록", a))
        self.assertIn(f"👑 01/02 천자 하사 황은: {name} (1억 G · 청원 1명)", t_rec)
        # 중복 정산 0 — 반복 호출·재요청에도 추가 지급 없음
        with samguk.DB_LOCK:
            self.assertFalse(samguk._settle_royal_grant_if_needed(samguk.load_db(), self.now))
        for _ in range(3):
            self.post("내정보", a)
        self.assertEqual(self.get_player(a)["gold"], 110_000_000)
        # next day: 출석하면 새 회차 자동 청원 + 지난 황은 수령자 표시
        t3 = self.all_text(self.post("출석", a))
        self.assertIn("👑 천자 하사 자동 청원: 죽간 #", t3)
        self.assertIn(f"지난(01/02) 황은 수령자: {name} (1억 G · 청원 1명)", t3)
        self.assertEqual(self.get_player(a)["gold"], 110_000_000 + 13_000_000)

    # ── 04: 자정 정산 — 3명 청원: 정확히 1명 1억 G + 2명 각 500만 G ────────────
    def test_v280_04_midnight_settlement_three_petitioners_split_exact(self):
        today = samguk.today_kst(self.now)
        ids = ["v280-g1", "v280-g2", "v280-g3"]
        names = {}
        tickets = {}
        for uid in ids:
            self._new(uid, gold=0)
            self.post("출석", uid)
            names[uid] = self.get_player(uid)["name"]
            tickets[uid] = self.get_player(uid)["royal_grant_ticket"]
            self.set_player(uid, gold=0)
        self.now = self.ts(2027, 1, 3, 0, 0, 1)
        # 삽입 순서 2번째 제후를 당첨자로 고정 (공정 추첨은 random.choice(list(entries.keys())))
        # 정산을 촉발한 ids[0]은 같은 요청에서 자기 알림(노자)을 바로 받는다
        with mock.patch.object(samguk.random, "choice", side_effect=lambda seq: seq[1]):
            r_req = self.post("내정보", "v280-g1")
        t_req = self.all_text(r_req)
        t_l = t_req
        db = self.load_save()
        winner = ids[1]
        self.assertEqual((db[ids[0]]["gold"], db[winner]["gold"], db[ids[2]]["gold"]),
                         (5_000_000, 100_000_000, 5_000_000))
        self.assertEqual(db[ids[0]]["gold"] + db[winner]["gold"] + db[ids[2]]["gold"], 110_000_000,
                         "1등 1억 + 참가상 500만 × 2 = 총 1억 1,000만")
        self.assertNotIn(today, db["royal_grant_state"]["entries_by_date"])
        lr = db["royal_grant_state"]["last_result"]
        self.assertEqual((lr["winner_id"], lr["winner_name"], lr["winner_ticket"], lr["participants"]),
                         (winner, names[winner], tickets[winner], 3))
        self.assertEqual(lr["prize"], 100_000_000)
        self.assertEqual(lr["part_prize"], 5_000_000)
        # 개인 알림 — 황은 / 노자 문구
        self.assertTrue(t_l.startswith(f"📜 [천자 하사 · 노자] 01/02 황은은 {names[winner]}님께 돌아갔습니다. 노자 +500만 G 지급!"), t_l[:120])
        t_w = self.all_text(self.post("내정보", winner))
        self.assertTrue(t_w.startswith("👑 [천자 하사 · 황은!] 천자께서 01/02 주군의 청원을 택하셨습니다! 황은 +1억 G (총 3명 청원)"), t_w[:120])
        t_l2 = self.all_text(self.post("내정보", ids[2]))
        self.assertIn("천자 하사 · 노자", t_l2)
        # 기록 속보 1줄
        t_rec = self.all_text(self.post("기록", ids[0]))
        self.assertIn(f"👑 01/02 천자 하사 황은: {names[winner]} (1억 G · 청원 3명)", t_rec)
        # 재요청·재정산 0
        self.post("내정보", winner)
        self.post("내정보", ids[0])
        self.assertEqual((self.get_player(ids[0])["gold"], self.get_player(winner)["gold"], self.get_player(ids[2])["gold"]),
                         (5_000_000, 100_000_000, 5_000_000))
        self.assertFalse(samguk.refresh_weeks(samguk.load_db(), self.now))

    # ── 05: 공정성 — 영지 보유가 청원 장수·보상에 영향 0 · 죽간 번호 중복 0 ────
    def test_v280_05_fairness_territories_give_no_extra_entry_or_prize(self):
        today = samguk.today_kst(self.now)
        rich, poor = "v280-rich", "v280-poor"
        self._new(rich, gold=0, territories={n: 10 for n in samguk.TERRITORY_NAMES})  # 영지 15곳
        self._new(poor, gold=0, territories={})
        for _ in range(3):  # 여러 번 눌러도 하루 1장
            self.post("출석", rich)
            self.post("출석", poor)
        entries = self.load_save()["royal_grant_state"]["entries_by_date"][today]
        self.assertEqual(set(entries.keys()), {rich, poor})
        self.assertEqual(len(entries), 2, "영지 15곳이어도 청원은 1장 (영지 보너스 없음)")
        self.assertEqual(len({e["ticket"] for e in entries.values()}), 2, "죽간 번호 중복 없음")
        # 정산도 공정 — 영지 많은 쪽이 당첨자여도 1억, 아니어도 참가상 500만 (장수·금액 동일 규칙)
        for uid in (rich, poor):
            self.set_player(uid, gold=0)
        self.now = self.ts(2027, 1, 3, 0, 0, 1)
        with mock.patch.object(samguk.random, "choice", side_effect=lambda seq: seq[0]):
            self.post("내정보", rich)
        db = self.load_save()
        self.assertEqual(sorted([db[rich]["gold"], db[poor]["gold"]]), [5_000_000, 100_000_000])
        # 죽간 번호는 001~999 중 당일 미사용 번호 — 998개가 차 있어도 남은 1개를 발급
        used = {f"{i:03d}": {"name": "x", "ticket": f"{i:03d}", "at": 1} for i in range(1, 999)}
        t = samguk._royal_grant_new_ticket(used)
        self.assertEqual(t, "999")
        self.assertNotIn(t, used)

    # ── 06: 출석 — 영지 세금 자동 합산 (조황비전은 기본 출석금에만) ─────────────
    def test_v280_06_attendance_territory_tax_auto_added(self):
        # 0곳 — 0G 안내 1줄, 기본 1,000만만 지급
        u0 = "v280-tax0"
        self._new(u0, gold=0)
        t0 = self.all_text(self.post("출석", u0))
        self.assertIn("· 🚩 영지 세금: 0G (영지 점령 시 출석마다 자동 합산!)", t0)
        self.assertEqual(self.get_player(u0)["gold"], 10_000_000)
        # 다수 영지 + 강화 — territory_supply_value 합계 그대로 가산
        u1 = "v280-tax1"
        ters = {"형주": 2, "태항산": 1, "낙양궁": 3}
        self._new(u1, gold=0, territories=ters)
        p_before = self.get_player(u1)
        tax = sum(samguk.territory_supply_value(n, lv) for n, lv in ters.items())
        self.assertEqual(tax, 9_500_000)  # 형주2 250만 + 태항산1 100만 + 낙양궁3 600만
        self.assertEqual(samguk.supply_bonus(p_before), tax)
        t1 = self.all_text(self.post("출석", u1))
        self.assertEqual(self.get_player(u1)["gold"], 10_000_000 + tax)
        self.assertIn("· 🚩 영지 세금 (3곳): +950만 골드", t1)
        self.assertIn("오늘 획득: +19,500,000금", t1)
        self.assertIn("🚩 영지 세금 950만 골드", t1)
        # 조황비전 +25% — 출석 기본 골드(base 1,000만)에만 적용, 영지 세금은 그대로
        u2 = "v280-tax2"
        self._new(u2, gold=0, territories=ters, horses={"조황비전": {"lv": 0}}, active_horse="조황비전")
        t2 = self.all_text(self.post("출석", u2))
        self.assertEqual(self.get_player(u2)["gold"], 10_000_000 + 2_500_000 + tax,
                         "기본 1,000만 ×1.25 + 영지 세금 950만 (영지 세금에 조황비전 배율 미적용)")
        self.assertIn("🐎 조황비전의 가호: 출석 기본 골드 +25% (+250만 골드)", t2)
        self.assertIn("· 🚩 영지 세금 (3곳): +950만 골드", t2)
        # 재출석 — 추가 지급 0
        self.post("출석", u2)
        self.assertEqual(self.get_player(u2)["gold"], 22_000_000)

    # ── 07: 월요일 00:00 영지 초기화 직전 주간 개인 순위 결산 (2026-W53 → 2027-W01) ──
    def test_v280_07_weekly_territory_settlement_before_reset_2026w53_to_2027w01(self):
        self.assertEqual(samguk.kst_week_key(self.now), "2026-W53")
        self._fixture({
            "wa": self._p("관우운장", gold=1_000_000, protect_tickets=2,
                          territories={"태항산": 3, "형주": 5, "낙양궁": 2}),      # 영지 3곳 → 2위
            "wb": self._p("조조맹덕", "위(魏)", gold=0, protect_tickets=0,
                          territories={"형주": 1, "익주": 1, "여남": 1, "남양": 1, "강하": 1,
                                       "장안": 1, "수춘": 1, "북평": 1, "태항산": 1, "무릉산": 1}),  # 영지 10곳 → 1위
            "wc": self._p("손권중모", "오(吳)", gold=5_000_000, protect_tickets=1, territories={"수춘": 1}),  # 영지 1곳 → 3위
            "wd": self._p("유비현덕", gold=7_000_000, protect_tickets=3, territories={}),  # 영지 0곳 → 미지급
        })
        self.post("내정보", "wd")   # W53 진입 (영지 유지)
        # 초기화 전날 밤(일 23:59:59)까지는 정산 없음
        self.now = self.ts(2027, 1, 3, 23, 59, 59)
        self.post("내정보", "wd")
        db = self.load_save()
        self.assertEqual(db["wa"]["territories"], {"태항산": 3, "형주": 5, "낙양궁": 2})
        self.assertEqual(db["wa"]["gold"], 1_000_000)
        self.assertEqual(db["wa"]["protect_tickets"], 2)
        self.assertNotIn("territory_weekly_settled_week", db["duel_ranking_state"])
        # 월요일 00:00:01 (2027-W01) — 다른 유저(wd) 요청만으로 전역 정산 후 초기화
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        self.assertEqual(samguk.kst_week_key(self.now), "2027-W01")
        self.post("내정보", "wd")
        db = self.load_save()
        wa, wb, wc, wd = db["wa"], db["wb"], db["wc"], db["wd"]
        # [v2.10.0] 영지 수 순: wb(10) 1위 / wa(3) 2위 / wc(1) 3위 / wd(0) 미지급
        self.assertEqual(wa["gold"], 1_000_000 + 300_000_000, "2위 3억 G")
        self.assertEqual(wa["protect_tickets"], 2 + 7, "2위 파방 7장")
        self.assertEqual(wa["food"], 150, "2위 군량 150석")
        self.assertEqual(wb["gold"], 500_000_000, "1위 5억 G")
        self.assertEqual(wb["protect_tickets"], 10, "1위 파방 10장")
        self.assertEqual(wb["food"], 250, "1위 군량 250석")
        self.assertEqual(wc["gold"], 5_000_000 + 200_000_000, "3위 2억 G")
        self.assertEqual(wc["protect_tickets"], 1 + 5, "3위 파방 5장")
        self.assertEqual(wc["food"], 100, "3위 군량 100석")
        self.assertEqual(wd["gold"], 7_000_000, "영지 0곳 → 변동 없음")
        self.assertEqual(wd["food"], 0, "영지 0곳 → 군량 변동 없음")
        for uid in ("wa", "wb", "wc", "wd"):
            self.assertEqual(db[uid]["territories"], {}, "%s 영지 초기화" % uid)
            self.assertEqual(db[uid]["territory_week_key"], "2027-W01")
            self.assertEqual(db[uid]["week_key"], "2027-W01")
            self.assertEqual(db[uid]["week_score"], 0)
        self.assertEqual(db["duel_ranking_state"]["territory_weekly_settled_week"], "2027-W01")
        # 개인 알림 1회 + 문구
        t_a = self.all_text(self.post("내정보", "wa"))
        self.assertIn("🏆 [주간 영지 순위 결산 (2026-W53)] 2위 (영지 3곳·병력 100·1티어 +0강) → +300,000,000금 (3억 골드) · 파방 +7장 · 군량 +150석", t_a)
        self.assertNotIn("주간 영지", self.all_text(self.post("내정보", "wa")), "알림은 1회만")
        t_b = self.all_text(self.post("내정보", "wb"))
        self.assertIn("1위 (영지 10곳·병력 100·1티어 +0강) → +500,000,000금 (5억 골드) · 파방 +10장 · 군량 +250석", t_b)
        t_c = self.all_text(self.post("내정보", "wc"))
        self.assertIn("3위 (영지 1곳·병력 100·1티어 +0강) → +200,000,000금 (2억 골드) · 파방 +5장 · 군량 +100석", t_c)
        self.assertNotIn("주간 영지", self.all_text(self.post("내정보", "wd")), "영지 0곳은 알림 없음")
        # 기록 속보 1줄 (1위 요약)
        t_rec = self.all_text(self.post("기록", "wd"))
        self.assertIn("🏆 2026-W53 주간 영지 순위 결산 1위 조조맹덕 — 영지 10곳 · 병력 100 · 5억 G · 파방 10장 (총 3명)", t_rec)
        # 중복 정산 0 — 같은 주차 재요청·직접 호출에도 추가 지급 없음
        with samguk.DB_LOCK:
            self.assertFalse(samguk.refresh_weeks(samguk.load_db(), self.now))
            self.assertFalse(samguk._settle_territory_weekly_if_needed(samguk.load_db(), "2027-W01", self.now))
        for _ in range(2):
            self.post("내정보", "wa")
        db = self.load_save()
        self.assertEqual(db["wa"]["gold"], 301_000_000)
        self.assertEqual(db["wa"]["protect_tickets"], 9)
        self.assertEqual(db["wb"]["gold"], 500_000_000)
        self.assertEqual(db["wb"]["protect_tickets"], 10)

    # ── 08: 주간 순위 보상 헬퍼 · 옥새 주간 보상 공존 ────────────────────────
    def test_v280_08_weekly_helpers_ticket_cap_and_seal_reward_coexist(self):
        self.assertEqual(samguk.territory_weekly_rank_reward(1),
                         {"rank": 1, "gold": 500_000_000, "tickets": 10, "food": 250})
        self.assertEqual(samguk.territory_weekly_rank_reward(2),
                         {"rank": 2, "gold": 300_000_000, "tickets": 7, "food": 150})
        self.assertEqual(samguk.territory_weekly_rank_reward(3),
                         {"rank": 3, "gold": 200_000_000, "tickets": 5, "food": 100})
        self.assertEqual(samguk.territory_weekly_rank_reward(4),
                         {"rank": 4, "gold": 100_000_000, "tickets": 3, "food": 50})
        self.assertEqual(samguk.territory_weekly_rank_reward(5),
                         {"rank": 4, "gold": 100_000_000, "tickets": 3, "food": 50})
        self.assertEqual(samguk.territory_weekly_rank_reward(6),
                         {"rank": 6, "gold": 30_000_000, "tickets": 1, "food": 0})
        self.assertEqual(samguk.territory_weekly_rank_reward(99),
                         {"rank": 6, "gold": 30_000_000, "tickets": 1, "food": 0})
        # 옥새 주간 보상(3억 + 파방 10장)과 주간 영지 순위 결산이 같은 월요일에 함께 지급 · 멱등
        self._fixture({
            "sa": self._p("관우운장", gold=0, protect_tickets=0, territories={"형주": 2, "익주": 1}),
            "sb": self._p("조조맹덕", "위(魏)", gold=0, protect_tickets=0, territories={}),
        }, seal_holder="sa", seal_week="2026-W53", seal_territory="형주")
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        self.post("내정보", "sb")
        db = self.load_save()
        sa = db["sa"]
        rw = samguk.territory_weekly_rank_reward(1)
        self.assertEqual(sa["gold"], 0 + 300_000_000 + rw["gold"], "옥새 3억 + 주간 영지 순위 1위 5억 공존")
        self.assertEqual(sa["protect_tickets"], 0 + 10 + rw["tickets"], "옥새 파방 10장 + 주간 영지 순위 1위 파방 10장")
        self.assertEqual(sa["food"], rw["food"])
        self.assertEqual(sa["territories"], {})
        seal = db["imperial_seal"]
        self.assertEqual(seal["last_reward_week"], "2027-W01")
        self.assertEqual(seal["territory"], "", "영지 초기화로 은닉처 품안")
        self.assertEqual(seal["location_version"], 2)
        self.assertEqual(db["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(db["duel_ranking_state"]["legacy_material_comp_version"], "2027-01-02-v1")
        t = self.all_text(self.post("내정보", "sa"))
        lines = t.split("\n")
        self.assertEqual(lines[0], "👑 옥새를 지켜내어 파괴방지권 10장 + 3억 골드가 지급되었습니다.")
        self.assertIn("🏆 [주간 영지 순위 결산 (2026-W53)] 1위 (영지 2곳·병력 100·1티어 +0강) → +500,000,000금 (5억 골드) · 파방 +10장 · 군량 +250석", t)
        self.post("내정보", "sa")
        self.assertEqual(self.get_player("sa")["gold"], 800_000_000, "재지급 0")

    def test_v280_09_enhance_cost_discount_per_territory_and_cap(self):
        p0 = {"territories": {}}
        p1 = {"territories": {"형주": 1}}
        p3 = {"territories": {"형주": 1, "익주": 1, "남양": 1}}
        p10 = {"territories": {n: 1 for n in samguk.TERRITORY_NAMES[:10]}}
        p15 = {"territories": {n: 1 for n in samguk.TERRITORY_NAMES}}
        self.assertEqual(samguk.territory_econ_rate(p0), 0.0)
        self.assertAlmostEqual(samguk.territory_econ_rate(p1), 0.02)
        self.assertAlmostEqual(samguk.territory_econ_rate(p3), 0.06)
        self.assertAlmostEqual(samguk.territory_econ_rate(p10), 0.20)
        self.assertAlmostEqual(samguk.territory_econ_rate(p15), 0.20, "15곳이어도 캡 20%")
        self.assertEqual(samguk.effective_enhance_cost(p0, 350_000), 350_000)
        self.assertEqual(samguk.effective_enhance_cost(p1, 350_000), 343_000)
        self.assertEqual(samguk.effective_enhance_cost(p3, 350_000), 329_000)
        self.assertEqual(samguk.effective_enhance_cost(p10, 4_000_000), 3_200_000)
        self.assertEqual(samguk.effective_enhance_cost(p15, 4_000_000), 3_200_000)
        self.assertEqual(samguk.effective_enhance_cost(p1, 0), 0)
        # 실제 검강화 차감 — 3곳(-6%) +5→+6 성공
        u = "v280-enh"
        self._new(u, gold=50_000_000, enhance_level=5, territories={"형주": 1, "익주": 1, "남양": 1})
        base = samguk.enhance_cost(5)
        exp = int(round(base * 0.94))
        self._rng_seq(0.0)  # 성공
        t = self.all_text(self.post("검강화", u))
        p = self.get_player(u)
        self.assertEqual(p["enhance_level"], 6)
        self.assertEqual(p["gold"], 50_000_000 - exp, "실제 차감 = 원가 × 0.94")
        self.assertIn(f"· 🚩 영지 할인 -6% (원가 {samguk.fmt_gold_full(base)} → {samguk.fmt_gold_full(exp)})", t)
        # 10곳(-20% 캡) +19→+20 성공 — 400만 → 320만
        u2 = "v280-enh10"
        self._new(u2, gold=3_200_000, enhance_level=19, territories={n: 1 for n in samguk.TERRITORY_NAMES[:10]})
        self._rng_seq(0.0)
        t2 = self.all_text(self.post("검강화", u2))
        p2 = self.get_player(u2)
        self.assertEqual((p2["enhance_level"], p2["gold"]), (20, 0))
        self.assertIn("· 🚩 영지 할인 -20% (원가 4,000,000금 (400만 골드) → 3,200,000금 (320만 골드))", t2)
        # 자금 부족 판정도 할인된 실제 비용 기준 (3,199,999 → 거절 · 차감 0)
        u3 = "v280-enh-short"
        self._new(u3, gold=3_199_999, enhance_level=19, territories={n: 1 for n in samguk.TERRITORY_NAMES[:10]})
        t3 = self.all_text(self.post("검강화", u3))
        self.assertIn("자금이 부족", t3)
        self.assertIn("3,200,000", t3)
        self.assertEqual(self.get_player(u3)["gold"], 3_199_999)
        # 영지 0곳 — 할인 없음 · 할인 문구 없음
        u4 = "v280-enh0"
        self._new(u4, gold=50_000_000, enhance_level=5, territories={})
        self._rng_seq(0.0)
        t4 = self.all_text(self.post("검강화", u4))
        self.assertEqual(self.get_player(u4)["gold"], 50_000_000 - base)
        self.assertNotIn("영지 할인", t4)
        # 확률표에도 할인 비용 반영
        t_rates = "\n".join(x["simpleText"]["text"] for x in self.post("확률표", u2)["template"]["outputs"] if "simpleText" in x)
        self.assertIn("320만", t_rates)
        self.assertIn("🚩 영지 할인 -20% 적용 중", t_rates)
        t_rates0 = "\n".join(x["simpleText"]["text"] for x in self.post("확률표", u4)["template"]["outputs"] if "simpleText" in x)
        self.assertIn("400만", t_rates0)
        self.assertNotIn("영지 할인", t_rates0)

    # ── 10: ⚒️ 영지 판매가 보너스 — 1곳당 +2% (최대 +20%) · 강동 적마 공존 ─────
    def test_v280_10_sell_price_bonus_with_jiangdong_horse(self):
        p0 = {"territories": {}}
        p1 = {"territories": {"형주": 1}}
        p10 = {"territories": {n: 1 for n in samguk.TERRITORY_NAMES[:10]}}
        p15 = {"territories": {n: 1 for n in samguk.TERRITORY_NAMES}}
        self.assertEqual(samguk.effective_sell_price(p0, 400_000_000), 400_000_000)
        self.assertEqual(samguk.effective_sell_price(p1, 400_000_000), 408_000_000)
        self.assertEqual(samguk.effective_sell_price(p10, 400_000_000), 480_000_000)
        self.assertEqual(samguk.effective_sell_price(p15, 400_000_000), 480_000_000, "캡 +20%")
        # 실제 검판매 — 영지 1곳(+2%), 20강 1티어 4억 → 4억 800만 [v2.10.1 2배]
        u = "v280-sell1"
        self._new(u, gold=0, enhance_level=20, territories={"수춘": 1})
        t = self.all_text(self.post("검판매", u))
        p = self.get_player(u)
        self.assertEqual(p["gold"], 408_000_000)
        self.assertEqual((p["enhance_level"], p["tier"]), (0, 1))
        self.assertIn("· 🚩 영지 판매가 +2% (영지 1곳)", t)
        # 영지 10곳(+20%) → 4억 8,000만
        u2 = "v280-sell10"
        self._new(u2, gold=0, enhance_level=20, territories={n: 1 for n in samguk.TERRITORY_NAMES[:10]})
        t2 = self.all_text(self.post("검판매", u2))
        self.assertEqual(self.get_player(u2)["gold"], 480_000_000)
        self.assertIn("· 🚩 영지 판매가 +20% (영지 10곳)", t2)
        # 강동 적마(+8%) 공존 — 합연산: 1곳(+2%) + 8% = +10% → 4억 4,000만
        u3 = "v280-sell-horse"
        self._new(u3, gold=0, enhance_level=20, territories={"수춘": 1},
                  horses={"강동 적마": {"lv": 0}}, active_horse="강동 적마")
        t3 = self.all_text(self.post("검판매", u3))
        self.assertEqual(self.get_player(u3)["gold"], 440_000_000, "4억 × (1 + 0.02 + 0.08) = 4억 4,000만")
        self.assertIn("· 🚩 영지 판매가 +2% (영지 1곳)", t3)
        self.assertIn("· 🐎 강동 적마: 검 판매 +8% → 합산 +10%", t3)
        # 10곳(+20%) + 강동 적마 +5돌(+18%) = +38% → 5억 5,200만
        u4 = "v280-sell-horse10"
        self._new(u4, gold=0, enhance_level=20, territories={n: 1 for n in samguk.TERRITORY_NAMES[:10]},
                  horses={"강동 적마": {"lv": 5}}, active_horse="강동 적마")
        t4 = self.all_text(self.post("검판매", u4))
        self.assertEqual(self.get_player(u4)["gold"], 552_000_000, "4억 × 1.38 = 5억 5,200만")
        self.assertIn("합산 +38%", t4)
        # 영지 0곳 + 강동 적마 lv0 — 기존 그대로 (+8% → 4억 3,200만)
        u5 = "v280-sell-horse0"
        self._new(u5, gold=0, enhance_level=20, territories={}, horses={"강동 적마": {"lv": 0}}, active_horse="강동 적마")
        t5 = self.all_text(self.post("검판매", u5))
        self.assertEqual(self.get_player(u5)["gold"], 432_000_000)
        self.assertNotIn("영지 판매가", t5)

    # ── 11: 📋 국가업무 7종 유지(출석 줄에 영지 세금·천자 하사 표기) · 📜 튜토리얼 ──
    def test_v280_11_daily_tasks_still_seven_and_tutorial_clean(self):
        uid = "v280-task"
        self._new(uid, gold=0)
        r0 = self.post("국가업무", uid)
        t0 = self.all_text(r0)
        self.assertEqual(len(r0["template"]["outputs"]), 1, "1말풍선")
        self.assertLessEqual(len(t0), 1000)
        self.assertIn("📊 완료 0/7 · 남은 항목 7개 · KST 자정 초기화", t0, "7종 그대로 — 항목 추가 없음")
        self.assertIn("⬜ 출석 — 미완료 · 0/1회 (영지 세금 · 천자 하사 자동 청원) · '출석'", t0)
        self.assertEqual(self._labels(r0), ["출석", "둔전", "모병", "명마 소환", "영지쟁탈",
                                           "천하비무", "천하비무 초급", "내정보"], "퀵리플라이 7종 + 내정보 그대로")
        self.assertNotIn("하사", self._labels(r0), "별도 '하사' 명령을 필수 업무로 늘리지 않는다")
        before = json.dumps(self.get_player(uid), sort_keys=True)
        self.post("국가업무", uid)
        self.assertEqual(json.dumps(self.get_player(uid), sort_keys=True), before, "국가업무는 읽기 전용")
        # 출석 1회 → ✅ 1/7, 출석 줄만 완료 표시 (항목 수 불변)
        self.post("출석", uid)
        t1 = self.all_text(self.post("국가업무", uid))
        self.assertIn("✅ 출석 — 완료 · 연속 1일차", t1)
        self.assertIn("📊 완료 1/7 · 남은 항목 6개", t1)
        self.assertNotIn("천자 하사", t1)
        # 튜토리얼 — [v2.8.1] 은우님 원문 2말풍선(각 1,000자 이내) · 복권/제비/추첨/옥새 0 · 새 명령어 추가 없음
        tut = samguk.build_tutorial_bubbles()
        self.assertEqual(len(tut), 2, "2말풍선")
        text = "\n\n".join(tut)
        for b in tut:
            self.assertLessEqual(len(b), 1000)
        self.assertIn("⚔️ [삼국의 서막 — 튜토리얼]", text)
        self.assertIn("전투력 랭킹 1~4위", text)
        for gone in ("복권", "천하복권", "제비", "추첨", "'하사'", "하사 ·", "옥새", "의뢰소", "토벌", "적벽", "대장간"):
            self.assertNotIn(gone, text, gone)
        self.assertNotEqual(self.all_text(self.post("출석", uid)), samguk.FALLBACK_TEXT)
        self.assertEqual(samguk.FALLBACK_TEXT, "주군, 정해지지 않은 군령입니다.")

    # ── 12: APP_VERSION 2.8.0 · 마커 2종·v2.7.0 보존 · /health royal_grant_* ───
    def test_v280_12_version_markers_v270_preserved_and_health(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        # v2.7.0 기능 보존 (보유 장군 20% 중첩 · 자동 환생 제거 · 모병 랭킹 한도 · 국가업무 · 튜토리얼)
        self.assertEqual(samguk.GENERAL_RESERVE_STACK_RATE, 0.20)
        self.assertEqual((samguk.DAILY_DRAFT_TOP_RANK, samguk.DAILY_DRAFT_LIMIT_TOP, samguk.DAILY_DRAFT_LIMIT_CATCHUP),
                         (4, 5, 10))
        wk = samguk.kst_week_key(self.now)
        players = {}
        for i in range(1, 14):
            p = self._p("군주%d" % i, gold=1_000_000 * i, protect_tickets=i, week_score=i * 10,
                        duel_rating=1000 + i, week_key=wk, territory_week_key=wk, created_at=self.now - i)
            if i == 1:
                p.update({"gold": 500_000_000, "territories": {"형주": 3},
                          "generals": {"관우": {"stars": 2, "level": 7, "xp": 30},
                                       "여포": {"stars": 1, "level": 4, "xp": 0}},
                          "active_general": "관우", "weapon": "청룡언월도", "enhance_level": 12, "tier": 1})
            players["p%d" % i] = p
        self._fixture(players)
        h = self.client.get("/health").get_json()
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["players"], 13)
        self.assertTrue(h["storage_ok"])
        self.assertIsNone(h["storage_error"])
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertEqual(h["royal_grant_entries_today"], 0)
        self.assertEqual(h["royal_grant_last_settled_date"], "")
        for secret in ("holder_uid", "winner", "name", "token", "upstash"):
            self.assertNotIn(secret, json.dumps(h).lower(), secret)
        before_others = {("p%d" % i): json.dumps(self.get_player("p%d" % i), sort_keys=True, ensure_ascii=False)
                         for i in range(2, 14)}
        before_p1 = copy.deepcopy(self.get_player("p1"))
        # p1 출석 → 천자 하사 자동 청원 · 영지 세금 · v2.7.0 중첩 보존
        t = self.all_text(self.post("출석", "p1"))
        self.assertIn("· 👑 천자 하사 자동 청원: 죽간 #", t)
        self.assertIn("· 🚩 영지 세금 (1곳): +300만 골드", t)
        self.assertIn("(+중첩 1명)", self.all_text(self.post("내정보", "p1")))
        db = self.load_save()
        self.assertEqual(samguk.player_count(db), 13)
        for i in range(2, 14):
            self.assertEqual(json.dumps(db["p%d" % i], sort_keys=True, ensure_ascii=False),
                             before_others["p%d" % i], "p%d 완전 불변" % i)
        p1 = db["p1"]
        self.assertEqual(p1["gold"], before_p1["gold"] + 10_000_000 + 3_000_000)
        for k in ("protect_tickets", "week_score", "duel_rating", "territories", "generals", "active_general",
                  "weapon", "enhance_level", "tier", "name", "faction"):
            self.assertEqual(p1[k], before_p1[k], "p1.%s 보존" % k)
        st = db["duel_ranking_state"]
        self.assertEqual(st["reset_version"], "2027-01-01-v1")
        self.assertEqual(st["legacy_material_comp_version"], "2027-01-02-v1")
        self.assertEqual(set(db.keys()), set(players.keys()) | {"duel_ranking_state", "pvp_rooms", "imperial_seal", "royal_grant_state"})
        h2 = self.client.get("/health").get_json()
        self.assertEqual(h2["royal_grant_entries_today"], 1)
        self.assertEqual(h2["royal_grant_last_settled_date"], "")
        self.assertEqual(h2["players"], 13)
        self.assertTrue(h2["arena_reset_marker_ok"] and h2["legacy_comp_marker_ok"])
        # /전장 푸터 v2.8.0
        self.post("군령 pw-2800", "p1")
        p1name = self.get_player("p1")["name"]
        cc = samguk.app.test_client()
        rl = cc.post("/" + urllib.parse.quote("전장") + "/login", data={"name": p1name, "password": "pw-2800"},
                     headers=BASE_HEADERS)
        self.assertEqual(rl.status_code, 302)
        page = cc.get("/" + urllib.parse.quote("전장"), headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("삼국의 서막 v2.10.1", page)
        self.assertNotIn("삼국의 서막 v2.7.0", page)
        # 공개 화면 200
        for path in ("/지도", "/거래소"):
            rr = cc.get("/" + urllib.parse.quote(path.strip("/")), headers=BASE_HEADERS)
            self.assertEqual(rr.status_code, 200, path)
            rr.close()


# ══════════════════════════════════════════════════════════════════════════════
class TestV281TutorialReplacement(SamgukTestCase):
    """[v2.8.1] 📜 은우님 직접 작성 튜토리얼 원문 교체 — 2말풍선(1️⃣~3️⃣ / 4️⃣~6️⃣)
    · 오타·사실 불일치만 최소 보정('사용됩니다.' · '6️⃣' · '천하 제패' · '1~4위')
    · '• [천하비무] 업뎃중' 유지 · 복권/천하복권/제비/추첨/옥새 0 · 나머지 명령·DB 무변경.
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 14, 0, 0)
        samguk.now_ts = lambda: self.now

    def _labels(self, data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    def test_v281_01_tutorial_text_exact_rules_and_lengths(self):
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual(len(bubbles), 2, "말풍선 2개(1️⃣~3️⃣ / 4️⃣~6️⃣)")
        self.assertEqual([len(b) for b in bubbles], [692, 554], "실제 말풍선별 글자 수")
        for b in bubbles:
            self.assertLessEqual(len(b), 1000, "카카오 simpleText 1,000자 제한")
        b1, b2 = bubbles
        self.assertTrue(b1.startswith("⚔️ [삼국의 서막 — 튜토리얼]"))
        self.assertTrue(b1.endswith("추천드립니다."))
        self.assertTrue(b2.startswith("4️⃣ 천하 공략 — [영지], [영지점령], [영지쟁탈]"))
        self.assertTrue(b2.endswith("• [천하비무] 업뎃중"), "은우님 직접 적으신 '업뎃중' 그대로")
        # 섹션 분할 — 1~3은 첫 말풍선, 4~6은 두 번째 말풍선
        for sec in ("1️⃣ 군자금 확보", "2️⃣ 신물 단련", "3️⃣ 군사 양성"):
            self.assertIn(sec, b1)
            self.assertNotIn(sec, b2)
        for sec in ("4️⃣ 천하 공략", "5️⃣ 새 시작", "6️⃣ 천하 제패"):
            self.assertIn(sec, b2)
            self.assertNotIn(sec, b1)
        full = "\n".join(bubbles)
        # 오타·사실 불일치 최소 보정 4건
        self.assertIn("사용됩니다.", full)
        self.assertNotIn("사용됩나다", full)
        self.assertIn("6️⃣ 천하 제패", full)
        self.assertNotIn("천하 재패", full)
        self.assertNotIn("(6)", full)
        self.assertIn("전투력 랭킹 1~4위는 모병 횟수가 제한되니", full)
        self.assertNotIn("1~5위", full)
        self.assertEqual(samguk.DAILY_DRAFT_TOP_RANK, 4, "실제 코드 기준 1~4위")
        # 원문 유지 — 대괄호 명령어 표기·말투·흐름
        for must in ("주군, 대업의 첫걸음을 내디딜 때가 왔습니다.",
                     "• [출석]으로 기본 자금을 획득할 수 있습니다.",
                     "• [둔전]으로 '군량'을 획득할 수 있습니다.",
                     "• [국가 업무]로 현재 할 수 있는 업무들을 모두 확인할 수 있습니다.",
                     "* [둔전]으로 획득하는 '군량'은 '모병, 장군 훈련, 파괴방지권 제작, 명마 소환'에 사용됩니다.",
                     "• [검강화]로 자금을 사용해 검을 강화해보십시오.",
                     "• [파방강화]로 검강화 시 터짐을 방지하십시오. 파괴방지권은 오직 터질 때만 발동됩니다.",
                     "• [검판매] 다른 업무에 자금이 필요할 때 사용하십시오. 검을 0강으로 되돌리고 강화 정도에 따라 재화를 지급받습니다.",
                     "• [진급] 20강 달성이라는 조건하에 검을 2티어로 올립니다. 2티어 후 강화는 1티어의 강화와 동일하게 진행됩니다.",
                     "• [모병]으로 병력을 증진하여 전투력을 높이십시오. '모병 10'이 기본 단위이며 10명마다 500만 골드가 필요합니다.",
                     "* 낮은 전투력은 여러 활동에 제한을 걸 수 있지만, 전투력 랭킹 1~4위는 모병 횟수가 제한되니 그렇다고 무조건 올리지 않는 걸 추천드립니다.",
                     "• [영지]로 현재 영지들과 영지들의 주인들을 확인하십시오.",
                     "• [영지점령]으로 주인이 없는 영지를 점령하십시오. 획득한 영지는 [출석] 시 받는 자금의 양을 늘려줍니다.",
                     "• [영지쟁탈]로 이미 모든 영지에 주인이 존재하거나 원하는 영지에 주인이 있을 경우 쟁탈합니다. 병력과 검 강화 정도에 따라 쟁탈 성공 여부가 결정됩니다.",
                     "* 영지는 매주 초기화됩니다. 1주일 동안 자금을 모았다 다음 주에 영지를 노려보는 것도 좋은 전략입니다.",
                     "• [환생] 검의 경지가 2티어 20강에 도달하였을 때 환생하여 '장군 소환권'을 획득할 수 있습니다.",
                     "• [장군 소환]으로 자신의 첫 장군을 소환하십시오. 장군의 등급은 총 4가지 등급으로 나뉩니다. 자세한 내용은 [장군]으로 확인 가능합니다.",
                     "• [장군 훈련]으로 자신의 장군을 더욱이 강력하게 만드십시오. 군량 20석 또는 500만 골드를 사용해 훈련할 수 있습니다.",
                     "• [천하비무] 업뎃중"):
            self.assertIn(must, full, must)
        # 사용자 노출 문구 금지어 0건
        for bad in ("복권", "천하복권", "제비", "추첨", "옥새", "전국옥새", "봉인", "인장",
                    "의뢰", "토벌", "화계", "적벽", "보급", "철강화", "숫돌", "군량 환전",
                    "약탈", "전쟁", "채굴", "대장간", "현철", "용린석", "창병", "방패병", "궁수", "삼각상성"):
            self.assertNotIn(bad, full, bad)

    def test_v281_02_webhook_two_bubbles_aliases_and_other_commands_untouched(self):
        self.post("내정보", "u281")
        before = json.dumps(self.get_player("u281"), sort_keys=True)
        r = self.post("튜토리얼", "u281")
        outputs = r["template"]["outputs"]
        self.assertEqual(len(outputs), 3, "basicCard + simpleText 2개")
        self.assertEqual([list(o)[0] for o in outputs], ["basicCard", "simpleText", "simpleText"])
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual(outputs[1]["simpleText"]["text"], bubbles[0])
        self.assertEqual(outputs[2]["simpleText"]["text"], bubbles[1])
        for o in outputs[1:]:
            self.assertLessEqual(len(o["simpleText"]["text"]), 1000)
        # quickReplies — 기존 기본 10개 그대로
        self.assertEqual(self._labels(r),
                         ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"])
        base = self.all_text(r)
        for alias in ("도움말", "가이드", "시작", "처음", "help", "tutorial"):
            self.assertEqual(self.all_text(self.post(alias, "u281")), base, alias)
        # 튜토리얼은 읽기 전용 — 플레이어 상태 불변
        self.assertEqual(json.dumps(self.get_player("u281"), sort_keys=True), before)
        # https 없으면 카드 없이 말풍선 2개 그대로
        h_http = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "samguk-bot-1.onrender.com"}
        r_http = self.post("튜토리얼", "u281", headers=h_http)
        self.assertEqual(self.cards(r_http), [])
        self.assertEqual([list(o)[0] for o in r_http["template"]["outputs"]], ["simpleText", "simpleText"])
        self.assertEqual(self.all_text(r_http), "\n".join(bubbles))
        # 다른 명령어 응답은 이번 변경과 무관 — 내정보 1말풍선 · 폴백 한 줄 그대로
        self.assertEqual(len(self.post("내정보", "u281")["template"]["outputs"]), 1)
        self.assertEqual(self.all_text(self.post("알수없는명령xyz", "u281")), samguk.FALLBACK_TEXT)

    def test_v281_03_version_health_and_markers_preserved(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.post("내정보", "v281")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["status"], "ok")
        self.assertTrue(h["storage_ok"])
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertIn("royal_grant_entries_today", h)
        self.assertIn("royal_grant_last_settled_date", h)
        self.assertEqual(h["players"], 1)


class TestV290Stipend(SamgukTestCase):
    """[v2.9.0] ⏳ 녹봉 — 시간 적립형 골드 수급 (시간당 +200만 G · 최대 12시간 2,400만 G · 1시간 단위 정산)
    · '녹봉'·'녹봉수령'·'봉록'·'급료'·'녹봉확인' 라우팅 · 기존 유저는 처음 '녹봉'에서 적립 시작(소급 0)
    · 기존 기능·명령어·DB·마커 2종·튜토리얼(692/554자)·금지어 0건 100% 보존.
    """

    QR_LABELS = ["출석", "검강화", "내정보", "국가업무"]
    BANNED = ("복권", "천하복권", "제비", "추첨", "옥새")

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 14, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ──────────────────────────────────────────────────────────────
    def _advance(self, seconds):
        self.now += int(seconds)
        samguk.now_ts = lambda: self.now

    def _labels(self, data):
        return [q["label"] for q in data["template"].get("quickReplies", [])]

    def _mk_legacy_player(self, uid, gold=1_000_000):
        """기존 세이브(stipend_at 없음) 재현 — 내정보로 생성 후 stipend_at 제거 + 골드 고정."""
        self.post("내정보", uid)

        def _mut(db):
            db[uid].pop("stipend_at", None)
            db[uid]["gold"] = gold

        self.edit_db(_mut)
        self.assertNotIn("stipend_at", self.get_player(uid), "기존 유저 세이브에는 stipend_at 이 없다")

    # ── 01: 상수 계약 · 미초기화(기존 유저) 첫 '녹봉' → 적립 시작 안내 · 골드 0 변화 ──
    def test_v290_01_first_stipend_starts_accrual_without_retro_pay(self):
        self.assertEqual(samguk.STIPEND_GOLD_PER_HOUR, 2_000_000)
        self.assertEqual(samguk.STIPEND_MAX_HOURS, 12)
        self.assertEqual(samguk.STIPEND_INTERVAL_SEC, 3600)
        self.assertEqual(samguk.STIPEND_ALIASES, ("녹봉", "녹봉수령", "봉록", "급료", "녹봉확인"))
        # 신규 유저 생성 시 stipend_at = now 로 초기화 (생성 시점부터 적립 시작)
        self.assertEqual(samguk.new_player("신규", self.now)["stipend_at"], self.now)
        # 미초기화 상태 판정 (없음·0·음수)
        for bad in ({}, {"stipend_at": 0}, {"stipend_at": -5}, {"stipend_at": "x"}):
            st = samguk.stipend_status(bad, self.now)
            self.assertTrue(st["uninitialized"], bad)
            self.assertEqual((st["hours"], st["gold"], st["next_sec"]), (0, 0, 3600), bad)
        # 기존 유저(미초기화) 첫 '녹봉' → 적립 시작 안내, 소급 지급 없음
        uid = "s290-start"
        self._mk_legacy_player(uid, gold=1_000_000)
        before = self.get_player(uid)
        r = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r),
            "⏳ [녹봉 적립 시작]\n"
            "• 시간당 +200만 G 자동 적립 (최대 12시간 · 2,400만 G)\n"
            "• 첫 수령까지 60분 남음 · 생각날 때 '녹봉' 입력!",
        )
        self.assertEqual(self._labels(r), self.QR_LABELS)
        self.assertEqual(len(r["template"]["outputs"]), 1)
        p = self.get_player(uid)
        self.assertEqual(p["stipend_at"], self.now, "처음 '녹봉'을 친 순간부터 적립 시작")
        self.assertEqual(p["gold"], 1_000_000, "적립 시작 안내는 골드 0 변화 (소급 지급 없음)")
        changed = {k for k in set(p) | set(before) if p.get(k) != before.get(k)}
        self.assertEqual(changed, {"stipend_at"}, "기존 유저의 다른 필드는 전부 불변")
        # 같은 시각에 다시 '녹봉' → 이제 1시간 미만 대기 안내 (60분 남음), 골드 0 변화
        r2 = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r2),
            "⏳ [녹봉 — 적립 중]\n"
            "• 아직 1시간이 채워지지 않았습니다.\n"
            "• 다음 +200만 G까지 60분 (시간당 +200만 G · 최대 12시간)",
        )
        self.assertEqual(self.get_player(uid)["gold"], 1_000_000)
        # 새 최상위 DB 키 없음 (플레이어 외 키는 기존 NON_PLAYER_DB_KEYS 뿐)
        db = self.load_save()
        self.assertLessEqual(set(db.keys()) - {uid}, set(samguk.NON_PLAYER_DB_KEYS))
        # 브랜드 뉴 유저(생성 시 적립 시작)도 같은 규칙 — 1시간 미만 대기 안내, 골드 0 변화
        uid2 = "s290-new"
        self.post("내정보", uid2)
        g0 = self.get_player(uid2)["gold"]
        self.assertEqual(self.get_player(uid2)["stipend_at"], self.now)
        t_new = self.all_text(self.post("녹봉", uid2))
        self.assertIn("⏳ [녹봉 — 적립 중]", t_new)
        self.assertIn("다음 +200만 G까지 60분", t_new)
        self.assertEqual(self.get_player(uid2)["gold"], g0)

    # ── 02: 45분 경과 → 수령 불가 · 남은 15분 안내 · 골드 0 변화 ──
    def test_v290_02_under_one_hour_cannot_collect(self):
        uid = "s290-wait"
        self._mk_legacy_player(uid, gold=2_000_000)
        self.post("녹봉", uid)  # 적립 시작
        started_at = self.now
        self._advance(45 * 60)  # 45분 경과
        r = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r),
            "⏳ [녹봉 — 적립 중]\n"
            "• 아직 1시간이 채워지지 않았습니다.\n"
            "• 다음 +200만 G까지 15분 (시간당 +200만 G · 최대 12시간)",
        )
        self.assertEqual(self._labels(r), self.QR_LABELS)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 2_000_000, "1시간 미만은 지급·차감 없음")
        self.assertEqual(p["stipend_at"], started_at, "적립 기준 시각 변하지 않음")
        # 59분 59초 → 1분 남음 (max(1, ceil) — 0분 표기 없음)
        self._advance(14 * 60 + 59)
        t59 = self.all_text(self.post("녹봉", uid))
        self.assertIn("• 다음 +200만 G까지 1분 (시간당 +200만 G · 최대 12시간)", t59)
        self.assertEqual(self.get_player(uid)["gold"], 2_000_000)
        # 정확히 60분이 되는 1초 뒤 → +200만 G 수령
        self._advance(1)
        t60 = self.all_text(self.post("녹봉", uid))
        self.assertTrue(t60.startswith("⏳ [녹봉 수령 완료!]"))
        self.assertIn("• +200만 G (1시간분) · 보유 400만 G", t60)
        self.assertEqual(self.get_player(uid)["gold"], 4_000_000)

    # ── 03: 3시간 25분 경과 → 3시간분 +600만 G · 25분 잔여 초 보존 → 35분 뒤 추가 +200만 G ──
    def test_v290_03_partial_collect_preserves_remainder(self):
        uid = "s290-part"
        self._mk_legacy_player(uid, gold=5_000_000)
        self.post("녹봉", uid)  # 적립 시작
        self._advance(3 * 3600 + 25 * 60)  # 3시간 25분 경과
        r = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r),
            "⏳ [녹봉 수령 완료!]\n"
            "• +600만 G (3시간분) · 보유 1,100만 G\n"
            "• 시간당 +200만 G · 최대 12시간 (2,400만 G)\n"
            "• 다음 +200만 G까지 35분",
        )
        self.assertEqual(self._labels(r), self.QR_LABELS)
        self.assertEqual(len(r["template"]["outputs"]), 1)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 11_000_000, "3시간분 +600만 G")
        self.assertEqual(p["stipend_at"], self.now - 25 * 60, "25분 잔여 초 보존 → 기준 시각을 25분 앞으로")
        self.assertEqual(self.now - p["stipend_at"], 1500)
        # 34분 59초 뒤에는 아직 1초 부족 → 수령 불가, 골드 0 변화
        self._advance(35 * 60 - 1)
        t_wait = self.all_text(self.post("녹봉", uid))
        self.assertTrue(t_wait.startswith("⏳ [녹봉 — 적립 중]"))
        self.assertIn("다음 +200만 G까지 1분", t_wait)
        self.assertEqual(self.get_player(uid)["gold"], 11_000_000)
        # 35분 뒤(보존 25분 + 35분 = 60분) → 추가 +200만 G 수령
        self._advance(1)
        t_next = self.all_text(self.post("녹봉", uid))
        self.assertEqual(
            t_next,
            "⏳ [녹봉 수령 완료!]\n"
            "• +200만 G (1시간분) · 보유 1,300만 G\n"
            "• 시간당 +200만 G · 최대 12시간 (2,400만 G)\n"
            "• 다음 +200만 G까지 60분",
        )
        self.assertEqual(self.get_player(uid)["gold"], 13_000_000)
        # 초 단위까지 보존 (3시간 25분 17초) — 잔여 1517초 보존, 정확히 2083초 뒤 다음 수령
        uid2 = "s290-sec"
        self._mk_legacy_player(uid2, gold=0)
        self.post("녹봉", uid2)
        self._advance(3 * 3600 + 25 * 60 + 17)
        self.assertIn("• +600만 G (3시간분) · 보유 600만 G", self.all_text(self.post("녹봉", uid2)))
        p2 = self.get_player(uid2)
        self.assertEqual(self.now - p2["stipend_at"], 25 * 60 + 17, "초 단위 잔여 보존")
        self.assertEqual(p2["gold"], 6_000_000)
        self._advance(3600 - (25 * 60 + 17) - 1)
        self.assertIn("다음 +200만 G까지 1분", self.all_text(self.post("녹봉", uid2)))
        self.assertEqual(self.get_player(uid2)["gold"], 6_000_000)
        self._advance(1)
        self.assertIn("+200만 G (1시간분)", self.all_text(self.post("녹봉", uid2)))
        self.assertEqual(self.get_player(uid2)["gold"], 8_000_000)

    # ── 04: 20시간 경과 → 12시간 캡 +2,400만 G만 · stipend_at = now 리셋 · 즉시 재호출 중복 0 ──
    def test_v290_04_twelve_hour_cap_reset_and_no_double_claim(self):
        uid = "s290-cap"
        self._mk_legacy_player(uid, gold=0)
        self.post("녹봉", uid)  # 적립 시작
        self._advance(20 * 3600)  # 20시간 경과
        r = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r),
            "⏳ [녹봉 수령 완료!]\n"
            "• +2,400만 G (12시간분 · 최대) · 보유 2,400만 G\n"
            "• 시간당 +200만 G · 최대 12시간 (2,400만 G)\n"
            "• 새로 1시간 뒤부터 다시 수령 가능!",
        )
        self.assertEqual(self._labels(r), self.QR_LABELS)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 24_000_000, "12시간 캡 = +2,400만 G만 지급 (20시간분 4,000만 G 아님)")
        self.assertEqual(p["stipend_at"], self.now, "만충 수령 후 기준 시각 = now 리셋")
        # 즉시 재호출 → 중복 수령 0, 대기 안내
        r2 = self.post("녹봉", uid)
        self.assertEqual(
            self.all_text(r2),
            "⏳ [녹봉 — 적립 중]\n"
            "• 아직 1시간이 채워지지 않았습니다.\n"
            "• 다음 +200만 G까지 60분 (시간당 +200만 G · 최대 12시간)",
        )
        self.assertEqual(self.get_player(uid)["gold"], 24_000_000, "즉시 재호출 중복 수령 0")
        self.assertEqual(self.get_player(uid)["stipend_at"], self.now)
        # 리셋 뒤 정확히 1시간 → 새로 +200만 G 수령
        self._advance(3600)
        t3 = self.all_text(self.post("녹봉", uid))
        self.assertIn("• +200만 G (1시간분) · 보유 2,600만 G", t3)
        self.assertEqual(self.get_player(uid)["gold"], 26_000_000)
        # 경계값 단위 검증
        base = self.now
        st12 = samguk.stipend_status({"stipend_at": base}, base + 12 * 3600)
        self.assertEqual((st12["hours"], st12["gold"], st12["is_full"], st12["next_sec"], st12["uninitialized"]),
                         (12, 24_000_000, True, 0, False))
        st11 = samguk.stipend_status({"stipend_at": base}, base + 12 * 3600 - 1)
        self.assertEqual((st11["hours"], st11["gold"], st11["is_full"], st11["next_sec"]),
                         (11, 22_000_000, False, 1))
        st_neg = samguk.stipend_status({"stipend_at": base}, base - 100)  # 시계 역행도 음수 정산 없음
        self.assertEqual((st_neg["hours"], st_neg["gold"], st_neg["next_sec"], st_neg["uninitialized"]),
                         (0, 0, 3600, False))
        # 24시간 경과도 여전히 캡 2,400만 G (추가 지급 없음)
        st24 = samguk.stipend_status({"stipend_at": base}, base + 24 * 3600)
        self.assertEqual((st24["hours"], st24["gold"], st24["is_full"]), (12, 24_000_000, True))

    # ── 05: 별칭(녹봉수령·봉록·급료·녹봉확인 + 공백·슬래시) 동일 라우팅 ──
    def test_v290_05_aliases_route_identically(self):
        base_start = (
            "⏳ [녹봉 적립 시작]\n"
            "• 시간당 +200만 G 자동 적립 (최대 12시간 · 2,400만 G)\n"
            "• 첫 수령까지 60분 남음 · 생각날 때 '녹봉' 입력!"
        )
        base_collect = (
            "⏳ [녹봉 수령 완료!]\n"
            "• +400만 G (2시간분) · 보유 500만 G\n"
            "• 시간당 +200만 G · 최대 12시간 (2,400만 G)\n"
            "• 다음 +200만 G까지 60분"
        )
        base_now = self.now
        for i, alias in enumerate(("녹봉", "녹봉수령", "봉록", "급료", "녹봉확인", "녹봉 수령", " 녹봉 ", "/녹봉")):
            self.now = base_now
            samguk.now_ts = lambda: self.now
            uid = "s290-alias-%d" % i
            self._mk_legacy_player(uid, gold=1_000_000)
            r0 = self.post(alias, uid)
            self.assertEqual(self.all_text(r0), base_start, alias)
            self.assertEqual(self._labels(r0), self.QR_LABELS, alias)
            self.assertEqual(self.get_player(uid)["stipend_at"], base_now, alias)
            self._advance(2 * 3600)
            r1 = self.post(alias, uid)
            self.assertEqual(self.all_text(r1), base_collect, alias)
            self.assertEqual(self._labels(r1), self.QR_LABELS, alias)
            self.assertEqual(self.get_player(uid)["gold"], 5_000_000, alias)

    # ── 06: 기존 기능·데이터·마커 2종·튜토리얼(692/554자)·금지어 0건 100% 보존 ──
    def test_v290_06_existing_features_data_and_markers_preserved(self):
        # 버전 · /health · 마커 2종
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.post("내정보", "s290-keep")
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["status"], "ok")
        self.assertTrue(h["storage_ok"])
        self.assertEqual(h["stipend_per_hour"], 2_000_000)
        self.assertEqual(h["stipend_max_hours"], 12)
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertIn("royal_grant_entries_today", h)
        self.assertIn("royal_grant_last_settled_date", h)
        self.assertEqual(h["players"], 1)
        self.assertEqual(h["territories"], 15)
        db = self.load_save()
        self.assertEqual(db["duel_ranking_state"]["reset_version"], "2027-01-01-v1")
        self.assertEqual(db["duel_ranking_state"]["legacy_material_comp_version"], "2027-01-02-v1")
        # 📜 튜토리얼 — 은우님 원문 692/554자 그대로 (2말풍선 + 카드)
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual([len(b) for b in bubbles], [692, 554], "은우님 원문 글자 수 그대로")
        r_tut = self.post("튜토리얼", "s290-tut")
        outputs = r_tut["template"]["outputs"]
        self.assertEqual([list(o)[0] for o in outputs], ["basicCard", "simpleText", "simpleText"])
        self.assertEqual(outputs[1]["simpleText"]["text"], bubbles[0])
        self.assertEqual(outputs[2]["simpleText"]["text"], bubbles[1])
        # 내정보 · 출석(+천자 하사 자동 청원) · 국가업무 7종 · 천자 하사 · 폴백 그대로
        r_info = self.post("내정보", "s290-att")
        self.assertEqual(len(r_info["template"]["outputs"]), 1)
        self.assertIn("👤", self.all_text(r_info))
        att_before = self.get_player("s290-att")["gold"]
        r_att = self.post("출석", "s290-att")
        t_att = self.all_text(r_att)
        self.assertIn("📅 [일일 출석 — 군자금 하사]", t_att)
        self.assertIn("천자 하사 자동 청원", t_att)
        self.assertEqual(self.get_player("s290-att")["gold"],
                         att_before + samguk.attendance_reward(1)[2], "출석 보상 그대로")
        r_tasks = self.post("국가업무", "s290-att")
        t_tasks = self.all_text(r_tasks)
        checks = [ln for ln in t_tasks.split("\n") if ln.startswith("✅") or ln.startswith("⬜")]
        self.assertEqual(len(checks), 7, "국가업무 7종 그대로")
        for key in ("출석", "둔전", "모병", "명마 소환", "영지쟁탈", "천하비무 (유저 대결)", "연습 수련"):
            self.assertTrue(any(key in ln for ln in checks), key)
        self.assertIn("완료 1/7", t_tasks)
        r_rg = self.post("하사", "s290-att")
        self.assertIn("천자 하사", self.all_text(r_rg))
        self.assertIn("죽간", self.all_text(r_rg))
        self.assertNotIn("녹봉", t_tasks, "국가업무 7종에는 녹봉을 끼워 넣지 않는다")
        self.assertEqual(self.all_text(self.post("알수없는명령xyz", "s290-att")), samguk.FALLBACK_TEXT)
        # 기본 퀵리플라이 10개 그대로
        self.assertEqual([q["label"] for q in samguk.default_quick_replies()],
                         ["내정보", "검강화", "출석", "둔전", "군량", "모병", "명마", "영지쟁탈", "천하비무", "/지도"])
        # 🏆 주간 영지 정산 (2027-01-04 월요일 00:00 KST) 그대로
        self.now = self.ts(2027, 1, 3, 23, 50, 0)
        samguk.now_ts = lambda: self.now
        self.post("내정보", "s290-week")
        self.freeze_seal_reward()
        self.set_player("s290-week", territories={"형주": 2, "익주": 1}, gold=0)
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        samguk.now_ts = lambda: self.now
        r_wk = self.post("내정보", "s290-week")
        t_wk = self.all_text(r_wk)
        expected_wk = samguk.territory_weekly_rank_reward(1)
        p_wk = self.get_player("s290-week")
        self.assertEqual(p_wk["gold"], expected_wk["gold"], "[v2.10.0] 주간 영지 순위 1위 5억 G")
        self.assertEqual(p_wk["protect_tickets"], expected_wk["tickets"], "[v2.10.0] 주간 영지 순위 1위 파방 10장")
        self.assertEqual(p_wk["food"], expected_wk["food"], "[v2.10.0] 주간 영지 순위 1위 군량 250석")
        self.assertEqual(p_wk["territories"], {}, "월요일 00:00 영지 초기화 그대로")
        self.assertIn("주간 영지 순위 결산 (2026-W53)", t_wk)
        self.assertIn("파방 +10장", t_wk)
        # 🔇 금지어 0건 — 녹봉 응답 4종(시작·만충 수령·대기·부분 수령) + 튜토리얼·국가업무·하사
        self.now = self.ts(2027, 1, 2, 14, 0, 0)
        samguk.now_ts = lambda: self.now
        uid = "s290-words"
        self._mk_legacy_player(uid, gold=0)
        s_start = self.all_text(self.post("녹봉", uid))
        self._advance(20 * 3600)
        s_full = self.all_text(self.post("녹봉", uid))
        s_wait = self.all_text(self.post("녹봉", uid))
        self._advance(3 * 3600)
        s_part = self.all_text(self.post("녹봉", uid))
        self.assertTrue(s_start.startswith("⏳ [녹봉 적립 시작]"))
        self.assertTrue(s_full.startswith("⏳ [녹봉 수령 완료!]"))
        self.assertTrue(s_wait.startswith("⏳ [녹봉 — 적립 중]"))
        self.assertTrue(s_part.startswith("⏳ [녹봉 수령 완료!]"))
        self.assertIn("(3시간분)", s_part)
        for tx in (s_start, s_full, s_wait, s_part, self.all_text(r_tut), t_tasks, self.all_text(r_rg)):
            for bad in self.BANNED:
                self.assertNotIn(bad, tx, bad)


class TestV291ContestLimitAndWinGold(SamgukTestCase):
    """[v2.10.0] ⚔️ 영지쟁탈 하루 5회(기본 5 · 적토마 6 · +3돌 7) + 승리 상금 +2,000만 G(순익 +1,000만 G)
    · contest_daily_limit 자동 가산 · 6회차 차단 · 국가업무 0/5회 · 확률표 푸터 '하루 5회'
    · 승리 시 참전비 -1,000만 + 상금 +2,000만 = 순익 +1,000만 · 수비자 골드 차감 없음 · 패배 시 상금 0
    · /health contest_daily_limit · contest_win_gold 상수만 추가 · 기존 기능·DB·마커 2종 보존.
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)
        samguk.now_ts = lambda: self.now

    # ── 도우미 ──────────────────────────────────────────────────────────────
    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    def _equip(self, uid, name, lv=0):
        self.set_player(uid, horses={name: {"lv": lv}}, active_horse=name)

    def _seal_none(self):
        """옥새를 비플레이어 보유로 격리 — 영지쟁탈 승리 시 옥새 재배치·주간 결산 간섭 0."""
        def _mut(db):
            key = samguk.IMPERIAL_SEAL_KEY
            seal = db.get(key)
            if not isinstance(seal, dict):
                seal = {}
                db[key] = seal
            seal.update({"initialized": True, "holder_uid": "__none__", "territory": "",
                         "location_version": 1, "acquired_at": self.now, "last_moved_at": self.now,
                         "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2099-W01",
                         "history_count": 0, "discoveries": {}})
        self.edit_db(_mut)

    # ── 01: 하루 5회 한도 · 6회차 차단 · 적토마 6회 · +3돌 7회 · 국가업무 0/5회 · 확률표 문구 ──
    def test_v291_contest_limit_5(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.DAILY_CONTEST_LIMIT, 5)
        uid = "v291-att"
        self._new(uid, gold=100_000_000, troops=100, contest_date="", contest_count=0)
        self._new("v291-def", troops=10, territories={"형주": 5, "익주": 1})
        self._seal_none()
        # 기본 5회 — contest_daily_limit 자동 기본값
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 5)
        t_list = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("오늘 남은 쟁탈: 5/5회", t_list)
        self.assertIn("상금 2,000만 골드", t_list, "목록 승리 안내에 승리 상금 2,000만 G")
        self.assertIn("3국 점수 +20", t_list)
        # 5회 소진(패배 고정) — 매 회 참전비 1,000만 차감
        self.rng(0.999)
        for i in range(1, 6):
            t = self.all_text(self.post("영지쟁탈 형주", uid))
            self.assertIn("영지쟁탈 패배", t, i)
            self.assertEqual(self.get_player(uid)["contest_count"], i)
            self.assertEqual(self.get_player(uid)["gold"], 100_000_000 - i * 10_000_000)
        # 국가업무 표기 0/5회 (완료 ✅)
        t_tasks = self.all_text(self.post("국가업무", uid))
        self.assertIn("✅ 영지쟁탈 — 0/5회", t_tasks)
        # 6회차 차단 · 문구 '영지쟁탈 5회를 모두' · 골드 불변
        t6 = self.all_text(self.post("영지쟁탈 형주", uid))
        self.assertIn("영지쟁탈 5회를 모두 마치셨습니다", t6)
        self.assertNotIn("적토마", t6)
        self.assertEqual(self.get_player(uid)["gold"], 50_000_000, "6회차는 참전비 미차감")
        self.assertEqual(self.get_player(uid)["contest_count"], 5)
        # 확률표 푸터 문구 — 영지쟁탈 하루 5회
        t_rates = self.all_text(self.post("확률표", uid))
        self.assertIn("※ 영지쟁탈 하루 5회 / 출석 하루 1회 / 천하비무 하루 10회 / 둔전 하루 3회", t_rates)
        self.assertNotIn("영지쟁탈 하루 3회", t_rates)
        # 🐎 적토마 +0돌 → 6회(5회 사용 후 1/6회) · +3돌 → 7회(2/7회) · +5돌도 최대 +2회(7회)
        self._equip(uid, "적토마", 0)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 6)
        t6_list = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("오늘 남은 쟁탈: 1/6회", t6_list)
        self.assertIn("적토마: 영지쟁탈 +1회 (하루 6회)", t6_list)
        self._equip(uid, "적토마", 3)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 7)
        t7 = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("오늘 남은 쟁탈: 2/7회", t7)
        self.assertIn("적토마: 영지쟁탈 +2회 (하루 7회)", t7)
        self._equip(uid, "적토마", 5)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(uid)), 7, "최대 +2회")
        # /health 상수 2개만 추가 · 마커 2종 그대로
        h = self.client.get("/health").get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["contest_daily_limit"], 5)
        self.assertEqual(h["contest_win_gold"], 20_000_000)
        self.assertEqual(h["arena_reset_version"], "2027-01-01-v1")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertEqual(h["legacy_comp_version"], "2027-01-02-v1")
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertIn("royal_grant_entries_today", h)
        self.assertIn("royal_grant_last_settled_date", h)
        self.assertIn("stipend_per_hour", h)
        self.assertEqual(h["stipend_per_hour"], 2_000_000)
        self.assertEqual(h["stipend_max_hours"], 12)

    # ── 02: 승리 상금 +2,000만 G — 순익 +1,000만 · 수비자 골드 불변 · 패배 시 상금 0 · 한도와 동시 동작 ──
    def test_v291_contest_win_gold(self):
        self.assertEqual(samguk.CONTEST_WIN_GOLD, 20_000_000)
        self.assertEqual(samguk.CONTEST_ENTRY_COST, 10_000_000)
        uid, did = "v291-win", "v291-win-def"
        self._new(uid, gold=100_000_000, troops=500, enhance_level=10, week_score=0,
                  contest_date="", contest_count=0)
        self._new(did, gold=40_000_000, troops=10, enhance_level=0, territories={"형주": 5},
                  contest_date="", contest_count=0)
        self._seal_none()
        self.rng(0.0)  # 승리 고정
        t = self.all_text(self.post("영지쟁탈 형주", uid))
        self.assertIn("영지쟁탈 승리", t)
        self.assertIn("승리 상금 +2,000만 골드", t)
        self.assertIn("순익 +1,000만 골드", t)
        self.assertIn("보유 자금: 1억 1,000만 골드", t)
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 100_000_000 - samguk.CONTEST_ENTRY_COST + samguk.CONTEST_WIN_GOLD)
        self.assertEqual(p["gold"], 110_000_000, "참전비 -1,000만 + 상금 +2,000만 = 순익 +1,000만")
        d = self.get_player(did)
        self.assertEqual(d["gold"], 40_000_000, "수비자 골드는 차감하지 않는다")
        self.assertEqual(d["territories"], {}, "수비자 영지 이전")
        self.assertEqual(p["territories"].get("형주"), 5, "+Lv 유지")
        self.assertEqual(p["week_score"], 20)
        self.assertEqual(p["contest_count"], 1)
        self.assertEqual(self.load_save()["territory_shields"]["형주"], self.now + 3600, "1시간 보호 그대로")
        # 패배 시 상금 없음 — 참전비 1,000만만 차감
        did2 = "v291-win-def2"
        self._new(did2, gold=30_000_000, troops=10, territories={"익주": 1}, contest_date="", contest_count=0)
        self.rng(0.999)
        t_lose = self.all_text(self.post("영지쟁탈 익주", uid))
        self.assertIn("영지쟁탈 패배", t_lose)
        self.assertNotIn("승리 상금", t_lose)
        self.assertEqual(self.get_player(uid)["gold"], 100_000_000, "패배: 참전비 1,000만만 차감(상금 0)")
        self.assertEqual(self.get_player(did2)["gold"], 30_000_000, "수비자 골드 불변")

        # 5회 한도 + 상금 동시 동작 — 적토마 +3돌(하루 7회)로 7연승 후 8회차 차단
        self.now += 3600  # 위 형주 승리의 1시간 재쟁탈 보호 경과
        samguk.now_ts = lambda: self.now
        att, dfd = "v291-limit-win", "v291-limit-def"
        self._new(att, gold=50_000_000, troops=1000, enhance_level=10, week_score=0,
                  contest_date="", contest_count=0)
        self._equip(att, "적토마", 3)
        mats = ["남양", "강하", "장안", "북평", "여남", "낙양궁", "업성궁", "수춘"]
        self._new(dfd, gold=15_000_000, troops=0, enhance_level=0,
                  territories={name: 1 for name in mats}, contest_date="", contest_count=0)
        self.assertEqual(samguk.contest_daily_limit(self.get_player(att)), 7)
        self.rng(0.0)
        for i, name in enumerate(mats[:7], 1):
            tw = self.all_text(self.post("영지쟁탈 " + name, att))
            self.assertIn("영지쟁탈 승리", tw, name)
            self.assertIn("승리 상금 +2,000만 골드", tw, name)
            self.assertIn("순익 +1,000만 골드", tw, name)
            pa = self.get_player(att)
            self.assertEqual(pa["contest_count"], i, name)
            self.assertEqual(pa["gold"], 50_000_000 + i * 10_000_000, "승리마다 순익 +1,000만")
            self.assertEqual(pa["territories"].get(name), 1, name)
        # 8회차 — 하루 7회 모두 소진 차단 · 골드 불변 · 수비자 골드 불변
        g_before = self.get_player(att)["gold"]
        t8 = self.all_text(self.post("영지쟁탈 수춘", att))
        self.assertIn("영지쟁탈 7회를 모두 마치셨습니다", t8)
        self.assertIn("적토마 +2회 포함", t8)
        self.assertEqual(self.get_player(att)["gold"], g_before)
        self.assertEqual(self.get_player(att)["gold"], 120_000_000)
        self.assertEqual(self.get_player(dfd)["gold"], 15_000_000, "수비자 골드 7연승 내내 불변")
        t_tasks = self.all_text(self.post("국가업무", att))
        self.assertIn("✅ 영지쟁탈 — 0/7회", t_tasks)


# ══════════════════════════════════════════════════════════════════════════════
class TestV2100TerritoryBuffsAndSettlement(SamgukTestCase):
    """[v2.10.0] ⛰️🏘️🏰 영지 등급별 고유 버프 3종 · 🏆 주간 개인 순위 결산 · 🏴 주간 3국 세력 승리 보상 · 🚫 천하비무 보상 3종 OFF

    · ⛰️ 산 — 파방제작 군량 -10석/곳 (최대 3곳 -30석 → 최저 70석)
    · 🏘️ 일반영지 — 녹봉 시간당 +50만 G/곳 (최대 3곳 +150만 G → 시간당 350만 G, 12h 4,200만 G)
    · 🏰 궁 — 검강화 성공률 +3%p/곳 (최대 2곳 +6%p, 유지에서 차감, +0~+9강 파괴 0% 불변, 합계 100.0%)
    · 🏆 주간 개인 순위 결산 — 영지 수 → 병력 → 검 강화(티어→강화) → 이름 · 1위 5억+10+250 ~ 6위+ 3,000만+1
    · 🏴 주간 3국 세력 결산 — 점수 합 → 총 영지 → 총 전투력 → 위·촉·오 · 1위 2억+5+100 ~ 3위 3,000만+1 (week_score>0 전원)
    · 🚫 천하비무 보상 3종 OFF (시즌 순위 · 관직 승급 · 연습 수련/여포 파방) — Elo·관직·전투는 그대로
    """

    SAN5 = ["태항산", "무릉산", "검각산", "왕옥산", "회계산"]
    NORMAL5 = ["형주", "익주", "여남", "남양", "강하"]
    PALACE2 = ["낙양궁", "업성궁"]
    ARENA = "/%EC%A0%84%EC%9E%A5"

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)  # 2026-W53
        samguk.now_ts = lambda: self.now

    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    def _raw_player(self, name, **over):
        p = samguk.new_player(name, self.now)
        p.update({"gold": 0, "food": 0, "protect_tickets": 0, "troops": 100, "tier": 1,
                  "enhance_level": 0, "weapon": "청룡언월도", "territories": {}, "week_score": 0})
        p.update(over)
        return p

    # ── 01: ⛰️ 산 0/1/3/5곳 → 파방제작 군량 100/90/70/70석 실제 차감 & 문구 ─────────────
    def test_v2100_01_san_territory_craft_ticket_discount(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.TERRITORY_SAN_TICKET_DISCOUNT, 10)
        self.assertEqual(samguk.TERRITORY_SAN_TICKET_MAX_COUNT, 3)
        self.assertEqual(samguk.territory_rank_counts({"territories": {}}), {"산": 0, "일반영지": 0, "궁": 0})
        for n, expect_cost in ((0, 100), (1, 90), (3, 70), (5, 70)):
            uid = f"v2100-san-{n}"
            terr = {name: 1 for name in self.SAN5[:n]}
            p = self._new(uid, food=300, gold=0, protect_tickets=0, territories=terr)
            self.assertEqual(samguk.territory_rank_counts(p)["산"], n)
            self.assertEqual(samguk.effective_ticket_food_cost(p), expect_cost)
            # 군량 메뉴 — 동적 할인 표시
            t_menu = self.all_text(self.post("군량", uid))
            self.assertIn(f"3) 파방제작 — {expect_cost}석 → 파괴방지권 1장", t_menu)
            if expect_cost < 100:
                self.assertIn(f"(⛰️ 산 영지 할인 -{100 - expect_cost}석)", t_menu)
            else:
                self.assertNotIn("산 영지 할인", t_menu)
            # 실제 명령 — 차감·완료 문구
            t = self.all_text(self.post("파방제작", uid))
            after = self.get_player(uid)
            self.assertEqual(after["food"], 300 - expect_cost, f"산 {n}곳 → {expect_cost}석 차감")
            self.assertEqual(after["protect_tickets"], 1)
            self.assertIn(f"• 군량 {expect_cost}석을 풀어 파괴방지권 1장을 만들었습니다. (0 G)", t)
            if expect_cost < 100:
                self.assertIn(f"산 영지 할인 -{100 - expect_cost}석", t)
                self.assertIn(f"원가 100석 → {expect_cost}석", t)
            else:
                self.assertNotIn("산 영지 할인", t)
        # 부족 안내 — 산 1곳(90석) 보유·군량 85석 → 90석 필요 · 부족 5석 · 차감 0
        uid = "v2100-san-lack"
        self._new(uid, food=85, territories={"태항산": 1})
        t_lack = self.all_text(self.post("파방제작", uid))
        self.assertIn("90석이 필요합니다. (보유 85석)", t_lack)
        self.assertIn("부족 5석", t_lack)
        self.assertEqual(self.get_player(uid)["food"], 85)
        # 방지권 안내 — 파방제작 할인 + 주간 결산 안내 · 옛 '여포' 문구 0
        t_p = self.all_text(self.post("방지권", uid))
        self.assertIn("파방제작", t_p)
        self.assertIn("산 영지 할인 -10석", t_p)
        self.assertIn("주간 영지 순위 결산 보상", t_p)
        self.assertNotIn("여포", t_p)

    # ── 02: 🏘️ 일반영지 0/1/3/5곳 → 녹봉 시간당 200/250/350/350만 G · 12h 캡 4,200만 G · 잔여 초 보존 ──
    def test_v2100_02_normal_territory_stipend_bonus_and_cap(self):
        self.assertEqual(samguk.TERRITORY_NORMAL_STIPEND_BONUS, 500_000)
        self.assertEqual(samguk.TERRITORY_NORMAL_STIPEND_MAX_COUNT, 3)
        for n, per_hour in ((0, 2_000_000), (1, 2_500_000), (3, 3_500_000), (5, 3_500_000)):
            uid = f"v2100-st-{n}"
            terr = {name: 1 for name in self.NORMAL5[:n]}
            p = self._raw_player("녹봉테스트", territories=terr, stipend_at=self.now - (3 * 3600 + 123))
            self.assertEqual(samguk.territory_rank_counts(p)["일반영지"], n)
            self.assertEqual(samguk.effective_stipend_per_hour(p), per_hour)
            st = samguk.stipend_status(p, self.now)
            self.assertEqual(st["hours"], 3)
            self.assertEqual(st["gold"], 3 * per_hour)
            self.assertEqual(st["per_hour"], per_hour)
            # 실제 명령 — 3시간분 수령 · 잔여 123초 보존
            self._new(uid, gold=0, territories=terr, stipend_at=self.now - (3 * 3600 + 123))
            t = self.all_text(self.post("녹봉", uid))
            after = self.get_player(uid)
            self.assertEqual(after["gold"], 3 * per_hour, f"일반영지 {n}곳 → 시간당 {per_hour:,} G × 3시간")
            self.assertEqual(after["stipend_at"], self.now - 123, "1시간 미만 나머지 분·초 보존")
            bonus = per_hour - 2_000_000
            if bonus > 0:
                btxt = samguk._stipend_g_short(bonus)
                self.assertIn(f"(일반영지 +{btxt}/h 포함)", t)
            else:
                self.assertNotIn("일반영지", t)
            self.assertIn(f"시간당 +{samguk._stipend_g_short(per_hour)}", t)
        # 12시간 캡 — 일반영지 3곳: 시간당 350만 × 12 = 4,200만 G
        uid = "v2100-st-cap"
        self._new(uid, gold=0, territories={name: 1 for name in self.NORMAL5[:3]}, stipend_at=self.now - 20 * 3600)
        t_cap = self.all_text(self.post("녹봉", uid))
        p = self.get_player(uid)
        self.assertEqual(p["gold"], 42_000_000, "시간당 350만 × 12시간 = 4,200만 G")
        self.assertEqual(p["stipend_at"], self.now, "만충 수령 후 기준 시각 = now")
        self.assertIn("12시간분 · 최대", t_cap)
        self.assertIn("최대 12시간 (4,200만 G)", t_cap)
        self.assertIn("(일반영지 +150만 G/h 포함)", t_cap)
        # 5곳 보유해도 +150만/h 캡 유지 (이미 12h 테스트로 커버 — 추가로 직접 확인)
        p5 = self._raw_player("녹봉캡", territories={name: 1 for name in self.NORMAL5[:5]})
        self.assertEqual(samguk.effective_stipend_per_hour(p5), 3_500_000)

    # ── 03: 🏰 궁 0/1/2곳 → 검강화 성공률 +0/+3/+6%p · 합계 100.0% · +0~+9강 파괴 0% 불변 ────
    def test_v2100_03_palace_territory_enhance_bonus(self):
        self.assertEqual(samguk.TERRITORY_PALACE_ENHANCE_BONUS, 3.0)
        self.assertEqual(samguk.TERRITORY_PALACE_MAX_COUNT, 2)
        for n, expect_bonus, exp19 in ((0, 0.0, (5.0, 75.0, 20.0)),
                                       (1, 3.0, (8.0, 72.0, 20.0)),
                                       (2, 6.0, (11.0, 69.0, 20.0))):
            terr = {name: 1 for name in self.PALACE2[:n]}
            p = self._raw_player("궁테스트", territories=terr)
            self.assertEqual(samguk.territory_palace_enhance_bonus(p), expect_bonus)
            for lv in range(0, 20):
                s, k, d, ws, pb = samguk.effective_enhance_rates(p, lv)
                self.assertAlmostEqual(s + k + d, 100.0, places=6, msg=f"{n}궁 +{lv}강 합계 100.0")
                self.assertTrue(0.0 <= s <= 100.0 and 0.0 <= k <= 100.0 and 0.0 <= d <= 100.0)
                self.assertFalse(ws, "숫돌 없음")
                base_s, base_k, base_d = samguk.enhance_rates(lv)
                if lv <= 9:
                    self.assertEqual(d, 0.0, f"{n}궁 +{lv}강 파괴 0% 불변")
                if n == 0:
                    self.assertEqual((s, k, d), (base_s, base_k, base_d), f"궁 0곳 +{lv}강 원래 확률표 그대로")
                else:
                    self.assertAlmostEqual(s, base_s + min(expect_bonus, base_k) if lv > 0 else base_s, places=4)
            s19, k19, d19, _ws, pb19 = samguk.effective_enhance_rates(p, 19)
            self.assertEqual((s19, k19, d19), exp19)
            self.assertEqual(pb19, expect_bonus)
            # +0강은 성공 100% — 보너스 미적용(합계 유지)
            self.assertEqual(samguk.effective_enhance_rates(p, 0)[:3], (100.0, 0.0, 0.0))
            self.assertEqual(samguk.effective_enhance_rates(p, 0)[4], 0.0)
        # 실제 주사위 — 궁 1곳(+3%p): +19강 성공 5%→8% · rng 0.07(7%)는 성공
        uid = "v2100-pal-1"
        self._new(uid, gold=100_000_000, tier=1, enhance_level=19, protect_mode="off",
                  first_destroy_shield=True, protect_tickets=0, territories={"낙양궁": 1})
        self.rng(0.07)
        t = self.all_text(self.post("검강화", uid))
        self.assertIn("확률: 성공 8% / 유지 72% / 파괴 20% (궁 +3%p)", t)
        self.assertIn("+20강", t)
        self.assertEqual(self.get_player(uid)["enhance_level"], 20)
        # 궁 2곳(+6%p) · 파방강화 — 성공 5%→11% · rng 0.10(10%) < 11% 성공
        uid2 = "v2100-pal-2"
        self._new(uid2, gold=100_000_000, tier=1, enhance_level=19, protect_mode="off",
                  first_destroy_shield=True, protect_tickets=1, territories={"낙양궁": 1, "업성궁": 1})
        self.rng(0.10)
        t2 = self.all_text(self.post("파방강화", uid2))
        self.assertIn("확률: 성공 11% / 유지 69% / 파괴 20% (궁 +6%p)", t2)
        self.assertIn("+20강", t2)
        self.assertEqual(self.get_player(uid2)["enhance_level"], 20)
        # 궁 0곳 — 궁 표기 없음 · +19강 rng 0.07 은 유지 (성공 5% 밖)
        uid3 = "v2100-pal-0"
        self._new(uid3, gold=100_000_000, tier=1, enhance_level=19, protect_mode="off",
                  first_destroy_shield=True, protect_tickets=0, territories={})
        self.rng(0.07)
        t3 = self.all_text(self.post("검강화", uid3))
        self.assertIn("확률: 성공 5% / 유지 75% / 파괴 20%", t3)
        self.assertNotIn("궁 +", t3)
        self.assertIn("강화 유지", t3)
        self.assertEqual(self.get_player(uid3)["enhance_level"], 19)

    # ── 04: 🏆 주간 개인 순위 결산 — 동률(영지 7vs7 → 병력 / 병력 동률 → 티어→강화 / 이름) · 보상표 · 0곳 미지급 · 멱등 ──
    def test_v2100_04_weekly_personal_rank_tiebreakers_rewards_and_idempotent(self):
        now = self.ts(2027, 1, 4, 0, 0, 1)
        db = {
            "p1": self._raw_player("가군", territories={n: 1 for n in samguk.TERRITORY_NAMES[:7]}, troops=500),
            "p2": self._raw_player("나군", territories={n: 1 for n in samguk.TERRITORY_NAMES[7:14]}, troops=300, tier=2, enhance_level=20),
            "p3": self._raw_player("다군", territories={n: 1 for n in samguk.TERRITORY_NAMES[:5]}, troops=900),
            "p4": self._raw_player("라군", territories={n: 1 for n in samguk.TERRITORY_NAMES[5:10]}, troops=10),
            "p5": self._raw_player("마군", territories={"형주": 1, "익주": 1}, troops=50),
            "p6": self._raw_player("바군", territories={"수춘": 1}, troops=40),
            "p0": self._raw_player("사군", territories={}, troops=9999, tier=2, enhance_level=20),
        }
        self.assertTrue(samguk._settle_territory_weekly_if_needed(db, "2027-W01", now))
        # 1위 5억+10+250 / 2위 3억+7+150 / 3위 2억+5+100 / 4~5위 1억+3+50 / 6위+ 3,000만+1 (군량 없음) / 0곳 미지급
        expect = {"p1": (1, 500_000_000, 10, 250), "p2": (2, 300_000_000, 7, 150),
                  "p3": (3, 200_000_000, 5, 100), "p4": (4, 100_000_000, 3, 50),
                  "p5": (5, 100_000_000, 3, 50), "p6": (6, 30_000_000, 1, 0)}
        for uid, (rank, gold, tickets, food) in expect.items():
            p = db[uid]
            self.assertEqual(p["gold"], gold, uid + " 골드")
            self.assertEqual(p["protect_tickets"], tickets, uid + " 파방")
            self.assertEqual(p["food"], food, uid + " 군량")
            notes = p["territory_weekly_notices"]
            self.assertEqual(len(notes), 1, uid + " 알림 1회")
            self.assertIn(f"🏆 [주간 영지 순위 결산 (2026-W53)] {rank}위 (", notes[0])
            if food:
                self.assertIn(f"· 군량 +{food}석", notes[0])
            else:
                self.assertNotIn("군량", notes[0], "6위 이하 군량 0 — 문구 생략")
        self.assertEqual(db["p1"]["territory_weekly_notices"][0],
                         "🏆 [주간 영지 순위 결산 (2026-W53)] 1위 (영지 7곳·병력 500·1티어 +0강) → +500,000,000금 (5억 골드) · 파방 +10장 · 군량 +250석")
        self.assertEqual(db["p2"]["territory_weekly_notices"][0],
                         "🏆 [주간 영지 순위 결산 (2026-W53)] 2위 (영지 7곳·병력 300·2티어 +20강) → +300,000,000금 (3억 골드) · 파방 +7장 · 군량 +150석")
        self.assertEqual(db["p6"]["territory_weekly_notices"][0],
                         "🏆 [주간 영지 순위 결산 (2026-W53)] 6위 (영지 1곳·병력 40·1티어 +0강) → +30,000,000금 (3,000만 골드) · 파방 +1장")
        # 영지 0곳 — 미지급 · 알림 0
        self.assertEqual((db["p0"]["gold"], db["p0"]["protect_tickets"], db["p0"]["food"]), (0, 0, 0))
        self.assertEqual(db["p0"].get("territory_weekly_notices") or [], [])
        # 천하 속보 1줄
        feed = db[samguk.DUEL_RANKING_STATE_KEY]["feed"]
        self.assertIn("🏆 2026-W53 주간 영지 순위 결산 1위 가군 — 영지 7곳 · 병력 500 · 5억 G · 파방 10장 (총 6명)", feed[0]["text"])
        self.assertEqual(db[samguk.DUEL_RANKING_STATE_KEY]["territory_weekly_settled_week"], "2027-W01")
        # 멱등성 — 재호출 시 추가 지급 0
        snap = {k: (v["gold"], v["protect_tickets"], v["food"]) for k, v in db.items() if k in expect}
        self.assertFalse(samguk._settle_territory_weekly_if_needed(db, "2027-W01", now))
        for uid, vals in snap.items():
            self.assertEqual((db[uid]["gold"], db[uid]["protect_tickets"], db[uid]["food"]), vals)
            self.assertEqual(len(db[uid]["territory_weekly_notices"]), 1)

        # 2) 영지 수·병력 모두 동률 → 3순위 검 강화(티어 → 강화) → 4순위 이름 오름차순
        db2 = {
            "n4": self._raw_player("가가", territories={"형주": 1, "익주": 1, "여남": 1}, troops=100, tier=2, enhance_level=3),
            "n1": self._raw_player("가나", territories={"형주": 1, "익주": 1, "남양": 1}, troops=100, tier=2, enhance_level=3),
            "n2": self._raw_player("다라", territories={"형주": 1, "익주": 1, "강하": 1}, troops=100, tier=2, enhance_level=0),
            "n3": self._raw_player("마바", territories={"형주": 1, "익주": 1, "수춘": 1}, troops=100, tier=1, enhance_level=20),
        }
        self.assertTrue(samguk._settle_territory_weekly_if_needed(db2, "2027-W01", now))
        order_gold = {"n4": 500_000_000, "n1": 300_000_000, "n2": 200_000_000, "n3": 100_000_000}
        for uid, g in order_gold.items():
            self.assertEqual(db2[uid]["gold"], g, uid + " 순위 결정")
        self.assertIn("1위 (영지 3곳·병력 100·2티어 +3강)", db2["n4"]["territory_weekly_notices"][0])
        self.assertIn("2위 (영지 3곳·병력 100·2티어 +3강)", db2["n1"]["territory_weekly_notices"][0])
        self.assertIn("3위 (영지 3곳·병력 100·2티어 +0강)", db2["n2"]["territory_weekly_notices"][0])
        self.assertIn("4위 (영지 3곳·병력 100·1티어 +20강)", db2["n3"]["territory_weekly_notices"][0])

    # ── 05: 🏴 주간 3국 세력 보상 — 점수·동률(총 영지 → 총 전투력 → 고정 순서) · week_score>0 전원 · 개인 보상 중복 · 멱등 ──
    def test_v2100_05_weekly_faction_settlement_sorting_duplicate_and_idempotent(self):
        now = self.ts(2027, 1, 4, 0, 0, 1)
        # ① 점수 동률(위 100 == 촉 100) → 총 영지 수(위 1곳 > 촉 0곳) → 위 1위 · 촉 2위 · 오 3위
        db = {
            "w1": self._raw_player("위갑", faction="위(魏)", week_score=60, territories={"형주": 1}, troops=100),
            "w2": self._raw_player("위을", faction="위(魏)", week_score=40, territories={}, troops=100),
            "s1": self._raw_player("촉갑", faction="촉(蜀)", week_score=100, territories={}, troops=100),
            "o1": self._raw_player("오갑", faction="오(吳)", week_score=30, territories={"수춘": 1}, troops=100),
            "o0": self._raw_player("오을", faction="오(吳)", week_score=0, territories={"수춘": 1}, troops=100),
        }
        self.assertTrue(samguk._settle_faction_weekly_if_needed(db, "2027-W01", now))
        # 위 1위 → w1·w2 둘 다 지급 / 촉 2위 → s1 / 오 3위 → o1 · o0(week_score 0) 미지급
        for uid in ("w1", "w2"):
            self.assertEqual((db[uid]["gold"], db[uid]["protect_tickets"], db[uid]["food"]), (200_000_000, 5, 100), uid)
            self.assertIn("🏴 [주간 3국 결산 (2026-W53)] 위(魏) 1위! → +200,000,000금 (2억 골드) · 파방 +5장 · 군량 +100석",
                          db[uid]["territory_weekly_notices"][0])
        self.assertEqual((db["s1"]["gold"], db["s1"]["protect_tickets"], db["s1"]["food"]), (100_000_000, 2, 50))
        self.assertIn("촉(蜀) 2위! → +100,000,000금 (1억 골드) · 파방 +2장 · 군량 +50석", db["s1"]["territory_weekly_notices"][0])
        self.assertEqual((db["o1"]["gold"], db["o1"]["protect_tickets"], db["o1"]["food"]), (30_000_000, 1, 0))
        self.assertEqual(db["o1"]["territory_weekly_notices"][0],
                         "🏴 [주간 3국 결산 (2026-W53)] 오(吳) 3위! → +30,000,000금 (3,000만 골드) · 파방 +1장")
        self.assertEqual((db["o0"]["gold"], db["o0"]["protect_tickets"], db["o0"]["food"]), (0, 0, 0), "week_score 0 미지급")
        self.assertEqual(db["o0"].get("territory_weekly_notices") or [], [])
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        self.assertEqual(st["faction_weekly_settled_week"], "2027-W01")
        self.assertIn("🏴 2026-W53 주간 3국 결산 — 위(魏) 1위 (100점 · 수령 4명)", st["feed"][0]["text"])
        # 멱등성 — 재호출 시 추가 지급 0
        snap = {k: (v["gold"], v["protect_tickets"], v["food"]) for k, v in db.items() if k in ("w1", "w2", "s1", "o1", "o0")}
        self.assertFalse(samguk._settle_faction_weekly_if_needed(db, "2027-W01", now))
        for uid, vals in snap.items():
            self.assertEqual((db[uid]["gold"], db[uid]["protect_tickets"], db[uid]["food"]), vals)

        # ② 점수 동률 + 총 영지 동률(0) → 총 전투력(calc_power): 촉 2000 > 위 1000 → 촉 1위
        db2 = {
            "w": self._raw_player("위갑", faction="위(魏)", week_score=50, territories={}, troops=100),
            "s": self._raw_player("촉갑", faction="촉(蜀)", week_score=50, territories={}, troops=200),
        }
        self.assertTrue(samguk._settle_faction_weekly_if_needed(db2, "2027-W01", now))
        self.assertEqual(db2["s"]["gold"], 200_000_000, "촉 1위")
        self.assertEqual(db2["w"]["gold"], 100_000_000, "위 2위")
        self.assertIn("촉(蜀) 1위!", db2["s"]["territory_weekly_notices"][0])
        self.assertIn("위(魏) 2위!", db2["w"]["territory_weekly_notices"][0])

        # ③ 점수·영지·전투력 모두 동률 → 고정 순서(위 → 촉 → 오): 위 1위 · 촉 2위
        db3 = {
            "w": self._raw_player("위갑", faction="위(魏)", week_score=50, territories={}, troops=100),
            "s": self._raw_player("촉갑", faction="촉(蜀)", week_score=50, territories={}, troops=100),
        }
        self.assertTrue(samguk._settle_faction_weekly_if_needed(db3, "2027-W01", now))
        self.assertEqual(db3["w"]["gold"], 200_000_000, "고정 순서 위 1위")
        self.assertEqual(db3["s"]["gold"], 100_000_000, "촉 2위")
        self.assertIn("위(魏) 1위!", db3["w"]["territory_weekly_notices"][0])

        # ④ 아무도 참여하지 않은 주차(점수 합 0) → 지급 0 · 마커만 기록
        db4 = {
            "w": self._raw_player("위갑", faction="위(魏)", week_score=0, territories={"형주": 1}, troops=100),
            "s": self._raw_player("촉갑", faction="촉(蜀)", week_score=0, territories={"익주": 1}, troops=100),
        }
        self.assertTrue(samguk._settle_faction_weekly_if_needed(db4, "2027-W01", now))
        self.assertEqual((db4["w"]["gold"], db4["w"]["protect_tickets"], db4["w"]["food"]), (0, 0, 0))
        self.assertEqual((db4["s"]["gold"], db4["s"]["protect_tickets"], db4["s"]["food"]), (0, 0, 0))
        self.assertEqual(db4[samguk.DUEL_RANKING_STATE_KEY]["faction_weekly_settled_week"], "2027-W01")
        self.assertEqual(db4[samguk.DUEL_RANKING_STATE_KEY]["feed"], [], "참여 0 주차는 속보 없음")

        # ⑤ 개인 순위 보상과 중복 수령 — 세력 1위 + 개인 1위 둘 다 지급
        db5 = {"z": self._raw_player("중복수령", faction="위(魏)", week_score=10, territories={"형주": 1},
                                     troops=500, tier=2, enhance_level=20)}
        self.assertTrue(samguk._settle_faction_weekly_if_needed(db5, "2027-W01", now))
        self.assertTrue(samguk._settle_territory_weekly_if_needed(db5, "2027-W01", now))
        z = db5["z"]
        self.assertEqual(z["gold"], 200_000_000 + 500_000_000, "세력 1위 2억 + 개인 1위 5억 중복 수령")
        self.assertEqual(z["protect_tickets"], 5 + 10)
        self.assertEqual(z["food"], 100 + 250)
        self.assertEqual(len(z["territory_weekly_notices"]), 2, "알림 2줄(3국 + 개인 순위)")
        self.assertTrue(z["territory_weekly_notices"][0].startswith("🏴 [주간 3국 결산 (2026-W53)]"))
        self.assertTrue(z["territory_weekly_notices"][1].startswith("🏆 [주간 영지 순위 결산 (2026-W53)]"))

    # ── 06: refresh_weeks 실제 전환(2026-W53 → 2027-W01) — 옥새 비밀 보상 + 3국 + 개인 결산 → week_score=0 · territories={} ──
    def test_v2100_06_refresh_weeks_full_transition_seal_faction_personal_before_reset(self):
        self.now = self.ts(2027, 1, 3, 23, 50, 0)  # 2026-W53 일요일 밤
        samguk.now_ts = lambda: self.now
        a, b = "v2100-tr-a", "v2100-tr-b"
        self.post("내정보", a)
        self.post("내정보", b)
        self.set_player(a, faction="촉(蜀)", gold=0, food=0, protect_tickets=0, troops=500,
                        territories={"형주": 1, "익주": 1, "낙양궁": 1}, week_score=30, week_key="2026-W53",
                        territory_week_key="2026-W53")
        self.set_player(b, faction="위(魏)", gold=0, food=0, protect_tickets=0, troops=100,
                        territories={"수춘": 1}, week_score=10, week_key="2026-W53",
                        territory_week_key="2026-W53")
        def _mut(db):
            db[samguk.IMPERIAL_SEAL_KEY] = {
                "initialized": True, "holder_uid": a, "territory": "형주",
                "location_version": 1, "acquired_at": self.now, "last_moved_at": self.now,
                "fatigue_defenses": 0, "shield_until": 0, "last_reward_week": "2026-W53",
                "history_count": 0, "discoveries": {},
            }
        self.edit_db(_mut)
        # 일요일 밤까지는 정산 없음
        self.post("내정보", b)
        self.assertEqual(self.get_player(a)["gold"], 0)
        self.assertEqual(self.get_player(a)["territories"], {"형주": 1, "익주": 1, "낙양궁": 1})
        # 2027-01-04 00:00:01 → 주차 전환: 초기화 직전 옥새 결산 + 3국 결산 + 개인 순위 결산 → 그 뒤 week_score=0 · territories={}
        self.now = self.ts(2027, 1, 4, 0, 0, 1)
        samguk.now_ts = lambda: self.now
        r_trig = self.post("내정보", b)  # b 요청만으로 전역 정산 (b의 알림도 이 응답에서 소비)
        db = self.load_save()
        pa, pb = db[a], db[b]
        # 3국: 촉 30점 > 위 10점 → 촉 1위(2억+5+100) / 위 2위(1억+2+50)
        # 개인: a 영지 3곳 1위(5억+10+250) / b 영지 1곳 2위(3억+7+150)
        # 옥새: a +3억 + 파방 10장 (비밀 결산 그대로 보존)
        self.assertEqual(pa["gold"], 200_000_000 + 500_000_000 + 300_000_000)
        self.assertEqual(pa["protect_tickets"], 5 + 10 + 10)
        self.assertEqual(pa["food"], 100 + 250)
        self.assertEqual(pb["gold"], 100_000_000 + 300_000_000)
        self.assertEqual(pb["protect_tickets"], 2 + 7)
        self.assertEqual(pb["food"], 50 + 150)
        self.assertIs(pa["seal_reward_notice"], True, "옥새 비밀 주간 결산 보존")
        self.assertEqual(pa["week_score"], 0)
        self.assertEqual(pb["week_score"], 0)
        self.assertEqual(pa["territories"], {})
        self.assertEqual(pb["territories"], {})
        self.assertEqual(pa["week_key"], "2027-W01")
        self.assertEqual(pa["territory_week_key"], "2027-W01")
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        self.assertEqual(st["territory_weekly_settled_week"], "2027-W01")
        self.assertEqual(st["faction_weekly_settled_week"], "2027-W01")
        self.assertEqual(db[samguk.IMPERIAL_SEAL_KEY]["last_reward_week"], "2027-W01")
        self.assertEqual(st["reset_version"], "2027-01-01-v1")
        self.assertEqual(st["legacy_material_comp_version"], "2027-01-02-v1")
        # a의 다음 명령 때 알림 3종이 한 번에 — 옥새 문구 첫 줄 그대로
        ta = self.all_text(self.post("내정보", a))
        self.assertIn("👑 옥새를 지켜내어 파괴방지권 10장 + 3억 골드가 지급되었습니다.", ta)
        self.assertIn("🏴 [주간 3국 결산 (2026-W53)] 촉(蜀) 1위! → +200,000,000금 (2억 골드) · 파방 +5장 · 군량 +100석", ta)
        self.assertIn("🏆 [주간 영지 순위 결산 (2026-W53)] 1위 (영지 3곳·병력 500·1티어 +0강) → +500,000,000금 (5억 골드) · 파방 +10장 · 군량 +250석", ta)
        tb = self.all_text(r_trig)
        self.assertIn("🏴 [주간 3국 결산 (2026-W53)] 위(魏) 2위! → +100,000,000금 (1억 골드) · 파방 +2장 · 군량 +50석", tb)
        self.assertIn("🏆 [주간 영지 순위 결산 (2026-W53)] 2위 (영지 1곳·병력 100·1티어 +0강)", tb)
        self.assertNotIn("옥새", tb, "남에게는 옥새 미노출")
        # 같은 주차 재요청·직접 호출은 아무 변화 없음 (멱등)
        snap_a = (pa["gold"], pa["protect_tickets"], pa["food"])
        self.assertFalse(samguk.refresh_weeks(samguk.load_db(), self.now))
        self.assertFalse(samguk._settle_faction_weekly_if_needed(samguk.load_db(), "2027-W01", self.now))
        self.assertFalse(samguk._settle_territory_weekly_if_needed(samguk.load_db(), "2027-W01", self.now))
        self.post("내정보", a)
        pa2 = self.get_player(a)
        self.assertEqual((pa2["gold"], pa2["protect_tickets"], pa2["food"]), snap_a)

    # ── 07: 🚫 천하비무 보상 3종 OFF — 시즌·승급·연습(여포 포함) 0 · Elo/관직/대결 정상 ──
    def test_v2100_07_duel_rewards_off_all_three_ui_and_battle_working(self):
        self.assertIs(samguk.DUEL_REWARDS_ENABLED, False)
        self.assertEqual(samguk.DUEL_NO_REWARD_TEXT, "보상 없음 (업데이트 준비 중)")
        for rw in samguk.DUEL_RANK_REWARD_TABLE:
            self.assertEqual((rw["tickets"], rw["gold"], rw["food"]), (0, 0, 0))
        for t in samguk.DUEL_RANK_TIERS:
            self.assertEqual((t["tickets"], t["gold"], t["food"]), (0, 0, 0))
            self.assertEqual(samguk.duel_tier_reward_text(t), "")
        # ① 3주 시즌 순위 보상 OFF — 지급 0 · 보상 알림 0 · Elo/관직/롤오버/마커 정상
        s1 = self._raw_player("시즌일위", faction="위(魏)", duel_rating=1900, duel_peak_rating=1900,
                              duel_season_score=1900, duel_season_plays=6, gold=111, food=22, protect_tickets=3)
        s1.update({"duel_season_key": "S1", "duel_claimed_ranks": ["gyowi"], "duel_upsets": 2,
                   "general_duel_stats": {"관우": {"wins": 1, "losses": 0, "rating": 1016, "streak": 1, "best_streak": 1, "upsets": 0}}})
        db = {"s1": s1, samguk.DUEL_RANKING_STATE_KEY: {
            "last_settled_season": "S1", "last_results": [], "reset_version": samguk.ARENA_RESET_VERSION}}
        now2 = self.ts(2027, 1, 18, 0, 0, 0)
        self.assertTrue(samguk._settle_duel_season(db, now2))
        self.assertEqual((s1["gold"], s1["food"], s1["protect_tickets"]), (111, 22, 3), "시즌 순위 보상 0")
        self.assertEqual(s1.get("duel_reward_notices") or [], [], "시즌 보상 알림 0")
        st = db[samguk.DUEL_RANKING_STATE_KEY]
        self.assertEqual(st["last_results"][0]["rank"], 1)
        self.assertEqual(st["last_results"][0]["reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertEqual(st["reset_version"], samguk.ARENA_RESET_VERSION)
        self.assertEqual(st["last_settled_season"], "S2")
        self.assertEqual(s1["duel_rating"], 1000, "Elo 롤오버 정상")
        self.assertEqual(s1["duel_season_key"], "S2")
        self.assertEqual(s1["duel_claimed_ranks"], [])
        # ② 관직 승급 즉시 보상 OFF — 지급 0 · 승급 기록·관직 이름·Elo 정상
        p = self._raw_player("승급자", gold=500, food=10, protect_tickets=1, duel_rating=1149, duel_season_plays=1)
        ctx = {"opp_rating": 1149, "opp_grade": "무명", "opp_general_key": "무명 도객", "opp_general_rating": 1000}
        res = samguk._duel_apply_ranked_result(p, ctx, True, self.now)
        self.assertEqual(p["duel_rating"], 1167)
        self.assertEqual(res["after"], 1167)
        self.assertEqual(samguk.duel_tier_for_rating(p["duel_rating"])["title"], "중랑장")
        self.assertEqual(res["tier"]["title"], "중랑장")
        self.assertEqual((p["gold"], p["food"], p["protect_tickets"]), (500, 10, 1), "관직 승급 보상 0")
        self.assertTrue(res["promoted"])
        self.assertEqual([x["title"] for x in res["promotions"]], ["향용", "교위", "중랑장"])
        for pr in res["promotions"]:
            self.assertEqual(pr["reward_text"], "보상 없음 (업데이트 준비 중)")
            self.assertEqual((pr["tickets"], pr["gold"], pr["food"]), (0, 0, 0))
        # ③ 연습 수련(여포 포함) 골드·군량·파방 0 · duel_boss_tickets_today 증가 0 · Elo/관직 정상
        uid = "v2100-ai"
        self._new(uid, gold=0, food=50, protect_tickets=0, duel_rating=1200, duel_season_plays=2, duel_wins=1)
        self.set_player(uid, generals={"여포": {"stars": 0, "level": 5, "xp": 0}}, active_general="여포")
        for tier in ("초급", "중급", "상급", "여포"):
            self.set_player(uid, duel_session=None, duel_ai_daily_date=samguk.kst_date_str(self.now),
                            duel_ai_daily_count=0, duel_boss_ticket_date="", duel_boss_tickets_today=0)
            with samguk.DB_LOCK:
                db_l = samguk.load_db()
                pp = db_l[uid]
                samguk.normalize_player(pp, self.now)
                ok, _ = samguk.start_duel(db_l, pp, uid, self.now, tier_key=tier)
                self.assertTrue(ok, tier)
                sess = pp["duel_session"]
                sess["enemy_hp"] = 1
                sess["enemy_intent"] = "방비"
                sess["enemy_stats"]["atk"] = 1
                sess["enemy_stats"]["def"] = 1
                sess["enemy_stats"]["enhance"] = 0
                sess["enemy_stats"]["weapon_skill"] = {}
                samguk.save_db(db_l)
            self.rng(0.5)
            before = self.get_player(uid)
            with samguk.DB_LOCK:
                db_l = samguk.load_db()
                pp = db_l[uid]
                samguk.normalize_player(pp, self.now)
                ok, ev = samguk.duel_round(pp, "강격", self.now)
                samguk.save_db(db_l)
            self.assertTrue(ok and ev["finished"] and ev["result"] == "win", tier)
            self.assertEqual(ev["reward"]["gold"], 0, tier + " 골드 0")
            self.assertEqual(ev["reward"].get("food", 0), 0, tier + " 군량 0")
            self.assertEqual(ev["reward"]["tickets"], 0, tier + " 파방 0")
            self.assertEqual(ev["reward"]["ticket_note"], "", tier + " 파방 안내 0")
            after = self.get_player(uid)
            self.assertEqual((after["gold"], after["food"], after["protect_tickets"]),
                             (before["gold"], before["food"], before["protect_tickets"]), tier + " 보상 0")
            self.assertEqual(after["duel_boss_tickets_today"], 0, tier + " 여포 파방 카운터 0")
            self.assertEqual(after["duel_rating"], before["duel_rating"], tier + " Elo 변동 없음")
            self.assertEqual(after["duel_rating"], 1200, "관직 Elo 그대로")
            self.assertEqual(after["duel_ai_daily_count"], before["duel_ai_daily_count"], "연습 수련 횟수만 소모(대결 시작 시 +1)")
        # ④ UI — 카톡 허브·랭킹·방지권·/전장
        t_hub = self.all_text(self.post("천하비무", uid))
        self.assertIn("보상 없음 (업데이트 준비 중)", t_hub)
        self.assertNotIn("파방(첫 승)", t_hub)
        self.assertNotIn("하루 최대 3장", t_hub)
        t_rank = self.all_text(self.post("천하비무 랭킹", uid))
        self.assertIn("보상 없음 (업데이트 준비 중)", t_rank)
        for old in ("파괴방지권 5장", "파괴방지권 25장", "15억", "1,500만", "출전 3회 이상", "파괴방지권 10장"):
            self.assertNotIn(old, t_rank, old)
        t_ticket = self.all_text(self.post("방지권", uid))
        self.assertNotIn("여포", t_ticket)
        self.post("군령 pw-2100", uid)
        c = samguk.app.test_client()
        r = c.post(self.ARENA + "/login", data={"name": self.get_player(uid)["name"], "password": "pw-2100"},
                   headers=BASE_HEADERS)
        self.assertEqual(r.status_code, 302)
        stt = c.get(self.ARENA + "/state", headers=BASE_HEADERS).get_json()["state"]
        self.assertIs(stt["duel_rewards_enabled"], False)
        self.assertEqual(stt["leaderboard"]["rows"][0]["reward_text"], "보상 없음 (업데이트 준비 중)")
        self.assertIs(stt["leaderboard"]["rewards_enabled"], False)
        for row in stt["leaderboard"]["rewards"]:
            self.assertEqual((row["tickets"], row["gold"], row["food"]), (0, 0, 0))
        for tt in stt["leaderboard"]["tiers"]:
            self.assertEqual(tt["reward_text"], "보상 없음 (업데이트 준비 중)")
        page = c.get(self.ARENA, headers=BASE_HEADERS).get_data(as_text=True)
        self.assertIn("보상 없음 (업데이트 준비 중)", page)
        self.assertIn("duel_rewards_enabled === false", page)
        self.assertIn("삼국의 서막 v2.10.1", page)

    # ── 08: 보존 검증 — 튜토리얼 692/554 · 내정보 · 출석+천자 하사 · 영지쟁탈 5회/+2,000만 · FALLBACK · 마커 2종 · 금지어 0 ──
    def test_v2100_08_preservation_tutorial_info_attendance_contest_fallback_markers_and_words(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        self.assertEqual(samguk.FALLBACK_TEXT, "주군, 정해지지 않은 군령입니다.")
        bubbles = samguk.build_tutorial_bubbles()
        self.assertEqual([len(b) for b in bubbles], [692, 554], "튜토리얼 원문 692/554자")
        self.assertEqual(samguk.DAILY_CONTEST_LIMIT, 5)
        self.assertEqual(samguk.CONTEST_WIN_GOLD, 20_000_000)
        self.assertEqual(samguk.ARENA_RESET_VERSION, "2027-01-01-v1")
        self.assertEqual(samguk.LEGACY_MATERIAL_COMP_VERSION, "2027-01-02-v1")
        self.assertEqual(samguk.TERRITORY_RESET_START_WEEK, "2027-W01")
        # 내정보 — 현재 정보만 (비용·확률·판매가 안내 없음)
        uid = "v2100-keep"
        self._new(uid, gold=123, food=45, troops=67, territories={"형주": 1})
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["territory_reset_start_week"], "2027-W01")
        self.assertTrue(h["arena_reset_marker_ok"])
        self.assertTrue(h["legacy_comp_marker_ok"])
        self.assertEqual(h["stipend_per_hour"], 2_000_000)
        self.assertEqual(h["stipend_max_hours"], 12)
        self.assertEqual(h["contest_daily_limit"], 5)
        self.assertEqual(h["contest_win_gold"], 20_000_000)
        t_info = self.all_text(self.post("내정보", uid))
        self.assertIn("👤", t_info)
        self.assertIn("🗡️", t_info)
        self.assertIn("💰 골드", t_info)
        self.assertIn("🏰 영지 1곳", t_info)
        for bad in ("다음 강화", "확률", "판매가", "골드 할인"):
            self.assertNotIn(bad, t_info)
        # 출석 + 천자 하사 자동 청원 · 영지 세금 문구 보존
        self.set_player(uid, gold=0, attendance_last_date="", attendance_streak=0)
        t_att = self.all_text(self.post("출석", uid))
        self.assertIn("📅 [일일 출석 — 군자금 하사]", t_att)
        self.assertIn("천자 하사 자동 청원", t_att)
        self.assertIn("영지 세금", t_att)
        # 폴백 한 줄
        self.assertEqual(self.all_text(self.post("알수없는명령xyz", uid)), samguk.FALLBACK_TEXT)
        # 영지쟁탈 하루 5회 · 승리 상금 안내 그대로
        t_contest = self.all_text(self.post("영지쟁탈", uid))
        self.assertIn("5/5회", t_contest)
        self.assertIn("상금 2,000만 골드", t_contest)
        # 금지어 0건 — 주요 응답 전수(튜토리얼·국가업무·천하비무·천하비무 랭킹·군량·방지권·녹봉·랭킹·기록·건강)
        self.post("군령 pw-2100b", uid)
        texts = [t_att, t_info, t_contest,
                 self.all_text(self.post("국가업무", uid)), self.all_text(self.post("튜토리얼", uid)),
                 self.all_text(self.post("천하비무", uid)), self.all_text(self.post("천하비무 랭킹", uid)),
                 self.all_text(self.post("군량", uid)), self.all_text(self.post("방지권", uid)),
                 self.all_text(self.post("녹봉", uid)), self.all_text(self.post("랭킹", uid)),
                 self.all_text(self.post("기록", uid)), json.dumps(h, ensure_ascii=False)]
        joined = "\n".join(texts)
        for bad in ("복권", "천하복권", "제비", "추첨", "옥새"):
            self.assertNotIn(bad, joined, bad)


class TestV2101SellPriceDouble(SamgukTestCase):
    """[v2.10.1] 🔥 검판매가 전체 2배 — 1T +20강 4억 · 2T +20강 10억 · 영지+강동 적마 합연산 유지.

    · SELL_PRICES 전체 ×2 (1강 60만 … 19강 9,000만 · 20강 4억) · TIER2_SELL_MULT ×2.5 유지 → 2티어 20강 10억
    · 사용자 노출 문구: '검판매'로 4억 / 10억 · 확률표 푸터 '19강 9,000만 → 20강 4억'
    · 풀버프(영지 10곳 +20% + 강동 적마 +5돌 +18% = +38%) → 1T +20강 5억 5,200만 · 2T +20강 13억 8,000만
    """

    def setUp(self):
        super().setUp()
        self.now = self.ts(2027, 1, 2, 12, 0, 0)  # 2026-W53
        samguk.now_ts = lambda: self.now

    def _new(self, uid, **over):
        self.post("내정보", uid)
        if over:
            self.set_player(uid, **over)
        return self.get_player(uid)

    # ── 01: SELL_PRICES 전체 ×2 · 1T/2T +20강 · _cmd_enhance +20강 카드 문구 '4억' ──
    def test_v2101_01_sell_prices_doubled_and_enhance_card_text(self):
        self.assertEqual(samguk.APP_VERSION, "2.10.1")
        h = self.client.get("/health", headers=BASE_HEADERS).get_json()
        self.assertEqual(h["version"], "2.10.1")
        self.assertEqual(h["sell_price_t1_max"], 400_000_000, "/health sell_price_t1_max = 4억")
        self.assertEqual(samguk.SELL_PRICES, {
            0: 0,
            1: 600_000, 2: 1_200_000, 3: 2_000_000, 4: 3_000_000, 5: 4_400_000,
            6: 6_000_000, 7: 8_000_000, 8: 10_400_000, 9: 13_200_000, 10: 16_400_000,
            11: 20_000_000, 12: 24_000_000, 13: 29_000_000, 14: 35_000_000, 15: 42_000_000,
            16: 50_000_000, 17: 60_000_000, 18: 72_000_000, 19: 90_000_000, 20: 400_000_000,
        }, "SELL_PRICES 전체 2배")
        self.assertEqual(samguk.sell_price(1, 0), 0)
        self.assertEqual(samguk.sell_price(1, 10), 16_400_000, "1T +10강 1,640만")
        self.assertEqual(samguk.sell_price(1, 19), 90_000_000, "1T +19강 9,000만")
        self.assertEqual(samguk.sell_price(1, 20), 400_000_000, "1T +20강 4억")
        self.assertEqual(samguk.sell_price(2, 20), 1_000_000_000, "2T +20강 10억 (×2.5 유지)")
        self.assertEqual(samguk.TIER2_SELL_MULT, 2.5)

        # _cmd_enhance 1티어 +20강 안내 카드 — '검판매'로 4억 골드
        uid = "v2101-enh1"
        self._new(uid, tier=1, enhance_level=20, weapon="청룡언월도", gold=0)
        t = self.all_text(self.post("검강화", uid))
        self.assertIn("'검판매'로 4억 골드를 챙기시거나", t)
        self.assertNotIn("2억", t)

        # _cmd_enhance 2티어 +20강 달성 문구 — '검판매'로 10억 골드 (직접 +19→+20 성공)
        uid2 = "v2101-enh2"
        self._new(uid2, tier=2, enhance_level=19, weapon="청룡신월도", gold=100_000_000)
        self.rng(0.049)
        t2 = self.all_text(self.post("검강화", uid2))
        self.assertEqual(self.get_player(uid2)["enhance_level"], 20)
        self.assertIn("'검판매'로 10억 골드를 받으실 수도 있습니다", t2)
        # 2티어 +20강 상태에서 검강화 → 환생 대기 카드
        t2b = self.all_text(self.post("검강화", uid2))
        self.assertIn("환생", t2b)

        # _cmd_promote 거절 문구 — '검판매'(4억 골드)
        uid3 = "v2101-prom"
        self._new(uid3, tier=1, enhance_level=5, gold=0)
        t3 = self.all_text(self.post("진급", uid3))
        self.assertIn("'검판매'(4억 골드)", t3)

        # 확률표 푸터 — 19강 9,000만 → 20강 4억
        uid4 = "v2101-rates"
        self._new(uid4)
        t4 = self.all_text(self.post("확률표", uid4))
        self.assertIn("19강 9,000만 → 20강 4억 골드", t4)
        self.assertNotIn("19강 4,500만", t4)

    # ── 02: 풀버프(+38%) 실제 '검판매' 수령 — 1T 5억 5,200만 · 2T 13억 8,000만 ──
    def test_v2101_02_full_buff_sell_payout_tier1_and_tier2(self):
        full_terr = {n: 1 for n in samguk.TERRITORY_NAMES[:10]}
        # 1티어 +20강: 4억 × 1.38 = 5억 5,200만
        u1 = "v2101-full-t1"
        self._new(u1, gold=0, tier=1, weapon="청룡언월도", enhance_level=20,
                  territories=full_terr, horses={"강동 적마": {"lv": 5}}, active_horse="강동 적마")
        r1 = self.all_text(self.post("검판매", u1))
        p1 = self.get_player(u1)
        self.assertEqual(p1["gold"], 552_000_000, "1T +20강 풀버프 = 5억 5,200만 G")
        self.assertEqual((p1["tier"], p1["enhance_level"]), (1, 0), "판매 후 1티어 +0강 새 검")
        self.assertIn("5억 5,200만", r1)
        self.assertIn("합산 +38%", r1)

        # 2티어 +20강: 10억 × 1.38 = 13억 8,000만
        u2 = "v2101-full-t2"
        self._new(u2, gold=0, tier=2, weapon="청룡신월도", enhance_level=20,
                  territories=full_terr, horses={"강동 적마": {"lv": 5}}, active_horse="강동 적마")
        r2 = self.all_text(self.post("검판매", u2))
        p2 = self.get_player(u2)
        self.assertEqual(p2["gold"], 1_380_000_000, "2T +20강 풀버프 = 13억 8,000만 G")
        self.assertEqual((p2["tier"], p2["enhance_level"]), (1, 0), "판매 후 1티어 +0강")
        self.assertIn("13억 8,000만", r2)
        self.assertIn("합산 +38%", r2)

        # 버프 없는 기본 판매 — 1T +20강 4억 그대로
        u3 = "v2101-plain-t1"
        self._new(u3, gold=0, tier=1, weapon="청룡언월도", enhance_level=20, territories={})
        r3 = self.all_text(self.post("검판매", u3))
        self.assertEqual(self.get_player(u3)["gold"], 400_000_000, "1T +20강 기본 4억 G")
        self.assertIn("4억", r3)
