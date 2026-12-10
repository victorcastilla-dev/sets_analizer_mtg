# MTG Set Analyst

Analiza expansiones de Magic: The Gathering: qué cartas valen dinero, qué cartas de listas
aparte salen en los sobres, precios de Cardmarket, la función de cada carta, los indicadores de
bracket de Commander y el valor y nivel de los mazos preconstruidos.

Se puede usar de dos formas:

- **Web visual**, para cualquier persona y sin conocimientos técnicos: se navega con imágenes,
  filtros y explicaciones en lenguaje sencillo. Ver [Web visual](#web-visual).
- **Línea de comandos**, para quien quiera los datos completos en CSV/JSON o integrarlo en un
  agente de IA (GPT, Claude, Gemini, agentes locales…).

![Portada de la web: una tarjeta por colección con la carta más cara y cuántas cartas valen la pena](docs/img/web-portada.png)

## Índice

- [Qué hace](#qué-hace)
- [Limitaciones importantes](#limitaciones-importantes)
- [Instalación](#instalación)
- [Web visual](#web-visual)
- [Línea de comandos](#línea-de-comandos)
  - [Ficheros generados](#ficheros-generados)
  - [Sets futuros: listas aparte](#sets-futuros-listas-aparte)
  - [Funciones de las cartas e indicadores de bracket](#funciones-de-las-cartas-e-indicadores-de-bracket)
  - [Analizador de precons de Commander](#analizador-de-precons-de-commander)
  - [Unir varios sets en un CSV](#unir-varios-sets-en-un-csv)
- [CSV de precios propio (opcional)](#csv-de-precios-propio-opcional)
- [Manifiesto de cartas adicionales](#manifiesto-de-cartas-adicionales)
- [Uso con cualquier agente de IA](#uso-con-cualquier-agente-de-ia)
- [Estructura del proyecto](#estructura-del-proyecto)

## Qué hace

- Consulta todas las impresiones de una expansión en la API pública de Scryfall, incluidas
  variaciones y extras, y descarta tokens, emblemas, art series y versiones solo digitales
  (el recuento de descartes queda en el informe).
- Trabaja con **una fila por impresión y acabado** (`scryfall_id` + `nonfoil`/`foil`/`etched`):
  el umbral se evalúa por acabado y nunca se copia un precio entre acabados o impresiones.
- Detecta tierras por el tipo de la cara frontal (no confunde subtipos como *Lander* ni MDFC
  `Instant // Land`).
- Obtiene precios de la **guía de precios oficial de Cardmarket** (`--cardmarket`), el JSON
  público que Cardmarket publica a diario, cruzado por el `cardmarket_id` que Scryfall da a
  cada impresión. Opcionalmente, un CSV propio corrige precios concretos.
- Aplica el umbral (0,30 € por defecto, configurable) solo con precio de Cardmarket; las cartas
  por debajo del umbral o sin precio se conservan en ficheros aparte para auditoría.
- Detecta automáticamente (`--auto-extras`) cartas de listas aparte que pueden salir en los
  sobres: bonus sheets (sets hijos como Stardates, Breaking News o Enchanting Tales), Special
  Guests y The List. Quedan marcadas como pendientes de verificar.
- Incluye las cartas adicionales declaradas en un manifiesto verificado, con su grupo,
  procedencia, acabados en sobre y probabilidades publicadas.
- Añade a cada fila si la carta es **Game Changer**, sus **funciones** (ramp, removal, tutor,
  stax aprox.…) y los **indicadores de bracket** de Wizards.
- Analiza los **precons de Commander** del set: cartas ordenadas por precio, valor del mazo,
  combos de dos cartas y bracket estimado.
- Exporta CSV/JSON con columnas en orden estable, un CSV plano con todo el set y un
  `report.json` con cobertura de precios e incidencias.
- Genera una **web visual** estática con todo lo anterior para los últimos sets publicados.
- Incluye un prompt maestro ([`AGENT_PROMPT.md`](AGENT_PROMPT.md)) con las reglas metodológicas
  para agentes de IA.

## Limitaciones importantes

Este proyecto **no hace scraping de Cardmarket ni sortea controles de acceso**. Los precios
salen de la guía de precios pública oficial de Cardmarket o de un CSV propio. Cuando no hay
dato para una impresión y acabado, el programa no inventa un precio ni decide que la carta
supera el umbral.

- En la guía de Cardmarket un precio 0 significa "sin datos": se trata como sin precio, no como 0 €.
- En cartas con pocas ventas (serializadas, headliners, algunos foils) el `trend` puede alejarse
  mucho de la media real: revísalas a mano.
- Cardmarket no separa foil y etched dentro de un mismo producto: si una impresión tiene ambos,
  el etched queda sin precio.
- Las listas aparte detectadas automáticamente y los productos sellados requieren verificación
  contra las guías oficiales de Wizards. No todas las expansiones tienen The List, Special
  Guests u otras inserciones.

## Instalación

Requiere Python 3.10 o posterior. No tiene dependencias externas (solo biblioteca estándar).

```bash
git clone https://github.com/victorcastilla-dev/sets_analizer_mtg.git
cd sets_analizer_mtg
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

# opcional, solo para ejecutar los tests
pip install pytest
python -m pytest
```

## Web visual

Una web en español, sin tecnicismos, para quien solo quiere saber qué cartas valen dinero.

Muestra cada colección con las imágenes de las cartas y tiene estas secciones:

- **Resumen**: cuántas cartas valen la pena, las más caras y dónde está el valor.
- **Todas las cartas**: galería o lista, con buscador y filtros (rareza, foil, estilo,
  procedencia, función, Game Changers). Al pulsar una carta se ven sus detalles y los
  enlaces a Cardmarket y Scryfall.
- **Cartas extra en sobres**: las listas aparte, si Wizards las ha confirmado y con qué
  frecuencia salen.
- **Mazos de Commander**: el valor de cada precon, su nivel de potencia explicado y sus
  cartas de más cara a más barata.
- **¿Cómo se lee?**: un glosario.

| Resumen de una colección | Todas las cartas, con filtros |
|---|---|
| ![Resumen de Star Trek: cifras, las cartas más caras y dónde está el valor](docs/img/web-coleccion.jpg) | ![Galería de cartas de Star Trek con buscador y filtros](docs/img/web-cartas.jpg) |

| Mazo de Commander |
|---|
| ![Detalle de un mazo de Commander: valor, nivel de potencia explicado y cartas de más cara a más barata](docs/img/web-mazo.jpg) |

Quien la genera necesita el proyecto instalado (ver [Instalación](#instalación)); quien solo
la visita, únicamente un navegador. Se genera con:

```bash
python -m mtg_analyst.web                  # últimos 12 sets publicados (los nuevos entran solos)
python -m mtg_analyst.web --sets trk,mkm   # sets concretos
python -m mtg_analyst.web --skip-analysis  # rehacer solo la web con los análisis ya hechos
python -m mtg_analyst.web --count 6        # solo los 6 últimos sets
python -m mtg_analyst.web --open           # abrirla al terminar
```

El resultado es la carpeta `site/`, que no necesita servidor:

- En local, basta con hacer doble clic en `site/index.html`.
- Para publicarla, se sube tal cual a cualquier alojamiento estático.
- Las imágenes de las cartas se cargan desde Scryfall, así que para verlas hace falta Internet.
- Cada ejecución borra y vuelve a crear la carpeta de salida (`site/` o la indicada con `--out`).

Analizar los 12 sets lleva bastante tiempo, porque hace muchas consultas a Scryfall, MTGJSON y
Commander Spellbook. Los análisis intermedios se guardan en `.cache/web/`.

**Publicarla.** La publicación automática no está activa. La guía paso a paso está en [deploy/README.md](deploy/README.md).
Explica dos opciones:

- **GitHub Pages con actualización diaria:** usa la plantilla [`deploy/github-pages.yml`](deploy/github-pages.yml).
- **Publicación manual:** por ejemplo, con Netlify Drop.

También incluye los costes, los límites y qué revisar antes de hacerla pública.

## Línea de comandos

Uso habitual (precios de Cardmarket y detección de listas aparte):

```bash
python -m mtg_analyst.cli --set trk --cardmarket --auto-extras --out output/trk
```

| Opción | Qué hace |
|---|---|
| `--set` | Código del set (obligatorio) |
| `--out` | Carpeta de salida (por defecto `output/<set>`) |
| `--cardmarket` | Descarga la guía oficial de Cardmarket (una vez al día, en `.cache/`) |
| `--cm-guide ruta.json` | Usa una guía ya descargada en lugar de descargarla |
| `--cm-metric` | `trend` (por defecto), `avg`, `low`, `avg1`, `avg7` o `avg30`. Para foil se usa el campo `-foil`; `etched` usa el foil solo si la impresión no tiene también foil |
| `--threshold` | Umbral en EUR para no tierras (por defecto 0,30) |
| `--auto-extras` | Detecta listas aparte en Scryfall (pendientes de verificar) |
| `--manifest` | Manifiesto con cartas adicionales verificadas y productos sellados |
| `--save-manifest` | Guarda el manifiesto resultante (con lo detectado) para revisarlo |
| `--prices` | CSV propio de precios; tiene prioridad sobre la guía |
| `--no-tags` | No consulta las funciones de las cartas |

### Ficheros generados

CSV + JSON de cada grupo, con una fila por impresión y acabado:

| Fichero | Contenido |
|---|---|
| `main_set` | No tierras con precio ≥ umbral |
| `main_set_below_threshold` | No tierras con precio < umbral (excluidas, conservadas para auditoría) |
| `main_set_unpriced` | No tierras sin precio |
| `lands` | Todas las tierras del set, sin umbral |
| `additional*` | Lo mismo para las listas aparte (`additional`, `_below_threshold`, `_unpriced`, `_lands`), con columnas de grupo, estado de verificación y probabilidades |
| `dashboard.csv` | Todo lo anterior en un único CSV plano (una fila por versión, con su origen y grupo) |
| `report.json` | Metadatos del set, recuentos (también por lista aparte), cobertura de precios, manifiesto e incidencias |

Columnas de precio:

- `cardmarket_price_eur` y `cardmarket_source`: el precio usado para el umbral y de dónde sale
  (por ejemplo `Cardmarket price guide oficial (trend-foil)`).
- `scryfall_eur_reference`: el precio en EUR que muestra Scryfall. Es una copia del `trend` de
  Cardmarket que puede ir con unas horas o días de retraso; queda como referencia y nunca se usa
  para el umbral.

### Sets futuros: listas aparte

Para un set nuevo, lo habitual es:

```bash
# 1. Analizar detectando listas aparte y guardar el manifiesto propuesto
python -m mtg_analyst.cli --set xyz --cardmarket --auto-extras --save-manifest manifests/xyz.json --out output/xyz

# 2. Revisar manifests/xyz.json contra la guía oficial "Collecting <set>" de Wizards:
#    quitar grupos que no van en sobres, añadir los que falten y pasar los
#    correctos a "status": "verified" con sus "verification_urls".

# 3. Volver a analizar con el manifiesto verificado (y --auto-extras por si aparece algo nuevo)
python -m mtg_analyst.cli --set xyz --cardmarket --manifest manifests/xyz.json --auto-extras --out output/xyz
```

En [`manifests/`](manifests/) están los manifiestos ya verificados (por ejemplo `trk.json`, con
Stardates). Los que se guardan sin revisar conviene nombrarlos `*.auto.json`: git los ignora.

Qué detecta `--auto-extras` en Scryfall:

| Pista | Ejemplos | Notas |
|---|---|---|
| Sets hijos de tipo masterpiece, expansion o eternal | Stardates (SDS), Breaking News (OTP), Big Score (BIG), Enchanting Tales (WOT), Multiverse Legends (MUL), Retro Artifacts (BRR) | Se descartan tokens, promos, Commander, Alchemy, memorabilia y productos aparte como Clue Edition |
| Special Guests (SPG) con la misma fecha de salida | MKM, OTJ, BLB, DSK, TDM, EOE | |
| The List (PLST) con la misma fecha de salida | DMU, BRO, MOM, WOE, MKM | Si salen más de 400 cartas se descarta, porque Scryfall a veces fecha en bloque reasignaciones |

Lo detectado nunca se da por verificado: queda `pending_verification` y aparece como incidencia
en `report.json`. Los grupos del manifiesto tienen prioridad sobre lo detectado con el mismo
`source_set_code`. Las cartas que ya están en el set principal no se duplican.

### Funciones de las cartas e indicadores de bracket

Cada fila (del set y de las listas aparte, de cualquier colección) lleva tres columnas más:

| Columna | Qué es | Fuente |
|---|---|---|
| `game_changer` | La carta está en la lista oficial de Game Changers de Commander | Campo `game_changer` de Scryfall (lista de Wizards) |
| `funciones` | ramp, removal, board wipe, tutor, robo, ventaja de cartas, counterspell, turno extra, destrucción masiva de tierras, hatebear, stax (aprox.), odio al cementerio, protección, recursión, victoria alternativa | Etiquetas de Scryfall Tagger (`otag:`), mantenidas por la comunidad de Scryfall |
| `bracket_indicadores` | Criterios de Wizards para los brackets de Commander que se ven carta a carta: Game Changer, Turno extra, Destrucción masiva de tierras (los tutores dejaron de contar en octubre de 2025) | Derivado de las dos anteriores |

- Las funciones son por carta (oracle_id), no por impresión: todas las versiones de una carta comparten las mismas.
- **stax (aprox.)** no es una etiqueta de Scryfall ni de Wizards: se marca cuando la carta es hatebear o de destrucción masiva de tierras.
- Los combos de dos cartas (otro criterio de los brackets) se evalúan por mazo en el analizador de precons.
- Supone unas 16 consultas extra a Scryfall por ejecución. `--no-tags` las omite (las columnas quedan vacías salvo `game_changer`).

### Analizador de precons de Commander

```bash
python -m mtg_analyst.precons --set trk          # o el set de Commander directamente: --set trc
python -m mtg_analyst.precons --set trk --no-collector   # sin las Collector's Edition
```

Opciones: `--out` (por defecto `output/<set>-precons`), `--cm-guide`, `--cm-metric`,
`--no-combos` (no consulta Commander Spellbook) y `--cache` (caché de MTGJSON).

Para cada mazo preconstruido de Commander del set genera:

- `precon_cards.csv`: sus cartas **ordenadas por precio**, con cantidad, si es comandante,
  acabado de la impresión del mazo, precio y métrica usada, valor (precio × cantidad), Game
  Changer, funciones e indicadores de bracket.
- `precon_decks.csv`: una fila por mazo con valor total, cartas sin precio, bracket estimado,
  motivos, Game Changers, combos de dos cartas y enlace a la lista oficial.
- `precons.json`: lo mismo con más detalle (top 5 de cartas, combos completos).

| Dato | Fuente |
|---|---|
| Lista del mazo | [MTGJSON](https://mtgjson.com) (cada lista enlaza a la publicación oficial de Wizards) |
| Precio | Guía oficial de Cardmarket: `trend`; si falta, `avg30`, `avg7` y por último `low` (precio mínimo a la venta, no una venta). La columna `fuente_precio` dice cuál se usó |
| Funciones | Scryfall Tagger |
| Combos de dos cartas | [Commander Spellbook](https://commanderspellbook.com) |

Bracket estimado, según los [criterios de Wizards](https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-february-9-2026):

| Bracket | Condición |
|---|---|
| 2 (Core) | Sin Game Changers, sin destrucción masiva de tierras, sin combos infinitos de dos cartas, pocos turnos extra |
| 3 (Upgraded) | 1–3 Game Changers o combos de dos cartas (si el combo es temprano, antes del turno 6 aprox., sería 4) |
| 4 (Optimized) | Más de 3 Game Changers, destrucción masiva de tierras o 3 o más cartas de turno extra |

Los brackets 1 (Exhibition) y 5 (cEDH) dependen de la intención del mazo y no se estiman. El
umbral de 3 cartas de turno extra es una aproximación propia; Wizards no da una cifra.

Si un mazo tiene cartas sin precio (frecuente en las Collector's Edition recién salidas), su
valor total es parcial: `cartas_sin_precio` lo indica.

### Unir varios sets en un CSV

Para tener varios sets en una sola hoja de cálculo, une sus `dashboard.csv` (y, si quieres, sus
precons):

```bash
python -m mtg_analyst.combine output/trk/dashboard.csv output/xyz/dashboard.csv -o output/panel.csv
python -m mtg_analyst.combine output/trk-precons/precon_decks.csv output/xyz-precons/precon_decks.csv -o output/precon_decks.csv
python -m mtg_analyst.combine output/trk-precons/precon_cards.csv output/xyz-precons/precon_cards.csv -o output/precon_cards.csv
```

`combine` exige que los CSV tengan las mismas columnas y, si un set aparece en varios ficheros,
se queda con el último.

## CSV de precios propio (opcional)

Sirve para corregir precios concretos (por ejemplo, una carta con pocas ventas cuyo `trend` no
es fiable). Tiene prioridad sobre la guía de Cardmarket. Plantilla:
`data/cardmarket_prices.example.csv`.

```csv
scryfall_id,cardmarket_product_id,variant,condition,price_eur,source,observed_at
UUID-DE-SCRYFALL,123456,normal,EX,1.25,Cardmarket,2026-11-30
```

Una fila corresponde a una impresión (`scryfall_id`) y un acabado concreto:

- `variant`: `normal`/`nonfoil`, `foil` o `etched`. Showcase, borderless, extended art, etc.
  son **impresiones distintas** con su propio `scryfall_id`; no se aceptan como variante.
- `price_eur`: admite `1.25`, `1,25` o `1.234,56`; se rechazan negativos y no numéricos.
- `observed_at`: fecha ISO (`AAAA-MM-DD`). Si hay varias filas para la misma impresión y
  acabado se usa la más reciente y se informa del número de cotizaciones.

Las filas inválidas o que no corresponden a ninguna impresión/acabado analizado se listan en
`report.json` → `issues` y se muestran al terminar.

En [`examples/`](examples/) hay un CSV y un manifiesto de ejemplo (precios ficticios) que cubren
los casos de este CSV: umbral por acabado, cotizaciones repetidas, tierras, cartas adicionales e
incidencias. Ver [examples/README.md](examples/README.md).

## Manifiesto de cartas adicionales

Copia `manifest_template.json` (o guarda uno con `--save-manifest`) y completa los grupos solo
después de comprobar las fuentes oficiales. Cada entrada de `cards` puede ser un `scryfall_id`
(texto) o un objeto con `scryfall_id`, `finishes` (acabados que aparecen en sobre), `products` y
`published_odds`. `status` debe ser `verified`, `pending_verification` o `not_applicable`; un
grupo `verified` sin `verification_urls` genera una incidencia. Las cartas que ya pertenecen al
set principal no se duplican.

## Uso con cualquier agente de IA

1. Sube `AGENT_PROMPT.md` a las instrucciones o conocimiento del agente.
2. Dale acceso a navegación web y, si puede, ejecución de Python.
3. Pídele el código de expansión, región/idioma y fecha de consulta.
4. Exige URLs, fechas y citas para listas oficiales, distribución y precios.
5. Pídele que ejecute el programa con `--auto-extras`, verifique el manifiesto propuesto con las
   guías de Wizards y vuelva a ejecutarlo con el manifiesto verificado.

El prompt es independiente de proveedor. La posibilidad de ejecutar código, crear PDFs o
consultar conectores depende de las capacidades de cada agente/plataforma.

## Estructura del proyecto

| Ruta | Qué contiene |
|---|---|
| `mtg_analyst/cli.py` | Análisis de un set (comando principal) |
| `mtg_analyst/scryfall.py` | Consultas a la API de Scryfall |
| `mtg_analyst/cardmarket.py` | Descarga y cruce de la guía de precios oficial de Cardmarket |
| `mtg_analyst/discover.py` | Detección automática de listas aparte |
| `mtg_analyst/manifest.py` | Lectura y validación de manifiestos |
| `mtg_analyst/tags.py` | Funciones de las cartas e indicadores de bracket |
| `mtg_analyst/precons.py` | Analizador de precons de Commander |
| `mtg_analyst/normalize.py`, `prices.py`, `export.py` | Normalización, CSV de precios propio y exportación |
| `mtg_analyst/combine.py` | Unir CSV de varios sets |
| `mtg_analyst/web.py`, `mtg_analyst/webapp/` | Generador de la web y su interfaz (HTML, CSS, JS) |
| `manifests/` | Manifiestos verificados de listas aparte |
| `deploy/` | Plantilla y guía para publicar la web |
| `examples/`, `data/` | Ejemplo con precios ficticios y plantilla del CSV de precios |
| `AGENT_PROMPT.md` | Prompt maestro para agentes de IA |
| `tests/` | Tests (`python -m pytest`) |

## Licencia

MIT. Respeta las condiciones de uso y atribución de cada fuente externa.
