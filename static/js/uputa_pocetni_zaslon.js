// Uputa „Dodajte na početni zaslon” na /vlasnik/ (P-39).
// Prikazuje se dok je vlasnik ne zatvori; zatvaranje se pamti u localStorage.
// Bez JavaScripta uputa je samo vidljiva, a gumb „Zatvori” ostaje skriven.
(function () {
  var KLJUC = "vs-uputa-pocetni-zaslon-zatvorena";
  var uputa = document.getElementById("uputa-pocetni-zaslon");
  if (!uputa) return;

  function procitaj() {
    try { return window.localStorage.getItem(KLJUC); } catch (e) { return null; }
  }

  // Već otvoreno s početnog zaslona: uputa više ne treba.
  var instalirano = window.navigator.standalone === true ||
    (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
  if (instalirano || procitaj()) {
    uputa.remove();
    return;
  }

  var gumb = document.getElementById("uputa-pocetni-zaslon-zatvori");
  gumb.hidden = false;
  gumb.addEventListener("click", function () {
    try { window.localStorage.setItem(KLJUC, "1"); } catch (e) { /* privatni način: samo skrij */ }
    uputa.remove();
  });
})();
