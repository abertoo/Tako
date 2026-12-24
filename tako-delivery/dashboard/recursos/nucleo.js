// Cálculo del dashboard, sin DOM: lo usa la página y lo prueban los tests en node.
// Trabaja sobre el cubo: filas de 15 minutos por combinación de dimensiones, con sumas enteras exactas.
// i entrada no cacheada · l lectura de caché · k creación de caché · o salida · x sin desglose. r (razonamiento) ya está en o.
var TakoCalc = (function () {
  "use strict";

  var DIMENSIONES = ["expediente", "tarea", "actividad", "modelo", "agente", "sesion", "resultado", "fuente"];
  var SUMABLES = ["i", "l", "k", "o", "x"];
  var BIT = { i: 1, o: 2, l: 4, k: 8, r: 16, total: 32 };

  function preparar(datos) {
    var cubo = datos.cubo, co = cubo.combos, dims = Object.assign({}, cubo.dims);
    var cantidad = co.nulos.length;
    // T-01 existe en muchos expedientes: la tarea se identifica junto con el suyo.
    var tareas = [null], porClave = new Map(), tareaDe = [], unidad = [], reintento = [], vistas = new Map();
    for (var c = 0; c < cantidad; c++) {
      var exp = co.expediente[c], tar = co.tarea[c], eje = co.ejecucion[c];
      if (!tar) tareaDe.push(0);
      else {
        var clave = exp + "|" + tar;
        if (!porClave.has(clave)) {
          porClave.set(clave, tareas.length);
          tareas.push((dims.expediente[exp] === null ? "sin expediente" : dims.expediente[exp]) + " · " + dims.tarea[tar]);
        }
        tareaDe.push(porClave.get(clave));
      }
      // Unidad de éxito: expediente + tarea + agente. Sin esos datos, la ejecución sola.
      var u = !eje ? null : exp && co.agente[c] ? "u" + exp + "|" + tar + "|" + co.agente[c] : "e" + eje;
      unidad.push(u);
      // Los combos vienen en orden de aparición: la primera ejecución de la unidad es el intento 1.
      if (u !== null && !vistas.has(u)) vistas.set(u, eje);
      reintento.push(u !== null && (vistas.get(u) !== eje || co.intento[c] > 1));
    }
    var tareaCruda = dims.tarea;
    dims.tarea = tareas;
    return { datos: datos, cubo: cubo, dims: dims, combos: Object.assign({}, co, { tarea: tareaDe }), tareaCruda: tareaCruda,
             tareaDe: co.tarea, unidad: unidad, reintento: reintento, dias: {} };
  }

  function indice(m, dim, valor) { return m.dims[dim].indexOf(valor); }

  function pasa(m, filtro, combo, seg) {
    if (filtro.desde !== null && filtro.desde !== undefined && seg < filtro.desde) return false;
    if (filtro.hasta !== null && filtro.hasta !== undefined && seg >= filtro.hasta) return false;
    for (var d = 0; d < DIMENSIONES.length; d++) {
      var v = filtro[DIMENSIONES[d]];
      if (v !== null && v !== undefined && m.combos[DIMENSIONES[d]][combo] !== v) return false;
    }
    return true;
  }

  // Filtro: {desde, hasta} en segundos, intervalo [desde, hasta), y un índice por dimensión (0 es «sin atribuir»).
  function filtrar(m, filtro) {
    var cubo = m.cubo, salida = [];
    for (var g = 0; g < cubo.t.length; g++) if (pasa(m, filtro, cubo.c[g], (cubo.t0 + cubo.t[g]) * cubo.paso)) salida.push(g);
    return salida;
  }

  function vacio() { return { n: 0, sin_dato: 0, i: 0, l: 0, k: 0, o: 0, x: 0, r: 0, total: 0 }; }

  function sumar(m, a, g) {
    var cubo = m.cubo;
    a.n += cubo.n[g];
    if (m.combos.nulos[cubo.c[g]] & BIT.total) a.sin_dato += cubo.n[g];
    for (var s = 0; s < SUMABLES.length; s++) { var v = cubo[SUMABLES[s]][g]; a[SUMABLES[s]] += v; a.total += v; }
    a.r += cubo.r[g];
    return a;
  }

  function totales(m, grupos) {
    var t = vacio();
    t.faltan = { i: 0, l: 0, k: 0, o: 0, r: 0 };
    grupos.forEach(function (g) {
      sumar(m, t, g);
      var nulos = m.combos.nulos[m.cubo.c[g]];
      for (var f in t.faltan) if (nulos & BIT[f]) t.faltan[f] += m.cubo.n[g];
    });
    return t;
  }

  function dos(n) { return (n < 10 ? "0" : "") + n; }

  function dia(seg, zona) {
    var d = new Date(seg * 1000);
    if (zona === "utc") return d.toISOString().slice(0, 10);
    return d.getFullYear() + "-" + dos(d.getMonth() + 1) + "-" + dos(d.getDate());
  }

  function porDia(m, grupos, zona) {
    var cache = m.dias[zona] || (m.dias[zona] = new Map()), dias = new Map();
    grupos.forEach(function (g) {
      var t = m.cubo.t[g];
      if (!cache.has(t)) cache.set(t, dia((m.cubo.t0 + t) * m.cubo.paso, zona));
      var clave = cache.get(t);
      if (!dias.has(clave)) { var a = vacio(); a.dia = clave; a.actividad = {}; dias.set(clave, a); }
      var fila = dias.get(clave), antes = fila.total, act = m.combos.actividad[m.cubo.c[g]];
      sumar(m, fila, g);
      fila.actividad[act] = (fila.actividad[act] || 0) + fila.total - antes;
    });
    return Array.from(dias.values()).sort(function (a, b) { return a.dia < b.dia ? -1 : 1; });
  }

  function porDimension(m, grupos, dim) {
    var filas = new Map();
    grupos.forEach(function (g) {
      var i = m.combos[dim][m.cubo.c[g]];
      if (!filas.has(i)) { var a = vacio(); a.indice = i; a.etiqueta = m.dims[dim][i]; filas.set(i, a); }
      sumar(m, filas.get(i), g);
    });
    return Array.from(filas.values()).sort(function (a, b) { return b.total - a.total || a.indice - b.indice; });
  }

  // Tokens por éxito = todo lo gastado en unidades con resultado conocido, fallos y reintentos incluidos, sobre las exitosas.
  function exito(m, grupos) {
    var unidades = new Map(), repetidas = new Set(), ejecuciones = new Set(), r = { tokens_reintentos: 0, tokens: 0, evaluadas: 0, exitos: 0 };
    grupos.forEach(function (g) {
      var c = m.cubo.c[g], u = m.unidad[c];
      if (u === null) return;
      var tokens = sumar(m, vacio(), g).total, res = m.dims.resultado[m.combos.resultado[c]];
      if (!unidades.has(u)) unidades.set(u, { tokens: 0, conocido: false, exito: false });
      var fila = unidades.get(u);
      fila.tokens += tokens;
      fila.conocido = fila.conocido || res !== null;
      fila.exito = fila.exito || res === "exito";
      ejecuciones.add(m.combos.ejecucion[c]);
      if (m.reintento[c]) { repetidas.add(u + "#" + m.combos.ejecucion[c]); r.tokens_reintentos += tokens; }
    });
    unidades.forEach(function (f) {
      if (!f.conocido) return;
      r.evaluadas++;
      r.tokens += f.tokens;
      if (f.exito) r.exitos++;
    });
    r.por_exito = r.exitos ? r.tokens / r.exitos : null;
    r.reintentos = repetidas.size;
    r.ejecuciones = ejecuciones.size;
    return r;
  }

  function porPerfil(m, grupos) {
    var perfiles = new Map();
    grupos.forEach(function (g) {
      var c = m.cubo.c[g], a = m.combos.agente[c], v = m.combos.version_perfil[c];
      if (!a) return;
      if (!perfiles.has(a + "|" + v)) perfiles.set(a + "|" + v, { a: a, v: v, grupos: [] });
      perfiles.get(a + "|" + v).grupos.push(g);
    });
    return Array.from(perfiles.values()).map(function (p) {
      var e = exito(m, p.grupos);
      return { agente: m.dims.agente[p.a], version: m.dims.version_perfil[p.v], tokens: totales(m, p.grupos).total, ejecuciones: e.ejecuciones,
               evaluadas: e.evaluadas, exitos: e.exitos, por_exito: e.por_exito, reintentos: e.reintentos };
    }).sort(function (x, y) { return x.agente < y.agente ? -1 : x.agente > y.agente ? 1 : (x.version || "") < (y.version || "") ? -1 : 1; });
  }

  // Filas completas y exactas para CSV y JSON. Un contador que la fuente no informó queda null.
  function exportar(m, grupos) {
    return grupos.map(function (g) {
      var c = m.cubo.c[g], nulos = m.combos.nulos[c], f = { inicio_utc: new Date((m.cubo.t0 + m.cubo.t[g]) * m.cubo.paso * 1000).toISOString().slice(0, 16) + "Z" };
      function valor(corta) { return nulos & BIT[corta] ? null : m.cubo[corta][g]; }
      f.expediente = m.dims.expediente[m.combos.expediente[c]];
      f.tarea = m.tareaCruda[m.tareaDe[c]];
      ["actividad", "modelo", "agente", "version_perfil", "sesion", "ejecucion", "resultado", "fuente"].forEach(function (d) { f[d] = m.dims[d][m.combos[d][c]]; });
      f.observaciones = m.cubo.n[g];
      f.entrada_no_cacheada = valor("i");
      f.cache_lectura = valor("l");
      f.cache_creacion = valor("k");
      f.salida = valor("o");
      f.razonamiento_incluido_en_salida = valor("r");
      f.sin_desglose = m.cubo.x[g];
      f.total = nulos & BIT.total ? null : sumar(m, vacio(), g).total;
      return f;
    });
  }

  function csv(filas) {
    if (!filas.length) return "";
    var columnas = Object.keys(filas[0]);
    function celda(v) {
      if (v === null || v === undefined) return "";
      if (typeof v === "number") return String(v);
      var t = /^[=+\-@\t\r]/.test(v) ? "'" + v : v; // evita que una planilla lo ejecute como fórmula
      return /[",\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }
    return [columnas.join(",")].concat(filas.map(function (f) {
      return columnas.map(function (c) { return celda(f[c]); }).join(",");
    })).join("\r\n") + "\r\n";
  }

  return { DIMENSIONES: DIMENSIONES, preparar: preparar, indice: indice, pasa: pasa, filtrar: filtrar, totales: totales, dia: dia, porDia: porDia,
           porDimension: porDimension, exito: exito, porPerfil: porPerfil, exportar: exportar, csv: csv };
})();
