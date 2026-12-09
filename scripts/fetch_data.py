import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

# 設定台灣時區 (UTC+8)
TW_TZ = timezone(timedelta(hours=8))
NOW_STR = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")
DATA_PATH = "data/dashboard_data.json"

def load_existing_data():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def fetch_google_news(query, region_label, limit=3):
    """透過 Google News RSS 抓取最新財經新聞（免費免 API Key）"""
    encoded_q = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        for idx, item in enumerate(root.findall(".//item")[:limit]):
            title = item.find("title").text if item.find("title") is not None else ""
            link = item.find("link").text if item.find("link") is not None else ""
            pub_date = item.find("pubDate").text if item.find("pubDate") is not None else NOW_STR
            source = item.find("source").text if item.find("source") is not None else "Google News"
            
            # 簡易關鍵字情緒打分 (-20 ~ +20)
            score = 0
            pos_words = ["創新高", "大漲", "利多", "降息", "超預期", "AI", "成長", "買超"]
            neg_words = ["大跌", "升息", "通膨", "衰退", "賣超", "利空", "重挫", "關稅"]
            for w in pos_words:
                if w in title: score += 8
            for w in neg_words:
                if w in title: score -= 8
            score = max(-20, min(20, score))

            items.append({
                "id": f"auto_{region_label}_{idx}",
                "region": region_label,
                "title": title,
                "source": source,
                "url": link,
                "date": pub_date[:16],
                "impact": score,
                "enabled": True
            })
    except Exception as e:
        print(f"抓取新聞失敗 ({query}): {e}")
    return items

def fetch_twse_foreign_latest():
    """嘗試抓取證交所最新三大法人買賣超（單位：億元）"""
    url = "https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("stat") == "OK":
            for row in data.get("data", []):
                if "外資及陸資" in row[0]:
                    # 欄位 3 為買賣差額（元），轉為億元
                    diff_ntd = int(row[3].replace(",", ""))
                    return round(diff_ntd / 1e8, 2)
    except Exception as e:
        print(f"抓取證交所外資資料失敗: {e}")
    return None

def main():
    existing = load_existing_data()

    # 1. 抓取各國與台股相關新聞
    news_list = []
    news_list.extend(fetch_google_news("美國 聯準會 非農 CPI 通膨 美股", "美國", limit=4))
    news_list.extend(fetch_google_news("台股 外資 台積電 半導體 AI", "台灣", limit=3))
    news_list.extend(fetch_google_news("日本央行 歐洲經濟 韓國半導體 股市", "國際", limit=3))

    # 2. 抓取最新單日外資買賣超
    latest_foreign = fetch_twse_foreign_latest()
    foreign_data = existing.get("foreign_investor", {})
    if latest_foreign is not None:
        foreign_data["latest_day_billion"] = latest_foreign
        foreign_data["latest_update"] = NOW_STR

    # 3. 組合並寫入 JSON（若無新資料則保留既有快照，避免覆蓋成空值）
    output = {
        "updated_at": NOW_STR,
        "macro": existing.get("macro", {}),
        "foreign_investor": foreign_data,
        "news": news_list if news_list else existing.get("news", [])
    }

    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"成功更新 {DATA_PATH} ({NOW_STR})，共 {len(output['news'])} 則新聞。")

if __name__ == "__main__":
    main()
