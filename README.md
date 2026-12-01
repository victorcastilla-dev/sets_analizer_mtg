# MTG Set Analyst

Herramienta y prompt portable para analizar expansiones de Magic: The Gathering.
El proyecto está pensado para publicarse en GitHub y utilizarse desde distintos agentes de IA
con acceso a Internet (GPT, Claude, Gemini, agentes locales o implementaciones propias).

## Qué hace

- Consulta todas las impresiones de una expansión en la API pública de Scryfall, incluidas
  variaciones y extras, y descarta tokens, emblemas, art series y versiones solo digitales
  (el recuento de descartes queda en el informe).
- Trabaja con **una fila por impresión y acabado** (`scryfall_id` + `nonfoil`/`foil`/`etched`):
  el umbral se evalúa por acabado y nunca se copia un precio entre acabados o impresiones.
- Detecta tierras por el tipo de la cara frontal (no confunde subtipos como *Lander* ni MDFC
  `Instant // Land`).
- Aplica el umbral (0,30 € por defecto, configurable) solo con cotización Cardmarket importada;
  las cartas por debajo del umbral se conservan en un fichero aparte para auditoría.
- Importa cotizaciones Cardmarket desde CSV, valida cada fila y usa la observación más reciente.
- Descarga de Scryfall las cartas adicionales declaradas en el manifiesto (The List, Special
  Guests, bonus sheets…) y les aplica las mismas reglas, con su grupo y procedencia.
- Exporta CSV/JSON con columnas en orden estable y un `report.json` con cobertura de precios
  e incidencias (filas de CSV inválidas, cotizaciones huérfanas, IDs inexistentes…).
- Incluye un prompt maestro con las reglas metodológicas completas del agente.

## Limitaciones importantes

Scryfall es una fuente de catálogo, no una fuente de cotizaciones directas de Cardmarket.
Este proyecto **no hace scraping de Cardmarket ni sortea controles de acceso**. Los precios
Cardmarket deben incorporarse mediante una exportación/CSV legítimo o una API/proveedor cuyo
uso esté autorizado. Cuando no existe una cotización verificable, el programa no inventa un
precio ni decide que una carta supera el umbral.

El programa obtiene automáticamente el catálogo principal de Scryfall. Las cartas adicionales
y los productos sellados requieren verificación contra las listas oficiales de Wizards y deben
declararse en el manifiesto. No presupone que todas las expansiones tengan The List, Special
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

## Uso

```bash
python -m mtg_analyst.cli --set trk --out output/star-trek
```

Umbral distinto (por ejemplo 0,50 €):

```bash
python -m mtg_analyst.cli --set trk --threshold 0.50
```

Con cotizaciones Cardmarket verificadas:

```bash
python -m mtg_analyst.cli --set trk \
  --prices data/cardmarket_prices.csv \
  --out output/star-trek
```

Con manifiesto de cartas adicionales y productos:

```bash
python -m mtg_analyst.cli --set trk \
  --prices data/cardmarket_prices.csv \
  --manifest manifest.json \
  --out output/star-trek
```

Se generan (CSV + JSON de cada uno; una fila por impresión y acabado):

| Fichero | Contenido |
|---|---|
| `main_set` | No tierras con cotización Cardmarket ≥ umbral |
| `main_set_below_threshold` | No tierras con cotización < umbral (excluidas, conservadas para auditoría) |
| `main_set_unpriced` | No tierras sin cotización Cardmarket importada |
| `lands` | Todas las tierras del set, sin umbral |
| `additional*` | Lo mismo para las cartas del manifiesto (`additional`, `_below_threshold`, `_unpriced`, `_lands`) |
| `report.json` | Metadatos del set, recuentos, cobertura de precios, manifiesto e incidencias |

`scryfall_eur_reference` es el precio orientativo de Scryfall para ese acabado: **no** es una
cotización Cardmarket y nunca se usa para el umbral.

## Ejemplo de prueba

En [`examples/`](examples/) hay un CSV de precios y un manifiesto de ejemplo (precios ficticios)
que cubren todos los casos: umbral por acabado, cotizaciones repetidas, tierras, cartas
adicionales e incidencias. Ver [examples/README.md](examples/README.md).

## CSV de precios

Plantilla: `data/cardmarket_prices.example.csv`.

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

## Manifiesto de cartas adicionales

Copia `manifest_template.json` y completa los grupos solo después de comprobar las fuentes
oficiales. Cada entrada de `cards` puede ser un `scryfall_id` (texto) o un objeto con
`scryfall_id`, `finishes` (acabados que aparecen en sobre), `products` y `published_odds`.
`status` debe ser `verified`, `pending_verification` o `not_applicable`; un grupo `verified`
sin `verification_urls` genera una incidencia. Las cartas que ya pertenecen al set principal
no se duplican. El programa no convierte una descripción de grupo en una lista completa
de cartas: esa comprobación corresponde al agente con navegación web.

## Uso con cualquier agente de IA

1. Sube `AGENT_PROMPT.md` a las instrucciones o conocimiento del agente.
2. Dale acceso a navegación web y, si puede, ejecución de Python.
3. Pídele el código de expansión, región/idioma y fecha de consulta.
4. Exige URLs, fechas y citas para listas oficiales, distribución y precios.
5. Pídele que complete el manifiesto y luego ejecute el programa para exportar los catálogos.

El prompt es independiente de proveedor. La posibilidad de ejecutar código, crear PDFs o
consultar conectores depende de las capacidades de cada agente/plataforma.

## Licencia

MIT. Respeta las condiciones de uso y atribución de cada fuente externa.
