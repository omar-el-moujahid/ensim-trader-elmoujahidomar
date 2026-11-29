import json, time
import requests

# URLs du marché (commun à tous) et de MON portefeuille
MARKET_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/docs/data/market.json"
HOLDINGS_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/traders/omar-elmoujahid/holdings.json"

MIN_MONEY_RESERVE = 50  # never let a buy signal spend below this much money

# Durée d'une vague de chaque produit, mesurée par autocorrélation (notebook, étape 5).
# Le RSI utilise une DEMI-vague : c'est la durée d'une montée ou d'une descente.
FENETRE = {"A": 48, "B": 97, "C": 24}


def fetch_json(url):
    resp = requests.get(url, proxies={"http": None, "https": None}, timeout=(10, 20))
    resp.raise_for_status()
    return resp.json()


def compute_signal(prices, product):
    """
    Stratégie : RSI (retour à la moyenne) sur une demi-vague du produit.
    - RSI proche de 0   -> le produit a trop baissé (survendu) -> signal proche de +1 (acheter)
    - RSI proche de 100 -> le produit a trop monté (suracheté) -> signal proche de -1 (vendre)
    - RSI = 50          -> équilibre -> 0 (ne rien faire)
    Justification et backtest : voir le notebook (étapes 5, 11-14).
    """
    n = max(2, FENETRE.get(product, 48) // 2)        # demi-vague
    if len(prices) < n + 1:                          # pas assez d'historique -> on attend
        return 0.0
    derniers = prices[-n-1:]
    variations = [derniers[i] - derniers[i-1] for i in range(1, len(derniers))]
    hausses = sum(v for v in variations if v > 0)
    baisses = -sum(v for v in variations if v < 0)
    if baisses == 0:                                 # que des hausses -> très suracheté
        return -1.0
    rsi = 100 - 100 / (1 + hausses / baisses)
    return max(-1.0, min(1.0, (50 - rsi) / 50))


def apply_budget_guard(raw_signal, money, price, reserve=MIN_MONEY_RESERVE):
    # (code fourni par le prof, inchangé)
    if raw_signal <= 0:
        return raw_signal
    if money <= reserve:
        return 0.0
    max_affordable_units = (money - reserve) / price
    desired_units = 100 * raw_signal
    if desired_units <= max_affordable_units:
        return raw_signal
    return round(max_affordable_units / 100, 3)


def apply_stock_guard(raw_signal, stock):
    # Ajout : on ne vend jamais plus que ce qu'on possède (action impossible -> exclue).
    if raw_signal >= 0:
        return raw_signal
    max_units_to_sell = max(0.0, stock)
    if 100 * -raw_signal <= max_units_to_sell:
        return raw_signal
    return -round(max_units_to_sell / 100, 3)


def main():
    market = fetch_json(MARKET_URL)
    holdings = fetch_json(HOLDINGS_URL)
    products = market["products"]
    history = market["history"]
    stocks = holdings.get("products", {})

    decision = {}
    for p in products:
        prices = [row[p] for row in history]
        raw = compute_signal(prices, p)
        current_price = prices[-1] if prices else 0
        signal = apply_budget_guard(raw, holdings["money"], current_price)
        signal = apply_stock_guard(signal, stocks.get(p, 0))
        decision[p] = round(signal, 3)
        print(f"{p}: prix={current_price:.4f}  signal brut={raw:+.3f}  -> décision={decision[p]:+.3f}")

    decision["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open("decision.json", "w") as f:
        json.dump(decision, f, indent=2)
    print(f"Wrote decision.json: {decision}")


if __name__ == "__main__":
    main()