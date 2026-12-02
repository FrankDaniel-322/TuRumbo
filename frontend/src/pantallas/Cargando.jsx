import Mascota from "../components/Mascota";

export default function Cargando({ mensaje = "Preparando tus opciones orientativas..." }) {
  return (
    <section className="pantalla cargando" role="status" aria-live="polite">
      <div className="cargando-contenido">
        <Mascota pose="piensa" size={180} mostrarBadges={false} />
        <div>
          <div className="spinner" aria-hidden="true" />
          <h2>Cargando</h2>
          <p className="subtitulo">{mensaje}</p>
        </div>
      </div>
    </section>
  );
}