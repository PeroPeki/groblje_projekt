"""Vlasnički dio: zahtjevi za pristup jednog groba (P-24, OP-1)."""

import logging

from django.contrib import messages
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from pristup.models import ZahtjevZaPristup
from pristup.obiteljski_link import adresa_linka, aktivni_link

from .dozvole import vlasnik_groba

log = logging.getLogger(__name__)

NOVI = ZahtjevZaPristup.Status.NOVI
NAJVISE_RIJESENIH = 50  # stariji riješeni zahtjevi ostaju u bazi, ali se ne prikazuju


@vlasnik_groba
def zahtjevi(request, grob):
    svi = grob.zahtjevi_za_pristup.all()
    kontekst = {
        "grob": grob,
        "kod": grob.plocica.kod,
        "novi": list(svi.filter(status=NOVI)),
        "rijeseni": list(svi.exclude(status=NOVI)[:NAJVISE_RIJESENIH]),
    }
    return render(request, "vlasnik/zahtjevi.html", kontekst)


def _zahtjev(grob, zahtjev_id):
    # Uvijek kroz grob iz dekoratora: ID zahtjeva tuđeg groba daje 404.
    return get_object_or_404(grob.zahtjevi_za_pristup, pk=zahtjev_id)


def _rijesi(zahtjev, status) -> bool:
    """Mijenja status samo ako je zahtjev još nov. Uvjetni UPDATE u bazi znači da
    dvostruki klik (ili dvije kartice) ne šalje posjetitelju dva e-maila."""
    return bool(ZahtjevZaPristup.objects.filter(pk=zahtjev.pk, status=NOVI).update(status=status))


def _natrag(grob):
    return redirect("vlasnik:zahtjevi", kod=grob.plocica.kod)


@vlasnik_groba
@require_POST
def zahtjev_odobri(request, grob, zahtjev_id):
    """Posjetitelju e-mailom šalje trenutačni obiteljski link (P-23)."""
    zahtjev = _zahtjev(grob, zahtjev_id)
    if not _rijesi(zahtjev, ZahtjevZaPristup.Status.ODOBREN):
        messages.error(request, _("Ovaj zahtjev je već riješen."))
        return _natrag(grob)
    kontekst = {
        "naziv_groba": grob.naziv,
        "link": adresa_linka(request, grob, aktivni_link(grob)),
    }
    try:
        send_mail(
            _("Pristup stranici „%(naziv)s”") % {"naziv": " ".join(grob.naziv.split())},
            render_to_string("emailovi/obiteljski_link.txt", kontekst),
            None,
            [zahtjev.email],
        )
    except Exception:
        log.exception("Slanje obiteljskog linka posjetitelju nije uspjelo.")
        # Zahtjev ostaje nov, da ga vlasnik može pokušati odobriti ponovno.
        ZahtjevZaPristup.objects.filter(pk=zahtjev.pk).update(status=NOVI)
        messages.error(request, _("E-mail nije poslan. Pokušajte ponovno malo kasnije."))
        return _natrag(grob)
    messages.success(
        request, _("Obiteljski link je poslan na %(email)s.") % {"email": zahtjev.email}
    )
    return _natrag(grob)


@vlasnik_groba
@require_POST
def zahtjev_odbij(request, grob, zahtjev_id):
    """Samo mijenja status: posjetitelj ne dobiva obavijest (OP-1)."""
    zahtjev = _zahtjev(grob, zahtjev_id)
    if _rijesi(zahtjev, ZahtjevZaPristup.Status.ODBIJEN):
        messages.success(request, _("Zahtjev je odbijen."))
    else:
        messages.error(request, _("Ovaj zahtjev je već riješen."))
    return _natrag(grob)
