import datetime
import time
import requests
from db.db_utils import leggi_transazioni_da_db

# Dizionario unico per tutta l'applicazione Beesy
VALUTE_SUPPORTATE = {
    'EUR': {'simbolo': '€', 'nome': 'Euro'},
    'USD': {'simbolo': '$', 'nome': 'Dollaro Statunitense'},
    'CHF': {'simbolo': 'CHF', 'nome': 'Franco Svizzero'},
    'GBP': {'simbolo': '£', 'nome': 'Sterlina Britannica'},
    'JPY': {'simbolo': '¥', 'nome': 'Yen Giapponese'},
    'CNY': {'simbolo': '¥', 'nome': 'Yuan Cinese'},
    'ALL': {'simbolo': 'Lek', 'nome': 'Lek Albanese'},
    'CAD': {'simbolo': 'CA$', 'nome': 'Dollaro Canadese'},
    'AUD': {'simbolo': 'A$', 'nome': 'Dollaro Australiano'},
    'BRL': {'simbolo': 'R$', 'nome': 'Real Brasiliano'},
    'INR': {'simbolo': '₹', 'nome': 'Rupia Indiana'},
    'SEK': {'simbolo': 'kr', 'nome': 'Corona Svedese'},
    'AED': {'simbolo': 'AED', 'nome': 'Dirham EAE'},
    'BTC': {'simbolo': '₿', 'nome': 'Bitcoin'},
    'SAT': {'simbolo': 'sat', 'nome': 'Satoshi'},
}


def normalizza_importo(valore):
    try:
        return f"{float(valore.replace(',', '.')):.2f}"
    except ValueError:
        return None


def pausa():
    input("\n🔙 Premi INVIO per continuare...")


def data_valida(data_str):
    try:
        datetime.datetime.strptime(data_str, '%Y-%m-%d')
        return True
    except ValueError:
        return False


def formatta_importo(importo, valuta='EUR'):
    # Recupera il simbolo dal dizionario centrale (fallback sul codice valuta)
    info_valuta = VALUTE_SUPPORTATE.get(valuta)
    simbolo = info_valuta['simbolo'] if info_valuta else valuta

    # Se la valuta è Satoshi o Bitcoin, gestiamo i decimali appropriati
    if valuta == 'SAT':
        return f"{int(importo)} {simbolo}"
    elif valuta == 'BTC':
        return f"{importo:.8f} {simbolo}"

    return f"{importo:.2f} {simbolo}"


# Cache in memoria: {(from_curr, to_curr, date_key): (rate, timestamp)}
_EXCHANGE_RATE_CACHE = {}
# Ultimo tasso valido conosciuto per coppia: {(from_curr, to_curr): rate}
_LAST_VALID_RATES = {}
_CACHE_TTL_SECONDS = 1800  # 30 minuti


def get_exchange_rate(from_currency, to_currency, date_str=None):
    """
    Restituisce il tasso di cambio tra due valute con cache in memoria,
    timeout rapido e fallback sull'ultimo tasso valido conosciuto.
    """
    if not from_currency or not to_currency or from_currency == to_currency:
        return 1.0

    from_currency = from_currency.upper().strip()
    to_currency = to_currency.upper().strip()
    date_key = str(date_str)[:10] if date_str else "latest"
    cache_key = (from_currency, to_currency, date_key)
    now = time.time()

    # 1. Se in cache ed è ancora fresco (o è una data storica immutabile), restituiscilo subito
    if cache_key in _EXCHANGE_RATE_CACHE:
        cached_rate, cached_ts = _EXCHANGE_RATE_CACHE[cache_key]
        if date_key != "latest" or (now - cached_ts) < _CACHE_TTL_SECONDS:
            return cached_rate

    try:
        endpoint = date_key if date_key != "latest" else "latest"
        url = f"https://api.frankfurter.app/{endpoint}?from={from_currency}&to={to_currency}"
        response = requests.get(url, timeout=3)
        if response.status_code == 200:
            data = response.json()
            rate = data.get("rates", {}).get(to_currency)
            if rate and float(rate) > 0:
                rate = float(rate)
                _EXCHANGE_RATE_CACHE[cache_key] = (rate, now)
                _LAST_VALID_RATES[(from_currency, to_currency)] = rate
                return rate
    except Exception as e:
        print(
            f"⚠️ API cambio non disponibile ({from_currency} -> {to_currency}), uso ultimo tasso valido: {e}"
        )

    # 2. Fallback: ultimo tasso valido ottenuto nella sessione invece di 1.0
    if (from_currency, to_currency) in _LAST_VALID_RATES:
        return _LAST_VALID_RATES[(from_currency, to_currency)]

    return 1.0


def get_exchange_rates_map(from_currency, to_currency, dates):
    """Restituisce { 'YYYY-MM-DD': rate } usando la cache di get_exchange_rate."""
    if not from_currency or not to_currency or from_currency.upper() == to_currency.upper():
        return {str(d)[:10]: 1.0 for d in dates}

    rates_map = {}
    fallback_rate = get_exchange_rate(from_currency, to_currency)

    for d in dates:
        day = str(d)[:10]
        if day in rates_map:
            continue
        # Se è già in cache storica, prendilo; altrimenti usa il fallback per non bloccare la pagina
        cache_key = (from_currency.upper().strip(),
                     to_currency.upper().strip(), day)
        if cache_key in _EXCHANGE_RATE_CACHE:
            rates_map[day] = _EXCHANGE_RATE_CACHE[cache_key][0]
        else:
            rates_map[day] = fallback_rate

    return rates_map
