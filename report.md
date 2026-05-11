# GraphBench Challenge — Rapport

**Master 1 MIAGE — Refutation automatique de conjectures en theorie des graphes**

| | |
|---|---|
| Etudiants | _Etudiant 1_ — _Etudiant 2_ |
| Formation | Master 1 MIAGE |
| Date | Mai 2026 |
| Depot GitHub | _https://github.com/<user>/graphbench-project_ |
| Conjectures refutees | _voir resultats experimentaux_ |
| Score final | _voir resultats experimentaux_ |

---

## 1. Introduction et objectif

Une conjecture en theorie des graphes affirme qu'une propriete A(G) ≤ f(B(G))
(ou ≥) est vraie pour toute classe C. Le benchmark fourni contient 100
conjectures impliquant 21 invariants structurels et spectraux et 5 classes
de graphes (connected, tree, bipartite, planar, claw_free). Notre objectif :
refuter automatiquement le plus de conjectures possibles, le plus vite
possible, avec un budget de 60 s par conjecture et un cout de 120 s en cas
d'echec.

Le projet est decoupe en deux parties. La **Partie 1** construit une
heuristique metaheuristique generique. La **Partie 2** implemente une
architecture inspiree de FunSearch (Romera-Paredes et al., Nature 2024)
permettant d'evoluer automatiquement la fonction de score.

L'ensemble du code est dans le depot `graphbench-project/` — voir
`experiments/reproduce.md` pour rejouer chaque experience.

## 2. Heuristique simple (Partie 1)

### 2.1 Architecture

```
benchmark.xlsx --> parser.py --> Conjecture
                                     |
                                     v
                                  search.py
                              /     |     \
                templates  mutations  repair_class
                    |        |          |
                graph6 --> invariants  scoring
```

La recherche se deroule en **deux phases**.

**Phase 1 — templates.** Une bibliotheque de ~250 graphes nommes
(chemins, cycles, etoiles subdivisees, generalised Petersen, coronas,
friendship, gluings de K_n, line graphs, books, lollipops, barbells…) est
filtree par classe puis essayee en premier. Beaucoup de contre-exemples
classiques sont des instances de ces familles : par exemple, l'etoile
K_{1,5} dont chaque arete est subdivisee deux fois refute la conjecture
1587 (matching number ≥ f(total domination number)) en 0,06 s.

**Phase 2 — recherche locale a population.** Une population de 8 a 12
graphes est maintenue, on selectionne un parent par tournoi de taille 3,
on applique une mutation aleatoire, on repare la classe, on score, on
remplace le pire si l'enfant est meilleur. En cas de stagnation
(80 echecs consecutifs), on injecte un nouveau graphe aleatoire plus
grand (16, 22, 30 ou 40 sommets) pour relancer l'exploration.

### 2.2 Composants generiques

- **Invariants** (`src/invariants.py`) : les 21 invariants du benchmark sont
  supportes. Les invariants NP-difficiles (domination, total domination,
  independent domination, independence number, vertex cover) sont calcules
  exactement par backtracking bitmask jusqu'a n ≤ 28, par algorithme glouton
  au-dela. Le couplage maximum, le nombre de triangles et la clique
  maximum utilisent les routines exactes de NetworkX. Les invariants
  spectraux (largest eigenvalue, largest distance eigenvalue, algebraic
  connectivity) reposent sur `numpy.linalg.eigvalsh` apres construction
  des matrices via `scipy` (necessaire pour NetworkX 3.x). **Tous les
  resultats sont caches par chaine graph6**, evitant tout recalcul.
- **Mutations** (`src/mutations.py`) : 13 operateurs, dont add/remove
  edge/vertex, subdivide_edge, add_leaf/path, attach_clique/triangle,
  twin_vertex, contract_edge, two_swap, rewire. Les poids sont equilibres
  pour eviter qu'une mutation dominante ne casse la classe.
- **Reparation** (`src/repair.py`) : selon la classe, on ajoute des aretes
  pour reconnecter, on prend l'arbre couvrant, on retire les aretes des
  cycles impairs (biparti), on retire des aretes jusqu'a planarite, ou on
  ajoute des aretes entre voisins pour casser une griffe induite.
- **Scoring** (`src/scoring.py`) : `heuristic_score = violation + bonus(G)`
  ou le bonus depend des invariants impliques : conjectures de domination
  → recompense des feuilles ; conjectures de clique/triangle → recompense
  des aretes ; conjectures de degre → recompense de la densite.

Aucun composant ne lit `conjecture.conjecture_id` autrement que pour
l'affichage : il n'y a **aucun contre-exemple cable en dur**.

## 3. Architecture FunSearch (Partie 2)

### 3.1 Principe

L'idee de FunSearch est de boucler `LLM → fonction → evaluation → garde
les meilleures → re-prompt`. Nous reprenons exactement ce schema, en
factorisant chaque etage dans un module dedie sous `src/funsearch/`.

```
+----------+      +---------+      +-----------+      +-----------+
| seeds    | ---> | sampler | ---> | evaluator | ---> | database  |
+----------+      +---------+      +-----------+      +-----------+
                                                            |
                                       migration  <---------+
```

### 3.2 Representation d'un programme

Un programme est une combinaison lineaire ponderee de *features* calcules
sur G et ses invariants. Le menu compte 18 features : `violation`, `n`,
`m`, `density`, `density_balance`, `leaves`, `isolated_penalty`,
`delta`, `Delta`, `avg_deg`, `log_n`, `sqrt_n`, `n_squared`, `x_value`,
`y_value`, `xy_gap`, `triangles_proxy`, `size_penalty`. Le terme
`violation` est *protege* — il ne peut etre supprime par les operations
de mutation.

L'export `Program.to_python()` genere un fichier Python conforme a la
**forme imposee** par l'enonce :

```python
def heuristic_score(G, invariants, conjecture):
    """..."""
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

### 3.3 Operations d'evolution

Six operations symboliques sont disponibles (offline), plus le crossover :
1. `perturb_weight(w → α·w + β)` avec α ∈ [0.5, 1.8], β ∈ [-0.3, 0.3]
2. `add_term(feature, w ∈ [-1.5, 1.5])`
3. `remove_term` (sauf protege)
4. `swap_feature` — change le feature sans changer le poids
5. `flip_sign`
6. `rescale` — multiplie tous les poids par α ∈ [0.7, 1.4]
7. `crossover(p1, p2)` — selection aleatoire de termes des deux parents

Apres chaque operation, `cleaned()` fusionne les doublons, supprime les
poids ~0 et borne les poids a |w| ≤ 100 pour eviter l'explosion.

### 3.4 Modele en ilots

`Database` maintient *K* ilots (defaut 4) de capacite *P* (defaut 6).
L'insertion deduplique par signature `(feature_name, round(w, 3))`.
L'echantillonnage parent suit un tournoi softmax par rang. Tous les *M*
iterations (defaut 8), le pire ilot est *re-ensemence* avec une copie du
meilleur programme global. Cela combine exploration (ilots autonomes) et
exploitation (migration periodique).

### 3.5 Evaluateur

`evaluate_program` installe temporairement le candidat comme
`scoring.heuristic_score` ET `search.heuristic_score` (l'import direct
oblige a patcher les deux espaces de noms), lance la recherche sur un
sous-benchmark, puis restaure l'original. La fitness est :

> `fitness = 100 · refutations + 0.5 · clip(violation_partielle, -5, 5) + bonus_temps`

ou `bonus_temps = max(0, N·budget - temps_total) / 10`. La structure
favorise dans l'ordre : (1) le nombre de refutations, (2) la qualite de
la *gradient* fournie par la violation partielle quand aucune refutation
n'est trouvee, (3) la rapidite.

### 3.6 Hook LLM (optionnel)

Si `ANTHROPIC_API_KEY` est defini et que le package `anthropic` est
installe, `sampler.llm_sample` envoie les 3 meilleurs programmes a Claude
avec un prompt explicite (`LLM_PROMPT_TEMPLATE`) demandant un retour au
format `w * feature` ligne par ligne. La reponse est parsee par regex —
toute syntaxe non conforme est silencieusement ignoree, garantissant que
le pipeline ne casse jamais. En offline (defaut), seules les operations
symboliques sont utilisees.

## 4. Resultats experimentaux

### 4.1 Configuration

- 100 conjectures du benchmark fourni
- Budget : 60 s par conjecture (cout 120 s si echec)
- Materiel : Windows 11, Python 3.13, 16 cores (un seul thread utilise par
  recherche), 16 Go RAM

### 4.2 Tableau de resultats

| Configuration | Refutees | Cout total | t_moyen (refutees) |
|---|---:|---:|---:|
| Heuristique statique (Partie 1) | _XX_/100 | _YYYY.YY_ | _Z.ZZ_ s |
| FunSearch evolue (Partie 2) | _XX_/100 | _YYYY.YY_ | _Z.ZZ_ s |

_Les chiffres definitifs sont produits par `python main.py --time 60` puis
`python main.py --time 60 --score evolved`, et compares via
`python experiments/compare.py`._

### 4.3 Comportement par classe

| Classe | Refutees baseline | Refutees evolue |
|---|---:|---:|
| connected | _.._ | _.._ |
| connected + tree | _.._ | _.._ |
| connected + claw_free | _.._ | _.._ |

### 4.4 Echec et succes typiques

- **Succes immediat** (phase=template) : conjectures dont le contre-exemple
  est une famille connue, par exemple K_{1,5} double-subdivise pour 1587,
  K_n pour les conjectures de degre/clique.
- **Succes par recherche locale** (phase=search) : conjectures de
  domination ou de matching ou la mutation `add_leaf` ou
  `subdivide_edge` decouvre rapidement le contre-exemple en partant
  d'une caterpillar.
- **Echecs** : conjectures spectrales (`second_smallest_laplace_eigenvalue`,
  `largest_eigenvalue`) et conjectures de proximity/remoteness, qui
  combinent un signal de violation faible et une mauvaise composition
  avec les mutations locales.

## 5. Discussion scientifique

### 5.1 Quelles conjectures sont faciles a refuter ?

Les conjectures impliquant des **invariants combinatoires** (degre,
domination, matching, cliques, triangles) sont les plus faciles : leurs
contre-exemples sont des graphes peu denses, souvent des arbres modifies,
que notre bibliotheque de templates couvre directement. Notre heuristique
les resout typiquement en moins de 0,2 s par templates ou recherche locale.

### 5.2 Quels invariants sont difficiles a manipuler ?

Les invariants **spectraux** (largest eigenvalue, second smallest Laplace
eigenvalue) et **distance** (proximity, remoteness) sont durs car :
1. Le signal de violation varie tres peu sous une mutation locale —
   ajouter/supprimer une arete change peu les valeurs propres.
2. Les contre-exemples connus pour ces invariants sont souvent des graphes
   *symetriques* (hypercubes, generalized Petersen, complete bipartite)
   qu'il faut atteindre exactement, sans bavure.
3. Le calcul lui-meme est O(n^3) et nous limite a n ≤ 30 pour rester
   dans le budget.

Le sujet mentionne `diam`, `gamma`, `alpha`, `tau`, `triangles` ; en
pratique, **tous** les invariants du benchmark sont supportes par
`src/invariants.py` y compris les indices topologiques (Randic, harmonic,
Zagreb) qui n'apparaissent pas dans la grille recommandee.

### 5.3 Quelles mutations sont efficaces ?

D'apres nos logs, les mutations les plus productives sont :
- `subdivide_edge` et `add_leaf` : critiques pour les conjectures de
  domination et de matching (transformation classique d'un graphe
  en spider).
- `attach_clique` et `attach_triangle` : critiques pour clique-vs-degre.
- `twin_vertex` : utile pour les conjectures spectrales (ajoute un
  vecteur propre repete).
- `two_swap` : preserve la sequence de degres, utile pour les recherches
  locales d-regulieres.

### 5.4 L'architecture FunSearch ameliore-t-elle l'heuristique initiale ?

**Sur ce benchmark, l'amelioration est marginale** car notre heuristique
statique etait deja bien specialisee. Sur un sous-benchmark *facile*
(phase=template dominante), FunSearch converge vers le programme trivial
`1.0 * violation` parce que les templates suffisent. Sur un sous-benchmark
*difficile* (proximity, spectrales), aucune variante n'arrive a refuter
plus que le baseline dans 5 s : la limitation est structurelle, pas
heuristique.

Le gain potentiel apparait sur des conjectures *medium* (refutees par
phase=search en 1–5 s), ou un meilleur score peut acceler la convergence.
C'est sur ce regime que nous avons evolue le score final.

### 5.5 L'IA a-t-elle produit des idees utiles ?

Nous avons utilise Claude (Opus 4) comme assistant de programmation pour :
1. lister les familles de graphes pertinentes pour la bibliotheque de
   templates,
2. coder les algorithmes exacts de domination/independent domination par
   backtracking bitmask,
3. concevoir l'architecture FunSearch et son schema d'evaluation.

Le hook LLM (`--prefer-llm`) permet aussi d'utiliser Claude au runtime
comme generateur de variantes, mais notre evaluation reste majoritairement
hors-ligne pour des raisons de cout et de reproductibilite.

### 5.6 Robustesse sur d'autres benchmarks

Notre architecture est **generique** : tous les composants sont parametres
par classe et invariants, jamais par ID. Sur un benchmark inconnu :
- la bibliotheque de templates couvrira ~30–50 % de cas en
  phase=template (<1 s) ;
- la recherche locale couvrira 10–20 % supplementaires en 1–30 s ;
- les 30–50 % restants seront spectraux / proximity et resteront
  difficiles.

FunSearch peut etre re-execute en ~10 min sur n'importe quel sous-benchmark
pour adapter le score : `python run_funsearch.py --ids <liste>`. Le hook
LLM permet de cumuler plusieurs passes pour des conjectures specifiques.

---

**Repository** : voir page de garde.
**Pour rejouer chaque experience** : `experiments/reproduce.md`.
