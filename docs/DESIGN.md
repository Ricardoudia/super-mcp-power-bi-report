# SPB — decisões de projeto

Este documento existe por um motivo específico: o SPB nasceu de seis servidores MCP
que já faziam Power BI. A pergunta não era "como juntar tudo", era **"o que merece ser
carregado adiante e o que deve ficar de fora"**. Toda escolha abaixo tem uma razão.

## A tese

Um relatório profissional falha em três frentes independentes:

1. **Dados errados** — binding apontando para campo que não existe.
2. **Geometria errada** — visual sobreposto, gutter de 7 px numa linha e 19 px na outra.
3. **Decisão estética ausente** — oito cores, cinco tamanhos de fonte, título "Gráfico de colunas".

Servidores existentes atacam (1) bem e (2) parcialmente. Nenhum ataca (3), porque
estética normalmente é tratada como gosto — e gosto não é verificável. A aposta do SPB é
que **a maior parte de "bonito" é decisão sistemática e, portanto, auditável**: contraste,
escala tipográfica, grade, densidade, rótulo. O resto (composição, narrativa) continua
sendo trabalho humano.

## Matriz: o que veio de onde

| Origem | O que foi aproveitado | Onde vive | Status |
|---|---|---|---|
| **powerbi-modeling-mcp** (Microsoft) | ideia de ler TMDL para conhecer entidades | `spb/model.py`, `spb_read_model` | adaptado (somente leitura) |
| **powerbi-mcp-designer** | CRUD de página/visual; fábricas de card/gráfico/tabela; validação estrutural; backups | `spb/build.py`, `spb/project.py`, `spb/validate.py` | adaptado |
| **powerbi-report-mcp** | relatório ativo implícito; snapshot por conexão; escrita atômica; style profile | `_ACTIVE` em `tools.py`; `.spb/history`; `write_json`; design tokens | adaptado |
| **powerbi-pbir-mcp** | scaffold PBIP/PBIR comprovado no Desktop; validação de bounds/layout | `Project.create`, `spb_validate` | reutilizado como referência de formato |
| **powerbi-creator-skill** | style guide como contrato; injeção de tema; dry-run; audit log | tokens + `theme_from_tokens`; snapshot/undo | adaptado (sem REST) |
| **powerbi-orchestrator-mcp** | tools de alto nível em vez de primitivas; safe-by-default; "não reportar sucesso pelo que não fez" | `spb_compose_page`; snapshot antes de escrever; audit/validate que reprovam | adaptado (sem nuvem) |
| **HTML Content** (dm-p, AppSource) | renderer de terceiro certificado para HTML/CSS com valores vindos de DAX | `spb/html_components.py`, `spb/custom.py`, backend `chrome: "html"` | adotado: markup nosso, tokens como contrato, valor vivo via `FORMAT([medida])` |

### Detalhe por origem

**Modeling (Microsoft).** O servidor oficial é excelente e cobre refatoração de modelo,
traduções, RLS, relacionamentos. Reescrever isso seria pior em todos os eixos. O SPB
aproveita o que o relatório precisa — *saber os nomes* — e devolve o trabalho pesado.

Houve uma versão em que o SPB também escrevia medidas e colunas calculadas, por parecer
trivial em TMDL. Foi removido: aquilo duplicava uma fração do modeling-mcp com menos
robustez (concatenação de string, sem parse da expressão), e "quase tão bom" em autoria
de modelo é pior do que delegar. Hoje o SPB **só lê** o modelo.

**Designer.** É o mais completo em superfície (~90 tools). O problema não era capacidade,
era *como* usar: 90 tools viram 90 decisões por página. O SPB manteve as fábricas de
visual (card, coluna, linha, área, pizza, tabela, slicer, texto) e jogou a decisão de
posições para o motor de grade. A validação estrutural virou `spb_validate`; os backups
viraram snapshot+undo.

**Report MCP.** Trouxe as duas melhores ideias de ergonomia: **relatório ativo implícito**
(não repetir `project_path` em toda chamada) e **escrita atômica** (o Desktop nunca lê
arquivo pela metade). O undo "estilo git" foi simplificado para snapshots de diretório —
mais barato de implementar e suficiente para definition folders pequenos.

**PBIR MCP.** Serviu para duas coisas: confirmar o scaffold mínimo que o Desktop aceita
(schemas, `.platform`, `definition.pbir`, `version.json`, `pages.json`) e mostrar que
validação de layout pega erro antes de abrir o arquivo. O `pbir_apply_plan` (lote) não foi
copiado: no SPB, toda escrita já é atômica e reversível, então "plano" virou snapshot.

**Creator Skill.** Forneceu o conceito mais reaproveitável: **style guide como contrato**
(paleta, fundos, cores por categoria, regras de layout). Aqui ele foi promovido a *tokens*
e passou a gerar também o tema Power BI. O dry-run e o backup foram absorvidos pelo
snapshot. A parte REST/Fabric ficou de fora — é outro produto, com outro ciclo de vida.

**Orchestrator.** A lição de arquitetura: **poucas tools de alto nível** e **nunca dizer
que fez o que não fez**. O SPB tem 30 tools (não 38 nem 90) e nenhuma delas retorna
"sucesso" sem verificar: `spb_validate` relê os arquivos, `spb_audit` recalcula, `spb_layout`
reconta sobreposições. O que não foi copiado: deploy, refresh, KPIs, git sync, e-mail.

## Legado

Dois caminhos anteriores convivem com o atual e não devem ser usados em páginas novas:
`html_components.saas_shell()` (casca escrita à mão, substituída por `background`) e
`spb_add_html_card` (atalho de KPI card, substituído por
`spb_add_html_component(kind="kpi_tile")`). `spb/cards.py` continua existindo só como
wrapper fino do gerador único.

## Fundo como dado

Nenhum layout é código. A IA lê a referência e emite `background` (base, camadas e
slots); `spb/scene.py` transforma isso em HTML/CSS e os visuais entram por slot. Assim
duas telas completamente diferentes saem do mesmo renderer, mudando apenas o spec.

## Exceção estreita: escrita de DAX

O SPB não autora modelo — mas precisa de **uma** escrita de DAX para pagar a conta do
design: as medidas de apresentação que produzem o HTML (chrome da página e componentes)
vivem numa tabela própria, `Layout`, criada por `ensure_layout_table()` e preenchida por
`add_raw_measure()`. Ela tem uma linha e serve só para hospedar medidas de layout.

Regra: **nenhuma medida é escrita em tabela do modelo de negócio**. Se a apresentação
precisa de um valor que não existe, o valor é criado no `powerbi-modeling-mcp` e o
componente apenas o referencia.

## O que foi recusado — e por quê

| Recusado | Por quê |
|---|---|
| Transporte HTTP | stdio cobre o caso local; HTTP adiciona sessão, concorrência e superfície de segurança sem ganho aqui. |
| Formatação condicional (`FillRule`/`linearGradient2`) | O formato é frágil entre versões e um erro silencioso pinta o relatório errado. Melhor não prometer. |
| Pipeline `visual_ai` (planner/compiler/critic) | Depende de loop com screenshot e modelo; o audit determinístico cobre a parte objetiva. |
| Publicação no Fabric / deploy | Exige auth e é o escopo de `creator-skill` / `orchestrator`. |
| RLS, relacionamentos, partições | Escrita de modelo de alto risco; delegado ao `powerbi-modeling-mcp`. |
| Persistência de "plano" com dono e audit log HMAC | Custo alto para um servidor local de arquivo único; snapshot + undo resolve o caso real. |

## Arquitetura

```
spb/
  server.py     transporte JSON-RPC (stdio; aceita newline e Content-Length)
  tools.py      registro: 30 tools, schemas, handlers, projeto ativo
  project.py    PBIR: paths, páginas, visuais, tema, snapshots/undo
  build.py      fábricas de visual + compose_page (a tool "herói")
  design.py     tokens, presets, derivação de paleta, tema, estilo de container
  layout.py     grade de 12 colunas, place, arrange, snap, detecção de colisão
  audit.py      regras de qualidade + score
  validate.py   estrutura + bindings reais contra o TMDL
  preview.py    SVG da geometria (e marcas mock)
  model.py      parse de TMDL (somente leitura)
  custom.py     descoberta de visuais customizados e da edição do HTML Content
  html.py       chrome da página em HTML (painéis declarativos)
  html_components.py  componentes (kpi_tile, insight_card, status_table, badge_row, banner, custom)
  cards.py      wrapper fino sobre html_components.kpi_tile (preview/estático)
  scene.py      renderer genérico de cena: camadas + slots do `background`
  chrome.py     backend PNG opcional do chrome (Pillow lazy)
```

Sem dependências: `json`, `pathlib`, `re`, `uuid`, `shutil`, `tempfile`.

## Como o design system decide

Tokens são um contrato único:

```json
{
  "palette": { "primary": "#0F6CBD", "accent": "#E8A33D", "data": ["#0F6CBD", "..."],
               "bg": "#FFFFFF", "surface": "#F7F9FC", "text": "#111827",
               "muted": "#5B6B7C", "grid": "#DCE3EB", "good": "...", "warn": "...", "bad": "..." },
  "type":    { "family": "Segoe UI", "title": 14, "subtitle": 11, "body": 10, "caption": 9, "kpi": 26 },
  "space":   { "margin": 24, "gutter": 16, "radius": 8, "kpiH": 100, "chartH": 228, ... },
  "canvas":  { "width": 1280, "height": 720 }
}
```

Três decisões valem destaque:

- **A cor da marca é a primeira cor de dados.** Uma rampa bonita que não usa o azul da
  empresa produz um relatório que não é da empresa. Slot 0 é sempre `primary`.
- **Contraste é invariante, não sugestão.** Ao derivar de uma marca escura, o texto é
  recalculado até passar 4.5:1 — e o audit reprova se não passar.
- **5 presets com intenção declarada** (`corporate_light`, `corporate_dark`, `executive`,
  `editorial`, `minimal`). Cada um diz *para quem serve*, não só quais cores usa.

O tema escrito em `StaticResources/RegisteredResources/spb-theme.json` aplica
`dataColors`, `textClasses` e `visualStyles` (`*` → fundo, borda, título, sem visual
header). É isso que faz gráficos novos já nascerem na paleta.

## Geometria

`margin 24`, `gutter 16`, 12 colunas de 76.67 px numa página de 1280. Toda posição vem de
`cell(coluna, span)` — logo, alinhamento é propriedade do sistema. `arrange()` empilha
seções (header, slicer, KPI, gráficos, tabelas, insight), encolhe blocos flexíveis quando
a soma estoura o canvas e devolve a lista de movimentos. `collision_pairs()` é O(n²), o que
é irrelevante para ≤ 20 visuais por página.

## Auditoria

Cada regra é calculável sem render:

| Regra | Severidade | Peso |
|---|---|---|
| sobreposição, fora do canvas, página vazia, contraste de corpo | erro | 18 |
| sem título, gaps desiguais, densidade, escala de fonte, visual pequeno, tabela larga, pizza lotada, contraste secundário, paleta grande | aviso | 4 |
| alt text ausente | nota | 0 |

Nota = 100 − penalidades, piso 0. Nota 100 não é teórica: o demo produz 100/A nas duas
páginas, com 13 visuais e 16 bindings válidos.

## Próximo passo natural

1. **Deploy**: um adaptador REST lendo os mesmos `definition/` (o `creator-skill` já tem o cliente).
2. **Biblioteca de páginas**: `compose_page` recebendo um template nomeado (`executive_summary`,
   `operational_detail`) para padronizar um tenant inteiro.
3. **Diff visual**: comparar dois SVGs de preview para revisão de mudança de layout em PR.
