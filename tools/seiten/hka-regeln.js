/*
 * Seitenprüfung im Browser (HKA-81): axe-core und die eigenen Regeln der HKA.
 * Verwaltete Datei: nicht verändern (sonst PF-108). In JavaScript- und Python-Golden-Master byte-gleich.
 *
 * Läuft in der geprüften Seite, nach axe.min.js. Aufruf: await hkaSeitenpruefung({ alle, ausnahmen, markieren })
 *   alle       true: auch die noch nicht aktiven Prüfungen (Selbsttest); sonst nur BASIS
 *   ausnahmen  [{ nr, regel, element }] aus tests/seiten.json für diese Seite; element ist ein CSS-Selektor
 *   markieren  true: Elemente mit Befund farbig umranden (Bildschirmfotos)
 * Ergebnis: Liste der Befunde { regel, quelle, stufe, element, text, meldung, ausnahme }
 *   regel   Regel-ID aus den Skills (z. B. "R-UI-3") oder null für einen axe-Fund ohne eigene Regel
 *   quelle  "hka" (eigene Prüfung) oder "axe:<Regel von axe>"
 *   stufe   "rot" (muss-Regel, axe serious/critical) oder "warnung" (soll-Regel, axe moderate/minor)
 *   element CSS-Pfad des Elements, text: sein sichtbarer Text (gekürzt)
 *   ausnahme nr der Ausnahme, die für das Element gilt (es liegt im Selektor der Ausnahme), sonst null
 *
 * Deutsch und Englisch: Die erwarteten Wörter („Abbrechen“/„Cancel“, „(Pflichtfeld)“/„(required)“) richten
 * sich nach <html lang>. „OK“, „Ja“, „Nein“, „Yes“ und „No“ sind in beiden Sprachen verboten.
 */
"use strict";

(function () {
  // Stufe jeder Regel, die diese Prüfung belegt (Skills: Tabelle „Regeln“)
  const STUFE = {
    "R-A11Y-1": "muss", "R-A11Y-2": "muss", "R-A11Y-3": "muss", "R-A11Y-4": "muss", "R-A11Y-5": "muss",
    "R-A11Y-7": "muss", "R-UI-2": "muss", "R-UI-3": "muss", "R-UI-4": "soll", "R-DES-5": "soll",
  };

  // Erste Version (HKA-81): Nur diese Prüfungen laufen und machen rot. Eine weitere Prüfung dazunehmen:
  // hier eine Zeile ergänzen und in tools/seiten/pruefungen.json die Prüfung auf "aktiv": true setzen.
  // Der übrige Code bleibt und läuft im Selbsttest mit { alle: true }.
  const BASIS = [
    "axe:color-contrast", // R-A11Y-1 Kontrast
    "axe:image-alt", // R-A11Y-7 Bild ohne Alternativtext
    "hka:R-A11Y-3", // Feld ohne sichtbare Beschriftung
    "hka:R-UI-2", // Dialog: genau zwei Knöpfe, „Abbrechen“ links
    "hka:R-UI-3", // Knopf „OK“, „Ja“, „Nein“, „Yes“, „No“
    // später zum Beispiel: "hka:R-UI-4", "hka:R-A11Y-4", "hka:R-DES-5", "axe:label", "axe:heading-order"
  ];

  // Regeln von axe, die zu einer Regel der HKA gehören
  const AXE_REGEL = {
    "color-contrast": "R-A11Y-1",
    "scrollable-region-focusable": "R-A11Y-2", "tabindex": "R-A11Y-2", "nested-interactive": "R-A11Y-2",
    "label": "R-A11Y-3", "label-title-only": "R-A11Y-3", "select-name": "R-A11Y-3",
    "form-field-multiple-labels": "R-A11Y-3", "aria-input-field-name": "R-A11Y-3",
    "td-headers-attr": "R-A11Y-4", "th-has-data-cells": "R-A11Y-4", "scope-attr-valid": "R-A11Y-4",
    "empty-table-header": "R-A11Y-4",
    "heading-order": "R-A11Y-5", "page-has-heading-one": "R-A11Y-5", "empty-heading": "R-A11Y-5",
    "image-alt": "R-A11Y-7", "input-image-alt": "R-A11Y-7", "role-img-alt": "R-A11Y-7", "svg-img-alt": "R-A11Y-7",
  };

  const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
  const KNOEPFE = 'button, input[type="submit"], input[type="button"], input[type="reset"], [role="button"]';
  const FELDER =
    'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]):not([type="image"]),' +
    " select, textarea";
  const VERBOTEN = new Set(["ok", "okay", "ja", "nein", "yes", "no"]);

  const englisch = () => (document.documentElement.lang || "de").toLowerCase().startsWith("en");
  const leer = (s) => (s || "").replace(/\s+/g, " ").trim();
  const kurz = (s, n = 60) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  const normal = (s) => leer(s).toLowerCase().replace(/[^\p{L}\p{N} ]/gu, "").trim();

  function knopfText(el) {
    const text = el.tagName === "INPUT" ? el.value : el.textContent;
    return leer(text) || leer(el.getAttribute("aria-label"));
  }

  // Was Screenreader vorlesen: aria-labelledby, sonst aria-label, sonst der sichtbare Text
  function knopfName(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    const verweis = leer(ids.map((id) => document.getElementById(id)?.textContent || "").join(" "));
    return verweis || leer(el.getAttribute("aria-label")) || knopfText(el);
  }

  function pfad(el) {
    const teile = [];
    for (let e = el; e && e.nodeType === 1 && teile.length < 4; e = e.parentElement) {
      let teil = e.tagName.toLowerCase();
      if (e.id) {
        teile.unshift(`${teil}#${e.id}`);
        break;
      }
      const klassen = [...e.classList].slice(0, 2);
      if (klassen.length) teil += "." + klassen.join(".");
      teile.unshift(teil);
      if (teil === "main" || teil === "body") break;
    }
    return teile.join(" > ");
  }

  function sichtbar(el) {
    if (!el.getClientRects().length) return false;
    const stil = getComputedStyle(el);
    return stil.visibility !== "hidden" && stil.opacity !== "0";
  }

  // Sichtbar heißt hier auch: nicht auf 1 Pixel verkleinert wie eine Beschriftung nur für Screenreader
  function sichtbarBeschriftet(label) {
    if (!sichtbar(label)) return false;
    const rect = label.getBoundingClientRect();
    return rect.width > 1 && rect.height > 1 && leer(label.textContent) !== "";
  }

  function befund(liste, regel, el, meldung, quelle = "hka") {
    const stufe = STUFE[regel] === "muss" ? "rot" : "warnung";
    const text = el ? kurz(el.tagName === "INPUT" ? leer(el.value) : leer(el.textContent)) : "";
    liste.push({ regel, quelle, stufe, element: el ? pfad(el) : "", text, meldung, el });
  }

  // R-UI-3: Knöpfe nennen die Aktion, nicht „OK“ oder „Ja“
  function knoepfeNennenAktion(liste) {
    for (const el of document.querySelectorAll(KNOEPFE)) {
      // sichtbarer Text und vorgelesener Name: keiner darf „OK“, „Ja“ … sein
      const text = [knopfText(el), knopfName(el)].find((t) => VERBOTEN.has(normal(t)));
      if (text !== undefined) befund(liste, "R-UI-3", el, `Knopf „${text}“ nennt keine Aktion`);
    }
  }

  // Steht knoepfe[index] links vom anderen Knopf? Offener Dialog: gemessen. Geschlossener Dialog: Reihenfolge im
  // HTML, gedreht durch CSS (order, flex-direction: row-reverse, direction: rtl am gemeinsamen Elternelement).
  function stehtLinks(knoepfe, index) {
    const [a, b] = knoepfe.map((k) => k.getBoundingClientRect());
    if (a.width > 0 && b.width > 0) return index === 0 ? a.left < b.left : b.left < a.left;
    const reihe = knoepfe.map((k) => Number(getComputedStyle(k).order) || 0);
    let ersterLinks = reihe[0] !== reihe[1] ? reihe[0] < reihe[1] : true;
    const eltern = knoepfe[0].parentElement;
    if (eltern && eltern === knoepfe[1].parentElement) {
      const stil = getComputedStyle(eltern);
      if (stil.display.includes("flex") && stil.flexDirection === "row-reverse") ersterLinks = !ersterLinks;
      if (stil.direction === "rtl") ersterLinks = !ersterLinks;
    }
    return index === 0 ? ersterLinks : !ersterLinks;
  }

  // R-UI-2: Dialog mit genau zwei Knöpfen, „Abbrechen“ (englisch „Cancel“) links
  function dialoge(liste) {
    const abbrechen = englisch() ? "cancel" : "abbrechen";
    const wort = englisch() ? "Cancel" : "Abbrechen";
    for (const dialog of document.querySelectorAll('dialog, [role="dialog"], [role="alertdialog"]')) {
      const knoepfe = [...dialog.querySelectorAll(KNOEPFE)];
      if (knoepfe.length !== 2) {
        befund(liste, "R-UI-2", dialog, `Dialog hat ${knoepfe.length} Knöpfe, erlaubt sind genau zwei`);
        continue;
      }
      const index = knoepfe.findIndex((k) => normal(knopfText(k)) === abbrechen);
      if (index < 0) {
        befund(liste, "R-UI-2", dialog, `Dialog ohne Knopf „${wort}“`);
        continue;
      }
      if (!stehtLinks(knoepfe, index)) befund(liste, "R-UI-2", knoepfe[index], `„${wort}“ steht nicht links`);
    }
  }

  // R-A11Y-3: jedes sichtbare Feld hat ein sichtbares <label>
  function felder(liste) {
    for (const el of document.querySelectorAll(FELDER)) {
      if (!sichtbar(el)) continue;
      const labels = [...(el.labels || [])];
      if (!labels.length) {
        befund(liste, "R-A11Y-3", el, "Feld ohne <label>");
      } else if (!labels.some(sichtbarBeschriftet)) {
        befund(liste, "R-A11Y-3", el, "Beschriftung des Felds ist nicht sichtbar");
      }
    }
  }

  // R-UI-4: Pflichtfelder mit „(Pflichtfeld)“ (englisch „(required)“) im Label
  function pflichtfelder(liste) {
    const pflicht = englisch() ? "(required)" : "(Pflichtfeld)";
    for (const el of document.querySelectorAll(FELDER)) {
      if (!sichtbar(el)) continue;
      const labels = [...(el.labels || [])];
      const istPflicht = el.required || el.getAttribute("aria-required") === "true";
      const markiert = labels.some((l) =>
        [...l.querySelectorAll(".field__required")].some((s) => leer(s.textContent) === pflicht),
      );
      if (istPflicht && !markiert) befund(liste, "R-UI-4", el, `Pflichtfeld ohne „${pflicht}“ im Label`);
    }
  }

  // R-A11Y-4: Tabellen mit <caption>, Spaltenköpfe mit scope
  function tabellen(liste) {
    for (const tabelle of document.querySelectorAll("table")) {
      if (["presentation", "none"].includes(tabelle.getAttribute("role"))) continue;
      if (!tabelle.caption || !leer(tabelle.caption.textContent)) befund(liste, "R-A11Y-4", tabelle, "Tabelle ohne <caption>");
      for (const th of tabelle.querySelectorAll("th:not([scope])")) befund(liste, "R-A11Y-4", th, "Spaltenkopf ohne scope");
    }
  }

  // R-DES-5: Knöpfe mit den Klassen des Portals; je Formular höchstens ein Hauptknopf, der Absende-Knopf ist es
  function bausteine(liste) {
    for (const el of document.querySelectorAll('button, input[type="submit"], input[type="button"], input[type="reset"]')) {
      if (!el.classList.contains("btn")) befund(liste, "R-DES-5", el, "Knopf ohne Klasse btn");
    }
    for (const form of document.querySelectorAll("form")) {
      const knoepfe = [...form.querySelectorAll('button, input[type="submit"]')];
      const haupt = knoepfe.filter((k) => k.classList.contains("btn--primary"));
      if (haupt.length > 1) befund(liste, "R-DES-5", form, `Formular hat ${haupt.length} Knöpfe btn--primary`);
      const absenden = knoepfe.filter((k) => k.type === "submit");
      if (absenden.length && !absenden.some((k) => k.classList.contains("btn--primary"))) {
        befund(liste, "R-DES-5", absenden[0], "Absende-Knopf ohne btn--primary");
      }
    }
  }

  function element(target) {
    try {
      return document.querySelector(target[target.length - 1]);
    } catch {
      return null; // Ziel in einem Frame oder Shadow DOM
    }
  }

  // Eigene Prüfungen je Regel
  const EIGENE = {
    "R-UI-3": knoepfeNennenAktion,
    "R-UI-2": dialoge,
    "R-A11Y-3": felder,
    "R-UI-4": pflichtfelder,
    "R-A11Y-4": tabellen,
    "R-DES-5": bausteine,
  };

  async function axeBefunde(liste, alle) {
    if (typeof window.axe === "undefined") throw new Error("axe.min.js ist nicht geladen");
    const regeln = BASIS.filter((p) => p.startsWith("axe:")).map((p) => p.slice(4));
    if (!alle && !regeln.length) return;
    // alle: jede Regel von axe aus AXE_TAGS (auch ohne eigene Regel der HKA); sonst nur die aus BASIS
    const auswahl = alle ? { type: "tag", values: AXE_TAGS } : { type: "rule", values: regeln };
    // Der Hinweis „Entwicklungsmodus“ des Portal-SDK erscheint nur bei make dev, nie im Betrieb
    const ergebnis = await window.axe.run({ include: [["html"]], exclude: [[".dev-banner"]] }, {
      runOnly: auswahl,
      resultTypes: ["violations"],
    });
    for (const verstoss of ergebnis.violations) {
      const regel = AXE_REGEL[verstoss.id] || null;
      const schwer = ["serious", "critical"].includes(verstoss.impact);
      const stufe = regel ? (STUFE[regel] === "muss" ? "rot" : "warnung") : schwer ? "rot" : "warnung";
      for (const node of verstoss.nodes) {
        const ziel = node.target.flat().join(" ");
        const el = element(node.target);
        const text = kurz(el ? leer(el.textContent) : leer(node.html));
        liste.push({ regel, quelle: `axe:${verstoss.id}`, stufe, element: ziel, text, meldung: verstoss.help, el });
      }
    }
  }

  // Ausnahme aus tests/seiten.json: gleiche Regel, Element passt zum Selektor oder liegt darin
  function ausnahmeFuer(befund, ausnahmen) {
    if (!befund.el) return null;
    for (const a of ausnahmen) {
      if (a.regel !== befund.regel) continue;
      try {
        if (befund.el.matches(a.element) || befund.el.closest(a.element)) return a.nr;
      } catch {
        // ungültiger Selektor: die Ausnahme greift nicht (der Bericht meldet sie als nicht genutzt)
      }
    }
    return null;
  }

  window.hkaSeitenpruefung = async function (optionen = {}) {
    const alle = Boolean(optionen.alle);
    const liste = [];
    await axeBefunde(liste, alle);
    for (const [regel, pruefe] of Object.entries(EIGENE)) {
      if (alle || BASIS.includes(`hka:${regel}`)) pruefe(liste);
    }
    for (const befund of liste) {
      befund.ausnahme = ausnahmeFuer(befund, optionen.ausnahmen || []);
      if (optionen.markieren && befund.el && befund.el.style) {
        befund.el.style.outline = befund.ausnahme === null ? "4px solid #d0006f" : "4px dashed #6e6e6e";
        befund.el.style.outlineOffset = "2px";
      }
      delete befund.el; // DOM-Elemente gehen nicht aus dem Browser hinaus
    }
    return liste;
  };

  // Für den Selbsttest: welche Prüfungen aktiv sind
  window.hkaSeitenpruefung.basis = BASIS.slice();
  window.hkaSeitenpruefung.axeRegel = Object.assign({}, AXE_REGEL);
})();
