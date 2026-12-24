// Vista del dashboard. Todo dato entra al DOM como texto (textContent): nunca se arma HTML con datos.
(function () {
  "use strict";
  var datos = JSON.parse(document.getElementById("datos").textContent);
  var meta = datos.meta, m = TakoCalc.preparar(datos), det = datos.detalle;
  var $ = function (id) { return document.getElementById(id); };
  var SIN = "Sin atribuir", POR_PAGINA = 50;
  var ACTIVIDAD = { coordinacion: "Coordinación", ejecucion: "Ejecución", testing: "Testing", recuperacion: "Recuperación", aprendizaje: "Aprendizaje", otro: "Otro" };
  var FUENTE = { medido: "Medido", declarado: "Declarado", estimado: "Estimado", legado: "Legado", desconocido: "Desconocido" };
  var RESULTADO = { exito: "Éxito", fracaso: "Fracaso", bloqueo: "Bloqueo", interrumpido: "Interrumpido" };
  var NOMBRES = { actividad: ACTIVIDAD, fuente: FUENTE, resultado: RESULTADO };
  var DIM = { expediente: "Expediente", tarea: "Tarea", actividad: "Actividad", modelo: "Modelo", agente: "Agente", sesion: "Sesión", resultado: "Resultado", fuente: "Medición" };
  var CATEGORIAS = [["i", "Entrada no cacheada", "s1"], ["l", "Lectura de caché", "s2"], ["k", "Creación de caché", "s3"], ["o", "Salida", "s4"], ["x", "Sin desglose", "s0"]];
  // El color sigue a la actividad, no a su puesto: un filtro no la repinta.
  var ACTIVIDADES = Object.keys(ACTIVIDAD).map(function (a, n) { return [m.dims.actividad.indexOf(a), ACTIVIDAD[a], "s" + (n + 1)]; }).concat([[0, SIN, "s0"]]);
  var pagina = 0, dibujo = null, completos = {}, filtroDetalle = [];

  // --- DOM y formato ---
  function el(tag, props, hijos) {
    var e = document.createElement(tag);
    for (var k in props || {}) { if (k === "clase") e.className = props[k]; else if (k in e) e[k] = props[k]; else e.setAttribute(k, props[k]); }
    (hijos || []).forEach(function (h) { e.append(h); });
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function poner(id) { var n = $(id); n.replaceChildren.apply(n, Array.prototype.slice.call(arguments, 1)); }
  var formato = new Intl.NumberFormat("es-AR"), compacto = new Intl.NumberFormat("es-AR", { notation: "compact", maximumFractionDigits: 1 });
  function num(v) { return v === null || v === undefined ? "sin dato" : formato.format(Math.round(v)); }
  function plural(n, uno, varios) { return num(n) + " " + (n === 1 ? uno : varios); }
  function pct(parte, todo) { return todo ? (100 * parte / todo).toLocaleString("es-AR", { maximumFractionDigits: 1 }) + " %" : "—"; }
  function nombre(dim, valor) { return valor === null ? (dim === "resultado" ? "Sin resultado" : SIN) : (NOMBRES[dim] && NOMBRES[dim][valor]) || valor; }
  function zona() { return $("f-zona").value; }
  function fecha(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short", hourCycle: "h23", timeZone: zona() === "utc" ? "UTC" : undefined });
  }
  function fechaDia(d) { var p = d.split("-"); return p[2] + "/" + p[1] + "/" + p[0]; }
  // columnas: [título, esNumérica]; filas: {clase, celdas: [texto o nodo]}. La primera celda encabeza la fila.
  function tabla(titulo, columnas, filas) {
    return el("table", {}, [el("caption", { clase: "oculto", textContent: titulo }),
      el("thead", {}, [el("tr", {}, columnas.map(function (c) { return el("th", { scope: "col", clase: c[1] ? "num" : "", textContent: c[0] }); }))]),
      el("tbody", {}, filas.map(function (f) {
        return el("tr", { clase: f.clase || "" }, f.celdas.map(function (c, n) {
          var celda = n === 0 ? el("th", { scope: "row" }) : el("td", { clase: columnas[n][1] ? "num" : "" });
          celda.append(c);
          return celda;
        }));
      }))]);
  }
  function barra(parte, todo) { var d = el("div"); d.style.width = (todo ? 100 * parte / todo : 0) + "%"; return d; }

  // --- filtros ---
  function dosCifras(n) { return (n < 10 ? "0" : "") + n; }
  function aCampo(seg) {
    var d = new Date(seg * 1000);
    if (zona() === "utc") return d.toISOString().slice(0, 16);
    return d.getFullYear() + "-" + dosCifras(d.getMonth() + 1) + "-" + dosCifras(d.getDate()) + "T" + dosCifras(d.getHours()) + ":" + dosCifras(d.getMinutes());
  }
  function deCampo(id) {
    var campo = $(id), v = campo.value;
    if (!v) return null;
    var seg = Math.floor(new Date(v + (zona() === "utc" ? "Z" : "")).getTime() / 1000);
    if (seg % m.cubo.paso) { seg -= seg % m.cubo.paso; campo.value = aCampo(seg); } // el cubo tiene pasos de 15 minutos
    return seg;
  }
  function aplicarPeriodo() {
    var v = $("f-periodo").value;
    if (v === "propio") return;
    if (v === "todo") { $("f-desde").value = $("f-hasta").value = ""; return; }
    var hoy = TakoCalc.dia(new Date(meta.generado).getTime() / 1000, zona()) + "T00:00";
    var d = new Date(hoy + "Z"), fin = new Date(d);
    d.setUTCDate(d.getUTCDate() - (Number(v) - 1));
    fin.setUTCDate(fin.getUTCDate() + 1);
    $("f-desde").value = d.toISOString().slice(0, 16); // se opera sobre la hora de pared; deCampo aplica la zona
    $("f-hasta").value = fin.toISOString().slice(0, 16);
  }
  function opciones(dim) {
    var select = $("f-" + dim), elegido = select.value, vistos = new Set(), exp = $("f-expediente").value;
    m.combos[dim].forEach(function (i, c) { if (dim !== "tarea" || exp === "" || String(m.combos.expediente[c]) === exp) vistos.add(i); });
    var lista = Array.from(vistos).map(function (i) { return [i, nombre(dim, m.dims[dim][i])]; });
    lista.sort(function (a, b) { return a[0] === 0 ? 1 : b[0] === 0 ? -1 : a[1].localeCompare(b[1], "es", { numeric: true }); });
    select.replaceChildren.apply(select, [el("option", { value: "", textContent: "Todos" })].concat(lista.map(function (o) {
      return el("option", { value: String(o[0]), textContent: o[1] });
    })));
    select.value = vistos.has(Number(elegido)) && elegido !== "" ? elegido : "";
  }
  function filtroActual() {
    var f = { desde: deCampo("f-desde"), hasta: deCampo("f-hasta") };
    TakoCalc.DIMENSIONES.forEach(function (d) { var v = $("f-" + d).value; f[d] = v === "" ? null : Number(v); });
    return f;
  }

  // --- secciones ---
  function pintarFicha() {
    var pares = [[meta.fecha_instalacion ? "Instalación de Tako" : "Primer registro verificable", fecha(meta.fecha_instalacion || meta.primer_evento)],
      ["Primer evento", fecha(meta.primer_evento)], ["Último evento", fecha(meta.ultimo_evento)], ["Última actualización del ledger", fecha(meta.ultima_actualizacion)],
      ["Página generada", fecha(meta.generado)], ["Versión del dashboard", meta.version]];
    if (meta.purgado_hasta) pares.push(["Histórico purgado hasta", fecha(meta.purgado_hasta)]);
    poner.apply(null, ["ficha"].concat(pares.map(function (p) { return el("div", {}, [el("dt", { textContent: p[0] }), el("dd", { textContent: p[1] })]); })));
  }

  function pintarCifras(t, e, grupos) {
    var porFuente = TakoCalc.porDimension(m, grupos, "fuente").filter(function (f) { return f.sin_dato < f.n; }).map(function (f) { return nombre("fuente", f.etiqueta).toLowerCase() + " " + num(f.total); }).join(" · ");
    var huerfano = TakoCalc.porDimension(m, grupos, "expediente").filter(function (f) { return f.indice === 0; })[0];
    var cifras = [["Total de tokens", num(t.total), porFuente, "principal"],
      ["Tokens por éxito", e.por_exito === null ? "—" : num(e.por_exito), e.exitos ? plural(e.exitos, "éxito", "éxitos") + " en " + plural(e.evaluadas, "unidad", "unidades") : "sin éxitos registrados"],
      ["Reintentos", num(e.reintentos), num(e.tokens_reintentos) + " tokens"],
      ["Sin atribuir a un expediente", num(huerfano ? huerfano.total : 0), pct(huerfano ? huerfano.total : 0, t.total)],
      ["Observaciones", num(t.n), t.sin_dato ? num(t.sin_dato) + " sin dato de consumo" : "todas con dato de consumo"]];
    poner.apply(null, ["cifras"].concat(cifras.map(function (c) {
      return el("div", { clase: c[3] || "" }, [el("dt", { textContent: c[0] }), el("dd", {}, [c[1], el("small", { textContent: c[2] })])]);
    })));
  }

  function pintarCategorias(t) {
    var filas = CATEGORIAS.map(function (c) {
      var f = [{ celdas: [c[1], num(t[c[0]]), pct(t[c[0]], t.total), c[0] === "x" ? "—" : num(t.faltan[c[0]])] }];
      if (c[0] === "o") f.push({ clase: "incluida", celdas: ["Razonamiento (incluido en Salida, no se suma)", num(t.r), pct(t.r, t.total), num(t.faltan.r)] });
      return f;
    }).flat();
    filas.push({ clase: "total", celdas: ["Total", num(t.total), pct(t.total, t.total), ""] });
    poner("categorias", tabla("Tokens por categoría", [["Categoría"], ["Tokens", 1], ["Del total", 1], ["Observaciones sin ese dato", 1]], filas));
  }

  function pintarDesgloses(grupos, t) {
    var dims = ["actividad", "modelo", "agente", "expediente", "tarea", "sesion", "resultado"];
    poner.apply(null, ["desgloses"].concat(dims.map(function (dim) {
      var todas = TakoCalc.porDimension(m, grupos, dim), filas = completos[dim] ? todas : todas.slice(0, 8), mayor = todas.length ? todas[0].total : 0;
      var caja = el("div", {}, [el("h3", { textContent: "Por " + DIM[dim].toLowerCase() }), tabla("Tokens por " + DIM[dim].toLowerCase(), [[DIM[dim]], [""], ["Tokens", 1], ["Del total", 1]],
        filas.map(function (f) { return { celdas: [nombre(dim, f.etiqueta), barra(f.total, mayor), f.sin_dato === f.n ? "sin dato" : num(f.total), pct(f.total, t.total)] }; }))]);
      caja.querySelectorAll("td:nth-child(2)").forEach(function (td) { td.className = "barra"; td.setAttribute("aria-hidden", "true"); });
      if (todas.length > 8) {
        var b = el("button", { type: "button", textContent: completos[dim] ? "Ver los 8 mayores" : "Ver los " + num(todas.length), "aria-expanded": String(!!completos[dim]), id: "ver-" + dim });
        b.addEventListener("click", function () { completos[dim] = !completos[dim]; pintarDesgloses(grupos, t); $("ver-" + dim).focus(); });
        caja.append(b);
      }
      return caja;
    })));
  }

  function pintarPerfiles(grupos, f) {
    $("exito-nota").textContent = f.resultado !== null ? "Hay un filtro de resultado activo: los intentos con otro resultado quedan afuera de esta cuenta." : "";
    var filas = TakoCalc.porPerfil(m, grupos);
    poner("perfiles", filas.length ? tabla("Comparación entre versiones de perfil", [["Agente"], ["Versión"], ["Tokens", 1], ["Ejecuciones", 1], ["Reintentos", 1], ["Unidades evaluadas", 1], ["Éxitos", 1], ["Tokens por éxito", 1]],
      filas.map(function (p) { return { celdas: [p.agente, p.version || "sin versión", num(p.tokens), num(p.ejecuciones), num(p.reintentos), num(p.evaluadas), num(p.exitos), p.por_exito === null ? "—" : num(p.por_exito)] }; }))
      : el("p", { clase: "nota", textContent: "Ninguna observación del filtro tiene un agente atribuido." }));
  }

  function pintarComparacion(f, t, e) {
    var desde = deCampo("c-desde"), hasta = deCampo("c-hasta"), propio = desde !== null || hasta !== null;
    if (!propio) {
      if (f.desde === null || f.hasta === null || f.hasta <= f.desde) {
        $("comparar-nota").textContent = "Elegí un intervalo en los filtros para compararlo con el anterior de igual duración, o cargá acá las fechas del otro período.";
        poner("comparacion");
        return;
      }
      desde = 2 * f.desde - f.hasta;
      hasta = f.desde;
    }
    var texto = function (d, h) { return (d === null ? "el inicio" : fecha(d * 1000)) + " a " + (h === null ? "el final" : fecha(h * 1000)); };
    $("comparar-nota").textContent = "Período filtrado: " + texto(f.desde, f.hasta) + ". " + (propio ? "Período elegido: " : "Período anterior de igual duración: ") + texto(desde, hasta) + ". Los demás filtros valen para los dos.";
    var g = TakoCalc.filtrar(m, Object.assign({}, f, { desde: desde, hasta: hasta })), t2 = TakoCalc.totales(m, g), e2 = TakoCalc.exito(m, g);
    var filas = [["Total", t.total, t2.total]].concat(CATEGORIAS.map(function (c) { return [c[1], t[c[0]], t2[c[0]]]; }),
      [["Ejecuciones", e.ejecuciones, e2.ejecuciones], ["Éxitos", e.exitos, e2.exitos], ["Reintentos", e.reintentos, e2.reintentos], ["Tokens por éxito", e.por_exito, e2.por_exito]]);
    poner("comparacion", tabla("Comparación entre períodos", [["Medida"], ["Período filtrado", 1], ["Comparación", 1], ["Diferencia", 1], ["Variación", 1]], filas.map(function (x) {
      var hay = x[1] !== null && x[2] !== null, d = hay ? x[1] - x[2] : null;
      return { celdas: [x[0], x[1] === null ? "—" : num(x[1]), x[2] === null ? "—" : num(x[2]), hay ? (d > 0 ? "+" : "") + num(d) : "—", hay && x[2] ? (d > 0 ? "+" : "") + pct(d, x[2]) : "—"] };
    })));
  }

  function pintarCobertura(grupos, t) {
    var fuentes = TakoCalc.porDimension(m, grupos, "fuente");
    var porFuente = tabla("Cobertura por tipo de medición", [["Medición"], ["Observaciones", 1], ["Tokens", 1], ["Del total", 1]], Object.keys(FUENTE).map(function (k) {
      var f = fuentes.filter(function (x) { return x.etiqueta === k; })[0];
      return { celdas: [FUENTE[k], num(f ? f.n : 0), k === "desconocido" ? (f ? "sin dato" : "0") : num(f ? f.total : 0), k === "desconocido" ? "—" : pct(f ? f.total : 0, t.total)] };
    }));
    var huecos = tabla("Consumo sin atribuir", [["Sin atribuir a"], ["Observaciones", 1], ["Tokens", 1], ["Del total", 1]], ["expediente", "tarea", "actividad", "agente", "modelo", "sesion", "resultado"].map(function (d) {
      var f = TakoCalc.porDimension(m, grupos, d).filter(function (x) { return x.indice === 0; })[0];
      return { celdas: [DIM[d], num(f ? f.n : 0), num(f ? f.total : 0), pct(f ? f.total : 0, t.total)] };
    }));
    var con = datos.conciliacion, distintas = con.filter(function (x) { return x.fuente !== x.observado; }), falta = 0, sobra = 0;
    distintas.forEach(function (x) { if (x.fuente > x.observado) falta += x.fuente - x.observado; else sobra += x.observado - x.fuente; });
    var texto = !con.length ? "Ninguna fuente informó un acumulado para contrastar."
      : num(con.length - distintas.length) + " de " + plural(con.length, "sesión o hilo coincide", "sesiones e hilos coinciden") + " con el acumulado que informó su fuente."
        + (falta ? " La fuente informó " + num(falta) + " tokens más que los observados, por ejemplo por compactación o llamadas internas. No están en el total." : "")
        + (sobra ? " Se observaron " + num(sobra) + " tokens más que los informados." : "") + " Este contraste es de todo el histórico y no cambia con los filtros.";
    var nodos = [porFuente, el("h3", { textContent: "Consumo sin atribuir" }), huecos, el("h3", { textContent: "Contraste con la fuente" }), el("p", { clase: "nota", textContent: texto })];
    if (distintas.length) {
      distintas.sort(function (a, b) { return Math.abs(b.fuente - b.observado) - Math.abs(a.fuente - a.observado); });
      nodos.push(el("details", {}, [el("summary", { textContent: distintas.length > 50 ? "Ver las 50 diferencias mayores de " + num(distintas.length) : "Ver las diferencias" }),
        tabla("Diferencias con la fuente", [["Sesión o hilo"], ["Observado", 1], ["Informado", 1], ["Diferencia", 1]], distintas.slice(0, 50).map(function (x) { return { celdas: [x.clave, num(x.observado), num(x.fuente), num(x.observado - x.fuente)] }; }))]));
    }
    poner.apply(null, ["cobertura"].concat(nodos));
  }

  // --- gráfico ---
  function agrupar(dias) {
    // Columna = día; con muchos días, semana o mes. Los huecos se muestran como huecos.
    if (!dias.length) return { unidad: "día", columnas: [] };
    var ms = function (d) { return Date.parse(d + "T00:00Z"); }, iso = function (t) { return new Date(t).toISOString().slice(0, 10); };
    var largo = (ms(dias[dias.length - 1].dia) - ms(dias[0].dia)) / 864e5 + 1, unidad = largo <= 120 ? "día" : largo <= 840 ? "semana" : "mes";
    var inicio = function (d) {
      if (unidad === "mes") return d.slice(0, 7) + "-01";
      return unidad === "semana" ? iso(ms(d) - (new Date(ms(d)).getUTCDay() + 6) % 7 * 864e5) : d;
    };
    var por = new Map(), fin = inicio(dias[dias.length - 1].dia);
    for (var c = inicio(dias[0].dia); c <= fin;) {
      por.set(c, { dia: c, i: 0, l: 0, k: 0, o: 0, x: 0, total: 0, actividad: {} });
      var d = new Date(ms(c));
      if (unidad === "mes") d.setUTCMonth(d.getUTCMonth() + 1); else d.setUTCDate(d.getUTCDate() + (unidad === "semana" ? 7 : 1));
      c = iso(d.getTime());
    }
    dias.forEach(function (x) {
      var col = por.get(inicio(x.dia));
      ["i", "l", "k", "o", "x", "total"].forEach(function (k) { col[k] += x[k]; });
      for (var a in x.actividad) col.actividad[a] = (col.actividad[a] || 0) + x.actividad[a];
    });
    return { unidad: unidad, columnas: Array.from(por.values()) };
  }
  function escala(max) {
    if (!max) return [0, 1];
    var bruto = max / 4, base = Math.pow(10, Math.floor(Math.log10(bruto))), paso = [1, 2, 2.5, 5, 10].map(function (x) { return x * base; }).filter(function (x) { return x >= bruto; })[0];
    if (paso < 1) paso = 1;
    var marcas = [0];
    while (marcas[marcas.length - 1] < max) marcas.push(marcas[marcas.length - 1] + paso);
    return marcas;
  }
  function series() { return $("v-apilar").value === "actividad" ? ACTIVIDADES.filter(function (s) { return s[0] >= 0; }) : CATEGORIAS; }
  function valorSerie(col, s) { return $("v-apilar").value === "actividad" ? col.actividad[s[0]] || 0 : col[s[0]]; }

  function pintarEvolucion(grupos) {
    var dias = TakoCalc.porDia(m, grupos, zona()), a = agrupar(dias);
    var usadas = series().filter(function (s) { return a.columnas.some(function (c) { return valorSerie(c, s) > 0; }); });
    dibujo = { columnas: a.columnas, unidad: a.unidad, series: usadas, foco: -1 };
    $("evolucion-nota").textContent = "Tokens por " + a.unidad + ", en hora " + (zona() === "utc" ? "UTC" : "local") + ". " + (a.unidad === "día" ? "" : "Con un período tan largo, cada columna junta " + (a.unidad === "semana" ? "una semana que empieza el lunes. " : "un mes. ") + "La tabla conserva los días.");
    poner.apply(null, ["leyenda"].concat(usadas.map(function (s) { return el("li", {}, [el("span", { clase: "muestra m-" + s[2] }), s[1]]); })));
    var porActividad = $("v-apilar").value === "actividad";
    poner("tabla-dias", tabla("Tokens por día", [["Día"]].concat(usadas.map(function (s) { return [s[1], 1]; }), [["Total", 1]]), dias.map(function (d) {
      return { celdas: [fechaDia(d.dia)].concat(usadas.map(function (s) { return num(porActividad ? d.actividad[s[0]] || 0 : d[s[0]]); }), [num(d.total)]) };
    })));
    dibujar();
  }

  function dibujar() {
    var caja = $("grafico"), cols = dibujo.columnas;
    $("lectura").textContent = "";
    if (!cols.length) { poner("grafico", el("p", { textContent: "No hay consumo con estos filtros." })); return; }
    var W = Math.max(280, caja.clientWidth), H = 260, izq = 56, abajo = 24, arriba = 8, alto = H - abajo - arriba;
    var marcas = escala(Math.max.apply(null, cols.map(function (c) { return c.total; }))), tope = marcas[marcas.length - 1];
    var y = function (v) { return arriba + alto * (1 - v / tope); }, banda = (W - izq) / cols.length, ancho = Math.max(1, Math.min(24, banda - 2));
    var mayor = cols.reduce(function (p, c) { return c.total > p.total ? c : p; });
    var s = svg("svg", { viewBox: "0 0 " + W + " " + H, tabindex: "0", role: "group", "aria-roledescription": "gráfico de columnas",
      "aria-label": "Tokens por " + dibujo.unidad + ". Máximo: " + num(mayor.total) + " el " + fechaDia(mayor.dia) + ". Usá las flechas izquierda y derecha para recorrer las columnas." });
    marcas.forEach(function (v) {
      s.append(svg("line", { x1: izq, x2: W, y1: y(v), y2: y(v), class: v ? "grilla" : "base" }));
      var t = svg("text", { x: izq - 8, y: y(v) + 4, "text-anchor": "end" });
      t.textContent = tope < 10000 ? num(v) : compacto.format(v);
      s.append(t);
    });
    var cursor = svg("rect", { class: "cursor", y: arriba, height: alto, width: Math.max(banda, 4), x: -100 });
    s.append(cursor);
    var cada = Math.ceil(cols.length / Math.floor((W - izq) / 80));
    cols.forEach(function (c, n) {
      var x = izq + banda * n + (banda - ancho) / 2, acum = 0, visibles = dibujo.series.filter(function (se) { return valorSerie(c, se) > 0; });
      visibles.forEach(function (se, k) {
        var v = valorSerie(c, se), y1 = y(acum), y0 = y(acum + v), ultimo = k === visibles.length - 1, r = ultimo ? Math.min(4, ancho / 2, y1 - y0) : 0;
        acum += v;
        if (!ultimo && y1 - y0 > 3) y0 += 2; // separación entre segmentos, con el color de la superficie
        s.append(svg("path", { class: "m-" + se[2], d: "M" + x + " " + y1 + "V" + (y0 + r) + (r ? "q0 " + -r + " " + r + " " + -r : "") + "H" + (x + ancho - r) + (r ? "q" + r + " 0 " + r + " " + r : "") + "V" + y1 + "Z" }));
      });
      if (n % cada === 0 && x + 40 < W) {
        var t = svg("text", { x: x + ancho / 2, y: H - 6, "text-anchor": n ? "middle" : "start" });
        t.textContent = dibujo.unidad === "mes" ? c.dia.slice(5, 7) + "/" + c.dia.slice(0, 4) : c.dia.slice(8) + "/" + c.dia.slice(5, 7);
        s.append(t);
      }
    });
    function marcar(n) {
      if (n === dibujo.foco) return;
      dibujo.foco = n;
      var c = cols[n];
      cursor.setAttribute("x", izq + banda * n);
      $("lectura").textContent = (dibujo.unidad === "día" ? "" : dibujo.unidad === "semana" ? "Semana del " : "Mes del ") + fechaDia(c.dia) + ": " + num(c.total) + " tokens"
        + (c.total ? " (" + dibujo.series.filter(function (x) { return valorSerie(c, x); }).map(function (x) { return x[1].toLowerCase() + " " + num(valorSerie(c, x)); }).join(", ") + ")" : "") + ".";
    }
    s.addEventListener("pointermove", function (ev) {
      var r = s.getBoundingClientRect(), n = Math.floor(((ev.clientX - r.left) * W / r.width - izq) / banda);
      if (n >= 0 && n < cols.length) marcar(n);
    });
    s.addEventListener("keydown", function (ev) {
      var n = { ArrowRight: dibujo.foco + 1, ArrowLeft: dibujo.foco < 0 ? cols.length - 1 : dibujo.foco - 1, Home: 0, End: cols.length - 1 }[ev.key];
      if (n === undefined) return;
      ev.preventDefault();
      marcar(Math.max(0, Math.min(cols.length - 1, n)));
    });
    poner("grafico", s);
  }

  // --- detalle y exportación ---
  function pintarDetalle() {
    var f = det.filas, total = filtroDetalle.length, inicio = pagina * POR_PAGINA, fin = Math.min(total, inicio + POR_PAGINA);
    var valor = function (dim, i) { return nombre(dim, m.dims[dim][m.combos[dim][f.c[i]]]); };
    var columnas = [["Fecha"], ["Expediente"], ["Tarea"], ["Actividad"], ["Agente"], ["Modelo"], ["Sesión"], ["Ejecución"], ["Resultado"], ["Medición"],
      ["Entrada no cacheada", 1], ["Lectura de caché", 1], ["Creación de caché", 1], ["Salida", 1], ["Razonamiento (incluido)", 1], ["Total", 1]];
    poner("detalle", tabla("Detalle de observaciones", columnas, filtroDetalle.slice(inicio, fin).map(function (i) {
      var tarea = m.tareaCruda[m.tareaDe[f.c[i]]], eje = m.dims.ejecucion[m.combos.ejecucion[f.c[i]]];
      return { celdas: [new Date(f.t[i] * 1000).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "medium", hourCycle: "h23", timeZone: zona() === "utc" ? "UTC" : undefined }),
        valor("expediente", i), tarea === null ? SIN : tarea, valor("actividad", i), valor("agente", i), valor("modelo", i), valor("sesion", i), eje === null ? SIN : eje, valor("resultado", i), valor("fuente", i),
        num(f.i[i]), num(f.l[i]), num(f.k[i]), num(f.o[i]), num(f.r[i]), num(f.total[i])] };
    })));
    $("pagina").textContent = total ? num(inicio + 1) + " a " + num(fin) + " de " + num(total) : "Sin filas";
    $("b-anterior").disabled = pagina === 0;
    $("b-siguiente").disabled = fin >= total;
  }
  function bajar(tipo, extension, texto) {
    var url = URL.createObjectURL(new Blob([texto], { type: tipo })), a = el("a", { href: url, download: "tokens-filtrados." + extension });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  }
  function filtroLegible(f) {
    var r = {};
    if (f.desde !== null) r.desde = new Date(f.desde * 1000).toISOString();
    if (f.hasta !== null) r.hasta = new Date(f.hasta * 1000).toISOString();
    TakoCalc.DIMENSIONES.forEach(function (d) { if (f[d] !== null) r[d] = m.dims[d][f[d]]; });
    return r;
  }

  function actualizar() {
    var f = filtroActual(), grupos = TakoCalc.filtrar(m, f), t = TakoCalc.totales(m, grupos), e = TakoCalc.exito(m, grupos);
    pintarFicha();
    $("estado").textContent = f.desde !== null && f.hasta !== null && f.hasta <= f.desde ? "El intervalo está vacío: «Hasta» tiene que ser posterior a «Desde»."
      : num(t.total) + " tokens en " + plural(t.n, "observación", "observaciones") + (t.n === det.total ? "." : " de " + num(det.total) + ".");
    pintarCifras(t, e, grupos);
    pintarEvolucion(grupos);
    pintarCategorias(t);
    pintarDesgloses(grupos, t);
    pintarPerfiles(grupos, f);
    pintarComparacion(f, t, e);
    pintarCobertura(grupos, t);
    filtroDetalle = [];
    det.filas.t.forEach(function (seg, i) { if (TakoCalc.pasa(m, f, det.filas.c[i], seg)) filtroDetalle.push(i); });
    pagina = 0;
    $("detalle-nota").textContent = (det.total > det.limite ? "La tabla trae las " + num(det.limite) + " observaciones más recientes de " + num(det.total) + ". Los totales, los gráficos y las exportaciones usan todas. " : "")
      + "La exportación agrupa cada 15 minutos por combinación de datos y respeta los filtros. Para una fila por observación, corré el programa con --csv o --json.";
    pintarDetalle();
  }

  function iniciar() {
    pintarFicha();
    $("vacio").hidden = det.total > 0;
    $("tablero").hidden = det.total === 0;
    if (!det.total) return;
    TakoCalc.DIMENSIONES.forEach(opciones);
    $("filtros").addEventListener("change", function (ev) {
      if (ev.target.id === "f-periodo" || ev.target.id === "f-zona") aplicarPeriodo();
      if (ev.target.type === "datetime-local") $("f-periodo").value = "propio";
      if (ev.target.id === "f-expediente") opciones("tarea");
      actualizar();
    });
    $("filtros").addEventListener("submit", function (ev) { ev.preventDefault(); });
    $("filtros").addEventListener("reset", function () { setTimeout(function () { opciones("tarea"); actualizar(); }); });
    $("v-apilar").addEventListener("change", function () { pintarEvolucion(TakoCalc.filtrar(m, filtroActual())); });
    ["c-desde", "c-hasta"].forEach(function (id) { $(id).addEventListener("change", actualizar); });
    $("b-anterior").addEventListener("click", function () { pagina--; pintarDetalle(); });
    $("b-siguiente").addEventListener("click", function () { pagina++; pintarDetalle(); });
    $("b-csv").addEventListener("click", function () { bajar("text/csv;charset=utf-8", "csv", "\ufeff" + TakoCalc.csv(TakoCalc.exportar(m, TakoCalc.filtrar(m, filtroActual())))); });
    $("b-json").addEventListener("click", function () {
      var f = filtroActual(), g = TakoCalc.filtrar(m, f);
      bajar("application/json", "json", JSON.stringify({ meta: meta, filtros: filtroLegible(f), totales: TakoCalc.totales(m, g), grupos: TakoCalc.exportar(m, g) }, null, 1));
    });
    var previo = 0;
    window.addEventListener("resize", function () { if (dibujo && window.innerWidth !== previo) { previo = window.innerWidth; dibujar(); } });
    actualizar();
  }
  iniciar();
})();
