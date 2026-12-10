# Cómo publicar la web

La web es una carpeta estática (`site/`) con HTML, CSS y JavaScript, sin servidor ni base de
datos. Hay dos formas de publicarla:

| | Opción A: GitHub Pages automático | Opción B: publicación manual |
|---|---|---|
| Precios | Se actualizan solos cada día | Hay que regenerar y volver a subir |
| Sets nuevos | Entran solos al salir | Hay que regenerar |
| Coste | Gratis si el repositorio es público | Gratis (Netlify u otro alojamiento estático) |
| Dificultad | Una vez configurado, nada | Repetir los pasos cada vez |

Antes de publicarla, lee [Antes de hacerla pública](#antes-de-hacerla-pública).

## Opción A: GitHub Pages con actualización diaria (recomendada)

GitHub ejecuta cada día el análisis en sus servidores y publica el resultado. No hace falta
tener el ordenador encendido.

### 1. Sube los cambios

```bash
git push origin main
```

### 2. Activa el flujo automático

La plantilla [`github-pages.yml`](github-pages.yml) no se ejecuta mientras esté en esta carpeta.
Para activarla, cópiala a la carpeta que GitHub ejecuta y súbela:

```bash
mkdir -p .github/workflows
cp deploy/github-pages.yml .github/workflows/web.yml
git add .github/workflows/web.yml
git commit -m "Enable daily web deployment"
git push origin main
```

### 3. Activa GitHub Pages

En la página del repositorio en GitHub, ve a **Settings → Pages → Build and deployment → Source**
y elige **GitHub Actions**.

### 4. Lanza la primera generación

En la pestaña **Actions** del repositorio, elige **Web diaria** y pulsa **Run workflow**.
La primera vez tarda una o dos horas: analiza los 12 últimos sets, sus listas aparte y sus mazos
de Commander.

### 5. Abre la web

Al terminar, la web queda en:

```
https://<usuario>.github.io/<repositorio>/
```

Para este repositorio: `https://victorcastilla-dev.github.io/sets_analizer_mtg/`. La dirección
exacta también aparece en **Settings → Pages** y en el resultado de cada ejecución en Actions.

A partir de ahí se regenera sola cada día a las 06:30 UTC.

### Cosas a tener en cuenta

- **Repositorio público:** GitHub Pages y los minutos de Actions son gratis y sin límite.
- **Repositorio privado:** GitHub Pages necesita un plan de pago. Además, el plan gratuito
  incluye 2.000 minutos de Actions al mes, y una ejecución diaria de 1–2 horas los supera. En
  ese caso, cambia la frecuencia en `.github/workflows/web.yml`, por ejemplo a una vez por
  semana:
  ```yaml
  - cron: "30 6 * * 1"   # los lunes a las 06:30 UTC
  ```
- **Pausa por inactividad:** en repositorios públicos, GitHub desactiva las tareas programadas
  tras 60 días sin actividad en el repositorio. Avisa por correo y se reactivan con un clic en
  **Actions → Web diaria → Enable workflow**.
- **Si un set falla** (por ejemplo, una API caída), el resto se publica igualmente. El
  detalle está en el registro de la ejecución, en la pestaña **Actions**.
- **Para elegir los sets o cuántos**, cambia en el workflow la línea
  `python -m mtg_analyst.web --out site`, por ejemplo a `--count 6` o a `--sets trk,fra,hob`.
- **Para desactivarla:** borra `.github/workflows/web.yml` o, en **Settings → Pages**, quita
  la publicación.

## Opción B: publicación manual

### 1. Genera la web en tu ordenador

```bash
python -m mtg_analyst.web
```

Tarda una o dos horas la primera vez y crea la carpeta `site/`. Para comprobarla antes de
publicarla, haz doble clic en `site/index.html`.

### 2. Súbela a un alojamiento estático

La forma más sencilla es **Netlify Drop**:

1. Entra en https://app.netlify.com/drop.
2. Arrastra la carpeta `site/` a la página.
3. Netlify da una dirección pública al momento. Si creas una cuenta gratuita, la web no caduca
   y puedes cambiarle el nombre.

También sirve cualquier otro alojamiento estático (Cloudflare Pages, GitHub Pages subiendo la
carpeta a mano, o un hosting normal por FTP), porque son solo ficheros.

### 3. Para actualizar los precios

Repite los pasos 1 y 2. Para rehacer solo la web con los análisis ya hechos, sin volver a
consultar las APIs, usa `python -m mtg_analyst.web --skip-analysis`.

## Antes de hacerla pública

- **Cardmarket:** la web muestra públicamente precios sacados de su guía de precios oficial.
  Revisa sus condiciones de uso para asegurarte de que permiten volver a publicar esos datos.
- **Scryfall:** permite usar sus datos e imágenes de cartas siempre que se le cite (la web ya
  lo hace en el pie de página) y que la web sea gratuita, sin muros de pago.
- **Wizards of the Coast:** la web se presenta como herramienta no oficial y sin relación con
  Wizards, conforme a su política de contenido de fans. No añadas publicidad que la contradiga.
