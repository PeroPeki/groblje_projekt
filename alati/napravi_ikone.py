"""Privremene ikone za početni zaslon (P-39), dok ne stignu prave iz D-30.

Pokretanje iz glavne mape projekta:
    .venv/bin/python alati/napravi_ikone.py

Ikona je neutralno siva pozadina s bijelim monogramom „VS”. Sve ikone su pune
(bez prozirnih rubova), jer iOS ikonu na početnom zaslonu sam zaobljuje, a
prozirnost bi pretvorio u crnu.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MAPA = Path(__file__).resolve().parent.parent / "static" / "img" / "ikone"
POZADINA = "#4b5563"  # neutralna siva; prava boja dolazi iz D-30
TEKST = "#ffffff"
MONOGRAM = "VS"


def ikona(velicina: int, udio_teksta: float) -> Image.Image:
    """udio_teksta: koliki dio širine smije zauzeti monogram."""
    slika = Image.new("RGB", (velicina, velicina), POZADINA)
    crtanje = ImageDraw.Draw(slika)
    # Ugrađeni font Pillowa (FreeType), da skripta ne ovisi o fontovima sustava.
    font = ImageFont.load_default(size=int(velicina * udio_teksta * 0.62))
    lijevo, gore, desno, dolje = crtanje.textbbox((0, 0), MONOGRAM, font=font)
    x = (velicina - (desno - lijevo)) / 2 - lijevo
    y = (velicina - (dolje - gore)) / 2 - gore
    crtanje.text((x, y), MONOGRAM, font=font, fill=TEKST)
    return slika


def main():
    MAPA.mkdir(parents=True, exist_ok=True)
    for velicina in (180, 192, 512):
        ikona(velicina, 0.7).save(MAPA / f"ikona-{velicina}.png", optimize=True)
    # Maskable: sustav reže ikonu u krug ili kapljicu, pa monogram mora stati u
    # sigurnu zonu (krug promjera 80 %); zato je manji.
    ikona(512, 0.5).save(MAPA / "ikona-maskable-512.png", optimize=True)
    print(f"Ikone su spremljene u {MAPA}")


if __name__ == "__main__":
    main()
