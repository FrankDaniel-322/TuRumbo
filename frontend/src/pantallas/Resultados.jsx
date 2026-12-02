import { useState } from "react";
import Mascota from "../components/Mascota";
import TarjetaCamino from "./TarjetaCamino";
import VistaFamilia from "./VistaFamilia";

export default function Resultados({
  datos,
  onReiniciar,
  onReintentar,
  onContinuarAclaracion,
}) {
  const caminos = Array.isArray(datos?.caminos) ? datos.caminos : [];
  const [indiceActivo, setIndiceActivo] = useState(0);
  const [pestana, setPestana] = useState("tarjeta");
  const [enviandoAclaracion, setEnviandoAclaracion] = useState(false);
  const [ocultarAclaracion, setOcultarAclaracion] = useState(false);
  const [errorAclaracion, setErrorAclaracion] = useState("");
  const [opcionAclaracion, setOpcionAclaracion] = useState("");

  if (!datos) {
    return (
      <section className="pantalla resultados">
        <h2>Sin resultados disponibles</h2>
        <p className="subtitulo">
          No se recibió información de orientación en este momento.
        </p>
        <div className="acciones-finales">
          <button type="button" className="btn btn-primario" onClick={onReiniciar}>
            Volver al inicio
          </button>
        </div>
      </section>
    );
  }

  const caminoActual = caminos[indiceActivo] || caminos[0] || null;
  const esSimulacion = datos.es_simulacion === true;
  const esCatalogoSintetico =
    caminos.length > 0 &&
    caminos.every((camino) => camino.carrera_id?.match(/^(LAB-|SYN-)/));
  const verificado = !esSimulacion && datos.verificado === true;
  const noVerificadoReal = !esSimulacion && !verificado;
  const aclaracion = datos.aclaracion;
  const enviarAclaracion = async (payload) => {
    if (!onContinuarAclaracion || enviandoAclaracion) return;
    setEnviandoAclaracion(true);
    setErrorAclaracion("");
    try {
      await onContinuarAclaracion(payload);
      setOpcionAclaracion("");
      if (payload.omitir) setOcultarAclaracion(true);
    } catch (error) {
      if (error?.status === 409 || error?.status === 410) {
        setOcultarAclaracion(true);
        setErrorAclaracion(
          "La aclaración ya no está disponible. Conservamos los últimos resultados verificados."
        );
      } else {
        setErrorAclaracion(
          error?.message || "No se pudo enviar la respuesta. Puedes intentarlo otra vez."
        );
      }
    } finally {
      setEnviandoAclaracion(false);
    }
  };

  return (
    <section className="pantalla resultados">
      <div className="encabezado-resultados">
        <span className="etiqueta-pill">
          {esSimulacion ? "Ejemplo simulado (offline)" : "Opciones para explorar"}
        </span>
        <h2>
          {noVerificadoReal
            ? "Opciones referenciales del catálogo"
            : datos.intro || "Opciones para explorar"}
        </h2>
        {!noVerificadoReal && datos.perfil?.resumen && (
          <p className="subtitulo">{datos.perfil.resumen}</p>
        )}
      </div>

      {esSimulacion && (
        <div className="aviso-simulacion" role="status">
          <strong>Modo simulación (sin conexión al backend):</strong>{" "}
          {datos.aviso_verificacion ||
            "Estás viendo un ejemplo demostrativo offline. No corresponde a una evaluación real de tus respuestas."}
        </div>
      )}

      {noVerificadoReal && (
        <div className="aviso-verificacion" role="status">
          <strong>Resultado no verificado:</strong>{" "}
          {datos.aviso_verificacion ||
            "Las explicaciones generadas por IA no pasaron la verificación automática, por eso se ocultaron y solo se muestran los datos estructurados del catálogo."}
        </div>
      )}

      {datos.es_banco_demo && !esSimulacion && (
        <div className="aviso-verificacion" role="status">
          {esCatalogoSintetico
            ? "Catálogo sintético independiente: estas opciones ficticias no corresponden al catálogo Manantial."
            : "Este recorrido usó el banco provisional de preguntas de demostración."}
        </div>
      )}

      {esCatalogoSintetico && !esSimulacion && !datos.es_banco_demo && (
        <div className="aviso-verificacion" role="status">
          Catálogo sintético independiente: estas opciones ficticias no corresponden
          al catálogo Manantial.
        </div>
      )}

      {caminos.length > 0 && (
        <p className="resumen-recomendaciones">
          {caminos.length === 3
            ? "Estas son tus tres opciones para explorar; no son una decisión definitiva."
            : `Tienes ${caminos.length} ${caminos.length === 1 ? "opción" : "opciones"} para explorar; no son una decisión definitiva.`}
        </p>
      )}

      <div className="layout-resultados">
        <aside className="probador-atuendo">
          <Mascota
            atuendo={caminoActual?.atuendo || null}
            area={caminoActual?.area || null}
            pose="celebra"
            size={190}
          />
          <p className="probador-titulo">Explora tus recomendaciones</p>
          <div className="selector-caminos" aria-label="Recomendaciones disponibles">
            {caminos.map((cam, idx) => (
              <button
                key={cam.carrera_id || idx}
                type="button"
                aria-label={`Recomendación ${cam.ranking ?? idx + 1}: ${cam.nombre || cam.carrera || "opción para explorar"}`}
                className={`camino-btn ${idx === indiceActivo ? "activo" : ""}`}
                onClick={() => {
                  setIndiceActivo(idx);
                  setPestana("tarjeta");
                }}
              >
                {cam.ranking != null && (
                  <span className="ranking-badge">
                    Orden informado #{cam.ranking}
                  </span>
                )}
                {(cam.nombre || cam.carrera) && (
                  <span className="camino-nombre">{cam.nombre || cam.carrera}</span>
                )}
                {cam.tipo && <span className="camino-area">{cam.tipo}</span>}
              </button>
            ))}
          </div>
        </aside>

        <div>
          <div className="tabs-resultados" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={pestana === "tarjeta"}
              className={`tab-btn ${pestana === "tarjeta" ? "activa" : ""}`}
              onClick={() => setPestana("tarjeta")}
            >
              Detalle del camino
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={pestana === "familia"}
              className={`tab-btn ${pestana === "familia" ? "activa" : ""}`}
              onClick={() => setPestana("familia")}
            >
              Vista para familia
            </button>
          </div>

          {pestana === "familia" ? (
            <VistaFamilia
              familia={datos.familia}
              noVerificado={noVerificadoReal}
              esSimulacion={esSimulacion}
            />
          ) : (
            <TarjetaCamino
              camino={caminoActual}
              ocultarExplicacion={noVerificadoReal}
            />
          )}

          {!noVerificadoReal && datos.respuesta_preocupacion && (
            <div className="caja-preocupacion">
              <h3>Sobre tu preocupación principal</h3>
              <p>{datos.respuesta_preocupacion}</p>
            </div>
          )}

          {!noVerificadoReal && datos.comparacion && (
            <div className="caja-comparacion">
              <h3>Comparación</h3>
              <p>{datos.comparacion}</p>
            </div>
          )}

          {datos.cierre && !noVerificadoReal && (
            <p className="cierre-orientacion">{datos.cierre}</p>
          )}
        </div>
      </div>

      {aclaracion?.necesita_aclaracion === true &&
        aclaracion.finalizada !== true &&
        !ocultarAclaracion && (
        <section className="tarjeta-aclaracion" aria-labelledby="titulo-aclaracion">
          <h2 id="titulo-aclaracion">Aclaraciones (0–3 preguntas)</h2>
          {aclaracion.pregunta_aclaracion && (
            <p>{aclaracion.pregunta_aclaracion}</p>
          )}
          {aclaracion.preguntas_realizadas != null &&
            aclaracion.max_preguntas != null && (
              <p className="progreso-aclaracion">
                Pregunta {aclaracion.preguntas_realizadas} de {aclaracion.max_preguntas}
              </p>
            )}
          <div className="lista-opciones">
            {(aclaracion.opciones_aclaracion || []).map((opcion) => (
              <button
                key={opcion.id}
                type="button"
                aria-pressed={opcionAclaracion === opcion.id}
                className={`opcion-card ${opcionAclaracion === opcion.id ? "seleccionada" : ""}`}
                disabled={enviandoAclaracion}
                onClick={() => setOpcionAclaracion(opcion.id)}
              >
                {opcion.etiqueta}
              </button>
            ))}
          </div>
          {errorAclaracion && (
            <p className="aviso-error-reaccion" role="alert">
              {errorAclaracion}
            </p>
          )}
          <div className="acciones-aclaracion">
            <button
              type="button"
              className="btn btn-primario"
              disabled={!opcionAclaracion || enviandoAclaracion}
              onClick={() =>
                enviarAclaracion({
                  pregunta_id: aclaracion.pregunta_id,
                  opcion_id: opcionAclaracion,
                })
              }
            >
              {enviandoAclaracion ? "Enviando..." : "Responder"}
            </button>
            <button
              type="button"
              className="btn btn-secundario"
              disabled={enviandoAclaracion}
              onClick={() =>
                enviarAclaracion({
                  pregunta_id: aclaracion.pregunta_id,
                  omitir: true,
                })
              }
            >
              Omitir
            </button>
          </div>
        </section>
      )}
      {errorAclaracion && ocultarAclaracion && (
        <p className="aviso-verificacion" role="status">{errorAclaracion}</p>
      )}

      <div className="acciones-finales">
        {noVerificadoReal && onReintentar && (
          <button type="button" className="btn btn-primario" onClick={onReintentar}>
            Reintentar orientación
          </button>
        )}
        <button type="button" className="btn btn-secundario" onClick={onReiniciar}>
          Hacer otra entrevista
        </button>
      </div>
    </section>
  );
}
