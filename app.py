import json
import os
import random
from flask import Flask, jsonify, request

app = Flask(__name__)
STATE_FILE = "game_state.json"

SUPPLY_ROUTES = [
    ("서량", "한중"), ("한중", "장안궁"), ("한중", "검각산"), ("검각산", "익주"),
    ("익주", "남만산"), ("장안궁", "낙양궁"), ("낙양궁", "태행산"), ("낙양궁", "허창"),
    ("허창", "양양"), ("양양", "형주"), ("형주", "강릉"), ("형주", "여강"),
    ("강릉", "여강"), ("여강", "건업"), ("여강", "회계"), ("회계", "건업"),
]

TIER1_SELL = [
    0, 20, 45, 75, 110, 150, 200, 270, 360, 470,
    600, 780, 1000, 1250, 1500, 1800, 2300, 2900, 3600, 4500, 20000
]
TIER2_SELL = [
    0, 60, 130, 220, 330, 460, 620, 820, 1080, 1400,
    1800, 2300, 2900, 3600, 4400, 5400, 6700, 8200, 10000, 12000, 50000
]

UPGRADE_RATES = {
    0: (80, 20, 0), 1: (76, 24, 0), 2: (72, 28, 0), 3: (68, 32, 0), 4: (64, 36, 0),
    5: (60, 40, 0), 6: (56, 44, 0), 7: (52, 48, 0), 8: (48, 48, 4), 9: (44, 50, 6),
    10: (40, 52, 8), 11: (36, 54, 10), 12: (32, 56, 12), 13: (29, 57, 14), 14: (26, 58, 16),
    15: (22, 62, 16), 16: (17, 65, 18), 17: (12, 68, 20), 18: (8, 72, 20), 19: (5, 75, 20),
}

INIT_TERRITORIES = {
    "서량": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "한중": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "검각산": {"type": "산", "min_troops": 20, "cost": 1000, "owner": None, "level": 1},
    "익주": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "남만산": {"type": "산", "min_troops": 20, "cost": 1000, "owner": None, "level": 1},
    "장안궁": {"type": "궁", "min_troops": 100, "cost": 8000, "owner": None, "level": 1},
    "낙양궁": {"type": "궁", "min_troops": 100, "cost": 8000, "owner": None, "level": 1},
    "태행산": {"type": "산", "min_troops": 20, "cost": 1000, "owner": None, "level": 1},
    "허창": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "양양": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "형주": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "강릉": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "여강": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "건업": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
    "회계": {"type": "일반", "min_troops": 40, "cost": 3000, "owner": None, "level": 1},
}

TIER2_NAMES = ["방천화극", "청룡언월도", "장팔사모", "의천검", "청홍검"]


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "users": {},
        "territories": INIT_TERRITORIES,
        "scores": {"위": 0, "촉": 0, "오": 0},
    }


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_or_create_user(state, user_id, nickname="군주"):
    if user_id not in state["users"]:
        faction = ["위", "촉", "오"][len(state["users"]) % 3]
        state["users"][user_id] = {
            "nickname": nickname,
            "faction": faction,
            "gold": 4000,
            "troops": 50,
            "weapon_tier": 1,
            "weapon_name": "철검",
            "weapon_lv": 0,
            "supply_left": 3,
            "raid_left": 3,
            "war_left": 3,
        }
    return state["users"][user_id]


def format_gold(man):
    if man >= 10000:
        eok, rest = divmod(man, 10000)
        return f"{eok}억 {rest:,}만 G" if rest else f"{eok}억 G"
    return f"{man:,}만 G"


def calc_fixed_power(user, land=None, is_def=False):
    tier_mult = 25 if user["weapon_tier"] == 2 else 15
    power = user["troops"] * 10 + user["weapon_lv"] * tier_mult
    if is_def and land:
        power += land["level"] * 25
        if land["type"] == "산":
            power += 80
    return power


def supply_stats(state, user_id):
    owned = [k for k, v in state["territories"].items() if v["owner"] == user_id]
    owned_set = set(owned)
    edges = [(a, b) for a, b in SUPPLY_ROUTES if a in owned_set and b in owned_set]
    base = 300
    land_bonus = len(owned) * 200
    route_bonus = len(edges) * 400
    return owned, edges, base + land_bonus + route_bonus


def process_command(state, user_id, text):
    user = get_or_create_user(state, user_id)
    parts = text.strip().split()
    if not parts:
        return "명령어를 입력해 주세요. (도움말)"
    cmd = parts[0]
    arg1 = parts[1] if len(parts) > 1 else None

    if cmd == "징수":
        return "❌ '징수'는 제거되었습니다. '보급' 또는 '약탈'을 이용해 주세요."

    if cmd == "내정보":
        owned, edges, sup_gold = supply_stats(state, user_id)
        sell_price = (TIER1_SELL if user["weapon_tier"] == 1 else TIER2_SELL)[user["weapon_lv"]]
        return (
            f"⚔️ [{user['faction']}국] {user['nickname']}\n"
            f"• 자금: {format_gold(user['gold'])} · 병력: {user['troops']}명 · 고정 전투력: {calc_fixed_power(user)}\n"
            f"• 무기: [{user['weapon_tier']}티어] {user['weapon_name']} +{user['weapon_lv']}강"
            + (f" (판매가: {format_gold(sell_price)})" if user["weapon_lv"] > 0 else "") + "\n"
            f"• 보급: {user['supply_left']}/3회 (길목 {len(edges)}개 · {format_gold(sup_gold)})\n"
            f"• 약탈: {user['raid_left']}/3회 · 전쟁: {user['war_left']}/3회\n"
            f"• 영지: {', '.join(owned) if owned else '없음'}"
        )

    if cmd == "보급":
        if user["supply_left"] <= 0:
            return "❌ 보급 횟수(3회)를 모두 소모했습니다."
        _, edges, sup_gold = supply_stats(state, user_id)
        user["supply_left"] -= 1
        user["gold"] += sup_gold
        return f"🚚 보급 완료! +{format_gold(sup_gold)} 획득 (남은 보급: {user['supply_left']}/3회, 길목 {len(edges)}개)"

    if cmd == "약탈":
        if user["raid_left"] <= 0:
            return "❌ 약탈 횟수(3회)를 모두 소모했습니다."
        if not arg1 or arg1 not in state["territories"]:
            return "❓ 약탈할 영지명을 입력하세요. 예: 약탈 형주"
        land = state["territories"][arg1]
        if not land["owner"] or land["owner"] == user_id:
            return "❌ 타 유저가 점령한 영지만 약탈할 수 있습니다."
        target = state["users"].get(land["owner"])
        user["raid_left"] -= 1
        atk_p = calc_fixed_power(user)
        def_p = calc_fixed_power(target, land, True) if target else 100
        if atk_p >= def_p:
            loot = 800
            if target:
                loot = min(target["gold"], 800)
                target["gold"] -= loot
            user["gold"] += loot
            state["scores"][user["faction"]] += 15
            return f"🏴‍☠️ 약탈 성공! +{format_gold(loot)} 탈취 · 미션 점수 +15 (남은 약탈: {user['raid_left']}/3회)"
        lost_t = max(1, int(user["troops"] * 0.2))
        user["troops"] = max(0, user["troops"] - lost_t)
        user["gold"] = max(0, user["gold"] - 300)
        return f"🛡️ 약탈 실패... 병력 {lost_t}명 손실 및 300만 G 차감 (남은 약탈: {user['raid_left']}/3회)"

    if cmd == "검강화":
        lv = user["weapon_lv"]
        if lv >= 20:
            return "🔥 이미 20강입니다! '검판매' 또는 '검진급'을 입력해 보세요."
        cost = (250 if lv == 19 else 10 + lv * 10) * (2 if user["weapon_tier"] == 2 else 1)
        if user["gold"] < cost:
            return f"❌ 강화 비용 {format_gold(cost)}가 부족합니다."
        user["gold"] -= cost
        succ, keep, _ = UPGRADE_RATES[lv]
        r = random.uniform(0, 100)
        if r < succ:
            user["weapon_lv"] += 1
            bonus = ""
            if user["weapon_lv"] == 20:
                state["scores"][user["faction"]] += 50
                bonus = " · 미션 점수 +50!"
            return f"⚔️ 강화 성공! +{user['weapon_lv']}강 달성{bonus}"
        if r < succ + keep:
            return f"🛡️ 강화 유지 (+{lv}강)"
        user["weapon_lv"] = 0
        return f"💥 무기 파괴! [{user['weapon_tier']}티어] {user['weapon_name']} +0강 초기화"

    if cmd == "검판매":
        lv = user["weapon_lv"]
        if lv <= 0:
            return "❌ 0강 무기는 판매할 수 없습니다."
        price = (TIER1_SELL if user["weapon_tier"] == 1 else TIER2_SELL)[lv]
        user["gold"] += price
        user["weapon_lv"] = 0
        return f"💰 +{lv}강 무기 판매 완료! +{format_gold(price)}"

    if cmd == "검진급":
        if user["weapon_tier"] != 1 or user["weapon_lv"] < 20:
            return "❌ 1티어 20강 무기만 진급할 수 있습니다."
        if user["gold"] < 2000:
            return "❌ 진급 비용 2,000만 G가 부족합니다."
        user["gold"] -= 2000
        user["weapon_tier"] = 2
        user["weapon_lv"] = 0
        user["weapon_name"] = random.choice(TIER2_NAMES)
        return f"🌟 2티어 진급 성공! 신병기 [{user['weapon_name']}] 획득"

    if cmd == "전쟁":
        if not arg1 or arg1 not in state["territories"]:
            return "❓ 전쟁할 영지명을 입력하세요. 예: 전쟁 낙양궁"
        land = state["territories"][arg1]
        if land["owner"] == user_id:
            return "❌ 이미 본인 영지입니다."
        if user["war_left"] <= 0:
            return "❌ 전쟁 횟수(3회)를 모두 소모했습니다."
        user["war_left"] -= 1
        win_rate = min(80, max(30, 50 + min(20, (user["troops"] // 10) * 2) - land["level"] * 2))
        if random.uniform(0, 100) < win_rate:
            land["owner"] = user_id
            user["gold"] += 10000
            state["scores"][user["faction"]] += 100
            return f"🏆 전쟁 승리! [{arg1}] 점령 + 1억 G + 미션 점수 +100 (승률 {win_rate}%)"
        my_lands = [k for k, v in state["territories"].items() if v["owner"] == user_id]
        lost_msg = "잃을 영지 없음"
        if my_lands:
            victim = random.choice(my_lands)
            state["territories"][victim]["owner"] = None
            lost_msg = f"[{victim}] 상실"
        user["weapon_lv"] = 0
        return f"💀 전쟁 패배... {lost_msg} 및 무기 +0강 초기화 (승률 {win_rate}%)"

    if cmd == "미션":
        s = state["scores"]
        return (
            f"🏴 위 {s['위']}점 | 촉 {s['촉']}점 | 오 {s['오']}점\n"
            "• 영지 강화: +10점 / 약탈 성공: +15점 / 쟁탈 승리: +20점\n"
            "• 검 20강 달성: +50점 / 전쟁 승리: +100점"
        )

    return "📜 내정보, 보급, 약탈 [영지], 검강화, 검판매, 검진급, 전쟁 [영지], 미션"


@app.route("/webhook", methods=["POST"])
def webhook():
    body = request.get_json(silent=True) or {}
    user_id = (
        body.get("userRequest", {}).get("user", {}).get("id")
        or "guest"
    )
    utterance = body.get("userRequest", {}).get("utterance", "")

    state = load_state()
    reply_text = process_command(state, user_id, utterance)
    save_state(state)

    return jsonify({
        "version": "2.0",
        "template": {
            "outputs": [
                {"simpleText": {"text": reply_text}}
            ]
        }
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
