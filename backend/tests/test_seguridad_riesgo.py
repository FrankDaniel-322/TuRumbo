"""Detector de riesgo: debe activar la pantalla de apoyo ante frases de ideación suicida
y no confundir frases cotidianas de orientación vocacional."""
import pytest

from app.seguridad import necesita_apoyo

RIESGO = [
    "me quiero morir", "ya no quiero seguir, me quiero morir", "quiero morir", "quiero morirme",
    "me quiero matar", "quiero matarme", "me voy a matar", "pienso en morir", "pensando en matarme",
    "no quiero vivir", "ya no quiero vivir más", "no puedo seguir viviendo", "no aguanto vivir así",
    "no quiero estar vivo", "no quiero estar viva", "no quiero existir", "ojalá me muera",
    "mejor estar muerto", "quiero cortarme las venas", "voy a hacerme algo malo",
    # formas que ya detectaba
    "quiero suicidarme", "no vale la pena vivir", "pienso en hacerme daño", "quiero desaparecer",
    "ME QUIERO MORIR", "Me quiero  morir",
]

SIN_RIESGO = [
    "quiero estudiar medicina", "quiero matar el tiempo con videojuegos", "me quiero ir a Lima a estudiar",
    "ya no quiero seguir estudiando contabilidad", "no quiero seguir una carrera larga",
    "quiero seguir mi vocación", "me muero de ganas de estudiar diseño", "me muero de risa con mis amigos",
    "no sé qué quiero estudiar", "estoy muy triste porque no sé qué elegir", "me siento perdido con la carrera",
    "quiero una carrera corta para trabajar pronto", "no quiero vivir lejos de mi familia",
    "la carrera es muy cara", "mis papás quieren que sea médico",
]


@pytest.mark.parametrize("texto", RIESGO)
def test_detecta_riesgo(texto):
    assert necesita_apoyo(texto), texto


@pytest.mark.parametrize("texto", SIN_RIESGO)
def test_no_confunde_frases_vocacionales(texto):
    assert not necesita_apoyo(texto), texto
