import json
import os
import random
from urllib.parse import quote
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

SAVE_FILE = os.environ.get("SAVE_FILE_PATH", "game_save.json")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "https://내서버주소.onrender.com").rstrip("/")

# 영지 콜라주 이미지 URL
TERRITORY_MAP_IMAGE_URL = os.environ.get(
    "TERRITORY_MAP_IMAGE_URL",
    "https://여기에-영지-콜라주-이미지-URL-입력.png",
)

# 무기 5종 콜라주 시트 이미지 URL
WEAPON_SHEET_IMAGES = {
    "청룡언월도": os.environ.get("IMG_CHEONGRYONG_SHEET", "https://여기에-청룡언월도-시트-URL.png"),
    "장팔사모": os.environ.get("IMG_JANGPAL_SHEET", "https://여기에-장팔사모-시트-URL.png"),
    "방천화극": os.environ.get("IMG_BANGCHEON_SHEET", "https://여기에-방천화극-시트-URL.png"),
    "철척사모": os.environ.get("IMG_CHEOLCHEOK_SHEET", "https://여기에-철척사모-시트-URL.png"),
    "삼첨도": os.environ.get("IMG_SAMCHEOM_SHEET", "https://여기에-삼첨도-시트-URL.png"),
}

# 선택 사항: 1강~20강 개별 이미지 URL을 넣을 때 사용 (비우면 시트 이미지 사용)
WEAPON_STAGE_IMAGES = {
    weapon_name: {lv: "" for lv in range(1, 21)}
    for weapon_name in WEAPON_SHEET_IMAGES
}

RANDOM_NAMES = [
    "비룡장수", "청풍검객", "적벽선봉", "낙양협객", "강동호걸",
    "북해준걸", "서촉맹장", "중원책사", "화살바람", "철혈기병",
    "은룡무사", "백마의장", "남만호랑이", "하북검성", "오호여장",
]

WEAPON_TYPES = ["청룡언월도", "장팔사모", "방천화극", "철척사모", "삼첨도"]

BASE_TERRITORIES = {
    "태항산": {"tier": "산", "max_level": 10},
    "무릉산": {"tier": "산", "max_level": 10},
    "검각산": {"tier": "산", "max_level": 10},
    "왕옥산": {"tier": "산", "max_level": 10},
    "회계산": {"tier": "산", "max_level": 10},
    "형주": {"tier": "일반영지", "max_level": 10},
    "익주": {"tier": "일반영지", "max_level": 10},
    "여남": {"tier": "일반영지", "max_level": 10},
    "남양": {"tier": "일반영지", "max_level": 10},
    "강하": {"tier": "일반영지", "max_level": 10},
    "장안": {"tier": "일반영지", "max_level": 10},
    "수춘": {"tier": "일반영지", "max_level": 10},
    "북평": {"tier": "일반영지", "max_level": 10},
    "낙양궁": {"tier": "궁", "max_level": 10},
    "업성궁": {"tier": "궁", "max_level": 10},
}

# 성공 / 유지 / 파괴 확률표 (+0 -> +1 ~ +19 -> +20)
ENHANCE_TABLE = {
    0:  (100.0, 0.0,  0.0),
    1:  (95.0,  5.0,  0.0),
    2:  (90.0,  10.0, 0.0),
    3:  (85.0,  15.0, 0.0),
    4:  (80.0,  20.0, 0.0),
    5:  (75.0,  25.0, 0.0),
    6:  (70.0,  30.0, 0.0),
    7:  (65.0,  35.0, 0.0),
    8:  (60.0,  40.0, 0.0),
    9:  (55.0,  45.0, 0.0),
    10: (50.0,  45.0, 5.0),
    11: (45.0,  48.0, 7.0),
    12: (40.0,  50.0, 10.0),
    13: (35.0,  52.0, 13.0),
    14: (30.0,  54.0, 16.0),
    15: (25.0,  55.0, 20.0),
    16: (20.0,  55.0, 25.0),
    17: (15.0,  55.0, 30.0),
    18: (10.0,  55.0, 35.0),
    19: (5.0,   55.0, 40.0),
}

# 무기 5종 x 1강~20강 = 총 100개 대사 ("장군님, 이 검은 ... 입니다.")
WEAPON_LORE_LINES = {
    "청룡언월도": {
        1: [
            "장군님, 이 검은 붉은 녹이 듬성듬성 피어오른 거친 외날부터 다듬어야 할 초창기 언월도입니다.",
            "장군님, 이 검은 아직 날이 무디고 녹 자국이 남아 있어 첫 손질이 절실한 +1 언월도입니다.",
        ],
        2: [
            "장군님, 이 검은 붉은 녹이 자루 끝까지 번져 있어 본격적인 연마가 필요한 +2 언월도입니다.",
            "장군님, 이 검은 세월의 녹이 두텁게 앉아 있으나 칼등의 윤곽이 살아나기 시작한 +2 언월도입니다.",
        ],
        3: [
            "장군님, 이 검은 붉은 녹과 어두운 철빛이 뒤섞여 거친 전장의 맛을 풍기는 +3 언월도입니다.",
            "장군님, 이 검은 녹이 벗겨지며 날카로운 칼끝의 기세가 슬며시 드러나는 +3 언월도입니다.",
        ],
        4: [
            "장군님, 이 검은 녹이 걷히고 짙은 회색 강철 본연의 단단한 빛을 띠는 +4 언월도입니다.",
            "장군님, 이 검은 투박한 무쇠 결이 살아나며 베는 맛이 실려가는 +4 언월도입니다.",
        ],
        5: [
            "장군님, 이 검은 검푸른 무쇠 빛깔이 감돌며 날 선 면모가 또렷해진 +5 언월도입니다.",
            "장군님, 이 검은 거친 잡티가 가라앉고 묵직한 중량이 손에 잡히는 +5 언월도입니다.",
        ],
        6: [
            "장군님, 이 검은 어둡고 차분한 강철 광택이 살아나며 기세가 한층 가다듬어진 +6 언월도입니다.",
            "장군님, 이 검은 날의 곡선이 매끄럽게 정돈되어 실전 감각이 살아나는 +6 언월도입니다.",
        ],
        7: [
            "장군님, 이 검은 짙은 남빛 기운이 칼날 표면에 은은하게 스며든 +7 언월도입니다.",
            "장군님, 이 검은 어두운 광채 속에서 날카로운 예기가 번뜩이는 +7 언월도입니다.",
        ],
        8: [
            "장군님, 이 검은 묵직한 흑청빛 기운이 감돌며 적진을 가를 무게감을 갖춘 +8 언월도입니다.",
            "장군님, 이 검은 날과 자루의 균형이 안정되며 거침없는 일격을 예고하는 +8 언월도입니다.",
        ],
        9: [
            "장군님, 이 검은 푸른빛 기운이 날끝에서 솟구치며 청룡의 기상이 깃들기 시작한 +9 언월도입니다.",
            "장군님, 이 검은 어둠 속에서 비취빛 기운이 피어오르며 격이 달라진 +9 언월도입니다.",
        ],
        10: [
            "장군님, 이 검은 선명한 청빛 광채가 칼날을 감싸며 영물 청룡의 기운이 깨어난 +10 언월도입니다.",
            "장군님, 이 검은 푸른 기운이 날을 따라 흐르며 범접할 수 없는 위엄을 뿜는 +10 언월도입니다.",
        ],
        11: [
            "장군님, 이 검은 푸른 섬광이 날개를 펼치듯 번쩍이며 기세가 하늘을 찌르는 +11 언월도입니다.",
            "장군님, 이 검은 청빛 기운이 강렬하게 타올라 베는 곳마다 푸른 잔상을 남기는 +11 언월도입니다.",
        ],
        12: [
            "장군님, 이 검은 청룡의 형상이 칼날 위에 선명히 새겨지며 신기를 머금은 +12 언월도입니다.",
            "장군님, 이 검은 푸른 용의 기운이 날을 휘감아 전장을 압도하는 +12 언월도입니다.",
        ],
        13: [
            "장군님, 이 검은 일렁이는 푸른 용기가 날을 감싸며 한 번 휘두름에 바람을 가르는 +13 언월도입니다.",
            "장군님, 이 검은 청룡의 기백이 짙게 서려 적장조차 숨을 죽이게 만드는 +13 언월도입니다.",
        ],
        14: [
            "장군님, 이 검은 거대한 청룡의 기운이 칼날을 휘감고 솟구쳐 오르는 +14 언월도입니다.",
            "장군님, 이 검은 푸른 용염이 살아 움직이듯 요동치는 신검의 경지에 이른 +14 언월도입니다.",
        ],
        15: [
            "장군님, 이 검은 푸른 영기의 소용돌이가 날을 감싸며 하늘의 기운을 끌어당기는 +15 언월도입니다.",
            "장군님, 이 검은 청룡의 숨결이 날끝마다 서려 신화적 위용을 드러내는 +15 언월도입니다.",
        ],
        16: [
            "장군님, 이 검은 푸른 기운의 고리가 칼날을 감싸며 사방에 영기를 뿜어내는 +16 언월도입니다.",
            "장군님, 이 검은 빛나는 청광이 날을 감싸 안아 신병의 진가를 보여주는 +16 언월도입니다.",
        ],
        17: [
            "장군님, 이 검은 강렬한 푸른 광휘가 뿜어져 나와 눈을 뜨고 보기 어려울 만큼 찬란한 +17 언월도입니다.",
            "장군님, 이 검은 청빛 기운이 응축되어 폭발적인 위력을 품은 +17 언월도입니다.",
        ],
        18: [
            "장군님, 이 검은 푸른 번개와 용기가 어우러져 천지를 울릴 기세를 뿜는 +18 언월도입니다.",
            "장군님, 이 검은 날 선 청광이 하늘을 가를 듯이 빛나는 극한의 +18 언월도입니다.",
        ],
        19: [
            "장군님, 이 검은 거대한 청룡이 칼날을 감고 승천하듯 빛나는 경이로운 +19 언월도입니다.",
            "장군님, 이 검은 청룡의 신력이 충만하여 전장 전체를 푸른빛으로 물들이는 +19 언월도입니다.",
        ],
        20: [
            "장군님, 이 검은 하늘을 가르는 청룡신 그 자체가 깃들어 만군을 호령하는 최강의 +20 언월도입니다.",
            "장군님, 이 검은 찬란한 청룡의 기운이 극치에 달해 전설로 남을 궁극의 +20 언월도입니다.",
        ],
    },
    "장팔사모": {
        1: [
            "장군님, 이 검은 붉은 녹이 창끝까지 번져 있어 날부터 갈아내야 할 초창기 장팔사모입니다.",
            "장군님, 이 검은 거친 뱀 비늘 같은 녹 자국이 남은 +1 장팔사모입니다.",
        ],
        2: [
            "장군님, 이 검은 녹슨 창날이 날카롭게 다듬어지기 직전의 거친 기세를 띤 +2 장팔사모입니다.",
            "장군님, 이 검은 붉은 녹과 짙은 철빛이 겹쳐 투박한 묵직함을 주는 +2 장팔사모입니다.",
        ],
        3: [
            "장군님, 이 검은 어두운 녹과 거친 무쇠 결이 어우러져 찔러 꿰뚫을 기세를 보이는 +3 장팔사모입니다.",
            "장군님, 이 검은 창끝의 윤곽이 살아나며 날카로운 기운이 감도는 +3 장팔사모입니다.",
        ],
        4: [
            "장군님, 이 검은 녹이 걷히고 짙은 흑철의 매서운 창끝이 드러난 +4 장팔사모입니다.",
            "장군님, 이 검은 어두운 철광택이 돌며 찌르는 기세가 날렵해진 +4 장팔사모입니다.",
        ],
        5: [
            "장군님, 이 검은 짙은 흑요석 같은 광택이 돌며 창신 전체가 단단해진 +5 장팔사모입니다.",
            "장군님, 이 검은 거친 잡티가 정리되고 날카로운 창끝이 빛을 받기 시작한 +5 장팔사모입니다.",
        ],
        6: [
            "장군님, 이 검은 묵직한 어둠 속에서 날카로운 선이 살아난 +6 장팔사모입니다.",
            "장군님, 이 검은 창날의 결이 정교해지며 기세가 한결 매서워진 +6 장팔사모입니다.",
        ],
        7: [
            "장군님, 이 검은 어두운 자줏빛 기운이 감돌며 은밀하고 빠른 일격을 예고하는 +7 장팔사모입니다.",
            "장군님, 이 검은 짙은 그림자 속에서 날카로운 창끝이 번뜩이는 +7 장팔사모입니다.",
        ],
        8: [
            "장군님, 이 검은 어둠의 기운이 창신에 스며들어 꿰뚫는 위력이 배가된 +8 장팔사모입니다.",
            "장군님, 이 검은 묵직한 흑자색 기운이 감돌며 전장의 공기를 바꾸는 +8 장팔사모입니다.",
        ],
        9: [
            "장군님, 이 검은 보랏빛 기운이 창끝에서 피어오르며 영험한 기세가 깃든 +9 장팔사모입니다.",
            "장군님, 이 검은 자색 섬광이 창날을 따라 흐르며 기품과 살기를 함께 품은 +9 장팔사모입니다.",
        ],
        10: [
            "장군님, 이 검은 선명한 보랏빛 기운이 창끝을 감싸며 신기의 문이 열린 +10 장팔사모입니다.",
            "장군님, 이 검은 보라색 광채가 창날을 밝히며 적진을 꿰뚫을 기세를 뿜는 +10 장팔사모입니다.",
        ],
        11: [
            "장군님, 이 검은 강렬한 보랏빛 기운이 창신 전체로 퍼져 나가는 +11 장팔사모입니다.",
            "장군님, 이 검은 자색 광휘가 날카롭게 빛나며 일격필살의 기운을 띤 +11 장팔사모입니다.",
        ],
        12: [
            "장군님, 이 검은 보랏빛 기운이 소용돌이치듯 창을 감싸며 위엄을 더한 +12 장팔사모입니다.",
            "장군님, 이 검은 짙은 자색 기운이 창끝에 모여 범접할 수 없는 기세를 내는 +12 장팔사모입니다.",
        ],
        13: [
            "장군님, 이 검은 보랏빛 용의 형상이 창을 휘감으며 거센 기운을 토해내는 +13 장팔사모입니다.",
            "장군님, 이 검은 자색 용기가 창신 주변을 감돌며 압도적인 존재감을 뽐내는 +13 장팔사모입니다.",
        ],
        14: [
            "장군님, 이 검은 보랏빛 기운이 창을 휘감고 솟구쳐 오르며 신위를 드러내는 +14 장팔사모입니다.",
            "장군님, 이 검은 짙은 보라색 기운이 용틀임하듯 창을 감싼 +14 장팔사모입니다.",
        ],
        15: [
            "장군님, 이 검은 보랏빛 기운이 창끝을 감싸며 강렬한 빛을 뿜어내는 +15 장팔사모입니다.",
            "장군님, 이 검은 자색 영기가 창신에 가득 차 전장을 뒤흔드는 +15 장팔사모입니다.",
        ],
        16: [
            "장군님, 이 검은 어두운 고리 속에서 보랏빛 창끝이 빛나며 신비로운 위력을 뿜는 +16 장팔사모입니다.",
            "장군님, 이 검은 자색 기운이 둥글게 감싸며 적의 간담을 서늘하게 하는 +16 장팔사모입니다.",
        ],
        17: [
            "장군님, 이 검은 보랏빛 용의 기운이 창을 감고 솟구치며 극강의 예기를 뿜는 +17 장팔사모입니다.",
            "장군님, 이 검은 자색 광채와 용기가 어우러져 당할 자가 없는 +17 장팔사모입니다.",
        ],
        18: [
            "장군님, 이 검은 보랏빛 번개가 창신을 타고 흐르며 하늘을 찌를 듯 빛나는 +18 장팔사모입니다.",
            "장군님, 이 검은 눈부신 자색 섬광이 창끝에서 폭발하는 +18 장팔사모입니다.",
        ],
        19: [
            "장군님, 이 검은 거대한 자색 용이 창을 휘감고 승천하듯 빛나는 +19 장팔사모입니다.",
            "장군님, 이 검은 보랏빛 신력이 충만해 전장을 압도하는 +19 장팔사모입니다.",
        ],
        20: [
            "장군님, 이 검은 찬란한 보랏빛 용신과 빛이 하나 되어 만군을 꿰뚫는 궁극의 +20 장팔사모입니다.",
            "장군님, 이 검은 하늘과 땅을 뒤흔드는 자색 신기가 깃든 최강의 +20 장팔사모입니다.",
        ],
    },
    "방천화극": {
        1: [
            "장군님, 이 검은 붉은 녹이 두텁게 앉아 있으나 도끼날의 위압감만은 살아있는 +1 방천화극입니다.",
            "장군님, 이 검은 녹슨 쇠빛이 거칠게 남은 초창기 +1 방천화극입니다.",
        ],
        2: [
            "장군님, 이 검은 붉은 녹이 날 끝까지 번져 있어 단련이 필요한 +2 방천화극입니다.",
            "장군님, 이 검은 거친 녹 자국 속에서도 극날의 형태가 뚜렷한 +2 방천화극입니다.",
        ],
        3: [
            "장군님, 이 검은 어두운 무쇠와 붉은 녹이 섞여 묵직한 파괴력을 예고하는 +3 방천화극입니다.",
            "장군님, 이 검은 거친 도끼날이 다듬어지며 무서운 기세를 띠는 +3 방천화극입니다.",
        ],
        4: [
            "장군님, 이 검은 녹이 걷히고 짙은 강철의 날카로운 극날이 드러난 +4 방천화극입니다.",
            "장군님, 이 검은 어두운 철광택이 돌며 내려치는 맛이 살아난 +4 방천화극입니다.",
        ],
        5: [
            "장군님, 이 검은 묵직한 흑철 빛깔이 살아나며 전장의 공포를 부르는 +5 방천화극입니다.",
            "장군님, 이 검은 날카로운 도끼날과 창끝이 조화를 이루며 단단해진 +5 방천화극입니다.",
        ],
        6: [
            "장군님, 이 검은 짙은 어둠 속에서 극날의 광채가 은은히 빛나는 +6 방천화극입니다.",
            "장군님, 이 검은 묵직한 중량감이 살아나며 한 번의 일격이 무거운 +6 방천화극입니다.",
        ],
        7: [
            "장군님, 이 검은 붉은 기운이 어둠 속에서 스며들며 피바람을 부를 듯한 +7 방천화극입니다.",
            "장군님, 이 검은 짙은 적갈색 기운이 감돌며 살기가 깃들기 시작한 +7 방천화극입니다.",
        ],
        8: [
            "장군님, 이 검은 붉은 기운이 극날에 스며들어 매서운 기세를 뿜는 +8 방천화극입니다.",
            "장군님, 이 검은 어둠 속에 붉은 기운이 감돌며 적진을 부술 기세를 갖춘 +8 방천화극입니다.",
        ],
        9: [
            "장군님, 이 검은 붉은빛 기운이 극날을 감싸며 전장의 투지를 불태우는 +9 방천화극입니다.",
            "장군님, 이 검은 적색 기운이 선명해지며 패왕의 기상이 깃든 +9 방천화극입니다.",
        ],
        10: [
            "장군님, 이 검은 선명한 붉은 기운이 극날 전체를 감싸며 신위가 깨어난 +10 방천화극입니다.",
            "장군님, 이 검은 붉은 광채가 날을 따라 빛나며 압도적인 위엄을 뿜는 +10 방천화극입니다.",
        ],
        11: [
            "장군님, 이 검은 강렬한 붉은빛이 극날과 자루를 타고 흐르는 +11 방천화극입니다.",
            "장군님, 이 검은 불타오르는 듯한 붉은 기운이 날카롭게 빛나는 +11 방천화극입니다.",
        ],
        12: [
            "장군님, 이 검은 붉은 기운이 회오리치듯 극을 감싸며 가공할 위력을 뿜는 +12 방천화극입니다.",
            "장군님, 이 검은 짙은 적색 기운이 소용돌이치며 적을 압도하는 +12 방천화극입니다.",
        ],
        13: [
            "장군님, 이 검은 붉은 화염과 기운이 극을 휘감으며 거세게 타오르는 +13 방천화극입니다.",
            "장군님, 이 검은 붉은 기운이 극날을 감싸 안아 불꽃처럼 요동치는 +13 방천화극입니다.",
        ],
        14: [
            "장군님, 이 검은 붉은 광휘가 극날을 꿰뚫듯 빛나며 강렬한 기세를 뿜는 +14 방천화극입니다.",
            "장군님, 이 검은 불타는 붉은빛이 전장을 압도하는 +14 방천화극입니다.",
        ],
        15: [
            "장군님, 이 검은 붉은 기운의 고리가 극을 감싸며 폭발적인 위력을 품은 +15 방천화극입니다.",
            "장군님, 이 검은 선홍빛 영기가 극날 주변에 가득 찬 +15 방천화극입니다.",
        ],
        16: [
            "장군님, 이 검은 황금빛 무장의 기운과 붉은 영기가 어우러져 신화적 위엄을 뿜는 +16 방천화극입니다.",
            "장군님, 이 검은 붉은 고리 속에서 찬란한 기세가 피어오르는 +16 방천화극입니다.",
        ],
        17: [
            "장군님, 이 검은 타오르는 붉은 화염과 섬광이 극을 감싸며 전장을 불사르는 +17 방천화극입니다.",
            "장군님, 이 검은 붉은 광휘가 극치에 달해 눈부시게 빛나는 +17 방천화극입니다.",
        ],
        18: [
            "장군님, 이 검은 거대한 화염의 용기가 극을 휘감고 솟구쳐 오르는 +18 방천화극입니다.",
            "장군님, 이 검은 불꽃이 용틀임하듯 극을 감싼 강렬한 +18 방천화극입니다.",
        ],
        19: [
            "장군님, 이 검은 찬란한 붉은 빛과 무장의 신위가 어우러져 하늘을 울리는 +19 방천화극입니다.",
            "장군님, 이 검은 붉은 신력이 극에 달해 만군을 압도하는 +19 방천화극입니다.",
        ],
        20: [
            "장군님, 이 검은 타오르는 신화와 붉은 광휘가 하나 된 천하무적의 +20 방천화극입니다.",
            "장군님, 이 검은 전설 속 패왕의 기운이 온전히 깃든 최강의 +20 방천화극입니다.",
        ],
    },
    "철척사모": {
        1: [
            "장군님, 이 검은 붉은 녹이 가시마다 앉아 있어 첫 단련이 필요한 +1 철척사모입니다.",
            "장군님, 이 검은 거친 철창의 윤곽만 남은 초창기 +1 철척사모입니다.",
        ],
        2: [
            "장군님, 이 검은 붉은 녹이 창신 전체를 덮고 있으나 묵직한 기세가 남은 +2 철척사모입니다.",
            "장군님, 이 검은 녹슨 쇠빛이 거칠게 드러난 +2 철척사모입니다.",
        ],
        3: [
            "장군님, 이 검은 어두운 쇠와 붉은 녹이 뒤섞여 날카로운 기세를 띠기 시작한 +3 철척사모입니다.",
            "장군님, 이 검은 창날의 톱니 같은 결이 살아나는 +3 철척사모입니다.",
        ],
        4: [
            "장군님, 이 검은 녹이 벗겨지고 흑철의 단단한 창날이 드러난 +4 철척사모입니다.",
            "장군님, 이 검은 어두운 철빛이 돌며 거친 위압감을 주는 +4 철척사모입니다.",
        ],
        5: [
            "장군님, 이 검은 짙은 무쇠 광택이 살아나며 날카로운 기운이 감도는 +5 철척사모입니다.",
            "장군님, 이 검은 창신과 가시의 형태가 선명하게 다듬어진 +5 철척사모입니다.",
        ],
        6: [
            "장군님, 이 검은 어두운 쇠빛 속에서 주황빛 기운이 싹트기 시작한 +6 철척사모입니다.",
            "장군님, 이 검은 창날의 경계마다 붉은 기운이 은은히 비치는 +6 철척사모입니다.",
        ],
        7: [
            "장군님, 이 검은 뜨거운 주황빛 기운이 창날을 따라 흐르며 열기를 뿜는 +7 철척사모입니다.",
            "장군님, 이 검은 어둠 속에서 불꽃 기운이 피어오르는 +7 철척사모입니다.",
        ],
        8: [
            "장군님, 이 검은 선명한 주황빛 기운이 창신을 감싸며 강렬한 열기를 내뿜는 +8 철척사모입니다.",
            "장군님, 이 검은 타오르는 듯한 주황빛 광채가 창날을 밝히는 +8 철척사모입니다.",
        ],
        9: [
            "장군님, 이 검은 불꽃의 기운이 창을 휘감으며 거세게 타오르는 +9 철척사모입니다.",
            "장군님, 이 검은 주황빛 기운이 소용돌이치며 뜨거운 기세를 뿜는 +9 철척사모입니다.",
        ],
        10: [
            "장군님, 이 검은 불꽃의 줄기가 창을 감고 솟구치며 열기를 더한 +10 철척사모입니다.",
            "장군님, 이 검은 주황빛 화염 기운이 창신 주변을 감도는 +10 철척사모입니다.",
        ],
        11: [
            "장군님, 이 검은 거센 불꽃 기운이 창을 휘감으며 신위를 드러내는 +11 철척사모입니다.",
            "장군님, 이 검은 타오르는 주황빛 기운이 창신을 감싼 +11 철척사모입니다.",
        ],
        12: [
            "장군님, 이 검은 불꽃의 형상이 창을 감고 솟아오르며 열기가 극에 달한 +12 철척사모입니다.",
            "장군님, 이 검은 뜨거운 화염 기운이 창날을 뒤덮은 +12 철척사모입니다.",
        ],
        13: [
            "장군님, 이 검은 주황빛 고리 속에서 창끝이 빛나며 강렬한 기운을 뿜는 +13 철척사모입니다.",
            "장군님, 이 검은 불꽃의 원이 창을 감싸며 압도적인 열기를 뿜는 +13 철척사모입니다.",
        ],
        14: [
            "장군님, 이 검은 주황빛 화염의 기운이 창신을 감싸며 찬란하게 빛나는 +14 철척사모입니다.",
            "장군님, 이 검은 뜨거운 영기가 창끝에서 뿜어져 나오는 +14 철척사모입니다.",
        ],
        15: [
            "장군님, 이 검은 거대한 화룡의 기운이 창을 휘감고 솟구쳐 오르는 +15 철척사모입니다.",
            "장군님, 이 검은 불꽃 용이 창신을 감싸며 전장을 뒤흔드는 +15 철척사모입니다.",
        ],
        16: [
            "장군님, 이 검은 주황빛 섬광과 용기가 어우러져 눈부시게 빛나는 +16 철척사모입니다.",
            "장군님, 이 검은 불꽃과 번개 같은 기운이 창신을 타고 흐르는 +16 철척사모입니다.",
        ],
        17: [
            "장군님, 이 검은 타오르는 화룡과 주황빛 고리가 어우러져 극강의 위엄을 뿜는 +17 철척사모입니다.",
            "장군님, 이 검은 거센 화염 기운이 창을 감싸며 하늘을 울리는 +17 철척사모입니다.",
        ],
        18: [
            "장군님, 이 검은 눈부신 황금주황빛 광휘가 창신 전체를 밝히는 +18 철척사모입니다.",
            "장군님, 이 검은 작열하는 화염과 용기가 극치에 달한 +18 철척사모입니다.",
        ],
        19: [
            "장군님, 이 검은 찬란한 불꽃 용신이 창을 휘감고 승천하듯 빛나는 +19 철척사모입니다.",
            "장군님, 이 검은 타오르는 신력이 전장을 삼킬 듯한 +19 철척사모입니다.",
        ],
        20: [
            "장군님, 이 검은 작열하는 화룡신과 찬란한 광휘가 하나 된 최강의 +20 철척사모입니다.",
            "장군님, 이 검은 하늘을 태울 듯한 신기가 깃든 궁극의 +20 철척사모입니다.",
        ],
    },
    "삼첨도": {
        1: [
            "장군님, 이 검은 붉은 녹이 세 갈래 날에 앉아 있어 손질이 필요한 +1 삼첨도입니다.",
            "장군님, 이 검은 녹슨 철빛이 남은 초창기 +1 삼첨도입니다.",
        ],
        2: [
            "장군님, 이 검은 세 갈래 창날에 녹이 남아 있으나 묵직한 형태가 살아있는 +2 삼첨도입니다.",
            "장군님, 이 검은 붉은 녹과 어두운 쇠빛이 섞인 +2 삼첨도입니다.",
        ],
        3: [
            "장군님, 이 검은 어두운 무쇠의 단단한 세 갈래 날이 드러나기 시작한 +3 삼첨도입니다.",
            "장군님, 이 검은 녹이 걷히며 묵직한 철광택이 띠는 +3 삼첨도입니다.",
        ],
        4: [
            "장군님, 이 검은 짙은 흑철의 세 갈래 날이 날카롭게 빛나는 +4 삼첨도입니다.",
            "장군님, 이 검은 어두운 쇠빛이 매끄럽게 정돈된 +4 삼첨도입니다.",
        ],
        5: [
            "장군님, 이 검은 묵직한 철창의 위엄이 살아나며 날카로운 기운이 감도는 +5 삼첨도입니다.",
            "장군님, 이 검은 세 갈래 날의 균형이 잡힌 단단한 +5 삼첨도입니다.",
        ],
        6: [
            "장군님, 이 검은 청동빛 기운이 은은하게 돌며 고풍스러운 위엄을 띠는 +6 삼첨도입니다.",
            "장군님, 이 검은 어두운 금빛 기운이 날 끝에 스며들기 시작한 +6 삼첨도입니다.",
        ],
        7: [
            "장군님, 이 검은 묵직한 황동빛 기운이 감돌며 날카로운 예기를 품은 +7 삼첨도입니다.",
            "장군님, 이 검은 짙은 금빛 기운이 세 갈래 날에 서린 +7 삼첨도입니다.",
        ],
        8: [
            "장군님, 이 검은 황금빛 기운이 창날에 스며들어 기품과 위엄을 더한 +8 삼첨도입니다.",
            "장군님, 이 검은 금빛 광채가 은은히 피어오르며 격이 높아진 +8 삼첨도입니다.",
        ],
        9: [
            "장군님, 이 검은 선명한 황금빛이 세 갈래 날을 밝히며 신기를 띤 +9 삼첨도입니다.",
            "장군님, 이 검은 금빛 광휘가 창날을 감싸며 찬란히 빛나는 +9 삼첨도입니다.",
        ],
        10: [
            "장군님, 이 검은 눈부신 황금빛 광채가 세 갈래 날에서 뿜어져 나오는 +10 삼첨도입니다.",
            "장군님, 이 검은 금빛 기운이 충만하여 전장을 밝히는 +10 삼첨도입니다.",
        ],
        11: [
            "장군님, 이 검은 황금빛 기운이 소용돌이치듯 날을 감싸며 위엄을 뿜는 +11 삼첨도입니다.",
            "장군님, 이 검은 찬란한 금빛 영기가 창신을 휘감은 +11 삼첨도입니다.",
        ],
        12: [
            "장군님, 이 검은 황금빛 기운이 거세게 일렁이며 신성한 기세를 뿜는 +12 삼첨도입니다.",
            "장군님, 이 검은 금빛 영기의 물결이 세 갈래 날을 감싼 +12 삼첨도입니다.",
        ],
        13: [
            "장군님, 이 검은 황금빛 기운이 창날을 감싸 안으며 눈부시게 빛나는 +13 삼첨도입니다.",
            "장군님, 이 검은 찬란한 금빛 기운이 충만한 +13 삼첨도입니다.",
        ],
        14: [
            "장군님, 이 검은 황금빛 고리 속에서 세 갈래 날이 빛나며 신위를 드러내는 +14 삼첨도입니다.",
            "장군님, 이 검은 금빛 영기가 둥글게 감싸며 압도적인 기세를 뿜는 +14 삼첨도입니다.",
        ],
        15: [
            "장군님, 이 검은 황금빛 용의 기운이 창을 감싸며 강렬한 위엄을 뿜는 +15 삼첨도입니다.",
            "장군님, 이 검은 금룡의 기운이 창신을 휘감아 전장을 압도하는 +15 삼첨도입니다.",
        ],
        16: [
            "장군님, 이 검은 거대한 황금빛 기운과 용기가 솟구쳐 오르는 +16 삼첨도입니다.",
            "장군님, 이 검은 찬란한 금빛 영기가 창신 전체를 감싼 +16 삼첨도입니다.",
        ],
        17: [
            "장군님, 이 검은 눈부신 황금빛 섬광과 금룡의 기운이 어우러진 +17 삼첨도입니다.",
            "장군님, 이 검은 황금빛 광휘가 극에 달해 빛나는 +17 삼첨도입니다.",
        ],
        18: [
            "장군님, 이 검은 거대한 황금 용이 창을 휘감고 솟구쳐 오르는 +18 삼첨도입니다.",
            "장군님, 이 검은 금룡의 신력이 충만해 하늘을 울리는 +18 삼첨도입니다.",
        ],
        19: [
            "장군님, 이 검은 찬란한 황금빛 고리와 금룡이 어우러져 신성함을 뿜는 +19 삼첨도입니다.",
            "장군님, 이 검은 금빛 신력이 전장을 찬란하게 물들이는 +19 삼첨도입니다.",
        ],
        20: [
            "장군님, 이 검은 천상의 황금 용신과 찬란한 광휘가 하나 된 최강의 +20 삼첨도입니다.",
            "장군님, 이 검은 전설 속 신병의 극치에 이른 궁극의 +20 삼첨도입니다.",
        ],
    },
}

MAP_HTML = """
<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>삼국의 서막 - 영지 현황 지도</title>
  <style>
    body { font-family: Arial, sans-serif; background: #14171f; color: #f3f4f6; margin: 0; padding: 20px; }
    h1 { margin: 0 0 8px; font-size: 24px; }
    .sub { color: #9ca3af; margin-bottom: 16px; font-size: 14px; }
    .scores { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }
    .score-box { background: #1f2430; border: 1px solid #32394a; border-radius: 10px; padding: 12px 16px; }
    .banner { width: 100%; max-width: 960px; border-radius: 12px; border: 1px solid #32394a; display: block; margin-bottom: 20px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 12px; max-width: 960px; }
    .card { background: #1f2430; border: 1px solid #32394a; border-radius: 10px; padding: 14px; }
    .name { font-size: 17px; font-weight: bold; margin-bottom: 4px; }
    .tier { font-size: 12px; color: #fbbf24; margin-bottom: 8px; }
    .owner { font-size: 14px; color: #e5e7eb; }
  </style>
</head>
<body>
  <h1>🗺️ 삼국의 서막 영지 현황</h1>
  <div class="sub">전쟁 및 점령 결과가 실시간으로 반영됩니다.</div>

  <div class="scores">
    <div class="score-box">위나라 점수: <strong>{{ scores['위'] }}</strong></div>
    <div class="score-box">촉나라 점수: <strong>{{ scores['촉'] }}</strong></div>
    <div class="score-box">오나라 점수: <strong>{{ scores['오'] }}</strong></div>
  </div>

  {% if map_image_url and not map_image_url.startswith("https://여기에-") %}
  <img class="banner" src="{{ map_image_url }}" alt="영지 15곳 지도" />
  {% endif %}

  <div class="grid">
    {% for name, info in territories.items() %}
    <div class="card">
      <div class="name">{{ name }}</div>
      <div class="tier">{{ info.tier }}</div>
      <div class="owner">점령자: {{ info.owner_label }}</div>
    </div>
    {% endfor %}
  </div>
</body>
</html>
"""


def make_default_territories() -> dict:
    return {
        name: {
            "tier": info["tier"],
            "max_level": info["max_level"],
            "level": 1,
            "owner_id": None,
        }
        for name, info in BASE_TERRITORIES.items()
    }


def load_state() -> tuple[dict, dict, dict]:
    territories = make_default_territories()
    faction_scores = {"위": 0, "촉": 0, "오": 0}
    users = {}

    if os.path.exists(SAVE_FILE):
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            users = data.get("users", {})
            saved_terr = data.get("territories", {})
            for name, info in saved_terr.items():
                if name in territories:
                    territories[name].update(info)
            saved_scores = data.get("faction_scores", {})
            for k in faction_scores:
                if k in saved_scores:
                    faction_scores[k] = saved_scores[k]
        except Exception:
            pass

    return users, territories, faction_scores


def save_state() -> None:
    payload = {
        "users": USERS,
        "territories": TERRITORIES,
        "faction_scores": FACTION_SCORES,
    }
    tmp_file = f"{SAVE_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, SAVE_FILE)


USERS, TERRITORIES, FACTION_SCORES = load_state()


def get_map_url() -> str:
    return f"{PUBLIC_BASE_URL}/{quote('지도')}"


def pick_random_name() -> str:
    used_names = {u.get("name") for u in USERS.values()}
    candidates = [n for n in RANDOM_NAMES if n not in used_names]
    if candidates:
        return random.choice(candidates)
    return f"{random.choice(RANDOM_NAMES)}#{random.randint(10, 99)}"


def get_weapon_lore(weapon_name: str, level: int) -> str:
    if level <= 0:
        return f"장군님, 이 검은 아직 연마 전인 기본 {weapon_name}입니다."
    lv_clamped = max(1, min(20, level))
    weapon_lines = WEAPON_LORE_LINES.get(weapon_name) or WEAPON_LORE_LINES["청룡언월도"]
    candidates = weapon_lines.get(lv_clamped) or [
        f"장군님, 이 검은 +{lv_clamped} 단계의 기세가 깃든 {weapon_name}입니다."
    ]
    return random.choice(candidates)


def get_weapon_image(weapon_name: str, level: int) -> str | None:
    lv_clamped = max(1, min(20, level))
    stage_map = WEAPON_STAGE_IMAGES.get(weapon_name, {})
    stage_url = (stage_map.get(lv_clamped) or "").strip()
    if stage_url and not stage_url.startswith("https://여기에-"):
        return stage_url

    sheet_url = (WEAPON_SHEET_IMAGES.get(weapon_name) or "").strip()
    if sheet_url and not sheet_url.startswith("https://여기에-"):
        return sheet_url
    return None


def get_owned_territories(user_id: str) -> list[str]:
    return [name for name, t in TERRITORIES.items() if t.get("owner_id") == user_id]


def get_user(user_id: str, auto_save: bool = True) -> dict:
    if user_id not in USERS:
        factions = ["위", "촉", "오"]
        USERS[user_id] = {
            "name": pick_random_name(),
            "faction": factions[len(USERS) % 3],
            "gold": 1000,
            "troops": 500,
            "sword_name": random.choice(WEAPON_TYPES),
            "sword_tier": 1,
            "sword_level": 0,
            "supply_left": 3,
            "raid_left": 3,
            "war_left": 3,
            "mission_score": 0,
        }
        if auto_save:
            save_state()
    return USERS[user_id]


def find_target_user(target_query: str) -> tuple[str | None, dict | None]:
    q = (target_query or "").strip().lstrip("@")
    if not q:
        return None, None
    for uid, udata in USERS.items():
        if udata.get("name") == q or uid == q:
            return uid, udata
    return None, None


def calc_combat_power(user_id: str, u: dict) -> int:
    owned_bonus = len(get_owned_territories(user_id)) * 120
    return u["troops"] + u["sword_level"] * 90 + (u["sword_tier"] - 1) * 250 + owned_bonus


def kakao_response(
    msg: str,
    image_url: str | None = None,
    alt_text: str = "삼국의 서막",
    map_url: str | None = None,
    title: str = "삼국의 서막",
):
    valid_image = bool(image_url and not image_url.startswith("https://여기에-"))

    if map_url:
        card = {
            "title": title,
            "description": msg,
            "buttons": [
                {
                    "action": "webLink",
                    "label": "🗺️ 웹 지도 열기",
                    "webLinkUrl": map_url,
                }
            ],
        }
        if valid_image:
            card["thumbnail"] = {"imageUrl": image_url}

        return jsonify({
            "version": "2.0",
            "template": {
                "outputs": [
                    {"basicCard": card}
                ]
            },
        })

    outputs = []
    if valid_image:
        outputs.append({
            "simpleImage": {
                "imageUrl": image_url,
                "altText": alt_text,
            }
        })
    outputs.append({"simpleText": {"text": msg}})
    return jsonify({
        "version": "2.0",
        "template": {
            "outputs": outputs
        },
    })


def handle_command(user_id: str, utterance: str) -> tuple[str, str | None, str | None]:
    u = get_user(user_id, auto_save=True)
    text = (utterance or "").strip()
    if not text:
        return (
            "명령어: 내정보, 이름변경, 무기교체, 검감정, 보급, 검강화, 약탈 [영지], 전쟁 [상대이름], 영지, /지도, 미션",
            None,
            None,
        )

    parts = text.split()
    cmd = parts[0]
    arg = " ".join(parts[1:]).strip() if len(parts) > 1 else None

    if cmd == "내정보":
        owned = get_owned_territories(user_id)
        owned_str = ", ".join(owned) if owned else "없음"
        return (
            f"[{u['name']}] ({u['faction']}국) 전투력: {calc_combat_power(user_id, u)}\n"
            f"자금: {u['gold']} | 병력: {u['troops']}\n"
            f"무기: {u['sword_name']} +{u['sword_level']} ({u['sword_tier']}티어)\n"
            f"보유 영지({len(owned)}): {owned_str}\n"
            f"남은 횟수 - 보급 {u['supply_left']}/3 | 약탈 {u['raid_left']}/3 | 전쟁 {u['war_left']}/3\n"
            f"기여 점수: {u['mission_score']}"
        ), None, None

    if cmd == "이름변경":
        old_name = u["name"]
        u["name"] = pick_random_name()
        save_state()
        return f"이름이 변경되었습니다: [{old_name}] → [{u['name']}]", None, None

    if cmd == "무기교체":
        if arg and arg in WEAPON_TYPES:
            u["sword_name"] = arg
        else:
            candidates = [w for w in WEAPON_TYPES if w != u["sword_name"]]
            u["sword_name"] = random.choice(candidates)
        u["sword_level"] = 0
        save_state()
        lore = get_weapon_lore(u["sword_name"], u["sword_level"])
        return (
            f"[{u['name']}] 무기를 [{u['sword_name']}] (+0)으로 교체했습니다.\n"
            f"{lore}"
        ), get_weapon_image(u["sword_name"], 1), None

    if cmd == "검감정":
        lv = u["sword_level"]
        lore = get_weapon_lore(u["sword_name"], lv)
        img = get_weapon_image(u["sword_name"], max(1, lv))
        return f"🔍 [{u['sword_name']} +{lv}]\n{lore}", img, None

    if cmd == "보급":
        if u["supply_left"] <= 0:
            return "이번 주기 보급 횟수(3/3)를 모두 사용했습니다.", None, None
        u["supply_left"] -= 1
        u["gold"] += 500
        u["troops"] += 200
        save_state()
        return (
            f"[{u['name']}] 보급 완료! (+자금 500, +병력 200)\n"
            f"현재 자금: {u['gold']} | 병력: {u['troops']}\n"
            f"남은 보급 횟수: {u['supply_left']}/3"
        ), None, None

    if cmd == "검강화":
        lv = u["sword_level"]
        if lv >= 20:
            lore = get_weapon_lore(u["sword_name"], 20)
            return f"이미 최대 강화(+20)에 도달했습니다: {u['sword_name']} +20\n{lore}", get_weapon_image(u["sword_name"], 20), None

        cost = 200 + lv * 100
        if u["gold"] < cost:
            return f"자금이 부족합니다. 필요 자금: {cost} (보유: {u['gold']})", None, None

        u["gold"] -= cost
        s_rate, m_rate, _ = ENHANCE_TABLE.get(lv, (5.0, 55.0, 40.0))
        roll = random.uniform(0, 100)

        if roll < s_rate:
            u["sword_level"] += 1
            new_lv = u["sword_level"]
            save_state()
            lore = get_weapon_lore(u["sword_name"], new_lv)
            img = get_weapon_image(u["sword_name"], new_lv)
            return (
                f"⚔️ 강화 성공! (성공 {s_rate}%)\n"
                f"{u['sword_name']} +{lv} → +{new_lv}\n"
                f"{lore}\n"
                f"남은 자금: {u['gold']}"
            ), img, None

        if roll < s_rate + m_rate:
            save_state()
            lore = get_weapon_lore(u["sword_name"], lv)
            img = get_weapon_image(u["sword_name"], max(1, lv))
            return (
                f"🛡️ 강화 유지! (성공 {s_rate}% / 유지 {m_rate}%)\n"
                f"{u['sword_name']} +{lv} 그대로 유지\n"
                f"{lore}\n"
                f"남은 자금: {u['gold']}"
            ), img, None

        u["sword_level"] = 0
        save_state()
        return (
            f"💥 강화 실패 — 무기 파괴! ({u['sword_name']} +{lv} → +0)\n"
            f"장군님, 이 검은 산산조각 나 다시 초심부터 벼려야 할 상태입니다.\n"
            f"남은 자금: {u['gold']}"
        ), None, None

    if cmd in ("영지", "/지도", "지도"):
        lines = ["🗺️ [영지 15곳 현황]"]
        for name, t in TERRITORIES.items():
            oid = t.get("owner_id")
            owner_label = USERS[oid]["name"] if oid in USERS else "무주"
            lines.append(f"• {name}({t['tier']}): {owner_label}")
        return "\n".join(lines), TERRITORY_MAP_IMAGE_URL, get_map_url()

    if cmd == "약탈":
        if u["raid_left"] <= 0:
            return "이번 주기 약탈 횟수(3/3)를 모두 사용했습니다.", None, None
        if not arg or arg not in TERRITORIES:
            return f"올바른 영지를 입력해 주세요. 예) 약탈 형주\n영지 목록: {', '.join(TERRITORIES.keys())}", None, None
        u["raid_left"] -= 1
        t = TERRITORIES[arg]
        reward = 300 if t["tier"] == "산" else (450 if t["tier"] == "일반영지" else 700)
        u["gold"] += reward
        save_state()
        return (
            f"[{u['name']}] → [{arg}({t['tier']})] 약탈 성공! (+자금 {reward})\n"
            f"현재 자금: {u['gold']} | 남은 약탈 횟수: {u['raid_left']}/3"
        ), None, None

    if cmd == "전쟁":
        if u["war_left"] <= 0:
            return "이번 주기 전쟁 횟수(3/3)를 모두 사용했습니다.", None, None
        if not arg:
            active_names = [d["name"] for uid, d in USERS.items() if uid != user_id]
            hint = ", ".join(active_names) if active_names else "전쟁 가능한 다른 유저가 아직 없습니다."
            return f"전쟁할 상대 이름을 입력해 주세요. 예) 전쟁 {active_names[0] if active_names else '상대이름'}\n상대 목록: {hint}", None, None

        target_id, target = find_target_user(arg)
        if not target_id or not target:
            return f"'{arg}' 유저를 찾을 수 없습니다.", None, None
        if target_id == user_id:
            return "자기 자신과는 전쟁할 수 없습니다.", None, None

        u["war_left"] -= 1
        my_power = calc_combat_power(user_id, u)
        enemy_power = calc_combat_power(target_id, target)
        my_roll = my_power * random.uniform(0.85, 1.15)
        enemy_roll = enemy_power * random.uniform(0.85, 1.15)

        if my_roll >= enemy_roll:
            enemy_owned = get_owned_territories(target_id)
            loot_loss = min(target["gold"], 300)
            target["gold"] -= loot_loss
            u["gold"] += loot_loss
            u["mission_score"] += 25
            FACTION_SCORES[u["faction"]] += 25

            captured = False
            if enemy_owned:
                stolen = random.choice(enemy_owned)
                TERRITORIES[stolen]["owner_id"] = user_id
                terr_msg = f"상대 영지 [{stolen}] 점령!"
                captured = True
            else:
                neutral = [n for n, t in TERRITORIES.items() if t.get("owner_id") is None]
                if neutral:
                    claimed = random.choice(neutral)
                    TERRITORIES[claimed]["owner_id"] = user_id
                    terr_msg = f"무주 영지 [{claimed}] 점령!"
                    captured = True
                else:
                    terr_msg = "뺏을 수 있는 영지가 없어 자금만 약탈했습니다."

            save_state()
            msg = (
                f"⚔️ 전쟁 승리! [{u['name']}] vs [{target['name']}]\n"
                f"전투력: {my_power} vs {enemy_power}\n"
                f"{terr_msg} (+자금 {loot_loss}, +기여점수 25)\n"
                f"남은 전쟁 횟수: {u['war_left']}/3"
            )
            return msg, (TERRITORY_MAP_IMAGE_URL if captured else None), (get_map_url() if captured else None)

        my_owned = get_owned_territories(user_id)
        loss_troops = min(u["troops"], 150)
        u["troops"] -= loss_troops
        target["mission_score"] += 20
        FACTION_SCORES[target["faction"]] += 20

        if my_owned:
            lost = random.choice(my_owned)
            TERRITORIES[lost]["owner_id"] = target_id
            lost_msg = f"패배 대가로 내 영지 [{lost}]를 [{target['name']}]에게 잃었습니다!"
        else:
            lost_msg = "보유 영지가 없어 병력만 손실했습니다."

        save_state()
        return (
            f"💥 전쟁 패배... [{u['name']}] vs [{target['name']}]\n"
            f"전투력: {my_power} vs {enemy_power}\n"
            f"{lost_msg} (-병력 {loss_troops})\n"
            f"남은 전쟁 횟수: {u['war_left']}/3"
        ), None, None

    if cmd == "미션":
        u["mission_score"] += 10
        FACTION_SCORES[u["faction"]] += 10
        save_state()
        return (
            f"[{u['name']}] ({u['faction']}국) 미션 달성! (+10점)\n"
            f"위: {FACTION_SCORES['위']} | 촉: {FACTION_SCORES['촉']} | 오: {FACTION_SCORES['오']}"
        ), None, None

    return (
        "알 수 없는 명령어입니다. (내정보, 이름변경, 무기교체, 검감정, 보급, 검강화, 약탈 [영지], 전쟁 [상대이름], 영지, /지도, 미션)",
        None,
        None,
    )


@app.route("/", methods=["GET"])
def health():
    return "Samguk Bot Server is running!", 200


@app.route("/지도", methods=["GET"])
@app.route("/map", methods=["GET"])
def territory_map():
    view_territories = {}
    for name, t in TERRITORIES.items():
        oid = t.get("owner_id")
        owner_label = USERS[oid]["name"] if oid in USERS else "무주"
        view_territories[name] = {
            "tier": t["tier"],
            "owner_label": owner_label,
        }
    return render_template_string(
        MAP_HTML,
        territories=view_territories,
        scores=FACTION_SCORES,
        map_image_url=TERRITORY_MAP_IMAGE_URL,
    )


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}
    user_req = data.get("userRequest", {})
    utterance = user_req.get("utterance", "")
    user_id = (user_req.get("user") or {}).get("id", "guest_user")
    reply, img_url, map_url = handle_command(user_id, utterance)
    return kakao_response(reply, img_url, map_url=map_url)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
