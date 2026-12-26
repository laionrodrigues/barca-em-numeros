# Barça em Números: previsões da temporada 2026-27 (design)

Data: 2026-12-21 · Status: rascunho para aprovação

## Intenção

Um projeto de portfólio de ciência de dados. Modelos em Python estimam:
- o resultado de partidas (o preditor);
- as chances do Barcelona em cada título da temporada 2026-27;
- a corrida de artilharia da La Liga.

Os resultados ficam numa página web pública que se atualiza sozinha todo dia.

O dono do projeto não escreve código: o Claude escreve tudo. O dono precisa
conseguir **explicar** os modelos, porque em entrevista vão perguntar. Por isso a
explicação em linguagem simples é parte do produto, não um extra.

## Objetivos

1. **Preditor de partida.** O visitante escolhe dois times quaisquer das
   competições cobertas e quem joga em casa (ou campo neutro). A página mostra
   P(vitória mandante), P(empate) e P(vitória visitante), além dos 5 placares
   mais prováveis. O cálculo roda no navegador e responde na hora.
2. **Chances de título do Barça.** A % de ganhar La Liga, Champions League,
   Copa del Rey e Supercopa, e a % de ganhar pelo menos um título. A La Liga
   também mostra a tabela de probabilidades de todos os 20 times (campeão,
   top 4, rebaixamento).
3. **Artilharia.** A projeção de gols no fim da temporada e a % de ser Pichichi
   (artilheiro da La Liga) para os jogadores da tabela de artilheiros, com
   destaque para os do Barça.
4. **Atualização diária automática.** A página mostra a data dos dados.
5. **Pronto para portfólio.** Um repositório público com README que explica a
   metodologia em linguagem simples, testes automáticos e um link público que
   funciona.

## Não-objetivos (v1)

- Placar ao vivo durante o jogo.
- Outras competições além das quatro do Barça; artilharia da Champions.
- xG, escalações, lesões, minutos jogados.
- Odds de casas de apostas.
- Comparar previsões passadas com resultados reais (calibração). É um bom item
  para a v2.
- Login, servidor, banco de dados.

## Anti-objetivos (falha mesmo que "funcione")

- A página demora para abrir ou quebra quando uma fonte de dados falha. Nesse
  caso ela mostra os últimos dados bons, com um aviso.
- Número sem explicação: toda probabilidade tem um "como calculamos" ao alcance.
- Parecer oficial do FC Barcelona. Sem escudo nem logo; a página diz que é um
  projeto de fã, não oficial. As cores (grená e azul) podem ser usadas.
- Linguagem de aposta.

## Restrições

- **Custo zero.** Plano grátis do football-data.org, GitHub Actions e GitHub
  Pages.
- **Plano grátis do football-data.org (v4)**, conferido em 2026-12-21:
  - cobre La Liga, Premier League, Bundesliga, Serie A, Ligue 1, Eredivisie,
    Primeira Liga e Champions League, entre outras;
  - inclui tabelas e partidas (calendário e resultados, com atraso);
  - limite de 10 requisições por minuto;
  - **não inclui** artilheiros, Copa del Rey nem Supercopa.
- **A chave da API é do dono.** Ele se cadastra, guarda a chave num `.env`
  local (ignorado pelo git) e a cadastra como secret `FOOTBALL_DATA_TOKEN` no
  GitHub. A chave nunca aparece no código nem no chat.
- **ClubElo** (api.clubelo.com) não respondeu nos testes de 2026-12-21. Não
  usar.
- **Wikipedia** é CC BY-SA: atribuição obrigatória na página.
- **Máquina do dono:** Windows 11, Python 3.15, Node 26 e git. Sem `gh` CLI.
  No GitHub Actions, usar a versão de Python que tiver wheels de
  numpy/scipy disponíveis.

## Abordagens consideradas

1. **Streamlit** (rejeitada). Tudo em Python e recalculado no servidor a cada
   clique. O app grátis "dorme" depois de horas sem visita, e o próximo
   visitante (um recrutador) espera de 30 s a 1 min.
2. **Python gera dados + site estático** (**escolhida pelo dono**). Os modelos
   rodam em Python uma vez por dia no GitHub Actions e salvam JSON. A página
   (HTML, CSS e JS, sem framework) fica no GitHub Pages. O preditor de partida
   roda no navegador usando os parâmetros do modelo exportados em JSON.
   - Ganhos: a página abre sempre rápido e tem visual próprio.
   - Custo: código em JS, escrito pelo Claude.
3. **Servidor Python + frontend separado** (descartada pelo dono). Dá mais
   trabalho sem melhorar os modelos.

## Dados (decisão do Claude)

| Fonte | O quê | Como |
|---|---|---|
| football-data.org v4 | Partidas (resultados e jogos futuros) e tabelas de PD, PL, BL1, SA, FL1, DED, PPL e CL | Temporada atual. Incluir a anterior, com peso menor, se o plano grátis permitir. Respeitar 10 req/min. |
| Wikipedia (API MediaWiki, sem chave) | Tabela de artilheiros da La Liga 2026-27 (posição, jogador, clube, gols) | Página "2026–27 La Liga", seção de artilheiros. Validar o formato e falhar de forma explícita se mudar. |
| `data/copas.json` (manual) | Chaveamento atual da Copa del Rey e da Supercopa: quem está vivo, confrontos e mandos | O Claude atualiza quando o dono pedir, umas 6 vezes na temporada. A página mostra a data dessa atualização separada. |

Estado das copas em 2026-12-21:
- **Supercopa 2027:** em Istambul, de 2 a 6 de fevereiro. Semifinais Barcelona x
  Atlético e Real Sociedad x Real Madrid; final em jogo único, campo neutro.
- **Copa del Rey:** oitavas em 6 de janeiro de 2027 (sorteio em 18/12).
  Quartas em janeiro, semifinais em ida e volta (10/02 e 03/03), final em
  24/04 em Sevilha.
- Na implementação, confirmar se o Barça passou da fase de 32.

## Modelos

1. **Força dos times (Poisson).** Gols de A contra B ~
   Poisson(exp(μ + ataque_A − defesa_B + mando)).
   - O ajuste usa todos os jogos das 8 competições, com peso maior para jogos
     recentes (decaimento no tempo).
   - Uma regularização puxa para a média os times com poucos jogos. Os jogos de
     Champions ligam as forças das ligas entre si.
   - Times fora das ligas cobertas: os de Champions (ex.: Brugge, Galatasaray)
     ficam só com os jogos de Champions, mais regularização. Os de divisões
     inferiores na Copa recebem uma força padrão fraca. Isso é um atalho e deve
     ficar documentado no código.
2. **Preditor de partida.** P(placar) = Poisson(λ_casa) × Poisson(λ_fora), para
   placares de 0 a 10; somando, saem V/E/D e o top 5 de placares.
   - Campo neutro: sem o termo de mando.
   - A mesma fórmula existe em Python (simulações) e em JS (página). Um teste
     garante que as duas dão o mesmo número.
3. **La Liga.** A partir da tabela atual, simula os jogos restantes 10.000
   vezes.
   - Desempate simplificado: pontos, saldo, gols pró. O confronto direto fica
     de fora; é um atalho documentado.
   - Saída: % de campeão, top 4 e rebaixamento por time, mais a distribuição de
     pontos finais do Barça.
4. **Champions League.**
   - Simula as rodadas restantes da fase de liga. Do 1º ao 8º vão direto às
     oitavas; do 9º ao 24º jogam o playoff.
   - O mata-mata segue o chaveamento por faixas de classificação, com sorteio
     aproximado dentro de cada faixa.
   - Ida e volta: mando alternado, e empate no agregado decidido nos pênaltis
     (50/50). A final é em campo neutro.
5. **Copa del Rey.** Começa no chaveamento de `copas.json`. Jogo único com mando
   definido no arquivo; semifinal em ida e volta; final em campo neutro; empate
   decidido nos pênaltis (50/50).
6. **Supercopa.** Semifinais e final em jogo único, campo neutro, pênaltis 50/50.
7. **Pelo menos um título.** 1 − Π(1 − p_competição), supondo que as
   competições são independentes. É um atalho e deve ser dito na página.
8. **Artilharia.**
   - Taxa do jogador = gols ÷ jogos do clube até agora.
   - Gols restantes ~ Poisson(taxa × jogos restantes do clube na La Liga),
     simulados 10.000 vezes.
   - Saída: média e faixa de 80% de gols no fim da temporada, e % de Pichichi
     (empate divide).
   - Atalho: ignora lesões e minutos. Melhoraria com dados de minutos, que não
     são grátis.

Todas as simulações usam semente fixa, para que o mesmo dado gere o mesmo
número.

## A página

- **Bilíngue, português (pt-BR) e inglês**, porque o portfólio mira vagas no
  Brasil e fora.
  - Um botão PT/EN troca o idioma. O idioma inicial vem do navegador e a escolha
    fica salva.
  - Todo o texto fica num único arquivo de traduções. Números e datas seguem o
    formato do idioma escolhido.
- Uma página com três seções: **Partida**, **Títulos** e **Artilharia**, mais
  **Como funciona**.
- **Topo:** título, "dados de DD/MM/AAAA" e o aviso "projeto de fã, não oficial".
- **Partida:** dois seletores de time e um seletor de mando (casa A / casa B /
  neutro). Mostra uma barra de V/E/D e o top 5 de placares, recalculados ao
  escolher.
- **Títulos:**
  - cartões do Barça com a % em cada competição e "pelo menos um";
  - tabela da La Liga com campeão %, top 4 % e rebaixamento %;
  - histograma dos pontos finais do Barça.
- **Artilharia:** tabela de jogadores com gols atuais, projeção (média e faixa)
  e % de Pichichi. Jogadores do Barça destacados.
- **Como funciona:** cada modelo em 3 a 5 frases simples, mais os atalhos
  assumidos.
- **Rodapé:** créditos ao football-data.org e à Wikipedia (CC BY-SA) e link
  para o repositório.
- Funciona bem no celular. Abre rápido, sem framework; bibliotecas leves de
  gráfico são aceitáveis.
- Se o último build marcou uma fonte como falha, mostra um aviso discreto com a
  data dos últimos dados bons.

## Estrutura do repositório

```
barca-em-numeros/
  src/barca/
    fetch.py           # football-data.org + Wikipedia, com cache e limite de taxa
    model.py           # ajuste do Poisson, exporta forças dos times
    league.py          # simulação La Liga
    cups.py            # Champions, Copa, Supercopa
    scorers.py         # artilharia
    build.py           # roda tudo e escreve site/data/*.json
  data/copas.json      # chaveamento manual das copas
  site/                # index.html, app.js, style.css, data/*.json (gerados)
  tests/               # pytest + teste do JS (node --test)
  .github/workflows/update.yml   # diário: build → commit dos JSON → Pages
  README.md            # inglês: o que é, como funciona, como rodar
  README.pt-BR.md      # o mesmo em português
```

Nomes no código, comentários e testes ficam em inglês, que é o padrão para
quem lê de fora.

Dependências Python: numpy, scipy e requests; pytest nos testes.
JS: nenhum framework.

## Testes

- **Poisson:** as probabilidades somam 1; o time mais forte é favorito; o mando
  aumenta a chance do mandante.
- **Python e JS** dão o mesmo P(V/E/D) para os mesmos casos (um arquivo de casos
  compartilhado).
- **Liga:** sem jogos restantes, o líder é campeão com 100%; com semente fixa, o
  resultado se repete.
- **Copas:** um chaveamento com um time muito mais forte dá a ele a maior chance;
  as chances de título somam 100%.
- **Artilharia:** o parser roda contra uma página salva da Wikipedia (fixture) e
  falha de forma explícita se o formato mudar.
- **Build:** se uma fonte falhar, mantém o JSON anterior e marca o aviso.

## O que o dono precisa fazer (o Claude não pode fazer por ele)

Ordem de construção: tudo é construído e testado primeiro **localmente, com
dados salvos** (fixtures). Só a última fase precisa do dono:

1. **Chave da API.** Cadastrar-se no football-data.org e colocar a chave no
   `.env` local. Sem ela, o build roda só com os dados salvos.
2. **Repositório.** Ter conta no GitHub e criar um repositório público vazio
   pelo navegador. O nome define a URL do Pages. O Claude não tem `gh` nem o
   conector do GitHub autorizado.
3. **Primeiro `git push`.** O Git Credential Manager pede login; quem faz é o
   dono.
4. **No repositório:** cadastrar o secret `FOOTBALL_DATA_TOKEN` e ativar o
   GitHub Pages. O Claude explica cada passo.

## Deixado para quem constrói

- A força da regularização e o decaimento no tempo (escolher com um teste
  simples em jogos já disputados).
- O número de simulações, se 10.000 ficar lento.
- O visual exato da página: usar as skills de design instaladas, com o grená e o
  azul como base.
- A biblioteca de gráficos (ou SVG feito à mão).

## Decisões do Claude para o dono conferir

- Página e README em PT e EN. Isso decorre da resposta do dono, "vagas fora
  também". O código fica em inglês.
- Copas via arquivo manual, atualizado sob pedido.
- Artilharia só da La Liga (Pichichi).
- "Pelo menos um título" supõe competições independentes.
- Sem calibração histórica na v1.
