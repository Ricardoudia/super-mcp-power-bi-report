# SPB — Super Power BI MCP

Um servidor MCP local que constrói relatórios Power BI **de verdade** — arquivos PBIP/PBIR no disco —
unindo o melhor de seis servidores que já existiam, com uma camada que nenhum deles tinha: **design**.

```
modelo semântico (TMDL)  +  relatório (PBIR)  +  sistema de design  +  auditoria  +  preview
```

Zero dependências (só stdlib). Sem nuvem, sem OAuth, sem Power BI Desktop aberto.

**Saída do demo** (`examples/build_demo.py`) — duas páginas geradas por spec, nota 100/A no audit:

![Overview](docs/img/overview.png)
![Regional](docs/img/regional.png)

As imagens são o SVG de `spb_preview` renderizado no navegador: a geometria é a real
do arquivo, os dados são ilustrativos.

---

## Por que ele existe

Os servidores existentes resolvem *partes* do problema:

| O que faltava | Como o SPB resolve |
|---|---|
| Ninguém decidia tipografia, paleta, espaçamento | `spb_set_design_system` instala tokens + tema e restiliza tudo |
| Layout era "sketch" de posições | grade de 12 colunas, gutters iguais, zero sobreposição |
| Nenhum media se o resultado era bom | `spb_audit` pontua 0-100 com regras verificáveis |
| Revisar exigia abrir o Desktop | `spb_preview` gera SVG da geometria real |
| Modelo e relatório em servidores separados | leitura TMDL aqui + autoria de modelo no `powerbi-modeling-mcp` |

## Instalação

Local, sem publicar nada:

```bash
cd spb-mcp
python -m spb.server          # stdio; é assim que o cliente MCP inicia
```

Ou instalado como comando:

```bash
pip install -e .
spb-powerbi --list-tools      # catálogo
```

## Configurar em cada cliente

O SPB fala **stdio** (JSON-RPC 2.0), sem variáveis de ambiente e sem dependências.
Todos os clientes usam o mesmo comando; muda só o arquivo de configuração.

Duas formas de apontar o comando:

| Forma | Comando | Quando usar |
|---|---|---|
| A. direto do repositório | `python -m spb.server` + `cwd` no `spb-mcp` | sem instalar nada |
| B. instalado | `pip install -e .` e depois `spb-powerbi` | cliente não aceita `cwd` |

### Resumo de arquivos

| Cliente | Arquivo |
|---|---|
| Claude Desktop | `claude_desktop_config.json` (em `%APPDATA%\Claude` no Windows) |
| Claude Code | `claude mcp add` (grava no escopo escolhido) ou `.mcp.json` |
| Cursor | `~/.cursor/mcp.json` (global) ou `.cursor/mcp.json` (projeto) |
| Codex | `~/.codex/config.toml` ou `.codex/config.toml` (projeto confiável) |
| VS Code (Copilot) | `.vscode/mcp.json` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| Cline | MCP Servers → *Configure MCP Servers* (`cline_mcp_settings.json`) |
| DeepSeek Harness | conector customizado (stdio) ou bundle de configuração |

Os caminhos podem variar por versão do cliente; o bloco de configuração não.

### Claude Desktop

`%APPDATA%\Claude\claude_desktop_config.json` (Windows),
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS),
`~/.config/Claude/claude_desktop_config.json` (Linux):

```json
{
  "mcpServers": {
    "spb-powerbi": {
      "command": "python",
      "args": ["-m", "spb.server"],
      "cwd": "D:\\PROJETOSMCP\\mcp_power_bi_full\\spb-mcp"
    }
  }
}
```

Reinicie o app: as 30 tools aparecem no ícone de ferramentas.

### Claude Code

```bash
# instala uma vez para todos os projetos
pip install -e .
claude mcp add spb-powerbi --scope user -- spb-powerbi

# ou direto do repositório, escopo do projeto
claude mcp add spb-powerbi -- python -m spb.server
claude mcp list
```

`--` é obrigatório: separa as opções do `claude` do comando do servidor.
O escopo `project` grava um `.mcp.json` versionável:

```json
{
  "mcpServers": {
    "spb-powerbi": {
      "command": "python",
      "args": ["-m", "spb.server"],
      "cwd": "D:\\PROJETOSMCP\\mcp_power_bi_full\\spb-mcp"
    }
  }
}
```

### Cursor

`~/.cursor/mcp.json` (global) ou `.cursor/mcp.json` na raiz do projeto:

```json
{
  "mcpServers": {
    "spb-powerbi": {
      "command": "python",
      "args": ["-m", "spb.server"],
      "cwd": "D:\\PROJETOSMCP\\mcp_power_bi_full\\spb-mcp"
    }
  }
}
```

Depois: **Settings → MCP** e confirme o servidor verde.

### Codex (CLI / IDE / app ChatGPT desktop)

Os três compartilham o `config.toml`. Pela CLI:

```bash
codex mcp add spb-powerbi -- python -m spb.server
codex mcp list
```

Ou em `~/.codex/config.toml` (ou `.codex/config.toml` de um projeto confiável):

```toml
[mcp_servers.spb-powerbi]
command = "python"
args = ["-m", "spb.server"]
cwd = "D:\\PROJETOSMCP\\mcp_power_bi_full\\spb-mcp"
startup_timeout_sec = 20
```

No TUI, `/mcp` lista os servidores ativos; no app desktop, **Settings → MCP servers**.

### VS Code (Copilot Chat)

`.vscode/mcp.json` (com `${workspaceFolder}` para não fixar caminho):

```json
{
  "servers": {
    "spb-powerbi": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "spb.server"],
      "cwd": "${workspaceFolder}/spb-mcp"
    }
  }
}
```

O VS Code usa a chave `servers` (não `mcpServers`) e pede *Start* na primeira vez.

### Windsurf

`~/.codeium/windsurf/mcp_config.json`:

```json
{
  "mcpServers": {
    "spb-powerbi": {
      "command": "python",
      "args": ["-m", "spb.server"],
      "cwd": "D:\\PROJETOSMCP\\mcp_power_bi_full\\spb-mcp"
    }
  }
}
```

Recarregue a janela; o servidor aparece em **Windsurf Settings → Cascade → MCP**.

### Cline

**MCP Servers → Configure MCP Servers** abre `cline_mcp_settings.json`; cole o mesmo
bloco `mcpServers` acima e salve — o Cline reconecta sozinho.

### DeepSeek Harness

Dois caminhos:

**1. Conector customizado (mais simples).** No painel de conectores do DSH, adicione um
servidor **stdio** com `command: python`, `args: ["-m", "spb.server"]` e
`cwd: D:\PROJETOSMCP\mcp_power_bi_full\spb-mcp`. As tools entram como
`mcp__spb__*` na próxima mensagem.

**2. Bundle de configuração (versionável).** Crie um bundle com `package.json` e um
`cordis.patch.yml` que insere o cliente MCP já instalado:

```yaml
# cordis.patch.yml
- insert:
    - id: spb-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: spb
        transport: stdio
        command: python
        args: ["-m", "spb.server"]
        cwd: D:\PROJETOSMCP\mcp_power_bi_full\spb-mcp
        failOnStartupError: true
```

Instale o bundle pelo gerenciador de plugins do DSH e confirme que as tools
`mcp__spb__*` aparecem.

### Verificar antes de culpar o cliente

```bash
python -m spb.server --list-tools     # lista as 30 tools (nome: descrição)
```

Se isso funciona no terminal, o servidor está ok — o problema é caminho/cwd na
configuração do cliente.

| Sintoma | Causa provável | Correção |
|---|---|---|
| servidor não sobe | `python` não está no PATH do cliente | use o caminho absoluto do executável (`where python`) |
| `No module named spb` | `cwd` errado | aponte para a pasta que contém `spb/` |
| tools não aparecem | cliente não reiniciado | reinicie o app ou recarregue a janela |
| JSON inválido | `\` simples no Windows | escape como `\\` (JSON) — no TOML use `\\` ou aspas simples |
| abre e fecha | faltou `-m` | o argumento é `-m` **e** `spb.server`, nessa ordem |

## O fluxo que importa

```
1. spb_open            → carrega o .pbip / .Report
2. spb_read_model      → nomes exatos de tabelas, colunas e medidas
3. spb_compose_page    → página inteira a partir de um spec declarativo
4. spb_audit           → nota + problemas concretos
5. spb_preview         → SVG para conferir a geometria
```

Exemplo de spec:

```json
{
  "title": "Sales Performance",
  "subtitle": "FY 2025 · All regions",
  "slicers": [{ "table": "Date", "field": "Year" }],
  "kpis": [
    { "label": "Total sales", "table": "Sales", "measure": "Total Sales" },
    { "label": "Margin %", "table": "Sales", "measure": "Margin %" }
  ],
  "charts": [
    { "kind": "column", "title": "Revenue by month", "table": "Date", "field": "Month", "measure": "Total Sales" }
  ],
  "tables": [
    { "title": "Top products", "table": "Product", "fields": ["Name"], "measures": ["Total Sales"] }
  ]
}
```

A medida é resolvida para a tabela **dona** dela automaticamente — você pode dizer
"categoria de `Date`, medida `Total Sales`" mesmo que a medida viva em `Sales`.

Campos aceitos no `spec`:

| Bloco | Campos |
|---|---|
| `kpis[]` | `label`, `table`, `measure` (ou `field`) |
| `charts[]` | `kind`, `title`, `table`, `field`, `measure`, `series?`, `span?` (1-12), `sort?` (`desc`/`asc`) |
| `tables[]` | `title`, `table`, `fields[]`, `measures[]`, `sort?` |
| `slicers[]` | `table`, `field`, `title` |
| `insights[]` | `heading`, `text` |
| `html[]` | `kind` (`kpi_tile`, `insight_card`, `status_table`, `badge_row`, `header_banner`, `custom`) + os campos da tool `spb_add_html_component` |
| `chrome_html` | documento completo para a camada (para cenários manuais; o normal é usar `background`) |
| `arrange` | `false` mantém os retângulos exatos dos componentes e não reorganiza nada |

`span` define a largura em colunas (uma linha larga de tendência com 8 + um gráfico
estreito com 4). `sort` vira `sortDefinition` no visual — rankings saem ordenados da
maior para a menor sem trabalho manual.

### Cenas: o fundo como dado

Páginas com `background` não usam layout fixo: o fundo é uma **cena declarativa** e os
visuais entram por **slot**.

```json
{ "background": {
    "base": "token:bg",
    "layers": [
      {"type": "mesh", "blobs": [{"x": 8, "y": 6, "r": 30, "color": "token:primary"}]},
      {"type": "rect", "rect": {"x": 16, "y": 16, "width": 1248, "height": 688},
       "radius": 20, "fill": "token:surface", "shadow": true},
      {"type": "line", "x1": 300, "y1": 16, "x2": 300, "y2": 704, "color": "token:grid"},
      {"type": "text", "x": 300, "y": 22, "text": "Analytics", "size": 22, "weight": 700}
    ],
    "slots": {
      "kpi1": {"x": 300, "y": 104, "width": 200, "height": 88,
               "frame": {"fill": "token:surface", "radius": 12, "padding": 12}},
      "chart": {"x": 300, "y": 204, "width": 404, "height": 268,
                "frame": {"fill": "token:surface", "radius": 12, "padding": 14}}
    } },
  "charts": [{"kind": "combo", "table": "dCalendario", "field": "Mês",
              "measure": "IPCA mês", "series": "IPCA 12m", "slot": "chart"}],
  "html":   [{"kind": "kpi_tile", "compact": true, "size": 20,
              "measure": "População total", "slot": "kpi1"}] }
```

- **Camadas**: `linear`, `mesh`, `rect`, `blob`, `glow`, `grain`, `text`, `line`.
- **Cores**: hex ou `token:<nome>` (`primary`, `text`, `muted`, `surface`, `bg`, `grid`,
  `good`, `warn`, `bad`, `data.<n>`).
- **Slots** são a fonte única de geometria: a moldura (`frame`) e o visual usam o mesmo
  rect; o visual recebe o inset de `frame.padding`.
- Visual com `slot` é **pinado**: fica fora do `arrange()` e do `spb_layout`.
  Um visual nativo em slot com frame sai sem fundo/borda/título (`surface:false`).
- O renderer é um só (`spb/scene.py`): trocar a referência = trocar o spec.
- `examples/build_scene_native_page.py` mostra o outro extremo: fundo HTML estilizado e
  **só visuais nativos** dentro dos slots (cards, combo, tabela, colunas, barras) — zero
  componente HTML. audit 100/A.
- `examples/build_reference_page.py` reproduz a tela de referência em **1600×1200**: rails, header,
  KPI cards com ícone/progresso, combo chart, mini cards, listas, donut, gauge e rail direito —
  tudo por `background` + slots (nenhum layout no código). Cores explícitas da referência são
  aceitas pelo audit quando a própria cena as declara.

### Botões e navegação

O fundo desenha o rótulo; o clique é de um visual nativo invisível por cima.

```python
spb_add_visual(kind="button", x=32, y=114, width=192, height=30,
               alt_text="Ir para Vendas", link_page="Ranking")
```

- `button` = `actionButton` com `fill`, `outline` e texto desligados, sem fundo/borda/sombra:
  só a área de clique, alinhada ao que a cena pintou.
- `link_page` grava `visualLink` (`type: PageNavigation`, `navigationSection: <id da página>`).
  Sem `link_page`, o botão fica pronto para receber a ação no Desktop
  (*Formatar visual → Ação → Tipo: Navegação de página*).
- O audit ignora `button` na regra de tamanho mínimo e o preview não o desenha.

### Componentes HTML

O bloco `html[]` cria componentes renderizados pelo visual **HTML Content**
(Daniel Marsh-Patrick), com HTML/CSS gerado a partir dos tokens do design system.
O valor continua **vivo**: a medida DAX concatena o template com
`FORMAT([medida], ...)`, então filtra junto com o relatório.

```
spb_open
spb_enable_html_content        → registra o renderer (1x por projeto)
spb_read_model                 → conhece as entidades
spb_compose_page { html: [ … ] }   (ou) spb_add_html_component
spb_audit / spb_preview
```

```json
{ "html": [
  { "kind": "header_banner", "title": "Brasil em números", "subtitle": "2026" },
  { "kind": "kpi_tile", "label": "População", "measure": "População total",
    "scale": 1000000, "unit": "mi", "number_format": "#,##0.0", "span": 3 },
  { "kind": "status_table", "title": "Semáforo",
    "rows": [ { "label": "Receita", "measure": "Total Sales", "status": "good" } ] }
] }
```

O padding do visual (Format > General > Padding, 14/16px por padrão) é **zerado no PBIR**
(`visualContainerObjects.padding`), não compensado em CSS — é isso que evita a moldura morta.

`spb_preview` reconstrói o componente: separa os literais do DAX, troca `FORMAT(...)` por
um valor ilustrativo e injeta o markup via `<foreignObject>` no SVG — a camada de chrome
aparece como painéis, não como GUID. Markup acima de **20 000 caracteres** por medida é
sinalizado pelo audit (`html-markup-large`), pelo custo de render no sandbox.

`spb_enable_html_content` prefere a edição **Secure** (sanitiza o markup) e só adota a
**Regular** se o projeto já a usa. O GUID vai para `publicCustomVisuals`; o Desktop
baixa o pacote do AppSource sozinho — não há pasta `CustomVisuals/`.

## Tools (30)

**Projeto**
| Tool | O que faz |
|---|---|
| `spb_new_project` | Cria PBIP + Report + stub de SemanticModel com design system já instalado |
| `spb_open` | Carrega um projeto e valida |
| `spb_info` | Páginas, tamanho do modelo, design system, tema |
| `spb_validate` | Estrutura, JSON, identidade de página/visual, bindings reais |

**Modelo semântico**
| Tool | O que faz |
|---|---|
| `spb_read_model` | Tabelas, colunas, medidas (com DAX opcional) — somente leitura |

**Design**
| Tool | O que faz |
|---|---|
| `spb_list_design_systems` | Os 5 sistemas prontos e o porquê de cada um |
| `spb_set_design_system` | Instala tokens + tema e restiliza página e visuais |
| `spb_brand_palette` | Deriva paleta completa (com contraste checado) de 1 cor de marca |

**Relatório**
| Tool | O que faz |
|---|---|
| `spb_create_page` | Página nova (preset de canvas) |
| `spb_add_visual` | card / bar / column / line / area / pie / donut / table / matrix / slicer / text / combo / **button**. `surface:false` remove a moldura (para gráfico dentro de card HTML); `button` cria área de clique transparente e `link_page` já grava a ação de navegação de página |
| `spb_compose_page` | Página inteira a partir do spec, já diagramada |
| `spb_bind_fields` | Preenche/troca field wells de um visual existente |
| `spb_page` | Renomear, reordenar, duplicar e ativar páginas |
| `spb_delete_page` | Remove uma página (com snapshot) |
| `spb_layout` | Reorganiza na grade: auto, kpi_row, two_column, three_column, hero, stack. Preserva a largura atual, respeita a altura natural dos componentes HTML e recusa páginas com camada de chrome (use `force`) |
| `spb_resize_page` | 16:9, 16:10, 4:3, A4, full HD, vertical |
| `spb_style_visual` | Título, superfície e alt text de um visual |
| `spb_apply_style` | Reaplica o design system na página/report |
| `spb_delete_visual` | Remove visual (com snapshot) |

**Legado (não usar em páginas novas)**
| `html_components.saas_shell` | Casca de app escrita à mão. Substituída pelo `background` declarativo — mantenha só em páginas antigas |
| `spb_add_html_card` | Atalho de KPI card HTML. Em página nova prefira `spb_add_html_component(kind="kpi_tile")` |
| `examples/build_saas_page.py` | Exemplo dessa fase antiga: shell + KPIs + visitantes + anéis + listas + gráfico nativo |

**HTML Content (componentes ricos)**
| Tool | O que faz |
|---|---|
| `spb_enable_html_content` | Detecta a edição instalada (Secure/Regular), registra o GUID e grava a escolha no config |
| `spb_add_html_component` | Cria um componente HTML estilizado pelos tokens: `kpi_tile`, `insight_card`, `status_table`, `badge_row`, `header_banner`, `custom` |
| `spb_list_custom_visuals` | Lista visuais customizados instalados (GUID, nome, data roles) |

**Qualidade**
| Tool | O que faz |
|---|---|
| `spb_audit` | Nota 0-100 + issues (sobreposição, margem, título, gaps, contraste, densidade) |
| `spb_preview` | SVG da geometria real da página |
| `spb_list_pages` / `spb_list_visuals` / `spb_get_visual` | Inspeção |
| `spb_undo` / `spb_history` | Reverter um passo / ver snapshots |

## Chrome: o design como camada

O Power BI sempre pinta o próprio chrome no visual (barra de título, borda, fundo), o que
estraga cartões pastel e layouts desenhados. Por isso o SPB separa **design** de **dado**:

| Backend | Como funciona | Quando usar |
|---|---|---|
| `chrome: "html"` | cria uma medida com o HTML e uma camada do visual **HTML Content** em `z=0`, com `pointer-events:none`; os dados ficam por cima | precisa de CSS real (sombras, gradientes, sidebar) |
| `chrome: "png"` | renderiza a página em PNG 2x e usa como imagem de fundo da página | não quer depender de visual de terceiro |
| `chrome: false` | nada: visuais nativos com o tema aplicado | máxima portabilidade |

`chrome: true` escolhe automaticamente: HTML se o visual estiver instalado, senão PNG.
Para instalar o visual: no Desktop, **Inserir → Mais visuais → "HTML Content" → Adicionar**,
posicionar uma vez e salvar — o projeto passa a registrar o pacote.

Depois disso, `spb_list_custom_visuals` mostra GUID e data roles do pacote, e o compose
passa a usar o backend HTML sozinho.

## Geometria e legibilidade

O layout tem mínimos que não são negociáveis: cartão de KPI **104 px** (abaixo disso o
próprio número é cortado pelo Power BI), gráfico **170 px**, tabela **150 px**. Quando a
página não cabe, o motor primeiro encolhe até esses mínimos, depois aperta gutters e
margens e, se ainda faltar, espreme proporcionalmente e **avisa** (`warning` no retorno)
em vez de empurrar visual para fora do canvas. Páginas com sobra deixam os blocos de dados
crescerem até 62-72% da altura, para não sobrar espaço morto.

## O que o audit mede

Erros (−18 cada): sobreposição, fora do canvas/margem, página vazia, contraste de corpo < 4.5:1.
Avisos (−4 cada): visual sem título, gaps desiguais na mesma linha, mais de 12 visuais, mais de 4 tamanhos de fonte, visual pequeno demais, tabela larga demais, pizza com >6 categorias, paleta >8 cores, contraste secundário < 3:1.
Notas (0): alt text ausente.

Nota 100 é alcançável — o demo gera duas páginas em 100/A.

## Garantias

- **Stdlib only** — roda em qualquer Python 3.10+; nada para instalar no cliente.
- **Escrita atômica** — temp-file + rename; o Desktop nunca lê JSON pela metade.
- **Snapshot antes de cada mutação** — `spb_undo` reverte; histórico em `.spb/history/`.
- **Sem rede** — só lê e escreve arquivos do projeto.

## Limites (honestos)

- Só **PBIR** (o formato de pastas). PBIR-Legacy e `.pbix` ficam de fora.
- Não abre nem controla o Power BI Desktop — o preview é geométrico, não é render pixel-perfect de dados.
- Não publica no Fabric: para nuvem existe `powerbi-creator-skill` (REST) ou `powerbi-orchestrator-mcp`.
- **Não escreve o modelo semântico.** O SPB só lê TMDL (para resolver medidas e validar
  bindings). Medidas, colunas calculadas, relacionamentos, RLS e DAX são do
  [`powerbi-modeling-mcp`](https://github.com/microsoft/powerbi-modeling-mcp) da Microsoft —
  ele valida a expressão, trata lineage, calculation groups e translations.
- O tema usa a estrutura `visualStyles` do Power BI; versões muito antigas do Desktop podem ignorar parte dela.

## Exemplos

| Arquivo | O que mostra |
|---|---|
| `examples/build_demo.py` | Duas páginas com modelo TMDL mínimo (Sales/Date/Product) — o smoke test do pacote |
| `examples/build_teste_mcp.py` | Projeto real: IBGE (população/área/IPCA) com chrome HTML, 3 páginas e KPIs vivos |
| `examples/build_scene_native_page.py` | Fundo HTML estilizado + **só visuais nativos** nos slots (cards, combo, tabela, colunas, barras) |
| `examples/build_reference_page.py` | Reprodução 1:1 de uma referência em 1600×1200 — cena + slots, sem layout no código |
| `examples/build_saas_page.py` | Legado: casca de app escrita à mão (`saas_shell`) |

## Desenvolvimento

```bash
python -m unittest discover -s tests        # 66 testes
python examples/build_demo.py               # gera examples/demo com 2 páginas + SVGs
```

O demo cria um modelo TMDL mínimo (Sales/Date/Product) para que os bindings sejam reais.
Ele **não** define partições/fontes de dados — para abrir no Desktop com dados, exporte o TMDL
pelo `powerbi-modeling-mcp` e religue as tabelas.

Veja [docs/INDEX.md](docs/INDEX.md) para saber o que ler por tarefa e
[docs/DESIGN.md](docs/DESIGN.md) para a matriz "o que veio de onde" e as decisões de projeto.
