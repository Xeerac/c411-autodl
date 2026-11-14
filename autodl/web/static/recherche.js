// c411-autodl : recherche sur c411 et ajout manuel. Données insérées comme texte, jamais comme HTML.
(() => {
  const form = document.getElementById("r-form");
  if (!form) return;
  const $ = (id) => document.getElementById(id);
  const csrf = document.querySelector('meta[name="csrf"]')?.content || "";
  const table = $("r-resultats");

  const el = (tag, props = {}, children = []) => {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (v == null) return;
      if (k === "text") node.textContent = v; else if (k === "class") node.className = v; else node.setAttribute(k, v);
    });
    children.forEach((c) => c && node.append(c));
    return node;
  };

  async function add(result, button) {
    button.disabled = true;
    button.classList.add("is-busy");
    let data;
    try {
      const r = await fetch("/api/recherche/ajouter", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ id: result.id }),
      });
      if (r.status === 401) { location.href = "/connexion"; return; }
      data = await r.json();
    } catch (_) {
      data = { ok: false, message: "Impossible de joindre l'interface." };
    }
    button.classList.remove("is-busy");
    const cell = button.parentElement;
    cell.replaceChildren(el("span", { class: data.ok ? "add-ok" : "add-ko", text: data.message || data.erreur || "?" }));
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const q = $("r-texte").value.trim();
    if (q.length < 2) return;
    $("r-go").classList.add("is-busy");
    $("r-statut").textContent = "Recherche sur c411…";
    try {
      const r = await fetch(`/api/recherche?q=${encodeURIComponent(q)}&tout=${$("r-tout").checked ? 1 : 0}`, { credentials: "same-origin" });
      if (r.status === 401) { location.href = "/connexion"; return; }
      const data = await r.json();
      if (!data.ok) { $("r-statut").textContent = data.message || data.erreur; table.hidden = true; return; }
      $("r-statut").textContent = data.resultats.length ? `${data.resultats.length} résultat(s).` : "Aucun résultat.";
      table.hidden = !data.resultats.length;
      table.tBodies[0].replaceChildren(...data.resultats.map((x) => {
        const button = el("button", { class: "btn btn-sm", type: "button", text: "Ajouter" });
        button.addEventListener("click", () => add(x, button));
        return el("tr", {}, [
          el("td", { class: "title-cell" }, [
            x.lien ? el("a", { href: x.lien, target: "_blank", rel: "noopener noreferrer", text: x.titre, title: x.titre })
                   : el("span", { text: x.titre }),
            el("span", { class: "muted small", text: `${x.completes} complété(s) · catégorie ${x.categorie}${x.freeleech ? " · freeleech" : ""}` }),
          ]),
          el("td", {}, [el("span", { class: "chip", "data-type": x.type, text: x.type })]),
          el("td", { class: "num", text: x.taille_txt }),
          el("td", { class: "num", text: String(x.seeders) }),
          el("td", { class: "num", text: x.leechers < 0 ? "?" : String(x.leechers) }),
          el("td", { class: "num" }, [x.present ? el("span", { class: "muted small", text: "déjà présent" }) : button]),
        ]);
      }));
    } catch (_) {
      $("r-statut").textContent = "Impossible de joindre l'interface, réessaie.";
    } finally {
      $("r-go").classList.remove("is-busy");
    }
  });
})();
