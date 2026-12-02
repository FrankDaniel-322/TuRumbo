import { useEffect, useRef, useState } from "react";
import rumboSaluda from "../assets/mascota/rumbo_saluda.png";
import pasoUno from "../assets/landing/1-Photoroom.png";
import pasoDos from "../assets/landing/2-Photoroom.png";
import pasoTres from "../assets/landing/3-Photoroom.png";
import pasoCuatro from "../assets/landing/4-Photoroom.png";

const IMAGENES_LANDING = [pasoUno, pasoDos, pasoTres, pasoCuatro];

const PERFILES_DEMO = [
  { id: "P01", etiqueta: "P01", titulo: "Perfil tecnológico / lógico" },
  { id: "P03", etiqueta: "P03", titulo: "Perfil creativo / diseño" },
  { id: "P08", etiqueta: "P08", titulo: "Perfil social / comunitario" },
  { id: "P10", etiqueta: "P10", titulo: "Perfil exploratorio / indecisión" },
];

export default function Bienvenida({
  onIniciar,
  onContinuar,
  onDemo,
  cargandoDemo,
  puedeContinuar,
  mensajeSesionExpirada,
}) {
  const heroRef = useRef(null);
  const bloquesLandingRef = useRef([]);
  const bloqueDemoRef = useRef(null);
  const direccionScrollRef = useRef("abajo");
  const [bloquesAnimacion, setBloquesAnimacion] = useState(() =>
    Array.from({ length: IMAGENES_LANDING.length + 1 }, () => ({
      visible: typeof IntersectionObserver === "undefined",
      direccion: "abajo",
    })),
  );
  const clasesAnimacion = (indice) => {
    const estado = bloquesAnimacion[indice];
    return `${estado?.visible ? " visible" : ""}${
      estado?.direccion === "arriba" ? " desde-arriba" : " desde-abajo"
    }`;
  };

  useEffect(() => {
    const contenedor = heroRef.current?.closest(".app-shell-bienvenida");
    if (!contenedor) return undefined;

    let framePendiente = 0;
    let ultimaPosicionScroll = window.scrollY;
    const actualizarParallax = () => {
      const recorrido = Math.max(
        document.documentElement.scrollHeight - window.innerHeight,
        1,
      );
      const progreso = Math.min(Math.max(window.scrollY / recorrido, 0), 1);
      const desplazamiento = -window.innerHeight * 0.08 * progreso;

      contenedor.style.setProperty(
        "--bienvenida-parallax-y",
        `${desplazamiento}px`,
      );
    };
    const solicitarActualizacion = () => {
      const posicionScroll = window.scrollY;
      if (posicionScroll !== ultimaPosicionScroll) {
        direccionScrollRef.current =
          posicionScroll > ultimaPosicionScroll ? "abajo" : "arriba";
        ultimaPosicionScroll = posicionScroll;
      }
      if (framePendiente) cancelAnimationFrame(framePendiente);
      framePendiente = requestAnimationFrame(() => {
        framePendiente = 0;
        actualizarParallax();
      });
    };

    actualizarParallax();
    window.addEventListener("scroll", solicitarActualizacion, { passive: true });
    window.addEventListener("resize", solicitarActualizacion);

    return () => {
      window.removeEventListener("scroll", solicitarActualizacion);
      window.removeEventListener("resize", solicitarActualizacion);
      if (framePendiente) cancelAnimationFrame(framePendiente);
      contenedor.style.removeProperty("--bienvenida-parallax-y");
    };
  }, []);

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return undefined;

    const observer = new IntersectionObserver(
      (entradas) => {
        [...entradas]
          .sort(
            (entradaA, entradaB) =>
              Number(entradaA.target.dataset.indice) -
              Number(entradaB.target.dataset.indice),
          )
          .forEach((entrada) => {
            const indice = Number(entrada.target.dataset.indice);
            setBloquesAnimacion((estados) => {
              const estadoAnterior = estados[indice];
              const visible = entrada.isIntersecting;
              const direccion =
                visible && estadoAnterior?.visible
                  ? estadoAnterior.direccion
                  : direccionScrollRef.current;
              if (
                estadoAnterior?.visible === visible &&
                estadoAnterior.direccion === direccion
              ) {
                return estados;
              }

              const nuevosEstados = [...estados];
              nuevosEstados[indice] = {
                visible,
                direccion,
              };
              return nuevosEstados;
            });
          });
      },
      { threshold: 0.15, rootMargin: "0px 0px -8% 0px" },
    );

    bloquesLandingRef.current.forEach((bloque) => {
      if (bloque) observer.observe(bloque);
    });
    if (bloqueDemoRef.current) observer.observe(bloqueDemoRef.current);

    return () => observer.disconnect();
  }, []);

  return (
    <>
      <section className="bienvenida-hero" ref={heroRef}>
        <div className="bienvenida-marca" aria-label="TuRumbo">
          <span className="bienvenida-marca-nombre">
            <span>Tu</span>
            <span className="bienvenida-marca-rumbo">Rumbo</span>
          </span>
          <span className="bienvenida-marca-lema">Encuentra tu camino</span>
        </div>

        <div className="bienvenida-hero-contenido">
          <h1>Orientador vocacional con IA para alumnos de 4.° y 5.° de secundaria</h1>
          <p>
            Responde unas preguntas sobre tus intereses, fortalezas y preferencias
            para descubrir opciones que encajen contigo.
          </p>
          {mensajeSesionExpirada && (
            <p className="aviso-sesion-expirada" role="status">
              {mensajeSesionExpirada}
            </p>
          )}
          <div className="acciones-bienvenida">
            <button
              type="button"
              className="btn-hero-naranja"
              onClick={onIniciar}
              disabled={cargandoDemo}
            >
              Iniciar TuRumbo
            </button>
            {puedeContinuar && (
              <button
                type="button"
                className="btn-hero-secundario"
                onClick={onContinuar}
                disabled={cargandoDemo}
              >
                Continuar progreso
              </button>
            )}
          </div>
        </div>

        <div className="bienvenida-personaje" aria-hidden="true">
          <span className="bienvenida-personaje-sombra" />
          <img src={rumboSaluda} alt="" />
        </div>
      </section>

      <section
        ref={bloqueDemoRef}
        data-indice={IMAGENES_LANDING.length}
        className={`pantalla bienvenida bienvenida-demo${clasesAnimacion(
          IMAGENES_LANDING.length,
        )}`}
      >
        <div className="bloque-demo">
          <p className="demo-titulo">Probar vista rápida con perfiles demo:</p>
          <div className="demo-grid">
            {PERFILES_DEMO.map((perfil) => (
              <button
                key={perfil.id}
                type="button"
                className="btn btn-demo"
                onClick={() => onDemo(perfil.id)}
                disabled={cargandoDemo}
              >
                <span className="demo-tag">{perfil.etiqueta}</span>
                <strong>{perfil.titulo}</strong>
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="bienvenida-informacion" aria-label="Conoce TuRumbo">
        <div className="bienvenida-informacion-lista">
          {IMAGENES_LANDING.map((imagen, indice) => (
            <div
              key={imagen}
              ref={(elemento) => {
                bloquesLandingRef.current[indice] = elemento;
              }}
              className={`bienvenida-informacion-bloque${clasesAnimacion(
                indice,
              )}${
                indice === IMAGENES_LANDING.length - 1
                  ? " bienvenida-informacion-bloque-cierre"
                  : ""
              }`}
              data-indice={indice}
            >
              <img
                src={imagen}
                alt={`Información sobre TuRumbo, parte ${indice + 1} de 4`}
              />
              {indice === IMAGENES_LANDING.length - 1 && (
                <div className="bienvenida-cierre-marca">
                  <span className="bienvenida-marca-nombre">
                    <span>Tu</span>
                    <span className="bienvenida-marca-rumbo">Rumbo</span>
                  </span>
                  <span className="bienvenida-marca-lema">
                    Encuentra tu camino
                  </span>
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
