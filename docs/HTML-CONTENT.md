# Componentes HTML (visual HTML Content)

O SPB gera componentes ricos (KPI tiles, insight cards, status tables, badges,
banners) como **HTML/CSS retornado por uma medida DAX**, renderizados pelo visual
[HTML Content](https://github.com/dm-p/powerbi-visuals-html-content) de Daniel
Marsh-Patrick. Os valores continuam vivos: o DAX concatena o template com
`FORMAT([medida], …)`, então tudo filtra junto com o relatório.

Páginas novas normalmente não precisam de `kind=custom`: um `background` de cena
desenha o chrome e os visuais nativos entram em slots (veja o README, “Cenas: o
fundo como dado”, e [INDEX.md](INDEX.md)).

## Contrato de geometria

O visual hospeda o markup num `div` **dentro** de `#htmlViewer`
(`width:100vw; height:100vh; overflow:auto`), sem `html`/`body` nossos e com o
stylesheet global do relatório.

### O padding é do visual — e é zerado no PBIR

O card *Format > General > Padding* do HTML Content vem com **14 px no topo e 16 px
nas laterais/base**. Esse é o espaço morto que aparece como moldura em volta do
componente. Compensar isso em CSS (`margin:-10px`, `inset:-10px`) cria overflow e
barra de rolagem — foi o bug que corrigimos.

A solução é desligar o padding na origem, em todo visual HTML que o SPB cria
(`build._zero_padding`):

```json
"visualContainerObjects": {
  "padding": [
    { "properties": {
        "top":    { "expr": { "Literal": { "Value": "0D" } } },
        "right":  { "expr": { "Literal": { "Value": "0D" } } },
        "bottom": { "expr": { "Literal": { "Value": "0D" } } },
        "left":   { "expr": { "Literal": { "Value": "0D" } } }
    } }
  ]
}
```

Com padding zero, o componente mede `100vw × 100vh` e encosta nas quatro bordas do
visual, sem folga e sem compensação negativa.

### O resto do contrato

| Regra | Por quê |
|---|---|
| Nada de `html`/`body`; tudo escopado em `.spb-fill` | o markup não é o documento do visual |
| `width:100vw; height:100vh` no root | a mesma medida do `#htmlViewer` |
| `white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0` no valor | número longo trunca em vez de estourar |
| Nenhum seletor global (`div,span`, `*`) | o stylesheet vale para o documento inteiro do relatório |
| `pointer-events:none` só na camada de chrome | os dados continuam clicáveis por cima |

## Verificação

`docs/img/geometry-check.html` monta cada kind na sua caixa real (292×104 KPI,
400×132 insight, 400×220 status, 700×76 banner), com um valor hostil de 21
caracteres, e mede `scrollWidth/scrollHeight` contra `clientWidth/clientHeight`:

```
[{"i":0,"overflowX":false,"overflowY":false},
 {"i":1,"overflowX":false,"overflowY":false},
 {"i":2,"overflowX":false,"overflowY":false},
 {"i":3,"overflowX":false,"overflowY":false},
 {"i":4,"overflowX":false,"overflowY":false}]
```

![geometry](img/geometry-check.jpg)

O card da esquerda tem o valor curto; o da direita, `214.211.951.999,99`, que
aparece truncado com `…` em vez de estourar.

> **Pendência honesta:** a medição acima é no navegador, com a mesma estrutura de
> caixa do visual. A confirmação final é abrir o `.pbip` no Desktop e olhar um card
> de cada kind — se o visual mudar o `#htmlViewer` ou o padding padrão, o contrato
> precisa ser revisto.

## Contrato de conteúdo

- **Tokens → CSS**: `_base_css()` usa paleta, raio, tipografia e `good/warn/bad` do
  design system ativo. Componente só tem cor própria em `kind=custom` — e aí o audit
  compara com os tokens **e** com as cores que a cena da página declara.
- **Teto de markup**: `MAX_MARKUP = 20_000` caracteres por medida. Acima disso o
  audit emite `html-markup-large` (render no sandbox fica lento).
- **Escaping DAX**: nome de medida vira `[nome]` com `]` → `]]`; format string vira
  `"…"` com `"` → `""`. Nome como `Total]Sales "x"` gera expressão válida.
- **Edição**: Secure (sanitiza) por padrão; Regular só se já estiver em uso, e nesse
  caso `kind=custom` recebe aviso de segurança do audit.
- **Alt text**: cada componente grava `altText` automático (label/heading/título).
- **SVG dentro do componente**: `<svg>` precisa de
  `xmlns="http://www.w3.org/2000/svg"` próprio, senão os elementos não pintam no
  preview (`foreignObject`) nem no relatório.

## Preview

`spb_preview` reconstrói o componente a partir da medida: separa os literais do DAX,
troca `FORMAT(...)` por um valor ilustrativo e injeta o markup via `<foreignObject>`
no SVG. A camada full-bleed de chrome é desenhada como painéis (não como GUID) e a
imagem PNG de fundo, quando existe, é embutida em base64. Continua valendo o lema:
**geometria real, dados ilustrativos**.
