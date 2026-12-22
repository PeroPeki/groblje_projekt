"""Izrada demo slika i videa (P-40). Sve je nacrtano ovom skriptom, bez fotografija.

Pokretanje iz glavne mape projekta:
    .venv/bin/python demo/napravi_datoteke.py

Slike su apstraktni krajolici, cvijeće i uzorci (Pillow), a video su polagani
prijelazi boja iz ffmpegova ugrađenog izvora `gradients` (lavfi). Ništa se ne
preuzima s interneta. Slučajni brojevi imaju fiksno sjeme, pa svako pokretanje
daje iste datoteke. Licenca svih datoteka: CC0 (vidi demo/IZVORI.md).
"""

import math
import random
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

MAPA = Path(__file__).resolve().parent
SLIKE = MAPA / "slike"
VIDEO = MAPA / "video"
SIRINA, VISINA = 1200, 900
KVALITETA = 80


def gradijent(sirina, visina, gore, dolje):
    slika = Image.new("RGB", (sirina, visina))
    crtanje = ImageDraw.Draw(slika)
    for y in range(visina):
        t = y / (visina - 1)
        boja = tuple(round(a + (b - a) * t) for a, b in zip(gore, dolje))
        crtanje.line([(0, y), (sirina, y)], fill=boja)
    return slika


def brdo(crtanje, sirina, visina, osnova, amplituda, valova, faza, boja):
    tocke = [(0, visina)]
    for x in range(0, sirina + 1, 8):
        y = osnova + amplituda * math.sin(x / sirina * valova * math.pi + faza)
        y += amplituda * 0.3 * math.sin(x / sirina * valova * 3.1 * math.pi + faza * 2)
        tocke.append((x, y))
    tocke.append((sirina, visina))
    crtanje.polygon(tocke, fill=boja)


def more_i_sunce():
    slika = gradijent(SIRINA, VISINA, (250, 214, 165), (238, 150, 120))
    crtanje = ImageDraw.Draw(slika)
    crtanje.ellipse((760, 260, 940, 440), fill=(255, 240, 200))
    for i, boja in enumerate([(70, 110, 150), (55, 95, 135), (40, 80, 120), (30, 65, 105)]):
        brdo(crtanje, SIRINA, VISINA, 520 + i * 90, 14 - i * 2, 6 + i, i * 1.3, boja)
    return slika


def planine():
    slika = gradijent(SIRINA, VISINA, (205, 225, 240), (245, 245, 235))
    crtanje = ImageDraw.Draw(slika)
    boje = [(160, 180, 200), (120, 145, 170), (85, 115, 140), (60, 90, 100), (45, 70, 70)]
    for i, boja in enumerate(boje):
        brdo(crtanje, SIRINA, VISINA, 380 + i * 105, 90 - i * 12, 2 + i * 0.7, i * 2.1, boja)
    return slika


def livada():
    slucaj = random.Random(7)
    slika = gradijent(SIRINA, VISINA, (190, 220, 240), (110, 160, 90))
    crtanje = ImageDraw.Draw(slika)
    brdo(crtanje, SIRINA, VISINA, 420, 30, 2, 0.5, (95, 150, 80))
    boje = [(250, 250, 245), (245, 205, 70), (225, 120, 150), (170, 130, 210), (240, 150, 80)]
    for _ in range(260):
        x = slucaj.uniform(0, SIRINA)
        y = slucaj.uniform(460, VISINA)
        r = 4 + (y - 440) / 45 * slucaj.uniform(0.7, 1.3)
        boja = slucaj.choice(boje)
        for k in range(5):
            kut = k * 2 * math.pi / 5 + x
            cx, cy = x + math.cos(kut) * r, y + math.sin(kut) * r
            crtanje.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), fill=boja)
        crtanje.ellipse((x - r * 0.5, y - r * 0.5, x + r * 0.5, y + r * 0.5), fill=(250, 210, 60))
    return slika


def cvijet_izbliza():
    slika = gradijent(SIRINA, VISINA, (60, 90, 70), (30, 50, 40))
    slika = slika.filter(ImageFilter.GaussianBlur(4))
    crtanje = ImageDraw.Draw(slika)
    cx, cy = SIRINA / 2, VISINA / 2
    for sloj, (r, boja) in enumerate([(330, (235, 170, 190)), (250, (240, 190, 205)), (170, (245, 210, 220))]):
        latica = 10 + sloj * 2
        for k in range(latica):
            kut = k * 2 * math.pi / latica + sloj * 0.3
            x, y = cx + math.cos(kut) * r * 0.55, cy + math.sin(kut) * r * 0.55
            crtanje.ellipse((x - r * 0.42, y - r * 0.42, x + r * 0.42, y + r * 0.42), fill=boja)
    crtanje.ellipse((cx - 70, cy - 70, cx + 70, cy + 70), fill=(245, 200, 90))
    return slika.filter(ImageFilter.GaussianBlur(1))


def mozaik():
    slucaj = random.Random(11)
    slika = Image.new("RGB", (SIRINA, VISINA), (240, 235, 225))
    crtanje = ImageDraw.Draw(slika)
    paleta = [(70, 110, 150), (200, 150, 90), (150, 175, 140), (215, 195, 160), (120, 90, 80)]
    korak = 75
    for y in range(0, VISINA, korak):
        for x in range(0, SIRINA, korak):
            boja = slucaj.choice(paleta)
            if slucaj.random() < 0.5:
                crtanje.rectangle((x + 4, y + 4, x + korak - 4, y + korak - 4), fill=boja)
            else:
                crtanje.ellipse((x + 6, y + 6, x + korak - 6, y + korak - 6), fill=boja)
    return slika


def masline():
    """Uspravna slika: drvo na brdu (galerija mora podnijeti i takve)."""
    sirina, visina = 900, 1200
    slika = gradijent(sirina, visina, (235, 225, 200), (200, 185, 150))
    crtanje = ImageDraw.Draw(slika)
    brdo(crtanje, sirina, visina, 880, 25, 1.5, 1.0, (150, 140, 100))
    crtanje.polygon([(430, 900), (470, 900), (490, 620), (410, 620)], fill=(90, 70, 55))
    slucaj = random.Random(3)
    for _ in range(140):
        x = 450 + slucaj.gauss(0, 120)
        y = 520 + slucaj.gauss(0, 90)
        r = slucaj.uniform(25, 55)
        boja = slucaj.choice([(110, 130, 90), (125, 145, 100), (95, 115, 80)])
        crtanje.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), fill=boja)
    return slika


SLIKE_ZA_IZRADU = {
    "more_i_sunce.jpg": more_i_sunce,
    "planine.jpg": planine,
    "livada.jpg": livada,
    "cvijet.jpg": cvijet_izbliza,
    "mozaik.jpg": mozaik,
    "masline.jpg": masline,
}


def napravi_video(ffmpeg: str):
    VIDEO.mkdir(exist_ok=True)
    izlaz = VIDEO / "proljece.mp4"
    subprocess.run(
        [
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi",
            "-i", "gradients=s=854x480:d=6:r=25:speed=0.015:n=3:c0=0xf4d6a0:c1=0x7fa98a:c2=0x6c8ebf:seed=5",
            "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-map_metadata", "-1",
            str(izlaz),
        ],
        check=True,
        timeout=120,
    )
    return izlaz


def main():
    SLIKE.mkdir(exist_ok=True)
    for naziv, funkcija in SLIKE_ZA_IZRADU.items():
        funkcija().save(SLIKE / naziv, "JPEG", quality=KVALITETA, optimize=True)
        print(f"slike/{naziv}")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise SystemExit("Za video treba ffmpeg (brew install ffmpeg).")
    print(f"video/{napravi_video(ffmpeg).name}")


if __name__ == "__main__":
    main()
