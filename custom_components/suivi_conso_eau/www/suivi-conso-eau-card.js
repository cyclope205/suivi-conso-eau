/* Carte Lovelace "Suivi Conso Eau" : volume, coût et prix au m³ de l'eau, à partir des
 * factures saisies dans l'intégration du même nom. Servie automatiquement par l'intégration.
 *
 * Utilisation :
 *   type: custom:suivi-conso-eau-card
 *
 * Options (toutes facultatives, tout est affiché par défaut) :
 *   title: "Eau"
 *   entity_volume / entity_cost (capteurs surveillés, par défaut sensor.volume_cumule et sensor.cout_ttc_cumule ; la carte se rafraîchit aussi par évènement)
 *   show_stats / show_comparison / show_monthly_chart / show_progress_chart / show_invoices
 *   ai_entity: "ai_task.xxx" (entité Tâche IA qui lit les photos ; sinon celle par défaut de Home Assistant)
 */
(function () {
  "use strict";

  var STYLE = [
    ":host { display: block; --eau-blue: #42a5f5; }",
    "ha-card { padding: 18px 18px 14px; border-radius: 18px; overflow: hidden; position: relative; }",
    ".header { font-size: 1.15em; font-weight: 700; margin-bottom: 14px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }",
    ".header-title { display: flex; align-items: center; gap: 8px; }",
    ".header-title ha-icon { color: var(--eau-blue); }",
    ".pill { font-size: 0.68em; font-weight: 600; opacity: 0.85; background: var(--secondary-background-color, rgba(127,127,127,0.15)); padding: 4px 10px; border-radius: 999px; }",
    ".hero { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; padding: 14px; border-radius: 14px; background: linear-gradient(135deg, rgba(66,165,245,0.16), rgba(66,165,245,0.04)); border: 1px solid rgba(66,165,245,0.25); }",
    ".hero-icon { flex: 0 0 auto; width: 52px; height: 52px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: rgba(66,165,245,0.22); }",
    ".hero-icon ha-icon { color: var(--eau-blue); --mdc-icon-size: 28px; }",
    ".hero-text { flex: 1; min-width: 0; }",
    ".big { font-size: 1.9em; font-weight: 700; line-height: 1.1; }",
    ".big-sub { font-size: 0.82em; opacity: 0.7; margin-top: 2px; }",
    ".stats { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 16px; }",
    ".stat { display: flex; align-items: center; gap: 10px; background: var(--secondary-background-color, rgba(127,127,127,0.1)); border-radius: 12px; padding: 10px 12px; }",
    ".stat-icon { flex: 0 0 auto; width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; }",
    ".stat-icon ha-icon { --mdc-icon-size: 18px; }",
    ".stat-text { min-width: 0; }",
    ".stat-label { font-size: 0.68em; opacity: 0.75; text-transform: uppercase; letter-spacing: 0.02em; }",
    ".stat-value { font-size: 1.05em; font-weight: 700; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }",
    ".stat:last-child:nth-child(odd) { grid-column: 1 / -1; }",
    ".tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }",
    ".tab { font-size: 0.72em; font-weight: 600; border: none; cursor: pointer; font-family: inherit; color: inherit; padding: 5px 12px; border-radius: 999px; background: var(--secondary-background-color, rgba(127,127,127,0.15)); opacity: 0.8; }",
    ".tab.active { background: rgba(66,165,245,0.28); opacity: 1; }",
    ".chart-section { margin-top: 14px; }",
    ".chart-title { display: flex; align-items: center; gap: 6px; font-weight: 700; opacity: 0.85; margin-bottom: 10px; font-size: 0.78em; text-transform: uppercase; letter-spacing: 0.03em; }",
    ".chart-title ha-icon { --mdc-icon-size: 15px; color: var(--eau-blue); }",
    ".chart { display: flex; align-items: flex-end; gap: 4px; height: 110px; padding: 0 2px 8px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.2)); }",
    ".chart-col { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; gap: 4px; min-width: 0; }",
    ".chart-val { font-size: 0.62em; opacity: 0.8; white-space: nowrap; }",
    ".chart-bar-wrap { flex: 1; display: flex; align-items: flex-end; width: 100%; justify-content: center; }",
    ".chart-bar { width: 55%; min-width: 6px; border-radius: 6px 6px 2px 2px; background: linear-gradient(180deg, rgb(66,165,245), rgba(66,165,245,0.55)); }",
    ".chart-bar.cost { background: linear-gradient(180deg, rgb(255,167,38), rgba(255,167,38,0.55)); }",
    ".chart-bar.est { opacity: 0.55; }",
    ".chart-label { font-size: 0.62em; opacity: 0.65; white-space: nowrap; }",
    ".svg-wrap { height: 110px; }",
    ".svg-wrap svg { width: 100%; height: 100%; overflow: visible; }",
    ".note { opacity: 0.6; font-style: italic; font-size: 0.78em; padding: 12px 0; text-align: center; }",
    ".table { width: 100%; border-collapse: collapse; font-size: 0.82em; }",
    ".table th { text-align: left; font-size: 0.78em; text-transform: uppercase; letter-spacing: 0.03em; opacity: 0.6; padding: 4px 6px; }",
    ".table td { padding: 7px 6px; border-top: 1px solid var(--divider-color, rgba(127,127,127,0.2)); }",
    ".table td.num, .table th.num { text-align: right; white-space: nowrap; }",
    ".chip { display: inline-block; font-size: 0.78em; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: rgba(66,165,245,0.18); color: rgb(66,165,245); }",
    ".chip.acompte, .chip.estime { background: rgba(255,143,0,0.18); color: rgb(255,143,0); }",
    ".chip.regularisation { background: rgba(46,173,85,0.18); color: rgb(46,173,85); }",
    ".replaced { opacity: 0.45; text-decoration: line-through; }",
    ".warn { color: #f85149; font-weight: 600; }",
    ".header-right { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 8px 22px; margin-left: auto; }",
    ".season { font-size: 0.68em; font-weight: 600; opacity: 0.95; background: var(--secondary-background-color, rgba(127,127,127,0.15)); color: inherit; padding: 4px 10px; border-radius: 999px; border: none; cursor: pointer; font-family: inherit; }",
    ".season option { color: initial; }",
    ".season-note { font-size: 0.72em; opacity: 0.7; text-align: right; margin: -8px 0 12px; }",
    ".comparison { display: flex; align-items: center; gap: 12px; margin: -4px 0 16px; padding: 10px 12px; border-radius: 12px; background: var(--secondary-background-color, rgba(127,127,127,0.1)); }",
    ".comparison-icon { flex: 0 0 auto; width: 30px; height: 30px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: rgba(66,165,245,0.18); }",
    ".comparison-icon ha-icon { --mdc-icon-size: 16px; color: rgb(66,165,245); }",
    ".comparison-text { flex: 1; min-width: 0; }",
    ".comparison-main { font-size: 0.88em; font-weight: 700; }",
    ".comparison-sub { font-size: 0.72em; opacity: 0.7; margin-top: 1px; }",
    ".comparison-badge { flex: 0 0 auto; font-size: 0.85em; font-weight: 700; padding: 4px 10px; border-radius: 999px; background: var(--divider-color, rgba(127,127,127,0.2)); }",
    ".comparison-badge.up { background: rgba(239, 83, 80, 0.18); color: rgb(239, 83, 80); }",
    ".comparison-badge.down { background: rgba(102, 187, 106, 0.18); color: rgb(102, 187, 106); }",
    ".comparison-euro { font-size: 0.72em; opacity: 0.8; margin-top: 2px; font-weight: 600; }",
    ".comparison-euro.up { color: rgb(239, 83, 80); }",
    ".comparison-euro.down { color: rgb(102, 187, 106); }",
    ".chart-legend { display: flex; align-items: center; justify-content: center; gap: 16px; margin-top: 8px; font-size: 0.72em; }",
    ".chart-legend-item { display: inline-flex; align-items: center; gap: 6px; border: none; background: none; cursor: pointer; padding: 3px 8px; border-radius: 999px; color: inherit; font-family: inherit; font-size: 1em; opacity: 0.9; }",
    ".chart-legend-item.inactive { opacity: 0.3; }",
    ".chart-legend-dot { width: 9px; height: 9px; border-radius: 2px; background: rgb(66,165,245); }",
    ".chart-legend-dot.cost { border-radius: 50%; background: rgb(102, 187, 106); }",
    ".split { display: flex; height: 12px; border-radius: 6px; overflow: hidden; margin: 2px 0 10px; }",
    ".split > div { height: 100%; }",
    ".dot { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; }",
    ".table tr.total td { font-weight: 700; }",
    ".table td.sub { padding-left: 22px; opacity: 0.7; font-size: 0.92em; }",
    ".icon-btn { background: none; border: none; color: inherit; opacity: 0.65; cursor: pointer; padding: 4px; display: inline-flex; align-items: center; }",
    ".icon-btn:hover { opacity: 1; }",
    ".icon-btn.labeled { gap: 6px; font: inherit; font-size: 0.72em; font-weight: 600; }",
    ".icon-btn.danger:hover { color: rgb(239, 83, 80); }",
    ".icon-btn ha-icon { --mdc-icon-size: 20px; }",
    ".inv-row { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-top: 1px solid var(--divider-color, rgba(127,127,127,0.2)); font-size: 0.82em; }",
    ".inv-main { flex: 1; min-width: 0; }",
    ".inv-sub { opacity: 0.65; font-size: 0.9em; }",
    ".overlay { position: fixed; inset: 0; z-index: 9; background: rgba(0,0,0,0.55); display: flex; align-items: center; justify-content: center; padding: 12px; }",
    ".dialog { background: var(--card-background-color, #fff); color: var(--primary-text-color, inherit); border-radius: 16px; padding: 16px; width: min(560px, 100%); max-height: 92vh; overflow: auto; box-sizing: border-box; }",
    ".dialog h3 { margin: 0 0 10px; font-size: 1.05em; }",
    ".dialog select { width: 100%; box-sizing: border-box; font-size: 1em; padding: 10px; border-radius: 8px; margin: 8px 0; background: var(--secondary-background-color, rgba(127,127,127,0.1)); color: inherit; border: 1px solid var(--divider-color, rgba(127,127,127,0.3)); }",
    ".dialog textarea { width: 100%; box-sizing: border-box; min-height: 160px; font-family: monospace; font-size: 0.72em; border-radius: 8px; padding: 8px; background: var(--secondary-background-color, rgba(127,127,127,0.1)); color: inherit; border: 1px solid var(--divider-color, rgba(127,127,127,0.3)); }",
    ".dialog img { max-width: 100%; max-height: 78vh; display: block; margin: 0 auto; border-radius: 8px; }",
    ".btn { font-family: inherit; font-size: 0.85em; font-weight: 600; border: none; cursor: pointer; padding: 8px 14px; border-radius: 999px; background: var(--secondary-background-color, rgba(127,127,127,0.18)); color: inherit; }",
    ".btn.primary { background: rgb(66,165,245); color: #fff; }",
    ".btn[disabled] { opacity: 0.4; cursor: default; }",
    ".btn-row { display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; margin-top: 12px; }",
    ".msg { font-size: 0.82em; margin: 8px 0; }",
    ".msg.err { color: #f85149; }",
    ".msg.ok { color: rgb(102,187,106); }",
    ".filebtn { display: inline-block; font-size: 0.9em; font-weight: 600; cursor: pointer; padding: 10px 16px; border-radius: 12px; background: var(--secondary-background-color, rgba(127,127,127,0.18)); color: inherit; }",
    ".filebtn input { display: none; }",
    ".choices { display: flex; flex-direction: column; gap: 8px; margin: 10px 0 4px; }",
    ".choice { display: flex; align-items: center; gap: 12px; text-align: left; font-family: inherit; font-size: 0.9em; font-weight: 600; border: none; cursor: pointer; padding: 12px 14px; border-radius: 12px; background: var(--secondary-background-color, rgba(127,127,127,0.18)); color: inherit; }",
    ".choice ha-icon { --mdc-icon-size: 24px; color: rgb(66,165,245); }",
    ".choice small { display: block; font-weight: 400; opacity: 0.7; font-size: 0.85em; }"
  ].join("\n");

  var MONTHS = ["Jan", "Fév", "Mar", "Avr", "Mai", "Jun", "Jul", "Aoû", "Sep", "Oct", "Nov", "Déc"];
  var DEFAULTS = {
    title: "Eau",
    entity_volume: "sensor.volume_cumule", entity_cost: "sensor.cout_ttc_cumule",
    show_comparison: true, show_stats: true, show_monthly_chart: true, show_progress_chart: true, show_invoices: true
  };
  var PHOTO_API = "/api/suivi_conso_eau/photo";

  function esc(value) {
    var d = document.createElement("div");
    d.textContent = value === null || value === undefined ? "" : String(value);
    return d.innerHTML;
  }
  function fmt(value, decimals) {
    if (value === null || value === undefined || isNaN(value)) return "--";
    return Number(value).toLocaleString("fr-FR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  }
  function frDate(iso) {
    var p = String(iso).split("-");
    return p[2] + "/" + p[1] + "/" + p[0];
  }
  function stat(iconName, rgb, label, value) {
    return '<div class="stat"><div class="stat-icon" style="background: rgba(' + rgb + ', 0.18)">' +
      '<ha-icon icon="' + iconName + '" style="color: rgb(' + rgb + ')"></ha-icon></div>' +
      '<div class="stat-text"><div class="stat-label">' + esc(label) + '</div><div class="stat-value">' + value + "</div></div></div>";
  }
  function section(iconName, title, inner) {
    return '<div class="chart-section"><div class="chart-title"><ha-icon icon="' + iconName + '"></ha-icon>' + esc(title) + "</div>" + inner + "</div>";
  }

  // Évolution mensuelle de l'année choisie : barres = volume (m³), courbe = coût TTC (€).
  function monthlyChart(monthly, year, show) {
    var vols = [], costs = [];
    for (var m = 1; m <= 12; m++) {
      var key = year + "-" + (m < 10 ? "0" + m : m);
      var row = monthly.filter(function (x) { return x.mois === key; })[0];
      vols.push(row ? row.volume : 0);
      costs.push(row ? row.ttc : 0);
    }
    var maxV = Math.max.apply(null, vols), maxC = Math.max.apply(null, costs);
    if (maxV <= 0 && maxC <= 0) return '<div class="note">Aucune facture ne couvre cette année.</div>';
    var w = 300, h = 120, top = 22, bottom = 14, step = w / 12;
    var plotH = h - top - bottom;
    var svg = '<svg viewBox="0 0 ' + w + " " + h + '">';
    var pts = [];
    for (var i = 0; i < 12; i++) {
      var cx = step * i + step / 2;
      if (show.vol && maxV > 0 && vols[i] > 0) {
        var bh = Math.max(2, (vols[i] / maxV) * plotH);
        svg += '<rect x="' + (cx - step * 0.28).toFixed(1) + '" y="' + (h - bottom - bh).toFixed(1) + '" width="' + (step * 0.56).toFixed(1) +
          '" height="' + bh.toFixed(1) + '" rx="3" fill="rgb(66,165,245)" opacity="0.85"><title>' + MONTHS[i] + " : " + fmt(vols[i], 1) + " m³</title></rect>";
        // Volume écrit dans la barre (en blanc) pour ne pas chevaucher le coût affiché sur la courbe ; au-dessus si la barre est trop basse.
        var inside = bh >= 16;
        svg += '<text x="' + cx.toFixed(1) + '" y="' + (inside ? h - bottom - bh + 13 : h - bottom - bh - 3).toFixed(1) + '" font-size="7.5" text-anchor="middle" fill="' + (inside ? "#fff" : "currentColor") + '" opacity="' + (inside ? "0.95" : "0.75") + '">' + fmt(vols[i], 0) + " m³</text>";
      }
      if (maxC > 0) pts.push([cx, h - bottom - (costs[i] / maxC) * plotH, costs[i], i]);
      svg += '<text x="' + cx.toFixed(1) + '" y="' + (h - 3) + '" font-size="7.5" text-anchor="middle" fill="currentColor" opacity="0.65">' + MONTHS[i] + "</text>";
    }
    if (show.cost && pts.length) {
      var d = pts.map(function (p, k) { return (k ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" ");
      svg += '<path d="' + d + '" fill="none" stroke="rgb(102,187,106)" stroke-width="2"/>';
      pts.forEach(function (p) {
        if (p[2] > 0) {
          svg += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="2.5" fill="rgb(102,187,106)"><title>' + MONTHS[p[3]] + " : " + fmt(p[2], 2) + " €</title></circle>";
          svg += '<text x="' + p[0].toFixed(1) + '" y="' + (p[1] - 5).toFixed(1) + '" font-size="7.5" font-weight="700" text-anchor="middle" fill="rgb(102,187,106)">' + fmt(p[2], 0) + " €</text>";
        }
      });
    }
    svg += "</svg>";
    return '<div class="svg-wrap" style="height: auto">' + svg + "</div>" +
      '<div class="chart-legend"><button type="button" data-toggle="vol" class="chart-legend-item' + (show.vol ? "" : " inactive") + '"><span class="chart-legend-dot"></span>Volume (m³)</button>' +
      '<button type="button" data-toggle="cost" class="chart-legend-item' + (show.cost ? "" : " inactive") + '"><span class="chart-legend-dot cost"></span>Coût TTC (€)</button></div>';
  }

  var SERIES = [
    { key: "prix", label: "Prix TTC au m³", rgb: "102, 187, 106", unit: " €/m³", get: function (a) { return a.prix_m3; } },
    { key: "abo", label: "Abonnement", rgb: "171, 71, 188", unit: " € TTC", get: function (a) { return (a.composantes || {}).fixe_ttc; } },
    { key: "assain", label: "Assainissement", rgb: "38, 166, 154", unit: " € TTC", get: function (a) { return (a.composantes || {}).assainissement_ttc; } },
    { key: "red", label: "Redevances", rgb: "255, 167, 38", unit: " € TTC", get: function (a) { return (a.composantes || {}).organismes_publics_ttc; } },
    { key: "cout", label: "Coût total", rgb: "66, 165, 245", unit: " € TTC", get: function (a) { return a.ttc; } }
  ];

  // Évolution par année : un onglet par série (prix au m³, abonnement, assainissement, redevances, coût total), une courbe par onglet.
  function progressChart(annual, selected, tab) {
    var rows = annual.slice().sort(function (a, b) { return a.annee - b.annee; });
    if (rows.length < 2) return '<div class="note">Au moins deux années sont nécessaires.</div>';
    var sr = SERIES.filter(function (x) { return x.key === tab; })[0] || SERIES[0];
    var tabs = '<div class="tabs">' + SERIES.map(function (x) {
      return '<button type="button" data-tab="' + x.key + '" class="tab' + (x.key === sr.key ? " active" : "") + '">' + esc(x.label) + "</button>";
    }).join("") + "</div>";
    var vals = rows.map(function (a) { var v = sr.get(a); return v === null || v === undefined ? null : Number(v); });
    var real = vals.filter(function (v) { return v !== null; });
    if (!real.length) return tabs + '<div class="note">Aucune donnée.</div>';
    var w = 320, h = 160, left = 30, top = 26, bot = 124;
    var lo = Math.min.apply(null, real), hi = Math.max.apply(null, real), span = hi - lo || 1;
    var step = (w - 2 * left) / (rows.length - 1);
    var path = "", marks = "";
    rows.forEach(function (a, i) {
      var v = vals[i];
      var x = left + step * i;
      if (v !== null) {
        var y = bot - ((v - lo) / span) * (bot - top);
        path += (path ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1) + " ";
        marks += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + (a.annee === selected ? 4 : 3) + '" fill="' + (a.complet ? "rgb(" + sr.rgb + ")" : "#1c1c1c") +
          '" stroke="rgb(' + sr.rgb + ')" stroke-width="1.6"><title>' + a.annee + " · " + fmt(v, 2) + sr.unit + (a.complet ? "" : " (année partielle)") + "</title></circle>" +
          '<text x="' + x.toFixed(1) + '" y="' + (y - 8).toFixed(1) + '" font-size="8.5" text-anchor="middle" fill="rgb(' + sr.rgb + ')">' + fmt(v, 2) + " €</text>";
      }
      marks += '<text x="' + x.toFixed(1) + '" y="' + (h - 6) + '" font-size="8.5" text-anchor="middle" fill="currentColor" opacity="' + (a.annee === selected ? 1 : 0.65) + '"' +
        (a.annee === selected ? ' font-weight="700"' : "") + ">" + a.annee + (a.complet ? "" : "*") + "</text>";
    });
    var svg = '<svg viewBox="0 0 ' + w + " " + h + '"><path d="' + path + '" fill="none" stroke="rgb(' + sr.rgb + ')" stroke-width="2"/>' + marks + "</svg>";
    var note = sr.key === "prix" ? "* année partielle (point creux)." : "Montants en € TTC sur l'année. * année partielle (point creux) : montant sur la période couverte.";
    return tabs + '<div class="svg-wrap" style="height: auto">' + svg + '</div><div class="season-note" style="margin: 6px 0 0">' + note + "</div>";
  }

  function invoicesOfYear(d, year) {
    return d.factures.filter(function (f) { return Number(f.fin.slice(0, 4)) === year; });
  }

  function invoiceList(d, year) {
    var rows = invoicesOfYear(d, year);
    if (!rows.length) return '<div class="note">Aucune facture ne se termine en ' + year + ".</div>";
    return rows.map(function (f) {
      var flags = (f.remplacee_par ? " · remplacée par " + esc(f.remplacee_par) : "") + (f.anomalies ? ' · <span class="warn">à vérifier</span>' : "");
      var eye = f.image
        ? '<button type="button" class="icon-btn" data-view="' + esc(f.image) + '" data-verso="' + esc(f.image_verso || "") + '" title="Afficher la facture (recto et verso)"><ha-icon icon="mdi:file-image-outline"></ha-icon></button>'
        : f.photo ? "" // photo réservée aux administrateurs : pas de bouton, son affichage serait refusé
        : '<span class="inv-sub" title="Aucune photo enregistrée pour cette facture">sans photo</span>';
      return '<div class="inv-row"><div class="inv-main"><div>' + esc(f.numero) + ' <span class="chip ' + esc(f.type) + '">' + esc(f.type) + "</span></div>" +
        '<div class="inv-sub">' + frDate(f.debut) + " → " + frDate(f.fin) + " · " + fmt(f.volume, 1) + " m³ · " + fmt(f.ttc, 2) + " € TTC" + (f.date_paiement ? " · à payer avant le " + frDate(f.date_paiement) : "") + flags + "</div></div>" + eye + "</div>";
    }).join("");
  }

  // Détail du chiffre de l'année : quelle part de chaque facture est comptée dans cette année (au prorata des jours).
  function repartition(cur) {
    var rows = cur.repartition || [];
    if (!rows.some(function (r) { return r.par_lignes || r.jours_annee < r.jours_facture; })) return "";
    var h = '<div class="inv-sub" style="margin-top:10px"><b>Comment est calculé ' + fmt(cur.ttc, 2) + " € en " + cur.annee + "</b> : chaque facture est répartie au prorata des jours (sans compter deux fois le jour du relevé), ou selon les dates de chaque ligne quand la facture les indique.</div>";
    rows.forEach(function (r) {
      h += '<div class="inv-row"><div class="inv-main"><div>' + esc(r.numero) + '</div><div class="inv-sub">' + frDate(r.debut) + " → " + frDate(r.fin) + " · " +
        (r.par_lignes ? "selon les dates de chaque ligne" : r.jours_annee + " jour(s) sur " + r.jours_facture) + " en " + cur.annee + " · " + fmt(r.ttc_annee, 2) + " € sur " + fmt(r.ttc_facture, 2) + " € TTC</div></div></div>";
    });
    return h;
  }

  function previewHtml(p) {
    var h = "";
    (p.corrections || []).forEach(function (e) { h += '<div class="msg">Corrigé automatiquement : ' + esc(e) + "</div>"; });
    (p.erreurs || []).forEach(function (e) { h += '<div class="msg err">' + esc(e) + "</div>"; });
    (p.factures || []).forEach(function (f) {
      h += '<div class="msg"><b>' + esc(f.numero) + "</b> · " + esc(f.type) + " · " + frDate(f.debut) + " → " + frDate(f.fin) + " · " + fmt(f.volume, 1) + " m³<br>" +
        "TTC recalculé : " + fmt(f.ttc_calcule, 2) + " € · imprimé : " + (f.ttc_imprime === null ? "--" : fmt(f.ttc_imprime, 2) + " €") + " · " + f.lignes.length + " ligne(s)</div>";
      (f.incoherences || []).forEach(function (e) { h += '<div class="msg err">' + esc(e) + "</div>"; });
    });
    var n = (p.factures || []).length, comp = p.a_completer || [];
    var dup = (p.doublons || []).filter(function (x) { return comp.indexOf(x.numero) < 0; });
    if (comp.length && p.ok) h += '<div class="msg">' + comp.length + (comp.length > 1 ? " factures déjà enregistrées recevront leur date de paiement : " : " facture déjà enregistrée recevra sa date de paiement : ") + esc(comp.join(", ")) + ".</div>";
    if (dup.length && p.ok) {
      h += '<div class="msg">' + dup.length + (dup.length > 1 ? " factures déjà enregistrées, ignorées : " : " facture déjà enregistrée, ignorée : ") + esc(dup.map(function (d) { return d.numero; }).join(", ")) + ".</div>";
    }
    if (p.ok && n === 0 && comp.length) h += '<div class="msg ok">Vous pouvez compléter ces factures.</div>';
    else if (p.ok && n === 0) h += '<div class="msg err">Aucune nouvelle facture à enregistrer.</div>';
    else if (p.ok && n === 1 && dup.length) h += '<div class="msg ok">1 nouvelle facture cohérente : vous pouvez l\'enregistrer.</div>';
    else if (p.ok && n === 1) h += '<div class="msg ok">Contrôle cohérent : vous pouvez enregistrer.</div>';
    else if (p.ok && n > 1) h += '<div class="msg ok">' + n + " factures cohérentes : vous pouvez toutes les enregistrer.</div>";
    return h;
  }

  function comparison(cur, prev) {
    if (!prev) {
      return '<div class="comparison"><div class="comparison-icon"><ha-icon icon="mdi:swap-horizontal"></ha-icon></div><div class="comparison-text">' +
        '<div class="comparison-main">Comparaison avec ' + (cur.annee - 1) + '</div><div class="comparison-sub">Aucune facture ne couvre l\'année précédente.</div></div></div>';
    }
    var dv = cur.volume - prev.volume, dc = cur.ttc - prev.ttc;
    var pct = prev.volume > 0 ? (dv / prev.volume) * 100 : null;
    var cls = dv > 0 ? "up" : dv < 0 ? "down" : "";
    var cclass = dc > 0 ? "up" : dc < 0 ? "down" : "";
    var partial = !cur.complet || !prev.complet;
    return '<div class="comparison"><div class="comparison-icon"><ha-icon icon="mdi:swap-horizontal"></ha-icon></div><div class="comparison-text">' +
      '<div class="comparison-main">' + fmt(cur.volume, 1) + " m³ contre " + fmt(prev.volume, 1) + " m³ en " + prev.annee + "</div>" +
      '<div class="comparison-sub">' + (partial ? "Au moins une des deux années n'est pas couverte en entier." : "Années complètes.") + "</div>" +
      '<div class="comparison-euro ' + cclass + '">' + (dc > 0 ? "+" : "") + fmt(dc, 2) + " € TTC</div></div>" +
      '<div class="comparison-badge ' + cls + '">' + (pct === null ? "--" : (pct > 0 ? "+" : "") + fmt(pct, 0) + " %") + "</div></div>";
  }

  class SuiviConsoEauCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.shadowRoot.innerHTML = '<div id="main"></div><div id="dlg"></div>';
      this._config = DEFAULTS;
      this._data = null;
      this._signature = null;
      this._loading = false;
      this._year = null;
      this._show = { vol: true, cost: true };
      this._tab = "prix";
    }

    setConfig(config) {
      this._config = Object.assign({}, DEFAULTS, config || {});
      this._render();
    }

    getCardSize() { return 8; }

    static getStubConfig() { return {}; }

    set hass(hass) {
      this._hass = hass;
      var s = hass.states[this._config.entity_volume];
      var c = hass.states[this._config.entity_cost];
      var signature = (s ? s.state : "") + "|" + (c ? c.state : "");
      if (signature !== this._signature) {
        this._signature = signature;
        this._load();
      }
      this._subscribe();
    }

    // Rafraîchissement indépendant du nom des capteurs : le serveur émet un évènement après chaque ajout ou suppression.
    _subscribe() {
      var self = this;
      if (this._unsub || this._subscribing || !this._hass || !this._hass.connection || !this._hass.connection.subscribeEvents) return;
      // Home Assistant refuse cet abonnement aux non-administrateurs : ils sont rafraîchis par les deux capteurs suivis dans set hass.
      if (!this._hass.user || !this._hass.user.is_admin) return;
      this._subscribing = true;
      this._hass.connection.subscribeEvents(function () { self._load(); }, "suivi_conso_eau_updated").then(function (unsub) {
        self._subscribing = false;
        if (self.isConnected) self._unsub = unsub; else unsub();
      }).catch(function () { self._subscribing = false; });
    }

    connectedCallback() { if (this._hass) this._subscribe(); }

    disconnectedCallback() {
      if (this._unsub) { try { this._unsub(); } catch { /* connexion déjà fermée */ } this._unsub = null; }
    }

    _load() {
      var self = this;
      if (!this._hass) return;
      if (this._loading) { this._pending = true; return; }  // une mise à jour arrive pendant un chargement : on recharge ensuite
      this._loading = true;
      this._hass.connection.sendMessagePromise({ type: "suivi_conso_eau/summary" }).then(function (data) {
        self._data = data;
        self._error = null;
        var years = data.annuel.map(function (a) { return a.annee; });
        if (years.length && years.indexOf(self._year) === -1) self._year = Math.max.apply(null, years);
      }).catch(function (err) {
        self._error = (err && err.message) || "Erreur de chargement";
      }).then(function () {
        self._loading = false;
        self._render();
        if (self._pending) { self._pending = false; self._load(); }
      });
    }

    _closeDialog() { this.shadowRoot.getElementById("dlg").innerHTML = ""; this._add = null; }

    _reload() { this._loading = false; this._load(); }

    // Affiche les photos d'origine (recto puis verso) : les adresses fournies par Home Assistant sont signées et de courte durée.
    _openView(mediaIds) {
      var self = this, dlg = this.shadowRoot.getElementById("dlg");
      var ids = mediaIds.filter(function (m) { return m; });
      dlg.innerHTML = '<div class="overlay"><div class="dialog"><h3>Facture d\'origine</h3><div id="vimg"></div><div class="btn-row"><button type="button" class="btn" id="vclose">Fermer</button></div></div></div>';
      dlg.querySelector("#vclose").addEventListener("click", function () { self._closeDialog(); });
      ids.forEach(function (id, k) {
        var wrap = document.createElement("div");
        wrap.innerHTML = '<div class="msg">' + (k === 0 ? "Recto" : "Verso") + ' : chargement…</div>';
        dlg.querySelector("#vimg").appendChild(wrap);
        var fail = function (why) { wrap.innerHTML = '<div class="msg err">' + (k === 0 ? "Recto" : "Verso") + " : " + esc(why) + "</div>"; };
        // Les photos sont privées : lecture par une vue réservée aux administrateurs, avec le jeton de la session.
        var name = String(id).split("/").pop();
        self._hass.fetchWithAuth(PHOTO_API + "/" + encodeURIComponent(name)).then(function (resp) {
          if (resp.status !== 200) throw new Error("code " + resp.status);
          return resp.blob();
        }).then(function (blob) {
          var img = document.createElement("img");
          var url = URL.createObjectURL(blob);
          img.addEventListener("load", function () { URL.revokeObjectURL(url); });
          img.alt = k === 0 ? "Recto de la facture" : "Verso de la facture";
          img.addEventListener("load", function () { var m = wrap.querySelector(".msg"); if (m) m.textContent = k === 0 ? "Recto" : "Verso"; });
          img.addEventListener("error", function () { fail("photo introuvable ou illisible."); });
          wrap.appendChild(img);
          img.src = url;
        }).catch(function (err) { fail("photo introuvable (" + ((err && err.message) || "erreur") + ")."); });
      });
    }

    _deleteYear(year) {
      var self = this;
      if (!year || !this._data) return;
      var list = invoicesOfYear(this._data, year);
      if (!list.length) { alert("Aucune facture ne se termine en " + year + " : rien à supprimer."); return; }
      var msg = "Supprimer définitivement l'année " + year + " ?\n\nFactures supprimées (" + list.length + ") : " + list.map(function (f) { return f.numero; }).join(", ") +
        "\nLes photos de ces factures seront aussi supprimées.\nCette action est irréversible.";
      var spill = list.filter(function (f) { return Number(f.debut.slice(0, 4)) < year; });
      if (spill.length) msg += "\n\nAttention : " + spill.map(function (f) { return f.numero; }).join(", ") + " couvre aussi " + (year - 1) + " ; cette partie disparaît aussi de " + (year - 1) + ".";
      if (!window.confirm(msg)) return;
      this._hass.callWS({ type: "suivi_conso_eau/delete_year", annee: year }).then(function () {
        self._year = null;
        self._reload();
      }).catch(function (err) {
        alert("Impossible de supprimer cette année : " + ((err && err.message) || String(err)));
      });
    }

    // Export : toutes les factures, ou celles dont la période se termine l'année choisie. CSV seul, ou ZIP avec les photos (administrateur).
    _openExport() {
      var self = this, d = this._data, dlg = this.shadowRoot.getElementById("dlg");
      if (!d || !d.factures.length) return;
      var admin = !!(this._hass && this._hass.user && this._hass.user.is_admin);
      var years = d.annuel.map(function (a) { return a.annee; }).sort(function (a, b) { return b - a; }).filter(function (y) { return invoicesOfYear(d, y).length; });
      var opts = '<option value="all">Toutes les années (' + d.factures.length + " factures)</option>" + years.map(function (y) {
        return '<option value="' + y + '">' + y + " (" + invoicesOfYear(d, y).length + " facture(s))</option>";
      }).join("");
      var download = function (blob, name) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url; a.download = name;
        document.body.appendChild(a); a.click(); document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      };
      var show = function (msg, err, keep) {
        dlg.innerHTML = '<div class="overlay"><div class="dialog"><h3>Exporter</h3>' +
          '<div class="msg">Fichier CSV réimportable tel quel. Pour une année : les factures dont la période se termine cette année-là.</div>' +
          '<select id="xyear" aria-label="Année à exporter">' + opts + "</select>" +
          (admin ? '<label class="msg"><input type="checkbox" id="xzip"' + (keep ? " checked" : "") + "> Inclure les photos (fichier ZIP : factures.csv + dossier photos)</label>" : "") +
          (msg ? '<div class="msg' + (err ? " err" : "") + '">' + esc(msg) + "</div>" : "") +
          '<div class="btn-row"><button type="button" class="btn" id="xcancel">' + (msg && !err ? "Fermer" : "Annuler") + '</button><button type="button" class="btn primary" id="xgo">Exporter</button></div></div></div>';
        dlg.querySelector("#xcancel").addEventListener("click", function () { dlg.innerHTML = ""; });
        dlg.querySelector("#xgo").addEventListener("click", function () {
          var v = dlg.querySelector("#xyear").value;
          var box = dlg.querySelector("#xzip");
          var zip = !!(box && box.checked);
          var tag = v === "all" ? "toutes_les_annees" : v;
          if (zip) {
            self._hass.fetchWithAuth("/api/suivi_conso_eau/export" + (v === "all" ? "" : "?annee=" + v)).then(function (resp) {
              if (resp.status !== 200) throw new Error("Export refusé (code " + resp.status + ").");
              var lost = Number(resp.headers.get("X-Photos-Introuvables") || 0);
              return resp.blob().then(function (blob) {
                download(blob, "suivi_conso_eau_" + tag + ".zip");
                if (lost) show("Fichier téléchargé, mais " + lost + " photo(s) introuvable(s) : elles ne sont pas dans le ZIP.", false, true);
                else dlg.innerHTML = "";
              });
            }).catch(function (err) { show((err && err.message) || String(err), true, true); });
            return;
          }
          var req = { type: "suivi_conso_eau/export_csv" };
          if (v !== "all") req.annee = Number(v);
          self._hass.callWS(req).then(function (r) {
            download(new Blob(["﻿" + r.csv], { type: "text/csv;charset=utf-8;" }), r.nom);
            dlg.innerHTML = "";
          }).catch(function (err) { show((err && err.message) || String(err), true, false); });
        });
      };
      show("", false, false);
    }

    _openAdd() {
      this._add = { mode: null, recto: null, verso: null, mediaRecto: null, mediaVerso: null, csv: "", preview: null, msg: "", err: false, busy: false };
      this._renderAdd();
    }

    _renderAdd() {
      var self = this, a = this._add, dlg = this.shadowRoot.getElementById("dlg");
      if (!a) return;
      var csvMode = a.mode === "csv";
      var sent = csvMode || (a.mediaRecto && a.mediaVerso);
      var nb = a.preview ? a.preview.factures.length : 0;
      var nc = a.preview ? (a.preview.a_completer || []).length : 0;
      var canSave = sent && a.preview && a.preview.ok && (csvMode ? nb >= 1 || nc >= 1 : nb === 1) && !a.busy;
      var pick = function (id, label, file) {
        var head = '<div class="msg"><b>' + label + "</b> " + (file ? "✓ " + esc(file.name) : "(obligatoire)") + "</div>";
        var input = '<input type="file" id="' + id + '" accept="image/*"' + (a.busy ? " disabled" : "") + ">";
        // Bouton propre à la carte (le champ natif reste caché) : iOS propose lui-même photothèque, appareil photo ou fichier.
        return head + '<label class="filebtn">' + (file ? "Changer la photo" : "Choisir la photo") + input + "</label>";
      };
      var body;
      if (!a.mode) {
        body = '<div class="msg">Comment voulez-vous ajouter la facture ?</div><div class="choices">' +
          '<button type="button" class="choice" data-mode="file"><ha-icon icon="mdi:image-multiple-outline"></ha-icon><span>Choisir les photos de la facture<small>Recto puis verso, lus par l\'IA (photothèque, appareil photo ou fichier ; pas de PDF)</small></span></button>' +
          '<button type="button" class="choice" data-mode="csv"><ha-icon icon="mdi:file-delimited-outline"></ha-icon><span>Saisir ou coller un CSV<small>Sans photo, vous écrivez les lignes vous-même</small></span></button></div>';
      } else {
        body = (sent ? "" : '<div class="msg">' + "Choisissez l'image du <b>recto</b>, puis celle du <b>verso</b>" +
            ' de la facture (les deux sont obligatoires). Elles sont envoyées à l\'entité Tâche IA de Home Assistant pour être lues ; vous vérifiez le résultat avant tout enregistrement.</div>' +
            pick("frecto", "1. Recto", a.recto) + pick("fverso", "2. Verso", a.verso)) +
          (a.msg ? '<div class="msg' + (a.err ? " err" : "") + '">' + esc(a.msg) + "</div>" : "") +
          (csvMode ? '<div class="msg">Choisissez un fichier .csv contenant une ou plusieurs factures.</div><input type="file" id="fcsv" accept=".csv,text/csv,text/plain"' + (a.busy ? " disabled" : "") + ">" + (a.preview ? previewHtml(a.preview) : "") :
            sent ? (a.busy && !a.csv ? "" : '<div class="msg">Texte lu (modifiable, une ligne par ligne de facture) :</div>') + '<textarea id="csv" spellcheck="false">' + esc(a.csv) + "</textarea>" + (a.preview ? previewHtml(a.preview) : "") : "");
      }
      // Doublon (ajout par photo) : rien à enregistrer. « J'ai compris » ferme la fenêtre, « Annuler » revient au choix.
      var dup = !csvMode && sent && a.preview && (a.preview.doublons || []).length > 0;
      var buttons = '<button type="button" class="btn" id="acancel">Annuler</button>';
      if (a.mode && !a.mediaRecto && !a.busy) buttons = '<button type="button" class="btn" id="aback">Retour</button>' + buttons;
      if (dup) buttons += "<button type=\"button\" class=\"btn primary\" id=\"aok\">J'ai compris</button>";
      else if (sent) buttons += '<button type="button" class="btn primary" id="asave"' + (canSave ? "" : " disabled") + ">" + (nb > 1 ? "Tout enregistrer (" + nb + ")" : nb === 0 && nc ? "Compléter (" + nc + ")" : "Enregistrer") + "</button>";
      else if (a.mode) buttons += '<button type="button" class="btn primary" id="asend"' + (a.recto && a.verso && !a.busy ? "" : " disabled") + ">Envoyer et lire</button>";
      dlg.innerHTML = '<div class="overlay"><div class="dialog"><h3>Ajouter une facture</h3>' + body + '<div class="btn-row">' + buttons + "</div></div></div>";
      Array.prototype.forEach.call(dlg.querySelectorAll("[data-mode]"), function (b) {
        b.addEventListener("click", function () { self._setAdd({ mode: b.getAttribute("data-mode") }); });
      });
      var fr = dlg.querySelector("#frecto"), fv = dlg.querySelector("#fverso");
      if (fr) fr.addEventListener("change", function () { if (fr.files && fr.files[0]) self._setAdd({ recto: fr.files[0] }); });
      if (fv) fv.addEventListener("change", function () { if (fv.files && fv.files[0]) self._setAdd({ verso: fv.files[0] }); });
      dlg.querySelector("#acancel").addEventListener("click", function () { if (dup) self._backFromDuplicate(); else self._cancelAdd(); });
      var ok = dlg.querySelector("#aok");
      if (ok) ok.addEventListener("click", function () { self._cancelAdd(); });
      var back = dlg.querySelector("#aback");
      if (back) back.addEventListener("click", function () { self._backToChoice(); });
      var snd = dlg.querySelector("#asend"), sav = dlg.querySelector("#asave");
      // Le texte modifiable est mémorisé à chaque frappe : un rafraîchissement de la fenêtre ne doit jamais écraser le texte lu par l'IA.
      var csvBox = dlg.querySelector("#csv");
      if (csvBox) {
        csvBox.addEventListener("input", function () { a.csv = csvBox.value; });
        // Plus de bouton « Vérifier » : le texte modifié est contrôlé dès qu'on quitte la zone de saisie.
        csvBox.addEventListener("change", function () { a.csv = csvBox.value; self._check(); });
      }
      var fc = dlg.querySelector("#fcsv");
      if (fc) fc.addEventListener("change", function () {
        var f = fc.files && fc.files[0];
        if (!f) return;
        self._setAdd({ preview: null, csv: "", msg: "Lecture du fichier…", err: false });
        var rd = new FileReader();
        rd.onload = function () { self._setAdd({ csv: String(rd.result || ""), preview: null, msg: "", err: false }); self._check(); };
        rd.onerror = function () { self._setAdd({ err: true, msg: "Lecture du fichier impossible." }); };
        rd.readAsText(f, "utf-8");
      });
      if (snd) snd.addEventListener("click", function () { self._send(); });
      if (sav) sav.addEventListener("click", function () { self._save(); });
    }

    // Retour au choix : tout ce qui concernait l'essai précédent (texte lu, aperçu, fichiers) est oublié.
    _backToChoice() {
      this._setAdd({ mode: null, recto: null, verso: null, mediaRecto: null, mediaVerso: null, csv: "", preview: null, msg: "", err: false });
    }

    // Retour depuis un doublon : les photos envoyées pour cet essai sont supprimées, puis retour au choix.
    _backFromDuplicate() {
      var self = this;
      this._removeUploaded().then(function () { self._backToChoice(); });
    }

    _setAdd(patch) { Object.assign(this._add, patch); this._renderAdd(); }

    _uploadOne(file, side) {
      var ext = { "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/heic": ".heic", "image/heif": ".heif" }[file.type] || ".jpg";
      var now = new Date(), pad = function (n) { return (n < 10 ? "0" : "") + n; };
      var name = "facture-" + now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate()) + "-" + pad(now.getHours()) + pad(now.getMinutes()) + pad(now.getSeconds()) + "-" + side + ext;
      var fd = new FormData();
      fd.append("file", file, name);
      return this._hass.fetchWithAuth(PHOTO_API, { method: "POST", body: fd }).then(function (resp) {
        if (resp.status !== 200) throw new Error("Envoi refusé (code " + resp.status + "). Seul un compte administrateur peut envoyer une photo ; formats acceptés : images.");
        return resp.json();
      }).then(function (r) { return r.media_content_id; });
    }

    // Envoie le recto puis le verso dans le dossier privé de l'intégration, puis fait lire les deux photos par l'IA.
    _send() {
      var self = this, a = this._add;
      this._setAdd({ busy: true, msg: "Envoi des photos…", err: false });
      this._uploadOne(a.recto, "recto").then(function (id) {
        a.mediaRecto = id;
        return self._uploadOne(a.verso, "verso");
      }).then(function (id) {
        a.mediaVerso = id;
        self._setAdd({ msg: "Photos enregistrées. Lecture par l'IA en cours (quelques secondes)…", err: false });
        return self._hass.callWS({ type: "suivi_conso_eau/read_invoice", media_content_id: a.mediaRecto, media_content_id_verso: a.mediaVerso, entity_id: self._config.ai_entity || undefined });
      }).then(function (r) {
        self._setAdd({ busy: false, csv: r.csv, preview: r.apercu, msg: "", err: false });
      }).catch(function (err) {
        var m = (err && err.message) || String(err);
        if (a.mediaRecto && a.mediaVerso) self._setAdd({ busy: false, err: true, msg: "Lecture par l'IA impossible : " + m + " Vous pouvez saisir les lignes à la main ou annuler." });
        else {
          // Envoi incomplet : on retire ce qui a été déposé pour pouvoir recommencer proprement.
          self._removeUploaded().then(function () { a.mediaRecto = a.mediaVerso = null; self._setAdd({ busy: false, err: true, msg: m }); });
        }
      });
    }

    _removeUploaded() {
      var a = this._add, hass = this._hass;
      if (!a) return Promise.resolve();
      return Promise.all([a.mediaRecto, a.mediaVerso].filter(function (m) { return m; }).map(function (m) {
        return hass.callWS({ type: "suivi_conso_eau/remove_photo", media_content_id: m }).catch(function () {});
      }));
    }

    _check() {
      var self = this, a = this._add;
      var ta = this.shadowRoot.querySelector("#csv");
      if (ta) a.csv = ta.value;
      var sent = a.csv;
      this._hass.callWS({ type: "suivi_conso_eau/preview", csv: sent, ignorer_doublons: a.mode === "csv" }).then(function (r) {
        if (self._add !== a || a.csv !== sent) return; // réponse périmée : un autre fichier a été choisi entre-temps
        self._setAdd({ preview: r, msg: "", err: false });
      }).catch(function (err) { self._setAdd({ err: true, msg: (err && err.message) || String(err) }); });
    }

    _save() {
      var self = this, a = this._add;
      var ta = this.shadowRoot.querySelector("#csv");
      if (ta) a.csv = ta.value;
      this._setAdd({ busy: true, msg: "Enregistrement…", err: false });
      var req = { type: "suivi_conso_eau/save_invoice", csv: a.csv };
      if (a.mediaRecto && a.mediaVerso) { req.media_content_id = a.mediaRecto; req.media_content_id_verso = a.mediaVerso; }
      this._hass.callWS(req).then(function () {
        self._closeDialog();
        self._reload();
      }).catch(function (err) { self._setAdd({ busy: false, err: true, msg: (err && err.message) || String(err) }); });
    }

    // Annulation : les photos envoyées pour cet essai sont supprimées, rien n'est enregistré.
    _cancelAdd() {
      var self = this;
      this._removeUploaded().then(function () { self._closeDialog(); });
    }

    _render() {
      var self = this;
      var cfg = this._config;
      var d = this._data;
      var html = '<style>' + STYLE + '</style><ha-card><div class="header"><div class="header-title"><ha-icon icon="mdi:water"></ha-icon>' + esc(cfg.title) + "</div>";
      var cur = null;
      var canEdit = !!(this._hass && this._hass.user && this._hass.user.is_admin);
      var right = canEdit ? '<button type="button" class="icon-btn labeled" data-act="add" title="Importer une facture"><ha-icon icon="mdi:file-plus-outline"></ha-icon><span>Importer</span></button>' : "";
      if (d && d.factures.length) right += '<button type="button" class="icon-btn labeled" data-act="export" title="Exporter en CSV"><ha-icon icon="mdi:file-export-outline"></ha-icon><span>Exporter</span></button>';
      if (d && d.annuel.length) {
        var years = d.annuel.map(function (a) { return a.annee; }).sort(function (a, b) { return b - a; });
        cur = d.annuel.filter(function (a) { return a.annee === self._year; })[0] || d.annuel[d.annuel.length - 1];
        right += '<select class="season" aria-label="Année affichée">' + years.map(function (y) {
          return '<option value="' + y + '"' + (y === cur.annee ? " selected" : "") + ">" + y + "</option>";
        }).join("") + "</select>";
        if (canEdit) right += '<button type="button" class="icon-btn danger" data-act="delete-year" title="Supprimer l\'année affichée (factures et photos)"><ha-icon icon="mdi:trash-can-outline"></ha-icon></button>';
      }
      html += '<div class="header-right">' + right + "</div></div>";
      if (this._error) {
        html += '<div class="note">' + esc(this._error) + "</div>";
      } else if (!d) {
        html += '<div class="note">Chargement…</div>';
      } else if (!d.factures.length || !cur) {
        html += '<div class="note">Aucune facture. Utilisez le bouton « + » (photo) ou l\'action suivi_conso_eau.import_csv.</div>';
      } else {
        var days = (cur.annee % 4 === 0 && cur.annee % 100 !== 0) || cur.annee % 400 === 0 ? 366 : 365;
        if (!cur.complet) {
          html += '<div class="season-note">Année couverte sur ' + cur.jours + " jours sur " + days + " par les factures saisies</div>";
        }
        html += '<div class="hero"><div class="hero-icon"><ha-icon icon="mdi:water"></ha-icon></div><div class="hero-text"><div class="big">' +
          fmt(cur.ttc, 2) + ' € TTC</div><div class="big-sub">' + fmt(cur.volume, 1) + " m³ en " + cur.annee + " · " + (cur.prix_m3 === null ? "--" : fmt(cur.prix_m3, 2)) + " €/m³</div></div></div>";
        if (cfg.show_comparison) {
          var prev = d.annuel.filter(function (a) { return a.annee === cur.annee - 1; })[0];
          html += comparison(cur, prev);
        }
        if (cfg.show_stats) {
          var c = cur.composantes || {};
          html += '<div class="stats">' +
            stat("mdi:water-outline", "66, 165, 245", "Eau potable TTC", fmt(c.eau_potable_ttc, 2) + " €") +
            stat("mdi:calendar-sync", "171, 71, 188", "Abonnement TTC", fmt(c.fixe_ttc, 2) + " €") +
            stat("mdi:pipe", "38, 166, 154", "Assainissement TTC", fmt(c.assainissement_ttc, 2) + " €") +
            stat("mdi:bank", "255, 167, 38", "Redevances TTC", fmt(c.organismes_publics_ttc, 2) + " €") +
            stat("mdi:percent", "158, 158, 158", "dont TVA", fmt(c.tva, 2) + " €") +
            stat("mdi:calendar-month", "66, 165, 245", "Coût moyen par mois", (cur.jours > 0 ? fmt(cur.ttc / (cur.jours / 30.4375), 2) : "--") + " €") +
            stat("mdi:cash-check", "102, 187, 106", "Payé en " + cur.annee + " (date limite de paiement)", fmt((((d.paye_par_annee || []).filter(function (e) { return e.annee === cur.annee; })[0]) || { ttc: 0 }).ttc, 2) + " €") + "</div>";
        }
        if (cfg.show_monthly_chart) html += section("mdi:chart-bar", "Consommation mensuelle en " + cur.annee, monthlyChart(d.mensuel, cur.annee, this._show));
        if (cfg.show_progress_chart) html += section("mdi:chart-line", "Évolution par année", progressChart(d.annuel, cur.annee, this._tab));
        if (cfg.show_invoices) html += section("mdi:file-document-multiple-outline", "Factures de " + cur.annee, invoiceList(d, cur.annee) + repartition(cur));
      }
      this.shadowRoot.getElementById("main").innerHTML = html + "</ha-card>";
      var sel = this.shadowRoot.querySelector("select.season");
      if (sel) sel.addEventListener("change", function () { self._year = Number(sel.value); self._render(); });
      Array.prototype.forEach.call(this.shadowRoot.querySelectorAll("[data-tab]"), function (btn) {
        btn.addEventListener("click", function () { self._tab = btn.getAttribute("data-tab"); self._render(); });
      });
      Array.prototype.forEach.call(this.shadowRoot.querySelectorAll("[data-view]"), function (btn) {
        btn.addEventListener("click", function () { self._openView([btn.getAttribute("data-view"), btn.getAttribute("data-verso")]); });
      });
      Array.prototype.forEach.call(this.shadowRoot.querySelectorAll("[data-act]"), function (btn) {
        btn.addEventListener("click", function () {
          var act = btn.getAttribute("data-act");
          if (act === "add") self._openAdd();
          else if (act === "export") self._openExport();
          else self._deleteYear(cur ? cur.annee : null);
        });
      });
      Array.prototype.forEach.call(this.shadowRoot.querySelectorAll("[data-toggle]"), function (btn) {
        btn.addEventListener("click", function () {
          var key = btn.getAttribute("data-toggle");
          var other = key === "vol" ? "cost" : "vol";
          // Garde toujours au moins une série visible.
          if (self._show[key] && !self._show[other]) return;
          self._show[key] = !self._show[key];
          self._render();
        });
      });
    }
  }

  if (!customElements.get("suivi-conso-eau-card")) {
    customElements.define("suivi-conso-eau-card", SuiviConsoEauCard);
  }
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "suivi-conso-eau-card",
    name: "Suivi Conso Eau",
    description: "Volume, coût et prix au m³ de l'eau par année, à partir des factures."
  });
})();
