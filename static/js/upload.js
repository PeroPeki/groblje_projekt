// Upload slika i videa izravno u spremnik (P-28). Bez biblioteka.
// Element [data-upload] nosi adresu pripreme, pokojnika, CSRF token i tekstove
// (prijevodi dolaze iz predloška). Datoteke se šalju jedna po jedna.
(function () {
  "use strict";
  var NASTAVCI = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", heic: "image/heic",
    heif: "image/heif", webp: "image/webp", mp4: "video/mp4", m4v: "video/mp4",
    mov: "video/quicktime", webm: "video/webm" };

  // iPhone za HEIC ponekad daje prazan MIME tip: tada vrstu određuje nastavak.
  function vrsta(datoteka) {
    if (datoteka.type && datoteka.type !== "application/octet-stream") return datoteka.type;
    return NASTAVCI[datoteka.name.split(".").pop().toLowerCase()] || "";
  }

  function json(odgovor) {
    return odgovor.json().catch(function () { return {}; }).then(function (podaci) {
      if (!odgovor.ok) throw new Error(podaci.greska || "");
      return podaci;
    });
  }

  function posalji(okvir, datoteka) {
    var t = okvir.dataset, redak = document.createElement("li");
    var pisi = function (tekst) { redak.textContent = datoteka.name + ": " + tekst; };
    okvir.querySelector("[data-upload-popis]").appendChild(redak);
    pisi(t.tekstPriprema);
    var zaglavlja = { "Content-Type": "application/json", "X-CSRFToken": t.csrf };
    return fetch(t.pripremaUrl, { method: "POST", headers: zaglavlja, credentials: "same-origin",
      body: JSON.stringify({ pokojnik_id: Number(t.pokojnik), naziv: datoteka.name,
        vrsta: vrsta(datoteka), velicina: datoteka.size }) })
      .then(json)
      .then(function (priprema) {
        return new Promise(function (gotovo, neuspjeh) {
          var xhr = new XMLHttpRequest();
          xhr.open(priprema.metoda, priprema.url);
          Object.keys(priprema.zaglavlja).forEach(function (k) { xhr.setRequestHeader(k, priprema.zaglavlja[k]); });
          xhr.upload.onprogress = function (e) {
            if (e.lengthComputable) pisi(t.tekstSlanje + " " + Math.floor(100 * e.loaded / e.total) + " %");
          };
          xhr.onload = function () { xhr.status < 300 ? gotovo(priprema) : neuspjeh(new Error("")); };
          xhr.onerror = function () { neuspjeh(new Error("")); };
          xhr.send(datoteka);
        });
      })
      .then(function (priprema) {
        return fetch(priprema.poslano_url, { method: "POST", headers: zaglavlja, credentials: "same-origin" });
      })
      .then(json)
      .then(function () {
        pisi(t.tekstObrada);
        document.body.dispatchEvent(new CustomEvent("medij-poslan", { bubbles: true }));
      })
      .catch(function (greska) { pisi(greska.message || t.tekstGreska); });
  }

  document.addEventListener("change", function (e) {
    if (!e.target.matches("[data-upload] input[type=file]")) return;
    var okvir = e.target.closest("[data-upload]"), datoteke = Array.prototype.slice.call(e.target.files);
    e.target.value = "";
    datoteke.reduce(function (red, d) {
      return red.then(function () { return posalji(okvir, d); });
    }, Promise.resolve());
  });
})();
