# Izvori demo datoteka (P-40)

Sav demo sadržaj je **izmišljen** i napravljen za ovaj projekt. Nema fotografija
stvarnih osoba ni mjesta, ništa nije preuzeto s interneta, a osobe, poruke,
groblje i adrese e-pošte (`@example.com`) ne postoje.

Slike i video nacrtala je skripta `demo/napravi_datoteke.py` (Pillow i ffmpeg,
izvor `lavfi`). Svako pokretanje daje iste datoteke:

```
.venv/bin/python demo/napravi_datoteke.py
```

Licenca svih datoteka u ovoj mapi: **CC0 1.0** (javno dobro,
https://creativecommons.org/publicdomain/zero/1.0/).

| Datoteka | Što je | Kako je nastala | Licenca |
|---|---|---|---|
| `napravi_datoteke.py` | skripta za izradu slika i videa | napisana za projekt | CC0 |
| `sadrzaj.json` | pokojnici, biografije, srodnici, poruke, partner i serija | napisan za projekt, izmišljene osobe | CC0 |
| `slike/more_i_sunce.jpg` | zalazak sunca nad morem (apstraktno) | `demo/napravi_datoteke.py`, funkcija `more_i_sunce` | CC0 |
| `slike/planine.jpg` | slojevi planina | `demo/napravi_datoteke.py`, funkcija `planine` | CC0 |
| `slike/livada.jpg` | livada s cvijećem | `demo/napravi_datoteke.py`, funkcija `livada` | CC0 |
| `slike/cvijet.jpg` | cvijet izbliza | `demo/napravi_datoteke.py`, funkcija `cvijet_izbliza` | CC0 |
| `slike/mozaik.jpg` | uzorak od kvadrata i krugova | `demo/napravi_datoteke.py`, funkcija `mozaik` | CC0 |
| `slike/masline.jpg` | stablo na brdu (uspravna slika) | `demo/napravi_datoteke.py`, funkcija `masline` | CC0 |
| `video/proljece.mp4` | 6 sekundi polaganih prijelaza boja, bez zvuka | `demo/napravi_datoteke.py`, ffmpeg izvor `gradients` | CC0 |

`demo_pristup.csv` (kodovi, lozinka i aktivacijski kodovi) stvara naredba
`napuni_demo`. Nije u Gitu (`.gitignore`) i ne objavljuje se.
