/* Analizador de colecciones de Magic: interfaz. Sin dependencias; los datos vienen de data/*.js. */
(function () {
  "use strict";

  var INDEX = window.MTG_INDEX || { sets: [], umbral: 0.3 };
  var app = document.getElementById("app");
  var PAGE = 60;
  var state = {};   // filtros por set
  var loading = {}; // promesas de carga de cada set

  // ---------- textos ----------
  var FINISH = { nonfoil: "Normal", foil: "Foil", etched: "Foil grabado" };
  var RARITY = { common: "Común", uncommon: "Infrecuente", rare: "Rara", mythic: "Mítica", special: "Especial", bonus: "Bonus" };
  var RARITY_ORDER = ["mythic", "rare", "uncommon", "common", "special", "bonus"];
  var GROUP = { incl: "Vale la pena", bajo: "Por debajo del mínimo", sin: "Sin precio todavía", tierra: "Tierra" };
  var TREAT = {
    "normal": "Normal", "borderless": "Sin borde", "showcase": "Showcase", "extended art": "Arte extendido",
    "full art": "Arte completo", "inverted": "Marco invertido", "etched": "Marco grabado", "serialized": "Numerada",
    "surgefoil": "Surge foil", "galaxyfoil": "Galaxy foil", "textured": "Texturizada", "halofoil": "Halo foil",
    "confettifoil": "Confetti foil", "doublerainbow": "Double rainbow", "stepandcompleat": "Step-and-compleat",
    "headliner": "Headliner"
  };
  var FUNCS = {
    "ramp": "Ayuda a tener más maná antes que el rival.",
    "removal": "Quita del juego una amenaza concreta del rival.",
    "board wipe": "Destruye o quita muchas criaturas o permanentes a la vez.",
    "tutor": "Busca una carta concreta en tu mazo.",
    "robo": "Te hace robar cartas.",
    "ventaja de cartas": "Te da más recursos (cartas) que los que gastas.",
    "counterspell": "Anula un hechizo del rival.",
    "turno extra": "Te da turnos adicionales.",
    "destrucción masiva de tierras": "Destruye muchas tierras: muy mal vista en partidas casuales.",
    "hatebear": "Criatura barata que pone una restricción molesta al rival.",
    "stax (aprox.)": "Restringe lo que pueden hacer los rivales (aproximación: hatebear o destrucción de tierras).",
    "odio al cementerio": "Castiga o vacía los cementerios.",
    "protección": "Protege tus cartas de que las destruyan.",
    "recursión": "Recupera cartas del cementerio.",
    "victoria alternativa": "Permite ganar la partida de otra forma."
  };
  var BRACKET_TEXT = {
    "Game Changer": "Está en la lista oficial de cartas que cambian mucho el nivel de una partida de Commander.",
    "Turno extra": "Los turnos extra cuentan para el nivel de la partida si se encadenan.",
    "Destrucción masiva de tierras": "Sube automáticamente el mazo al nivel 4 o más."
  };
  var LEVELS = {
    2: { name: "Básico", desc: "El nivel de un mazo preconstruido normal. Sin cartas que cambien el juego." },
    3: { name: "Mejorado", desc: "Más potente que un precon normal: hasta 3 Game Changers o algún combo." },
    4: { name: "Optimizado", desc: "Muy potente. Muchas Game Changers, destrucción de tierras o turnos extra encadenados." }
  };
  var METRIC = {
    "trend": "tendencia de precio de Cardmarket", "avg30": "precio medio de los últimos 30 días",
    "avg7": "precio medio de los últimos 7 días", "avg1": "precio medio de ayer", "avg": "precio medio de venta",
    "low": "precio más bajo a la venta"
  };

  // ---------- utilidades ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function safeUrl(u) { return typeof u === "string" && /^https:\/\//.test(u) ? esc(u) : ""; }
  var eur = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
  var num = new Intl.NumberFormat("es-ES");
  function money(v) { return v == null ? "" : eur.format(v); }
  function fdate(d) {
    if (!d) return "";
    var x = new Date(d.length === 10 ? d + "T12:00:00" : d);
    return isNaN(x) ? d : x.toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" });
  }
  function treat(t) { return (t || "normal").split(", ").map(function (x) { return TREAT[x] || x; }).join(", "); }
  function metricText(ps) {
    if (!ps) return "";
    var base = ps.replace("-foil", "");
    return (METRIC[base] || ps) + (ps.indexOf("-foil") > 0 ? " (foil)" : "");
  }
  function setIcon(s, cls) {
    return s.icono ? '<img class="set-icon-img ' + (cls || "") + '" src="' + safeUrl(s.icono) + '" alt="" loading="lazy">'
      : '<span class="set-icon" aria-hidden="true">◆</span>';
  }
  function threshold() { return INDEX.umbral || 0.3; }

  // ---------- carga de datos de un set (script, funciona también con file://) ----------
  function loadSet(code) {
    window.MTG_DATA = window.MTG_DATA || {};
    if (window.MTG_DATA[code]) return Promise.resolve(window.MTG_DATA[code]);
    if (!loading[code]) {
      loading[code] = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = "data/sets/" + encodeURIComponent(code) + ".js";
        s.onload = function () { window.MTG_DATA[code] ? resolve(window.MTG_DATA[code]) : reject(); };
        s.onerror = function () { delete loading[code]; reject(); };
        document.body.appendChild(s);
      });
    }
    return loading[code];
  }

  // ---------- tooltip compartido ----------
  var tip = document.getElementById("tip");
  document.addEventListener("mousemove", function (e) {
    var t = e.target.closest && e.target.closest("[data-tip]");
    if (!t) { tip.hidden = true; return; }
    tip.textContent = t.getAttribute("data-tip");
    tip.hidden = false;
    var x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = x + "px";
    tip.style.top = (e.clientY + 16) + "px";
  });

  // ---------- ventana de detalle ----------
  var modal = document.getElementById("modal");
  var modalBody = document.getElementById("modal-body");
  var lastFocus = null;
  function openModal(html) {
    lastFocus = document.activeElement;
    modalBody.innerHTML = html;
    modal.hidden = false;
    modal.querySelector(".modal-close").focus();
    document.body.style.overflow = "hidden";
  }
  function closeModal() {
    modal.hidden = true;
    document.body.style.overflow = "";
    if (lastFocus) lastFocus.focus();
  }
  modal.addEventListener("click", function (e) { if (e.target.hasAttribute("data-close")) closeModal(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !modal.hidden) closeModal(); });

  function cardDetail(c, extra) {
    var price = c.p != null
      ? '<div class="big-price">' + money(c.p) + '</div><div class="muted small">Según la ' + esc(metricText(c.ps)) + "</div>"
      : '<div class="big-price price-none">Sin precio</div><div class="muted small">Cardmarket todavía no tiene suficientes ventas de esta versión.</div>';
    var fns = c.fn && c.fn.length
      ? '<ul class="fn-list">' + c.fn.map(function (f) { return "<li><strong>" + esc(f) + "</strong>: " + esc(FUNCS[f] || "") + "</li>"; }).join("") + "</ul>"
      : '<span class="muted">Sin función destacada</span>';
    var br = c.b && c.b.length
      ? '<ul class="fn-list">' + c.b.map(function (b) { return "<li><strong>" + esc(b) + "</strong>: " + esc(BRACKET_TEXT[b] || "") + "</li>"; }).join("") + "</ul>"
      : '<span class="muted">Ninguno</span>';
    var rows = [
      ["Colección", esc(c.s) + " · nº " + esc(c.c)],
      ["Versión", esc(FINISH[c.f] || c.f) + (c.t && c.t !== "normal" ? " · " + esc(treat(c.t)) : "")],
      ["Rareza", esc(RARITY[c.r] || c.r || "")],
      ["Tipo", esc(c.ty || "")]
    ];
    if (c.o) rows.push(["Procedencia", "Lista extra: " + esc(c.o)]);
    if (extra) rows = rows.concat(extra);
    rows.push(["Para qué sirve", fns], ["Nivel en Commander", br]);
    return '<div class="detail"><div>' + cardImage(c, true) + "</div><div>" +
      '<h2 id="modal-title" style="margin-top:0">' + esc(c.n) + "</h2>" + price +
      "<dl>" + rows.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + r[1] + "</dd>"; }).join("") + "</dl>" +
      '<div class="actions">' +
      (c.cm ? '<a class="btn btn-primary" href="' + safeUrl(c.cm) + '" target="_blank" rel="noopener">Ver en Cardmarket ↗</a>' : "") +
      (c.sf ? '<a class="btn" href="' + safeUrl(c.sf) + '" target="_blank" rel="noopener">Ver en Scryfall ↗</a>' : "") +
      "</div></div></div>";
  }

  function cardImage(c, eager) {
    var foil = c.f !== "nonfoil" ? " foil-shine" : "";
    var inner = c.img
      ? '<img src="' + safeUrl(c.img) + '" alt="' + esc(c.n) + '"' + (eager ? "" : ' loading="lazy"') + ">"
      : '<div class="noimg">' + esc(c.n) + "</div>";
    return '<div class="card-img' + foil + '">' + inner + (c.q > 1 ? '<span class="qty">×' + c.q + "</span>" : "") + "</div>";
  }

  function cardTile(c, i) {
    var badges = [];
    if (c.f !== "nonfoil") badges.push('<span class="badge badge-foil">' + esc(FINISH[c.f]) + "</span>");
    if (c.t && c.t !== "normal") badges.push('<span class="badge">' + esc(treat(c.t)) + "</span>");
    if (c.g) badges.push('<span class="badge badge-gc">Game Changer</span>');
    if (c.cmd) badges.push('<span class="badge badge-ok">Comandante</span>');
    return '<button class="card" type="button" data-i="' + i + '">' + cardImage(c) +
      '<span class="card-meta"><span class="card-name">' + esc(c.n) + "</span>" +
      (c.p != null ? '<span class="price">' + money(c.p) + "</span>" : '<span class="price-none">sin precio</span>') +
      '</span><span class="badges">' + badges.join("") + "</span></button>";
  }

  // ---------- gráfico de barras (una serie, horizontal, valor en la punta) ----------
  function barChart(title, sub, items, fmt) {
    var max = Math.max.apply(null, items.map(function (x) { return x.v; }).concat([1]));
    return '<section class="panel chart"><h3>' + esc(title) + '</h3><p class="muted">' + esc(sub) + '</p><div class="bars">' +
      items.map(function (x) {
        var w = Math.max(0.5, x.v / max * 100);
        return '<span class="bar-label">' + esc(x.label) + "</span>" +
          '<span class="bar-track" data-tip="' + esc(x.tip || (x.label + ": " + fmt(x.v))) + '">' +
          '<span class="bar-area"><span class="bar" style="width:' + w.toFixed(1) + '%"></span>' +
          '<span class="bar-value">' + esc(fmt(x.v)) + "</span></span></span>";
      }).join("") + "</div></section>";
  }

  // ---------- portada ----------
  function viewHome() {
    document.title = "Analizador de colecciones de Magic";
    if (!INDEX.sets.length) {
      app.innerHTML = '<div class="empty">Todavía no hay colecciones analizadas.</div>';
      return;
    }
    app.innerHTML = "<h1>Colecciones de Magic</h1>" +
      '<p class="intro">Elige una colección para ver qué cartas valen dinero, qué cartas extra pueden salir en sus sobres ' +
      "y cuánto valen sus mazos de Commander. Precios de Cardmarket del " + esc(fdate(INDEX.guia)) + ".</p>" +
      '<div class="set-grid">' + INDEX.sets.map(function (s) {
        var chips = ['<span class="chip chip-accent">' + num.format(s.con_valor) + " cartas de " + money(threshold()) + " o más</span>"];
        if (s.listas.length) chips.push('<span class="chip">Cartas extra: ' + esc(s.listas.join(", ")) + "</span>");
        if (s.mazos) chips.push('<span class="chip">' + s.mazos + " mazos de Commander</span>");
        return '<a class="set-tile" href="#/set/' + esc(s.code) + '">' +
          '<div class="set-head">' + setIcon(s) + '<div><div class="set-name">' + esc(s.nombre) + "</div>" +
          '<div class="muted small">' + esc(s.code.toUpperCase()) + " · " + esc(fdate(s.fecha)) + "</div></div></div>" +
          (s.top ? '<div class="set-top">' + (s.top.img ? '<img src="' + safeUrl(s.top.img) + '" alt="" loading="lazy">' : "") +
            '<div><div class="muted small">La carta más cara</div><strong>' + esc(s.top.n) + "</strong>" +
            (s.top.f !== "nonfoil" ? " (" + esc(FINISH[s.top.f]) + ")" : "") + "<div>" + money(s.top.p) + "</div></div></div>" : "") +
          '<div class="chips">' + chips.join("") + "</div></a>";
      }).join("") + "</div>";
  }

  // ---------- página de set ----------
  function viewSet(code, tab, sub) {
    var meta = INDEX.sets.filter(function (s) { return s.code === code; })[0];
    if (!meta) { app.innerHTML = '<div class="empty">No existe esa colección. <a href="#/">Volver</a></div>'; return; }
    app.innerHTML = '<p class="loading">Cargando ' + esc(meta.nombre) + "…</p>";
    loadSet(code).then(function (d) {
      document.title = d.nombre + " · Analizador de colecciones de Magic";
      var extras = d.cartas.filter(function (c) { return c.o; }).length;
      var tabs = [["resumen", "Resumen", ""], ["cartas", "Todas las cartas", d.cartas.length]];
      if (d.listas.length) tabs.push(["extra", "Cartas extra en sobres", extras]);
      if (d.precons) tabs.push(["mazos", "Mazos de Commander", d.precons.mazos.length]);
      if (!tabs.some(function (t) { return t[0] === tab; })) tab = "resumen";
      var head = '<a class="back" href="#/">← Todas las colecciones</a>' +
        '<div class="set-title">' + setIcon(d) + '<div><h1 style="margin:0">' + esc(d.nombre) + "</h1>" +
        '<div class="muted">' + esc(d.code.toUpperCase()) + " · salió el " + esc(fdate(d.fecha)) +
        " · precios del " + esc(fdate(d.guia)) + "</div></div></div>" +
        '<nav class="tabs" aria-label="Secciones">' + tabs.map(function (t) {
          return '<a class="tab" href="#/set/' + esc(code) + "/" + t[0] + '"' + (t[0] === tab ? ' aria-current="page"' : "") + ">" +
            esc(t[1]) + (t[2] !== "" ? ' <span class="count">' + num.format(t[2]) + "</span>" : "") + "</a>";
        }).join("") + "</nav>";
      app.innerHTML = head + '<div id="tab"></div>';
      var el = document.getElementById("tab");
      if (tab === "cartas") tabCards(el, d);
      else if (tab === "extra") tabExtra(el, d);
      else if (tab === "mazos") sub != null ? tabDeck(el, d, +sub) : tabDecks(el, d);
      else tabSummary(el, d);
    }, function () {
      app.innerHTML = '<div class="empty">No se pudieron cargar los datos de esta colección. <a href="#/">Volver</a></div>';
    });
  }

  function tabSummary(el, d) {
    var u = d.umbral || threshold();
    var worth = d.cartas.filter(function (c) { return c.k === "incl"; });
    var priced = d.cartas.filter(function (c) { return c.p != null; }).sort(function (a, b) { return b.p - a.p; });
    var over10 = priced.filter(function (c) { return c.p >= 10; }).length;
    var top = priced.slice(0, 12);
    var tiers = [[u, 1], [1, 5], [5, 20], [20, 50], [50, Infinity]].map(function (r) {
      var n = priced.filter(function (c) { return !c.l && c.p >= r[0] && c.p < r[1]; }).length;
      var label = r[1] === Infinity ? "Más de " + money(r[0]) : money(r[0]) + " – " + money(r[1]);
      return { label: label, v: n, tip: n + " versiones de cartas entre " + label };
    });
    var byRarity = RARITY_ORDER.map(function (r) {
      var cs = worth.filter(function (c) { return c.r === r; });
      var total = cs.reduce(function (a, c) { return a + c.p; }, 0);
      return { label: RARITY[r], v: total, tip: cs.length + " cartas " + RARITY[r].toLowerCase() + "s que suman " + money(total) };
    }).filter(function (x) { return x.v > 0; });

    el.innerHTML = '<div class="stats">' +
      stat("Cartas que valen " + money(u) + " o más", num.format(worth.length), "contando cada versión (normal, foil…) por separado") +
      stat("Cartas de más de 10 €", num.format(over10), "") +
      (priced[0] ? stat("La más cara", money(priced[0].p), priced[0].n + " (" + (FINISH[priced[0].f] || "") + ")") : "") +
      stat("Cartas extra en sobres", d.listas.length ? d.listas.map(function (g) { return g.nombre; }).join(", ") : "Ninguna", d.listas.length ? "ver la pestaña «Cartas extra en sobres»" : "no se han encontrado listas aparte") +
      "</div>" +
      "<h2>Las 12 cartas más caras</h2>" +
      '<div class="gallery" id="top">' + top.map(cardTile).join("") + "</div>" +
      "<h2>¿Dónde está el valor?</h2>" +
      '<div class="charts">' +
      barChart("Cuántas cartas hay en cada rango de precio", "Versiones de cartas (sin tierras) según su precio.", tiers, function (v) { return num.format(v); }) +
      barChart("Valor total por rareza", "Suma del precio de las cartas que valen " + money(u) + " o más.", byRarity, money) +
      "</div>";
    bindCards(el.querySelector("#top"), top);
  }
  function stat(label, value, sub) {
    return '<div class="stat"><div class="stat-label">' + esc(label) + '</div><div class="stat-value">' + esc(value) + "</div>" +
      (sub ? '<div class="stat-sub">' + esc(sub) + "</div>" : "") + "</div>";
  }

  function bindCards(container, list, extraFor) {
    container.addEventListener("click", function (e) {
      var b = e.target.closest("[data-i]");
      if (b) openModal(cardDetail(list[+b.getAttribute("data-i")], extraFor && extraFor(list[+b.getAttribute("data-i")])));
    });
    container.addEventListener("keydown", function (e) {
      var tr = e.target.closest("tr[data-i]");
      if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tr.click(); }
    });
  }

  // ---------- todas las cartas, con filtros ----------
  function filtersFor(code) {
    return state[code] || (state[code] = {
      q: "", show: "incl", rarity: "", finish: "", treat: "", origin: "", fn: "", gc: false, sort: "precio", view: "galeria", shown: PAGE
    });
  }
  function options(list, current, all) {
    return '<option value="">' + esc(all) + "</option>" + list.map(function (o) {
      return '<option value="' + esc(o[0]) + '"' + (o[0] === current ? " selected" : "") + ">" + esc(o[1]) + "</option>";
    }).join("");
  }
  function uniq(arr) { return arr.filter(function (x, i) { return x && arr.indexOf(x) === i; }); }

  function tabCards(el, d) {
    var f = filtersFor(d.code);
    var treats = uniq([].concat.apply([], d.cartas.map(function (c) { return (c.t || "normal").split(", "); }))).sort();
    var origins = uniq(d.cartas.map(function (c) { return c.o; }));
    var fns = Object.keys(FUNCS).filter(function (k) { return d.cartas.some(function (c) { return c.fn.indexOf(k) >= 0; }); });
    var u = money(d.umbral || threshold());
    el.innerHTML = '<form class="filters" id="flt" onsubmit="return false">' +
      '<label class="field">Buscar<input type="search" name="q" placeholder="Nombre de la carta" value="' + esc(f.q) + '"></label>' +
      '<label class="field">Mostrar<select name="show">' +
      options([["incl", "Las que valen " + u + " o más"], ["all", "Todas"], ["bajo", "Las que valen menos de " + u], ["sin", "Sin precio todavía"], ["tierra", "Solo tierras"]], f.show, "Todas").replace('<option value="">Todas</option>', "") +
      "</select></label>" +
      '<label class="field">Rareza<select name="rarity">' + options(RARITY_ORDER.filter(function (r) { return d.cartas.some(function (c) { return c.r === r; }); }).map(function (r) { return [r, RARITY[r]]; }), f.rarity, "Todas") + "</select></label>" +
      '<label class="field">Versión<select name="finish">' + options(["nonfoil", "foil", "etched"].filter(function (x) { return d.cartas.some(function (c) { return c.f === x; }); }).map(function (x) { return [x, FINISH[x]]; }), f.finish, "Todas") + "</select></label>" +
      '<label class="field">Estilo<select name="treat">' + options(treats.map(function (t) { return [t, TREAT[t] || t]; }), f.treat, "Todos") + "</select></label>" +
      (origins.length ? '<label class="field">Procedencia<select name="origin">' + options([["main", "Solo la colección"]].concat(origins.map(function (o) { return [o, "Lista extra: " + o]; })), f.origin, "Todas") + "</select></label>" : "") +
      (fns.length ? '<label class="field">Para qué sirve<select name="fn">' + options(fns.map(function (k) { return [k, k]; }), f.fn, "Cualquiera") + "</select></label>" : "") +
      '<label class="field check"><input type="checkbox" name="gc"' + (f.gc ? " checked" : "") + "> Solo Game Changers</label>" +
      '<label class="field">Ordenar<select name="sort">' + options([["precio", "Más caras primero"], ["barato", "Más baratas primero"], ["nombre", "Por nombre"], ["numero", "Por número"]], f.sort, "").replace('<option value="">' + "</option>", "") + "</select></label>" +
      "</form>" +
      '<div class="result-line"><span id="count" aria-live="polite"></span>' +
      '<span class="seg" role="group" aria-label="Vista"><button type="button" data-view="galeria" aria-pressed="' + (f.view === "galeria") + '">Imágenes</button>' +
      '<button type="button" data-view="lista" aria-pressed="' + (f.view === "lista") + '">Lista</button></span></div>' +
      '<div id="results"></div>';

    var form = el.querySelector("#flt");
    form.addEventListener("input", function () {
      f.q = form.q.value.trim(); f.show = form.show.value; f.rarity = form.rarity.value; f.finish = form.finish.value;
      f.treat = form.treat.value; f.origin = form.origin ? form.origin.value : ""; f.fn = form.fn ? form.fn.value : "";
      f.gc = form.gc.checked; f.sort = form.sort.value; f.shown = PAGE;
      draw();
    });
    el.querySelector(".seg").addEventListener("click", function (e) {
      var b = e.target.closest("[data-view]");
      if (!b) return;
      f.view = b.getAttribute("data-view");
      el.querySelectorAll(".seg button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
      draw();
    });
    var results = el.querySelector("#results");
    var current = [];
    bindCards(results, current);
    results.addEventListener("click", function (e) {
      if (e.target.id === "more") { f.shown += PAGE; draw(); }
    });

    function draw() {
      var q = f.q.toLowerCase();
      var list = d.cartas.filter(function (c) {
        if (f.show !== "all" && c.k !== f.show) return false;
        if (q && c.n.toLowerCase().indexOf(q) < 0) return false;
        if (f.rarity && c.r !== f.rarity) return false;
        if (f.finish && c.f !== f.finish) return false;
        if (f.treat && (c.t || "normal").split(", ").indexOf(f.treat) < 0) return false;
        if (f.origin === "main" && c.o) return false;
        if (f.origin && f.origin !== "main" && c.o !== f.origin) return false;
        if (f.fn && c.fn.indexOf(f.fn) < 0) return false;
        if (f.gc && !c.g) return false;
        return true;
      });
      var cmpNum = function (a, b) { return (parseInt(a.c, 10) || 0) - (parseInt(b.c, 10) || 0) || a.c.localeCompare(b.c); };
      list.sort({
        precio: function (a, b) { return (b.p == null ? -1 : b.p) - (a.p == null ? -1 : a.p) || a.n.localeCompare(b.n); },
        barato: function (a, b) { return (a.p == null ? Infinity : a.p) - (b.p == null ? Infinity : b.p) || a.n.localeCompare(b.n); },
        nombre: function (a, b) { return a.n.localeCompare(b.n, "es"); },
        numero: function (a, b) { return a.s.localeCompare(b.s) || cmpNum(a, b); }
      }[f.sort]);
      current.length = 0;
      Array.prototype.push.apply(current, list);
      el.querySelector("#count").textContent = num.format(list.length) + (list.length === 1 ? " carta" : " cartas");
      var visible = list.slice(0, f.shown);
      var html;
      if (!list.length) html = '<div class="empty">No hay cartas con estos filtros.</div>';
      else if (f.view === "lista") html = cardTable(visible);
      else html = '<div class="gallery">' + visible.map(cardTile).join("") + "</div>";
      if (list.length > f.shown) html += '<div class="more"><button class="btn" type="button" id="more">Ver ' + Math.min(PAGE, list.length - f.shown) + " más (quedan " + num.format(list.length - f.shown) + ")</button></div>";
      results.innerHTML = html;
    }
    draw();
  }

  function cardTable(list, deck) {
    return '<div class="table-wrap"><table><thead><tr>' + (deck ? '<th class="num">Cant.</th>' : "") +
      "<th>Carta</th><th>Versión</th><th>Rareza</th><th>Para qué sirve</th>" +
      '<th class="num">Precio</th>' + (deck ? '<th class="num">Total</th>' : "") + "</tr></thead><tbody>" +
      list.map(function (c, i) {
        return '<tr data-i="' + i + '" tabindex="0">' + (deck ? '<td class="num">' + c.q + "</td>" : "") +
          "<td><strong>" + esc(c.n) + "</strong>" + (c.cmd ? ' <span class="badge badge-ok">Comandante</span>' : "") +
          (c.g ? ' <span class="badge badge-gc">Game Changer</span>' : "") + (c.o ? '<div class="muted small">Lista extra: ' + esc(c.o) + "</div>" : "") + "</td>" +
          "<td>" + esc(FINISH[c.f] || c.f) + (c.t && c.t !== "normal" ? '<div class="muted small">' + esc(treat(c.t)) + "</div>" : "") + "</td>" +
          "<td>" + esc(RARITY[c.r] || c.r || "") + "</td><td>" + esc(c.fn.join(", ")) + "</td>" +
          '<td class="num">' + (c.p != null ? money(c.p) : '<span class="muted">—</span>') + "</td>" +
          (deck ? '<td class="num">' + (c.v != null ? money(c.v) : '<span class="muted">—</span>') + "</td>" : "") + "</tr>";
      }).join("") + "</tbody></table></div>";
  }

  // ---------- cartas extra (listas aparte) ----------
  function oddsText(o) {
    if (!o) return "";
    if (typeof o === "string") return esc(o);
    return Object.keys(o).map(function (k) { return "<div><strong>" + esc(k.replace(/_/g, " ")) + ":</strong> " + esc(o[k]) + "</div>"; }).join("");
  }
  function tabExtra(el, d) {
    el.innerHTML = '<p class="intro">Además de las cartas de la colección, en los sobres pueden salir cartas de estas listas aparte. ' +
      "Aquí tienes cuáles son, si Wizards lo ha confirmado y con qué frecuencia salen.</p>" +
      '<div class="list-grid">' + d.listas.map(function (g, i) {
        var ok = g.estado === "verified";
        var n = d.cartas.filter(function (c) { return c.o === g.nombre; });
        var worth = n.filter(function (c) { return c.k === "incl"; });
        var top = n.filter(function (c) { return c.p != null; }).sort(function (a, b) { return b.p - a.p; })[0];
        return '<section class="box"><h3 style="margin:0">' + esc(g.nombre) + "</h3>" +
          (ok ? '<span><span class="badge badge-ok">✓ Confirmado por Wizards</span></span>'
            : '<span><span class="badge badge-pend">⚠ Pendiente de confirmar</span></span>' +
              '<p class="muted small" style="margin:0">Detectada automáticamente por fecha y colección. Puede que no salga en todos los sobres.</p>') +
          "<dl>" +
          (g.productos && g.productos.length ? "<dt>Sale en</dt><dd>" + esc(g.productos.join(", ")) + "</dd>" : "") +
          (g.probabilidades ? "<dt>Frecuencia</dt><dd>" + oddsText(g.probabilidades) + "</dd>" : "") +
          "<dt>Versiones</dt><dd>" + num.format(n.length) + " (" + num.format(worth.length) + " valen " + money(d.umbral || threshold()) + " o más)</dd>" +
          (top ? "<dt>La más cara</dt><dd>" + esc(top.n) + " · " + money(top.p) + "</dd>" : "") +
          (g.fuentes && g.fuentes.length ? "<dt>Fuente</dt><dd>" + g.fuentes.map(function (u) { return '<a href="' + safeUrl(u) + '" target="_blank" rel="noopener">Wizards ↗</a>'; }).join(" · ") + "</dd>" : "") +
          '</dl><div><button class="btn btn-primary" type="button" data-list="' + i + '">Ver estas cartas</button></div></section>';
      }).join("") + "</div>";
    el.addEventListener("click", function (e) {
      var b = e.target.closest("[data-list]");
      if (!b) return;
      var f = filtersFor(d.code);
      f.origin = d.listas[+b.getAttribute("data-list")].nombre; f.show = "all"; f.shown = PAGE;
      location.hash = "#/set/" + d.code + "/cartas";
    });
  }

  // ---------- mazos de Commander ----------
  function levelBadge(m) {
    var lv = LEVELS[m.bracket];
    return '<span class="level" data-tip="' + esc(lv ? lv.desc : "") + '">Nivel ' + m.bracket + " · " + esc(lv ? lv.name : m.bracket_nombre) + "</span>";
  }
  function tabDecks(el, d) {
    var p = d.precons;
    el.innerHTML = '<p class="intro">Los mazos preconstruidos de Commander de esta colección, con el valor de sus cartas sueltas ' +
      "y su nivel de potencia según los criterios oficiales de Wizards.</p>" +
      '<div class="levels">' + [2, 3, 4].map(function (k) {
        return '<div class="box"><strong>Nivel ' + k + " · " + LEVELS[k].name + '</strong><span class="muted">' + esc(LEVELS[k].desc) + "</span></div>";
      }).join("") + "</div>" +
      '<div class="list-grid">' + p.mazos.map(function (m, i) {
        var cmd = m.lista.filter(function (c) { return c.cmd; })[0];
        return '<a class="box deck" href="#/set/' + esc(d.code) + "/mazos/" + i + '"><div class="deck-top">' +
          (cmd && cmd.img ? '<img src="' + safeUrl(cmd.img) + '" alt="" loading="lazy">' : "") +
          '<div><h3 style="margin:0 0 .2rem">' + esc(m.mazo) + '</h3><div class="muted small">' + esc(m.comandantes.join(" / ")) + "</div>" +
          '<div class="deck-value">' + money(m.valor) + "</div>" + levelBadge(m) + "</div></div>" +
          (m.sin_precio.length ? '<div class="muted small">⚠ ' + m.sin_precio.length + " cartas aún sin precio: el valor real es mayor.</div>" : "") +
          "</a>";
      }).join("") + "</div>" +
      '<p class="muted small">El valor es la suma del precio de las cartas sueltas en Cardmarket, no el precio del mazo cerrado. ' +
      'Niveles según los <a href="' + safeUrl(p.reglas) + '" target="_blank" rel="noopener">brackets de Commander de Wizards</a>; los niveles 1 y 5 dependen de cómo se juegue y no se calculan.</p>';
  }

  function tabDeck(el, d, i) {
    var m = d.precons.mazos[i];
    if (!m) { el.innerHTML = '<div class="empty">Mazo no encontrado.</div>'; return; }
    var lv = LEVELS[m.bracket];
    var list = m.lista;
    el.innerHTML = '<a class="back" href="#/set/' + esc(d.code) + '/mazos">← Todos los mazos</a>' +
      '<h2 style="margin-top:0">' + esc(m.mazo) + "</h2>" +
      '<div class="stats">' + stat("Valor de sus cartas", money(m.valor), m.cartas + " cartas") +
      stat("Nivel de potencia", "Nivel " + m.bracket + " · " + (lv ? lv.name : m.bracket_nombre), lv ? lv.desc : "") +
      stat("Comandante", m.comandantes.join(" / "), "") + "</div>" +
      (m.sin_precio.length ? '<div class="note"><strong>Valor incompleto.</strong> ' + m.sin_precio.length +
        " cartas todavía no tienen precio en Cardmarket (suele pasar con versiones nuevas o exclusivas): " + esc(m.sin_precio.slice(0, 8).join(", ")) +
        (m.sin_precio.length > 8 ? "…" : "") + "</div>" : "") +
      '<div class="panel"><h3>¿Por qué este nivel?</h3><ul class="clean">' + m.motivos.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" +
      (m.combos && m.combos.length ? "<h3 style=\"margin-top:1rem\">Combos de dos cartas</h3><ul class=\"clean\">" + m.combos.map(function (c) {
        return "<li>" + esc(c.cartas.join(" + ")) + (c.produce && c.produce.length ? ' <span class="muted">→ ' + esc([].concat(c.produce).join(", ")) + "</span>" : "") + "</li>";
      }).join("") + "</ul>" : "") +
      (m.lista_oficial ? '<p class="small"><a href="' + safeUrl(m.lista_oficial) + '" target="_blank" rel="noopener">Lista oficial de Wizards ↗</a></p>' : "") +
      "</div>" +
      '<div class="result-line" style="margin-top:1.5rem"><h2 style="margin:0">Cartas, de más cara a más barata</h2>' +
      '<span class="seg" role="group" aria-label="Vista"><button type="button" data-view="galeria" aria-pressed="true">Imágenes</button>' +
      '<button type="button" data-view="lista" aria-pressed="false">Lista</button></span></div><div id="deck-cards"></div>';
    var box = el.querySelector("#deck-cards");
    var extra = function (c) { return [["Cantidad en el mazo", String(c.q)], ["Valor (precio × cantidad)", c.v != null ? money(c.v) : "—"]]; };
    bindCards(box, list, extra);
    function draw(view) {
      box.innerHTML = view === "lista" ? cardTable(list, true) : '<div class="gallery">' + list.map(cardTile).join("") + "</div>";
    }
    el.querySelector(".seg").addEventListener("click", function (e) {
      var b = e.target.closest("[data-view]");
      if (!b) return;
      el.querySelectorAll(".seg button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
      draw(b.getAttribute("data-view"));
    });
    draw("galeria");
  }

  // ---------- ayuda ----------
  function viewHelp() {
    document.title = "¿Cómo se lee? · Analizador de colecciones de Magic";
    var u = money(threshold());
    var items = [
      ["¿De dónde salen los precios?", "De la guía de precios oficial que Cardmarket publica cada día. Normalmente se usa la «tendencia» de precio; " +
        "si una carta tiene pocas ventas, la tendencia puede no ser fiable: compruébalo en Cardmarket con el botón de cada carta."],
      ["¿Qué significa «vale la pena»?", "Cartas que no son tierras y valen " + u + " o más. Las que valen menos se consideran de poco valor; las tierras se muestran siempre aparte."],
      ["Normal, foil y foil grabado", "La misma carta puede salir en versión normal o brillante (foil). El foil grabado (etched) es otro tipo de brillo. Cada versión tiene su propio precio."],
      ["Estilo de la carta", "Muchas cartas tienen versiones con otro dibujo o marco: sin borde, arte extendido, showcase, numeradas… Son cartas distintas y valen distinto."],
      ["Sin precio todavía", "Cardmarket aún no tiene ventas suficientes de esa versión (es habitual en colecciones recién salidas)."],
      ["Cartas extra en sobres", "Algunas colecciones meten en sus sobres cartas de otras listas (por ejemplo Special Guests o The List). Si pone «Confirmado por Wizards», está comprobado en la web oficial; si pone «Pendiente de confirmar», se ha detectado automáticamente."],
      ["Game Changer", "Carta de la lista oficial de Wizards de cartas especialmente potentes en Commander. Un mazo con ellas sube de nivel."],
      ["Nivel de potencia (brackets)", "Wizards clasifica los mazos de Commander en niveles del 1 al 5 para emparejar partidas justas. Aquí se calculan los niveles 2 a 4 según las cartas del mazo: Game Changers, destrucción masiva de tierras, turnos extra encadenados y combos de dos cartas."],
      ["Para qué sirve", "Funciones de cada carta según las etiquetas de la comunidad de Scryfall: ramp (más maná), removal (quitar amenazas), robo, tutor, etc."],
      ["Valor de un mazo", "Es la suma del precio de sus cartas sueltas, no el precio del mazo cerrado en tienda."]
    ];
    app.innerHTML = '<div class="help"><h1>¿Cómo se lee?</h1><dl>' + items.map(function (x) {
      return "<dt>" + esc(x[0]) + "</dt><dd>" + esc(x[1]) + "</dd>";
    }).join("") + "</dl></div>";
  }

  // ---------- rutas ----------
  function route() {
    tip.hidden = true;
    if (!modal.hidden) closeModal();
    var parts = location.hash.replace(/^#\/?/, "").split("/");
    if (parts[0] === "set" && parts[1]) viewSet(parts[1], parts[2] || "resumen", parts[3]);
    else if (parts[0] === "ayuda") viewHelp();
    else viewHome();
    window.scrollTo(0, 0);
  }
  document.getElementById("foot-dates").textContent = INDEX.generado
    ? "Actualizado el " + fdate(INDEX.generado) + " · precios de Cardmarket del " + fdate(INDEX.guia) + "." : "";
  window.addEventListener("hashchange", route);
  route();
})();
