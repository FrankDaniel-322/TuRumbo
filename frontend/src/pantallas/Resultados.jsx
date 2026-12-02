import { useState } from "react";
import Mascota from "../components/Mascota";
import TarjetaCamino from "./TarjetaCamino";
import VistaFamilia from "./VistaFamilia";

export default function Resultados({ datos, onReiniciar, onReintentar }) {
  const caminos = Array.isArray(datos?.caminos) ? datos.caminos : [];
  const [indiceActivo, setIndiceActivo] = useState(0);
  const [pestana, setPestana] = useState("tarjeta");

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
  const verificado = !esSimulacion && datos.verificado === true;
  const noVerificadoReal = !esSimulacion && !verificado;

  return (
    <section className="pantalla resultados">
      <div className="encabezado-resultados">
        <span className="etiqueta-pill">
          {esSimulacion ? "Ejemplo simulado (offline)" : "Tus 3 opciones sugeridas"}
        </span>
        <h2>
          {noVerificadoReal
            ? "Opciones referenciales del catálogo"
            : datos.intro || "Aquí tienes 3 caminos para explorar"}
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

      <div className="layout-resultados">
        <aside className="probador-atuendo">
          <Mascota
            atuendo={caminoActual?.atuendo || null}
            pose="celebra"
            size={190}
          />
          <p className="probador-titulo">Probar atuendo por camino:</p>
          <div className="selector-caminos">
            {caminos.map((cam, idx) => (
              <button
                key={cam.carrera_id || idx}
                type="button"
                className={`camino-btn ${idx === indiceActivo ? "activo" : ""}`}
                onClick={() => {
                  setIndiceActivo(idx);
                  setPestana("tarjeta");
                }}
              >
                <span className="ranking-badge">Opción #{cam.ranking || idx + 1}</span>
                <span className="camino-nombre">{cam.carrera}</span>
                <span className="camino-area">{cam.tipo || "No tengo ese dato"}</span>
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

          <p className="cierre-orientacion">
            {noVerificadoReal
              ? "Esta herramienta orienta, no decide."
              : datos.cierre || "Esta herramienta orienta, no decide."}
          </p>
        </div>
      </div>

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
