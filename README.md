# GraphBench Challenge — Refutation automatique de conjectures

Master 1 MIAGE — réfutation automatique de conjectures en théorie des graphes
avec une heuristique métaheuristique (Partie 1) et une architecture inspirée
de FunSearch (Partie 2).

## Lancement rapide

```bash
pip install -r requirements.txt

# Partie 1 — heuristique statique
python main.py                       # 100 conjectures, 60s par conjecture
python main.py --limit 10            # 10 premières conjectures
python main.py --ids 886,1191,1587   # IDs ciblés
python main.py --time 120            # budget temps personnalise

# Partie 2 — FunSearch : on evolue heuristic_score puis on relance avec
python run_funsearch.py              # 40 iterations, sortie -> results/evolved_score.py
python main.py --score evolved       # utilise results/evolved_score.py

# Validation des contre-exemples
python validate.py                   # par defaut: results_counterexamples.xlsx
python validate.py results/baseline_static.xlsx
```

Les contre-exemples sont exportés dans `results_counterexamples.xlsx`.

## Refaire les tests / experiences

Le pas-a-pas complet est dans `experiments/reproduce.md`. Resume :

| Commande | Sortie | Duree |
|---|---|---|
| `python main.py --time 60 --output results/baseline_static.xlsx` | benchmark Partie 1 | ~90 min |
| `python run_funsearch.py --ids 1566,1708,6574,6903,5381,4288,3961,5421 --iterations 25 --budget 3.0` | evolution + `results/evolved_score.py` | ~10 min |
| `python main.py --time 60 --score evolved --output results/evolved_full.xlsx` | benchmark Partie 2 | ~90 min |
| `python validate.py results/baseline_static.xlsx` | verification mathematique | ~1 min |
| `python experiments/compare.py results/baseline_static.xlsx results/evolved_full.xlsx` | tableau comparatif | <1 min |

Pour un sanity check rapide (~5 min) :

```bash
python main.py --limit 10 --time 10 --output results/quick_baseline.xlsx
python run_funsearch.py --sub-size 6 --iterations 12 --budget 2.0
python main.py --limit 10 --time 10 --score evolved --output results/quick_evolved.xlsx
python validate.py results/quick_evolved.xlsx
```

## Architecture

```
graphbench-project/
  benchmark/
    benchmark.xlsx          # 100 conjectures (entree)
  src/
    conjecture.py           # dataclass + .violation(x, y)
    parser.py               # lecture benchmark.xlsx
    graph6.py               # encodage graph6 + relabel
    invariants.py           # 21 invariants exacts/approches + cache
    graph_generation.py     # familles parametrees + generateurs aleatoires
    mutations.py            # 13 operateurs de mutation
    repair.py               # reparation par classe
    scoring.py              # violation + heuristique adaptative
    search.py               # recherche en deux phases : templates + recherche locale
    funsearch/              # Partie 2 : architecture FunSearch
      program.py            # representation d'une fonction de score evoluable
      database.py           # modele en ilots (4 islands, top-K par ilot)
      evaluator.py          # evaluation d'une fonction sur un sous-benchmark
      sampler.py            # generation de variants (offline + LLM optionnel)
      runner.py             # boucle d'evolution
  main.py                   # orchestration et export Excel
  run_funsearch.py          # entry-point Partie 2
  results/
    evolved_score.py        # heuristique evoluee (genere automatiquement)
    funsearch_log.txt       # journal de l'evolution
```

## Partie 1 — Heuristique simple

1. **Phase templates** — on essaie d'abord une bibliothèque de familles de
   graphes (chemins, cycles, étoiles subdivisées, coronas, friendship,
   généralized Petersen, gluings de K_n, line graphs pour la classe sans
   griffe, etc.). Beaucoup de contre-exemples du benchmark sont des
   instances de familles connues.
2. **Phase recherche locale** — population de 8–12 graphes, sélection par
   tournoi, mutation aléatoire pondérée, réparation, acceptation gloutonne.
   Redémarrage périodique avec injection de diversité (graphes plus grands).

Les 21 invariants sont mis en cache par chaîne graph6, donc un graphe
revisité ne recalcule rien. Les invariants NP-difficiles
(`domination_number`, `total_domination_number`, `independent_domination_number`,
`independence_number`, `vertex_cover_number`) sont exacts par
back-tracking bit-masking jusqu'à n ≤ 28, gloutons au-delà.

Aucune solution n'est codée en dur — `src/scoring.py` n'utilise que les
noms des invariants impliqués, jamais les IDs de conjecture.

## Partie 2 — Architecture FunSearch

L'idée de FunSearch (DeepMind, 2023) : un LLM propose une fonction Python,
on la teste, on garde les meilleures, le LLM en propose des variantes.
Nous reprenons exactement ce schéma, avec un *mutateur symbolique* en mode
hors-ligne (par défaut) et un *appel LLM* optionnel (`--prefer-llm` avec
`ANTHROPIC_API_KEY` défini).

### Représentation d'un programme

Un programme est une combinaison linéaire pondérée de *features* calculés
sur G et ses invariants (`violation`, `n`, `m`, `density`, `leaves`,
`density_balance`, `Delta`, `xy_gap`, etc.). À l'export, le programme est
sérialisé en Python source conforme à la forme imposée par le sujet :

```python
def heuristic_score(G, invariants, conjecture):
    violation = conjecture.violation(x, y)
    if violation > 1e-9:
        return 1e6 + violation
    n = invariants.get("n", 0)
    ...
    return (
        + 1.0000 * violation
        + 0.0500 * leaves
        - 0.2000 * density_balance
    )
```

### Boucle d'évolution

1. **Seed** — on insère 5 programmes manuels : `violation` pur, l'exemple
   du sujet, l'heuristique actuelle, deux variantes agressives.
2. **Sample** — on choisit un programme parent par tournoi sur un îlot.
3. **Generate** — on applique une opération parmi : perturbation de poids,
   ajout/suppression de terme, swap de feature, inversion de signe,
   rescale global, crossover avec un autre parent.
4. **Evaluate** — on installe temporairement le candidat comme
   `heuristic_score` et on relance la recherche sur un sous-benchmark
   (12 conjectures, 3 s chacune). Fitness =
   100 · refutations + 0.5 · violation_partielle + bonus_temps.
5. **Insert** — si la fitness dépasse celle du pire de l'îlot, on remplace.
6. **Migrate** — tous les 8 itérations, le pire îlot est ré-ensemencé avec
   le meilleur programme global, pour relancer l'exploration.

Le meilleur programme global est exporté dans `results/evolved_score.py`.

### Mode LLM

Avec `ANTHROPIC_API_KEY` défini, `--prefer-llm` envoie les 3 meilleurs
programmes à l'API Claude et demande une nouvelle proposition. La réponse
est ensuite parsée par une regex : seuls les termes valides sont conservés,
le reste est ignoré silencieusement. Cela permet à l'orchestration de
rester robuste même quand le LLM produit du texte hors-format.

## Évaluation

Score officiel : somme des temps `t_i` (120 si la conjecture n'est pas
réfutée).

```bash
python main.py --score evolved   # apres run_funsearch.py
# -> Refuted X/100 conjectures
# -> Total cost: Y
```

## Règles de validité respectées

- Aucun contre-exemple n'est codé en dur (`grep -r "graph6_bytes" src/` ne
  retourne que la fonction d'encodage générique).
- Les invariants sont calculés exactement quand c'est tractable (n ≤ 28).
- La classe du graphe est vérifiée avant et après mutation
  (`src/repair.py`).
- L'inégalité est strictement violée (test `violation > 1e-9`).
- Le graphe est exporté au format graph6.
