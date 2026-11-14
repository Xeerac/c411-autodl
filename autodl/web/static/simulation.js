// c411-autodl : simulateur de filtres (« Voir l'effet »). Données insérées comme texte, jamais comme HTML.
(() => {
  const form = document.getElementById("config-form");
  const button = document.getElementById("simuler");
  const box = document.getElementById("simulation");
  if (!form || !button || !box) return;
  const csrf = document.querySelector('meta[name="csrf"]')?.content || "";

  const el = (tag, props = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (v == null) return;
      if (k === "text") node.textContent = v; else if (k === "class") node.className = v; else node.setAttribute(k, v);
    });
    children.forEach((c) => c && node.append(c));
    return node;
  };
  const size = (n) => n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(2)} Go` : `${(n / 1024 ** 2).toFixed(0)} Mo`;

  function render(data) {
    if (!data.ok) {
      box.replaceChildren(el("p", { class: "field-error", text: data.message || data.erreur || "Simulation impossible." }));
      return;
    }
    const head = el("div", { class: "simulation-head" }, [
      el("div", {}, [
        el("strong", { text: "Effet de ces réglages" }),
        el("div", { class: "muted", text: `Sur les ${data.vus} derniers torrents de c411 (${data.pages} page(s)). Ratio, budget du jour et espace disque non simulés.` }),
      ]),
      el("span", { class: "simulation-total", text: `${data.acceptes} accepté(s)` }),
    ]);
    const rows = data.categories.map((c) => el("tr", {}, [
      el("td", {}, [el("span", { class: "chip", "data-type": c.type, text: c.type }), el("span", { class: "muted small", text: ` ${c.categorie}` })]),
      el("td", { class: "num", text: String(c.vus) }),
      el("td", { class: "num" }, [el("span", { class: c.acceptes ? "sim-ok" : "sim-zero", text: String(c.acceptes) }),
        c.favoris ? el("span", { class: "muted small", text: ` dont ${c.favoris} ⭐` }) : null]),
      el("td", {}, [
        el("div", { class: "sim-reasons" }, c.refus.slice(0, 4).map((r) => el("span", { class: "sim-reason", text: `${r.nombre} ${r.raison}` }))),
        c.exemples.length ? el("ul", { class: "sim-examples" }, c.exemples.map((x) =>
          el("li", { title: x.titre, text: `+ ${x.favori ? "⭐ " : ""}${x.titre} · ${size(x.taille)} · ${x.seeders} S / ${x.leechers < 0 ? "?" : x.leechers} L` }))) : null,
      ]),
    ]));
    const table = el("table", { class: "table sim-table" }, [
      el("thead", {}, [el("tr", {}, [el("th", { text: "Catégorie" }), el("th", { class: "num", text: "Vus" }),
        el("th", { class: "num", text: "Acceptés" }), el("th", { text: "Refusés (raisons) et exemples acceptés" })])]),
      el("tbody", {}, rows),
    ]);
    box.replaceChildren(head, el("div", { class: "table-wrap" }, [table]));
  }

  button.addEventListener("click", async () => {
    const values = {};
    new FormData(form).forEach((v, k) => { if (k !== "csrf") values[k] = String(v); });
    box.hidden = false;
    box.replaceChildren(el("p", { class: "muted", text: "Lecture des derniers torrents de c411…" }));
    button.classList.add("is-busy");
    button.disabled = true;
    try {
      const r = await fetch("/api/simulation", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ groupe: form.dataset.groupe, valeurs: values }),
      });
      if (r.status === 401) { location.href = "/connexion"; return; }
      render(await r.json());
    } catch (_) {
      render({ ok: false, message: "Impossible de joindre l'interface, réessaie." });
    } finally {
      button.classList.remove("is-busy");
      button.disabled = false;
    }
  });
})();
