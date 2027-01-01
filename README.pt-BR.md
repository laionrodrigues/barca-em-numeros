# Barça em Números

[![Daily update](https://github.com/laionrodrigues/barca-em-numeros/actions/workflows/update.yml/badge.svg)](https://github.com/laionrodrigues/barca-em-numeros/actions/workflows/update.yml)

[Read in English](README.md)

![A página: chances de título do Barça](docs/screenshot.jpg)

Previsões da temporada 2026-27 do FC Barcelona. A página tem estas partes:
- **Preditor de partida:** você escolhe o adversário do Barça, de qualquer uma das 8 competições, e vê as chances de vitória, empate e derrota e os placares mais prováveis, calculados na hora no navegador.
- **Chances de título:** as chances do Barça na La Liga, na Champions League, na Copa del Rey e na Supercopa, além da chance de ganhar pelo menos um desses títulos.
- **Como as chances mudaram:** as chances de título do Barça ao longo da temporada, um ponto por dia, com os pontos semanais do passado recalculados.
- **Próximos jogos:** os próximos três jogos do Barça, com as chances de vitória, empate e derrota.
- **O modelo acerta?** Um teste no passado com mais de 3.000 jogos: o erro (log-loss) comparado com um palpite ingênuo, e um gráfico de calibração.
- **Corrida pela artilharia:** a projeção de gols dos artilheiros da La Liga e a chance de cada um terminar como artilheiro (o Pichichi).

**Página no ar:** https://laionrodrigues.github.io/barca-em-numeros/

Os dados são atualizados todo dia pelo GitHub Actions. É um projeto de fã, não oficial, sem vínculo com o FC Barcelona.

## Como funciona

**Força dos times.** Cada time tem uma nota de ataque e uma de defesa. Os gols seguem uma distribuição de Poisson:

```
gols de A contra B ~ Poisson(exp(mu + mando + ataque_A - defesa_B))
```

As notas são ajustadas por máxima verossimilhança com todos os jogos desta temporada (e da anterior, quando disponível) em 8 competições: La Liga, Premier League, Bundesliga, Serie A, Ligue 1, Eredivisie, Primeira Liga e Champions League.
- **Jogos recentes pesam mais.** O ajuste usa um decaimento exponencial com meia-vida em dias.
- **Pouca informação é amortecida.** Uma penalidade (ridge) puxa para a média os times com poucos jogos.
- **As ligas ficam ligadas entre si.** Os jogos de Champions conectam as ligas, então dá para comparar um time espanhol com um inglês.

Código: `src/barca/model.py`.

**Preditor de partida.** As notas dos dois times dão os gols esperados de cada lado. A distribuição de Poisson transforma isso na chance de cada placar, de 0 a 0 até 10 a 10; somando os placares saem as chances de vitória, empate e derrota. A mesma conta roda em Python (`src/barca/poisson.py`) e no navegador (`site/js/poisson.js`). Um arquivo de teste compartilhado garante que as duas dão o mesmo resultado até a 12ª casa decimal.

**La Liga.** Simulação de Monte Carlo (`src/barca/league.py`). Cada jogo restante é disputado 10.000 vezes, com placares sorteados pelo modelo de partida. A chance de cada time ser campeão, ficar no top 4 ou cair é a fração das temporadas simuladas em que isso acontece.

**Champions League.** `src/barca/champions.py` termina a fase de liga de 36 times e depois joga o mata-mata:
- o playoff e as oitavas são montados pelas faixas de classificação;
- todos os confrontos têm ida e volta, menos a final, em campo neutro;
- quando os jogos do mata-mata aparecem nos dados, valem os confrontos e placares reais (com saldo agregado, prorrogação e pênaltis), e só o que falta é simulado.

**Copa del Rey e Supercopa.** O plano gratuito de dados não cobre essas copas, então `src/barca/wikicups.py` lê todo dia os quadros de jogos das páginas delas na Wikipédia: a fase atual, os resultados até agora e a divisão de cada time. O `data/cups.json` só diz qual página ler e o formato de cada fase. Código: `src/barca/cups.py`.

**Artilharia.** Para cada jogador da tabela de artilheiros da La Liga, a média de gols por jogo do clube até agora é projetada para os jogos que faltam ao clube, com variação de Poisson. Código: `src/barca/scorers.py`.

**Pelo menos um título.** É `1 - Π(1 - p)`, o que supõe que as competições são independentes.

**O modelo acerta?** `src/barca/backtest.py` anda pelo passado uma semana de cada vez, a partir de outubro de 2025: ajusta o modelo só com os jogos anteriores, prevê os jogos daquela semana nas 8 competições e compara com o que aconteceu. Em 3.252 jogos, o log-loss é 0,997, contra 1,072 de um palpite que sempre dá as mesmas chances de vitória do mandante, empate e vitória do visitante. O resultado mais provável acontece em 52% dos jogos, e as previsões são bem calibradas: quando o modelo diz 25%, acontece 25% das vezes.

**Histórico.** Cada atualização diária acrescenta um ponto em `site/data/history.json`. O comando `python -m barca.history` recalculou as semanas anteriores para a La Liga e a Champions, cada uma só com o que se sabia naquele dia (`src/barca/history.py`).

## Fontes de dados

- [football-data.org](https://www.football-data.org/) (plano gratuito): resultados e calendário das 8 competições acima.
- [Wikipedia](https://en.wikipedia.org/wiki/2026%E2%80%9327_La_Liga) (CC BY-SA): a tabela de artilheiros da La Liga.
- `data/cups.json`: qual página da Wikipédia tem cada copa, e o formato das fases.

## Como rodar localmente

Você precisa de Python 3.13+ e Node 18+ (o Node só é usado nos testes de JS).

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[test]"      # Windows; no macOS/Linux use .venv/bin/python
```

No Windows, se o projeto estiver numa pasta muito funda, crie o venv num caminho curto: os arquivos do scipy passam do limite de 260 caracteres.

**Com dados reais.** Crie uma chave gratuita no football-data.org e coloque num arquivo `.env` na raiz do projeto. O `.env` é ignorado pelo git.

```
FOOTBALL_DATA_TOKEN=sua-chave-aqui
```

Depois gere os dados e sirva a página:

```bash
python -m barca.build                         # baixa os dados e grava site/data/*.json (~1-2 min por causa do limite da API)
python -m http.server 8000 -d site            # abra http://localhost:8000
```

**Sem chave.** Gere dados sintéticos de demonstração e rode o build com eles:

```bash
python -c "from pathlib import Path; from tests.synth import write_demo_raw; write_demo_raw(Path('data/raw'))"
python -m barca.build --offline
```

## Testes

```bash
python -m pytest
node --test "tests/js/*.test.mjs"
```

## Limitações

Cada uma está marcada no código com um comentário `shortcut:`.
- Não considera lesões, escalações, minutos jogados nem transferências.
- Na La Liga, o desempate usa pontos, saldo e gols marcados. O confronto direto fica de fora.
- Empate num mata-mata vai para a prorrogação (um terço de jogo) e, se continuar, para os pênaltis, com 50% de chance para cada lado.
- Até o sorteio da Champions, o mata-mata é aproximado pelas faixas da tabela. Das oitavas em diante, as fases seguintes são sorteadas ao acaso, em vez de seguir a chave fixa da UEFA.
- Times sem dados (divisões inferiores na Copa) recebem uma nota padrão fraca.
- A projeção de artilharia ignora jogadores fora da tabela da Wikipedia.
- "Pelo menos um título" supõe competições independentes.

## O que aprendi

- **Medir o modelo, não só mostrar o resultado.** O teste no passado e o gráfico de calibração respondem a pergunta de quem lê: dá para confiar nesses números?
- **Simulação deixa perguntas difíceis fáceis.** Chance de título, de top 4 e caminho no mata-mata são o mesmo truque: jogar o resto da temporada 10.000 vezes e contar.
- **Dado real é bagunçado.** Gols da prorrogação escondidos no placar final, nomes de clubes diferentes entre as fontes, uma API grátis sem as copas nacionais: cada um pediu uma correção pequena e testada.
- **Automação precisa de proteções.** A atualização diária mantém os últimos dados bons quando uma fonte falha, mostra um aviso em vez de quebrar e nunca sobrescreve um commit enviado nesse meio-tempo.

## Estrutura

```
src/barca/     modelos, simulações e o build diário
site/          a página estática (HTML, CSS e JS puro); site/data guarda os JSON gerados
data/cups.json páginas das copas e formato das fases
tests/         testes pytest, testes JS, fixtures e dados sintéticos
.github/       atualização diária e publicação no GitHub Pages
```
