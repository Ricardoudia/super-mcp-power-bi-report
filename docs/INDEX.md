# Mapa da documentação

Um lugar para saber **o que ler** antes de cada tarefa. Documento de apoio; a
referência completa continua no [README](../README.md).

## Por tarefa

| Quero… | Leia | Exemplo |
|---|---|---|
| Instalar e registrar o MCP no meu cliente | README → *Instalação* e **Configurar em cada cliente** (Claude, Cursor, Codex, VS Code, Windsurf, DSH) | — |
| Montar uma página do zero com grade | README → *O fluxo que importa* | `examples/build_demo.py` |
| Reproduzir uma tela de referência | README → *Cenas: o fundo como dado* | `examples/build_reference_page.py` |
| Fundo estilizado com conteúdo **só nativo** | README → *Cenas* + *Tools* | `examples/build_scene_native_page.py` |
| Saber como o chrome/fundo é desenhado | [DESIGN.md](DESIGN.md) → *Fundo como dado* + `spb/scene.py` | — |
| Componentes HTML (KPI card, banner, donut) | [HTML-CONTENT.md](HTML-CONTENT.md) | `examples/build_teste_mcp.py` |
| Botões transparentes e navegação de página | README → *Botões e navegação* | `examples/build_scene_native_page.py` |
| Entender nota e avisos do audit | README → *O que o audit mede* | — |
| Saber de onde veio cada ideia | [DESIGN.md](DESIGN.md) → matriz “o que veio de onde” | — |
| Rodar testes e exemplos | README → *Desenvolvimento* | — |

## O que existe onde

```
README.md                 uso: instalar, fluxo, 30 tools, auditoria, limites
docs/DESIGN.md            decisões: matriz de origem, módulos, fronteiras
docs/HTML-CONTENT.md      contrato do visual HTML Content (geometria, DAX, preview)
docs/INDEX.md             este mapa
docs/img/                 evidências: previews, checagem de geometria, screenshots
examples/                 5 páginas de exemplo, cada uma um caminho diferente
tests/                    66 testes: protocolo, build, audit, validate, cena, docs
```

## Três regras que valem em qualquer tarefa

1. **Fundo é dado.** Layout mora no spec (`background.layers` + `slots`), nunca em
   código de layout novo.
2. **Modelo semântico é do `powerbi-modeling-mcp`.** O SPB só lê TMDL; DAX de
   apresentação vive na tabela `Layout`.
3. **Componente HTML não compensa padding em CSS.** O padding do visual é zerado no
   PBIR (`visualContainerObjects.padding = 0D`).
