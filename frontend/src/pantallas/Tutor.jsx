import { useEffect, useState } from "react";
import { cargarPanelTutor, USA_MOCKS } from "../services/api";

export default function Tutor({ onVolver }) {
  const [intento, setIntento] = useState(0);
  const [estado, setEstado] = useState({ tipo: "cargando", perfiles: [] });

  useEffect(() => {
    let vigente = true;

    cargarPanelTutor()
      .then((respuesta) => {
        if (!Array.isArray(respuesta?.perfiles)) {
          throw new Error("El servidor devolvió un panel de tutor inválido.");
        }
        const contratoValido = respuesta.perfiles.every(
          (perfil) =>
            perfil &&
            typeof perfil.perfil_id === "string" &&
            Array.isArray(perfil.caminos) &&
            perfil.caminos.every(
              (camino) =>
                camino &&
                typeof camino.ranking === "number" &&
                typeof camino.carrera_id === "string" &&
                typeof camino.nombre === "string" &&
                typeof camino.tipo === "string" &&
                typeof camino.opcion_para_explorar === "boolean"
            )
        );
        if (!contratoValido) {
          throw new Error("El servidor devolvió recomendaciones con un formato inválido.");
        }
        if (vigente) {
          setEstado({ tipo: "listo", perfiles: respuesta.perfiles });
        }
      })
      .catch((error) => {
        if (vigente) {
          setEstado({
            tipo: "error",
            perfiles: [],
            mensaje:
              error?.message || "No se pudo cargar el panel del tutor.",
          });
        }
      });

    return () => {
      vigente = false;
    };
  }, [intento]);

  return (
    <section className="pantalla panel-tutor" aria-labelledby="titulo-tutor">
      <header className="encabezado-tutor">
        <div>
          <span className="etiqueta-pill">Herramienta para acompañar</span>
          <h1 id="titulo-tutor">Panel del tutor</h1>
          <p className="subtitulo">
            Revisa las opciones de perfiles ficticios y úsalas como punto de
            partida para conversar. No se muestran datos personales.
          </p>
        </div>
        <button type="button" className="btn btn-secundario" onClick={onVolver}>
          Volver
        </button>
      </header>

      {USA_MOCKS && (
        <p className="aviso-simulacion" role="status">
          Modo mocks activo: estos perfiles y recomendaciones son datos de
          ejemplo, no información del backend.
        </p>
      )}

      {estado.tipo === "cargando" && (
        <div className="estado-tutor" role="status" aria-live="polite">
          <span className="spinner" aria-hidden="true" />
          <p>Cargando el panel del tutor…</p>
        </div>
      )}

      {estado.tipo === "error" && (
        <div className="estado-tutor estado-tutor-error" role="alert">
          <h2>No pudimos cargar el panel</h2>
          <p>{estado.mensaje}</p>
          <button
            type="button"
            className="btn btn-primario"
            onClick={() => {
              setEstado({ tipo: "cargando", perfiles: [] });
              setIntento((actual) => actual + 1);
            }}
          >
            Reintentar
          </button>
        </div>
      )}

      {estado.tipo === "listo" && estado.perfiles.length === 0 && (
        <div className="estado-tutor">
          <h2>Aún no hay perfiles disponibles</h2>
          <p className="subtitulo">
            El servicio no tiene perfiles de ejemplo para mostrar en este momento.
          </p>
        </div>
      )}

      {estado.tipo === "listo" && estado.perfiles.length > 0 && (
        <div className="tutor-perfiles">
          {estado.perfiles.map((perfil) => (
            <article className="tutor-perfil" key={perfil.perfil_id}>
              <header className="tutor-perfil-cabecera">
                <h2>Perfil {perfil.perfil_id}</h2>
                <span>
                  {(Array.isArray(perfil.caminos) ? perfil.caminos : []).length}{" "}
                  recomendaciones
                </span>
              </header>
              {Array.isArray(perfil.caminos) && perfil.caminos.length > 0 ? (
                <ol className="tutor-caminos">
                  {perfil.caminos.map((camino) => (
                    <li key={`${perfil.perfil_id}-${camino.carrera_id}`}>
                      <span className="tutor-ranking">
                        Recomendación {camino.ranking}
                      </span>
                      <strong>{camino.nombre}</strong>
                      <span>{camino.tipo}</span>
                      {camino.opcion_para_explorar && (
                        <span className="explorar-badge">Opción para explorar</span>
                      )}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="texto-muted">
                  Este perfil no tiene recomendaciones disponibles.
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
