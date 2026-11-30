import json, os, time
import requests

# URLs du marché (commun à tous) et de MON portefeuille
MARKET_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/docs/data/market.json"
HOLDINGS_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/traders/omar-elmoujahid/holdings.json"
LEADERBOARD_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main/docs/data/leaderboard.json"
MY_ID = "omar-elmoujahid"
JOURNAL_PATH = "docs/data/journal.json"   # historique pour le dashboard (servi par GitHub Pages)

MIN_MONEY_RESERVE = 50  # never let a buy signal spend below this much money

# Durée d'une vague de chaque produit, mesurée par autocorrélation (notebook, étape 5).
# Le RSI utilise une DEMI-vague : c'est la durée d'une montée ou d'une descente.
FENETRE = {"A": 48, "B": 97, "C": 24}


def fetch_json(url):
    resp = requests.get(url, proxies={"http": None, "https": None}, timeout=(10, 20))
    resp.raise_for_status()
    return resp.json()


def compute_rsi(prices, product):
    """RSI sur une demi-vague du produit (0-100), ou None si pas assez d'historique."""
    n = max(2, FENETRE.get(product, 48) // 2)        # demi-vague
    if len(prices) < n + 1:
        return None
    derniers = prices[-n-1:]
    variations = [derniers[i] - derniers[i-1] for i in range(1, len(derniers))]
    hausses = sum(v for v in variations if v > 0)
    baisses = -sum(v for v in variations if v < 0)
    if baisses == 0:                                 # que des hausses -> très suracheté
        return 100.0
    return 100 - 100 / (1 + hausses / baisses)


def compute_signal(prices, product):
    """
    Stratégie : RSI (retour à la moyenne) sur une demi-vague du produit.
    - RSI proche de 0   -> le produit a trop baissé (survendu) -> signal proche de +1 (acheter)
    - RSI proche de 100 -> le produit a trop monté (suracheté) -> signal proche de -1 (vendre)
    - RSI = 50          -> équilibre -> 0 (ne rien faire)
    Justification et backtest : voir le notebook (étapes 5, 11-14).
    """
    rsi = compute_rsi(prices, product)
    if rsi is None:                                  # pas assez d'historique -> on attend
        return 0.0
    return max(-1.0, min(1.0, (50 - rsi) / 50))


def explain(product, rsi, decision):
    """Une phrase de justification pour le journal de décisions."""
    if rsi is None:
        return f"{product} : pas assez d'historique -> attendre"
    if decision > 0:
        action = f"acheter {round(100 * decision)} u."
    elif decision < 0:
        action = f"vendre {round(-100 * decision)} u."
    else:
        action = "ne rien faire"
    etat = "survendu" if rsi < 30 else "suracheté" if rsi > 70 else "neutre"
    return f"{product} : RSI {rsi:.0f} ({etat}) -> {action}"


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


def append_journal(entry, path=JOURNAL_PATH):
    """Ajoute une ligne au journal, seulement si c'est un NOUVEAU tick du marché
    (le workflow tourne toutes les 30 min, le marché bouge environ toutes les 5 h)."""
    journal = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                journal = json.load(f)
        except (json.JSONDecodeError, ValueError):
            journal = []            # fichier vide ou abîmé : on repart d'un journal vide
    if journal and journal[-1]["t"] == entry["t"]:
        print(f"Tick {entry['t']} déjà dans le journal -- pas de nouvelle ligne.")
        return
    journal.append(entry)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(journal, f, indent=1, ensure_ascii=False)
    print(f"Journal : ligne ajoutée pour le tick {entry['t']} ({len(journal)} lignes).")


def main():
    market = fetch_json(MARKET_URL)
    holdings = fetch_json(HOLDINGS_URL)
    products = market["products"]
    history = market["history"]
    stocks = holdings.get("products", {})

    decision, rsis, reasons, prices_now = {}, {}, {}, {}
    for p in products:
        prices = [row[p] for row in history]
        raw = compute_signal(prices, p)
        current_price = prices[-1] if prices else 0
        signal = apply_budget_guard(raw, holdings["money"], current_price)
        signal = apply_stock_guard(signal, stocks.get(p, 0))
        decision[p] = round(signal, 3)
        rsi = compute_rsi(prices, p)
        rsis[p] = None if rsi is None else round(rsi, 1)
        reasons[p] = explain(p, rsi, decision[p])
        prices_now[p] = current_price
        print(f"{p}: prix={current_price:.4f}  signal brut={raw:+.3f}  -> décision={decision[p]:+.3f}  | {reasons[p]}")

    decision["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open("decision.json", "w") as f:
        json.dump(decision, f, indent=2)
    print(f"Wrote decision.json: {decision}")

    # ---- Journal pour le dashboard : mon portefeuille + les 3 robots, à chaque nouveau tick ----
    try:
        board = fetch_json(LEADERBOARD_URL).get("leaderboard", [])
    except Exception as e:                       # le classement est un bonus : on n'échoue pas pour lui
        print(f"Classement indisponible ({e})")
        board = []
    baselines = {r["id"]: round(r["total_value"], 2) for r in board if r.get("baseline")}
    rank = next((i + 1 for i, r in enumerate(board) if r["id"] == MY_ID), None)
    my_value = holdings["money"] + sum(stocks.get(p, 0) * prices_now[p] for p in products)

    append_journal({
        "t": history[-1]["t"] if history else 0,
        "market_time": history[-1]["timestamp"] if history else None,
        "logged_at": decision["updated_at"],
        "prices": prices_now,
        "rsi": rsis,
        "decision": {p: decision[p] for p in products},
        "reason": reasons,
        "money": round(holdings["money"], 2),
        "stocks": {p: round(stocks.get(p, 0), 2) for p in products},
        "my_value": round(my_value, 2),
        "baselines": baselines,
        "rank": rank,
        "n_traders": len(board),
    })


if __name__ == "__main__":
    main()