import heroImg from "../assets/TuRumbo.png";

const PERFILES_DEMO = [
  { id: "P01", etiqueta: "P01", titulo: "Perfil tecnológico / lógico" },
  { id: "P03", etiqueta: "P03", titulo: "Perfil creativo / diseño" },
  { id: "P08", etiqueta: "P08", titulo: "Perfil social / comunitario" },
  { id: "P10", etiqueta: "P10", titulo: "Perfil exploratorio / indecisión" },
];

export default function Bienvenida({ onIniciar, onDemo, cargandoDemo }) {
  return (
    <>
      <section className="bienvenida-hero">
        <div className="bienvenida-hero-banner">
          <img
            className="hero-banner-img"
            src={heroImg}
            alt="TuRumbo, orientador vocacional con IA para alumnos de 4.° y 5.° de secundaria"
          />
          <div className="hero-banner-acciones">
            <button
              type="button"
              className="btn-hero-naranja"
              onClick={onIniciar}
              disabled={cargandoDemo}
            >
              Iniciar TuRumbo
            </button>
          </div>
        </div>

      </section>

      <section className="pantalla bienvenida bienvenida-demo">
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
    </>
  );
}
