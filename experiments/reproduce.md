# Comment refaire les experiences

Toutes les commandes sont a lancer depuis la racine du projet
(`graphbench-project/`).

## 0. Pre-requis

```bash
pip install -r requirements.txt
```

Verifier que tout est en place :

```bash
python -c "import networkx, numpy, pandas, openpyxl, sympy, scipy; print('ok')"
```

## 1. Heuristique simple (Partie 1)

### Lancer le benchmark complet

```bash
python main.py                      # 100 conjectures, 60 s chacune
```

Sortie :
- `results_counterexamples.xlsx` — tableau des contre-exemples
- ecran : refute X/100, cout total Y

### Variantes

```bash
python main.py --limit 10                       # juste les 10 premieres
python main.py --ids 886,1191,1587 --time 5     # IDs cibles, budget court
python main.py --time 120                       # budget temps personnalise
python main.py --output results/baseline_static.xlsx
```

## 2. Architecture FunSearch (Partie 2)

### Faire evoluer le score sur un sous-benchmark

```bash
python run_funsearch.py                              # 40 iters, 10 conj aleatoires, 3s/conj
python run_funsearch.py --hard                       # cible les conjectures dures du baseline
python run_funsearch.py --ids 1566,1708,6574,6903    # IDs precis
python run_funsearch.py --iterations 60 --budget 5.0 # budget personnalise
```

Sorties :
- `results/evolved_score.py` — la fonction `heuristic_score` evoluee, dans la
  forme imposee par l'enonce
- `results/funsearch_log.txt` — journal de la boucle
- `results/evolved_score.py.json` — dictionnaire du programme (poids + features)

### Utiliser le score evolue

```bash
python main.py --score evolved                 # utilise results/evolved_score.py
python main.py --score path/to/custom_score.py # autre fichier
```

### Mode LLM (optionnel)

```bash
export ANTHROPIC_API_KEY=...                   # ou set sur Windows
python run_funsearch.py --prefer-llm
```

Sans cle ou sans le package `anthropic` installe, le sampler bascule
silencieusement sur le mode offline (mutation symbolique).

## 3. Validation des contre-exemples

```bash
python validate.py                              # default: results_counterexamples.xlsx
python validate.py results/baseline_static.xlsx
```

Pour chaque ligne `found=True` : decode graph6, verifie la classe, recalcule
les invariants, controle que `violation > 0`. Sortie :

```
Valid counter-examples: 54
Not-found rows:         46
Invalid rows:           0
```

## 4. Comparaison baseline vs evolue

```bash
python experiments/compare.py \
    results/baseline_static.xlsx \
    results/evolved_full.xlsx
```

Affiche le nombre de refutations, le cout total et les deltas par ID.

## 5. Reproduire la table de resultats du rapport

```bash
# (1) Baseline (heuristique statique)
python main.py --time 60 --output results/baseline_static.xlsx

# (2) FunSearch sur conjectures medium
python run_funsearch.py --ids 1566,1708,6574,6903,5381,4288,3961,5421 \
    --iterations 25 --budget 3.0 --output results/evolved_score.py

# (3) Benchmark complet avec le score evolue
python main.py --time 60 --score evolved --output results/evolved_full.xlsx

# (4) Validation
python validate.py results/baseline_static.xlsx
python validate.py results/evolved_full.xlsx

# (5) Comparaison
python experiments/compare.py \
    results/baseline_static.xlsx \
    results/evolved_full.xlsx
```

Compter ~90 min pour chaque benchmark complet (100 conjectures × 60 s), et
~10 min pour la boucle FunSearch ci-dessus.

## 6. Reproduction rapide (~5 min, pour CI / sanity-check)

```bash
# Sous-ensemble de 10 conjectures, 10 s chacune
python main.py --limit 10 --time 10 --output results/quick_baseline.xlsx
python run_funsearch.py --sub-size 6 --iterations 12 --budget 2.0
python main.py --limit 10 --time 10 --score evolved --output results/quick_evolved.xlsx
python validate.py results/quick_evolved.xlsx
```
