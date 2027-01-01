# Barça em Números: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** construir os modelos em Python (força dos times, La Liga, Champions,
copas e artilharia), o build diário que gera JSON e a página estática bilíngue
que mostra tudo, pronta para o GitHub Pages.

**Architecture:**
- `python -m barca.build` baixa as partidas (football-data.org) e os
  artilheiros (Wikipedia).
- Depois ajusta um modelo de Poisson, roda as simulações Monte Carlo e grava
  `site/data/*.json`.
- A página (`site/`, em HTML, CSS e JS puro) só lê esses JSON. O preditor de
  partida roda no navegador a partir de `site/data/params.json`.
- O GitHub Actions roda o build todo dia e publica `site/` no Pages.

**Tech Stack:** Python ≥ 3.13 (local 3.15) com numpy, scipy, requests e
pytest; JS puro (ES modules) testado com `node --test` (Node 26); GitHub
Actions e GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-21-barca-previsoes-design.md`

## Global Constraints

- **Dependências:** só numpy, scipy e requests (runtime) e pytest (testes). JS
  sem framework e sem biblioteca de gráficos: o SVG é feito à mão.
- **Chave da API:** só via a variável de ambiente `FOOTBALL_DATA_TOKEN`, ou
  pelo `.env` local (que está no `.gitignore`). Nunca em código, log ou commit.
- **football-data.org v4:**
  - base `https://api.football-data.org/v4`, header `X-Auth-Token`;
  - no máximo 10 requisições por minuto, então dormir 6,5 s depois de cada
    chamada;
  - competições `PD, PL, BL1, SA, FL1, DED, PPL, CL`;
  - temporada `2026`; a `2025` é opcional, e se for recusada vira só um aviso.
- **Wikipedia:** API MediaWiki, com User-Agent
  `barca-em-numeros/0.1 (portfolio project)`.
- **Nomes de time:** o campo `name` do football-data é o identificador em todo
  lugar. Constante `BARCA = "FC Barcelona"` em `src/barca/__init__.py`.
- **Simulações:** `n_sims=10_000` e `seed=0` por padrão.
- **Idioma:** código, nomes, comentários e testes em inglês; os textos da
  página existem em PT e EN.
- **Atalhos:** cada um leva o comentário
  `# shortcut: <limite>, <quando melhorar>`.
- **Página:**
  - sem escudo nem logo do FC Barcelona;
  - aviso "Projeto de fã, não oficial" / "Unofficial fan project";
  - créditos ao football-data.org e à Wikipedia (CC BY-SA);
  - nenhuma linguagem de aposta (odds, "palpite certo").
- **Nome do arquivo das copas:** o `data/copas.json` do spec se chama
  `data/cups.json`, porque o código é em inglês; `copas_updated` vira
  `cups_updated`.
- **Testes JS:** rodam com `node --test "tests/js/*.test.mjs"`.
- **Commits:** toda mensagem termina com a linha
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Comandos:** rodam em Git Bash na raiz do projeto. O Python do venv fica em
  `.venv/Scripts/python`, aqui abreviado como `PY`.

## Formatos compartilhados (Python escreve, JS lê)

```text
params.json   {"mu": float, "home_adv": float,
               "default_team": {"attack": float, "defence": float},
               "teams": {name: {"attack": float, "defence": float,
                                "short": str, "competitions": [code, ...]}}}
league.json   {"teams": [{"name","short","played","points","exp_points",
                          "p_title","p_top4","p_relegation"}],   # sorted by exp_points desc
               "focus": {"team": "FC Barcelona", "points_dist": {"<pts>": prob}}}
titles.json   {"laliga","champions","copa_del_rey","supercopa","at_least_one"}  # floats 0..1
scorers.json  {"players": [{"player","club","team","goals","exp_final","p10","p90","p_pichichi"}]}
meta.json     {"generated_at": ISO-8601 UTC, "data_through": "YYYY-MM-DD",
               "cups_updated": "YYYY-MM-DD", "warnings": [str]}
```

Expected goals, a mesma fórmula em Python e JS (time desconhecido →
`default_team`):

```text
λ_home = exp(mu + home_adv·[not neutral] + attack_home − defence_away)
λ_away = exp(mu + attack_away − defence_home)
```

## Review Focus

1. **Clube de artilheiro que não casa com exatamente um time da La Liga**
   (contratação, nome diferente, ambiguidade): erro com o nome do clube na
   mensagem, que vira aviso no build. Nunca sumir com o jogador em silêncio.
   → Task 7, `test_match_club_unknown_or_ambiguous_raises`.
2. **Nome de time com erro de digitação em `data/cups.json`:** aviso listando o
   nome. Nunca virar "time fraco" em silêncio.
   → Task 5, `test_validate_flags_unknown_names`.
3. **Jogos adiados, em andamento, cancelados e "FINISHED" sem placar:** adiado
   e em andamento contam como restantes; cancelado é ignorado; terminado sem
   placar é descartado com aviso. → Task 2, `test_parse_statuses`.
4. **`rowspan` da Wikipedia passando do fim da tabela** (acontece hoje):
   o parser não quebra e não inventa linhas. → Task 7,
   `test_parse_real_fixture`.
5. **Fonte falhou, ou um JSON está faltando:** o build mantém o arquivo
   anterior e registra o aviso; a página mostra o banner e as outras seções
   funcionam. → Task 8, `test_failed_section_keeps_previous_file`, e Task 10,
   passo de verificação do banner.

---

### Task 1: Projeto e matemática do Poisson (Python)

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/barca/__init__.py`,
  `src/barca/poisson.py`
- Create: `tests/test_poisson.py`, `tests/cases/match_cases.json`

**Interfaces:**
- Produces:
  - `barca.BARCA: str`
  - `expected_goals(params: dict, home: str, away: str, neutral: bool = False) -> tuple[float, float]`
  - `score_matrix(lam_home: float, lam_away: float, max_goals: int = 10) -> np.ndarray`:
    shape (11, 11), `[h, a]`, normalizada para somar 1.
  - `outcome_probs(lam_home, lam_away) -> tuple[float, float, float]`: (casa,
    empate, fora).
  - `top_scores(lam_home, lam_away, k: int = 5) -> list[tuple[int, int, float]]`:
    ordenado por prob desc, depois gols do mandante asc, depois gols do
    visitante asc.

- [ ] **Step 1: Setup.**
  - Fazer `git init -b main`.
  - `.gitignore` com `.venv/`, `.env`, `data/raw/`, `__pycache__/`,
    `*.egg-info/`, `.pytest_cache/`.
  - `pyproject.toml`: setuptools, layout `src`, nome `barca-em-numeros`,
    `requires-python = ">=3.13"`, deps `numpy`, `scipy`, `requests`, extra
    `test = ["pytest"]`, e `[tool.pytest.ini_options] pythonpath = ["."]`
    (para importar `tests.synth`).
  - Rodar `python -m venv .venv && PY -m pip install -e ".[test]"`.
- [ ] **Step 2: Testes que falham** em `tests/test_poisson.py`:

```python
PARAMS = {"mu": 0.1, "home_adv": 0.25, "default_team": {"attack": -0.4, "defence": -0.4},
          "teams": {"A": {"attack": 0.5, "defence": 0.3}, "B": {"attack": -0.2, "defence": -0.1}}}

def test_expected_goals_formula():
    lh, la = expected_goals(PARAMS, "A", "B")
    assert lh == pytest.approx(math.exp(0.1 + 0.25 + 0.5 + 0.1))
    assert la == pytest.approx(math.exp(0.1 - 0.2 - 0.3))

def test_neutral_drops_home_advantage():
    assert expected_goals(PARAMS, "A", "B", neutral=True)[0] == pytest.approx(math.exp(0.1 + 0.5 + 0.1))

def test_unknown_team_uses_default():
    assert expected_goals(PARAMS, "A", "Nobody") == expected_goals(
        {**PARAMS, "teams": {**PARAMS["teams"], "Nobody": PARAMS["default_team"]}}, "A", "Nobody")

def test_matrix_sums_to_one():
    assert score_matrix(1.4, 1.1).sum() == pytest.approx(1.0, abs=1e-12)

def test_stronger_team_is_favourite():
    h, d, a = outcome_probs(2.0, 0.8)
    assert h > a and h + d + a == pytest.approx(1.0)

def test_top_scores():
    s = top_scores(1.4, 1.1)
    assert len(s) == 5 and s[0][:2] == (1, 1)
    assert [p for *_, p in s] == sorted([p for *_, p in s], reverse=True)

def test_cases_file_matches_python():
    data = json.loads(Path("tests/cases/match_cases.json").read_text(encoding="utf-8"))
    for c in data["cases"]:
        lam = expected_goals(data["params"], c["home"], c["away"], c["neutral"])
        assert outcome_probs(*lam) == pytest.approx(tuple(c["outcome"]), abs=1e-12)
        assert [list(t) for t in top_scores(*lam)] == pytest.approx(c["top"], abs=1e-12)
```

- [ ] **Step 3:** rodar `PY -m pytest tests/test_poisson.py -v`. Esperado:
  FAIL (ImportError).
- [ ] **Step 4: Implementar `src/barca/poisson.py`.** A pmf de Poisson usa
  `scipy.stats.poisson.pmf` em `0..max_goals`; a matriz é o produto externo
  dividido pela soma.
- [ ] **Step 5: Gerar `tests/cases/match_cases.json`** com `{"params": PARAMS,
  "cases": [...]}`. Os 5 casos: (A,B,false), (B,A,false), (A,B,true),
  (A,"Nobody",false), (B,B,true). Cada caso tem `outcome` e `top`, calculados
  pelas funções do passo 4. É um script de uso único, não commitado.
- [ ] **Step 6:** `PY -m pytest tests/test_poisson.py -v`. Esperado: 7 passed.
- [ ] **Step 7:** fazer o commit com `feat: project setup and Poisson match model`.

### Task 2: Cliente football-data.org e tipo `Match`

**Files:**
- Create: `src/barca/footballdata.py`, `tests/test_footballdata.py`
- Create: `tests/fixtures/fd_matches.json`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Match`, com os campos
    `utc_date: datetime` (aware), `competition: str`, `stage: str`,
    `matchday: int | None`, `home: str`, `away: str`, `home_goals: int | None`,
    `away_goals: int | None` e a propriedade `finished: bool`
    (`home_goals is not None`).
  - `parse_matches(payload: dict, competition: str) -> tuple[list[Match], list[str]]`,
    que devolve (partidas, avisos).
  - `team_short_names(payload: dict) -> dict[str, str]`: `name` → `shortName`.
  - `fetch_matches(code: str, token: str, season: int, session=None) -> dict`:
    o JSON bruto.
  - `class FetchError(Exception)`.
  - `COMPETITIONS = ["PD","PL","BL1","SA","FL1","DED","PPL","CL"]`,
    `CURRENT_SEASON = 2026`.

- [ ] **Step 1: Fixture `tests/fixtures/fd_matches.json`.** Usa o formato v4:
  `{"matches": [{"utcDate", "status", "matchday", "stage", "homeTeam": {"name",
  "shortName"}, "awayTeam": {...}, "score": {"fullTime": {"home", "away"}}}]}`.
  São 6 partidas:
  - FINISHED 2-1;
  - AWARDED 3-0;
  - POSTPONED;
  - TIMED;
  - CANCELLED;
  - FINISHED com `fullTime` nulo.
- [ ] **Step 2: Testes que falham:**
  - `test_parse_statuses`: 4 partidas. Duas estão terminadas e duas restantes,
    com gols `None`. Uma linha de aviso cita a partida FINISHED sem placar.
  - `test_parse_fields`: `utc_date.tzinfo` não é None; `stage`, `matchday` e
    `competition` vêm preenchidos.
  - `test_team_short_names`: o mapa `name` → `shortName` está correto.
  - `test_fetch_retries_once_on_429`: uma sessão falsa devolve 429 e depois
    200. O resultado é o payload e a sessão recebe 2 chamadas.
    `time.sleep` recebe monkeypatch.
  - `test_fetch_raises_on_403`: `FetchError`, com o status na mensagem.
- [ ] **Step 3:** `PY -m pytest tests/test_footballdata.py -v`. Esperado: FAIL.
- [ ] **Step 4: Implementar.**
  - Terminadas: status `{"FINISHED","AWARDED"}` com placar.
  - Restantes: status `{"SCHEDULED","TIMED","POSTPONED","IN_PLAY","PAUSED","SUSPENDED"}`,
    com os gols forçados para `None`.
  - Qualquer outro status é descartado.
  - Fetch: `GET {base}/competitions/{code}/matches?season={season}` e
    `time.sleep(6.5)` depois de cada chamada. No 429, dormir 60 s e tentar uma
    vez; outro status diferente de 200 levanta `FetchError`.
- [ ] **Step 5:** `PY -m pytest tests/test_footballdata.py -v`. Esperado: 5
  passed.
- [ ] **Step 6:** fazer o commit com `feat: football-data.org client`.

### Task 3: Ajuste do modelo de força (Poisson com regularização e decaimento)

**Files:**
- Create: `src/barca/model.py`, `tests/synth.py`, `tests/test_model.py`

**Interfaces:**
- Consumes: `Match` e `expected_goals`, `outcome_probs`.
- Produces:
  - `fit(matches: list[Match], ref_date: date, half_life_days: float = 180.0, ridge: float = 5.0) -> dict`:
    devolve `params` sem `short`/`competitions`. Só usa partidas terminadas.
    Campo neutro quando `stage == "FINAL"`.
  - `holdout_logloss(matches, cutoff: date, half_life_days: float, ridge: float) -> float`:
    ajusta com os jogos antes de `cutoff` e mede a log-loss de V/E/D nos
    terminados depois.
  - `tests/synth.py`:
    `synth_matches(names: list[str], rounds: int = 4, played_rounds: int | None = None, seed: int = 1, comp: str = "PD", stage: str = "REGULAR_SEASON", start: date = date(2026, 8, 15)) -> tuple[list[Match], dict]`.
    Devolve as partidas e os params verdadeiros:
    - `attack` e `defence` ~ N(0, 0,35), `mu = 0,15`, `home_adv = 0,25`;
    - cada round tem todos os pares ordenados, 7 dias entre rounds;
    - rounds a partir de `played_rounds` ficam com gols `None`.

    Também `LALIGA_NAMES`, com 10 nomes reais do football-data: `"FC Barcelona"`,
    `"Real Madrid CF"`, `"Real Racing Club de Santander"`, `"CA Osasuna"`,
    `"RCD Espanyol de Barcelona"`, `"Málaga CF"`, `"Deportivo Alavés"`,
    `"Club Atlético de Madrid"`, `"Villarreal CF"`, `"Sevilla FC"`.

- [ ] **Step 1: Testes que falham** em `tests/test_model.py`:
  - `test_recovers_team_order`: correlação > 0,8 entre o ataque verdadeiro e o
    ajustado, e o mesmo para a defesa. Usa `synth_matches(LALIGA_NAMES,
    rounds=4)`.
  - `test_home_advantage_positive`: `0.1 < params["home_adv"] < 0.4`.
  - `test_ridge_shrinks_sparse_team`: adicionar um único jogo "Newcomer" 5-0. O
    ataque de "Newcomer" com `ridge=20` é menor que com `ridge=0.1`.
  - `test_recent_matches_weigh_more`: X x Y, 10 vezes 3-0 em jan/2026 e 10
    vezes 0-0 em dez/2026, com `ref_date = 2026-12-21`. O ataque de X com
    `half_life_days=30` é menor que com `10_000`.
  - `test_default_team_is_weak`: `default_team["attack"] ==
    np.percentile(attacks, 10)`, e o mesmo para a defesa.
  - `test_ignores_unplayed`: `played_rounds=2` roda sem erro.
  - `test_holdout_beats_uniform`: `holdout_logloss(...)` < `math.log(3)` nos
    dados sintéticos.
- [ ] **Step 2:** `PY -m pytest tests/test_model.py -v`. Esperado: FAIL.
- [ ] **Step 3: Implementar.** Minimizar com `scipy.optimize.minimize(method="L-BFGS-B")`,
  passando o gradiente analítico:

```text
w = 0.5 ** (age_days / half_life_days)
NLL = Σ_matches w · [ (λh − gh·ln λh) + (λa − ga·ln λa) ] + ridge · (Σ attack² + Σ defence²)
```

  `mu` e `home_adv` ficam fora da regularização.
- [ ] **Step 4:** `PY -m pytest tests/test_model.py -v`. Esperado: 7 passed.
- [ ] **Step 5:** fazer o commit com `feat: weighted ridge Poisson team strengths`.

### Task 4: Simulação da La Liga

**Files:**
- Create: `src/barca/league.py`, `tests/test_league.py`

**Interfaces:**
- Consumes: `Match`, `expected_goals` e `synth_matches`.
- Produces:
  - `table(matches: list[Match]) -> dict[str, dict]`: chaves `played`,
    `points`, `gd`, `gf`.
  - `simulate_league(matches, params, n_sims=10_000, seed=0, focus_team=BARCA, top_spots=4, relegation_spots=3) -> dict`:
    o formato de `league.json`, sem `short`.

- [ ] **Step 1: Testes que falham:**
  - `test_table_counts`: A vence B por 2-1 e B empata 0-0 com C. A fica com
    3 pts e gd +1; B e C com 1 pt.
  - `test_no_remaining_leader_wins`: o líder tem `p_title == 1.0`.
  - `test_probability_totals`, com `played_rounds=2`: a soma de `p_title` é 1,
    a de `p_top4` é 4 e a de `p_relegation` é 3 (abs 1e-9).
  - `test_seed_reproducible`: duas chamadas com o mesmo seed dão o mesmo
    resultado.
  - `test_focus_points_dist`: soma 1 e a menor chave é ≥ os pontos atuais do
    time foco.
- [ ] **Step 2:** `PY -m pytest tests/test_league.py -v`. Esperado: FAIL.
- [ ] **Step 3: Implementar.**
  - Vetorizar por simulação: em cada jogo restante,
    `rng.poisson(λ, size=n_sims)` e acumular arrays `(n_sims, n_teams)` de
    pontos, saldo e gols pró.
  - Ordenar por `np.lexsort` com pontos, saldo, gols pró e um desempate
    aleatório.
  - Comentário `# shortcut: no head-to-head tiebreak, add if title races tie
    often`.
- [ ] **Step 4:** `PY -m pytest tests/test_league.py -v`. Esperado: 5 passed.
- [ ] **Step 5:** fazer o commit com `feat: La Liga Monte Carlo`.

### Task 5: Mata-mata genérico, Copa del Rey e Supercopa

**Files:**
- Create: `src/barca/cups.py`, `data/cups.json`, `tests/test_cups.py`

**Interfaces:**
- Consumes: `expected_goals`.
- Produces:
  - `play_tie(params, a: str, b: str, legs: int, neutral: bool, rng) -> str`.
    Com 1 jogo, `a` é o mandante. Com 2 jogos, `a` recebe a ida. Empate é
    decidido nos pênaltis, 50/50.
  - `simulate_knockout(cup: dict, params, n_sims=10_000, seed=0) -> dict[str, float]`:
    devolve P(campeão) só para os times vivos.
  - `validate_cups(cups: dict, known: set[str]) -> list[str]`: avisos.
  - Formato de `data/cups.json`:

```json
{"updated": "YYYY-MM-DD",
 "copa_del_rey": {"draw": "random",
   "current_round": [{"home": "...", "away": "...", "legs": 1, "neutral": false, "winner": null}],
   "later_rounds": [{"legs": 1, "neutral": false, "host": "weaker"},
                    {"legs": 2, "neutral": false}, {"legs": 1, "neutral": true}]},
 "supercopa": {"draw": "fixed",
   "current_round": [{"home": "FC Barcelona", "away": "Club Atlético de Madrid", "legs": 1, "neutral": true, "winner": null},
                     {"home": "Real Sociedad de Fútbol", "away": "Real Madrid CF", "legs": 1, "neutral": true, "winner": null}],
   "later_rounds": [{"legs": 1, "neutral": true}]}}
```

  Regras dos campos:
  - `draw: "fixed"`: o vencedor do confronto 2i enfrenta o do 2i+1.
  - `draw: "random"`: os vencedores são embaralhados a cada rodada.
  - `host: "weaker"`: o time de menor `attack − defence` manda o jogo. Isso
    aproxima a regra da Copa de dar o mando ao time de divisão inferior.
  - `winner` preenchido: o confronto já aconteceu.

- [ ] **Step 1: Testes que falham:**
  - `test_strong_team_usually_wins`: a Supercopa com um time de `attack=2.0`
    dá a ele P > 0,9.
  - `test_probs_sum_to_one`, em chaves fixa e aleatória de 8 times.
  - `test_decided_tie_winner_advances`: com `winner="B"`, P(A) fica ausente ou
    é 0.
  - `test_two_leg_equal_teams_near_half`: dá 0,5 ± 0,03.
  - `test_validate_flags_unknown_names`: o nome "Barcelonaa" aparece num aviso.
- [ ] **Step 2:** `PY -m pytest tests/test_cups.py -v`. Esperado: FAIL.
- [ ] **Step 3:** implementar o laço em Python, simulação a simulação.
  Comentário: `# shortcut: no extra time, penalties 50/50`.
- [ ] **Step 4: Preencher `data/cups.json` real.**
  - A Supercopa é a do exemplo acima: Istambul, de 2 a 6 de fevereiro de 2027.
  - A Copa del Rey vem da seção de oitavas da página "2026–27 Copa del Rey" da
    Wikipedia, que dá os jogos de 6 de janeiro de 2027. Confirmar se o
    Barcelona está vivo; se caiu, ele fica fora do arquivo.
  - Os nomes no formato do football-data são conferidos na Task 13.
- [ ] **Step 5:** `PY -m pytest tests/test_cups.py -v`. Esperado: 5 passed.
- [ ] **Step 6:** fazer o commit com `feat: knockout simulator, Copa del Rey and Supercopa`.

### Task 6: Champions League (fase de liga e mata-mata)

**Files:**
- Create: `src/barca/champions.py`, `tests/test_champions.py`
- Modify: `tests/synth.py`, adicionando
  `synth_league_phase(names: list[str], rounds=8, played_rounds=6, seed=2) -> tuple[list[Match], dict]`
  (36 nomes, método do círculo, cada time enfrenta 8 adversários diferentes,
  stage `"LEAGUE_STAGE"`, comp `"CL"`). Os testes usam
  `[f"T{i}" for i in range(1, 37)]`.

**Interfaces:**
- Consumes: `table`, `play_tie`, `simulate_knockout` e `expected_goals`.
- Produces:
  - `playoff_ties(ranking: list[str], rng) -> list[tuple[str, str]]`: 8
    confrontos na ordem dos grupos (9/10 x 23/24), (11/12 x 21/22),
    (13/14 x 19/20), (15/16 x 17/18), dois por grupo, com o mais bem colocado
    em segundo (manda a volta).
  - `r16_ties(ranking, playoff_winners: list[str], rng) -> list[tuple[str, str]]`:
    8 confrontos na ordem da chave
    `[1/2-A, 7/8-A, 5/6-A, 3/4-A, 3/4-B, 5/6-B, 7/8-B, 1/2-B]`. Cada faixa de
    cabeças de chave enfrenta os vencedores do grupo espelhado do playoff:
    1/2 com 15-18, 3/4 com 13/14-19/20, 5/6 com 11/12-21/22 e 7/8 com
    9/10-23/24.
  - `simulate_champions(matches, params, n_sims=10_000, seed=0, bracket: dict | None = None) -> dict[str, float]`.
    Com `bracket`, que é uma chave de copa da Task 5 vinda de
    `cups.json["champions"]`, usa `simulate_knockout`.

- [ ] **Step 1: Testes que falham:**
  - `test_playoff_ties_respect_bands`: com `ranking = [f"T{i}" for i in range(1, 37)]`,
    o confronto 0 tem um time de {T9,T10} e outro de {T23,T24}, e o confronto 7
    um de {T15,T16} e outro de {T17,T18}.
  - `test_r16_top_seeds_opposite_halves`: T1 e T2 ficam nos confrontos 0 e 7.
  - `test_probs_sum_to_one`.
  - `test_strongest_team_most_likely`: o time com ataque +1,5 tem a maior P.
  - `test_bracket_override_used`: com uma chave de 2 times, só esses 2 têm P > 0.
- [ ] **Step 2:** `PY -m pytest tests/test_champions.py -v`. Esperado: FAIL.
- [ ] **Step 3: Implementar.** Mata-mata: os confrontos de playoff, oitavas,
  quartas e semi são em ida e volta. As quartas pareiam os confrontos
  consecutivos das oitavas; a final é em jogo único em campo neutro.
  Comentários:
  - `# shortcut: approximates UEFA's bracket draw; real draw goes in cups.json["champions"]`;
  - `# shortcut: table tiebreak pts/gd/gf only`.
- [ ] **Step 4:** `PY -m pytest tests/test_champions.py -v`. Esperado: 5
  passed.
- [ ] **Step 5:** fazer o commit com `feat: Champions League simulation`.

### Task 7: Artilharia (parser da Wikipedia e simulação)

**Files:**
- Create: `src/barca/scorers.py`, `tests/test_scorers.py`
- Existe: `tests/fixtures/wiki_scorers.txt`, a seção verbatim de 2026-12-21.

**Interfaces:**
- Produces:
  - `fetch_scorers_section(session=None) -> str`. Faz
    `action=parse&page=2026–27_La_Liga&prop=wikitext&format=json&formatversion=2`
    e recorta de `===Top goalscorers===` até o próximo cabeçalho `===`.
  - `parse_scorers(wikitext: str) -> list[dict]`, devolvendo
    `[{"player","club","goals"}]`. Levanta `ParseError` se o cabeçalho não for
    Rank/Player/Club/Goals ou se vier vazio.
  - `match_club(club: str, team_names: list[str]) -> str`. Normaliza: minúsculas,
    sem acento, tira as palavras `{fc, cf, club, de, ca, rcd, cd, ud, sd, rc,
    sad}`. Depois procura os times cujas palavras contêm todas as do clube.
    Precisa haver exatamente um, senão levanta `ValueError` com o nome do clube.
    Começa com `CLUB_ALIASES = {"athletic bilbao": "Athletic Club"}`.
  - `simulate_scorers(scorers, played: dict[str, int], remaining: dict[str, int], n_sims=10_000, seed=0) -> list[dict]`.
    Cada item de `scorers` traz `{"player","club","team","goals"}`, onde
    `team` é o nome no football-data que o build obtém com `match_club`. As
    chaves de `played` e `remaining` são esses nomes, e a saída segue
    `scorers.json`.
    A taxa é `goals / played[team]`. Empate no Pichichi divide a
    probabilidade.

- [ ] **Step 1: Testes que falham:**
  - `test_parse_real_fixture`: 11 jogadores. O 1º é
    `{"player": "Raphinha", "club": "Barcelona", "goals": 24}`.
    Fermín López tem 10 gols (rowspan). Roberto Fernández aparece com o nome de
    exibição. O clube do Grimaldo é `"Atlético Madrid"` (nobreak). Mikautadze
    tem 8 e não há linha 12.
  - `test_parse_bad_header_raises`: cabeçalho trocado → `ParseError`.
  - `test_fetch_slices_section`: sessão falsa com o JSON
    `{"parse": {"wikitext": "x\n===Top goalscorers===\nT\n===Hat-tricks===\ny"}}`
    devolve uma seção que contém `T` e não contém `Hat-tricks`.
  - `test_match_club_known`: todos os clubes da fixture casam com
    `LALIGA_NAMES`. Também `"Athletic Bilbao"` → `"Athletic Club"`.
  - `test_match_club_unknown_or_ambiguous_raises`: `"Getafe"` levanta
    `ValueError` com "Getafe" na mensagem. `"Madrid"` contra `["Real Madrid
    CF", "Club Atlético de Madrid"]` também levanta.
  - `test_simulate_no_remaining`: `exp_final == goals` e o líder tem
    `p_pichichi == 1.0`.
  - `test_simulate_tie_splits`: dois jogadores com 10 gols e nada restante
    ficam com 0,5 cada.
- [ ] **Step 2:** `PY -m pytest tests/test_scorers.py -v`. Esperado: FAIL.
- [ ] **Step 3: Implementar.**
  - Parser: as linhas são separadas por `|-`. Um rowspan vale para as próximas
    N linhas *que existirem*.
  - `[[a|b]]` → `b`, `[[a]]` → `a`, `{{nobreak|x}}` → `x`. Remover
    `{{#invoke:...}}` e `<ref>...</ref>`.
  - Comentário `# shortcut: ignores injuries/minutes, upgrade with minutes data`.
- [ ] **Step 4:** `PY -m pytest tests/test_scorers.py -v`. Esperado: 7 passed.
- [ ] **Step 5:** fazer o commit com `feat: Pichichi race from Wikipedia scorers`.

### Task 8: Build (orquestração, saídas e fallback)

**Files:**
- Create: `src/barca/build.py`, `tests/test_build.py`
- Modify: `tests/synth.py`, adicionando
  `to_fd_payload(matches: list[Match]) -> dict` (o inverso de `parse_matches`)
  e `write_demo_raw(raw_dir: Path) -> None`. Esse último grava:
  - `PD_2026.json` a partir de `synth_matches(LALIGA_NAMES, played_rounds=2)`;
  - `CL_2026.json` a partir de `synth_league_phase` com `"FC Barcelona"` e
    `"Real Madrid CF"` entre os 36 nomes;
  - uma cópia de `tests/fixtures/wiki_scorers.txt` como `wiki_scorers.txt`.

**Interfaces:**
- Consumes: tudo o que as Tasks 1 a 7 produzem.
- Produces:
  - CLI `python -m barca.build [--offline] [--raw data/raw] [--out site/data] [--cups data/cups.json] [--sims 10000] [--today YYYY-MM-DD]`.
  - `main(argv: list[str] | None = None) -> int`.
  - `load_token(env: Mapping[str, str], dotenv: Path) -> str | None`.

- [ ] **Step 1: Testes que falham:**
  - `test_offline_build_writes_all_files`: `write_demo_raw(tmp/raw)` e depois
    `main([... "--offline", "--sims", "300", "--today", "2026-12-21"])` → 0.
    Os 5 JSON existem, todas as probabilidades estão em [0,1] e `titles` tem as
    5 chaves. `at_least_one == 1 - Π(1-p)`. `params.teams["FC Barcelona"]["competitions"]`
    contém `"PD"`.
  - `test_failed_section_keeps_previous_file`: um `scorers.json` prévio tem
    `{"players": [], "marker": 1}`. Apagar `wiki_scorers.txt` do raw e rodar.
    O `scorers.json` ainda tem o marker e `meta.warnings` cita "scorers".
  - `test_load_token`: o env tem prioridade. Com o `.env` dizendo
    `FOOTBALL_DATA_TOKEN=abc`, devolve `"abc"`. Sem nenhum dos dois, devolve
    None.
  - `test_online_without_token_exits_2`.
- [ ] **Step 2:** `PY -m pytest tests/test_build.py -v`. Esperado: FAIL.
- [ ] **Step 3: Implementar.**
  - **Seções e o que cada uma faz:**
    - `matches`: no modo online, busca as 8 competições de 2026 e grava em
      `raw/{code}_{season}.json`; a temporada 2025 só gera aviso se falhar. No
      modo offline, lê os arquivos que existirem.
    - `league`: roda sobre o PD de 2026.
    - `champions`: usa o CL de 2026 e `cups.get("champions")`.
    - `cups`: inclui os avisos de `validate_cups`.
    - `scorers`: `played` e `remaining` vêm do PD de 2026.
  - **Falhas:** cada seção roda num `try`. Se uma falha, o arquivo anterior não
    é tocado e entra o aviso `"<section> failed: <msg>"`. Se `matches` falhar,
    todas falham.
  - **Saídas:** `meta.json` é sempre escrito. Código de saída: 0, ou 1 se
    `params.json` não existir no fim, ou 2 se faltar o token no modo online.
  - **Títulos:** `titles` usa `.get(BARCA, 0.0)`, então eliminado vale 0.
  - **Nome curto:** `short` vem de `team_short_names`. As `competitions` saem só
    da temporada 2026.
- [ ] **Step 4:** `PY -m pytest -v`. Esperado: tudo verde.
- [ ] **Step 5:** fazer o commit com `feat: daily build pipeline with fallback`.

### Task 9: Matemática e traduções em JS

**Files:**
- Create: `site/js/poisson.js`, `site/js/i18n.js`
- Create: `tests/js/poisson.test.mjs`, `tests/js/i18n.test.mjs`

**Interfaces:**
- Consumes: o formato de `params.json` e `tests/cases/match_cases.json`.
- Produces: ES modules.
  - `poisson.js`:
    - `expectedGoals(params, home, away, neutral) -> [lh, la]`;
    - `scoreMatrix(lh, la, maxGoals = 10) -> number[][]` (normalizada);
    - `outcomeProbs(lh, la) -> [home, draw, away]`;
    - `topScores(lh, la, k = 5) -> [h, a, p][]` (mesma ordem do Python).
  - `i18n.js`:
    - `STRINGS = {pt: {...}, en: {...}}`;
    - `detectLang(stored: string | null, navigatorLang: string) -> "pt" | "en"`;
    - `t(lang, key, vars = {}) -> string`, trocando `{nome}` pelo valor.

- [ ] **Step 1: Testes que falham:**
  - `poisson.test.mjs`: em cada caso do arquivo, `outcomeProbs(...expectedGoals(...))`
    e `topScores` batem com os valores esperados, com diferença ≤ 1e-12.
  - `i18n.test.mjs`: as chaves de `pt` e `en` são idênticas e nenhum valor é
    vazio.
    - `detectLang(null, "pt-BR") === "pt"`;
    - `detectLang(null, "en-US") === "en"`;
    - `detectLang("en", "pt-BR") === "en"`;
    - `t("pt", "x", {n: 3})` faz a substituição.
- [ ] **Step 2:** `node --test "tests/js/*.test.mjs"`. Esperado: FAIL.
- [ ] **Step 3: Implementar.** A pmf é iterativa (`p_k = p_{k-1}·λ/k`), na mesma
  normalização do Python. `STRINGS` traz já todas as chaves usadas pela Task
  10, incluindo os textos de "Como funciona" (3 a 5 frases por modelo, com os
  atalhos) nos dois idiomas.
- [ ] **Step 4:** `node --test "tests/js/*.test.mjs"`. Esperado: tudo passa.
- [ ] **Step 5:** fazer o commit com `feat: browser Poisson model and PT/EN strings`.

### Task 10: A página

**Files:**
- Create: `site/index.html`, `site/css/style.css`, `site/js/app.js`
- Modify: `site/js/i18n.js`, só para acrescentar chaves.

**Interfaces:**
- Consumes: `site/data/*.json` (os formatos do topo), `poisson.js` e `i18n.js`.

- [ ] **Step 1: Carregar as skills.** Ler `frontend-design:frontend-design`
  para a direção visual e `dataviz` antes do primeiro gráfico. A base de cores
  é grená (`#A50044`) e azul (`#004D98`); o contraste mínimo é WCAG AA.
- [ ] **Step 2: Gerar dados de demonstração.**
  - Rodar `PY -c "from pathlib import Path; from tests.synth import write_demo_raw; write_demo_raw(Path('data/raw'))"`.
  - Depois `PY -m barca.build --offline --sims 2000`.
  - Os dados de `site/data` gerados agora não são commitados; os reais vêm na
    Task 13.
- [ ] **Step 3: Implementar a página conforme o spec, seção "A página".**
  - **Topo:** aviso de projeto de fã, data dos dados e botão PT/EN.
  - **Partida:**
    - os `<select>` têm `<label>` e agrupam os times por competição com
      `optgroup`; ficam só os times que têm `competitions`;
    - o mando de campo tem as opções casa A, casa B e neutro;
    - a barra de V/E/D e o top 5 de placares mudam a cada escolha.
  - **Títulos:**
    - 5 cartões do Barça, com a data das copas (`meta.cups_updated`) perto dos
      cartões da Copa e da Supercopa;
    - a tabela da La Liga com campeão %, top 4 % e rebaixamento %;
    - o histograma de `focus.points_dist` em SVG.
  - **Artilharia:** a tabela tem os jogadores do Barça destacados.
  - **Como funciona.**
  - **Rodapé:** créditos e link do repositório.
  - **Formatação:** números e datas via `Intl.NumberFormat` e `DateTimeFormat`
    no idioma escolhido, que fica salvo em `localStorage["lang"]`.
  - **Dados com problema:** com `meta.warnings` não vazio, um banner discreto.
    Se um JSON não carregar, a seção dele mostra "indisponível" e as outras
    funcionam.
- [ ] **Step 4: Verificar no browser pane.**
  - Servir com `PY -m http.server 8000 -d site`.
  - Conferir no desktop e com 375 px de largura.
  - Trocar PT/EN.
  - Mudar os times e ver os números mudarem.
  - Pôr um aviso em `meta.json` e ver o banner.
  - Apagar `scorers.json` e ver só aquela seção como "indisponível".
  - Restaurar os arquivos depois.
- [ ] **Step 5:** `node --test "tests/js/*.test.mjs"`. Esperado: passa, com as chaves PT/EN
  ainda idênticas.
- [ ] **Step 6:** fazer o commit com `feat: bilingual static page`.

### Task 11: READMEs

**Files:**
- Create: `README.md` (EN), `README.pt-BR.md` (PT)

- [ ] **Step 1: Escrever os dois READMEs**, com as mesmas seções:
  - o que é e o link da página (placeholder até a Task 13);
  - como funciona, com um parágrafo por modelo e sem fórmula além da do
    Poisson;
  - fontes e atribuição;
  - como rodar localmente: venv, `pip install -e ".[test]"`, `.env`,
    `python -m barca.build`, servidor;
  - testes (`pytest` e `node --test "tests/js/*.test.mjs"`);
  - limitações (a lista dos `# shortcut:`);
  - aviso de que não é oficial.

  Cada README tem um link para o outro no topo.
- [ ] **Step 2: Conferir** se cada comando do README roda como está escrito.
- [ ] **Step 3:** fazer o commit com `docs: README in English and Portuguese`.

### Task 12: Atualização diária e publicação (GitHub Actions)

**Files:**
- Create: `.github/workflows/update.yml`

- [ ] **Step 1: Escrever o workflow.**
  - **Gatilhos:** `schedule: cron "0 6 * * *"`, `workflow_dispatch` e `push`
    na `main`.
  - **Permissões:** `contents: write`, `pages: write`, `id-token: write`.
  - **Job `build`, passo a passo:**
    1. checkout;
    2. `actions/setup-python` com `3.14` e `actions/setup-node` com `24`;
    3. `pip install -e ".[test]"`;
    4. `pytest` e `node --test "tests/js/*.test.mjs"`;
    5. `python -m barca.build` com `FOOTBALL_DATA_TOKEN: ${{ secrets.FOOTBALL_DATA_TOKEN }}`;
    6. se `site/data` mudou, commit como `github-actions[bot]` com
       `[skip ci]` e `git push`.
  - **Publicação:** `actions/upload-pages-artifact` com `path: site`, depois o
    job `deploy` com `actions/deploy-pages`.
  O workflow só é validado no primeiro run, na Task 13: não há validador de
  YAML sem acrescentar dependência.
- [ ] **Step 2:** fazer o commit com `ci: daily data update and Pages deploy`.

### Task 13: Dados reais, ajuste final e publicação (com o dono)

- [ ] **Step 1: Chave (dono).** O dono se cadastra em football-data.org e cria
  o `.env` com `FOOTBALL_DATA_TOKEN=...`.
- [ ] **Step 2:** rodar `PY -m barca.build`. Esperado: código 0 e
  `meta.warnings` sem erro de seção.
- [ ] **Step 3: Conferir as suposições com os dados reais.**
  - Os nomes do PD casam com todos os clubes dos artilheiros; se não, ajustar
    `CLUB_ALIASES` e acrescentar um caso de teste.
  - O stage da fase de liga da CL é `"LEAGUE_STAGE"`; se não, corrigir a
    constante e o synth.
  - Os nomes em `data/cups.json` existem em `params.teams`.
  - Registrar se a temporada 2025 foi aceita.
- [ ] **Step 4: Ajuste.** Rodar `holdout_logloss` com `cutoff` = 4 semanas
  atrás, testando half_life {90, 180, 365} × ridge {1, 5, 20}. Gravar os
  melhores valores como padrão de `fit`, com um comentário mostrando a tabela.
- [ ] **Step 5: Sanidade.** Os pontos e a posição do Barça no `league.json`
  batem com a tabela da Wikipedia na data. A artilharia bate com a tabela da
  Wikipedia.
- [ ] **Step 6:** conferir a página com os dados reais no browser pane, no
  desktop e no celular.
- [ ] **Step 7:** fazer o commit com `data: first real build`, incluindo
  `site/data`.
- [ ] **Step 8: Publicação (dono).**
  1. O dono cria o repositório público `barca-em-numeros` no GitHub.
  2. Fazer `git remote add origin ...` e `git push -u origin main`; o login
     quem faz é o dono.
  3. O dono cadastra o secret `FOOTBALL_DATA_TOKEN`.
  4. O dono ativa o Pages com "Source: GitHub Actions".
  5. O dono roda o workflow manualmente.
- [ ] **Step 9:** conferir se o workflow passou e se a URL pública abre. Pôr a
  URL nos dois READMEs e fazer o commit.
