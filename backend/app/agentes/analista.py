"""Transformación determinista con consolidación cronológica de cambios de opinión."""

import inspect
from pathlib import Path
from app.modelos import Perfil, Solicitud
from app.vocabulario import Vocabulario
from app.seguridad import necesita_apoyo, validar_texto


PROMPT = (Path(__file__).resolve().parents[1] / "prompts/analista.txt").read_text(encoding="utf-8")


class Analista:
    def __init__(self, vocabulario: Vocabulario, entrevistador=None, opciones=None, regiones=None):
        self.vocabulario = vocabulario
        self.entrevistador = entrevistador
        self.opciones = opciones or {}
        self.regiones = regiones or {}

    def _preparar_entradas(self, respuestas: Solicitud | dict) -> tuple[Solicitud, list[str]] | tuple[None, Perfil]:
        r = Solicitud.model_validate(respuestas)
        textos = (
            [r.preocupacion or "", r.preferencia or "", r.ciudad or ""]
            + r.intereses
            + r.fortalezas
            + [e.texto_libre or "" for e in r.escenarios]
        )
        if any(necesita_apoyo(t) for t in textos):
            return None, Perfil(alerta_bienestar=True)
        for texto in textos:
            validar_texto(texto)
        entradas = list(r.intereses)
        for escenario in r.escenarios:
            for opcion in escenario.opciones:
                clave = (escenario.id, opcion)
                if clave not in self.opciones:
                    raise ValueError("Opción no definida en las preguntas compartidas")
        return r, entradas

    @staticmethod
    def _soporta_detalle(entrevistador) -> bool:
        try:
            params = inspect.signature(entrevistador.reaccionar).parameters
        except (TypeError, ValueError):
            return False
        return "incluir_detalle" in params

    @staticmethod
    def _instrucciones_con_contexto(base_prompt: str, activos: list[str]) -> str:
        if not activos:
            return base_prompt
        return (
            base_prompt
            + "\nIntereses vigentes acumulados hasta el turno anterior (solo usa retirar_etiquetas si el estudiante los descarta): "
            + ", ".join(activos)
        )

    def _aplicar_opciones_escenario(
        self, entradas: list[str], activos: list[str], escenario
    ) -> None:
        for opcion in escenario.opciones:
            tags_op = self.opciones[(escenario.id, opcion)]
            entradas.extend(tags_op)
            for tag in tags_op:
                if tag not in activos:
                    activos.append(tag)

    @staticmethod
    def _aplicar_turno(
        entradas: list[str],
        activos_texto: list[str],
        retiros: list[tuple[str, str]],
        escenario_id: str,
        reaccion: dict,
    ) -> None:
        retiradas = set(reaccion.get("retirar_etiquetas") or [])
        if retiradas:
            entradas[:] = [e for e in entradas if e not in retiradas]
            activos_texto[:] = [e for e in activos_texto if e not in retiradas]
            for tag in reaccion.get("retirar_etiquetas") or []:
                retiros.append((escenario_id, tag))
        for tag in reaccion.get("etiquetas") or []:
            entradas.append(tag)
            if tag not in activos_texto:
                activos_texto.append(tag)

    def _construir_perfil(self, r: Solicitud, entradas: list[str], retiros: list[tuple[str, str]] | None = None) -> Perfil:
        intereses, desconocidos = self.vocabulario.resolver(entradas)
        fortalezas, desconocidas = self.vocabulario.resolver(r.fortalezas, fortalezas=True)
        evidencias = {tag: ["Interés declarado en la entrevista"] for tag in intereses}
        for pid, tag in retiros or []:
            if tag not in intereses:
                evidencias.setdefault(f"cambio_opinion:{tag}", []).append(
                    f"Retirado en {pid} por cambio de opinión o rechazo"
                )
        presupuesto = r.presupuesto_mensual_soles
        if presupuesto is None and r.presupuesto_rango:
            limites = {
                "0": 0.0,
                "0-300": 300.0,
                "0-500": 500.0,
                "300-600": 600.0,
                "500-1000": 1000.0,
                "600-1000": 1000.0,
                "1000-1500": 1500.0,
            }
            presupuesto = limites.get(r.presupuesto_rango)  # '1000+', '1500+' y 'no-se': desconocido (None)
        return Perfil(
            intereses=intereses,
            fortalezas=fortalezas,
            desconocidos=desconocidos + desconocidas,
            originales=entradas,
            evidencias=evidencias,
            notas=r.notas,
            grado=r.grado,
            presupuesto_max_soles=presupuesto,
            preferencia=r.preferencia,
            region=self.regiones.get(r.ciudad, r.ciudad),
            preocupacion=r.preocupacion,
            exploratorio=not intereses,
        )

    def analizar(self, respuestas: Solicitud | dict, *, prompt_sistema=None) -> Perfil:
        r, resultado = self._preparar_entradas(respuestas)
        if r is None:
            return resultado
        entradas = resultado
        activos_texto: list[str] = []
        retiros: list[tuple[str, str]] = []
        base_prompt = PROMPT if prompt_sistema is None else prompt_sistema
        usa_detalle = self._soporta_detalle(self.entrevistador) if self.entrevistador else False
        for escenario in r.escenarios:
            self._aplicar_opciones_escenario(entradas, activos_texto, escenario)
            # Las etiquetas extra del navegador no se consideran evidencia confiable.
            if escenario.texto_libre and self.entrevistador:
                instrucciones = self._instrucciones_con_contexto(base_prompt, activos_texto)
                kwargs = {"incluir_detalle": True} if usa_detalle else {}
                reaccion = self.entrevistador.reaccionar(
                    escenario.id,
                    escenario.texto_libre,
                    instrucciones_adicionales=instrucciones,
                    **kwargs,
                )
                if reaccion["alerta_bienestar"]:
                    return Perfil(alerta_bienestar=True)
                self._aplicar_turno(entradas, activos_texto, retiros, escenario.id, reaccion)
        return self._construir_perfil(r, entradas, retiros)

    async def aanalizar(self, respuestas: Solicitud | dict, *, prompt_sistema=None) -> Perfil:
        r, resultado = self._preparar_entradas(respuestas)
        if r is None:
            return resultado
        entradas = resultado
        activos_texto: list[str] = []
        retiros: list[tuple[str, str]] = []
        base_prompt = PROMPT if prompt_sistema is None else prompt_sistema
        usa_detalle = self._soporta_detalle(self.entrevistador) if self.entrevistador else False
        for escenario in r.escenarios:
            self._aplicar_opciones_escenario(entradas, activos_texto, escenario)
            if escenario.texto_libre and self.entrevistador:
                instrucciones = self._instrucciones_con_contexto(base_prompt, activos_texto)
                kwargs = {"incluir_detalle": True} if usa_detalle else {}
                if hasattr(self.entrevistador, "areaccionar"):
                    reaccion = await self.entrevistador.areaccionar(
                        escenario.id,
                        escenario.texto_libre,
                        instrucciones_adicionales=instrucciones,
                        **kwargs,
                    )
                else:
                    reaccion = self.entrevistador.reaccionar(
                        escenario.id,
                        escenario.texto_libre,
                        instrucciones_adicionales=instrucciones,
                        **kwargs,
                    )
                if reaccion["alerta_bienestar"]:
                    return Perfil(alerta_bienestar=True)
                self._aplicar_turno(entradas, activos_texto, retiros, escenario.id, reaccion)
        return self._construir_perfil(r, entradas, retiros)


def adaptar_perfil_csv(fila: dict) -> Solicitud:
    """Adaptador local: no realiza llamadas ni asigna valores faltantes."""
    return Solicitud(
        intereses=[x for x in fila.get("intereses", "").split(";") if x.strip()],
        fortalezas=[x for x in fila.get("fortalezas", "").split(";") if x.strip()],
        notas={k[5:]: v for k, v in fila.items() if k.startswith("nota_") and v},
        grado=fila.get("grado"),
        ciudad=fila.get("ciudad"),
        presupuesto_mensual_soles=fila.get("presupuesto_mensual_soles") or None,
        preferencia=fila.get("preferencia"),
        preocupacion=fila.get("preocupacion"),
    )
