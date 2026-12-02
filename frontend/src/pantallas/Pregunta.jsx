import { useEffect, useState } from "react";
import Mascota from "../components/Mascota";

const LETRAS = ["A", "B", "C", "D", "E", "F"];
const NOTAS = ["AD", "A", "B", "C", "No sé"];

export default function Pregunta({
  tipoPaso,
  escenario,
  numeroPaso,
  totalPasos,
  conteo,
  mascotaEstado,
  respuestas,
  onGuardarEscenario,
  onReaccionLibre,
  onGuardarFortalezas,
  onGuardarNotas,
  onGuardarRealidad,
  onGuardarPreocupacion,
  onAtras,
  catalogo,
  modoConversacion = false,
  conversacion = null,
  onEnviarTurno,
  estadoCargaTurno = null,
  onAvanzarHistorial,
}) {
  const respEsc = escenario
    ? respuestas.escenarios.find((item) => item.id === escenario.id) || {
        id: escenario.id,
        opciones: [],
        texto_libre: "",
        etiquetas_extra: [],
        frase_reaccion: "",
        texto_reaccionado: "",
        error_reaccion: "",
      }
    : null;

  const [enviandoReaccion, setEnviandoReaccion] = useState(false);
  const [avanzando, setAvanzando] = useState(false);
  const [pasoCarga, setPasoCarga] = useState(0);

  const turnoVista = conversacion?.turnoVista || null;
  const soloLectura = modoConversacion && Boolean(turnoVista);
  const bloqueado = soloLectura || Boolean(estadoCargaTurno);
  const opcionesSel = turnoVista?.opciones || respEsc?.opciones || [];
  const textoLibre = turnoVista?.texto_libre ?? respEsc?.texto_libre ?? "";
  const fortalezasSel = respuestas.fortalezas || [];
  const notasSel = respuestas.notas || {};
  const notasConversacion = Object.fromEntries(
    (escenario?.cursos || [])
      .filter((curso) => notasSel[curso])
      .map((curso) => [curso, notasSel[curso]])
  );

  const presupuestosCatalogo = catalogo.presupuesto || catalogo.presupuestos || [];
  const primerPres = presupuestosCatalogo[0];
  const presupuestoDefault =
    typeof primerPres === "string" ? primerPres : primerPres?.id || "";

  const realidadSel = {
    grado: respuestas.grado || "5",
    ciudad: respuestas.ciudad ?? "",
    presupuesto_rango: respuestas.presupuesto_rango || presupuestoDefault,
    preferencia: respuestas.preferencia || (catalogo.preferencias || [])[0] || "",
    se_mudaria: Boolean(respuestas.se_mudaria),
  };

  const preocupacionSel =
    respuestas.preocupacion || (catalogo.preocupaciones || [])[0] || "";

  const porcentaje = Math.round((numeroPaso / Math.max(totalPasos, 1)) * 100);
  const maxSel = escenario?.max ?? escenario?.max_seleccion ?? 2;

  useEffect(() => {
    if (!estadoCargaTurno) return undefined;
    const timer = window.setInterval(() => {
      setPasoCarga((actual) => Math.min(actual + 1, 2));
    }, 2800);
    return () => window.clearInterval(timer);
  }, [estadoCargaTurno]);

  const toggleOpcion = (opcionId) => {
    if (!escenario || bloqueado) return;
    let siguientes;
    if (opcionesSel.includes(opcionId)) {
      siguientes = opcionesSel.filter((id) => id !== opcionId);
    } else if (opcionesSel.length < maxSel) {
      siguientes = [...opcionesSel, opcionId];
    } else {
      siguientes = [...opcionesSel.slice(1), opcionId];
    }
    onGuardarEscenario(
      {
        ...(respEsc || {
          id: escenario.id,
          texto_libre: textoLibre,
          etiquetas_extra: [],
          frase_reaccion: "",
          texto_reaccionado: "",
          error_reaccion: "",
        }),
        opciones: siguientes,
        texto_libre: textoLibre,
      },
      false
    );
  };

  const handleTextoLibreChange = (valor) => {
    if (!escenario || bloqueado) return;
    const textoTrim = valor.trim();
    const mismoTextoReaccionado =
      Boolean(textoTrim) && textoTrim === (respEsc?.texto_reaccionado || "");

    onGuardarEscenario(
      {
        ...(respEsc || {
          id: escenario.id,
          opciones: opcionesSel,
          etiquetas_extra: [],
          frase_reaccion: "",
          texto_reaccionado: "",
          error_reaccion: "",
        }),
        opciones: opcionesSel,
        texto_libre: valor,
        etiquetas_extra: mismoTextoReaccionado ? respEsc?.etiquetas_extra || [] : [],
        frase_reaccion: mismoTextoReaccionado ? respEsc?.frase_reaccion || "" : "",
        texto_reaccionado: mismoTextoReaccionado ? respEsc?.texto_reaccionado || "" : "",
        atuendo: mismoTextoReaccionado ? respEsc?.atuendo ?? null : null,
        pose: mismoTextoReaccionado ? respEsc?.pose ?? null : null,
        error_reaccion: "",
      },
      false
    );
  };

  const handlePedirReaccion = async () => {
    if (
      !escenario ||
      bloqueado ||
      !textoLibre.trim() ||
      enviandoReaccion ||
      avanzando
    ) return;
    setEnviandoReaccion(true);
    try {
      if (modoConversacion) {
        await onEnviarTurno(escenario.id, opcionesSel, textoLibre.trim());
      } else {
        await onReaccionLibre(escenario.id, textoLibre.trim(), {
          ...(respEsc || { id: escenario.id, opciones: opcionesSel, etiquetas_extra: [] }),
          opciones: opcionesSel,
          texto_libre: textoLibre.trim(),
          error_reaccion: "",
        });
      }
    } finally {
      setEnviandoReaccion(false);
    }
  };

  const toggleFortaleza = (tag) => {
    const siguientes = fortalezasSel.includes(tag)
      ? fortalezasSel.filter((item) => item !== tag)
      : [...fortalezasSel, tag];
    onGuardarFortalezas(siguientes, false);
  };

  const cambiarNota = (curso, nota) => {
    if (bloqueado) return;
    const siguientes = { ...notasSel, [curso]: nota };
    onGuardarNotas(siguientes, false);
  };

  const actualizarRealidad = (campo, valor) => {
    onGuardarRealidad({ ...realidadSel, [campo]: valor }, false);
  };

  const handleSiguiente = async () => {
    if (avanzando || enviandoReaccion || estadoCargaTurno) return;

    if (tipoPaso === "escenario" && escenario) {
      if (soloLectura) {
        onAvanzarHistorial();
        return;
      }
      setAvanzando(true);
      try {
        if (modoConversacion) {
          const textoParaEnviar =
            textoLibre.trim() ||
            (escenario.entrada_retenida ? "reintentar" : "");
          if (
            !opcionesSel.length &&
            !textoParaEnviar &&
            !Object.keys(notasConversacion).length
          ) return;
          await onEnviarTurno(
            escenario.id,
            opcionesSel,
            textoParaEnviar,
            escenario.tipo_respuesta === "notas_cursos" ? notasConversacion : undefined
          );
        } else {
          await onGuardarEscenario(
            {
              ...(respEsc || {
                id: escenario.id,
                etiquetas_extra: [],
                frase_reaccion: "",
                texto_reaccionado: "",
                error_reaccion: "",
              }),
              opciones: opcionesSel,
              texto_libre: textoLibre,
            },
            true
          );
        }
      } finally {
        setAvanzando(false);
      }
      return;
    }

    if (tipoPaso === "fortalezas") {
      onGuardarFortalezas(fortalezasSel, true);
      return;
    }

    if (tipoPaso === "cursos") {
      onGuardarNotas(notasSel, true);
      return;
    }

    if (tipoPaso === "realidad") {
      onGuardarRealidad(realidadSel, true);
      return;
    }

    if (tipoPaso === "preocupaciones") {
      setAvanzando(true);
      try {
        await onGuardarPreocupacion(preocupacionSel, true);
      } finally {
        setAvanzando(false);
      }
    }
  };

  const handleOmitir = async () => {
    if (avanzando || enviandoReaccion || estadoCargaTurno) return;
    setAvanzando(true);
    try {
      await onEnviarTurno(escenario.id, [], "", undefined, true);
    } finally {
      setAvanzando(false);
    }
  };

  const handleReintentarRetenida = async () => {
    if (!escenario || avanzando || enviandoReaccion || estadoCargaTurno) return;
    setAvanzando(true);
    try {
      await onEnviarTurno(
        escenario.id,
        [],
        textoLibre.trim() || "reintentar"
      );
    } finally {
      setAvanzando(false);
    }
  };

  const esReformulacionAbierta =
    modoConversacion &&
    !soloLectura &&
    Boolean(escenario?.es_reformulacion_abierta) &&
    escenario?.permite_texto_libre !== false;
  const entradaRetenida =
    modoConversacion && !soloLectura && Boolean(escenario?.entrada_retenida);

  const renderListaOpciones = () => (
    <div className="lista-opciones">
      {(escenario?.opciones || []).map((op, idx) => {
        const activa = opcionesSel.includes(op.id);
        const letraVisible = LETRAS[idx] || op.id || idx + 1;
        return (
          <button
            key={op.id || idx}
            type="button"
            aria-pressed={activa}
            disabled={bloqueado}
            className={`opcion-card ${activa ? "seleccionada" : ""}`}
            onClick={() => toggleOpcion(op.id)}
          >
            <span className="opcion-letra">{letraVisible}</span>
            <span>{op.texto}</span>
          </button>
        );
      })}
    </div>
  );

  const renderBloqueTextoLibre = () =>
    escenario?.permite_texto_libre !== false && (
      <div className="bloque-otra">
        <label htmlFor={`otra-${escenario.id}`}>
          {esReformulacionAbierta ? "Tu respuesta" : "Otra (escribe con tus palabras)"}
        </label>
        <div className="otra-fila">
          <input
            id={`otra-${escenario.id}`}
            type="text"
            maxLength={1000}
            value={textoLibre}
            readOnly={bloqueado}
            onChange={(e) => handleTextoLibreChange(e.target.value)}
            placeholder={
              esReformulacionAbierta
                ? "Cuéntalo brevemente con tus palabras..."
                : "Si ninguna opción encaja exacto, cuéntalo aquí..."
            }
          />
          <button
            type="button"
            className="btn btn-secundario"
            disabled={!textoLibre.trim() || enviandoReaccion || avanzando || Boolean(estadoCargaTurno)}
            onClick={handlePedirReaccion}
          >
            {enviandoReaccion
              ? "Enviando..."
              : modoConversacion
                ? "Enviar a Rumbo"
                : "Reaccionar"}
          </button>
        </div>

        {respEsc?.frase_reaccion && (
          <p className="burbuja-reaccion" role="status">
            {respEsc.frase_reaccion}
          </p>
        )}

        {respEsc?.error_reaccion && (
          <p className="aviso-error-reaccion" role="alert">
            {respEsc.error_reaccion}
          </p>
        )}
      </div>
    );

  const enunciadoEscenario =
    escenario?.texto || escenario?.titulo || "Pregunta sin enunciado";
  const historialConversacion = conversacion?.historial || [];
  const respuestaRumbo =
    turnoVista?.duda_resuelta ||
    turnoVista?.reaccion_rumbo ||
    conversacion?.duda_resuelta ||
    conversacion?.reaccion_rumbo ||
    "";
  const mensajesCarga = estadoCargaTurno === "orientando"
    ? [
        "Rumbo está conectando tus respuestas con opciones para explorar…",
        "Estamos preparando las recomendaciones finales…",
        "La orientación puede tardar un momento; conservamos tus respuestas.",
      ]
    : [
        "Rumbo está revisando tu respuesta…",
        "Estamos preparando la siguiente pregunta…",
        "La respuesta puede tardar un momento; no hace falta enviarla otra vez.",
      ];

  return (
    <section className="pantalla entrevista">
      <div className="barra-progreso-wrap">
        <div className="barra-progreso-info">
          <span>
            Paso {numeroPaso} de {totalPasos}
          </span>
          <span>{porcentaje}%</span>
        </div>
        <div className="barra-progreso" aria-hidden="true">
          <div className="barra-progreso-fill" style={{ width: `${porcentaje}%` }} />
        </div>
      </div>

      <div className="layout-entrevista">
        <aside className="panel-mascota">
          <Mascota
            atuendo={mascotaEstado?.atuendo ?? null}
            pose={mascotaEstado?.pose ?? "neutro"}
            conteo={conteo}
            size={300}
          />
          <p className="mascota-ayuda">
            Rumbo cambia de estilo al avanzar. Puedes retroceder cuando quieras.
          </p>
        </aside>

        <div className="contenido-paso">
          {tipoPaso === "escenario" && escenario && (
            <>
              <div className="dialogo-rumbo">
                {respuestaRumbo && (
                  <p className="respuesta-rumbo" role="status">{respuestaRumbo}</p>
                )}
                <h2>{enunciadoEscenario}</h2>
                {escenario.situacion && <p>{escenario.situacion}</p>}
              </div>
              {modoConversacion && historialConversacion.length > 0 && (
                <details className="historial-conversacion">
                  <summary>Ver conversación anterior ({historialConversacion.length})</summary>
                  <ol>
                    {historialConversacion.map((turno, indice) => (
                      <li key={`${turno.pregunta_id}-${indice}`}>
                        <p><strong>Rumbo:</strong> {turno.pregunta}</p>
                        {turno.respuesta && (
                          <p><strong>Tú:</strong> {turno.respuesta}</p>
                        )}
                        {turno.reaccion_rumbo && (
                          <p><strong>Rumbo:</strong> {turno.reaccion_rumbo}</p>
                        )}
                        {turno.duda_resuelta && (
                          <p><strong>Aclaración:</strong> {turno.duda_resuelta}</p>
                        )}
                        {turno.transicion && <p>{turno.transicion}</p>}
                      </li>
                    ))}
                  </ol>
                </details>
              )}
              <p className="instruccion">
                {escenario.tipo_respuesta === "notas_cursos"
                  ? soloLectura
                    ? "Notas registradas"
                    : "Indica tus notas en los cursos que quieras; también puedes elegir “No sé” u omitir."
                  : soloLectura
                    ? "Respuesta registrada"
                    : esReformulacionAbierta
                      ? "Pregunta abierta para ayudarte a responder con tus palabras."
                      : `Elige hasta ${maxSel} opciones (${opcionesSel.length}/${maxSel} marcadas)`}
                {soloLectura || escenario.permite_texto_libre === false || esReformulacionAbierta
                  ? ""
                  : " o escribe tu propia respuesta."}
              </p>

              {entradaRetenida && (
                <div className="aviso-error-reaccion aviso-entrada-retenida" role="alert">
                  <p>
                    Rumbo conservó tu respuesta anterior ante un fallo técnico temporal. Puedes reintentar enviarla, editar tu frase, elegir una opción u omitir esta pregunta.
                  </p>
                  <button
                    type="button"
                    className="btn btn-secundario btn-reintento-retenida"
                    disabled={avanzando || enviandoReaccion || Boolean(estadoCargaTurno)}
                    onClick={handleReintentarRetenida}
                  >
                    Reintentar envío
                  </button>
                </div>
              )}

              {escenario.tipo_respuesta === "notas_cursos" ? (
                <div className="cursos-lista">
                  {(escenario.cursos || []).map((curso) => {
                    const actual = (turnoVista?.notas || notasSel)[curso] || "";
                    return (
                      <div key={curso} className="curso-fila">
                        <span className="curso-nombre">{curso}</span>
                        <div className="notas-grupo">
                          {(escenario.escala || NOTAS).map((nota) => (
                            <button
                              key={nota}
                              type="button"
                              aria-pressed={actual === nota}
                              className={`nota-btn ${actual === nota ? "activa" : ""}`}
                              disabled={bloqueado}
                              onClick={() => cambiarNota(curso, nota)}
                            >
                              {nota}
                            </button>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : esReformulacionAbierta ? (
                <>
                  {renderBloqueTextoLibre()}
                  {(escenario.opciones || []).length > 0 && (
                    <details className="alternativas-originales">
                      <summary>
                        O elegir entre las alternativas del escenario original ({escenario.opciones.length})
                      </summary>
                      {renderListaOpciones()}
                    </details>
                  )}
                </>
              ) : (
                <>
                  {renderListaOpciones()}
                  {renderBloqueTextoLibre()}
                </>
              )}
            </>
          )}

          {tipoPaso === "fortalezas" && (
            <>
              <h2>¿Qué se te da mejor o disfrutas hacer?</h2>
              <p className="instruccion">Marca una o varias fortalezas.</p>
              <div className="chips-grid">
                {(catalogo.fortalezas || []).map((tag) => {
                  const activa = fortalezasSel.includes(tag);
                  return (
                    <button
                      key={tag}
                      type="button"
                      aria-pressed={activa}
                      className={`chip ${activa ? "activo" : ""}`}
                      onClick={() => toggleFortaleza(tag)}
                    >
                      {tag}
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {tipoPaso === "cursos" && (
            <>
              <h2>¿Cómo vas en tus cursos referenciales?</h2>
              <p className="instruccion">
                Selecciona tu nivel habitual en cada curso (dato referencial).
              </p>
              <div className="cursos-lista">
                {(catalogo.cursos || []).map((curso) => {
                  const actual = notasSel[curso] || "A";
                  return (
                    <div key={curso} className="curso-fila">
                      <span className="curso-nombre">{curso}</span>
                      <div className="notas-grupo">
                        {NOTAS.map((nota) => (
                          <button
                            key={nota}
                            type="button"
                            aria-pressed={actual === nota}
                            className={`nota-btn ${actual === nota ? "activa" : ""}`}
                            onClick={() => cambiarNota(curso, nota)}
                          >
                            {nota}
                          </button>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {tipoPaso === "realidad" && (
            <>
              <h2>Tu realidad actual y preferencias</h2>
              <p className="instruccion">
                Esto ayuda a contrastar opciones y costos referenciales sin juicios.
              </p>

              <div className="realidad-grid">
                <div className="campo-form">
                  <label htmlFor="campo-grado">Grado de secundaria</label>
                  <select
                    id="campo-grado"
                    value={realidadSel.grado}
                    onChange={(e) => actualizarRealidad("grado", e.target.value)}
                  >
                    <option value="4">4.° de secundaria</option>
                    <option value="5">5.° de secundaria</option>
                  </select>
                </div>

                <div className="campo-form">
                  <label htmlFor="campo-ciudad">Ciudad o región referencial</label>
                  <input
                    id="campo-ciudad"
                    type="text"
                    value={realidadSel.ciudad}
                    onChange={(e) => actualizarRealidad("ciudad", e.target.value)}
                    placeholder="Ej. Lima, Arequipa, Trujillo, Cusco..."
                  />
                </div>

                <div className="campo-form">
                  <label htmlFor="campo-presupuesto">Rango de pensión mensual referencial</label>
                  <select
                    id="campo-presupuesto"
                    value={realidadSel.presupuesto_rango}
                    onChange={(e) => actualizarRealidad("presupuesto_rango", e.target.value)}
                  >
                    {presupuestosCatalogo.map((pres) => {
                      const valor = typeof pres === "string" ? pres : pres.id;
                      const etiqueta = typeof pres === "string" ? pres : pres.texto;
                      return (
                        <option key={valor} value={valor}>
                          {etiqueta}
                        </option>
                      );
                    })}
                  </select>
                </div>

                <div className="campo-form">
                  <label htmlFor="campo-preferencia">Tipo de formación preferida</label>
                  <select
                    id="campo-preferencia"
                    value={realidadSel.preferencia}
                    onChange={(e) => actualizarRealidad("preferencia", e.target.value)}
                  >
                    {(catalogo.preferencias || []).map((pref) => (
                      <option key={pref} value={pref}>
                        {pref}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <label className="checkbox-fila">
                <input
                  type="checkbox"
                  checked={realidadSel.se_mudaria}
                  onChange={(e) => actualizarRealidad("se_mudaria", e.target.checked)}
                />
                <span>Estoy abierto(a) a evaluar estudiar en otra ciudad si hace falta</span>
              </label>
            </>
          )}

          {tipoPaso === "preocupaciones" && (
            <>
              <h2>¿Qué es lo que más te inquieta hoy?</h2>
              <p className="instruccion">
                Elige la preocupación principal para darte una respuesta directa al final.
              </p>
              <div className="lista-opciones">
                {(catalogo.preocupaciones || []).map((preoc, idx) => {
                  const activa = preocupacionSel === preoc;
                  return (
                    <button
                      key={preoc}
                      type="button"
                      aria-pressed={activa}
                      className={`opcion-card ${activa ? "seleccionada" : ""}`}
                      onClick={() => onGuardarPreocupacion(preoc, false)}
                    >
                      <span className="opcion-letra">{LETRAS[idx] || idx + 1}</span>
                      <span>{preoc}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

        </div>
      </div>
      {estadoCargaTurno && (
        <p className="estado-envio-turno" role="status" aria-live="polite">
          <span className="spinner" aria-hidden="true" />
          {mensajesCarga[pasoCarga]}
        </p>
      )}
      <div className="navegacion-pasos">
        <button
          type="button"
          className="btn btn-secundario"
          disabled={avanzando || Boolean(estadoCargaTurno)}
          onClick={onAtras}
        >
          Atrás
        </button>
        <button
          type="button"
          className="btn btn-primario"
          disabled={
            avanzando ||
            enviandoReaccion ||
            Boolean(estadoCargaTurno) ||
              (modoConversacion &&
              !soloLectura &&
              tipoPaso === "escenario" &&
              !entradaRetenida &&
              !opcionesSel.length &&
              !textoLibre.trim() &&
              !Object.keys(notasConversacion).length)
          }
          onClick={handleSiguiente}
        >
          {avanzando
            ? "Procesando..."
            : tipoPaso === "preocupaciones"
              ? "Ver mis opciones"
              : modoConversacion
                ? soloLectura
                  ? "Siguiente"
                  : "Enviar respuesta"
                : "Siguiente"}
        </button>
        {modoConversacion && !soloLectura && tipoPaso === "escenario" && (
          <button
            type="button"
            className="btn btn-secundario"
            disabled={avanzando || enviandoReaccion || Boolean(estadoCargaTurno)}
            onClick={handleOmitir}
          >
            Omitir pregunta
          </button>
        )}
      </div>
    </section>
  );
}
