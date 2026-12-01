import { useEffect, useState } from "react";
import Mascota from "../components/Mascota";
import TarjetaCamino from "./TarjetaCamino";
import VistaFamilia from "./VistaFamilia";

export default function Resultados({ datos, onReiniciar }) {
  const caminos = Array.isArray(datos?.caminos) ? datos.caminos : [];
  const [indiceActivo, setIndiceActivo] = useState(0);
  const [pestana, setPestana] = useState("tarjeta");

  useEffect(() => {
    setIndiceActivo(0);
    setPestana("tarjeta");
  }, [datos]);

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
  const verificado = datos.verificado === true;

  return (
    <section className="pantalla resultados">
      <div className="encabezado-resultados">
        <span className="etiqueta-pill">Tus 3 opciones sugeridas</span>
        <h2>{datos.intro || "Aquí tienes 3 caminos para explorar"}</h2>
        {datos.perfil?.resumen && (
          <p className="subtitulo">{datos.perfil.resumen}</p>
        )}
      </div>

      {!verificado && (
        <div className="aviso-verificacion" role="status">
          <strong>Aviso de verificación:</strong>{" "}
          {datos.aviso_verificacion ||
            "Esta respuesta no está verificada o proviene de una simulación; revísala con criterio."}
        </div>
      )}

      <div className="layout-resultados">
        <aside className="probador-atuendo">
          <Mascota atuendo={caminoActual?.atuendo || null} size={190} />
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
                <span className="camino-area">{cam.tipo || "Dato no disponible"}</span>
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
            <VistaFamilia familia={datos.familia} />
          ) : (
            <TarjetaCamino camino={caminoActual} />
          )}

          {datos.respuesta_preocupacion && (
            <div className="caja-preocupacion">
              <h3>Sobre tu preocupación principal</h3>
              <p>{datos.respuesta_preocupacion}</p>
            </div>
          )}

          {datos.comparacion && (
            <div className="caja-comparacion">
              <h3>Comparación</h3>
              <p>{datos.comparacion}</p>
            </div>
          )}

          <p className="cierre-orientacion">
            {datos.cierre || "Esta herramienta orienta, no decide."}
          </p>
        </div>
      </div>

      <div className="acciones-finales">
        <button type="button" className="btn btn-secundario" onClick={onReiniciar}>
          Hacer otra entrevista
        </button>
      </div>
    </section>
  );
}