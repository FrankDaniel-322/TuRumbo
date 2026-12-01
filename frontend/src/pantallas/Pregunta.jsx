import { useEffect, useState } from "react";
import Mascota from "../components/Mascota";

const LETRAS = ["A", "B", "C", "D", "E", "F"];
const NOTAS = ["AD", "A", "B", "C"];

export default function Pregunta({
  tipoPaso,
  escenario,
  numeroPaso,
  totalPasos,
  conteo,
  respuestas,
  onGuardarEscenario,
  onReaccionLibre,
  onGuardarFortalezas,
  onGuardarNotas,
  onGuardarRealidad,
  onGuardarPreocupacion,
  onAtras,
  catalogo,
}) {
  const respEsc = escenario
    ? respuestas.escenarios.find((item) => item.id === escenario.id) || {
        id: escenario.id,
        opciones: [],
        texto_libre: "",
        etiquetas_extra: [],
        frase_reaccion: "",
      }
    : null;

  const [opcionesSel, setOpcionesSel] = useState(respEsc?.opciones || []);
  const [textoLibre, setTextoLibre] = useState(respEsc?.texto_libre || "");
  const [enviandoReaccion, setEnviandoReaccion] = useState(false);

  const [fortalezasSel, setFortalezasSel] = useState(respuestas.fortalezas || []);
  const [notasSel, setNotasSel] = useState(respuestas.notas || {});
  const [realidadSel, setRealidadSel] = useState({
    ...respuestas,
  });
  const [preocupacionSel, setPreocupacionSel] = useState(
    respuestas.preocupacion || (catalogo.preocupaciones || [])[0] || ""
  );

  useEffect(() => {
    if (tipoPaso === "escenario" && escenario) {
      const actual = respuestas.escenarios.find((item) => item.id === escenario.id);
      setOpcionesSel(actual?.opciones || []);
      setTextoLibre(actual?.texto_libre || "");
      setEnviandoReaccion(false);
    } else if (tipoPaso === "fortalezas") {
      setFortalezasSel(respuestas.fortalezas || []);
    } else if (tipoPaso === "cursos") {
      setNotasSel(respuestas.notas || {});
    } else if (tipoPaso === "realidad") {
      setRealidadSel({ ...respuestas });
    } else if (tipoPaso === "preocupaciones") {
      setPreocupacionSel(respuestas.preocupacion || (catalogo.preocupaciones || [])[0] || "");
    }
  }, [tipoPaso, escenario?.id, respuestas, catalogo.preocupaciones]);

  const porcentaje = Math.round((numeroPaso / Math.max(totalPasos, 1)) * 100);
  const maxSel = escenario?.max ?? escenario?.max_seleccion ?? 2;

  const toggleOpcion = (opcionId) => {
    if (!escenario) return;
    let siguientes;
    if (opcionesSel.includes(opcionId)) {
      siguientes = opcionesSel.filter((id) => id !== opcionId);
    } else if (opcionesSel.length < maxSel) {
      siguientes = [...opcionesSel, opcionId];
    } else {
      siguientes = [...opcionesSel.slice(1), opcionId];
    }
    setOpcionesSel(siguientes);
    onGuardarEscenario(
      {
        ...(respEsc || {
          id: escenario.id,
          texto_libre: textoLibre,
          etiquetas_extra: [],
          frase_reaccion: "",
        }),
        opciones: siguientes,
        texto_libre: textoLibre,
      },
      false
    );
  };

  const handleTextoLibreChange = (valor) => {
    setTextoLibre(valor);
    if (!escenario) return;
    onGuardarEscenario(
      {
        ...(respEsc || {
          id: escenario.id,
          opciones: opcionesSel,
          etiquetas_extra: [],
          frase_reaccion: "",
        }),
        opciones: opcionesSel,
        texto_libre: valor,
        etiquetas_extra: valor.trim() ? respEsc?.etiquetas_extra || [] : [],
      },
      false
    );
  };

  const handlePedirReaccion = async () => {
    if (!escenario || !textoLibre.trim() || enviandoReaccion) return;
    setEnviandoReaccion(true);
    try {
      await onReaccionLibre(escenario.id, textoLibre.trim(), {
        ...(respEsc || { id: escenario.id, opciones: opcionesSel, etiquetas_extra: [] }),
        opciones: opcionesSel,
        texto_libre: textoLibre.trim(),
      });
    } finally {
      setEnviandoReaccion(false);
    }
  };

  const toggleFortaleza = (tag) => {
    const siguientes = fortalezasSel.includes(tag)
      ? fortalezasSel.filter((item) => item !== tag)
      : [...fortalezasSel, tag];
    setFortalezasSel(siguientes);
    onGuardarFortalezas(siguientes, false);
  };

  const cambiarNota = (curso, nota) => {
    const siguientes = { ...notasSel, [curso]: nota };
    setNotasSel(siguientes);
    onGuardarNotas(siguientes, false);
  };

  const actualizarRealidad = (campo, valor) => {
    const siguiente = { ...realidadSel, [campo]: valor };
    setRealidadSel(siguiente);
    onGuardarRealidad(siguiente, false);
  };

  const handleSiguiente = () => {
    if (tipoPaso === "escenario" && escenario) {
      onGuardarEscenario(
        {
          ...(respEsc || {
            id: escenario.id,
            etiquetas_extra: [],
            frase_reaccion: "",
          }),
          opciones: opcionesSel,
          texto_libre: textoLibre,
        },
        true
      );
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
      onGuardarPreocupacion(preocupacionSel, true);
    }
  };

  const enunciadoEscenario =
    escenario?.texto || escenario?.titulo || "Pregunta sin enunciado";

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
          <Mascota conteo={conteo} size={190} />
          <p className="mascota-ayuda">
            Rumbo ajusta sus pistas según lo que marcas y puedes retroceder cuando quieras.
          </p>
        </aside>

        <div className="contenido-paso">
          {tipoPaso === "escenario" && escenario && (
            <>
              <h2>{enunciadoEscenario}</h2>
              {escenario.situacion && (
                <p className="instruccion">{escenario.situacion}</p>
              )}
              <p className="instruccion">
                Elige hasta {maxSel} opciones ({opcionesSel.length}/{maxSel} marcadas) o escribe tu propia respuesta.
              </p>

              <div className="lista-opciones">
                {(escenario.opciones || []).map((op, idx) => {
                  const activa = opcionesSel.includes(op.id);
                  const letraVisible = LETRAS[idx] || op.id || idx + 1;
                  return (
                    <button
                      key={op.id || idx}
                      type="button"
                      aria-pressed={activa}
                      className={`opcion-card ${activa ? "seleccionada" : ""}`}
                      onClick={() => toggleOpcion(op.id)}
                    >
                      <span className="opcion-letra">{letraVisible}</span>
                      <span>{op.texto}</span>
                    </button>
                  );
                })}
              </div>

              <div className="bloque-otra">
                <label htmlFor={`otra-${escenario.id}`}>Otra (escribe con tus palabras)</label>
                <div className="otra-fila">
                  <input
                    id={`otra-${escenario.id}`}
                    type="text"
                    value={textoLibre}
                    onChange={(e) => handleTextoLibreChange(e.target.value)}
                    placeholder="Si ninguna opción encaja exacto, cuéntalo aquí..."
                  />
                  <button
                    type="button"
                    className="btn btn-secundario"
                    disabled={!textoLibre.trim() || enviandoReaccion}
                    onClick={handlePedirReaccion}
                  >
                    {enviandoReaccion ? "Leyendo..." : "Reaccionar"}
                  </button>
                </div>

                {respEsc?.frase_reaccion && (
                  <p className="burbuja-reaccion" role="status">
                    {respEsc.frase_reaccion}
                  </p>
                )}
              </div>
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

              <div className="campo-form">
                <label htmlFor="campo-ciudad">Ciudad o región referencial</label>
                <input
                  id="campo-ciudad"
                  type="text"
                  value={realidadSel.ciudad || ""}
                  onChange={(e) => actualizarRealidad("ciudad", e.target.value)}
                  placeholder="Ej. Lima, Arequipa, Trujillo, Cusco..."
                />
              </div>

              <div className="campo-form">
                <label htmlFor="campo-presupuesto">Rango de pensión mensual referencial</label>
                <select
                  id="campo-presupuesto"
                  value={realidadSel.presupuesto_rango || ""}
                  onChange={(e) => actualizarRealidad("presupuesto_rango", e.target.value)}
                >
                  {(catalogo.presupuestos || catalogo.presupuesto || []).map((pres) => {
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
                  value={realidadSel.preferencia || ""}
                  onChange={(e) => actualizarRealidad("preferencia", e.target.value)}
                >
                  {(catalogo.preferencias || []).map((pref) => (
                    <option key={pref} value={pref}>
                      {pref}
                    </option>
                  ))}
                </select>
              </div>

              <label className="checkbox-fila">
                <input
                  type="checkbox"
                  checked={Boolean(realidadSel.se_mudaria)}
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
                      onClick={() => {
                        setPreocupacionSel(preoc);
                        onGuardarPreocupacion(preoc, false);
                      }}
                    >
                      <span className="opcion-letra">{LETRAS[idx] || idx + 1}</span>
                      <span>{preoc}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

          <div className="navegacion-pasos">
            <button type="button" className="btn btn-secundario" onClick={onAtras}>
              Atrás
            </button>
            <button type="button" className="btn btn-primario" onClick={handleSiguiente}>
              {tipoPaso === "preocupaciones" ? "Ver mis 3 caminos" : "Siguiente"}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}