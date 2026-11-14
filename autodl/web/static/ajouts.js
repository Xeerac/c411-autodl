// c411-autodl : page « Ajouts » (recherche, filtres, tri). Données insérées comme texte, jamais comme HTML.
(() => {
  const $ = (id) => document.getElementById(id);
  const table = $("liste-ajouts");
  if (!table) return;
  const PAGE = 50;
  let rows = [];
  let shown = PAGE;

  const el = (tag, props = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (v == null) return;
      if (k === "text") node.textContent = v; else if (k === "class") node.className = v; else node.setAttribute(k, v);
    });
    children.forEach((c) => c && node.append(c));
    return node;
  };
  const HR = { quitte: ["quitte", "is-good"], seed: ["H&R en cours", ""], telechargement: ["téléchargement", ""],
               risque: ["H&R à risque", "is-bad"] };

  function filtered() {
    const q = $("f-recherche").value.trim().toLowerCase();
    const type = $("f-type").value;
    const etat = $("f-etat").value;
    let out = rows.filter((r) => (!q || r.titre.toLowerCase().includes(q)) && (!type || r.type === type));
    if (etat === "seed") out = out.filter((r) => r.present);
    if (etat === "absent") out = out.filter((r) => !r.present);
    if (etat === "hr") out = out.filter((r) => r.hitrun && r.hitrun !== "quitte");
    if (etat === "risque") out = out.filter((r) => r.hitrun === "risque");
    if (etat === "zero") out = out.filter((r) => r.present && !r.envoye);
    const tri = $("f-tri").value;
    const by = {
      date: (a, b) => b.ajoute_le.localeCompare(a.ajoute_le),
      rendement: (a, b) => (b.rendement ?? -1) - (a.rendement ?? -1),
      envoye: (a, b) => b.envoye - a.envoye,
      taille: (a, b) => b.taille - a.taille,
      titre: (a, b) => a.titre.localeCompare(b.titre, "fr"),
    }[tri];
    return out.sort(by);
  }

  function render() {
    const list = filtered();
    const body = table.tBodies[0];
    if (!list.length) {
      body.replaceChildren(el("tr", {}, [el("td", { colspan: "7", class: "muted", text: rows.length ? "Aucun torrent ne correspond à ces filtres." : "Aucun ajout pour l'instant." })]));
    } else {
      body.replaceChildren(...list.slice(0, shown).map((r) => {
        const hr = HR[r.hitrun];
        const tr = el("tr", { class: (r.present ? "is-clickable" : "is-absent"), tabindex: r.present ? "0" : null,
                              title: r.present ? "Voir le détail" : null }, [
          el("td", { class: "title-cell" }, [
            el("a", { href: r.lien, target: "_blank", rel: "noopener noreferrer", text: r.titre, title: r.titre }),
            el("span", { class: "muted small", text: r.ajoute_le + (r.categorie ? ` · ${r.categorie}` : "") }),
          ]),
          el("td", {}, [el("span", { class: "chip", "data-type": r.type, text: r.type })]),
          el("td", { class: "num", text: r.taille_txt }),
          el("td", { class: "num" }, [document.createTextNode(r.envoye_txt),
            r.rendement ? el("span", { class: "yield" + (r.rendement >= 1 ? " is-good" : ""), text: ` ×${r.rendement}` }) : null]),
          el("td", { class: "num", text: r.ratio == null ? "–" : r.ratio.toFixed(2) }),
          el("td", { class: "num", text: r.seed_h == null ? "–" : r.seed_h >= 48 ? `${Math.round(r.seed_h / 24)} j` : `${Math.round(r.seed_h)} h` }),
          el("td", { class: "cell-state small" }, [document.createTextNode(r.etat),
            hr && r.hitrun !== "quitte" ? el("span", { class: `hr-tag ${hr[1]}`, text: hr[0] }) : null]),
        ]);
        if (r.present) {
          tr.addEventListener("click", (ev) => { if (!ev.target.closest("a")) openDetail(r); });
          tr.addEventListener("keydown", (ev) => { if (ev.key === "Enter") openDetail(r); });
        }
        return tr;
      }));
    }
    $("ajouts-compte").textContent = `${Math.min(shown, list.length)} affiché(s) sur ${list.length}` +
      (list.length !== rows.length ? ` (${rows.length} au total)` : "");
    $("ajouts-plus").hidden = shown >= list.length;
  }

  async function load() {
    try {
      const r = await fetch("/api/ajouts", { credentials: "same-origin" });
      if (r.status === 401) { location.href = "/connexion"; return; }
      const data = await r.json();
      if (data.erreur) { $("ajouts-maj").textContent = data.erreur; return; }
      rows = data.ajouts;
      const types = [...new Set(rows.map((x) => x.type))].sort();
      const select = $("f-type");
      const current = select.value;
      select.replaceChildren(el("option", { value: "", text: "Tous les types" }),
        ...types.map((t) => el("option", { value: t, text: `${t} (${rows.filter((x) => x.type === t).length})` })));
      select.value = current;
      const present = rows.filter((x) => x.present);
      $("ajouts-resume").textContent = `${rows.length} torrents ajoutés par le programme, dont ${present.length} encore dans qBittorrent.`;
      $("ajouts-maj").textContent = `mis à jour à ${new Date(data.genere_le * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
      render();
    } catch (_) {
      $("ajouts-maj").textContent = "Impossible de lire les ajouts pour l'instant.";
    }
  }


  // ------------------------------------------------------------------ détail d'un torrent
  const csrf = document.querySelector('meta[name="csrf"]')?.content || "";
  const dialog = $("detail");
  const human = (n) => n == null ? "–" : n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(2)} Go` : `${(n / 1024 ** 2).toFixed(1)} Mo`;
  const date = (ts) => ts > 0 ? new Date(ts * 1000).toLocaleString("fr-FR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
  const TRACKER = { 0: "désactivé", 1: "pas encore contacté", 2: "fonctionne", 3: "mise à jour…", 4: "erreur" };

  const fact = (label, value) => el("div", { class: "drawer-fact" }, [el("dt", { text: label }), el("dd", { text: value })]);

  async function action(row, name, text, button) {
    if (button.dataset.armed !== "1") {  // premier clic : on demande confirmation
      button.dataset.armed = "1";
      button.dataset.label = button.textContent;
      button.textContent = text;
      button.classList.add("is-armed");
      setTimeout(() => { if (button.isConnected && button.dataset.armed === "1") { button.dataset.armed = ""; button.textContent = button.dataset.label; button.classList.remove("is-armed"); } }, 5000);
      return;
    }
    button.disabled = true;
    let data;
    try {
      const r = await fetch(`/api/torrent/${row.hash}/${name}`, { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": csrf } });
      data = await r.json();
    } catch (_) { data = { ok: false, message: "Impossible de joindre l'interface." }; }
    $("detail-actions").replaceChildren(el("span", { class: data.ok ? "add-ok" : "add-ko", text: data.message || data.erreur || "?" }));
    if (data.ok) setTimeout(load, 1500);
  }

  async function openDetail(row) {
    $("detail-titre").textContent = row.titre;
    $("detail-corps").replaceChildren(el("p", { class: "muted", text: "Lecture de qBittorrent…" }));
    $("detail-actions").replaceChildren();
    if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
    let d;
    try {
      const r = await fetch(`/api/torrent/${row.hash}`, { credentials: "same-origin" });
      d = await r.json();
    } catch (_) { d = { ok: false, message: "Impossible de joindre l'interface." }; }
    if (!d.ok) { $("detail-corps").replaceChildren(el("p", { class: "add-ko", text: d.message || d.erreur })); return; }
    const hr = d.hitrun;
    $("detail-corps").replaceChildren(
      el("dl", { class: "drawer-facts" }, [
        fact("État", d.etat), fact("Catégorie", d.categorie || "–"), fact("Taille", human(d.taille)),
        fact("Envoyé", `${human(d.envoye)} (ratio ${d.ratio.toFixed(2)})`), fact("Reçu", human(d.recu)),
        fact("Seeders / leechers", `${d.seeders ?? "?"} / ${d.leechers ?? "?"} (${d.connectes} connecté(s))`),
        fact("Temps de seed", `${d.seed_h} h`), fact("Hit & Run", hr.detail),
        fact("Ajouté le", date(d.ajoute_le)), fact("Dernière activité", date(d.derniere_activite)),
      ]),
      el("h3", { class: "drawer-sub", text: "Trackers" }),
      el("ul", { class: "drawer-trackers" }, d.trackers.map((t) => el("li", { class: t.statut === 2 ? "is-ok" : t.statut === 4 ? "is-ko" : "" }, [
        el("strong", { text: t.url.replace(/^https?:\/\//, "").split("/")[0] }),
        el("span", { text: ` · ${TRACKER[t.statut] || t.statut}${t.message ? ` (${t.message})` : ""}` }),
      ]))),
      el("p", {}, [el("a", { href: row.lien, target: "_blank", rel: "noopener noreferrer", text: "Voir la page sur c411" })]),
    );
    const buttons = [];
    if (d.en_pause) {
      const b = el("button", { class: "btn btn-sm btn-primary", type: "button", text: "Relancer" });
      b.addEventListener("click", () => action(row, "relancer", "Confirmer : relancer", b));
      buttons.push(b);
    }
    const keep = el("button", { class: "btn btn-sm", type: "button", text: "Retirer (garder les fichiers)" });
    keep.addEventListener("click", () => action(row, "retirer", "Confirmer : retirer", keep));
    const files = el("button", { class: "btn btn-sm btn-danger", type: "button", text: "Retirer + supprimer les fichiers" });
    files.addEventListener("click", () => action(row, "retirer_fichiers", "Confirmer : supprimer", files));
    buttons.push(keep, files);
    if (hr.etat !== "quitte") buttons.push(el("span", { class: "add-ko small", text: "Attention : pas encore quitte (Hit & Run)." }));
    $("detail-actions").replaceChildren(...buttons);
  }
  $("detail-fermer").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (ev) => { if (ev.target === dialog) dialog.close(); });

  // Lien direct vers un filtre, par exemple /ajouts?etat=hr depuis le tableau de bord
  const wanted = new URLSearchParams(location.search).get("etat");
  if (wanted && [...$("f-etat").options].some((o) => o.value === wanted)) $("f-etat").value = wanted;

  ["f-type", "f-etat", "f-tri"].forEach((id) => $(id).addEventListener("change", () => { shown = PAGE; render(); }));
  $("f-recherche").addEventListener("input", () => { shown = PAGE; render(); });
  $("ajouts-plus").addEventListener("click", () => { shown += PAGE; render(); });

  load();
  setInterval(load, 60000);
})();
