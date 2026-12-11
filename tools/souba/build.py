"""武蔵小杉マンション相場帳 ビルドスクリプト

data/*.csv と templates/ から静的サイトを生成します。
数値の集計はすべてここで行い、HTML本文に書き出します（検索エンジンとAIが読めるように）。
ブラウザ側の assets/app.js は、地図・グラフ・査定の目安・比較・計算・フォームだけを担当します。

使い方：
  python3 build.py                                   # speard.jp/souba/ 用に dist/ へ出力（公開は GitHub Actions が souba/ に出力）
  python3 build.py --out DIR --origin https://speard.jp --base /souba/   # speard.jp/souba/ 用
"""
import re
import csv
import datetime as dt
import hashlib
import json
import math
import shutil
import statistics
import urllib.parse
import unicodedata
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

# ---- ここを編集 ------------------------------------------------------------
SITE = {
    "name": "武蔵小杉マンション相場帳",
    "tagline": "武蔵小杉のマンション、棟ごとの相場と売却価格",
    "origin": "https://speard.jp",
    "base": "/souba/",
    "speard_url": "https://speard.jp/",
    "line_url": "https://line.me/R/ti/p/%40xef5208i",
    "form_endpoint": "https://formsubmit.co/ajax/info@speard.jp",
    "ga_id": "G-VZ45Q8VCWE",
    "gsc_verification": "",   # Google Search Console の HTMLタグ認証の content 値
    "company": "株式会社スピアード",
    "address": "東京都港区南青山2丁目2番8号 DFビル10F",
    "tel": "050-7109-3701",
    "email": "info@speard.jp",
    "license": "東京都知事（1）第112752号",
    "association": "",        # 所属団体名と公正取引協議会加盟の旨。入れるとフッターに出る
    "founded": "2025年6月",
    "updated": "2026-11-11",  # ページを更新した日（YYYY-MM-DD）。data/news.csv にこれより新しい日付があれば、そちらを使う
    # 会員機能（売出・値下げ通知、自宅価格ウォッチ、会員限定データ）の受付先。
    # Google Apps Script をウェブアプリとして公開したURL（https://script.google.com/macros/s/…/exec）を入れる。
    # 空のあいだは登録内容を form_endpoint（メール）で受け付け、マイページは「準備中」と表示する。
    # Google マップ（地図ページ・棟ページ）。Google Cloud の Maps JavaScript API キー（speard.jp だけで使えるよう制限したもの）。
    # 空のあいだは、地図ページは国土地理院の淡色地図、棟ページは Google マップの埋め込み（キー不要）で表示する。
    "gmaps_key": "",
    "member_api": "https://script.google.com/macros/s/AKfycbzIq_q22txCkksBid6A3lkMssmtOWhd8WVS39NPsKSd8D7TRpulke_YMTe3WTCbyJ3U/exec",
}
RECENT_QUARTERS = 8        # 棟ごとの相場に使う期間（2年）
MIN_TSUBO = 100            # これ未満の坪単価（万円）は特殊な取引とみなして除外
TOWER_FLOORS = 20          # 「タワーマンション」として集計する地上階数
COLUMNS = [                # speard.jp のコラム（id）
    "kosugi-sagashikata", "kosugi-uridoki", "park-city-kosugi-baikyaku", "kosugi-tawaman-uru", "tawaman-kakaku-sa", "tedori-keisan", "shinchiku-kaikae", "chikugo-tawaman",
]
TOWN_FACTS = [             # 出典を確認済みの街のデータ
    ("駅の利用者", "JR武蔵小杉駅の1日平均乗車人員 113,452人", "2024年度・JR東日本"),
    ("人口の見通し", "中原区の人口のピークは2040年頃", "川崎市将来人口推計"),
    ("新築の供給", "ザ・パークハウス 武蔵小杉タワーズ 1,438戸", "2027年9月・2028年5月竣工予定・売主発表"),
    ("交通", "JR横須賀線・湘南新宿ライン・南武線、東急東横線・目黒線", "新横浜へも直通"),
]
# 駅に乗り入れる路線（棟ページの交通欄に全路線を出す）
STATION_LINES = {
    "武蔵小杉": "JR南武線・横須賀線・湘南新宿ライン・相鉄線直通、東急東横線・目黒線",
    "新丸子": "東急東横線・目黒線",
    "向河原": "JR南武線",
}
STATION_SLUG = {"武蔵小杉": "musashikosugi", "新丸子": "shinmaruko", "向河原": "mukaigawara"}
TOWN_SLUG = {"小杉町": "kosugimachi", "新丸子東": "shinmarukohigashi", "中丸子": "nakamaruko", "市ノ坪": "ichinotsubo",
             "丸子通": "marukodori", "今井上町": "imaikamicho", "下沼部": "shimonumabe"}
# ブランド（マンション名に含まれる語）。2棟以上あるものだけ一覧ページを作る
BRANDS = [("パークシティ", "park-city"), ("リエトコート", "lietocourt"), ("シティハウス", "citihouse"), ("シティタワー", "city-tower"),
          ("ザ・パークハウス", "the-parkhouse"), ("プラウド", "proud"), ("ドレッセ", "dresser"), ("ジオ", "geo"), ("クレストフォルム", "crestforme")]
SIZE_BANDS = [("50㎡未満", 0, 50), ("50〜69㎡", 50, 70), ("70〜89㎡", 70, 90), ("90㎡以上", 90, 9999)]
MIN_N = 3                  # 区分ごとの表は、件数がこれ未満なら数字を出さない
GLOSSARY = [             # 用語集（/glossary/）。法令の数値は出典を確認したものだけ書く
    ("坪単価", "価格を専有面積の坪数で割った値です。1坪は約3.3㎡で、このサイトでは「価格 ÷（専有面積 × 0.3025）」で計算しています。広さの違う部屋の価格を同じ物差しで比べるときに使います。"),
    ("㎡単価", "価格を専有面積（㎡）で割った値です。坪単価を3.3058で割った値と同じです。"),
    ("中央値", "数値を小さい順に並べたときに真ん中に来る値です。一部の高い取引や安い取引に引っ張られにくいため、このサイトの相場は平均ではなく中央値で示しています。"),
    ("取引価格", "国土交通省が、不動産を買った人へのアンケートで集めた価格です。個別の取引が特定できないよう、面積や価格を丸めて公表されています。"),
    ("成約価格", "不動産会社が指定流通機構（レインズ）に登録した、売買が成立したときの価格です。国土交通省の不動産情報ライブラリでは2021年以降の分が公表されています。"),
    ("レインズ", "国土交通大臣が指定した不動産流通機構が運営する、不動産会社どうしの物件情報のネットワークです。売出中の物件と成約した物件の情報が登録されます。"),
    ("専有面積", "住戸のうち、所有者だけが使える部分の面積です。広告やパンフレットでは壁の中心線で測る壁芯面積、登記簿では壁の内側で測る内法面積が使われるため、登記簿の面積のほうが小さくなります。"),
    ("管理費", "共用部分の清掃・点検、管理会社への委託、共用部分の水道光熱費などに充てるため、毎月管理組合に払うお金です。"),
    ("修繕積立金", "外壁や屋上、給排水管、エレベーターなどの計画的な修繕に備えて、毎月管理組合に積み立てるお金です。長期修繕計画にもとづいて、段階的に値上げされることがあります。"),
    ("長期修繕計画", "マンションの修繕の時期・内容・費用を、おおむね30年以上の期間で見通した計画です。修繕積立金の額はこの計画をもとに決まります。購入前に、計画と積立金の残高を確認します。"),
    ("大規模修繕", "外壁の補修、屋上の防水、鉄部の塗装などをまとめて行う工事です。足場を組むため、工事中は眺望やバルコニーの使用が制限されます。"),
    ("免震構造", "建物と地盤のあいだに積層ゴムなどの免震装置を入れ、地震の揺れが建物に伝わりにくくする構造です。"),
    ("制震構造", "建物の中にダンパーなどの制震装置を組み込み、地震の揺れのエネルギーを吸収して揺れを小さくする構造です。"),
    ("媒介契約", "不動産会社に売却や購入の仲介を頼むときに結ぶ契約です。一般媒介・専任媒介・専属専任媒介の3種類があり、契約期間は専任媒介と専属専任媒介で3か月以内です。専任媒介は2週間に1回以上、専属専任媒介は1週間に1回以上、不動産会社が売主に業務の状況を報告します。"),
    ("仲介手数料", "売買が成立したときに不動産会社に払う報酬です。上限は宅地建物取引業法で決まっており、売買価格が400万円を超える場合は「売買価格 × 3% + 6万円」に消費税を加えた額です。"),
    ("取引態様", "広告を出している不動産会社が、その取引にどの立場で関わるかの表示です。売主、代理、媒介（仲介）のいずれかで、広告に表示することが義務づけられています。"),
    ("売り先行・買い先行", "住み替えで、今の住まいの売却を先に進めるのが売り先行、次の住まいの購入を先に進めるのが買い先行です。資金計画と引越しの回数が変わります。"),
    ("譲渡所得", "不動産を売った価格から、取得費（買った価格と諸費用から建物の減価償却費を引いた額）と譲渡費用（仲介手数料など）を引いた利益です。利益が出ると、翌年の確定申告で税金を納めます。"),
    ("3,000万円の特別控除", "自分が住んでいる家（住まなくなってから3年目の年末までに売る家を含む）を売ったときに、譲渡所得から最高3,000万円を差し引ける特例です。親子や夫婦への売却などは対象外です（国税庁 No.3302）。"),
    ("返済比率", "年収に対する、住宅ローンの年間返済額の割合です。金融機関は審査でこの割合に上限を設けており、上限と審査に使う金利は金融機関ごとに違います。"),
]
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
TSUBO = 0.3025


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def read_csv(name):
    p = ROOT / "data" / name
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f)]


def q_index(q):
    y, n = q.split("Q")
    return int(y) * 4 + int(n) - 1


def q_label(q):
    y, n = q.split("Q")
    return f"{y}年{n}Q"


def quantile(vals, p):
    s = sorted(vals)
    if not s:
        return None
    i = (len(s) - 1) * p
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def man(v):
    """1億2,800万円 の形にする（10万円単位で丸め）"""
    if v is None:
        return "―"
    r = int(round(v / 10.0)) * 10
    oku, rest = divmod(r, 10000)
    if not oku:
        return f"{rest:,}万円"
    return f"{oku}億{rest:,}万円" if rest else f"{oku}億円"


def tsubo_txt(v):
    return "―" if v is None else f"{round(v):,}万円／坪"


def yen(v):
    v = str(v or "").replace(",", "").strip()
    return f"{int(float(v)):,}円" if v.replace(".", "", 1).isdigit() else v


def summarize(trs):
    ts = [t["tsubo"] for t in trs]
    if not ts:
        return None
    med = statistics.median(ts)
    ps = [t["price"] for t in trs]
    return {
        "n": len(ts), "tsubo": med, "lo": quantile(ts, 0.25), "hi": quantile(ts, 0.75), "tsubo_txt": tsubo_txt(med),
        "range_txt": f"{tsubo_txt(quantile(ts, 0.25))}〜{tsubo_txt(quantile(ts, 0.75))}",
        "p_med": statistics.median(ps), "p_med_txt": man(statistics.median(ps)),
    }


def pstats(trs):
    """湾岸マンション価格ナビと同じ見せ方：価格・坪単価・㎡単価の最小〜最大と中央値"""
    if not trs:
        return None
    ps = [t["price"] for t in trs]
    ts = [t["tsubo"] for t in trs]
    ms = [t["price"] / t["area"] for t in trs]
    return {"n": len(trs),
            "p_lo": min(ps), "p_hi": max(ps), "p_med": statistics.median(ps),
            "t_lo": min(ts), "t_hi": max(ts), "t_med": statistics.median(ts),
            "m_lo": min(ms), "m_hi": max(ms), "m_med": statistics.median(ms)}


def sparkline(vals, w=240, h=48):
    """四半期の中央値の折れ線を、軽いSVGのパスにする（欠けた四半期は飛ばして結ぶ）"""
    pts = [(i, v) for i, v in enumerate(vals) if v is not None]
    if len(pts) < 2:
        return None
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    span = (hi - lo) or 1
    n = len(vals) - 1 or 1
    xy = [(round(i / n * (w - 6) + 3, 1), round(h - 4 - (v - lo) / span * (h - 10), 1)) for i, v in pts]
    d = "M" + " L".join(f"{x},{y}" for x, y in xy)
    return {"d": d, "end": xy[-1], "w": w, "h": h}


PRICE_BANDS = [(550, 4), (500, 3), (450, 2), (0, 1)]


def band_of(t):
    if t is None:
        return 0
    return next(b for lo, b in PRICE_BANDS if t >= lo)


def km(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lng"], b["lat"], b["lng"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def hira(t):
    """検索用の読み：カタカナをひらがなにし、よく出る漢字を読みに直す"""
    import unicodedata
    t = unicodedata.normalize("NFKC", t or "").lower()
    for k, v in (("武蔵小杉", "むさしこすぎ"), ("新丸子", "しんまるこ"), ("多摩川", "たまがわ"), ("小杉", "こすぎ"), ("ヴェ", "べ"), ("ヴァ", "ば"), ("ヴィ", "び"), ("ヴ", "ぶ")):
        t = t.replace(k, v)
    t = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in t)
    return re.sub(r"[\s・　\-]", "", t)


AREA_BANDS = [("55㎡未満", 0, 55), ("55〜70㎡未満", 55, 70), ("70〜85㎡未満", 70, 85), ("85㎡以上", 85, 999)]


def era_points(year):
    if year >= 2024:
        return ["引渡しまでの期間と、入居開始前後に同じ建物で売出が重なる可能性", "管理費・修繕積立金の当初額と、長期修繕計画での増額の予定"]
    if year <= 2010:
        return ["2回目の大規模修繕に向けた計画と、修繕積立金の水準", "給排水・機械式駐車場・エレベーターなど設備更新の時期"]
    if year <= 2016:
        return ["1回目の大規模修繕の実施時期と内容", "大規模修繕の後に修繕積立金が改定されたかどうか"]
    return ["段階的に上がる修繕積立金の改定スケジュール", "1回目の大規模修繕の予定時期と資金計画"]


def data_points(b, ranked, town, buildings):
    """取引データと物件概要から、棟の特徴を「アピールポイント」「ウィークポイント」に分けて書き出す。
    事実と数字だけで書く（推測・将来の予想・断定的な評価は入れない）。"""
    good, weak = [], []
    if b["members"]:   # 合算の注記は最初に出す（件数・相場の読み方に関わるため）
        weak.append(f"国土交通省のデータでは{'・'.join(b['members'])}と区別できないため、相場は合わせた値")
    s, n = b["stats"], len(ranked)
    walk, units = int(b["徒歩分"]), int(b["総戸数"])
    walks = sorted(int(o["徒歩分"]) for o in buildings)
    if walk <= 2:
        good.append(f"{b['最寄駅']}駅から徒歩{walk}分。掲載マンションの中でも駅に近い")
    elif walk >= 8:
        weak.append(f"{b['最寄駅']}駅から徒歩{walk}分。掲載棟の多くは徒歩{walks[len(walks) // 2]}分以内")
    if b["struct"] == "免震":
        good.append("免震構造（揺れを建物に伝えにくくする構造）")
    if s:
        r = b["rank"]
        if r <= 3:
            good.append(f"直近2年の坪単価{s['tsubo_txt']}は、掲載{n}棟中{r}位")
        elif r > n - 3:
            weak.append(f"直近2年の坪単価{s['tsubo_txt']}は、掲載{n}棟中{r}位。同じエリアの上位棟との差は{round(ranked[0]['stats']['tsubo'] - s['tsubo'])}万円／坪")
        if s["n"] >= 40 and not b["members"]:
            good.append(f"直近2年の取引が{s['n']}件と多く、相場をつかみやすい")
        elif s["n"] < 12:
            weak.append(f"直近2年の取引は{s['n']}件。件数が少なく、相場の数字がぶれやすい")
    if b["age"] is not None:
        if b["age"] <= 8:
            good.append(f"築{b['age']}年。掲載棟の中では新しい")
        elif b["age"] >= 15:
            weak.append(f"築{b['age']}年。大規模修繕の実施状況と修繕積立金の水準は、売買の前に確認が必要")
    if units >= 600:
        weak.append(f"総戸数{units}戸。同じ建物で売出が重なると、価格を比べられやすい")
    if b["pre"]:
        weak.append("竣工前のため、中古の取引データはまだない")
    return {"アピール": good[:4], "ウィーク": weak[:4]}


def ogp_image(path, title, sub, big=None, bg=None):
    """OGP画像（1200x630）を作る。日本語フォントがない環境では作らない（既存の画像を使う）"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    fonts = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
    if not all(Path(f).exists() for f in fonts):
        return False
    fb = lambda s: ImageFont.truetype(fonts[0], s, index=0)
    fr = lambda s: ImageFont.truetype(fonts[1], s, index=0)
    navy, gold = (18, 41, 84), (199, 163, 77)
    if bg and Path(bg).exists():
        im = Image.open(bg).convert("RGB")
        r = max(1200 / im.width, 630 / im.height)
        im = im.resize((round(im.width * r), round(im.height * r)))
        im = im.crop(((im.width - 1200) // 2, (im.height - 630) // 2, (im.width - 1200) // 2 + 1200, (im.height - 630) // 2 + 630))
        shade = Image.new("RGB", (1200, 630), navy)
        im = Image.blend(im, shade, 0.62)
    else:
        im = Image.new("RGB", (1200, 630), navy)
    d = ImageDraw.Draw(im)
    d.rectangle([72, 96, 72 + 64, 100], fill=gold)
    size = 64 if len(title) <= 16 else 54 if len(title) <= 20 else 44
    d.text((72, 124), title, font=fb(size), fill="white")
    d.text((72, 124 + size + 22), sub, font=fr(30), fill=(220, 226, 238))
    if big:
        d.text((72, 360), big, font=fb(92), fill="white")
    d.text((72, 548), "武蔵小杉マンション相場帳｜運営 株式会社スピアード", font=fr(26), fill=(200, 208, 222))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=86, optimize=True)
    return True


def build(out_dir, origin, base):
    SITE["origin"], SITE["base"] = origin.rstrip("/"), base
    buildings = read_csv("buildings.csv")
    comments = read_csv("comments.csv")
    ads = [a for a in read_csv("ads.csv") if a["有効"].strip() == "1" and a["リンクURL"].strip()]
    area_rows = read_csv("area_quarterly.csv")
    photos = read_csv("photos.csv")
    try:  # 画像の幅と高さ（img に書いておくと、読み込み中にレイアウトがずれない）
        from PIL import Image
        SITE["img_dims"] = {p.stem: Image.open(p).size for p in (ROOT / "assets" / "img").glob("*.jpg")}
    except Exception:
        SITE["img_dims"] = {}
    news = sorted(read_csv("news.csv"), key=lambda r: r["日付"], reverse=True)
    if news and news[0]["日付"] > SITE["updated"]:
        SITE["updated"] = news[0]["日付"]

    trades = []
    for r in read_csv("trades.csv"):
        price, area = float(r["価格"]), float(r["面積"])
        if area < 15 or price <= 0:
            continue
        t = price / (area * TSUBO)
        if t < MIN_TSUBO:
            continue
        trades.append({**r, "key": f'{r["地区"]}|{r["建築年"]}', "price": price, "area": area, "tsubo": t, "qi": q_index(r["時期"])})

    latest_q = max(r["時期"] for r in area_rows)
    latest_i = q_index(latest_q)
    recent_from = latest_i - RECENT_QUARTERS + 1
    quarters = sorted({r["時期"] for r in area_rows}, key=q_index)
    def q_months(i, end=False):
        y, q = divmod(i, 4)
        return f"{y}年{q * 3 + (3 if end else 1)}月"
    period = f"{q_months(recent_from)}〜{q_months(latest_i, end=True)}"
    spark_q = quarters[-20:]  # カードの小さな推移は直近5年

    photo_by = {}
    for p in photos:
        for bid in p["building_id"].split("|"):
            if bid:
                photo_by.setdefault(bid, p)
    hero_photo = next((p for p in photos if p["key"] == "skyline"), None)

    # 棟ごとの集計
    for b in buildings:
        b["key"] = f'{b["取引地区"]}|{b["取引建築年"]}' if b["取引地区"] else ""
        b["year"] = int(b["竣工年月"][:4])
        b["pre"] = b["竣工年月"][:7] > SITE["updated"][:7]   # 更新日の時点で竣工前か
        y_, m_ = b["竣工年月"].split("-")[:2]
        b["built_txt"] = b.get("竣工表記", "").strip() or f"{y_}年{int(m_)}月" + ("竣工予定" if b["pre"] else "竣工")
        b["town"] = re.sub(r"\d+丁目.*$", "", b["所在地"].replace("川崎市中原区", ""))
        b["brand"] = next((n for n, _ in BRANDS if n in b["マンション名"]), "")
        b["lines_all"] = STATION_LINES.get(b["最寄駅"], b["路線"])
        b["age"] = None if b["pre"] else max(0, dt.date.fromisoformat(SITE["updated"]).year - b["year"])
        b["nodata_short"] = "竣工前" if b["pre"] else "集計中"
        b["nodata_txt"] = ("竣工前のため、中古の取引データはまだありません。" if b["pre"]
                           else "国土交通省の取引データで、この建物に当てはまる取引がまだ集計できていません。")
        mine = [t for t in trades if b["key"] and t["key"] == b["key"]]
        recent = [t for t in mine if t["qi"] >= recent_from]
        b["stats"] = summarize(recent)
        # 上昇率：直近2年とその前2年の坪単価中央値の比較（どちらも件数が少ない棟は出さない）
        prior = [t for t in mine if recent_from - RECENT_QUARTERS <= t["qi"] < recent_from]
        b["growth"] = None
        if b["stats"] and len(recent) >= MIN_N and len(prior) >= MIN_N:
            pm = statistics.median([t["tsubo"] for t in prior])
            if pm > 0:
                b["growth"] = {"pct": (b["stats"]["tsubo"] / pm - 1) * 100, "now": b["stats"]["tsubo"], "prior": pm,
                               "n_now": len(recent), "n_prior": len(prior)}
        b["closed"] = pstats([t for t in recent if t["種別"] == "成約価格"])
        b["traded"] = pstats([t for t in recent if t["種別"] == "取引価格"])
        b["plot"] = {"成約価格": [], "取引価格": []}
        for t in mine:
            y, qq = t["時期"].split("Q")
            b["plot"].setdefault(t["種別"], []).append({"x": round(int(y) + (int(qq) - 0.5) / 4, 3), "y": round(t["tsubo"]), "a": round(t["area"]), "p": round(t["price"])})
        b["bands"] = []
        for label, lo, hi in AREA_BANDS:
            g = [t for t in recent if lo <= t["area"] < hi]
            s = summarize(g)
            b["bands"].append({"label": label, "n": len(g), "tsubo_txt": s["tsubo_txt"] if s else "―",
                               "price_txt": man(statistics.median([t["price"] for t in g])) if g else "―"})
        # 広さ別・間取り別・年ごとの集計（件数が少ない区分は数字を出さない）
        b["sizes"] = []
        for label, lo, hi in SIZE_BANDS:
            g = [t for t in recent if lo <= t["area"] < hi]
            b["sizes"].append({"label": label, "n": len(g), "st": pstats(g) if len(g) >= MIN_N else None})
        pl = {}
        for t in recent:
            k = unicodedata.normalize("NFKC", t["間取り"] or "").strip()
            if k:
                pl.setdefault(k, []).append(t)
        b["plans"] = [{"label": k, "n": len(g), "st": pstats(g)} for k, g in sorted(pl.items(), key=lambda kv: -len(kv[1])) if len(g) >= MIN_N]
        yr = {}
        for t in mine:
            yr.setdefault(t["時期"][:4], []).append(t)
        b["years"] = [{"y": y, "n": len(g), "closed": sum(1 for t in g if t["種別"] == "成約価格"), "traded": sum(1 for t in g if t["種別"] == "取引価格"),
                       "t_med": statistics.median([t["tsubo"] for t in g]) if len(g) >= MIN_N else None,
                       "p_med": statistics.median([t["price"] for t in g]) if len(g) >= MIN_N else None,
                       "partial": y == latest_q[:4] and not latest_q.endswith("Q4")} for y, g in sorted(yr.items(), reverse=True)]
        # 買う場合・売る場合の目安（計算の前提はページに明記する）
        def monthly(price_man, rate_pct, years=35):
            r, n = rate_pct / 100 / 12, years * 12
            return price_man * r / (1 - (1 + r) ** -n)
        def fee_cap(price_man):   # 仲介手数料の上限（税込・万円）。400万円超の速算式
            return (price_man * 0.03 + 6) * 1.1
        allp = pstats(recent)
        b["buy_guide"] = [{"label": lab, "n": st["n"], "p": st["p_med"], "m1": monthly(st["p_med"], 0.8), "m2": monthly(st["p_med"], 1.5), "fee": fee_cap(st["p_med"])}
                          for lab, st in ([("全体", allp)] if allp else []) + [(z["label"], z["st"]) for z in b["plans"][:4]]]
        sp = (b.get("closed") or {}).get("p_med") if b.get("closed") else (allp["p_med"] if allp else None)
        b["sell_guide"] = {"p": sp, "fee": fee_cap(sp), "net": sp - fee_cap(sp), "closed": bool(b.get("closed"))} if sp else None
        b["all_cases"] = [{"q": q_label(t["時期"]), "kind": t["種別"].replace("価格", ""), "area": round(t["area"]), "plan": unicodedata.normalize("NFKC", t["間取り"] or ""),
                           "price": round(t["price"]), "tsubo": round(t["tsubo"])} for t in sorted(mine, key=lambda t: (-t["qi"], -t["tsubo"]))]
        b["q_table"] = [{"q": q_label(q), "n": len(g2), "med": round(statistics.median(g2))}
                        for q in reversed(quarters) for g2 in [[t["tsubo"] for t in mine if t["時期"] == q]] if g2]
        b["cases"] = [{"q": q_label(t["時期"]), "kind": t["種別"].replace("価格", ""), "area": f'{t["area"]:.0f}㎡',
                       "plan": unicodedata.normalize("NFKC", t["間取り"] or "―"), "price": man(t["price"]), "tsubo": tsubo_txt(t["tsubo"])}
                      for t in sorted(recent, key=lambda t: (-t["qi"], -t["tsubo"]))[:10]]
        g = {}
        for t in mine:
            g.setdefault(t["時期"], []).append(t["tsubo"])
        b["chart"] = [round(statistics.median(g[q])) if q in g and len(g[q]) >= 3 else None for q in quarters]
        b["spark"] = sparkline([round(statistics.median(g[q])) if q in g and len(g[q]) >= 3 else None for q in spark_q])
        b["comments"] = {"アピール": [c["内容"] for c in comments if c["building_id"] == b["id"] and c["区分"] == "アピール"],
                         "ウィーク": [c["内容"] for c in comments if c["building_id"] == b["id"] and c["区分"] == "ウィーク"]}
        b["points"] = era_points(b["year"])
        b["url"] = f'{SITE["base"]}mansion/{b["slug"]}/'
        b["walk_txt"] = f'{b["路線"]}「{b["最寄駅"]}」駅 徒歩{b["徒歩分"]}分'
        b["lat"], b["lng"] = float(b["緯度"]), float(b["経度"])
        b["struct"] = b.get("構造種別", "").strip()
        b["band"] = band_of(b["stats"]["tsubo"] if b["stats"] else None)
        b["short"] = b["略称"]
        b["photo"] = photo_by.get(b["id"])
        b["tower"] = int(b["地上階数"]) >= TOWER_FLOORS
    # speard.jp の成約実績（/results/<slug>/）がある棟は、棟ページから実績ページへつなぐ
    norm = lambda t: re.sub(r"[\s・　]", "", t or "")
    res_path = REPO / "results" / "manifest.json"
    res_list = json.loads(res_path.read_text(encoding="utf-8")).get("results", []) if res_path.exists() else []
    for b in buildings:
        hit = next((x for x in res_list if x.get("building") and norm(x["name"]) == norm(b["マンション名"])), None)
        b["result"] = {"url": f'{SITE["speard_url"]}results/{hit.get("slug") or hit["id"]}/', "floor": hit.get("floor", "")} if hit else None
    BUILDING_COLUMNS = {"パークシティ": "park-city-kosugi-baikyaku"}   # 棟名に含まれる語 → 棟ページで案内するコラム
    mf = REPO / "columns" / "manifest.json"
    col_by = {c["id"]: c for c in json.loads(mf.read_text(encoding="utf-8"))["columns"]} if mf.exists() else {}
    for b in buildings:
        cid = next((v for k, v in BUILDING_COLUMNS.items() if k in b["マンション名"]), "kosugi-uridoki")
        b["column"] = {"title": col_by[cid]["title"], "url": f'{SITE["speard_url"]}columns/{cid}/'} if cid in col_by else None
    for b in buildings:
        b["members"] = [o["マンション名"] for o in buildings if o["key"] and o["key"] == b["key"] and o["id"] != b["id"]]
        near = sorted((o for o in buildings if o["id"] != b["id"]), key=lambda o: km(b, o))[:5]
        # 同じ駅で築年が近い棟（坪単価の中央値つき）
        b["similar"] = sorted((o for o in buildings if o["id"] != b["id"] and o["最寄駅"] == b["最寄駅"] and not o["pre"] and o.get("stats")),
                              key=lambda o: (abs(o["year"] - b["year"]), km(b, o)))[:3]
        b["near"] = [{"b": o, "m": round(km(b, o) * 1000 / 10) * 10,
                      "diff": (o["stats"]["tsubo"] - b["stats"]["tsubo"]) if (o["stats"] and b["stats"]) else None} for o in near]

    # 自社の売出物件（data/listings.csv）。自社で媒介を受けた物件、または元付業者と売主の掲載承諾がある物件だけを入れる。
    # 他社サイト・ポータルからの転載や自動取得はしない。次回更新予定日を過ぎた行は、おとり広告を防ぐため出さない。
    by_id = {b["id"]: b for b in buildings}
    upd = dt.date.fromisoformat(SITE["updated"])
    listings = []
    for r in read_csv("listings.csv"):
        if r.get("有効", "").strip() != "1":
            continue
        b = by_id.get(r["building_id"].strip())
        need = ("価格", "専有面積", "間取り", "所在階", "取引態様", "情報更新日", "次回更新予定日")
        miss = [k for k in need if not r.get(k, "").strip()]
        if not b or miss:
            print(f'  売出物件 {r.get("id")} を出しません：{"棟IDが不明" if not b else "未記入 " + "・".join(miss)}')
            continue
        if dt.date.fromisoformat(r["次回更新予定日"].strip()) < upd:
            print(f'  売出物件 {r["id"]} を出しません：次回更新予定日 {r["次回更新予定日"]} を過ぎています。販売状況を確認して日付を更新してください')
            continue
        price, area = float(r["価格"]), float(r["専有面積"])
        t = price / (area * TSUBO)
        base = b["stats"]["tsubo"] if b["stats"] else None
        listings.append({
            "id": r["id"], "b": b, "status": r.get("状態", "").strip() or "販売中",
            "price_txt": man(price), "tsubo_txt": tsubo_txt(t),
            "area_txt": f"{area:.2f}㎡", "balcony": r.get("バルコニー面積", "").strip(), "plan": r["間取り"].strip(),
            "floor": r["所在階"].strip(), "dir": r.get("向き", "").strip() or "―",
            "kanri": yen(r.get("管理費", "")), "shuzen": yen(r.get("修繕積立金", "")),
            "taiyo": r["取引態様"].strip(), "updated": r["情報更新日"].strip(), "next": r["次回更新予定日"].strip(),
            "url": r.get("詳細URL", "").strip(),
            "diff": (t - base) if base else None, "diff_pct": (t / base - 1) * 100 if base else None,
        })
    # speard.jp の販売物件（properties/manifest.json）のうち、掲載マンションに当たる販売中の住戸を自動で載せる
    sys.path.insert(0, str(ROOT / "scripts"))
    import sync_listings
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date()
    have = {x["id"] for x in listings}
    for x in sync_listings.current(buildings):
        pr, b = x["p"], by_id[x["building_id"]]
        if pr["id"] in have or not pr.get("transaction_type"):
            continue
        price, area = pr["price"] / 10000, float(pr["area_m2"])
        t = price / (area * TSUBO)
        base = b["stats"]["tsubo"] if b["stats"] else None
        listings.append({
            "id": pr["id"], "b": b, "status": "販売中", "price_txt": man(price), "tsubo_txt": tsubo_txt(t),
            "area_txt": f"{area:.2f}㎡", "balcony": str(pr.get("balcony_m2") or ""), "plan": pr.get("layout", ""),
            "floor": str(pr.get("floor", "")), "dir": pr.get("direction") or "―",
            "kanri": yen(pr.get("management_fee", "")), "shuzen": yen(pr.get("repair_reserve", "")),
            "taiyo": pr["transaction_type"], "updated": today.isoformat(), "next": (today + dt.timedelta(days=14)).isoformat(),
            "url": f'{SITE["origin"]}/properties/{pr["id"]}/',
            "diff": (t - base) if base else None, "diff_pct": (t / base - 1) * 100 if base else None,
        })
    # 自社で取り扱った成約のうち、売主・買主の承諾を得たもの（data/cases_own.csv）。住戸が特定できないよう階数帯・面積帯で持つ
    own = read_csv("cases_own.csv") if (ROOT / "data" / "cases_own.csv").exists() else []
    for b in buildings:
        oc = []
        for r in own:
            if r.get("棟id") != b["id"] or not r.get("坪単価"):
                continue
            ym = (r.get("成約年月") or "").split("-")
            oc.append({"sort": r.get("成約年月", ""), "month": f"{ym[0]}年{int(ym[1])}月" if len(ym) == 2 else r.get("成約年月", ""),
                       "floor": r.get("階数帯", ""), "dir": r.get("向き", ""), "plan": r.get("間取り", ""), "area": r.get("専有面積帯", ""),
                       "tsubo": float(r["坪単価"])})
        b["own_cases"] = sorted(oc, key=lambda x: x["sort"], reverse=True)
        # 費用・共用施設など（一次資料で確認できた棟だけ記入する。空なら表示しない）
        b["cost"] = None
        try:
            k, sh = float(b.get("管理費㎡単価") or 0), float(b.get("修繕積立金㎡単価") or 0)
            if k or sh:
                b["cost"] = {"kanri": k, "shuzen": sh, "m70": round((k + sh) * 70 / 100) * 100 if k and sh else None, "asof": b.get("費用の基準", "")}
        except ValueError:
            pass

    # 掲載が終了した売出価格（data/ended.csv）。自社で扱った物件・掲載の承諾を得た物件だけ。成約価格ではない
    ended = []
    for r in read_csv("ended.csv") if (ROOT / "data" / "ended.csv").exists() else []:
        b = by_id.get(r["building_id"].strip())
        if not b or not r.get("価格", "").strip() or not r.get("専有面積", "").strip():
            continue
        price, area = float(r["価格"]), float(r["専有面積"])
        y, m = r["掲載終了月"].split("-")[:2]
        ended.append({"b": b, "month": f"{y}年{int(m)}月", "sort": r["掲載終了月"], "plan": r.get("間取り", ""), "area": f"{area:g}㎡",
                      "floor": (r.get("所在階", "").strip() + "階") if r.get("所在階", "").strip() else "―", "dir": r.get("向き", "").strip() or "―",
                      "price": price, "tsubo": price / (area * TSUBO), "kind": r.get("区分", "").strip()})
    for b in buildings:
        b["listings"] = [x for x in listings if x["b"]["id"] == b["id"]]
        b["ended"] = sorted([x for x in ended if x["b"]["id"] == b["id"]], key=lambda x: x["sort"], reverse=True)

    ranked = sorted([b for b in buildings if b["stats"]], key=lambda b: -b["stats"]["tsubo"])
    nodata = [b for b in buildings if not b["stats"]]
    for i, b in enumerate(ranked, start=1):
        b["rank"] = i
    # エリア内順位（取引件数）と、上昇率・取引件数のランキング
    by_n = sorted(ranked, key=lambda b: -b["stats"]["n"])
    for i, b in enumerate(by_n, start=1):
        b["rank_n"] = i
    rank_growth = sorted([b for b in buildings if b.get("growth")], key=lambda b: -b["growth"]["pct"])
    rank_volume = by_n
    # 売出有無・件数（data/onsale.csv）。週1回の目視確認で記録し、確認日が古い行は表示しない
    onsale_by = {}
    for r in read_csv("onsale.csv"):
        onsale_by[r.get("building_id", "").strip()] = r
    for b in buildings:
        b["onsale"] = None
        r = onsale_by.get(b["id"])
        if r and r.get("状態", "").strip() in ("あり", "なし") and r.get("確認日", "").strip():
            try:
                checked = dt.date.fromisoformat(r["確認日"].strip())
            except ValueError:
                checked = None
            if checked and (dt.date.today() - checked).days <= 21:
                b["onsale"] = {"state": r["状態"].strip(), "count": r.get("件数", "").strip(),
                               "checked": f"{checked.year}年{checked.month}月{checked.day}日"}

    # 武蔵小杉のタワーマンション全体（地上20階以上の掲載棟。同じ取引を二重に数えない）
    tower_keys = {b["key"] for b in buildings if b["tower"] and b["key"]}
    tw = [t for t in trades if t["key"] in tower_keys]
    tw_now = [t["tsubo"] for t in tw if t["qi"] >= recent_from]   # 棟ごとの相場と同じ直近2年
    town = {
        "tsubo": statistics.median(tw_now) if tw_now else None, "n": len(tw_now),
        "lo": quantile(tw_now, 0.25), "hi": quantile(tw_now, 0.75),
    }
    town["tsubo_txt"] = tsubo_txt(town["tsubo"])
    for b in buildings:
        b["dpoints"] = data_points(b, ranked, town, buildings)
        # 売出中の住戸は自社で集めず、ポータルの検索結果へ案内する（掲載内容の転載はしない）
        b["suumo_url"] = "https://suumo.jp/jj/bukken/ichiran/JJ012FC001/?" + urllib.parse.urlencode(
            {"ar": "030", "bs": "011", "ta": "14", "fw": b["マンション名"]})
    tq = {}
    for t in tw:
        tq.setdefault(t["時期"], []).append(t["tsubo"])
    tower_series = [round(statistics.median(tq[q])) if q in tq and len(tq[q]) >= 5 else None for q in quarters]
    area_series = {}
    for r in area_rows:
        area_series.setdefault(r["系列"], {})[r["時期"]] = r
    whole = area_series.get("取引価格（全体）", {})
    chart_town = {"labels": [q_label(q) for q in quarters], "series": [
        {"label": "武蔵小杉のタワーマンション", "data": tower_series},
        {"label": "武蔵小杉周辺の中古マンション全体", "data": [int(whole[q]["中央値"]) if q in whole and int(whole[q]["件数"]) >= 5 else None for q in quarters]},
    ]}

    # トップのグラフ用：タワーの年ごとの取引件数、直近2年の広さと価格
    ty = {}
    for t in tw:
        ty.setdefault(t["時期"][:4], {"成約価格": 0, "取引価格": 0})[t["種別"]] += 1
    yrs = sorted(y for y in ty if int(y) >= int(latest_q[:4]) - 9)
    bar_years = {"labels": [f"{y}年" for y in yrs], "unit": "件", "stacked": True, "sets": [
        {"label": "成約価格", "data": [ty[y]["成約価格"] for y in yrs], "color": "#e8590c"},
        {"label": "取引価格", "data": [ty[y]["取引価格"] for y in yrs], "color": "#1c7ed6"}]}
    name_by_key = {}
    for b in buildings:
        if b["key"]:
            name_by_key.setdefault(b["key"], []).append(b["マンション名"])
    scatter_town = {"成約価格": [], "取引価格": []}
    for t in tw:
        if t["qi"] >= recent_from:
            scatter_town[t["種別"]].append({"x": round(t["area"]), "y": round(t["price"]), "t": round(t["tsubo"]), "n": "・".join(name_by_key.get(t["key"], []))[:40]})

    # 探す軸ごとの一覧（町名・駅・ブランド・条件）。棟が1つしかない区分はページを作らない
    def make_group(kind, kind_label, slug, name, title, members, lead):
        keys = {b["key"] for b in members if b["key"]}
        trs = [t for t in trades if t["key"] in keys and t["qi"] >= recent_from]
        withs = sorted([b for b in members if b["stats"]], key=lambda b: -b["stats"]["tsubo"])
        return {"kind": kind, "kind_label": kind_label, "slug": slug, "name": name, "title": title, "lead": lead,
                "url": f'{SITE["base"]}{kind}/{slug}/', "members": withs + [b for b in members if not b["stats"]], "n": len(members),
                "all": pstats(trs), "closed": pstats([t for t in trs if t["種別"] == "成約価格"]),
                "t_lo": withs[-1] if withs else None, "t_hi": withs[0] if withs else None,
                "y_lo": min(b["year"] for b in members), "y_hi": max(b["year"] for b in members),
                "units": sum(int(b["総戸数"]) for b in members)}

    groups = []
    for town_name in sorted({b["town"] for b in buildings}, key=lambda t: -sum(1 for b in buildings if b["town"] == t)):
        ms = [b for b in buildings if b["town"] == town_name]
        if len(ms) >= 2 and town_name in TOWN_SLUG:
            sts = "・".join(sorted({b["最寄駅"] for b in ms}, key=lambda x: -sum(1 for b in ms if b["最寄駅"] == x)))
            groups.append(make_group("town", "町名", TOWN_SLUG[town_name], town_name, f"川崎市中原区{town_name}のマンション", ms,
                                     f"川崎市中原区{town_name}にある掲載マンション{len(ms)}棟の相場です。最寄りは{sts}駅です。"))
    for st_name in STATION_SLUG:
        ms = [b for b in buildings if b["最寄駅"] == st_name]
        if len(ms) >= 2:
            groups.append(make_group("station", "駅", STATION_SLUG[st_name], f"{st_name}駅", f"{st_name}駅のマンション", ms,
                                     f"{st_name}駅（{STATION_LINES[st_name]}）を最寄りとする掲載マンション{len(ms)}棟の相場です。"))
    for br_name, br_slug in BRANDS:
        ms = [b for b in buildings if b["brand"] == br_name]
        if len(ms) >= 2:
            devs = sorted({b["分譲会社"].split("・")[0] for b in ms})
            groups.append(make_group("brand", "ブランド", br_slug, br_name, f"{br_name}（武蔵小杉）のマンション", ms,
                                     f"武蔵小杉エリアの「{br_name}」{len(ms)}棟の相場です。分譲は{'、'.join(devs)}ほか。"))
    feats = [
        ("tower", "タワーマンション", f"武蔵小杉のタワーマンション（地上{TOWER_FLOORS}階以上）", lambda b: b["tower"], f"地上{TOWER_FLOORS}階以上の掲載マンションの相場です。"),
        ("menshin", "免震構造", "武蔵小杉の免震構造のマンション", lambda b: b["struct"] == "免震", "免震構造（建物と地盤のあいだに免震装置を入れた構造）の掲載マンションの相場です。"),
        ("seishin", "制震構造", "武蔵小杉の制震構造のマンション", lambda b: b["struct"] == "制震", "制震構造（建物に制震装置を組み込んだ構造）の掲載マンションの相場です。"),
        ("chiku-10", "築10年以内", "武蔵小杉の築10年以内のマンション", lambda b: b["age"] is not None and b["age"] <= 10, "竣工から10年以内の掲載マンションの相場です。"),
        ("chiku-11-20", "築11〜20年", "武蔵小杉の築11〜20年のマンション", lambda b: b["age"] is not None and 11 <= b["age"] <= 20, "竣工から11〜20年の掲載マンションの相場です。"),
        ("chiku-21", "築21年以上", "武蔵小杉の築21年以上のマンション", lambda b: b["age"] is not None and b["age"] >= 21, "竣工から21年以上の掲載マンションの相場です。"),
        ("eki-3", "駅徒歩3分以内", "武蔵小杉の駅徒歩3分以内のマンション", lambda b: int(b["徒歩分"]) <= 3, "最寄駅から徒歩3分以内の掲載マンションの相場です。"),
        ("500ko", "総戸数500戸以上", "武蔵小杉の総戸数500戸以上のマンション", lambda b: int(b["総戸数"]) >= 500, "総戸数500戸以上の大規模な掲載マンションの相場です。"),
    ]
    for f_slug, f_name, f_title, f_test, f_lead in feats:
        ms = [b for b in buildings if f_test(b)]
        if len(ms) >= 2:
            groups.append(make_group("feature", "条件", f_slug, f_name, f_title, ms, f_lead))
    g_by = {(g["kind"], g["name"]): g for g in groups}
    for b in buildings:
        b["groups"] = [g for g in groups if b in g["members"]]
        b["g_town"], b["g_station"], b["g_brand"] = g_by.get(("town", b["town"])), g_by.get(("station", b["最寄駅"] + "駅")), g_by.get(("brand", b["brand"]))
    group_kinds = [(k, l, [g for g in groups if g["kind"] == k]) for k, l in (("town", "町名から探す"), ("station", "駅から探す"), ("brand", "ブランドから探す"), ("feature", "条件から探す"))]

    # キーワード検索の索引（棟名・略称・別名・読み・町名・駅・ブランド・分譲会社）
    search_index = [{"id": b["id"], "n": b["マンション名"], "u": b["url"],
                     "m": f'{b["town"]}・{b["最寄駅"]}駅 徒歩{b["徒歩分"]}分・{b["year"]}年{"竣工予定" if b["pre"] else "築"}',
                     "t": round(b["stats"]["tsubo"]) if b["stats"] else None,
                     "k": " ".join(dict.fromkeys(hira(x) for x in [b["マンション名"], b["略称"], b["town"], b["最寄駅"], b["brand"], b["分譲会社"], b["所在地"]] + b.get("別名", "").split() if x))}
                    for b in buildings]
    search_groups = [{"n": g["name"], "u": g["url"], "l": g["kind_label"], "c": g["n"], "k": hira(g["name"])} for g in groups]

    rank_walk = sorted([b for b in ranked], key=lambda b: (int(b["徒歩分"]), -b["stats"]["tsubo"]))
    rank_new = sorted([b for b in ranked], key=lambda b: -b["year"])

    atlas = [{
        "id": b["id"], "name": b["マンション名"], "short": b["マンション名"], "url": b["url"], "lat": b["lat"], "lng": b["lng"], "band": b["band"],
        "t": round(b["stats"]["tsubo"]) if b["stats"] else None, "pm": round(b["stats"]["p_med"]) if b["stats"] else None,
        "lo": round(b["stats"]["lo"]) if b["stats"] else None, "hi": round(b["stats"]["hi"]) if b["stats"] else None,
        "n": b["stats"]["n"] if b["stats"] else 0, "addr": b["所在地"], "tower": b["tower"], "stn": b["最寄駅"],
        "cm": round(b["closed"]["p_med"]) if b["closed"] else None, "cn": b["closed"]["n"] if b["closed"] else 0,
        "year": b["year"], "pre": b["pre"], "nodata": b["nodata_short"], "built": b["built_txt"], "units": int(b["総戸数"]), "floors": int(b["地上階数"]),
        "walk": int(b["徒歩分"]), "line": b["路線"], "struct": b["struct"], "dev": b["分譲会社"], "mgr": b["管理会社"],
        "members": b["members"], "chart": b["chart"], "town": b["town"], "brand": b["brand"],
    } for b in buildings]
    est_fallback = {"lo": round(town["lo"]) if town["lo"] else None, "hi": round(town["hi"]) if town["hi"] else None}

    # speard.jp のコラム
    cols = []
    cp = REPO / "columns" / "manifest.json"   # speard.jp のコラム一覧をそのまま読む
    if cp.exists():
        byid = {c["id"]: c for c in json.loads(cp.read_text(encoding="utf-8"))["columns"]}
        for cid in COLUMNS:
            c = byid.get(cid)
            if c:
                cols.append({"title": c["title"], "url": f'{SITE["speard_url"]}columns/{cid}/', "img": SITE["speard_url"].rstrip("/") + c["thumb"],
                             "date": c.get("date", ""), "desc": c.get("description", "")})

    # FAQ（データから作る）
    top3 = ranked[:3]
    town_closed = pstats([t for t in tw if t["qi"] >= recent_from and t["種別"] == "成約価格"])
    faq_top = [
        ("武蔵小杉のタワーマンションの相場はいくらですか。",
         f"直近2年（{period}）の取引の坪単価の中央値は{town['tsubo_txt']}です。"
         f"棟ごとでは、最も高い{ranked[0]['マンション名']}が{ranked[0]['stats']['tsubo_txt']}、最も低い{ranked[-1]['マンション名']}が{ranked[-1]['stats']['tsubo_txt']}です（同じ期間の中央値）。"),
        ("武蔵小杉のマンションの成約価格はいくらですか。",
         (f"掲載しているタワーマンションの直近2年の成約価格は{round(town_closed['p_lo']):,}万円〜{round(town_closed['p_hi']):,}万円で、中央値は{round(town_closed['p_med']):,}万円です。" if town_closed else "")
         + "棟ごとの成約価格と取引価格は、各マンションのページにまとめています。"),
        ("武蔵小杉で坪単価が高いマンションはどこですか。",
         "直近2年の取引の中央値では、" + "、".join(f"{b['マンション名']}（{b['stats']['tsubo_txt']}）" for b in top3) + "の順です。"),
        ("このサイトの相場はどのデータを使っていますか。",
         "国土交通省の不動産情報ライブラリの取引価格・成約価格を、マンションの所在地と建築年で棟ごとに集計しています。"
         f"最新のデータは{q_label(latest_q)}分です。過去の取引価格をまとめたもので、将来の価格を示すものでも、不動産の購入や投資をすすめるものでもありません。"),
    ]

    # 出力
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copytree(ROOT / "assets", out / "assets")
    ogp_dir = ROOT / "assets" / "ogp"

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
    from markupsafe import Markup
    env.filters["oku"] = man                       # 13000 → 1億3,000万円
    env.filters["okuh"] = lambda v: Markup(re.sub(r"(億円|億|万円)", r"<i>\1</i>", man(v)))   # 単位だけ小さく見せるための印つき
    today = dt.date.fromisoformat(SITE["updated"]) if SITE["updated"] else dt.date.today()
    ver = hashlib.md5(b"".join((ROOT / "assets" / f).read_bytes() for f in ("app.js", "style.css"))).hexdigest()[:8]
    common = {
        "site": SITE, "year": today.year, "updated": f"{today.year}年{today.month}月{today.day}日", "updated_iso": today.isoformat(),
        "latest_q": q_label(latest_q), "period": period, "recent_from_q": next((q_label(q) for q in quarters if q_index(q) == recent_from), ""),
        "speard_link": SITE["speard_url"] + "?from=souba",
        "ads": ads, "ad": {a["id"]: a for a in ads}, "ver": ver, "town": town, "town_closed": town_closed, "photos": photos, "hero_photo": hero_photo,
        "groups": groups, "group_kinds": group_kinds, "news": news,
        "latest_q_months": f"{q_months(latest_i)}〜{q_months(latest_i, end=True).split('年')[1]}",
        "buildings": buildings, "listings": listings, "ranked": ranked, "nodata": nodata, "n_buildings": len(buildings), "town_facts": TOWN_FACTS,
        # アクセス数ランキング（ブラウザで GAS から順位を取り、ここの棟情報で表示する）
        "access_json": json.dumps({b["slug"]: {"name": b["マンション名"], "url": b["url"],
                                             "meta": f'{b["built_txt"]}・{b["総戸数"]}戸・{b["最寄駅"]}駅 徒歩{b["徒歩分"]}分',
                                             "t": round(b["stats"]["tsubo"]) if b["stats"] else None,
                                             "img": f'{SITE["base"]}assets/img/{b["photo"]["key"]}.webp' if b["photo"] else None}
                                   for b in buildings}, ensure_ascii=False).replace("</", "<\\/"),
        "atlas_json": json.dumps({"buildings": atlas, "labels": [q_label(q) for q in quarters], "fallback": est_fallback,
                                  "stations": [{"name": "武蔵小杉駅", "lat": 35.57593, "lng": 139.65988}, {"name": "新丸子駅", "lat": 35.58057, "lng": 139.66189}, {"name": "向河原駅", "lat": 35.57127, "lng": 139.66641}]}, ensure_ascii=False).replace("</", "<\\/"),
    }

    def ads_for(place):
        return [a for a in ads if place in a["置き場所"].split("|")]

    def jsonld(*items):
        return json.dumps({"@context": "https://schema.org", "@graph": [i for i in items if i]}, ensure_ascii=False).replace("</", "<\\/")

    def faq_ld(qs):
        return {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qs]}

    org = {"@type": "RealEstateAgent", "@id": SITE["speard_url"] + "#org", "name": SITE["company"], "url": SITE["speard_url"], "telephone": SITE["tel"],
           "address": {"@type": "PostalAddress", "addressCountry": "JP", "addressRegion": "東京都", "addressLocality": "港区", "streetAddress": "南青山2丁目2番8号 DFビル10F"},
           "areaServed": "川崎市中原区武蔵小杉", "email": SITE["email"],
           "description": f'宅地建物取引業 {SITE["license"]}。首都圏の分譲マンションの売買仲介。'}
    website = {"@type": "WebSite", "name": SITE["name"], "url": SITE["origin"] + SITE["base"], "inLanguage": "ja", "publisher": org}
    urls = []

    def render(tpl, rel, page, ld, ogp=None, **extra):
        html = env.get_template(tpl).render(**common, page=page, path=SITE["base"] + rel, jsonld=ld, ads_here=ads_for(page),
                                            ogp=ogp or "site.jpg", **extra)
        p = out / rel / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        urls.append(SITE["base"] + rel)

    def crumbs(*items):
        lst = [{"@type": "ListItem", "position": 1, "name": SITE["name"], "item": SITE["origin"] + SITE["base"]}]
        for i, (n, u) in enumerate(items, start=2):
            lst.append({"@type": "ListItem", "position": i, "name": n, "item": SITE["origin"] + u})
        return {"@type": "BreadcrumbList", "itemListElement": lst}

    # OGP画像
    bgs = {p["key"]: ROOT / "assets" / "img" / f'{p["key"]}.jpg' for p in photos}
    ogp_image(ogp_dir / "site.jpg", "武蔵小杉マンション相場帳", f"マンション{len(buildings)}棟の相場を棟ごとに", f"坪単価 {round(town['tsubo'])}万円", bgs.get("skyline"))
    for b in buildings:
        s = b["stats"]
        ogp_image(ogp_dir / f'{b["slug"]}.jpg', b["マンション名"], f'{b["built_txt"]}・{b["総戸数"]}戸の相場',
                  f'坪単価 {round(s["tsubo"])}万円' if s else b["nodata_short"], bgs.get(b["photo"]["key"]) if b["photo"] else bgs.get("skyline"))
    if ogp_dir.exists():
        shutil.copytree(ogp_dir, out / "assets" / "ogp", dirs_exist_ok=True)

    render("index.html", "", "index", jsonld(website, org, crumbs(), faq_ld(faq_top)),
           chart=json.dumps(chart_town, ensure_ascii=False), faq=faq_top, rank_walk=rank_walk, rank_new=rank_new, cols=cols,
           bar_years=json.dumps(bar_years, ensure_ascii=False), scatter=json.dumps(scatter_town, ensure_ascii=False), t_max=max(b["stats"]["tsubo"] for b in ranked))
    render("map.html", "map/", "map", jsonld(website, crumbs(("相場マップ", SITE["base"] + "map/"))))
    render("search.html", "search/", "search", jsonld(website, crumbs(("マンションを探す", SITE["base"] + "search/"))))
    (out / "api").mkdir(parents=True, exist_ok=True)
    (out / "api" / "search.json").write_text(json.dumps({"b": search_index, "g": search_groups}, ensure_ascii=False), encoding="utf-8")
    render("news.html", "news/", "news", jsonld(website, crumbs(("お知らせ", SITE["base"] + "news/"))))
    for g in groups:
        items = {"@type": "ItemList", "name": g["title"], "numberOfItems": g["n"],
                 "itemListElement": [{"@type": "ListItem", "position": i, "name": b["マンション名"], "url": SITE["origin"] + b["url"]} for i, b in enumerate(g["members"], start=1)]}
        gfaq = []
        if g["all"]:
            gfaq.append((f"{g['name']}のマンションの相場はいくらですか。",
                         f"掲載{g['n']}棟の{period}の取引{g['all']['n']}件で、坪単価の中央値は{g['all']['t_med']:.0f}万円／坪、価格の中央値は{man(g['all']['p_med'])}です。"
                         "過去の取引価格をまとめた参考値で、将来の価格を示すものではありません。"))
        if g["t_hi"] and g["t_lo"] and g["t_hi"] is not g["t_lo"]:
            gfaq.append((f"{g['name']}で坪単価が高いマンションはどこですか。",
                         f"{period}の取引の中央値では、{g['t_hi']['マンション名']}の{g['t_hi']['stats']['tsubo_txt']}が最も高く、{g['t_lo']['マンション名']}の{g['t_lo']['stats']['tsubo_txt']}が最も低い水準です。"))
        render("group.html", f'{g["kind"]}/{g["slug"]}/', "group",
               jsonld(crumbs(("マンションを探す", SITE["base"] + "search/"), (g["title"], g["url"])), items, faq_ld(gfaq) if gfaq else None),
               g=g, faq=gfaq, others=[o for o in groups if o["kind"] == g["kind"] and o is not g])
    render("ranking.html", "ranking/", "ranking", jsonld(website, crumbs(("ランキング", SITE["base"] + "ranking/"))),
           rank_walk=rank_walk, rank_new=rank_new, rank_growth=rank_growth, rank_volume=rank_volume,
           growth_period=f"{q_months(recent_from - RECENT_QUARTERS)}〜{q_months(recent_from - 1, end=True)}")
    render("compare.html", "compare/", "compare", jsonld(website, crumbs(("マンションを比べる", SITE["base"] + "compare/"))))
    render("tools.html", "tetori/", "tools", jsonld(website, crumbs(("売却の手取り計算", SITE["base"] + "tetori/"))))
    render("loan.html", "loan/", "loan", jsonld(website, crumbs(("住宅ローン返済シミュレーション", SITE["base"] + "loan/"))))

    area_table = []
    near_name = "駅5分以内・2005年以降築"
    for q in reversed(quarters):
        row = {"q": q_label(q), "tower": tower_series[quarters.index(q)], "tower_n": len(tq.get(q, []))}
        for key, name in (("closed", "成約価格（全体）"), ("trade", "取引価格（全体）")):
            r = area_series.get(name, {}).get(q)
            row[key] = {"n": r["件数"], "t": tsubo_txt(int(r["中央値"]))} if r else None
        area_table.append(row)
    render("area.html", "trend/", "area", jsonld(website, crumbs(("相場の推移", SITE["base"] + "trend/"))),
           chart=json.dumps(chart_town, ensure_ascii=False), table=area_table)
    # 相場データのダウンロード（/data/）
    credit = "「不動産情報ライブラリ」（国土交通省）の不動産価格情報をもとに株式会社スピアードが加工して作成"
    (out / "data").mkdir(parents=True, exist_ok=True)
    with open(out / "data" / "souba-buildings.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["マンション名", "竣工年月", "総戸数", "地上階数", "最寄駅", "徒歩分", "構造種別", "坪単価中央値（万円）", "坪単価25%点（万円）", "坪単価75%点（万円）",
                    "成約価格中央値（万円）", "取引件数", "集計期間", "合算した建物", "出典"])
        for b in ranked + nodata:
            st = b["stats"]
            w.writerow([b["マンション名"], b["竣工年月"], b["総戸数"], b["地上階数"], b["最寄駅"], b["徒歩分"], b["struct"],
                        round(st["tsubo"]) if st else "", round(st["lo"]) if st else "", round(st["hi"]) if st else "",
                        round(b["closed"]["p_med"]) if b["closed"] else "", st["n"] if st else 0,
                        f"{common['recent_from_q']}〜{q_label(latest_q)}", "・".join(b["members"]), credit])
    with open(out / "data" / "souba-quarterly.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["四半期", "タワーマンション坪単価中央値（万円）", "タワーマンション件数", "周辺全体 成約価格 坪単価中央値（万円）", "成約件数",
                    "周辺全体 取引価格 坪単価中央値（万円）", "取引件数", "出典"])
        for r in reversed(area_table):
            w.writerow([r["q"], r["tower"] or "", r["tower_n"], r["closed"]["t"].replace("万円／坪", "").replace(",", "") if r["closed"] else "",
                        r["closed"]["n"] if r["closed"] else "", r["trade"]["t"].replace("万円／坪", "").replace(",", "") if r["trade"] else "",
                        r["trade"]["n"] if r["trade"] else "", credit])
    dataset = {"@type": "Dataset", "name": "武蔵小杉のマンション 棟別相場データ", "description": "武蔵小杉のマンションの坪単価中央値・成約価格中央値・取引件数と、四半期ごとの坪単価。",
               "url": SITE["origin"] + SITE["base"] + "data/", "creator": org, "isAccessibleForFree": True, "inLanguage": "ja",
               "dateModified": today.isoformat(), "spatialCoverage": "神奈川県川崎市中原区 武蔵小杉", "creditText": credit,
               "isBasedOn": "https://www.reinfolib.mlit.go.jp/",
               "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": SITE["origin"] + SITE["base"] + "data/" + n}
                                for n in ("souba-buildings.csv", "souba-quarterly.csv")]}
    render("data.html", "data/", "data", jsonld(dataset, crumbs(("相場データのダウンロード", SITE["base"] + "data/"))), credit=credit)
    terms = {"@type": "DefinedTermSet", "name": "マンション売買の用語集", "url": SITE["origin"] + SITE["base"] + "glossary/",
             "hasDefinedTerm": [{"@type": "DefinedTerm", "name": t, "description": d} for t, d in GLOSSARY]}
    render("glossary.html", "glossary/", "glossary", jsonld(terms, crumbs(("用語集", SITE["base"] + "glossary/"))), glossary=GLOSSARY)
    render("satei.html", "satei/", "satei", jsonld(website, crumbs(("無料査定", SITE["base"] + "satei/"))))
    faq_sell = [
        ("武蔵小杉のマンションの売却相場はいくらですか。",
         f"タワーマンションの直近2年の取引の坪単価の中央値は{town['tsubo_txt']}です。"
         f"棟ごとでは{ranked[-1]['マンション名']}の{ranked[-1]['stats']['tsubo_txt']}から{ranked[0]['マンション名']}の{ranked[0]['stats']['tsubo_txt']}まで開きがあります。過去の取引にもとづく参考値です。"),
        ("売る時期はどう決めればいいですか。",
         "住み替え先の購入時期、ローンの残り、税金（所有期間5年の区切り）で決まるため、相場の数字だけでなく、売った後の手取りから逆算して判断します。"),
        ("売り出し価格はどう決めればいいですか。",
         "同じ建物で同時に出ている売出と、階数・向き・広さが近い住戸の成約事例を並べて決めます。棟の相場は出発点で、最初の価格が比較の中で高すぎると問い合わせが止まります。"),
        ("査定を頼むと、売らなければいけませんか。",
         "いいえ。査定の依頼は無料で、売却を決めていない段階でも構いません。価格の目安だけを定期的に知りたい場合は、自宅価格ウォッチ（無料会員）も使えます。"),
    ]
    # 購入相場（/kounyu/）：予算で買える広さと、広さごとの価格
    budgets = [{"v": v, "label": man(v)} for v in (8000, 10000, 12000, 15000)]
    sqm = lambda budget, t: round(budget / (t * TSUBO))
    budget_rows = [{"b": b, "cells": [sqm(x["v"], b["stats"]["tsubo"]) for x in budgets]} for b in ranked]
    a1 = [sqm(10000, b["stats"]["tsubo"]) for b in ranked]
    faq_buy = [
        ("武蔵小杉で1億円ならどのくらいの広さのマンションが買えますか。",
         f"直近2年の取引の坪単価で計算すると、棟によって約{min(a1)}㎡から約{max(a1)}㎡です。"
         f"坪単価が最も高い{ranked[0]['マンション名']}では約{sqm(10000, ranked[0]['stats']['tsubo'])}㎡、最も低い{ranked[-1]['マンション名']}では約{sqm(10000, ranked[-1]['stats']['tsubo'])}㎡が目安です。過去の取引にもとづく参考値です。"),
        ("気になる住戸の価格が妥当かどうかは、どう判断すればいいですか。",
         "同じ建物の成約価格と、階数・向き・広さの近い住戸の成約事例と並べて判断します。各マンションのページに、直近2年の成約価格と取引価格の幅と中央値をまとめています。"),
        ("買う棟はどう選べばいいですか。",
         "予算で買える広さ、駅までの距離、築年と大規模修繕の時期、修繕積立金の水準を比べ、将来売るときにどの棟と比べられるかも想定して選びます。"
         "気になる棟の売出は、無料会員の売出アラートで受け取れます。"),
    ]
    render("kounyu.html", "kounyu/", "kounyu", jsonld(website, crumbs(("武蔵小杉のマンション購入相場", SITE["base"] + "kounyu/")), faq_ld(faq_buy)),
           faq=faq_buy, budgets=budgets, budget_rows=budget_rows, area_min=min(a1), area_max=max(a1))
    render("baikyaku.html", "baikyaku/", "baikyaku", jsonld(website, crumbs(("武蔵小杉のマンション売却相場", SITE["base"] + "baikyaku/")), faq_ld(faq_sell)), faq=faq_sell)
    render("sodan.html", "soudan/", "sodan", jsonld(website, crumbs(("購入・売却の相談", SITE["base"] + "soudan/"))))
    render("guide.html", "guide/", "guide", jsonld(website, crumbs(("住み替えの準備", SITE["base"] + "guide/"))))
    render("about.html", "about/", "about", jsonld(org, crumbs(("運営会社", SITE["base"] + "about/"))))
    render("disclaimer.html", "disclaimer/", "disclaimer", jsonld(website, crumbs(("データ出典・免責事項", SITE["base"] + "disclaimer/"))))

    for b in buildings:
        s = b["stats"]
        ld = {"@type": "ApartmentComplex", "name": b["マンション名"], "url": SITE["origin"] + b["url"], "numberOfAccommodationUnits": int(b["総戸数"]),
              "image": f'{SITE["origin"]}{SITE["base"]}assets/ogp/{b["slug"]}.jpg',
              "description": f'{b["マンション名"]}（{b["built_txt"]}・総戸数{b["総戸数"]}戸・地上{b["地上階数"]}階）。{b["walk_txt"]}。',
              "geo": {"@type": "GeoCoordinates", "latitude": b["lat"], "longitude": b["lng"]},
              "address": {"@type": "PostalAddress", "addressCountry": "JP", "addressRegion": "神奈川県", "addressLocality": "川崎市中原区", "streetAddress": b["所在地"].replace("川崎市中原区", "")}}
        name = b["マンション名"]
        faq = []
        if s:
            faq.append((f"{name}の相場はいくらですか。", f"直近2年の取引{s['n']}件で、坪単価の中央値は{s['tsubo_txt']}です。中央の半数は{s['range_txt']}の範囲に入ります。"))
            c = b["closed"]
            if c:
                faq.append((f"{name}の成約価格はいくらですか。", f"{period}の成約価格は{round(c['p_lo']):,}万円〜{round(c['p_hi']):,}万円（{c['n']}件）で、中央値は{round(c['p_med']):,}万円です。成約単価の中央値は{c['t_med']:.1f}万円／坪です。"))
            merged = f"（{'・'.join(b['members'])}と合わせた件数）" if b["members"] else ""
            faq.append((f"{name}は売れにくいですか。",
                        f"直近2年（{common['recent_from_q']}〜{q_label(latest_q)}）で{s['n']}件の取引があり{merged}、売買は続いています。"
                        "売れにくくなるのは、同じ建物や近くの棟で同時に出ている売出と比べて、価格や条件が見劣りするときです。"
                        "売り出す前に、同じ建物の売出と、階数・向きの近い成約事例を並べて価格を決めます。"))
        faq.append((f"{name}は築何年・何戸のマンションですか。", f"{b['built_txt']}、総戸数{b['総戸数']}戸、地上{b['地上階数']}階建てです。最寄りは{b['walk_txt']}です。"))
        qx = lambda q: round(int(q[:4]) + (int(q[-1]) - 0.5) / 4, 3)
        chart = {"plot": b["plot"], "median": [{"x": qx(q), "y": v} for q, v in zip(quarters, b["chart"]) if v is not None],
                 "area": [{"x": qx(q), "y": v} for q, v in zip(quarters, tower_series) if v is not None]}
        ys = list(reversed(b.get("years") or []))[-10:]
        b["bar_years"] = json.dumps({"labels": [f'{y["y"]}年' for y in ys], "unit": "件", "stacked": True, "sets": [
            {"label": "成約価格", "data": [y["closed"] for y in ys], "color": "#e8590c"},
            {"label": "取引価格", "data": [y["traded"] for y in ys], "color": "#1c7ed6"}]}, ensure_ascii=False)
        render("building.html", f'mansion/{b["slug"]}/', "building", jsonld(ld, crumbs(*([(b["g_town"]["title"], b["g_town"]["url"])] if b["g_town"] else []), (name, b["url"])), faq_ld(faq)),
               ogp=f'{b["slug"]}.jpg', b=b, faq=faq, chart=json.dumps(chart, ensure_ascii=False))

    # 会員ページ
    render("member.html", "member/", "member", jsonld(website, crumbs(("無料会員", SITE["base"] + "member/"))))
    render("member_terms.html", "member/terms/", "member_terms", jsonld(website, crumbs(("無料会員", SITE["base"] + "member/"), ("会員規約", SITE["base"] + "member/terms/"))))

    # 会員機能が読むデータ（GASの自宅価格ウォッチ・マイページ・会員限定データ）
    api = out / "api"
    (api / "b").mkdir(parents=True, exist_ok=True)
    (api / "buildings.json").write_text(json.dumps({
        "asof": q_label(latest_q), "updated": today.isoformat(), "origin": SITE["origin"] + SITE["base"],
        "town": {"tsubo": round(town["tsubo"]) if town["tsubo"] else None, "lo": round(town["lo"]) if town["lo"] else None, "hi": round(town["hi"]) if town["hi"] else None},
        "buildings": [{"id": b["id"], "slug": b["slug"], "name": b["マンション名"], "short": b["short"], "url": SITE["origin"] + b["url"],
                       "floors": int(b["地上階数"]),
                       "tsubo": round(b["stats"]["tsubo"]) if b["stats"] else None, "lo": round(b["stats"]["lo"]) if b["stats"] else None,
                       "hi": round(b["stats"]["hi"]) if b["stats"] else None, "n": b["stats"]["n"] if b["stats"] else 0,
                       } for b in buildings],
    }, ensure_ascii=False), encoding="utf-8")
    for b in buildings:
        (api / "b" / f'{b["slug"]}.json').write_text(json.dumps({
            "id": b["id"], "name": b["マンション名"], "asof": q_label(latest_q), "cases": b["all_cases"], "quarters": b["q_table"],
        }, ensure_ascii=False), encoding="utf-8")

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{SITE['origin']}{u}</loc><lastmod>{today.isoformat()}</lastmod></url>" for u in urls]
    sm.append("</urlset>")
    (out / "sitemap.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    if SITE["base"] == "/":
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {SITE['origin']}/sitemap.xml\n", encoding="utf-8")
        host = SITE["origin"].split("//", 1)[1]
        if not host.endswith("github.io"):
            (out / "CNAME").write_text(host + "\n", encoding="utf-8")
        (out / ".nojekyll").write_text("", encoding="utf-8")
        nf = env.get_template("404.html").render(**common, page="404", path=SITE["base"] + "404.html", jsonld=jsonld(website), ads_here=[], ogp="site.jpg")
        (out / "404.html").write_text(nf, encoding="utf-8")
    patch_hp_bands(env, town, ranked, q_label(latest_q), len(buildings))
    print(f"built {len(urls)} pages -> {out}  （最新 {q_label(latest_q)}、タワー坪単価 {town['tsubo_txt']}、広告 {len(ads)}件、売出物件 {len(listings)}件）")


# ---- speard.jp 本体のバナー ------------------------------------------------
# speard.jp の HTML にある <!-- SOUBA_BAND:種類 --> 〜 <!-- /SOUBA_BAND --> の間を、最新の相場で書き換える。
# 相場を更新して push するたびに、HP本体の数値も自動でそろう。
HP_BAND_COPY = {
    "top":  {"title": "武蔵小杉のタワーマンション、いま売ったらいくら？",
             "sub": "棟ごとの相場を、国土交通省の取引データから集計して公開しています。面積を入れるだけで、価格の目安がその場でわかります。",
             "sub_label": "自分の部屋の査定を依頼する", "sub_path": "satei/", "compact": True, "mini": "武蔵小杉のマンションの相場を、棟ごとに公開しています。買う前の比較にも、売る前の価格確認にも。", "chips": 8},
    "sell": {"title": "売り出す前に、同じ建物の相場を確認する",
             "sub": "タワーマンションの価格は、同じ建物の過去の取引で大きく決まります。棟ごとの成約価格・取引価格と坪単価をまとめています。",
             "sub_label": "根拠つきの査定を依頼する", "sub_path": "satei/", "compact": True, "main_path": "baikyaku/", "mini": "売り出す前に、棟ごとの成約価格と坪単価を一覧で確認できます。", "chips": 8},
    "buy":  {"title": "買う前に、棟ごとの相場を比べる",
             "sub": "同じ武蔵小杉でも、棟によって坪単価は{lo}から{hi}まで開きがあります。気になるマンションの成約価格を確認できます。",
             "sub_label": "購入の相談をする", "sub_path": "soudan/", "compact": True, "main_path": "kounyu/", "mini": "予算から、棟ごとに買える広さを一覧で確認できます。", "chips": 8},
    "area": {"title": "武蔵小杉のマンション相場を、棟ごとに見る",
             "sub": "マンションの成約価格・取引価格・坪単価を、国土交通省の取引データから集計して公開しています。",
             "sub_label": "無料で査定を依頼する", "sub_path": "satei/", "chips": 16},
}
HP_FILES = ["index.html", "sell.html", "buy.html", "area/musashikosugi/index.html"]


def patch_hp_bands(env, town, ranked, latest_q, n_all):
    if not ranked:
        return
    same_site = SITE["origin"] == SITE["speard_url"].rstrip("/")
    host = "" if same_site else SITE["origin"]
    root = host + SITE["base"]
    lo, hi = tsubo_txt(ranked[-1]["stats"]["tsubo"]), tsubo_txt(ranked[0]["stats"]["tsubo"])
    tpl = env.get_template("hp_band.html")
    pat = re.compile(r"<!-- SOUBA_BAND:(\w+) -->.*?<!-- /SOUBA_BAND -->", re.S)
    for rel in HP_FILES:
        f = REPO / rel
        if not f.exists():
            continue
        src = f.read_text(encoding="utf-8")

        def rep(m):
            v = m.group(1)
            c = dict(HP_BAND_COPY.get(v, HP_BAND_COPY["top"]))
            c["sub"] = c["sub"].format(lo=lo, hi=hi)
            band = tpl.render(v=v, copy=c, town=town, ranked=ranked, chips=c["chips"], n_all=n_all, latest_q=latest_q, root=root, host=host)
            return f"<!-- SOUBA_BAND:{v} -->\n{band}\n<!-- /SOUBA_BAND -->"

        new = pat.sub(rep, src)
        if new != src:
            f.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    default_out = ROOT / "dist"
    build(arg("--out", default_out), arg("--origin", SITE["origin"]), arg("--base", SITE["base"]))
