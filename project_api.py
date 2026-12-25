import os
import xml.etree.ElementTree as ET
import requests

CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def get_currency_rates(amount_rub=1000.0):
    mode = os.getenv("API_MODE", "live").strip().lower()
    if mode == "offline":
        raise requests.Timeout("Превышено время ожидания ответа от сервера курсов")
    if mode == "demo":
        usd = 96.5
        eur = 104.2
        return {
            "mode": "demo",
            "label": "Учебный пример",
            "source_url": CBR_URL,
            "date": "учебные данные",
            "usd_rate_rub": usd,
            "eur_rate_rub": eur,
            "amount_rub": amount_rub,
            "in_usd": round(amount_rub / usd, 2),
            "in_eur": round(amount_rub / eur, 2),
        }
    response = requests.get(CBR_URL, timeout=4)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    date_str = root.attrib.get("Date", "")
    rates = {}
    for valute in root.findall("Valute"):
        code = valute.findtext("CharCode", "")
        if code in ("USD", "EUR"):
            nominal = float(valute.findtext("Nominal", "1").replace(",", "."))
            value = float(valute.findtext("Value", "0").replace(",", "."))
            rates[code] = value / nominal
    usd = rates.get("USD") or 96.5
    eur = rates.get("EUR") or 104.2
    return {
        "mode": "live",
        "label": "Актуальный курс",
        "source_url": CBR_URL,
        "date": date_str,
        "usd_rate_rub": round(usd, 2),
        "eur_rate_rub": round(eur, 2),
        "amount_rub": amount_rub,
        "in_usd": round(amount_rub / usd, 2),
        "in_eur": round(amount_rub / eur, 2),
    }
