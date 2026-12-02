import { useEffect, useState } from "react";
import Mascota from "../components/Mascota";

const MENSAJES_CARGA = {
  iniciando: [
    "Rumbo está preparando la primera pregunta…",
    "Estamos iniciando tu conversación segura…",
    "Esto puede tardar un momento; enseguida comenzamos.",
  ],
  continuando: [
    "Rumbo está recuperando tu conversación…",
    "Estamos buscando el turno donde te quedaste…",
    "Esto puede tardar un momento.",
  ],
  orientando: [
    "Rumbo está conectando tus respuestas con opciones para explorar…",
    "Estamos preparando y verificando tus recomendaciones…",
    "La orientación puede tardar un momento; tus respuestas están guardadas.",
  ],
  demo: [
    "Rumbo está preparando el perfil de ejemplo…",
    "Estamos organizando sus opciones para explorar…",
    "Esto puede tardar un momento.",
  ],
};

export default function Cargando({ tipo = "orientando" }) {
  const [indiceMensaje, setIndiceMensaje] = useState(0);
  const mensajes = MENSAJES_CARGA[tipo] || MENSAJES_CARGA.orientando;

  useEffect(() => {
    const timer = window.setInterval(() => {
      setIndiceMensaje((actual) => Math.min(actual + 1, mensajes.length - 1));
    }, 3000);
    return () => window.clearInterval(timer);
  }, [mensajes.length, tipo]);

  return (
    <section className="pantalla cargando" role="status" aria-live="polite">
      <div className="cargando-contenido">
        <Mascota pose="piensa" size={180} mostrarBadges={false} />
        <div>
          <div className="spinner" aria-hidden="true" />
          <h2>Rumbo está pensando</h2>
          <p className="subtitulo">{mensajes[indiceMensaje]}</p>
        </div>
      </div>
    </section>
  );
}