# Ejemplo de prueba: Star Trek (`trk`)

> **Los precios de este ejemplo son ficticios** y sirven solo para comprobar el funcionamiento.
> El grupo de cartas adicionales del manifiesto también es hipotético.
> Los `scryfall_id` sí son reales.

## Ejecutar

Desde la raíz del repositorio:

```bash
python -m mtg_analyst.cli --set trk \
  --prices examples/trk_prices.csv \
  --manifest examples/trk_manifest.json \
  --out output/ejemplo-trk
```

## Qué demuestra cada fila de `trk_prices.csv`

| Carta | Acabado | Precio | Resultado esperado | Qué comprueba |
|---|---|---|---|---|
| Captain Jean-Luc Picard | normal / foil | 6,50 / 9,80 € | `main_set` (ambas filas) | Precio con coma decimal; cada acabado es una fila |
| Command Decision | normal | 0,12 € | `main_set_below_threshold` | Umbral evaluado **por acabado**… |
| Command Decision | foil | 0,35 € | `main_set` | …el foil entra aunque el normal no |
| Captain Benjamin Sisko | normal | 0,25 € (oct.) y 0,40 € (nov.) | `main_set` a 0,40 €, 2 cotizaciones | Se usa la observación más reciente |
| Andromedan Automatons | normal | 0,05 € | `main_set_below_threshold` | Se conserva para auditoría, no desaparece |
| Andoria (tierra) | normal | 0,08 € | `lands` | Las tierras no tienen umbral |
| Deanna Troi | `showcase` | — | Incidencia | Showcase no es un acabado, es otra impresión |
| Dr. Beverly Crusher | normal | `N/D` | Incidencia | Precio no numérico rechazado |
| Captain Jean-Luc Picard | `etched` | 12,00 € | Incidencia (huérfana) | Esa impresión no existe en etched |
| Sol Ring (C21) | normal | 1,20 € | `additional` | Carta del manifiesto ≥ umbral |
| Command Tower (C21) | normal | 0,20 € | `additional_lands` | Tierra del manifiesto, sin umbral |
| Arcane Signet (C21) | — | sin precio | `additional_unpriced` | Carta del manifiesto sin cotización |

## Resumen esperado

```
main_set: 4 · main_set_below_threshold: 2 · lands: 166
additional: 1 · additional_unpriced: 1 · additional_lands: 1
3 incidencias (showcase, N/D, etched huérfana)
```

`main_set_unpriced` contiene el resto del set (881 filas), porque el ejemplo solo cotiza unas pocas
cartas. Los recuentos totales pueden variar si Scryfall añade impresiones al set.
