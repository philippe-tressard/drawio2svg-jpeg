# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Outillage des tests des gabarits face aux cas hostiles : série de vérifications titrées dans un
dossier de travail temporaire, fabrication de lots et de contenus compressés.
"""
from __future__ import annotations

import base64
import os
import struct
import zlib

from commun import Bilan

from d2i import gabarits_lot
from d2i.styles import analyser

STYLE = analyser('fillColor=#dae8fc;strokeColor=#6c8ebf;', False)
BOITE = (10.0, 20.0, 100.0, 60.0)
NOM = 'mxgraph.aws4.flow_logs'


class Serie:
    """Série de cas hostiles : un bilan, et un dossier de travail où fabriquer des bibliothèques."""

    def __init__(self, titre: str, travail):
        self.bilan, self.travail = Bilan(titre), str(travail)

    def verifier(self, titre: str, condition: bool, detail: str = '') -> None:
        self.bilan.verifier(condition, f"{titre}{' — ' + detail if detail else ''}")

    def sans_exception(self, titre: str, appel):
        try:
            return appel()
        except Exception as e:              # toute exception est rapportée comme un échec
            self.verifier(titre, False, f'exception {e!r}')
            return e

    def dossier(self, nom: str, lot: str | None = None) -> str:
        chemin = os.path.join(self.travail, nom)
        os.makedirs(chemin)
        if lot is not None:
            with open(os.path.join(chemin, gabarits_lot.NOM_LOT), 'w', encoding='utf-8', newline='\n') as f:
                f.write(lot)
        return chemin


def encoder(donnees: bytes) -> str:
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(c.compress(donnees) + c.flush()).decode()


def blob(ops: bytes, xs=b'', ys=b'', autres=b'', chaines=b'') -> bytes:
    return struct.pack('>5I', len(ops), len(xs), len(ys), len(autres), len(chaines)) + ops + xs + ys + autres + chaines
