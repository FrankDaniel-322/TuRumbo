"""Suite de pruebas para mejoras conversacionales adaptativas e integración Rol A/B.

Utiliza datos y catálogo 100% sintéticos independientes (sin CSV ni llamadas externas).
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.entrevistador import (
    APOYO,
    INTENCIONES_CONVERSACION,
    NEUTRAL,
    Entrevistador,
)
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.conocimiento import CatalogoEnMemoria
from app.contrato_publico import reaccion_publica
from app.dialogo import BancoPreguntas, MAX_PAUSAS_POR_PREGUNTA, RespuestaChat, SesionConversacion
from app.llm import LLMClient, LLMConfig
from app.modelos import Perfil
from app.motor_afinidad import ETIQUETA_PUBLICA, cruzar
from app.orquestador import Orquestador
from app.vocabulario import Vocabulario


VOCAB_INTERESES = {
    "programar",
    "tecnología",
    "cocinar",
    "alimentación",
    "dibujar",
    "diseño",
    "deporte",
    "salud",
    "ayudar a personas",
    "escuchar",
    "armar cosas",
    "datos",
}

CATALOGO_SINT = {
    "SYN-SOFT": {
        "nombre": "Software Aplicado (Sintético)",
        "tipo": "Programa técnico",
        "area": "Tecnología",
        "duracion_anios": 3,
        "pension_mensual_min_soles_ref": 0,
        "pension_mensual_max_soles_ref": 450,
        "requisitos": "Secundaria completa",
        "cursos_relacionados": "Matemática",
        "intereses_afines": "programar; tecnología; datos",
        "salidas_laborales": "Desarrollo web",
        "opcion_publica_o_gratuita": True,
    },
    "SYN-ING": {
        "nombre": "Ingeniería de Datos (Sintético)",
        "tipo": "Carrera universitaria",
        "area": "Ingeniería",
        "duracion_anios": 5,
        "pension_mensual_min_soles_ref": 250,
        "pension_mensual_max_soles_ref": 950,
        "requisitos": "Examen de admisión",
        "cursos_relacionados": "Matemática",
        "intereses_afines": "programar; tecnología; datos",
        "salidas_laborales": "Arquitectura de datos",
        "opcion_publica_o_gratuita": False,
    },
    "SYN-GAST": {
        "nombre": "Gastronomía Técnica (Sintético)",
        "tipo": "Programa técnico",
        "area": "Hospitalidad",
        "duracion_anios": 2,
        "pension_mensual_min_soles_ref": 200,
        "pension_mensual_max_soles_ref": 600,
        "requisitos": "Secundaria completa",
        "cursos_relacionados": "Arte y Cultura",
        "intereses_afines": "cocinar; alimentación",
        "salidas_laborales": "Cocina profesional",
        "opcion_publica_o_gratuita": False,
    },
    "SYN-DIS": {
        "nombre": "Diseño Visual (Sintético)",
        "tipo": "Carrera universitaria",
        "area": "Arte y diseño",
        "duracion_anios": 5,
        "pension_mensual_min_soles_ref": 0,
        "pension_mensual_max_soles_ref": 700,
        "requisitos": "Prueba de aptitud",
        "cursos_relacionados": "Arte y Cultura",
        "intereses_afines": "dibujar; diseño",
        "salidas_laborales": "Diseño digital",
        "opcion_publica_o_gratuita": True,
    },
    "SYN-CARO": {
        "nombre": "Salud Especializada (Sintético)",
        "tipo": "Carrera universitaria",
        "area": "Salud",
        "duracion_anios": 5,
        "pension_mensual_min_soles_ref": 1200,
        "pension_mensual_max_soles_ref": 2200,
        "requisitos": "Examen de admisión",
        "cursos_relacionados": "Ciencia y Tecnología",
        "intereses_afines": "salud; ayudar a personas",
        "salidas_laborales": "Salud comunitaria",
        "opcion_publica_o_gratuita": False,
    },
}


class TransporteSecuencial:
    """Transporte simulado que devuelve respuestas JSON o errores en orden."""

    def __init__(self, respuestas):
        self._respuestas = list(respuestas)
        self.mensajes = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.mensajes.append(kwargs["messages"])
        item = self._respuestas.pop(0)
        if isinstance(item, Exception):
            raise item
        contenido = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=contenido), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=220, completion_tokens=90, total_tokens=310),
        )


def banco_sintetico() -> BancoPreguntas:
    datos = {
        "version": "prototipo-sintetico-v2",
        "demostracion": True,
        "preguntas": [
            {
                "id": f"e{i}",
                "texto": f"Pregunta sintética base {i}",
                "alternativas": [
                    {"id": "tech", "texto": "Explorar tecnología", "etiquetas": ["programar", "tecnología"]},
                    {"id": "cocina", "texto": "Explorar cocina y alimentación", "etiquetas": ["cocinar", "alimentación"]},
                    {"id": "no_se", "texto": "Todavía no lo sé", "etiquetas": []},
                ],
                "redacciones": [
                    {"id": "cercana", "texto": f"Pregunta cercana {i}"},
                    {"id": "practica", "texto": f"Pregunta práctica {i}"},
                ],
                "permite_texto_libre": True,
            }
            for i in range(1, 9)
        ],
    }
    return BancoPreguntas.model_validate(datos)


def crear_flujo(banco: BancoPreguntas, respuestas_llm=()):
    transporte = TransporteSecuencial(respuestas_llm)
    cliente = LLMClient(LLMConfig("sim-proto", "sin-clave"), transporte)
    vocab = Vocabulario(VOCAB_INTERESES, {"lógica", "empatía"}, {})
    ent = Entrevistador(cliente, vocab.intereses)
    repo = CatalogoEnMemoria(CATALOGO_SINT)
    analista = Analista(vocab, entrevistador=ent, opciones=banco.mapa_opciones(), regiones={"Lima": "Lima"})
    flujo = Orquestador(analista, Buscador(repo), Explicador(), Verificador(), repositorio=repo, entrevistador=ent)
    return flujo, ent, transporte


# ---------------------------------------------------------------------------
# 1. Cambios de opinión y evidencia
# ---------------------------------------------------------------------------


def test_cambio_opinion_en_chat_retira_interes_previo_y_conserva_evidencia():
    banco = banco_sintetico()
    flujo, ent, _ = crear_flujo(
        banco,
        [
            {
                "intencion": "responder",
                "frase": "Anotamos tecnología y programación como primer punto.",
                "respuesta_duda": "",
                "transicion": "Veamos cómo prefieres aprender.",
                "etiquetas": ["programar", "tecnología"],
                "retirar_etiquetas": [],
                "redaccion_id": "practica",
                "alerta_bienestar": False,
            },
            {
                "intencion": "cambiar_opinion",
                "frase": "Súper válido cambiar de rumbo; dejamos programación de lado.",
                "respuesta_duda": "",
                "transicion": "Sigamos explorando cocina y nuevas pistas.",
                "etiquetas": ["cocinar", "alimentación"],
                "retirar_etiquetas": ["programar", "tecnología"],
                "redaccion_id": "cercana",
                "alerta_bienestar": False,
            },
        ],
    )
    sesion = SesionConversacion(banco, ent, permitir_llm_sintetico=True, llm_en_alternativas=False)

    # e1: declara programar/tecnología
    v1 = sesion.vista()
    sesion.responder({"turno_id": v1["turno_id"], "pregunta_id": "e1", "texto_libre": "Al inicio pensé en programar y tecnología."})
    # e2: neutro por alternativa (no llama LLM)
    v2 = sesion.vista()
    sesion.responder({"turno_id": v2["turno_id"], "pregunta_id": "e2", "opciones": ["no_se"]})
    # e3: cambia de opinión explícitamente
    v3 = sesion.vista()
    v3_res = sesion.responder(
        {
            "turno_id": v3["turno_id"],
            "pregunta_id": "e3",
            "texto_libre": "Pensándolo mejor ya no quiero programar ni tecnología; prefiero cocinar.",
        }
    )
    assert v3_res["ultima_intencion"] == "cambiar_opinion"
    # Completar e4..e8 con opción neutra
    for idx in range(4, 9):
        st = sesion.vista()
        sesion.responder({"turno_id": st["turno_id"], "pregunta_id": f"e{idx}", "opciones": ["no_se"]})

    salida = sesion.orientar(flujo)
    caminos = salida["resultado"]["caminos"]
    ids = [c["carrera_id"] for c in caminos]
    assert ids[0] == "SYN-GAST"
    assert "programar" not in sesion._intereses_vigentes
    assert "tecnología" not in sesion._intereses_vigentes
    assert set(sesion._intereses_vigentes) == {"cocinar", "alimentación"}
    assert any(c["accion"] == "retiro" and "programar" in c["etiquetas"] for c in sesion._cambios_opinion)


def test_cambio_opinion_en_analista_sync_y_async():
    banco = banco_sintetico()
    respuestas = [
        {"frase": "Entendido.", "etiquetas": ["programar", "tecnología"], "retirar_etiquetas": [], "intencion": "responder", "alerta_bienestar": False},
        {"frase": "Actualizamos tu interés a diseño.", "etiquetas": ["dibujar", "diseño"], "retirar_etiquetas": ["programar", "tecnología"], "intencion": "cambiar_opinion", "alerta_bienestar": False},
    ]
    flujo_sync, _, t_sync = crear_flujo(banco, respuestas)
    sol = {
        "escenarios": [
            {"id": "e1", "texto_libre": "Quiero programar tecnología"},
            {"id": "e2", "texto_libre": "Mejor retiro programar y tecnología, quiero dibujar y diseño"},
        ]
    }
    perfil_sync = flujo_sync.analista.analizar(sol)
    assert perfil_sync.intereses == ["dibujar", "diseño"]
    assert "cambio_opinion:programar" in perfil_sync.evidencias
    assert "programar, tecnología" in t_sync.mensajes[1][0]["content"]

    flujo_async, _, _ = crear_flujo(banco, respuestas)
    perfil_async = asyncio.run(flujo_async.analista.aanalizar(sol))
    assert perfil_async.intereses == ["dibujar", "diseño"]
    assert "cambio_opinion:tecnología" in perfil_async.evidencias


# ---------------------------------------------------------------------------
# 2. Intenciones, omitir, desvíos y resolución de dudas antes de continuar
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("intencion", INTENCIONES_CONVERSACION)
def test_siete_intenciones_soportadas_en_contrato(intencion):
    banco = banco_sintetico()
    etiquetas = ["programar"] if intencion == "responder" else (["cocinar"] if intencion == "cambiar_opinion" else [])
    retirar = ["programar"] if intencion in ("cambiar_opinion", "rechazar") else []
    payload = {
        "intencion": intencion,
        "frase": "Respuesta clara y segura para explorar con calma.",
        "respuesta_duda": "Explicación cualitativa breve sin inventar datos." if intencion == "solicitar_explicacion" else "",
        "transicion": "Seguimos adelante paso a paso.",
        "etiquetas": etiquetas,
        "retirar_etiquetas": retirar,
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    _, ent, _ = crear_flujo(banco, [payload])
    ctx = {
        "historial": [],
        "intereses_vigentes": ["programar"],
        "pregunta_actual": banco.preguntas[0].model_dump(),
        "respuesta": {"pregunta_id": "e1", "opciones": [], "texto_libre": "Mensaje de prueba sintético"},
        "siguiente": banco.preguntas[1].model_dump(),
    }
    res = ent.conversar(ctx, autorizar_envio=True, etiquetas_contexto=VOCAB_INTERESES)
    assert res["intencion"] == intencion
    if intencion in ("solicitar_explicacion", "desvio", "omitir", "incertidumbre"):
        assert res["etiquetas"] == []


def test_duda_tecnica_vs_universitaria_responde_sin_avanzar_indice():
    banco = banco_sintetico()
    _, ent, _ = crear_flujo(banco, [])
    # Incluso sin LLM externo (autorizar_envio=False), responde la duda y NO avanza el índice.
    sesion = SesionConversacion(banco, ent, permitir_llm_sintetico=False)
    v1 = sesion.vista()
    sesion.responder({"turno_id": v1["turno_id"], "pregunta_id": "e1", "opciones": ["tech"]})

    v2 = sesion.vista()
    assert v2["siguiente_pregunta"]["id"] == "e2"
    v_duda = sesion.responder(
        {
            "turno_id": v2["turno_id"],
            "pregunta_id": "e2",
            "texto_libre": "Antes de responder, ¿qué diferencia existe entre una carrera técnica y una universitaria?",
        }
    )
    assert v_duda["progreso"]["respondidas"] == 1
    assert v_duda["siguiente_pregunta"]["id"] == "e2"
    assert v_duda["esperando_respuesta_misma_pregunta"] is True
    assert v_duda["ultima_intencion"] == "solicitar_explicacion"
    assert "práctica" in v_duda["duda_resuelta"] and "grado académico" in v_duda["duda_resuelta"]
    assert not any(c.isdigit() for c in v_duda["duda_resuelta"])

    # Al responder e2 efectivamente después de aclarar la duda, avanza a e3.
    v_resp = sesion.responder({"turno_id": v_duda["turno_id"], "pregunta_id": "e2", "opciones": ["tech"]})
    assert v_resp["progreso"]["respondidas"] == 2
    assert v_resp["siguiente_pregunta"]["id"] == "e3"
    assert v_resp["esperando_respuesta_misma_pregunta"] is False


def test_desvio_no_avanza_indice_ni_contamina_etiquetas_y_tiene_tope_pausas():
    banco = banco_sintetico()
    # Simula un LLM que intenta extraer "deporte" durante un desvío: código lo limpia.
    respuestas = [
        {
            "intencion": "desvio",
            "frase": "Qué bueno disfrutar un descanso; retomemos cuando quieras.",
            "respuesta_duda": "",
            "transicion": "Volvamos a la pregunta actual sobre tus preferencias.",
            "etiquetas": ["deporte"],
            "retirar_etiquetas": [],
            "redaccion_id": "base",
            "alerta_bienestar": False,
        }
    ] * 3
    _, ent, _ = crear_flujo(banco, respuestas)
    sesion = SesionConversacion(banco, ent, permitir_llm_sintetico=True)

    for pausa in range(MAX_PAUSAS_POR_PREGUNTA):
        st = sesion.vista()
        res = sesion.responder({"turno_id": st["turno_id"], "pregunta_id": "e1", "texto_libre": "Ayer vi un partido de fútbol."})
        assert res["siguiente_pregunta"]["id"] == "e1"
        assert res["progreso"]["respondidas"] == 0
        assert res["esperando_respuesta_misma_pregunta"] is True
        assert sesion._intereses_vigentes == []

    # Tras alcanzar MAX_PAUSAS_POR_PREGUNTA, no queda atrapado en bucle infinito.
    st_fin = sesion.vista()
    res_fin = sesion.responder({"turno_id": st_fin["turno_id"], "pregunta_id": "e1", "texto_libre": "Sigo distraído"})
    assert res_fin["siguiente_pregunta"]["id"] == "e2"
    assert res_fin["progreso"]["respondidas"] == 1


def test_omitir_pregunta_explicito_en_respuestachat():
    banco = banco_sintetico()
    _, ent, _ = crear_flujo(banco, [])
    sesion = SesionConversacion(banco, ent, permitir_llm_sintetico=False)
    v1 = sesion.vista()
    with pytest.raises(ValueError):
        RespuestaChat.model_validate({"turno_id": v1["turno_id"], "pregunta_id": "e1", "omitir": True, "opciones": ["tech"]})

    res = sesion.responder({"turno_id": v1["turno_id"], "pregunta_id": "e1", "omitir": True})
    assert res["progreso"]["respondidas"] == 1
    assert res["ultima_intencion"] == "omitir"
    assert sesion._intereses_vigentes == []
    for idx in range(2, 9):
        st = sesion.vista()
        sesion.responder({"turno_id": st["turno_id"], "pregunta_id": f"e{idx}", "opciones": ["no_se"]})
    assert sesion.solicitud().escenarios[0].opciones == []


# ---------------------------------------------------------------------------
# 3. Filtros conversacionales y seguridad intacta
# ---------------------------------------------------------------------------


def test_filtros_conservan_seguridad_y_permiten_expresiones_legitimas():
    banco = banco_sintetico()
    ctx = {
        "historial": [],
        "intereses_vigentes": [],
        "pregunta_actual": banco.preguntas[0].model_dump(),
        "respuesta": {"pregunta_id": "e1", "opciones": [], "texto_libre": "Me gusta armar cosas"},
        "siguiente": banco.preguntas[1].model_dump(),
    }

    # Legítima observación no identitaria + duda cualitativa sin cifras inventadas: DEBEN pasar.
    ok_payload = {
        "intencion": "solicitar_explicacion",
        "frase": "Cuando eres curioso al armar proyectos descubres nuevas áreas.",
        "respuesta_duda": "Según el enfoque general, la técnica prioriza práctica aplicada y la universitaria base teórica y grado académico.",
        "transicion": "Cuando quieras retomamos esta pregunta.",
        "etiquetas": [],
        "retirar_etiquetas": [],
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    _, ent_ok, _ = crear_flujo(banco, [ok_payload])
    res_ok = ent_ok.conversar(ctx, autorizar_envio=True, etiquetas_contexto=VOCAB_INTERESES)
    assert res_ok["frase"] == ok_payload["frase"]
    assert res_ok["respuesta_duda"] == ok_payload["respuesta_duda"]

    # Casos que DEBEN seguir bloqueados / cayendo a respaldo seguro:
    for invalido in [
        {"frase": "Eres un genio de la programación."},
        {"respuesta_duda": "Dura 3 años y ganarás 4000 soles."},
        {"respuesta_duda": "Te conviene postular a la Universidad Nacional hoy."},
        {"transicion": "¿Qué prefieres estudiar ahora?"},
    ]:
        payload_bad = {**ok_payload, **invalido}
        _, ent_bad, _ = crear_flujo(banco, [payload_bad])
        res_bad = ent_bad.conversar(ctx, autorizar_envio=True, etiquetas_contexto=VOCAB_INTERESES)
        assert res_bad["frase"] != invalido.get("frase", "")
        assert "4000" not in res_bad.get("respuesta_duda", "")


def test_naturalidad_sin_repeticion_en_respaldo_offline():
    banco = banco_sintetico()
    _, ent, calls = crear_flujo(banco, [ConnectionError()] * 8)
    sesion = SesionConversacion(banco, ent, permitir_llm_sintetico=True)
    frases, transiciones = [], []
    for idx in range(1, 9):
        st = sesion.vista()
        res = sesion.responder({"turno_id": st["turno_id"], "pregunta_id": f"e{idx}", "texto_libre": f"Comentario libre {idx}"})
        frases.append(res["reaccion_rumbo"])
        transiciones.append(res["transicion"])
    assert len(set(frases)) == 8
    assert len(set(transiciones)) == 8
    serializado = json.dumps(sesion.vista())
    assert "Comentario libre" not in serializado


# ---------------------------------------------------------------------------
# 4. Verificación Rol A actualizado (88df9ee) + contrato público v1
# ---------------------------------------------------------------------------


def test_rol_a_actualizado_resuelve_hallazgos_historicos():
    busc = Buscador(CatalogoEnMemoria(CATALOGO_SINT))
    res = busc.buscar_con_pregunta(Perfil(intereses=[], exploratorio=True, preferencia="estudiar cerca de casa"))
    tabla = cruzar(busc._catalogo, {"intereses": [], "fortalezas": [], "notas": {}, "presupuesto": None, "preferencia": "estudiar cerca de casa"})
    assert pd.isna(tabla.iloc[0]["afinidad_intereses"])
    assert "intereses" in tabla.iloc[0]["no_evaluados"]
    assert res["informacion_parcial"] is True
    assert "intereses" in res["datos_faltantes"]
    assert any("sedes ni ubicación" in av for av in res["avisos"])

    res_pres = busc.buscar_con_pregunta(Perfil(intereses=["salud", "programar"], presupuesto_max_soles=300))
    assert res_pres["carreras"][-1].carrera_id == "SYN-CARO"
    assert any(ETIQUETA_PUBLICA in e for c in res_pres["carreras"] for e in c.evidencias)


def test_reaccion_publica_v1_conserva_contrato_cerrado():
    banco = banco_sintetico()
    flujo, _, _ = crear_flujo(banco, [{"frase": "Qué bien explorar cocina.", "etiquetas": ["cocinar"], "retirar_etiquetas": [], "intencion": "responder", "alerta_bienestar": False}])
    reac = flujo.reaccionar("e1", "Me gusta cocinar")
    publica = reaccion_publica(reac)
    assert set(publica) == {"estado", "frase", "etiquetas", "alerta_bienestar"}
    assert publica["etiquetas"] == ["cocinar"]
