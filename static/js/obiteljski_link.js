// Gumbi „Kopiraj” i „Podijeli” za obiteljski link u postavkama groba (P-23).
// Bez JavaScripta gumbi ostaju skriveni, a link se može kopirati ručno iz polja.
(function () {
  function postavi() {
    var polje = document.getElementById("obiteljski-link-adresa");
    if (!polje) return;
    var kopiraj = document.getElementById("obiteljski-link-kopiraj");
    var podijeli = document.getElementById("obiteljski-link-podijeli");
    var poruka = document.getElementById("obiteljski-link-poruka");

    function staroKopiranje() {
      polje.select();
      try { document.execCommand("copy"); } catch (e) { return; }
      poruka.textContent = kopiraj.dataset.kopirano;
    }

    kopiraj.hidden = false;
    kopiraj.addEventListener("click", function () {
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(polje.value).then(function () {
          poruka.textContent = kopiraj.dataset.kopirano;
        }, staroKopiranje);
      } else {
        staroKopiranje();
      }
    });

    // Web Share API otvara izbornik dijeljenja na mobitelu (WhatsApp, Viber, SMS).
    if (navigator.share) {
      podijeli.hidden = false;
      podijeli.addEventListener("click", function () {
        navigator.share({ title: podijeli.dataset.naslov, url: polje.value }).catch(function () {});
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", postavi);
  } else {
    postavi();
  }
})();
