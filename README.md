# ENSIM Trade Center — trader Omar El-Moujahid

Trader automatique pour le marché simulé ENSIM Trade Center — Projet 2, Business Intelligence (ENSIM 5A).

Toute la stratégie aboutit à un seul fichier, **`decision.json`**, lu par le marché à chaque tick :
une valeur entre **-1 et +1** par produit (`+0.5` = acheter 50 unités, `-0.3` = vendre 30 unités, `0` = ne rien faire).

🔗 **Dashboard :** https://omar-el-moujahid.github.io/ensim-trader-elmoujahidomar/
🔗 **Décision courante :** https://raw.githubusercontent.com/omar-el-moujahid/ensim-trader-elmoujahidomar/main/decision.json

---

## Fonctionnement

```
 Marché (dépôt du prof)                       Mon dépôt
 ──────────────────────                       ──────────────────────────────────────────────
 market.json      (prix A, B, C) ─┐
 holdings.json    (mon portefeuille) ─┼──► scripts/algorithm.py  (toutes les 30 min, GitHub Actions)
 leaderboard.json (classement, robots) ─┘         │
                                                  ├──► decision.json           (lu par le marché)
                                                  └──► docs/data/journal.json  (historique, à chaque nouveau tick)
                                                                 │
                                                                 ▼
                                                         docs/index.html (dashboard)
```

## Structure du dépôt

```
decision.json                       ma décision courante (A, B, C, updated_at)
scripts/algorithm.py                stratégie RSI + garde-fous + journal
.github/workflows/auto_decide.yml   exécution automatique toutes les 30 minutes
docs/index.html                     dashboard (GitHub Pages, dossier /docs)
docs/data/journal.json              une ligne par tick : prix, RSI, décision, raison, valeur, robots
TP2_analyse.ipynb                   analyse du marché et backtest des stratégies
```

---

## 1. Analyse du marché (notebook)

393 relevés de prix (8 septembre → 29 novembre 2026), un relevé toutes les ~4,9 h en médiane (irrégulier).

| Produit | Tendance (par 100 relevés) | Durée d'une vague | Volatilité (par relevé) |
|---|---|---|---|
| **A** | ≈ -0,8 % (aucune) | **48** relevés | ±2,0 % |
| **B** | ≈ +10,8 % (hausse) | **97** relevés | ±1,5 % |
| **C** | ≈ -23 % (forte baisse) | **24** relevés | ±4,5 % |

Méthodes : droite de tendance sur le logarithme du prix (régression linéaire), durée des vagues par
**autocorrélation** du prix sans tendance (ressemblance 0,95–0,99 : cycles très réguliers), volatilité =
écart-type des rendements.

**Conclusion : le marché est dominé par des cycles réguliers** → les stratégies de retour à la moyenne sont adaptées.

## 2. Choix de la stratégie (backtest)

Simulation sur l'historique avec les mêmes règles que le marché (signal × 100 unités, réserve de 50,
pas de vente à découvert), sans accès aux prix futurs. Vérification sur la 2ᵉ moitié seule.

| Stratégie | Gain (tout) | Pire chute | Gain (2ᵉ moitié) | Pire chute (2ᵉ moitié) |
|---|---|---|---|---|
| Robot trader aléatoire (moy.) | +2,7 % | -38,5 % | +0,7 % | -26,7 % |
| Robot acheteur aléatoire (moy.) | +22,4 % | -20,1 % | +6,4 % | -19,3 % |
| Croisement de moyennes (tendance) | -92 % | -92 % | -80 % | -81 % |
| Momentum 3 | +108 % | -20,0 % | +54 % | -15,5 % |
| Bollinger / z-score (fenêtre = cycle) | +1205 % | -14,5 % | +234 % | -23,9 % |
| Prix vs moyenne simple (cycle) | +1802 % | -13,2 % | +431 % | -13,1 % |
| **RSI (demi-vague)** ✅ | **+1610 %** | **-8,6 %** | **+473 %** | **-8,1 %** |

**Choix : RSI sur une demi-vague de chaque produit (A : 24, B : 48, C : 12 relevés).**
- Meilleur équilibre gain / risque : la plus petite pire chute pour un gain parmi les plus élevés.
- Stable sur la 2ᵉ moitié → pas un simple ajustement au passé ; durées de vague recalculées sur la
  1ʳᵉ moitié seule quasi identiques (48 / 96 / 24).
- Contre-exemple : le suivi de tendance perd 92 %, car il réagit avec une demi-vague de retard.
- Sacrifice assumé : « prix vs moyenne simple » gagne un peu plus, mais avec une chute plus forte.

Hypothèses du backtest : départ 1000, aucun stock, pas de frais, exécution au prix du relevé.
Les vrais gains seront plus faibles ; c'est le classement des stratégies qui compte.

## 3. La stratégie dans `algorithm.py`

```
RSI = 100 - 100 / (1 + somme des hausses / somme des baisses)    sur une demi-vague
signal = (50 - RSI) / 50       → RSI 0 (survendu) = +1 acheter ; RSI 100 (suracheté) = -1 vendre
```

Actions exclues avant toute décision (CM1) :
- **`apply_budget_guard`** (fourni) : un achat ne fait jamais descendre l'argent sous 50 ; il est réduit, pas annulé.
- **`apply_stock_guard`** (ajouté) : on ne vend jamais plus que ce qu'on possède.
- Historique insuffisant → signal 0 (attendre).

À chaque nouveau tick du marché, une ligne est ajoutée à `docs/data/journal.json` avec une phrase de raison,
par exemple : *« C : RSI 4 (survendu) -> acheter 92 u. »*. Le workflow tourne toutes les 30 min, mais une
ligne n'est ajoutée que si le marché a réellement bougé.

## 4. Dashboard — 4 indicateurs requis

| Indicateur | Contenu | Décision soutenue |
|---|---|---|
| **Performance** | ma valeur vs les 3 robots (trader, acheteur, vendeur aléatoires), même axe en € | ma stratégie bat-elle le hasard ? |
| **Risque** | chute sous le meilleur niveau atteint (drawdown), moi et les robots ; volatilité | mon gain vient-il avec trop de risque ? |
| **Signal par produit** | RSI de A, B, C avec zones 30 / 70, même formule que l'algorithme | que va faire l'algo, est-ce cohérent ? |
| **Journal de décisions** | chaque tick : décision et raison par produit, valeur | expliquer la trajectoire |

Gain et chute sont dans deux graphiques séparés (unités différentes : pas de double axe).
Le portefeuille courant et le classement sont lus en direct ; l'historique vient de `journal.json`.

---

## Utilisation

- Automatique : **Actions → Auto decide** (toutes les 30 min), ou **Run workflow** pour un lancement manuel.
- Local : `pip install requests` puis `python scripts/algorithm.py`.
- Prérequis : Settings → Actions → General → **Read and write permissions** ; GitHub Pages sur `main` / `/docs`.

## Limites
- Les cycles peuvent changer si le simulateur change : les durées de vague devraient alors être recalculées.
- Le backtest ignore l'effet de mes propres ordres sur le marché et suppose une exécution au prix du relevé.
- L'historique de performance ne commence qu'au premier passage automatique de l'algorithme.
