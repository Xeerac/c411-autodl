// c411-autodl : page Statistiques. Graphiques en SVG construits par le script ; données insérées comme texte.
(() => {
  const $ = (id) => document.getElementById(id);
  if (!$("stats-totaux")) return;
  const SVG = "http://www.w3.org/2000/svg";
  const W = 640, H = 200, PAD = { l: 52, r: 14, t: 14, b: 26 };

  const el = (tag, props = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (v == null) return;
      if (k === "text") node.textContent = v; else if (k === "class") node.className = v; else node.setAttribute(k, v);
    });
    children.forEach((c) => c && node.append(c));
    return node;
  };
  const svgEl = (tag, attrs = {}) => {
    const node = document.createElementNS(SVG, tag);
    Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
    return node;
  };
  const human = (n) => n >= 1024 ** 4 ? `${(n / 1024 ** 4).toFixed(2)} To` : n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(1)} Go` : `${(n / 1024 ** 2).toFixed(0)} Mo`;
  const chip = (t) => el("span", { class: "chip", "data-type": t, text: t });

  function monthChart(months) {
    const box = $("chart-mois");
    if (!months.length || months.every((m) => !m.envoye)) {
      box.replaceChildren(el("div", { class: "empty" }, [el("strong", { text: "Les mois se remplissent au fil des relevés" }),
        el("span", { text: "Chaque relevé quotidien ajoute la journée au mois en cours." })]));
      return;
    }
    const max = Math.max(...months.map((m) => m.envoye), 1);
    const slot = (W - PAD.l - PAD.r) / months.length, bw = Math.min(46, slot * 0.6);
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart-svg" });
    for (let i = 0; i <= 3; i++) {
      const y = PAD.t + (H - PAD.t - PAD.b) * (i / 3);
      svg.append(svgEl("line", { x1: PAD.l, x2: W - PAD.r, y1: y, y2: y, class: "grid-line" }));
      const t = svgEl("text", { x: PAD.l - 8, y: y + 4, class: "axis-label", "text-anchor": "end" });
      t.textContent = human(max - max * (i / 3));
      svg.append(t);
    }
    months.forEach((m, i) => {
      const h = (H - PAD.t - PAD.b) * (m.envoye / max);
      const x = PAD.l + slot * i + (slot - bw) / 2;
      const bar = svgEl("rect", { x, y: H - PAD.b - h, width: bw, height: Math.max(h, 1.5), rx: 3,
                                  class: "chart-bar" + (i === months.length - 1 ? " is-last" : "") });
      const title = svgEl("title");
      title.textContent = `${m.libelle} : ${m.envoye_txt} envoyés, ${m.recu_txt} reçus, ratio ${m.ratio.toFixed(2)} (${m.jours} relevé(s))`;
      bar.append(title);
      svg.append(bar);
      const label = svgEl("text", { x: x + bw / 2, y: H - 6, class: "axis-label", "text-anchor": "middle" });
      label.textContent = m.libelle;
      svg.append(label);
    });
    box.replaceChildren(svg);
  }

  // Un type par ligne (barre colorée), un mois par colonne : lisible même dans un panneau étroit
  function addsTable(rows) {
    const table = $("table-ajouts-mois");
    const months = rows.slice(-4);  // les 4 derniers mois
    const totals = {};
    months.forEach((m) => Object.entries(m.types).forEach(([t, n]) => { totals[t] = (totals[t] || 0) + n; }));
    const types = Object.keys(totals).sort((a, b) => totals[b] - totals[a]);
    const best = Math.max(...Object.values(totals), 1);
    table.tHead.replaceChildren(el("tr", {}, [el("th", { text: "Type" }),
      ...months.map((m) => el("th", { class: "num", text: m.libelle }))]));
    const body = types.map((t) => {
      const fill = el("span", { class: "bar-fill" });
      requestAnimationFrame(() => { fill.style.transform = `scaleX(${Math.max(totals[t] / best, 0.02)})`; });
      return el("tr", { "data-type": t }, [
        el("td", { class: "cell-type" }, [el("span", { class: "type-label", text: t }), el("div", { class: "bar" }, [fill])]),
        ...months.map((m) => el("td", { class: "num", text: m.types[t] ? String(m.types[t]) : "–" })),
      ]);
    });
    body.push(el("tr", { class: "row-total" }, [el("td", { text: "Total" }),
      ...months.map((m) => el("td", { class: "num" }, [el("strong", { text: String(m.total) })]))]));
    table.tBodies[0].replaceChildren(...body);
  }

  function render(d) {
    $("t-envoye").textContent = d.totaux.envoye_txt;
    $("t-envoye-sub").textContent = `${d.totaux.presents} torrents en seed · ${d.totaux.taille_txt}`;
    $("t-rendement").textContent = `×${d.totaux.rendement.toFixed(2)}`;
    $("t-ajoutes").textContent = String(d.totaux.ajoutes);
    $("t-ajoutes-sub").textContent = `dont ${d.totaux.presents} encore dans qBittorrent`;
    monthChart(d.mois);
    $("table-mois-detail").tBodies[0].replaceChildren(...d.mois.slice(-4).reverse().map((m) => el("tr", {}, [
      el("td", { text: m.libelle }),
      el("td", { class: "num" }, [el("strong", { text: m.envoye_txt })]),
      el("td", { class: "num", text: m.recu_txt }),
      el("td", { class: "num", text: m.jours > 1 ? human(m.envoye / Math.max(m.jours - 1, 1)) : "–" }),
      el("td", { class: "num", text: m.ratio.toFixed(2) }),
    ])));
    addsTable(d.ajouts_par_mois);
    $("table-cats").tBodies[0].replaceChildren(...d.categories.map((c) => el("tr", {}, [
      el("td", {}, [chip(c.type), c.depuis ? el("span", { class: "cat-since", text: `depuis le ${c.depuis.split("-").reverse().join("/")}` }) : null]),
      el("td", { class: "num", text: String(c.torrents) }), el("td", { class: "num", text: c.taille_txt }),
      el("td", { class: "num", text: c.envoye_txt }), el("td", { class: "num", text: c.moyenne_txt }),
      el("td", { class: "num" }, [el("strong", { class: c.rendement >= 1 ? "sim-ok" : "add-ko", text: `×${c.rendement.toFixed(2)}` })]),
      el("td", { class: "num", text: String(c.sans_envoi) }),
    ])));
    $("table-top").tBodies[0].replaceChildren(...d.top.map((t, i) => el("tr", {}, [
      el("td", { class: "num", text: String(i + 1) }),
      el("td", { class: "cell-nom" }, [el("span", { text: t.nom, title: t.nom })]),
      el("td", {}, [chip(t.type)]), el("td", { class: "num", text: t.taille_txt }),
      el("td", { class: "num" }, [el("strong", { text: t.envoye_txt })]),
      el("td", { class: "num", text: `×${t.rendement}` }), el("td", { class: "num", text: `${t.jours} j` }),
    ])));
    $("stats-maj").textContent = `mis à jour à ${new Date(d.genere_le * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
  }

  async function load() {
    try {
      const r = await fetch("/api/statistiques", { credentials: "same-origin" });
      if (r.status === 401) { location.href = "/connexion"; return; }
      const d = await r.json();
      if (d.erreur) { $("stats-maj").textContent = d.erreur; return; }
      render(d);
    } catch (_) {
      $("stats-maj").textContent = "Impossible de lire les statistiques pour l'instant.";
    }
  }
  load();
  setInterval(load, 5 * 60 * 1000);
})();
