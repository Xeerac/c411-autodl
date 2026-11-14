// c411-autodl : centre des alertes. Données insérées comme texte, jamais comme HTML.
(() => {
  const list = document.getElementById("evenements");
  if (!list) return;
  const $ = (id) => document.getElementById(id);
  let events = [];
  let labels = {};
  const TONE = { disque: "warn", tracker: "warn", ssl: "warn", hitrun: "bad", panne: "bad", ratio: "warn",
                 retrait: "muted", ajout: "ok", favori: "ok", freeleech: "ok" };

  const el = (tag, props = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (v == null) return;
      if (k === "text") node.textContent = v; else if (k === "class") node.className = v; else node.setAttribute(k, v);
    });
    children.forEach((c) => c && node.append(c));
    return node;
  };
  const when = (ts) => new Date(ts * 1000).toLocaleString("fr-FR", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

  function render() {
    const q = $("a-recherche").value.trim().toLowerCase();
    const type = $("a-type").value;
    const shown = events.filter((e) => (!type || e.type === type) && (!q || `${e.titre} ${e.detail}`.toLowerCase().includes(q)));
    if (!shown.length) {
      list.replaceChildren(el("li", { class: "event muted", text: events.length ? "Aucune alerte ne correspond à ce filtre." : "Aucune alerte pour l'instant." }));
    } else {
      list.replaceChildren(...shown.slice(0, 200).map((e) => el("li", { class: `event tone-${TONE[e.type] || "muted"}` }, [
        el("div", { class: "event-head" }, [
          el("span", { class: "event-type", text: labels[e.type] || e.type }),
          el("time", { class: "event-time", text: when(e.ts) }),
        ]),
        el("strong", { class: "event-title", text: e.titre }),
        e.detail ? el("p", { class: "event-detail", text: e.detail }) : null,
      ])));
    }
    $("alertes-compte").textContent = `${shown.length} alerte(s) sur ${events.length}`;
  }

  async function load() {
    try {
      const r = await fetch("/api/alertes", { credentials: "same-origin" });
      if (r.status === 401) { location.href = "/connexion"; return; }
      const data = await r.json();
      events = data.evenements;
      labels = data.types;
      $("alertes-maj").textContent = `mis à jour à ${new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
      render();
    } catch (_) {
      $("alertes-maj").textContent = "Impossible de lire les alertes pour l'instant.";
    }
  }

  $("a-recherche").addEventListener("input", render);
  $("a-type").addEventListener("change", render);
  load();
  setInterval(load, 60000);
})();
